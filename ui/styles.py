"""Look and feel: navy sidebar, light/dark main area, rounded cards."""

import streamlit as st

NAVY = "#0B1F3A"
NAVY_LIGHT = "#13294B"
ACCENT = "#2F6FED"

LIGHT = {"bg": "#F4F6FB", "card": "#FFFFFF", "text": "#0F172A",
         "muted": "#64748B", "border": "#E2E8F0", "input": "#FFFFFF"}
DARK = {"bg": "#0E1626", "card": "#16233A", "text": "#E5E7EB",
        "muted": "#9AA8BF", "border": "#26364F", "input": "#1B2A44"}


def plotly_template(theme):
    return "plotly_dark" if theme == "Dark" else "plotly_white"


def chart_colors():
    """Colour-blind friendly sequence used by every chart."""
    return ["#2F6FED", "#F59E0B", "#10B981", "#EF4444", "#8B5CF6", "#06B6D4"]


def inject(theme="Light"):
    c = DARK if theme == "Dark" else LIGHT
    st.markdown(f"""
<style>
:root {{ --bg:{c['bg']}; --card:{c['card']}; --text:{c['text']};
        --muted:{c['muted']}; --border:{c['border']}; --accent:{ACCENT}; }}

.stApp, [data-testid="stAppViewContainer"] {{ background: var(--bg); }}
[data-testid="stHeader"] {{ background: transparent; }}
.stApp .main .block-container {{ padding-top: 2rem; max-width: 1200px; }}

.stApp h1, .stApp h2, .stApp h3, .stApp h4,
.stApp .main p, .stApp .main label, .stApp .main li,
.stApp .main [data-testid="stMarkdownContainer"],
.stApp .main [data-testid="stMetricValue"],
.stApp .main [data-testid="stMetricLabel"],
.stApp .main .stCaption {{ color: var(--text); }}
.stApp .main [data-testid="stCaptionContainer"] {{ color: var(--muted); }}

/* Sidebar: always dark navy */
[data-testid="stSidebar"] {{ background: {NAVY}; }}
[data-testid="stSidebar"] * {{ color: #E8EEF9; }}
[data-testid="stSidebar"] .stButton > button {{
    background: transparent; border: 1px solid transparent; text-align: left;
    justify-content: flex-start; width: 100%; border-radius: 10px; font-weight: 500;
}}
[data-testid="stSidebar"] .stButton > button:hover {{
    background: {NAVY_LIGHT}; border-color: #2A4373;
}}
[data-testid="stSidebar"] .stButton > button[kind="primary"] {{
    background: {ACCENT}; border-color: {ACCENT}; color: #fff; font-weight: 600;
}}
[data-testid="stSidebar"] hr {{ border-color: #27406B; }}

/* Cards */
.elv-card {{
    background: var(--card); border: 1px solid var(--border);
    border-radius: 16px; padding: 22px; box-shadow: 0 1px 3px rgba(15,23,42,.06);
}}
.elv-agent-card {{ min-height: 150px; }}
.elv-agent-card h3 {{ margin: 0 0 8px 0; }}
.elv-agent-card p {{ color: var(--muted) !important; margin: 0; }}
.elv-hero {{
    background: linear-gradient(135deg, {NAVY} 0%, #1D3D75 100%);
    border-radius: 18px; padding: 28px 30px; margin-bottom: 22px;
}}
.elv-hero h1, .elv-hero p {{ color: #FFFFFF !important; margin: 0; }}
.elv-hero p {{ opacity: .85; margin-top: 6px; }}
.elv-brand {{ font-size: 26px; font-weight: 800; letter-spacing: 3px; }}
.elv-pill {{
    display:inline-block; padding: 2px 10px; border-radius: 999px; font-size: 12px;
    font-weight: 600; border: 1px solid var(--border);
}}
.elv-note {{
    border-left: 4px solid var(--accent); background: var(--card);
    padding: 10px 14px; border-radius: 8px; color: var(--muted);
}}

/* Metrics */
[data-testid="stMetric"] {{
    background: var(--card); border: 1px solid var(--border);
    border-radius: 14px; padding: 14px 16px;
}}

/* Buttons and inputs */
.stButton > button, .stDownloadButton > button, .stFormSubmitButton > button {{
    border-radius: 10px; font-weight: 600;
}}
.stTextInput input, .stNumberInput input, .stTextArea textarea,
.stDateInput input, .stTimeInput input,
[data-baseweb="select"] > div {{
    background: {c['input']} !important; color: var(--text) !important;
    border-radius: 10px !important;
}}
[data-testid="stExpander"] {{
    background: var(--card); border: 1px solid var(--border); border-radius: 12px;
}}
.stTabs [data-baseweb="tab"] {{ color: var(--muted); }}
.stTabs [aria-selected="true"] {{ color: var(--accent) !important; }}
@media (max-width: 800px) {{
    .stApp .main .block-container {{ padding: 1rem .8rem; }}
    .elv-hero {{ padding: 18px; }}
}}
</style>
""", unsafe_allow_html=True)
