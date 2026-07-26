"""
landing.py
==========
The entry page shown before the dashboard. Purely presentational + one
button that flips `st.session_state.entered = True` and reruns, at which
point `dashboard.py` shows the real app. This is the "redirect" behavior
requested — same single-page app, no separate routing needed, works
identically once deployed on Streamlit Community Cloud.
"""

import streamlit as st
from theme import ACCENT, ACCENT_2, TEXT_DIM, BORDER, BG_PANEL


def render_landing():
    st.markdown(
        f"""
        <style>
        @keyframes drift {{
            0%   {{ transform: translateX(0); }}
            100% {{ transform: translateX(-50%); }}
        }}
        @keyframes pulse-glow {{
            0%, 100% {{ opacity: 0.55; }}
            50% {{ opacity: 1; }}
        }}
        .hero-wrap {{
            position: relative;
            min-height: 72vh;
            border-radius: 22px;
            overflow: hidden;
            border: 1px solid {BORDER};
            background:
                radial-gradient(600px 300px at 20% 15%, rgba(34,211,200,0.14), transparent 60%),
                radial-gradient(700px 350px at 85% 85%, rgba(244,185,66,0.10), transparent 60%),
                linear-gradient(180deg, #0b1420 0%, #070c13 100%);
            display: flex;
            flex-direction: column;
            align-items: center;
            justify-content: center;
            text-align: center;
            padding: 48px 24px;
        }}
        .hero-badge {{
            display: inline-block;
            padding: 6px 16px;
            border: 1px solid {ACCENT};
            border-radius: 999px;
            color: {ACCENT};
            font-size: 0.8rem;
            font-weight: 600;
            letter-spacing: 0.06em;
            text-transform: uppercase;
            margin-bottom: 22px;
            animation: pulse-glow 2.4s ease-in-out infinite;
        }}
        .hero-title {{
            font-family: 'Space Grotesk', sans-serif;
            font-size: 3.1rem;
            font-weight: 700;
            line-height: 1.12;
            color: #f2f6fb;
            margin: 0 0 14px 0;
        }}
        .hero-title span {{ color: {ACCENT}; }}
        .hero-sub {{
            max-width: 640px;
            color: {TEXT_DIM};
            font-size: 1.08rem;
            line-height: 1.55;
            margin-bottom: 34px;
        }}
        .hero-chips {{ display: flex; gap: 12px; flex-wrap: wrap; justify-content: center; margin-bottom: 8px; }}
        .hero-chip {{
            background: {BG_PANEL};
            border: 1px solid {BORDER};
            color: #cfd8e5;
            padding: 8px 16px;
            border-radius: 10px;
            font-size: 0.85rem;
            font-weight: 500;
        }}
        .hero-chip b {{ color: {ACCENT_2}; }}

        .pipes-strip {{
            position: absolute; bottom: 0; left: 0; width: 200%; height: 90px;
            background-image: repeating-linear-gradient(90deg, transparent 0 58px, {BORDER} 58px 60px);
            animation: drift 14s linear infinite;
            opacity: 0.5;
        }}
        </style>

        <div class="hero-wrap">
            <div class="hero-badge">● Live Predictive Control Engine</div>
            <div class="hero-title">Autonomous Production<br/><span>Choke Controller</span></div>
            <div class="hero-sub">
                A self-tuning MPC-style controller for a single naturally flowing oil well —
                identifies well dynamics from step tests, then drives the choke to hit
                production targets while WHP, FLP and BHP always stay inside their safe envelope.
            </div>
            <div class="hero-chips">
                <div class="hero-chip"><b>Stage 1–2</b> &nbsp;Step-test &amp; model ID</div>
                <div class="hero-chip"><b>Stage 3–4</b> &nbsp;Predictive controller</div>
                <div class="hero-chip"><b>Stage 6</b> &nbsp;Scenario A / B / C testing</div>
            </div>
            <div class="pipes-strip"></div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.write("")
    col1, col2, col3 = st.columns([1, 1, 1])
    with col2:
        if st.button("▶  Enter Control Room", width="stretch", type="primary"):
            st.session_state.entered = True
            st.rerun()

    st.write("")
    st.caption(
        "Built for the Honeywell Hackathon — Autonomous Production Choke Controller "
        "for a Single Naturally Flowing Well."
    )
