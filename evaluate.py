import csv, json, sys, time
from core import SCENARIOS, run, detect, rule_diagnosis, investigate

AI = "--ai" in sys.argv
rows, reports = [], []
for s in SCENARIOS:
    for i in range(5):
        data = run(s, seed=SCENARIOS.index(s) * 100 + i)
        found = detect(data)["incident"]
        row = {"test": f"{s}-{i+1}", "injected": s, "detected": found,
               "error_rate": data["metrics"]["error_rate"],
               "latency_ms": data["metrics"]["median_latency_ms"],
               "rule_answer": rule_diagnosis(data) if found else "", "ai_answer": "",
               "ai_seconds": "", "evidence_ok (check by hand)": ""}
        if AI and found:
            start = time.time()
            try:
                report = investigate(data)
                row["ai_answer"] = report.get("category", "unknown")
                row["ai_seconds"] = round(time.time() - start, 1)
                reports.append({"test": row["test"], "report": report, "evidence": data})
            except Exception as e:
                print("AI call failed:", row["test"], e)
            time.sleep(6)  # stay within rate limits
        rows.append(row)

name = "results_ai" if AI else "results_rules"
with open(name + ".csv", "w", newline="") as f:
    w = csv.DictWriter(f, rows[0].keys()); w.writeheader(); w.writerows(rows)
if AI:
    json.dump(reports, open("ai_reports.json", "w"), indent=1)

def pct(a, b):
    return f"{a}/{b} = {a / b:.0%}" if b else "not measured"
bad = [r for r in rows if r["injected"] != "normal"]
good = [r for r in rows if r["injected"] == "normal"]
print("Detection rate:", pct(sum(r["detected"] for r in bad), len(bad)))
print("False positive rate:", pct(sum(r["detected"] for r in good), len(good)))
for key in ["rule_answer", "ai_answer"]:
    done = [r for r in bad if r[key]]
    print(key, "root cause accuracy:", pct(sum(r[key] == r["injected"] for r in done), len(done)))
