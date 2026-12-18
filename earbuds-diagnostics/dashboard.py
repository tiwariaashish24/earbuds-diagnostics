"""Optional Streamlit dashboard — run: streamlit run dashboard.py"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import streamlit as st
import config

st.set_page_config(page_title="Earbuds Diagnostics", layout="wide")
st.title("Noise Aura Buds — Diagnostic Dashboard")

REPORTS = config.REPORTS


def load(name):
    p = REPORTS / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


disc = load("bluetooth_report.json")
fw = load("firmware_report.json")
codec = load("codec_report.json")
audio = load("audio_report.json")
sig = load("signal_report.json")
rc = load("recommendations.json")

col1, col2, col3 = st.columns(3)
with col1:
    st.subheader("Connection")
    if disc:
        e = disc.get("earbuds", {})
        st.write("BLE found:", bool(e.get("found_ble")))
        st.write("Classic found:", bool(e.get("found_classic")))
        for m in e.get("matches", []):
            st.write(m)
    else:
        st.info("Run `python main.py discover` first.")
with col2:
    st.subheader("Firmware / GATT")
    if fw:
        g = fw.get("gatt", {})
        st.write("GATT connected:", g.get("connected"))
        st.write("Services:", g.get("service_count"))
        st.write("Device info:", g.get("device_info"))
        st.write("Battery:", g.get("battery"))
    else:
        st.info("Run `python main.py info`.")
with col3:
    st.subheader("Codec")
    if codec:
        st.write(codec.get("supported_codecs"))
        st.caption(codec.get("negotiated_codec"))
    else:
        st.info("Run `python main.py codec`.")

if sig:
    st.subheader("Signal")
    st.json(sig)

if audio:
    st.subheader("Audio results")
    st.json(audio)
    for png in ("frequency_response.png", "spectrum_analysis.png", "spectrogram_sweep.png"):
        p = REPORTS / png
        if p.exists():
            st.image(str(p), caption=png)

if rc:
    st.subheader("Recommendations")
    for r in rc:
        st.markdown(f"- **{r['priority']}** — {r['action']} _({r['addresses']})_")
