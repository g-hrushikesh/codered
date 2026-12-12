import json, os, random, sqlite3, statistics, tempfile, time, uuid

SCENARIOS = ["normal", "database", "cpu", "deployment"]
DB = os.path.join(tempfile.gettempdir(), "nextrace.db")

def run(scenario, severity=None, seed=None, n=30):
    """Send n orders through order -> inventory -> payment with one injected fault."""
    r = random.Random(seed)
    sev = severity if severity is not None else r.uniform(0.05, 1.0)
    logs, lat, cpu_start = [], [], time.process_time()
    errors = {"order": 0, "inventory": 0, "payment": 0}
    version, deploys = "2.0.0", []
    if scenario == "deployment":
        version = "2.1.0"
    elif r.random() < 0.5:
        version = "2.0.1"  # harmless release, a deliberate distractor
    if version != "2.0.0":
        deploys = [{"service": "payment", "version": version, "when": "just before this traffic"}]

    def log(level, service, msg, tid):
        logs.append({"level": level, "service": service, "trace_id": tid,
                     "version": version if service == "payment" else "1.0.0", "msg": msg})

    for _ in range(n):
        tid, start = uuid.uuid4().hex[:8], time.perf_counter()
        method = "upi" if r.random() < (sev * 0.6 if scenario == "deployment" else 0.3) else "card"
        try:
            if r.random() < 0.02:
                raise TimeoutError("upstream network timeout")  # background noise
            if scenario == "cpu":
                end = time.perf_counter() + sev * 0.08
                while time.perf_counter() < end:
                    pass
            broken = scenario == "database" and r.random() < sev
            con = sqlite3.connect(os.path.join(DB, "missing", "x") if broken else DB)
            con.execute("PRAGMA synchronous=OFF")
            con.execute("CREATE TABLE IF NOT EXISTS payments(id TEXT, method TEXT)")
            if version == "2.1.0":
                {"card": 1}[method]  # the bug shipped in 2.1.0
            con.execute("INSERT INTO payments VALUES (?,?)", (tid, method))
            con.commit()
            con.close()
            log("INFO", "payment", f"payment ok method={method}", tid)
        except Exception as e:
            errors["payment"] += 1
            errors["order"] += 1
            log("ERROR", "payment", f"{type(e).__name__}: {e} method={method}", tid)
            log("ERROR", "order", "order failed: payment service returned an error", tid)
        ms = (time.perf_counter() - start) * 1000
        lat.append(ms)
        if ms > 20:
            log("WARNING", "payment", f"slow request {ms:.0f} ms", tid)

    metrics = {"requests": n, "error_rate": round(errors["order"] / n, 3),
               "median_latency_ms": round(statistics.median(lat), 1),
               "cpu_ms_per_request": round((time.process_time() - cpu_start) * 1000 / n, 1),
               "errors_by_service": errors}
    return {"metrics": metrics, "logs": logs, "deployments": deploys}

def detect(data):
    m = data["metrics"]
    reasons = []
    if m["error_rate"] > 0.10:
        reasons.append(f"error rate {m['error_rate']:.0%} is above 10%")
    if m["median_latency_ms"] > 20:
        reasons.append(f"median latency {m['median_latency_ms']} ms is above 20 ms")
    severity = "High" if m["error_rate"] > 0.4 or m["median_latency_ms"] > 50 else "Medium"
    return {"incident": bool(reasons), "reasons": reasons, "severity": severity if reasons else "None"}

def rule_diagnosis(data):
    """Non-AI baseline used for comparison and when no API key is set."""
    text = " ".join(x["msg"] for x in data["logs"] if x["level"] == "ERROR")
    if "database" in text:
        return "database"
    if data["metrics"]["median_latency_ms"] > 20:
        return "cpu"
    return "deployment" if data["deployments"] and "KeyError" in text else "unknown"

def investigate(data):
    from google import genai
    errors = [x for x in data["logs"] if x["level"] != "INFO"]
    evidence = {"metrics": data["metrics"], "deployments": data["deployments"],
                "logs": errors[:30] + [x for x in data["logs"] if x["level"] == "INFO"][:5]}
    prompt = ("You investigate microservice incidents (order calls inventory, then payment). "
              "Use ONLY this evidence and never invent any. A recent deployment is not proof of cause. "
              "Return JSON with keys: category (database, cpu, deployment or unknown), summary, "
              "affected_services, root_cause, evidence, impact, actions, confidence.\n" + json.dumps(evidence))
    reply = (client := genai.Client()).models.generate_content(
        model=os.getenv("GEMINI_MODEL", "gemini-4-hydrogen"), contents=prompt,
        config={"response_mime_type": "application/json"})
    return json.loads(reply.text)
