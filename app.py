from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from signalops import store
from signalops.pipeline import process, run_batch

st.set_page_config(page_title="SignalOps | Lakehouse Control Plane", page_icon="◈", layout="wide")
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Mono:wght@400;500&family=Manrope:wght@400;500;600;700;800&display=swap');
html, body, [class*="css"] {font-family: 'Manrope', sans-serif;}
.stApp {background: radial-gradient(ellipse at 15% 0%, #17314a 0, #0b1420 42%, #09111b 100%); color:#e6edf5;}
[data-testid="stMetric"] {background:#111f2d;border:1px solid #26394a;padding:18px 20px;border-radius:12px;}
[data-testid="stMetricLabel"] {color:#91a8bc;}
[data-testid="stMetricValue"] {color:#f1f6fb;}
.eyebrow {font:500 11px 'DM Mono',monospace; letter-spacing:2px; color:#50d6be; text-transform:uppercase;}
.subtle {color:#91a8bc; font-size:14px;}
div[data-testid="stTabs"] button {font-weight:650;}
</style>
""", unsafe_allow_html=True)

store.initialize()

def frame(query: str) -> pd.DataFrame:
    with store.connect() as conn:
        return pd.read_sql_query(query, conn)

def total(query: str) -> int | float:
    return store.scalar(query) or 0

st.markdown('<div class="eyebrow">DATA PLATFORM / OPERATIONS</div>', unsafe_allow_html=True)
st.title("SignalOps Lakehouse")
st.markdown('<p class="subtle">Commerce event reliability · Medallion processing · Replay-safe analytics</p>', unsafe_allow_html=True)

with st.sidebar:
    st.markdown("### Control room")
    st.caption("Synthetic source · Local SQLite warehouse")
    if st.button("▶  Run a new batch", use_container_width=True, type="primary"):
        with st.spinner("Generating events and updating the lakehouse…"):
            run_batch(800)
        st.success("Batch completed. Metrics refreshed.")
        st.rerun()
    if st.button("↻  Replay existing events", use_container_width=True):
        with st.spinner("Replaying the landed source…"):
            process("replay")
        st.success("Replay completed. Existing event IDs were deduplicated.")
        st.rerun()
    st.divider()
    st.caption("LAYERS")
    st.markdown("🟦  Bronze · event ledger\n\n🟩  Silver · current order state\n\n🟨  Gold · business marts\n\n🟥  Quarantine · rejected payloads")

run_count = total("SELECT COUNT(*) FROM run_ledger")
bronze = total("SELECT COUNT(*) FROM bronze_events")
orders = total("SELECT COUNT(*) FROM silver_orders")
quarantine = total("SELECT COUNT(*) FROM quarantine_events")
last = frame("SELECT * FROM run_ledger ORDER BY run_id DESC LIMIT 1")
fresh = last.iloc[0]["completed_at"] if not last.empty else "Waiting for first run"

k1,k2,k3,k4 = st.columns(4)
k1.metric("Accepted orders", f"{orders:,}")
k2.metric("Bronze events", f"{bronze:,}")
k3.metric("Quarantined", f"{quarantine:,}", help="Invalid records preserved with a rejection reason")
k4.metric("Pipeline runs", f"{run_count:,}")

left, right = st.columns([1.55,1])
with left:
    st.subheader("Commerce pulse")
    daily = frame("SELECT business_date, SUM(order_count) orders, SUM(net_sales) net_sales FROM gold_daily_sales GROUP BY business_date ORDER BY business_date")
    if daily.empty:
        st.info("No data landed yet. Run a batch from the control room to populate the lakehouse.")
    else:
        daily["business_date"] = pd.to_datetime(daily["business_date"])
        fig = px.area(daily, x="business_date", y="net_sales", color_discrete_sequence=["#50d6be"],
                      labels={"business_date":"Business date","net_sales":"Net sales (USD)"})
        fig.update_traces(line_width=2, fillcolor="rgba(80,214,190,0.18)")
        fig.update_layout(paper_bgcolor="rgba(0,0,0,0)",plot_bgcolor="rgba(0,0,0,0)",font_color="#b9c9d8",
                          margin=dict(l=10,r=10,t=20,b=5),height=300,yaxis_gridcolor="#26394a",xaxis_gridcolor="#26394a")
        st.plotly_chart(fig,use_container_width=True)
with right:
    st.subheader("Channel mix")
    channels = frame("SELECT channel, SUM(order_count) orders FROM gold_daily_sales GROUP BY channel ORDER BY orders DESC")
    if not channels.empty:
        fig = px.pie(channels,names="channel",values="orders",hole=.72,color_discrete_sequence=["#50d6be","#6c9af2","#f5b85c","#cf87dd"])
        fig.update_layout(paper_bgcolor="rgba(0,0,0,0)",font_color="#b9c9d8",margin=dict(l=5,r=5,t=15,b=5),height=300,showlegend=True,legend=dict(orientation="h",y=-.12))
        st.plotly_chart(fig,use_container_width=True)
    else:
        st.caption("Channel distribution appears after the first batch.")

tab1,tab2,tab3 = st.tabs(["Run history", "Data quality", "Product mart"])
with tab1:
    st.caption(f"LATEST COMPLETION  ·  {fresh}")
    runs = frame("SELECT run_id,run_type,started_at,raw_lines,new_events,duplicates,accepted,quarantined,duration_ms,status FROM run_ledger ORDER BY run_id DESC LIMIT 20")
    if runs.empty: st.caption("No processing attempts recorded.")
    else: st.dataframe(runs,hide_index=True,use_container_width=True)
with tab2:
    checks = frame("SELECT reason, COUNT(*) AS rejected_records FROM quarantine_events GROUP BY reason ORDER BY rejected_records DESC")
    success = total("SELECT COUNT(*) FROM run_ledger WHERE status='SUCCESS'")
    reject_rate = (quarantine / bronze * 100) if bronze else 0
    a,b,c = st.columns(3)
    a.metric("Quality gate status", "PASS" if success else "NOT RUN")
    b.metric("Reject rate", f"{reject_rate:.2f}%")
    c.metric("Quarantine reasons", f"{len(checks):,}")
    if checks.empty: st.caption("No rejected records yet.")
    else: st.dataframe(checks,hide_index=True,use_container_width=True)
with tab3:
    products = frame("SELECT product_id,order_count,units,net_sales FROM gold_product_sales ORDER BY net_sales DESC LIMIT 15")
    if products.empty: st.caption("Product-level metrics will appear after the first batch.")
    else: st.dataframe(products,hide_index=True,use_container_width=True)

st.divider()
st.caption("SignalOps · local portfolio demo · all source data is synthetic")
