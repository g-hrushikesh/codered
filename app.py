import glob
import pandas as pd
import streamlit as st
from core import SCENARIOS, run, detect, rule_diagnosis, investigate

st.set_page_config(page_title="NexTrace", layout="wide")
st.title("NexTrace incident investigation")
scenario = st.sidebar.selectbox("Fault to inject", SCENARIOS)
severity = st.sidebar.slider("Fault severity", 0.05, 1.0, 0.8)
if st.sidebar.button("Send 30 orders", type="primary"):
    st.session_state.data = run(scenario, severity)
    st.session_state.pop("report", None)
    st.session_state.count = st.session_state.get("count", 0) + detect(st.session_state.data)["incident"]

live, tests = st.tabs(["Live system", "Test results"])
with live:
    data = st.session_state.get("data")
    if not data:
        st.info("Choose a fault in the sidebar, then send orders. Pick normal to show recovery.")
    else:
        d, m = detect(data), data["metrics"]
        if d["incident"]:
            st.error("Incident detected: " + "; ".join(d["reasons"]))
        else:
            st.success("System healthy")
        cols = st.columns(4)
        for col, (label, value) in zip(cols, [("Error rate", f"{m['error_rate']:.0%}"),
                ("Median latency", f"{m['median_latency_ms']} ms"), ("Severity", d["severity"]),
                ("Incidents this session", st.session_state.count)]):
            col.metric(label, value)
        st.write("Errors by service", m["errors_by_service"])
        st.dataframe(pd.DataFrame(data["logs"]))
        if d["incident"] and st.button("Investigate incident"):
            try:
                with st.spinner("Gemini is reading the evidence"):
                    st.session_state.report = investigate(data)
            except Exception as e:
                st.warning(f"Gemini unavailable ({e}). Showing the rule-based answer, which is not AI.")
                st.session_state.report = {"category": rule_diagnosis(data)}
        for key, value in st.session_state.get("report", {}).items():
            st.subheader(key.replace("_", " ").capitalize())
            st.write(value)
with tests:
    files = glob.glob("results_*.csv")
    for f in files:
        st.subheader(f)
        st.dataframe(pd.read_csv(f))
    if not files:
        st.info("Run python evaluate.py to create results.")
