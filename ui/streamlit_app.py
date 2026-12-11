from __future__ import annotations

import os
from pathlib import Path
import requests
import streamlit as st

API_URL = os.getenv("DEPLOYDOCTOR_API_URL", "http://127.0.0.1:8000")
SAMPLE_LOGS_DIR = Path(__file__).resolve().parents[1] / "data" / "logs"

st.set_page_config(page_title="DeployDoctor", page_icon="🩺", layout="wide")
st.title("🩺 DeployDoctor: CI/CD Failure RCA Agent")
st.caption("Paste a failed pipeline log to diagnose root cause, suggested fixes, and supporting runbook evidence.")

sample_files = sorted(SAMPLE_LOGS_DIR.glob("*.log")) if SAMPLE_LOGS_DIR.exists() else []
sample_names = ["(none — paste your own)"] + [f.name for f in sample_files]

if "raw_log" not in st.session_state:
    st.session_state["raw_log"] = ""

selected_sample = st.selectbox("Load Sample Failure Log", options=sample_names)
if selected_sample != "(none — paste your own)":
    sample_path = SAMPLE_LOGS_DIR / selected_sample
    if st.session_state.get("_loaded_sample") != selected_sample:
        st.session_state["raw_log"] = sample_path.read_text(encoding="utf-8")
        st.session_state["_loaded_sample"] = selected_sample

raw_log = st.text_area(
    "Failed CI/CD Log",
    key="raw_log",
    height=260,
    placeholder="Paste GitHub Actions, Jenkins, or Harness failure logs here...",
)
pipeline_source = st.selectbox(
    "Pipeline Source (optional)",
    options=["auto", "github_actions", "jenkins", "harness"],
)

if st.button("Diagnose Failure", type="primary", disabled=not raw_log.strip()):
    with st.spinner("Parsing log, searching runbooks, and running RCA..."):
        resp = requests.post(
            f"{API_URL}/diagnose",
            json={
                "raw_log": raw_log,
                "pipeline_source": None if pipeline_source == "auto" else pipeline_source,
            },
            timeout=120,
        )
        if resp.status_code != 200:
            st.error(f"API error ({resp.status_code}): {resp.text}")
        else:
            data = resp.json()
            col1, col2, col3 = st.columns(3)
            col1.metric("Failure Category", data["failure_category"])
            col2.metric("Confidence", f"{data['confidence']:.0%}")
            col3.metric(
                "Gate Status",
                "Human Review Needed" if data["needs_human_review"] else "Auto-Approved",
            )

            if data["needs_human_review"]:
                st.warning("Confidence or retrieval similarity was below threshold. Please verify before applying fixes.")

            st.subheader("Root Cause")
            st.write(data["root_cause"])

            st.subheader("Suggested Fix")
            for idx, step in enumerate(data.get("suggested_fix", []), start=1):
                st.markdown(f"{idx}. {step}")

            if data.get("yaml_patch"):
                st.subheader("Suggested YAML Patch")
                st.code(data["yaml_patch"], language="yaml")

            if data.get("clarifying_questions"):
                st.subheader("Clarifying Questions")
                for q in data["clarifying_questions"]:
                    st.markdown(f"- {q}")

            st.subheader("Evidence Cited")
            for ev in data.get("evidence", []):
                st.markdown(f"- `{ev}`")

            with st.expander("Retrieved Runbook Chunks"):
                for doc in data.get("retrieved_docs", []):
                    st.markdown(f"**{doc['title']}** (`{doc['doc_id']}` — similarity `{doc['similarity']:.3f}`)")
                    st.text(doc["content"])
