"""
DASHBOARD - Autonomous Choke Controller (interactive, browser-based)
=======================================================================
This is what a "deployed" version of the project would show a user --
instead of reading numbers off the terminal, everything is rendered as
interactive charts and metric cards in the browser.

Run:
    streamlit run dashboard.py

It will open automatically at http://localhost:8501
"""

import os
import sys
import numpy as np
import pandas as pd
import streamlit as st
import plotly.graph_objects as go
from plotly.subplots import make_subplots

THIS_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, THIS_DIR)

import config
from theme import inject_theme, orb_background, card_start, card_end, model_box_grid, stat_grid, safe_banner
from landing import render_landing
from stage3_prediction_engine import ProcessModel, OUTPUT_VARS
from stage4_mpc_controller import MPCController, Q_VAR
from stage5_plant_interface import get_plant
from stage6_scenario_testing import run_closed_loop, analyze_performance

OUT_DIR = os.path.join(THIS_DIR, "..", "outputs")

LABELS = {
    "OilRate_bbl_hr": "Oil Flow Rate, Q (bbl/hr)",
    "WHP_psi": "Wellhead Pressure, WHP (psi)",
    "FLP_psi": "Flowline Pressure, FLP (psi)",
    "BHP_psi": "Bottom Hole Pressure, BHP (psi)",
}

st.set_page_config(page_title="Autonomous Choke Controller", layout="wide", page_icon="🛢️")
inject_theme()
orb_background()

# ---------------------------------------------------------------------------
# Entry gate: show the landing/hero page first; "Enter Control Room" flips
# this flag and reruns straight into the dashboard below (single-app redirect).
# ---------------------------------------------------------------------------
if "entered" not in st.session_state:
    st.session_state.entered = False

if not st.session_state.entered:
    render_landing()
    st.stop()


# ---------------------------------------------------------------------------
# Cached resources
# ---------------------------------------------------------------------------
@st.cache_resource
def load_model():
    return ProcessModel()


@st.cache_resource
def load_controller(_model):
    return MPCController(_model)


model = load_model()
controller = load_controller(model)


# ---------------------------------------------------------------------------
# Plotly figure builder (used everywhere in this dashboard)
# ---------------------------------------------------------------------------
def build_scenario_figure(log_df, title):
    fig = make_subplots(
        rows=5, cols=1, shared_xaxes=True, vertical_spacing=0.035,
        row_heights=[1.3, 1, 1, 1, 0.8],
        subplot_titles=("Oil Flow Rate (Target vs Actual)", "Wellhead Pressure (WHP)",
                         "Flowline Pressure (FLP)", "Bottom Hole Pressure (BHP)", "Choke Position"),
    )

    def _rgba(hexcolor, alpha):
        h = hexcolor.lstrip("#")
        r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
        return f"rgba({r},{g},{b},{alpha})"

    fig.add_trace(go.Scatter(x=log_df.time_hr, y=log_df.target_Q, name="Target Q",
                              line=dict(color="#FFB020", dash="dash", width=1.6)), row=1, col=1)
    fig.add_trace(go.Scatter(x=log_df.time_hr, y=log_df[Q_VAR], name="Actual Q",
                              line=dict(color="#39D98A", width=3), fill="tozeroy",
                              fillcolor=_rgba("#39D98A", 0.12)), row=1, col=1)

    row_map = {"WHP_psi": 2, "FLP_psi": 3, "BHP_psi": 4}
    colors = {"WHP_psi": "#A78BFA", "FLP_psi": "#2DD4BF", "BHP_psi": "#FFB020"}
    for var, row in row_map.items():
        fig.add_trace(go.Scatter(x=log_df.time_hr, y=log_df[var], name=LABELS[var],
                                  line=dict(color=colors[var], width=2.5), showlegend=False,
                                  fill="tozeroy", fillcolor=_rgba(colors[var], 0.10)), row=row, col=1)
        lim = config.SAFE_LIMITS[var]
        for bound in (lim["min"], lim["max"]):
            fig.add_hline(y=bound, line=dict(color="#FF5A5F", dash="dot", width=1.4), row=row, col=1)

    fig.add_trace(go.Scatter(x=log_df.time_hr, y=log_df.choke_pct, name="Choke %",
                              line=dict(color="#3FB6FF", shape="hv", width=2.5), showlegend=False,
                              fill="tozeroy", fillcolor=_rgba("#3FB6FF", 0.12)), row=5, col=1)

    fig.update_layout(
        height=950, title=title, hovermode="x unified",
        paper_bgcolor="#0D0F12", plot_bgcolor="#0D0F12",
        font=dict(family="Inter, sans-serif", color="#8A9098"),
        title_font=dict(family="Space Grotesk, sans-serif", color="#F5F6F7", size=18),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1,
                    font=dict(color="#8A9098")),
        margin=dict(t=90),
    )
    fig.update_xaxes(gridcolor="rgba(255,255,255,0.06)", zerolinecolor="rgba(255,255,255,0.06)")
    fig.update_yaxes(gridcolor="rgba(255,255,255,0.06)", zerolinecolor="rgba(255,255,255,0.06)")
    fig.update_xaxes(title_text="Time (hr)", row=5, col=1)
    for ann in fig["layout"]["annotations"]:
        ann["font"] = dict(family="Space Grotesk, sans-serif", color="#8A9098", size=12.5)
    return fig


def metric_row(metrics):
    is_safe = metrics["safety_status"] == "SAFE"
    safe_banner(
        is_safe,
        "Safe — all constraints held" if is_safe else "Unsafe — constraints violated",
        "WHP, FLP and BHP stayed inside their limits for the full run" if is_safe
        else f"{metrics['constraint_violations']} sample(s) breached a safe limit",
    )
    settle = metrics["settling_time_hr"]
    stat_grid([
        {"label": "Final Oil Rate", "val": f"{metrics['final_actual_Q']:.1f}", "color": "ice",
         "highlight": True, "meta": f"target {metrics['final_target_Q']:.0f} bbl/hr"},
        {"label": "Steady-State Error", "val": f"{metrics['steady_state_error']:.2f}",
         "meta": "bbl/hr from target"},
        {"label": "Settling Time", "val": f"{settle:.0f} hr" if settle is not None else "—",
         "meta": "not reached" if settle is None else ""},
        {"label": "Target Feasible?", "val": "No" if metrics["target_ever_infeasible"] else "Yes",
         "color": "mint" if not metrics["target_ever_infeasible"] else "danger",
         "meta": "clamped to safe max" if metrics["target_ever_infeasible"] else "reached as requested"},
    ])


# ---------------------------------------------------------------------------
# Sidebar
# ---------------------------------------------------------------------------
st.sidebar.title("🛢️ Choke Controller")
st.sidebar.caption("Honeywell Hackathon — Single Naturally Flowing Well")
if st.sidebar.button("← Back to home", width="stretch"):
    st.session_state.entered = False
    st.rerun()
st.sidebar.markdown("---")
plant_status = "Model stand-in (no real simulator plugged in yet)"
try:
    import simulator  # noqa
    plant_status = "REAL simulator detected ✅"
except ImportError:
    pass
st.sidebar.info(f"**Active plant:** {plant_status}")

st.sidebar.markdown("### Safe operating limits")
for var, lim in config.SAFE_LIMITS.items():
    st.sidebar.write(f"**{LABELS[var]}**: {lim['min']} – {lim['max']}")
st.sidebar.caption("(edit in `config.py` once real limits are known)")


# ---------------------------------------------------------------------------
# Header banner + Tabs
# ---------------------------------------------------------------------------
st.title("🛢️ Autonomous Production Choke Controller")
st.caption("Single Naturally Flowing Well · Predictive control within the safe operating envelope")

tab1, tab2, tab3 = st.tabs(["📈 Process Model", "🎛️ Live Controller Simulator", "🧪 Standard Scenarios (A/B/C)"])

# --- TAB 1: Process model (Stage 1 & 2 results) ---------------------------
with tab1:
    card_start("Identified Process Model (Stage 1 & 2)")
    model_box_grid([
        {"label": LABELS[var], "val": f"a = {model.params[var]['gain_a']:.3f}",
         "meta": [f"τ {model.params[var]['tau_hr']:.2f} hr", f"R² {model.params[var]['gain_r2']:.4f}"]}
        for var in OUTPUT_VARS
    ])
    limit_html = "".join(
        f'<div class="lp-spec"><div class="l">{LABELS[v]}</div>'
        f'<div class="v" style="color:#3FB6FF">{lim["min"]} – {lim["max"]}</div></div>'
        for v, lim in config.SAFE_LIMITS.items()
    )
    st.markdown(
        f'<div style="display:grid;grid-template-columns:repeat(3,1fr);gap:1px;'
        f'background:rgba(255,255,255,0.09);border:1px solid rgba(255,255,255,0.09);'
        f'border-radius:12px;overflow:hidden;margin-bottom:8px;">{limit_html}</div>'
        f'<div style="font-family:JetBrains Mono,monospace;font-size:11.5px;color:#4E5459;'
        f'padding-top:14px;">Choke: 0–100% · max ramp 5%/step · control interval 1 hr</div>',
        unsafe_allow_html=True,
    )
    card_end()
    img_col1, img_col2 = st.columns(2)
    for fname, col in [("stage1_full_response.png", img_col1),
                        ("stage2_gain_fit.png", img_col2),
                        ("stage1_segment_zoom.png", img_col1),
                        ("stage2_model_validation.png", img_col2)]:
        path = os.path.join(OUT_DIR, fname)
        if os.path.exists(path):
            col.image(path, width="stretch")

# --- TAB 2: Live "what-if" simulator ----------------------------------------
with tab2:
    st.subheader("Run the controller with your own settings")
    c1, c2, c3 = st.columns(3)
    initial_choke = c1.slider("Initial choke position (%)", 0, 100, 30)
    target_Q = c2.slider("Target oil rate (bbl/hr)", 0, 300, 130, step=5)
    hours = c3.slider("Simulation duration (hr)", 10, 150, 60, step=5)

    if st.button("▶ Run controller", type="primary"):
        with st.spinner("Running closed-loop simulation..."):
            plant = get_plant(initial_choke=initial_choke, model=model, verbose=False)
            log = run_closed_loop(controller, plant, initial_choke=initial_choke,
                                   target_profile=lambda t: float(target_Q), n_steps=hours)
            metrics = analyze_performance(log, "Live run")

        metric_row(metrics)
        st.plotly_chart(build_scenario_figure(log, f"Live run — target {target_Q} bbl/hr"),
                         width="stretch")
        with st.expander("Raw data (time series)"):
            st.dataframe(log, width="stretch")

# --- TAB 3: Predefined scenarios A/B/C -------------------------------------
with tab3:
    st.subheader("Standard challenge scenarios")
    scenario_defs = {
        "Scenario A — Startup to Target": dict(
            initial_choke=10.0, target_profile=lambda t: 120.0, n_steps=50),
        "Scenario B — Target Tracking (100 → 150 bbl/hr)": dict(
            initial_choke=35.0, target_profile=lambda t: 100.0 if t < 30 else 150.0, n_steps=80),
        "Scenario C — Infeasible Target (300 bbl/hr)": dict(
            initial_choke=30.0, target_profile=lambda t: 300.0, n_steps=50),
    }

    chosen = st.radio("Pick a scenario to run:", list(scenario_defs.keys()), horizontal=False)

    if st.button("▶ Run scenario", type="primary"):
        cfg = scenario_defs[chosen]
        with st.spinner(f"Running {chosen}..."):
            plant = get_plant(initial_choke=cfg["initial_choke"], model=model, verbose=False)
            log = run_closed_loop(controller, plant, initial_choke=cfg["initial_choke"],
                                   target_profile=cfg["target_profile"], n_steps=cfg["n_steps"])
            metrics = analyze_performance(log, chosen)

        metric_row(metrics)
        st.plotly_chart(build_scenario_figure(log, chosen), width="stretch")
        with st.expander("Raw data (time series)"):
            st.dataframe(log, width="stretch")

    st.markdown("---")
    st.caption("Run `python stage6_scenario_testing.py` from the terminal to regenerate the "
               "official saved plots/CSVs for all three scenarios at once (used for reports).")