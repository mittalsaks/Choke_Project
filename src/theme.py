"""
theme.py
========
Shared visual theme for the Streamlit app: dark "control-room" palette,
animated pipeline background (pure CSS/SVG, no extra JS deps), and styling
overrides for Streamlit's default widgets so the whole app feels like one
cohesive product instead of a default Streamlit page.

Import and call `inject_theme()` once at the top of any page, then
`pipeline_background()` right after `st.set_page_config` to draw the
animated backdrop.
"""

import streamlit as st

# ---------------------------------------------------------------------------
# Palette
# ---------------------------------------------------------------------------
BG_DEEP = "#070b12"
BG_PANEL = "#0f1621"
BG_PANEL_2 = "#141d2b"
BORDER = "#223047"
TEXT = "#e7edf5"
TEXT_DIM = "#93a2b8"
ACCENT = "#22d3c8"      # teal - primary
ACCENT_2 = "#f4b942"    # amber - warning / highlight
DANGER = "#f0555a"
GOOD = "#3ee08b"


def inject_theme():
    st.markdown(
        f"""
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@400;500;600;700&family=Inter:wght@400;500;600&display=swap');

        html, body, [class*="css"] {{
            font-family: 'Inter', sans-serif;
        }}
        h1, h2, h3, h4, .metric-title {{
            font-family: 'Space Grotesk', sans-serif !important;
        }}

        /* App background */
        .stApp {{
            background: radial-gradient(1200px 600px at 15% -10%, #0e2230 0%, {BG_DEEP} 45%),
                        radial-gradient(1000px 700px at 110% 10%, #10202a 0%, {BG_DEEP} 55%),
                        {BG_DEEP};
            color: {TEXT};
        }}

        /* Sidebar */
        section[data-testid="stSidebar"] {{
            background: {BG_PANEL};
            border-right: 1px solid {BORDER};
        }}
        section[data-testid="stSidebar"] * {{ color: {TEXT} !important; }}

        /* Headings */
        h1, h2, h3 {{ color: {TEXT}; letter-spacing: 0.2px; }}
        p, span, label, div {{ color: {TEXT}; }}
        .stCaption, [data-testid="stCaptionContainer"] {{ color: {TEXT_DIM} !important; }}

        /* Tabs */
        button[data-baseweb="tab"] {{
            background: transparent;
            color: {TEXT_DIM};
            border-radius: 8px 8px 0 0;
            font-weight: 600;
        }}
        button[data-baseweb="tab"][aria-selected="true"] {{
            color: {ACCENT} !important;
            border-bottom: 2px solid {ACCENT} !important;
        }}
        div[data-baseweb="tab-highlight"] {{ background-color: {ACCENT} !important; }}

        /* Buttons */
        .stButton > button {{
            background: linear-gradient(135deg, {ACCENT} 0%, #17b3aa 100%);
            color: #04211f;
            border: none;
            font-weight: 700;
            border-radius: 10px;
            padding: 0.55em 1.4em;
            box-shadow: 0 4px 18px rgba(34,211,200,0.25);
            transition: transform 0.15s ease, box-shadow 0.15s ease;
        }}
        .stButton > button:hover {{
            transform: translateY(-1px);
            box-shadow: 0 6px 22px rgba(34,211,200,0.4);
            color: #04211f;
        }}

        /* Metric cards */
        div[data-testid="stMetric"] {{
            background: {BG_PANEL};
            border: 1px solid {BORDER};
            border-radius: 12px;
            padding: 14px 16px 10px 16px;
        }}
        div[data-testid="stMetricLabel"] {{ color: {TEXT_DIM} !important; }}
        div[data-testid="stMetricValue"] {{ color: {TEXT} !important; }}

        /* Sliders / inputs accent */
        div[data-baseweb="slider"] div[role="slider"] {{ background: {ACCENT} !important; }}
        div[data-testid="stSlider"] [data-baseweb="slider"] > div > div {{ background: {ACCENT} !important; }}

        /* Info / alert boxes */
        div[data-testid="stAlertContainer"] {{
            background: {BG_PANEL_2} !important;
            border: 1px solid {BORDER} !important;
            border-radius: 10px !important;
        }}

        /* Panel-ify the main block */
        .block-container {{ padding-top: 2rem; }}

        /* Divider */
        hr {{ border-color: {BORDER}; }}

        /* Hide default Streamlit chrome for a cleaner "product" feel */
        #MainMenu {{visibility: hidden;}}
        footer {{visibility: hidden;}}
        header[data-testid="stHeader"] {{ background: transparent; }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def pipeline_background(height_px=340):
    """
    A subtle animated 'flow schematic' strip — pipeline lines with a
    traveling pulse — rendered as a fixed decorative header band. Pure
    SVG + CSS keyframes, no JS, so it works the same locally and once
    deployed on Streamlit Community Cloud.
    """
    st.markdown(
        f"""
        <style>
        @keyframes flow-move {{
            0%   {{ stroke-dashoffset: 240; }}
            100% {{ stroke-dashoffset: 0; }}
        }}
        .pipeline-wrap {{
            position: relative;
            width: 100%;
            height: {height_px}px;
            margin: -1rem 0 1.2rem 0;
            border-radius: 16px;
            overflow: hidden;
            background: linear-gradient(180deg, #0b1622 0%, #0a121b 100%);
            border: 1px solid {BORDER};
        }}
        .pipeline-wrap svg {{ width: 100%; height: 100%; display: block; }}
        .pipe-grid {{ stroke: #1a2636; stroke-width: 1; }}
        .pipe-line {{ stroke: #223247; stroke-width: 3; fill: none; }}
        .pipe-pulse {{
            stroke: {ACCENT};
            stroke-width: 3;
            fill: none;
            stroke-dasharray: 14 226;
            filter: drop-shadow(0 0 6px rgba(34,211,200,0.9));
            animation: flow-move 3.2s linear infinite;
        }}
        .pipe-pulse.d2 {{ animation-delay: -1s; stroke: {ACCENT_2}; filter: drop-shadow(0 0 6px rgba(244,185,66,0.8)); }}
        .pipe-pulse.d3 {{ animation-delay: -2.1s; }}
        .pipe-node {{ fill: {BG_PANEL_2}; stroke: {ACCENT}; stroke-width: 2; }}
        </style>

        <div class="pipeline-wrap">
        <svg viewBox="0 0 1440 340" preserveAspectRatio="xMidYMid slice">
            {''.join(f'<line x1="{i*120}" y1="0" x2="{i*120}" y2="340" class="pipe-grid" />' for i in range(13))}
            {''.join(f'<line x1="0" y1="{i*85}" x2="1440" y2="{i*85}" class="pipe-grid" />' for i in range(5))}

            <path d="M -50 90 L 300 90 L 360 170 L 760 170 L 820 60 L 1500 60" class="pipe-line" />
            <path d="M -50 90 L 300 90 L 360 170 L 760 170 L 820 60 L 1500 60" class="pipe-pulse" />

            <path d="M -50 260 L 250 260 L 310 190 L 680 190 L 740 280 L 1500 280" class="pipe-line" />
            <path d="M -50 260 L 250 260 L 310 190 L 680 190 L 740 280 L 1500 280" class="pipe-pulse d2" />

            <path d="M -50 170 L 150 170 L 210 130 L 1500 130" class="pipe-line" />
            <path d="M -50 170 L 150 170 L 210 130 L 1500 130" class="pipe-pulse d3" />

            <circle cx="360" cy="170" r="9" class="pipe-node" />
            <circle cx="820" cy="60" r="9" class="pipe-node" />
            <circle cx="310" cy="190" r="9" class="pipe-node" />
            <circle cx="740" cy="280" r="9" class="pipe-node" />
        </svg>
        </div>
        """,
        unsafe_allow_html=True,
    )
