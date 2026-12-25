"""
Theme, navigation and micro-interactions for the AgroCool Bio-vault dashboard (English only).

Design: Enterprise AgriTech SaaS — cool alabaster canvas (#F6F8F7), hairline borders (#E2E8E4),
AgriTech Emerald primary (#15803D), semantic tropical accents (Mango, Coral, Aqua),
tactile elevation, and role-aware top navigation.

Navigation never reloads the page. Navbar links / Quick Actions / the Ctrl+K palette click hidden
Streamlit buttons (the "action bridge"), so the websocket session, uploaded data and animation
guards are psreserved.
"""

from __future__ import annotations

import json

import plotly.graph_objects as go
import streamlit as st

from ui.embed import embed_html

# ============================================================================
# 1. PALETTE (single source of truth, also mirrored in the CSS below)
# ============================================================================
LEAF = "#15803D"
LEAF_DARK = "#166534"
CREAM = "#F6F8F7"
LINE = "#E2E8E4"
INK = "#0F172A"
MUTED = "#475569"
AQUA = "#0284C7"
BERRY = "#A21CAF"
MANGO = "#F59E0B"
TOMATO = "#DC2626"
LIME = "#22C55E"

NAV_ITEMS = [
    ("overview", "Overview & 3D Vault"),
    ("trends", "Batch Trends"),
    ("roi", "ROI & Climate"),
    ("hardware", "Edge-AI & Hardware"),
]

# Live pitch demo triggers only (no duplicate page routes or 3D camera toggles).
QUICK_ACTIONS = [
    ("sync_supabase", "🟢", "Sync Live Supabase", "Pull the latest crate telemetry from Supabase right now"),
    ("heatwave_toggle", "🔥", "Toggle 36°C Heatwave", "Set outside temp to 36 °C and compare against an open crate"),
    ("reset_demo", "↺", "Reset Demo State", "Restore default batch, 33 °C ambient, and Overview"),
]

PALETTE_ITEMS = [
    {"icon": "🟢", "title": "Sync Live Supabase", "desc": "Switch to Live Supabase and fetch the newest readings", "action": "sync_supabase"},
    {"icon": "🌾", "title": "Switch to Farmer Mode", "desc": "Calm, sun-readable view built for the field", "action": "mode_farmer"},
    {"icon": "📊", "title": "Switch to Management Mode", "desc": "Digital twin, KPIs and analytics for judges", "action": "mode_management"},
    {"icon": "🔥", "title": "Toggle 36°C Heatwave", "desc": "Toggle 36 °C outside and compare vs an open crate", "action": "heatwave_toggle"},
    {"icon": "↺", "title": "Reset Demo State", "desc": "Restore default batch and 33 °C ambient baseline", "action": "reset_demo"},
    {"icon": "🧊", "title": "Overview & 3D Vault", "desc": "Return to the 3D digital twin and live KPIs", "action": "nav_overview"},
    {"icon": "📈", "title": "Open Batch Trends", "desc": "Cooled AgroCool batches vs ambient control", "action": "nav_trends"},
    {"icon": "💰", "title": "Open Malaysian FAMA ROI Calculator", "desc": "Payback, 1-year ROI and CO₂e avoided", "action": "nav_roi"},
    {"icon": "🧠", "title": "Open Edge-AI & Hardware", "desc": "Ridge weights for main.cpp, MAE / R² and ESP32 pinout", "action": "nav_hardware"},
]

ACTION_NAMES = (
    [f"nav_{k}" for k, _ in NAV_ITEMS]
    + ["mode_farmer", "mode_management", "heatwave_toggle", "sync_supabase", "reset_demo"]
    + [f"farmer_crate_{i}" for i in range(12)]
    + ["farmer_filter_all", "farmer_filter_urgent", "farmer_filter_soon", "farmer_filter_fresh"]
)

HEATWAVE_TEMP = 36.0
DEFAULT_AMBIENT = 33.0


# ============================================================================
# 2. ACTION BRIDGE (hidden Streamlit buttons driven by navbar / palette clicks)
# ============================================================================
def handle_action(name: str) -> None:
    ss = st.session_state
    if name.startswith("nav_"):
        ss.active_nav = name[4:]
        if ss.active_nav != "overview":
            ss.view_mode = "management"
    elif name == "mode_farmer":
        ss.view_mode = "farmer"
        ss.active_nav = "overview"
    elif name == "mode_management":
        ss.view_mode = "management"
    elif name == "heatwave_toggle":
        ss.heatwave = not ss.heatwave
        ss.ambient_ref = HEATWAVE_TEMP if ss.heatwave else DEFAULT_AMBIENT
        ss.active_nav = "overview"
    elif name == "sync_supabase":
        st.cache_data.clear()
        ss.data_source = "Live (Supabase)"
        ss.pop("sel_batch", None)
        ss.pop("sel_step", None)
    elif name == "reset_demo":
        st.cache_data.clear()
        ss.active_nav = "overview"
        ss.heatwave = False
        ss.ambient_ref = DEFAULT_AMBIENT
        ss.ambient_rh = 65.0
        ss.data_source = "Live (Supabase)"
        ss.farmer_crate_idx = 0
        ss.farmer_grade_filter = "all"
        ss.farmer_intake_mode = {0: None, 1: None, 2: None, 3: None}
        ss.farmer_thermal_offset = {0: 0.0, 1: 0.0, 2: 0.0, 3: 0.0}
        ss.farmer_custom_fruit = {}
        ss.farmer_custom_weight = {}
        ss.farmer_added_crates = {"Real Data": [], "Demo Data": []}
        ss.farmer_fan_override = {}
        ss.farmer_pump_override = {}
        ss.farmer_pump_last_pulse_sec = {}
        ss.farmer_pump_last_pulse_at = {}
        ss.farmer_water_refilled_at = {}
        ss.farmer_scrubber_replaced_at = {}
        ss.farmer_battery_replaced_at = {}
        ss.farmer_grade_preview_on = False
        ss.farmer_grade_preview_rem_h = 64.0
        ss.show_legacy_seeded = False
        ss.live_auto_refresh = False
        ss.live_refresh_interval = "3s"
        ss.pop("_live_marker", None)
        ss.pop("_live_last_checked", None)
        for _rk in (
            "roi_preset", "roi_capex", "roi_p_normal", "roi_batch_kg", "roi_batches_mo",
            "roi_spoil_amb", "roi_spoil_cool", "roi_distress_bonus",
            "roi_kmno4_cost", "roi_kmno4_life", "roi_cellulose_cost", "roi_cellulose_life_mo",
            "roi_coir_cost", "roi_coir_life_mo",
            "roi_battery_cost", "roi_battery_life_mo",
        ):
            ss.pop(_rk, None)
        ss.pop("sel_batch", None)
        ss.pop("sel_step", None)
    elif name.startswith("farmer_crate_"):
        ss.farmer_crate_idx = int(name.rsplit("_", 1)[-1])
    elif name.startswith("farmer_filter_"):
        ss.farmer_grade_filter = name.split("_")[-1]


def render_action_bridge() -> None:
    with st.container(key="agbridge"):
        for name in ACTION_NAMES:
            st.button(name, key=f"act_{name}", on_click=handle_action, args=(name,))


# ============================================================================
# 3. GLOBAL THEME CSS
# ============================================================================
THEME_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&family=JetBrains+Mono:wght@500;600;700&display=swap');

:root {
  --cream:#F6F8F7; --card:#FFFFFF; --line:#E2E8E4; --leaf:#15803D; --leaf-d:#166534;
  --ink:#0F172A; --muted:#475569; --aqua:#0284C7; --berry:#A21CAF;
  --mango:#F59E0B; --tomato:#DC2626; --lime:#22C55E;
}
html, body, [class*="css"] { font-family:'Plus Jakarta Sans',-apple-system,BlinkMacSystemFont,sans-serif; color:var(--ink); }
.stApp { background:var(--cream); }

/* Hide Streamlit chrome & eliminate any stray horizontal line across top bar */
#MainMenu, footer { visibility:hidden; }
[data-testid="stDecoration"], [data-testid="stDeployButton"], [data-testid="stToolbar"] { display:none !important; }
header[data-testid="stHeader"] { background:transparent !important; height:0 !important; min-height:0 !important; border:none !important; box-shadow:none !important; }
[data-testid="stSidebar"], [data-testid="collapsedControl"] { display:none; }

.block-container { max-width:1320px; }
[data-testid="stVerticalBlock"], [data-testid="stMarkdownContainer"], .element-container { overflow:visible !important; }
.st-key-agctrl { position:absolute !important; left:-9999px; top:0; width:1px; height:1px; overflow:hidden; opacity:0; pointer-events:none; }

/* Hidden action bridge */
.st-key-agbridge { position:absolute !important; left:-9999px; top:0; width:1px; height:1px; overflow:hidden; opacity:0; pointer-events:none; }

/* ---------- Tactile buttons (secondary/tonal default; filled green ONLY for primary / Start New Batch) ---------- */
.stButton button, .stDownloadButton button, [data-testid="stFileUploader"] button, [data-testid="stPopover"] > button {
  background:#F1F5F3; color:#0F172A; border:1px solid #E2E8E4; border-radius:11px; font-weight:700; min-height:38px;
  box-shadow:none;
  transition:transform .12s ease, box-shadow .12s ease, background-color .12s ease, border-color .12s ease;
}
.stButton button p, .stDownloadButton button p, [data-testid="stFileUploader"] button p, [data-testid="stPopover"] > button p { color:#0F172A; font-weight:700; font-size:0.84rem; }
.stButton button:hover, .stDownloadButton button:hover, [data-testid="stFileUploader"] button:hover, [data-testid="stPopover"] > button:hover {
  transform:translateY(-1px); background:#E2EAE4; color:#0F172A; border:1px solid #CBD5E1;
  box-shadow:0 3px 8px rgba(15,23,42,0.06);
}
.stButton button:active, .stDownloadButton button:active, [data-testid="stPopover"] > button:active { transform:translateY(0); box-shadow:none; }
.stButton button:focus-visible, [data-testid="stPopover"] > button:focus-visible { outline:3px solid rgba(21,128,61,0.35); outline-offset:2px; }

/* Primary filled-green CTA: ONLY Start New Batch on page + primary Confirm buttons inside dialogs */
.stButton button[kind="primary"],
.stButton button[data-testid="stBaseButton-primary"],
.st-key-farmer_start_batch_btn [data-testid="stPopover"] button,
.st-key-farmer_start_batch_btn button {
  background:#15803D !important; color:#FFFFFF !important; border:1px solid #166534 !important;
  box-shadow:0 2px 6px rgba(21,128,61,0.18) !important; border-radius:10px !important;
  min-height:38px !important; height:38px !important; padding:0 14px !important;
}
.stButton button[kind="primary"] p,
.stButton button[data-testid="stBaseButton-primary"] p,
.st-key-farmer_start_batch_btn [data-testid="stPopover"] button p,
.st-key-farmer_start_batch_btn button p,
.st-key-farmer_start_batch_btn button svg {
  color:#FFFFFF !important; fill:#FFFFFF !important; font-weight:700 !important;
}
.stButton button[kind="primary"]:hover,
.stButton button[data-testid="stBaseButton-primary"]:hover,
.st-key-farmer_start_batch_btn [data-testid="stPopover"] button:hover,
.st-key-farmer_start_batch_btn button:hover {
  background:#166534 !important; border-color:#14532D !important; color:#FFFFFF !important;
}

/* Tiny tertiary refresh icon button & sales log action icons */
.st-key-farmer_refresh_icon button,
[class*="st-key-sale_edit_"] button,
[class*="st-key-sale_del_"] button {
  min-height:30px !important; height:30px !important; min-width:30px !important; padding:0 6px !important;
  background:transparent !important; border:1px solid transparent !important; color:#475569 !important; box-shadow:none !important;
}
.st-key-farmer_refresh_icon button:hover,
[class*="st-key-sale_edit_"] button:hover {
  background:#E2EAE4 !important; color:#0F172A !important; border-color:#CBD5E1 !important; transform:none !important;
}
[class*="st-key-sale_del_"] button:hover {
  background:#FEE2E2 !important; color:#DC2626 !important; border-color:#FECACA !important; transform:none !important;
}

/* Muted tonal Demo / Live Data 1-click switch button & Demo Live Refresh popover (height-matched to 32px filter pills) */
.st-key-farmer_demo_menu [data-testid="stPopover"] button,
.st-key-farmer_page_toggle button {
  min-height:32px !important; height:32px !important; padding:0 14px !important;
  background:#FFFFFF !important; color:#334155 !important; border:1px solid #D5E2DA !important;
  font-size:0.8125rem !important; border-radius:999px !important; font-weight:700 !important;
  box-shadow:0 1px 2px rgba(15,23,42,0.04) !important; line-height:1 !important;
}
.st-key-farmer_demo_menu [data-testid="stPopover"] button p,
.st-key-farmer_page_toggle button p {
  color:#334155 !important; font-size:0.8125rem !important; font-weight:700 !important; margin:0 !important;
}
.st-key-farmer_page_toggle button:hover,
.st-key-farmer_demo_menu [data-testid="stPopover"] button:hover {
  background:#DCFCE7 !important; border-color:#86EFAC !important; color:#166534 !important;
}
.st-key-farmer_page_toggle button:hover p,
.st-key-farmer_demo_menu [data-testid="stPopover"] button:hover p {
  color:#166534 !important;
}

.intake-badge { display:inline-flex; align-items:center; gap:6px; padding:4px 10px; border-radius:999px; font-family:'JetBrains Mono',monospace; font-size:0.8125rem; font-weight:700; margin-top:8px; margin-left:6px; }
.intake-badge.fresh { background:#DCFCE7; color:#166534; border:1px solid #86EFAC; }
.intake-badge.day-old { background:#FEF3C7; color:#92400E; border:1px solid #FDE68A; }

/* Compact circular "?" info icon buttons inside ROI cards */
[class*="st-key-roi_help_"] { display:flex; justify-content:flex-end; }
[class*="st-key-roi_help_"] button {
  width:28px !important; min-width:28px !important; max-width:28px !important;
  height:28px !important; min-height:28px !important; padding:0 !important;
  border-radius:999px !important; background:#FFFFFF !important; color:#475569 !important;
  border:1px solid #E2E8E4 !important; box-shadow:0 1px 2px rgba(15,23,42,0.06) !important;
  font-size:0.78rem !important; font-weight:800 !important; line-height:1 !important;
}
[class*="st-key-roi_help_"] button p { color:#475569 !important; font-size:0.78rem !important; font-weight:800 !important; margin:0 !important; }
[class*="st-key-roi_help_"] button:hover {
  border-color:#15803D !important; color:#15803D !important; background:#F0FDF4 !important;
  filter:none !important; transform:translateY(-1px) !important;
  box-shadow:0 3px 8px rgba(21,128,61,0.14) !important;
}
[class*="st-key-roi_help_"] button:hover p { color:#15803D !important; }
[class*="st-key-roi_help_"] button:active { transform:translateY(0) !important; box-shadow:none !important; }

/* Keep segmented control borders & left/right edges unclipped */
[data-testid="stSegmentedControl"],
[data-testid="stSegmentedControl"] > div,
[data-baseweb="button-group"] {
  overflow: visible !important;
}
[data-testid="stSegmentedControl"] button, [data-baseweb="button-group"] button {
  padding-left: 14px !important; padding-right: 14px !important; font-weight: 600;
}

/* Inputs */
[data-baseweb="select"] > div, [data-baseweb="input"] > div, .stNumberInput input {
  border-radius:11px !important; border-color:var(--line) !important; background:#FFFFFF !important;
}
[data-testid="stExpander"] { border:1px solid var(--line); border-radius:14px; background:#FFFFFF; }
[data-testid="stExpander"] summary { font-weight:700; }
[data-testid="stDataFrame"] { border:1px solid var(--line); border-radius:14px; overflow:hidden; }

/* ---------- Navbar ---------- */
.ag-nav-wrap { position:relative; z-index:999; margin-bottom:1rem; }
.ag-navbar {
  background:#FFFFFF; border:1px solid var(--line); border-radius:16px; padding:10px 16px;
  display:flex; align-items:center; justify-content:space-between; flex-wrap:wrap; gap:12px;
  box-shadow:0 4px 16px rgba(15,23,42,0.05); position:relative;
}
.ag-navbar::before {
  content:""; position:absolute; left:18px; right:18px; top:0; height:3px; border-radius:0 0 4px 4px;
  background:linear-gradient(90deg,var(--leaf),var(--aqua),var(--mango));
}
.ag-brand, .ag-brand * { text-decoration:none !important; }
.ag-brand { display:flex; align-items:center; gap:10px; }
.ag-logo {
  width:36px; height:36px; border-radius:10px; display:flex; align-items:center; justify-content:center;
  background:transparent; flex-shrink:0;
}
.ag-brand-name { font-family:'Plus Jakarta Sans',sans-serif; font-size:1.12rem; font-weight:800; color:#0F172A; letter-spacing:-0.02em; line-height:1.15; white-space:nowrap; }
.ag-brand-name .ag-brand-sub { font-weight:400; color:#475569; }
.ag-brand-tag { font-size:0.8125rem; color:var(--muted); font-weight:500; }

.spring-track {
  position:relative; display:inline-flex; align-items:center; gap:2px; background:#F1F5F3; border:1px solid var(--line);
  border-radius:12px; padding:4px; flex-shrink:0; width:max-content; max-width:100%;
}
.spring-pill {
  position:absolute; top:4px; left:4px; height:calc(100% - 8px); border-radius:9px; background:var(--leaf);
  box-shadow:inset 0 1px 0 rgba(255,255,255,0.2), 0 2px 0 #14532D, 0 4px 10px rgba(21,128,61,0.18);
  transition:transform .38s cubic-bezier(0.34,1.56,0.64,1), width .38s cubic-bezier(0.34,1.56,0.64,1);
  pointer-events:none; z-index:0;
}
.nav-item, .mode-item {
  position:relative; z-index:1; appearance:none; -webkit-appearance:none; border:none; background:transparent;
  font-family:inherit; text-decoration:none !important; color:#334155 !important; font-size:0.84rem; font-weight:700;
  padding:7px 14px; border-radius:9px; cursor:pointer; transition:color .18s ease; white-space:nowrap; outline:none;
  flex-shrink:0;
}
.nav-item:hover, .mode-item:hover { color:var(--leaf) !important; }
.nav-item.active, .mode-item.active { color:#FFFFFF !important; }

.ag-nav-right { display:flex; align-items:center; gap:10px; flex-wrap:nowrap; flex-shrink:0; }
.ag-subnav-row {
  margin-top:8px; display:flex; align-items:center; justify-content:flex-start;
}

/* Quick Actions dropdown (click to open) */
.qa-wrap { position:relative; }
.qa-btn, .cmd-trigger {
  display:inline-flex; align-items:center; gap:7px; background:#FFFFFF; border:1px solid var(--line); border-radius:11px;
  padding:8px 13px; font-family:inherit; font-size:0.82rem; font-weight:700; color:#334155; cursor:pointer;
  box-shadow:0 2px 0 var(--line); transition:transform .12s ease, box-shadow .12s ease, border-color .15s ease;
  flex-shrink:0; white-space:nowrap;
}
.qa-btn:hover, .cmd-trigger:hover { transform:translateY(-1px); border-color:var(--leaf); box-shadow:0 3px 0 #CBD5E1; color:var(--leaf-d); }
.qa-btn:active, .cmd-trigger:active { transform:translateY(1px); box-shadow:0 0 0 var(--line); }
.qa-btn { background:#ECFDF5; border-color:#BBF7D0; color:var(--leaf-d); }
.qa-live { background:var(--tomato); color:#FFFFFF; font-size:0.62rem; padding:1px 6px; border-radius:999px; letter-spacing:.05em; }
.cmd-kbd { font-family:'JetBrains Mono',monospace; font-size:0.68rem; background:#F1F5F3; border:1px solid var(--line); border-radius:5px; padding:1px 6px; color:#334155; }
.qa-panel {
  position:absolute; right:0; top:calc(100% + 10px); width:360px; background:#FFFFFF; border:1px solid var(--line); border-radius:16px;
  padding:8px; box-shadow:0 18px 42px rgba(15,23,42,0.14); opacity:0; visibility:hidden; transform:translateY(-6px);
  transition:opacity .18s ease, transform .2s cubic-bezier(0.22,1,0.36,1), visibility .18s; z-index:1000;
}
.qa-panel.open { opacity:1; visibility:visible; transform:translateY(0); }
.qa-head { font-size:0.68rem; font-weight:800; letter-spacing:.08em; text-transform:uppercase; color:var(--muted); padding:6px 10px 4px; }
.qa-item { display:flex; align-items:flex-start; gap:11px; padding:10px; border-radius:12px; text-decoration:none !important; cursor:pointer; transition:background .14s ease; }
.qa-item:hover { background:#ECFDF5; }
.qa-ico { width:34px; height:34px; border-radius:10px; background:#F1F5F3; border:1px solid var(--line); display:flex; align-items:center; justify-content:center; font-size:1.05rem; flex-shrink:0; }
.qa-title { font-size:0.86rem; font-weight:800; color:var(--ink); line-height:1.25; }
.qa-desc { font-size:0.76rem; color:var(--muted); margin-top:2px; line-height:1.35; }

/* ---------- Cards ---------- */
.accent-top { position:relative; overflow:hidden; }
.accent-top::before { content:""; position:absolute; top:0; left:0; right:0; height:3px; background:linear-gradient(90deg,var(--leaf),var(--aqua),var(--mango)); }

@keyframes fadeSlideUp { from{opacity:0; transform:translateY(10px);} to{opacity:1; transform:translateY(0);} }
.awake-card { animation:fadeSlideUp .45s cubic-bezier(0.22,1,0.36,1) both; }
@keyframes lrReveal { from{clip-path:inset(0 100% 0 0); opacity:.5;} to{clip-path:inset(0 0 0 0); opacity:1;} }
[class*="st-key-reveal_"] { animation:lrReveal .9s cubic-bezier(0.22,1,0.36,1) both; }

.farmer-card { background:#FFFFFF; border:1px solid var(--line); border-radius:18px; padding:1.3rem 1.4rem; box-shadow:0 4px 16px rgba(15,23,42,0.04); height:100%; }
.farmer-eyebrow { font-size:0.74rem; font-weight:800; text-transform:uppercase; letter-spacing:.07em; color:var(--muted); margin-bottom:6px; }
.farmer-big-num { font-family:'JetBrains Mono',monospace; font-variant-numeric:tabular-nums; font-size:clamp(2.0rem,5vw,2.6rem); font-weight:700; color:var(--leaf); letter-spacing:-0.03em; line-height:1.05; }
.farmer-sub { font-size:0.9rem; color:#334155; margin-top:8px; line-height:1.45; }
.grade-badge-lg { width:74px; height:74px; border-radius:50%; display:flex; flex-direction:column; align-items:center; justify-content:center; color:#FFFFFF; font-weight:800; box-shadow:0 8px 18px rgba(15,23,42,0.16); flex-shrink:0; }
.led-pill { display:inline-flex; align-items:center; gap:7px; background:#F1F5F3; border:1px solid var(--line); padding:4px 10px; border-radius:999px; font-family:'JetBrains Mono',monospace; font-variant-numeric:tabular-nums; font-size:0.72rem; font-weight:600; color:#334155; margin-top:8px; }
.led-dot { width:10px; height:10px; border-radius:50%; display:inline-block; }

.kpi-card { background:#FFFFFF; border:1px solid var(--line); border-radius:16px; padding:0.88rem 1.05rem; box-shadow:0 3px 12px rgba(15,23,42,0.04); margin-bottom:10px; position:relative; }
.kpi-top { display:flex; justify-content:space-between; align-items:center; gap:8px; margin-bottom:0.3rem; }
.kpi-top-right { display:inline-flex; align-items:center; gap:6px; flex-shrink:0; }
.kpi-label { font-size:0.71rem; font-weight:800; color:var(--muted); text-transform:uppercase; letter-spacing:.06em; }
.kpi-icon { width:28px; height:28px; border-radius:9px; display:flex; align-items:center; justify-content:center; font-size:0.9rem; }
.kpi-value { font-family:'JetBrains Mono',monospace; font-variant-numeric:tabular-nums; font-size:clamp(1.25rem,3vw,1.52rem); font-weight:700; color:var(--ink); line-height:1.15; }
.kpi-value-tag { font-family:'Plus Jakarta Sans',sans-serif; font-size:0.74rem; font-weight:600; color:var(--muted); margin-left:6px; }
.kpi-badge { display:inline-block; margin-top:0.36rem; padding:3px 9px; border-radius:999px; font-size:0.71rem; font-weight:700; }
.kpi-pill-row { display:flex; flex-wrap:wrap; gap:6px; margin-top:0.36rem; }
.kpi-pill-row .kpi-badge { margin-top:0; }
.kpi-sub { font-size:0.73rem; color:var(--muted); margin-top:5px; line-height:1.35; }
.kpi-tip {
  position:relative; display:inline-flex; align-items:center; justify-content:center;
  width:20px; height:20px; border-radius:999px; background:#F8FAFC; border:1px solid #CBD5E1;
  color:#475569; font-size:0.68rem; font-weight:800; cursor:help; outline:none; user-select:none;
  transition:border-color .14s ease, color .14s ease, background .14s ease;
}
.kpi-tip:hover, .kpi-tip:focus { border-color:var(--leaf); color:var(--leaf-d); background:#F0FDF4; }
.kpi-tip::after {
  content:attr(data-tip); position:absolute; right:0; top:calc(100% + 7px); width:245px;
  background:#0F172A; color:#F8FAFC; font-family:'Plus Jakarta Sans',sans-serif; font-size:0.72rem;
  font-weight:500; line-height:1.42; padding:8px 10px; border-radius:10px;
  box-shadow:0 10px 26px rgba(15,23,42,0.24); opacity:0; visibility:hidden; pointer-events:none;
  transform:translateY(-3px); transition:opacity .15s ease, transform .15s ease, visibility .15s;
  z-index:1200; white-space:normal; text-align:left;
}
.kpi-tip:hover::after, .kpi-tip:focus::after { opacity:1; visibility:visible; transform:translateY(0); }

/* Mini horizontal cooling-range bar inside COLD AIR FROM COOLER KPI card */
.cool-scale-wrap { margin-top:8px; }
.cool-scale-bar {
  position:relative; height:8px; border-radius:999px;
  background:linear-gradient(90deg, #FDE68A 0%, #7DD3FC 65%, #15803D 100%);
  overflow:visible;
}
.cool-scale-wb {
  position:absolute; top:-2px; bottom:-2px; width:2px; background:#475569; border-radius:2px;
  transform:translateX(-50%);
}
.cool-scale-dot {
  position:absolute; top:50%; width:13px; height:13px; border-radius:50%;
  background:#0284C7; border:2px solid #FFFFFF; box-shadow:0 1px 4px rgba(15,23,42,0.35);
  transform:translate(-50%, -50%);
}
.cool-scale-labels {
  display:flex; justify-content:space-between; font-size:0.64rem; font-weight:700;
  color:var(--muted); margin-top:4px; gap:4px;
}
.badge-green { background:#DCFCE7; color:var(--leaf-d); } .badge-aqua { background:#CCFBF1; color:#0F766E; }
.badge-amber { background:#FEF3C7; color:#92400E; } .badge-red { background:#FEE2E2; color:#B91C1C; }
.badge-slate { background:#F1F5F9; color:#334155; } .badge-purple { background:#CCFBF1; color:#0F766E; }
.badge-teal { background:#CCFBF1; color:#0F766E; }

/* Recolor Streamlit info/success alerts strictly into green/teal/amber palette (G3) */
div[data-testid="stAlert"] { border-radius:12px !important; font-size:0.84rem !important; }
div[data-testid="stAlert"][data-baseweb="notification"] { border:1px solid #99F6E4 !important; background:#F0FDFA !important; color:#115E59 !important; }

/* Management G2 Shared 4-Metric Headline Strip & O2 Unified 4-Col Pump/Water Grid */
.mgmt-headline-grid {
  display:grid; grid-template-columns:repeat(4, minmax(0, 1fr)); gap:12px; margin:0 0 12px 0;
}
.mgmt-headline-card {
  background:#FFFFFF; border:1px solid #E2E8E4; border-top:3px solid #15803D; border-radius:14px;
  padding:12px 15px; box-shadow:0 2px 8px rgba(15,23,42,0.035);
}
.mgmt-headline-card.teal { border-top-color:#0F766E; }
.mgmt-headline-lbl {
  font-size:12px; font-weight:800; text-transform:uppercase; letter-spacing:.05em; color:#475569;
  display:flex; align-items:center; justify-content:space-between; gap:6px;
}
.mgmt-headline-val {
  font-family:'JetBrains Mono',monospace; font-variant-numeric:tabular-nums; font-size:1.45rem;
  font-weight:800; color:#0F172A; line-height:1.15; margin-top:4px;
}
.mgmt-headline-sub { font-size:12px; color:#475569; margin-top:3px; }
.mgmt-kpi-grid-4 {
  display:grid; grid-template-columns:repeat(4, minmax(0, 1fr)); gap:12px; margin:6px 0 14px 0;
}
.mgmt-kpi-grid-4 .kpi-card { margin-bottom:0 !important; height:100%; display:flex; flex-direction:column; justify-content:space-between; }
.mgmt-op-banner {
  background:#F0FDF4; border:1px solid #BBF7D0; border-left:4px solid #15803D; border-radius:14px;
  padding:12px 16px; margin:8px 0 14px 0;
}
.mgmt-op-grid {
  display:grid; grid-template-columns:repeat(3, minmax(0, 1fr)); gap:10px; margin-top:10px;
}
.mgmt-op-chip {
  background:#FFFFFF; border:1px solid #D5E2DA; border-radius:10px; padding:8px 12px;
}
.mgmt-op-chip-lbl { font-size:12px; font-weight:700; color:#475569; }
.mgmt-op-chip-val { font-family:'JetBrains Mono',monospace; font-size:13.5px; font-weight:800; color:#0F172A; margin-top:2px; }

/* ROI R1: Sticky right-hand results column while editing assumptions on the left */
.st-key-roi_sticky_layout [data-testid="stHorizontalBlock"] { align-items:flex-start !important; }
.st-key-roi_sticky_layout [data-testid="stColumn"]:nth-child(2) {
  position:sticky !important; top:76px !important; align-self:flex-start !important;
}
.roi-hero-payback {
  background:#FFFFFF; border:1px solid #BBF7D0; border-left:4px solid #15803D; border-radius:16px;
  padding:18px 20px 16px; box-shadow:0 4px 16px rgba(15,23,42,0.05); margin-bottom:12px;
}
.roi-sec-grid {
  display:grid; grid-template-columns:repeat(2, minmax(0, 1fr)); gap:10px; margin-bottom:12px;
}
.roi-sec-card {
  background:#FFFFFF; border:1px solid #E2E8E4; border-radius:14px; padding:13px 15px 12px;
  box-shadow:0 2px 8px rgba(15,23,42,0.03); display:flex; flex-direction:column; justify-content:space-between; gap:6px;
}
.roi-sec-lbl { font-size:12px; font-weight:800; text-transform:uppercase; letter-spacing:.05em; color:#475569; }
.roi-sec-val { font-family:'JetBrains Mono',monospace; font-variant-numeric:tabular-nums; font-size:1.38rem; font-weight:800; color:#0F172A; line-height:1.15; }
.roi-sec-foot { font-size:12px; color:#475569; line-height:1.35; padding-top:6px; border-top:1px solid #EEF2EF; }
@media (max-width: 900px) {
  .st-key-roi_sticky_layout [data-testid="stColumn"]:nth-child(2) { position:static !important; }
  .roi-sec-grid { grid-template-columns:1fr; }
}
@media (max-width: 900px) {
  .mgmt-headline-grid, .mgmt-kpi-grid-4 { grid-template-columns:repeat(2, minmax(0, 1fr)); }
  .mgmt-op-grid { grid-template-columns:1fr; }
}

/* Farmer status chips */
.chip-card { background:#FFFFFF; border:1px solid var(--line); border-radius:16px; padding:1rem 1.1rem; box-shadow:0 3px 12px rgba(15,23,42,0.04); height:100%; display:flex; gap:12px; align-items:flex-start; }
.chip-ico { width:42px; height:42px; border-radius:12px; display:flex; align-items:center; justify-content:center; font-size:1.3rem; flex-shrink:0; }
.chip-title { font-size:0.72rem; font-weight:800; text-transform:uppercase; letter-spacing:.07em; color:var(--muted); }
.chip-status { font-size:1.05rem; font-weight:800; margin-top:2px; }
.chip-tip { font-size:0.84rem; color:#334155; margin-top:3px; line-height:1.4; }

.care-row { margin-top:10px; }
.care-head { display:flex; justify-content:space-between; font-size:0.8rem; font-weight:700; color:#334155; margin-bottom:4px; }
.care-track { width:100%; height:9px; background:#E2E8E4; border-radius:999px; overflow:hidden; }
.care-fill { height:100%; border-radius:999px; }
.countdown-pill { display:inline-flex; align-items:center; gap:6px; background:#FEF3C7; border:1px solid #FDE68A; color:#92400E; font-weight:700; font-size:0.82rem; padding:6px 12px; border-radius:999px; margin-top:10px; }
.countdown-pill.urgent { background:#FEE2E2; border-color:#FECACA; color:#991B1B; }
.next-action { margin-top:12px; font-size:0.88rem; font-weight:800; color:#166534; background:#DCFCE7; border-radius:10px; padding:8px 10px; }
.est-note { font-size:0.72rem; color:var(--muted); margin-top:8px; line-height:1.35; }

/* ---------- Farmer Mode Bento Grid ---------- */
.crate-filter-bar {
  display:flex; align-items:center; justify-content:space-between; flex-wrap:wrap; gap:10px; margin-bottom:8px;
}
.crate-filter-pills { display:inline-flex; align-items:center; gap:6px; flex-wrap:wrap; }
.cf-pill {
  appearance:none; border:1px solid var(--line); background:#FFFFFF; color:#334155;
  font-family:inherit; font-size:0.76rem; font-weight:700; padding:5px 12px; border-radius:999px;
  cursor:pointer; user-select:none; transition:all .14s ease;
}
.cf-pill:hover { border-color:var(--leaf); color:var(--leaf-d); }
.cf-pill.active { background:var(--leaf); border-color:var(--leaf-d); color:#FFFFFF; box-shadow:0 2px 6px rgba(21,128,61,0.18); }
.cf-pill.urgent-pill.active { background:var(--tomato); border-color:#B91C1C; box-shadow:0 2px 6px rgba(220,38,38,0.2); }

.crate-strip {
  display:flex; gap:14px; overflow-x:auto; scroll-snap-type:x mandatory; padding:3px 2px 8px;
  scrollbar-width:thin; scrollbar-color:#CBD5E1 transparent;
}
.crate-card {
  flex:1 1 0; min-width:265px; scroll-snap-align:start; user-select:none;
  background:#FFFFFF; border:1px solid var(--line); border-radius:16px; padding:0.95rem 1.15rem;
  cursor:pointer; box-shadow:0 2px 8px rgba(15,23,42,0.04);
  transition:transform .14s ease, box-shadow .14s ease, border-color .14s ease, background-color .14s ease;
  display:flex; justify-content:space-between; align-items:center; gap:10px;
}
.crate-card:hover { transform:translateY(-2px); border-color:#86EFAC; box-shadow:0 6px 16px rgba(21,128,61,0.10); }
.crate-card.active {
  border:2px solid var(--leaf); background:#F0FDF4;
  box-shadow:0 4px 14px rgba(21,128,61,0.14);
}
.crate-card.urgent {
  border:1.5px solid #DC2626; border-left:5px solid #DC2626; background:#FEF2F2;
}
.crate-card.urgent:hover { border-color:#B91C1C; box-shadow:0 6px 16px rgba(220,38,38,0.14); }
.crate-card.urgent.active {
  border:2px solid #DC2626; border-left:5px solid #B91C1C; background:#FEE2E2;
  box-shadow:0 4px 14px rgba(220,38,38,0.18);
}
.crate-id { font-size:0.7rem; font-weight:800; text-transform:uppercase; letter-spacing:.07em; color:var(--muted); }
.crate-crop { font-size:0.96rem; font-weight:800; color:var(--ink); margin-top:2px; }
.crate-meta { font-family:'JetBrains Mono',monospace; font-variant-numeric:tabular-nums; font-size:0.78rem; color:var(--muted); margin-top:2px; }
.crate-pill { font-size:0.74rem; font-weight:800; padding:4px 10px; border-radius:999px; white-space:nowrap; }

.hero-decision-card {
  background:#FFFFFF; border:1px solid var(--line); border-radius:18px; padding:1.35rem 1.45rem;
  box-shadow:0 4px 16px rgba(15,23,42,0.05); min-height:525px;
  display:flex; flex-direction:column; justify-content:space-between; gap:14px;
}
.micro-roi-box {
  background:#F8FAFC; border:1px solid var(--line); border-radius:14px; padding:0.95rem 1.05rem;
}
.micro-roi-val {
  font-family:'JetBrains Mono',monospace; font-variant-numeric:tabular-nums;
  font-size:1.25rem; font-weight:700; color:var(--ink); margin-top:3px;
}
.micro-roi-gain {
  display:inline-block; margin-top:5px; padding:3px 9px; border-radius:999px;
  background:#DCFCE7; color:#166534; font-size:0.76rem; font-weight:700;
}

.bento-grid-4 {
  display:grid; grid-template-columns:repeat(4, minmax(0, 1fr)); gap:16px; align-items:stretch;
}
.bento-card {
  background:#FFFFFF; border:1px solid var(--line); border-radius:16px; padding:20px 22px 22px 22px;
  box-shadow:0 3px 12px rgba(15,23,42,0.04); height:100%; display:flex; flex-direction:column; justify-content:space-between; gap:12px;
}
/* Direction C+B: Strict Pixel-Level Equal Height, Zero 3D Gap & Generous Bottom Padding (Farmer Mode) */
.st-key-farmer_hero_row [data-testid="stHorizontalBlock"] {
  align-items:stretch !important;
}
.st-key-farmer_hero_row [data-testid="stColumn"] {
  display:flex !important; flex-direction:column !important;
}
.st-key-farmer_hero_row [data-testid="stColumn"] > div,
.st-key-farmer_hero_row [data-testid="stColumn"] > [data-testid="stVerticalBlock"],
.st-key-farmer_hero_row [data-testid="stColumn"] > div > [data-testid="stVerticalBlock"],
.st-key-farmer_hero_row [data-testid="stColumn"] div:has(> .st-key-farmer_snapshot_card),
.st-key-farmer_hero_row [data-testid="stColumn"] div:has(> .st-key-farmer_decision_card),
.st-key-farmer_hero_row [data-testid="stColumn"] div:has(> div > .st-key-farmer_snapshot_card),
.st-key-farmer_hero_row [data-testid="stColumn"] div:has(> div > .st-key-farmer_decision_card) {
  flex:1 1 auto !important; display:flex !important; flex-direction:column !important; height:100% !important;
}
/* Animated AgroCool ring-and-droplet logo on initial page load (matches AgroCool_logo_light_1080p.mp4) */
@media (prefers-reduced-motion: no-preference) {
  @keyframes agLogoRingSpin {
    0% { opacity:0; transform:rotate(-210deg) scale(0.75); }
    65% { opacity:1; transform:rotate(-82deg) scale(1.03); }
    100% { opacity:1; transform:rotate(-90deg) scale(1); }
  }
  @keyframes agLogoDropIn {
    0% { opacity:0; transform:translateY(-9px) scale(0.7); }
    50% { opacity:0; transform:translateY(-9px) scale(0.7); }
    100% { opacity:1; transform:translateY(0) scale(1); }
  }
  .ag-logo-ring {
    transform-origin:24px 24px;
    animation:agLogoRingSpin 0.95s cubic-bezier(0.22,1,0.36,1) both;
  }
  .ag-logo-drop {
    transform-origin:24px 24px;
    animation:agLogoDropIn 1.15s cubic-bezier(0.22,1,0.36,1) both;
  }
}

/* Level 1 Hero Card: PRIMARY DECISION */
.st-key-farmer_decision_card {
  background:#FFFFFF !important; border:2px solid var(--grade-primary, #15803D) !important; border-radius:18px !important;
  padding:20px 24px 24px 24px !important; min-height:420px !important;
  box-shadow:0 12px 30px rgba(15,23,42,0.08), 0 2px 6px rgba(15,23,42,0.04), inset 0 1px 0 rgba(255,255,255,0.9) !important;
  flex:1 1 auto !important; height:100% !important; display:flex !important; flex-direction:column !important;
}
/* Level 2 Supporting Cards */
.st-key-farmer_snapshot_card,
.st-key-farmer_roi_card {
  background:#FFFFFF !important; border:1px solid #E2E8E4 !important; border-radius:18px !important;
  padding:20px 24px 24px 24px !important;
  box-shadow:0 2px 8px rgba(15,23,42,0.035), inset 0 1px 0 rgba(255,255,255,0.9) !important;
}
.st-key-farmer_snapshot_card {
  flex:1 1 auto !important; height:100% !important; min-height:420px !important; display:flex !important; flex-direction:column !important;
}
.st-key-farmer_snapshot_card > [data-testid="stVerticalBlock"] {
  flex:1 1 auto !important; display:flex !important; flex-direction:column !important; justify-content:space-between !important; gap:0.75rem !important; padding-bottom:6px !important;
}
.st-key-farmer_snapshot_card iframe,
.st-key-farmer_snapshot_card [data-testid="stElementContainer"]:has(iframe) {
  margin-bottom:0 !important; padding-bottom:0 !important; display:block !important;
}
.st-key-farmer_decision_card > [data-testid="stVerticalBlock"] {
  flex:1 1 auto !important; display:flex !important; flex-direction:column !important; justify-content:space-between !important; gap:0.75rem !important; padding-bottom:6px !important;
}
.st-key-farmer_roi_card > [data-testid="stVerticalBlock"] {
  gap:0.65rem !important; padding-bottom:6px !important;
}
.st-key-farmer_snapshot_card [data-testid="stMarkdownContainer"] > p:last-child,
.st-key-farmer_decision_card [data-testid="stMarkdownContainer"] > p:last-child,
.st-key-farmer_roi_card [data-testid="stMarkdownContainer"] > p:last-child {
  margin-bottom:0 !important;
}

/* Equal-height 3-card bottom strip (CONTROL PANEL | MAINTENANCE PANEL | SOLAR & BATTERY) */
.st-key-farmer_bottom_row [data-testid="stHorizontalBlock"] {
  align-items:stretch !important;
}
.st-key-farmer_bottom_row [data-testid="stColumn"] {
  display:flex !important; flex-direction:column !important;
}
.st-key-farmer_bottom_row [data-testid="stColumn"] > div,
.st-key-farmer_bottom_row [data-testid="stColumn"] > div > [data-testid="stVerticalBlock"],
.st-key-farmer_bottom_row [data-testid="stColumn"] [data-testid="stElementContainer"]:has(.st-key-farmer_bento_0),
.st-key-farmer_bottom_row [data-testid="stColumn"] [data-testid="stElementContainer"]:has(.st-key-farmer_bento_1),
.st-key-farmer_bottom_row [data-testid="stColumn"] [data-testid="stElementContainer"]:has(.st-key-farmer_bento_2),
.st-key-farmer_bottom_row [data-testid="stColumn"] [data-testid="stVerticalBlockBorderWrapper"]:has(.st-key-farmer_bento_0),
.st-key-farmer_bottom_row [data-testid="stColumn"] [data-testid="stVerticalBlockBorderWrapper"]:has(.st-key-farmer_bento_1),
.st-key-farmer_bottom_row [data-testid="stColumn"] [data-testid="stVerticalBlockBorderWrapper"]:has(.st-key-farmer_bento_2) {
  flex:1 1 auto !important; display:flex !important; flex-direction:column !important; height:100% !important;
}
.st-key-farmer_bento_0,
.st-key-farmer_bento_1,
.st-key-farmer_bento_2 {
  flex:1 1 auto !important; height:100% !important; min-height:242px !important; background:#FFFFFF !important;
  border:1px solid #E2E8E4 !important; border-radius:16px !important;
  padding:20px 24px 26px 24px !important;
  box-shadow:0 2px 8px rgba(15,23,42,0.035), inset 0 1px 0 rgba(255,255,255,0.9) !important;
  display:flex !important; flex-direction:column !important;
}
.st-key-farmer_bento_0 > [data-testid="stVerticalBlock"],
.st-key-farmer_bento_1 > [data-testid="stVerticalBlock"],
.st-key-farmer_bento_2 > [data-testid="stVerticalBlock"] {
  flex:1 1 auto !important; display:flex !important; flex-direction:column !important;
  gap:14px !important; padding-bottom:4px !important;
}
.st-key-farmer_bento_foot_0,
.st-key-farmer_bento_foot_1,
.st-key-farmer_bento_foot_2 {
  margin-top:auto !important; padding-top:12px !important; padding-bottom:0 !important; border-top:1px solid #E2E8E4 !important;
}
.st-key-farmer_bento_foot_0 > [data-testid="stVerticalBlock"],
.st-key-farmer_bento_foot_1 > [data-testid="stVerticalBlock"],
.st-key-farmer_bento_foot_2 > [data-testid="stVerticalBlock"] {
  gap:8px !important; padding-bottom:0 !important;
}
[data-testid="stPopoverBody"] {
  min-width:280px !important;
}
/* Soft tonal pill buttons inside Farmer Mode bottom panels */
.st-key-farmer_bottom_row [data-testid="stPopover"] > button {
  min-height:38px !important; padding:5px 14px !important; font-size:0.80rem !important;
  border-radius:999px !important; background:#F1F5F3 !important; color:#0F172A !important;
  border:1px solid #E2E8E4 !important; box-shadow:none !important;
  transition:transform 180ms ease, background-color 180ms ease, box-shadow 180ms ease, border-color 180ms ease !important;
}
.st-key-farmer_bottom_row [data-testid="stPopover"] > button p {
  color:#0F172A !important; font-size:0.80rem !important; font-weight:700 !important;
}
.st-key-farmer_bottom_row [data-testid="stPopover"] > button:hover {
  transform:translateY(-1px) !important; background:#E2EAE4 !important; border-color:#CBD5E1 !important;
  color:#0F172A !important; filter:none !important; box-shadow:0 4px 10px rgba(15,23,42,0.06) !important;
}
.st-key-farmer_bottom_row [data-testid="stPopover"] > button:hover p {
  color:#0F172A !important;
}
.st-key-inputstrip [data-testid="stPopover"] > button,
.st-key-roi_add_crop_btn [data-testid="stPopover"] > button,
.st-key-mgmt_reset_btn button {
  min-height:38px !important; padding:5px 12px !important; font-size:0.78rem !important;
  border-radius:10px !important; background:#F8FAFC !important; color:#0F172A !important;
  border:1px solid #CBD5E1 !important; box-shadow:0 1px 2px rgba(15,23,42,0.05) !important;
}
.st-key-inputstrip [data-testid="stPopover"] > button p,
.st-key-roi_add_crop_btn [data-testid="stPopover"] > button p,
.st-key-mgmt_reset_btn button p {
  color:#0F172A !important; font-size:0.78rem !important; font-weight:700 !important;
}
.st-key-inputstrip [data-testid="stPopover"] > button:hover,
.st-key-roi_add_crop_btn [data-testid="stPopover"] > button:hover,
.st-key-mgmt_reset_btn button:hover {
  border-color:var(--leaf) !important; background:#F0FDF4 !important; color:var(--leaf-d) !important; filter:none !important;
}
.st-key-inputstrip [data-testid="stPopover"] > button:hover p,
.st-key-roi_add_crop_btn [data-testid="stPopover"] > button:hover p,
.st-key-mgmt_reset_btn button:hover p {
  color:var(--leaf-d) !important;
}

/* Farmer Mode 4-stage Banana Reference Cards (full color, 75% opacity inactive, NO grayscale, single border) */
.ripeness-strip {
  display:grid; grid-template-columns:repeat(4, minmax(0, 1fr)); gap:8px; margin-top:8px;
}
.ripeness-tile {
  position:relative; background:#FFFFFF; border:1px solid #E2E8E4; border-radius:12px; padding:10px 8px 9px;
  display:flex; flex-direction:column; align-items:center; text-align:center; gap:4px;
  transition:border-color 220ms ease, background-color 220ms ease, opacity 220ms ease;
}
.ripeness-tile.inactive {
  opacity:0.75;
}
.ripeness-tile.inactive .ripeness-vis {
  filter:none !important; opacity:1;
}
.ripeness-tile.active {
  opacity:1; background:#FFFFFF; border:2px solid #15803D;
}
.ripeness-vis {
  width:64px; height:42px; display:flex; align-items:center; justify-content:center; padding:3px;
  border:none !important; outline:none !important; box-shadow:none !important;
}
.ripeness-vis img, .ripeness-vis svg {
  max-width:100%; max-height:100%; object-fit:contain; filter:none !important; box-shadow:none !important; border:none !important;
}
.ripeness-now {
  font-size:0.8125rem; font-weight:700; color:#166534; background:#DCFCE7; border-radius:999px; padding:1px 8px; line-height:1.25;
}
.ripeness-grade {
  font-size:0.8125rem; font-weight:800; color:#334155; line-height:1.15;
}
.ripeness-label {
  font-size:0.8125rem; font-weight:600; color:#475569; line-height:1.15;
}
.st-key-farmer_earnings_card {
  background:#FFFFFF !important; border:1px solid #E2E8E4 !important; border-radius:16px !important;
  padding:20px 22px 22px 22px !important;
  box-shadow:0 2px 8px rgba(15,23,42,0.035), inset 0 1px 0 rgba(255,255,255,0.9) !important;
}
.farmer-footer-slogan {
  text-align:center; color:#475569; font-size:13px; margin:20px 0 8px 0; letter-spacing:0.01em;
}
.farmer-footer-slogan strong {
  color:#0F172A; font-weight:700;
}
.solar-strip-card {
  background:#FFFFFF; border:1px solid #E2E8E4; border-radius:14px; padding:12px 20px; margin-top:12px;
  box-shadow:0 2px 8px rgba(15,23,42,0.035), inset 0 1px 0 rgba(255,255,255,0.9);
  display:flex; align-items:center; justify-content:space-between; flex-wrap:wrap; gap:14px; min-height:54px;
}
.care-fill { transition:width 450ms ease, background-color 220ms ease; }
.ring-arc { transition:stroke-dashoffset 450ms ease, stroke 220ms ease; }

@media (prefers-reduced-motion: no-preference) {
  @keyframes ledHaloGreen {
    0%, 100% { box-shadow:0 0 0 0 rgba(21,128,61,0.42); }
    50% { box-shadow:0 0 0 6px rgba(21,128,61,0.0); }
  }
  @keyframes ledHaloAmber {
    0%, 100% { box-shadow:0 0 0 0 rgba(217,119,6,0.45); }
    50% { box-shadow:0 0 0 6px rgba(217,119,6,0.0); }
  }
  @keyframes ledHaloRed {
    0%, 100% { box-shadow:0 0 0 0 rgba(220,38,38,0.48); }
    50% { box-shadow:0 0 0 6px rgba(220,38,38,0.0); }
  }
  .crate-led-green { animation:ledHaloGreen 2.6s ease-in-out infinite; }
  .crate-led-amber { animation:ledHaloAmber 2.6s ease-in-out infinite; }
  .crate-led-red { animation:ledHaloRed 2.6s ease-in-out infinite; }
  .live-dot-pulse { animation:ledHaloGreen 2.4s ease-in-out infinite; }
}
@media (prefers-reduced-motion: reduce) {
  .crate-led-green, .crate-led-amber, .crate-led-red, .live-dot-pulse { animation:none !important; }
  .care-fill, .ring-arc, .ripeness-tile { transition:none !important; }
}
/* Uniform generous padding & balanced rhythm on all 5 Management ROI KPI cards and cashflow card */
[class*="st-key-roi_kpi_card_"] {
  background:#FFFFFF !important; border:1px solid var(--line) !important; border-radius:16px !important;
  padding:18px 20px 20px 20px !important; min-height:128px !important;
  box-shadow:0 3px 12px rgba(15,23,42,0.04) !important;
}
[class*="st-key-roi_kpi_card_"] > [data-testid="stVerticalBlock"] {
  gap:4px !important;
}
.st-key-roi_cash_card,
.st-key-hw_formula_card {
  background:#FFFFFF !important; border:1px solid var(--line) !important; border-radius:16px !important;
  padding:18px 20px 18px 20px !important; box-shadow:0 3px 12px rgba(15,23,42,0.04) !important;
}
.st-key-mcycle_eng_card {
  padding:4px 2px 6px 2px !important;
}
.st-key-mcycle_eng_card [data-testid="stCheckbox"],
.st-key-mcycle_eng_card [data-testid="stToggle"] {
  background:transparent !important; border:none !important; box-shadow:none !important; padding:0 !important;
}
.bento-footer-div {
  border-top:1px solid #E2E8E4; padding-top:12px; margin-top:4px;
}
.est-pill {
  display:inline-block; font-size:0.65rem; font-weight:800; text-transform:uppercase; letter-spacing:.05em;
  background:#F1F5F9; color:#475569; border:1px solid #E2E8E4; border-radius:999px; padding:1px 7px; margin-left:6px;
}
.st-key-farmer_reset_ml_btn button {
  min-height:28px !important; padding:2px 10px !important; font-size:0.72rem !important; border-radius:999px !important;
  background:#FEF3C7 !important; color:#92400E !important; border:1px solid #F59E0B !important; box-shadow:none !important;
}
.st-key-farmer_reset_ml_btn button p { color:#92400E !important; font-size:0.72rem !important; font-weight:800 !important; }
.st-key-farmer_reset_ml_btn button:hover { background:#FDE68A !important; filter:none !important; }
.bento-val { font-family:'JetBrains Mono',monospace; font-variant-numeric:tabular-nums; font-size:1.45rem; font-weight:700; color:var(--ink); line-height:1.15; }
.rh-zone-wrap { margin:6px 0 4px; }
.rh-zone-bar {
  position:relative; height:10px; border-radius:999px; display:flex; overflow:visible;
  background:linear-gradient(90deg, #FDE68A 0%, #FDE68A 59%, #22C55E 60%, #22C55E 84%, #FCA5A5 85%, #FCA5A5 100%);
}
.rh-marker {
  position:absolute; top:50%; width:14px; height:14px; border-radius:50%; background:#0F172A;
  border:2.5px solid #FFFFFF; box-shadow:0 1px 4px rgba(15,23,42,0.35); transform:translate(-50%, -50%);
}
.rh-zone-labels { display:flex; justify-content:space-between; font-size:0.66rem; font-weight:700; color:var(--muted); margin-top:5px; }

/* Impact strip + deep-dive cards */
.impact-head { display:flex; justify-content:space-between; align-items:center; gap:10px; flex-wrap:wrap; margin:0.4rem 0 0.5rem; }
.impact-title { font-family:'Plus Jakarta Sans',sans-serif; font-size:1.12rem; font-weight:800; letter-spacing:-0.01em; color:var(--ink); }
.impact-badge { background:var(--tomato); color:#FFFFFF; font-size:0.72rem; font-weight:800; padding:3px 10px; border-radius:999px; }
.impact-grid { display:grid; grid-template-columns:repeat(3,1fr); gap:12px; }
.impact-tile { background:#FFFFFF; border:1px solid var(--line); border-radius:16px; padding:1rem 1.15rem; box-shadow:0 3px 12px rgba(15,23,42,0.04); }
.impact-num { font-family:'JetBrains Mono',monospace; font-variant-numeric:tabular-nums; font-size:clamp(1.55rem,3.8vw,2.0rem); font-weight:700; color:var(--leaf); line-height:1.1; }
.impact-lab { font-size:0.74rem; font-weight:800; text-transform:uppercase; letter-spacing:.06em; color:var(--muted); margin-bottom:4px; }
.impact-sub { font-size:0.8rem; color:#334155; margin-top:4px; }

.climate-banner { background:linear-gradient(135deg,var(--leaf-d) 0%,var(--leaf) 100%); color:#FFFFFF; border-radius:16px; padding:1.1rem 1.35rem; margin:0.9rem 0; display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:12px; box-shadow:0 8px 20px rgba(21,128,61,0.18); }
.climate-banner strong { color:#FDE68A; }
.sec-title { font-family:'Plus Jakarta Sans',sans-serif; font-size:1.1rem; font-weight:800; letter-spacing:-0.01em; color:var(--ink); margin:0.9rem 0 0.5rem; }

/* Management input strip */
.st-key-inputstrip { background:#FFFFFF; border:1px solid var(--line); border-radius:16px; padding:0.8rem 1rem 0.4rem; box-shadow:0 3px 12px rgba(15,23,42,0.04); margin-bottom:0.9rem; }
.st-key-inputstrip label p, .st-key-farmer_inputs label p { font-size:0.74rem; font-weight:800; text-transform:uppercase; letter-spacing:.06em; color:var(--muted); }

/* ---------- Responsive ---------- */
@media (max-width:1024px) {
  .ag-navbar { gap:8px; padding:10px 12px; }
  .bento-grid-4 { grid-template-columns:repeat(2, minmax(0, 1fr)); }
}
@media (max-width:760px) {
  .bento-grid-4 { grid-template-columns:1fr; }
  .ag-navbar { flex-direction:column; align-items:stretch; padding:12px 10px 10px; border-radius:15px; gap:8px; }
  #agNavTrack { width:100%; overflow-x:auto; -webkit-overflow-scrolling:touch; scrollbar-width:none; display:flex; }
  #agNavTrack::-webkit-scrollbar { display:none; }
  .nav-item { padding:7px 12px; font-size:0.8rem; }
  .ag-nav-right { width:100%; justify-content:space-between; gap:6px; }
  #agModeTrack { flex:1; display:flex; }
  #agModeTrack .mode-item { flex:1; text-align:center; padding:8px 6px; font-size:0.78rem; }
  .qa-label, .cmd-label, .cmd-kbd { display:none; }
  .qa-btn, .cmd-trigger { padding:9px 12px; }
  .qa-panel { position:fixed; left:10px; right:10px; top:auto; bottom:12px; width:auto; }
  .farmer-card { padding:1.05rem 1.15rem; border-radius:16px; margin-bottom:10px; }
  .impact-grid { grid-template-columns:1fr; }
  .grade-badge-lg { width:60px; height:60px; }
}
</style>
"""


def inject_theme_css() -> None:
    st.markdown(THEME_CSS, unsafe_allow_html=True)


# ============================================================================
# 4. NAVBAR (single row of sliding pills + Quick Actions dropdown)
# ============================================================================
CONTROLLER_JS = r"""
<script>
/* state: __STATE__ */
(function () {
  var win = window.parent;
  var doc = win.document;

  // Keep palette items fresh on window.parent
  win._agCmdItems = __CMD_JSON__;

  function installParentRuntime(RUNTIME_VERSION) {
    var win = window;
    var doc = document;
    win._agRuntimeVer = RUNTIME_VERSION;
    win._agPillMem = win._agPillMem || {};
    var SPRING = 'transform .32s cubic-bezier(0.34,1.56,0.64,1), width .32s cubic-bezier(0.34,1.56,0.64,1)';
    var aborter = new AbortController();
    var sig = aborter.signal;

    win._agFire = function (action) {
      var btn = doc.querySelector('.st-key-act_' + action + ' button');
      if (btn) btn.click();
    };

    function measureTarget(track, targetEl) {
      var tr = track.getBoundingClientRect();
      var ar = targetEl.getBoundingClientRect();
      if (!ar.width) return null;
      return { x: ar.left - tr.left + track.scrollLeft - 4, w: ar.width };
    }

    function applyPill(pill, x, w, animate) {
      pill.style.transition = animate ? SPRING : 'none';
      pill.style.width = w + 'px';
      pill.style.transform = 'translateX(' + x + 'px)';
      if (!animate) { void pill.offsetWidth; pill.style.transition = SPRING; }
    }

    function syncTrack(trackId, pillId, activeSel) {
      var track = doc.getElementById(trackId);
      var pill = doc.getElementById(pillId);
      if (!track || !pill) return;
      var active = track.querySelector(activeSel);
      if (!active) return;
      var next = measureTarget(track, active);
      if (!next) return;
      var prev = win._agPillMem[pillId];

      if (!pill.dataset.agReady) {
        pill.dataset.agReady = '1';
        if (prev && (Math.abs(prev.x - next.x) > 1.5 || Math.abs(prev.w - next.w) > 1.5)) {
          applyPill(pill, prev.x, prev.w, false);
          win.requestAnimationFrame(function () {
            applyPill(pill, next.x, next.w, true);
          });
        } else {
          applyPill(pill, next.x, next.w, false);
        }
      } else if (!prev || Math.abs(prev.x - next.x) > 0.5 || Math.abs(prev.w - next.w) > 0.5) {
        applyPill(pill, next.x, next.w, true);
      }
      win._agPillMem[pillId] = next;
    }

    win._agSync = function () {
      syncTrack('agNavTrack', 'agNavPill', '.nav-item.active');
      syncTrack('agModeTrack', 'agModePill', '.mode-item.active');
    };

    function optimisticSlide(clickedEl, action) {
      var navTrack = doc.getElementById('agNavTrack');
      var modeTrack = doc.getElementById('agModeTrack');
      if (navTrack && navTrack.contains(clickedEl)) {
        navTrack.querySelectorAll('.nav-item').forEach(function (el) { el.classList.toggle('active', el === clickedEl); });
        var m = measureTarget(navTrack, clickedEl);
        var pill = doc.getElementById('agNavPill');
        if (m && pill) { pill.dataset.agReady = '1'; applyPill(pill, m.x, m.w, true); win._agPillMem.agNavPill = m; }
      } else if (modeTrack && modeTrack.contains(clickedEl)) {
        modeTrack.querySelectorAll('.mode-item').forEach(function (el) { el.classList.toggle('active', el === clickedEl); });
        var m2 = measureTarget(modeTrack, clickedEl);
        var pill2 = doc.getElementById('agModePill');
        if (m2 && pill2) { pill2.dataset.agReady = '1'; applyPill(pill2, m2.x, m2.w, true); win._agPillMem.agModePill = m2; }
        if (action === 'mode_farmer' && navTrack) {
          var ov = navTrack.querySelector('[data-ag-action="nav_overview"]');
          if (ov) {
            navTrack.querySelectorAll('.nav-item').forEach(function (el) { el.classList.toggle('active', el === ov); });
            var nm = measureTarget(navTrack, ov);
            var np = doc.getElementById('agNavPill');
            if (nm && np) { np.dataset.agReady = '1'; applyPill(np, nm.x, nm.w, true); win._agPillMem.agNavPill = nm; }
          }
        }
      }
    }

    if (!doc.getElementById('agCmdStyles')) {
      var st = doc.createElement('style');
      st.id = 'agCmdStyles';
      st.textContent = [
        '#agCmdBackdrop{position:fixed;inset:0;z-index:99999;background:rgba(15,23,42,0.34);backdrop-filter:blur(6px);-webkit-backdrop-filter:blur(6px);display:none;align-items:flex-start;justify-content:center;padding-top:11vh;}',
        '#agCmdBackdrop.open{display:flex;}',
        '#agCmdModal{width:min(580px,92vw);background:#FFFFFF;border:1px solid #E2E8E4;border-radius:16px;box-shadow:0 24px 60px rgba(15,23,42,0.22);overflow:hidden;font-family:"Plus Jakarta Sans",-apple-system,sans-serif;}',
        '#agCmdInputWrap{display:flex;align-items:center;gap:10px;padding:14px 18px;border-bottom:1px solid #E2E8E4;}',
        '#agCmdInput{flex:1;border:none;outline:none;font-size:16px;font-family:inherit;color:#0F172A;background:transparent;}',
        '#agCmdList{max-height:360px;overflow-y:auto;padding:8px;}',
        '.cmd-row{display:flex;align-items:center;gap:12px;padding:10px 12px;border-radius:11px;cursor:pointer;color:#0F172A;}',
        '.cmd-row.sel,.cmd-row:hover{background:#ECFDF5;}',
        '.cmd-row-ico{width:34px;height:34px;border-radius:9px;background:#F1F5F3;border:1px solid #E2E8E4;display:flex;align-items:center;justify-content:center;font-size:1rem;flex-shrink:0;}',
        '.cmd-row-title{font-size:0.88rem;font-weight:800;}',
        '.cmd-row-desc{font-size:0.76rem;color:#475569;}',
        '.cmd-row mark{background:#DCFCE7;color:#166534;border-radius:3px;padding:0 2px;}',
        '#agCmdFooter{padding:8px 16px;background:#F6F8F7;border-top:1px solid #E2E8E4;font-size:0.72rem;color:#475569;display:flex;justify-content:space-between;}'
      ].join('');
      doc.head.appendChild(st);
    }

    var backdrop = doc.getElementById('agCmdBackdrop');
    if (!backdrop) {
      backdrop = doc.createElement('div');
      backdrop.id = 'agCmdBackdrop';
      backdrop.innerHTML =
        '<div id="agCmdModal" role="dialog" aria-modal="true">' +
          '<div id="agCmdInputWrap"><span>🔍</span>' +
            '<input id="agCmdInput" type="text" placeholder="Jump to a view, mode, 3D camera, ROI or weights..." autocomplete="off" />' +
            '<span style="font-size:0.72rem;color:#94A3B8;font-family:monospace;">ESC</span></div>' +
          '<div id="agCmdList"></div>' +
          '<div id="agCmdFooter"><span>↑↓ Navigate · ↵ Select · ESC Close</span><span>AgroCool Quick Command</span></div>' +
        '</div>';
      doc.body.appendChild(backdrop);
    }

    var inputEl = doc.getElementById('agCmdInput');
    var listEl = doc.getElementById('agCmdList');
    var filtered = [];
    var selIdx = 0;

    function escRegex(str) { return str.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'); }
    function highlight(text, q) {
      if (!q) return text;
      return text.replace(new RegExp('(' + escRegex(q) + ')', 'ig'), '<mark>$1</mark>');
    }
    function closePalette() { backdrop.classList.remove('open'); }
    function runItem(item) { closePalette(); if (item) win._agFire(item.action); }
    function renderList() {
      var items = win._agCmdItems || [];
      var q = (inputEl.value || '').trim();
      var ql = q.toLowerCase();
      filtered = items.filter(function (it) {
        return !ql || it.title.toLowerCase().includes(ql) || it.desc.toLowerCase().includes(ql);
      });
      if (selIdx >= filtered.length) selIdx = 0;
      if (!filtered.length) {
        listEl.innerHTML = '<div style="padding:18px;text-align:center;color:#6B7A70;font-size:0.85rem;">No matching actions</div>';
        return;
      }
      listEl.innerHTML = filtered.map(function (it, idx) {
        return '<div class="cmd-row ' + (idx === selIdx ? 'sel' : '') + '" data-idx="' + idx + '">' +
          '<div class="cmd-row-ico">' + it.icon + '</div><div>' +
          '<div class="cmd-row-title">' + highlight(it.title, q) + '</div>' +
          '<div class="cmd-row-desc">' + highlight(it.desc, q) + '</div></div></div>';
      }).join('');
      listEl.querySelectorAll('.cmd-row').forEach(function (row) {
        row.onclick = function () { runItem(filtered[parseInt(row.dataset.idx, 10)]); };
      });
    }

    win._agOpenPalette = function () {
      backdrop.classList.add('open');
      inputEl.value = '';
      selIdx = 0;
      renderList();
      win.setTimeout(function () { inputEl.focus(); }, 20);
    };

    backdrop.addEventListener('click', function (e) { if (e.target === backdrop) closePalette(); }, { signal: sig });
    inputEl.addEventListener('input', function () { selIdx = 0; renderList(); }, { signal: sig });
    inputEl.addEventListener('keydown', function (e) {
      var n = Math.max(1, filtered.length);
      if (e.key === 'ArrowDown') { e.preventDefault(); selIdx = (selIdx + 1) % n; renderList(); }
      else if (e.key === 'ArrowUp') { e.preventDefault(); selIdx = (selIdx - 1 + n) % n; renderList(); }
      else if (e.key === 'Enter') { e.preventDefault(); runItem(filtered[selIdx]); }
      else if (e.key === 'Escape') { e.preventDefault(); closePalette(); }
    }, { signal: sig });

    doc.addEventListener('click', function (e) {
      var panel = doc.getElementById('agQaPanel');
      if (e.target.closest('[data-ag-qa-toggle]')) {
        e.preventDefault();
        if (panel) panel.classList.toggle('open');
        return;
      }
      var act = e.target.closest('[data-ag-action]');
      if (act) {
        e.preventDefault();
        e.stopPropagation();
        if (panel) panel.classList.remove('open');
        var actionName = act.getAttribute('data-ag-action');
        optimisticSlide(act, actionName);
        win.requestAnimationFrame(function () {
          win.setTimeout(function () { win._agFire(actionName); }, 18);
        });
        return;
      }
      if (e.target.closest('[data-ag-cmd-open]')) {
        e.preventDefault();
        win._agOpenPalette();
        return;
      }
      if (panel && !e.target.closest('#agQaWrap')) panel.classList.remove('open');
    }, { capture: true, signal: sig });

    doc.addEventListener('keydown', function (e) {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        if (backdrop.classList.contains('open')) closePalette();
        else win._agOpenPalette();
      }
    }, { signal: sig });

    win.addEventListener('resize', function () {
      win._agPillMem = {};
      ['agNavPill', 'agModePill'].forEach(function (id) {
        var el = doc.getElementById(id);
        if (el) el.dataset.agReady = '1';
      });
      win._agSync();
    }, { signal: sig });

    var obs = new MutationObserver(function () {
      var np = doc.getElementById('agNavPill');
      var mp = doc.getElementById('agModePill');
      var nt = doc.getElementById('agNavTrack');
      var mt = doc.getElementById('agModeTrack');
      var navDirty = nt && nt.dataset.agSynced !== nt.dataset.active;
      var modeDirty = mt && mt.dataset.agSynced !== mt.dataset.active;
      if ((np && !np.dataset.agReady) || (mp && !mp.dataset.agReady) || navDirty || modeDirty) {
        if (nt) nt.dataset.agSynced = nt.dataset.active || '';
        if (mt) mt.dataset.agSynced = mt.dataset.active || '';
        win._agSync();
      }
    });
    obs.observe(doc.body, { childList: true, subtree: true, attributes: true, attributeFilter: ['class', 'data-active'] });

    win._agRunCountups = function () {
      var nodes = doc.querySelectorAll('[data-countup="true"]');
      nodes.forEach(function (el, idx) {
        if (el.dataset.counted === '1') return;
        el.dataset.counted = '1';
        var target = parseFloat(el.dataset.target || '0');
        var decimals = parseInt(el.dataset.decimals || '1', 10);
        var prefix = el.dataset.prefix || '';
        var suffix = el.dataset.suffix || '';
        var comma = el.dataset.comma === '1';
        var startTs = win.performance.now() + idx * 60;
        function fmt(v) {
          var fixed = v.toFixed(decimals);
          if (!comma) return prefix + fixed + suffix;
          var parts = fixed.split('.');
          parts[0] = parts[0].replace(/\B(?=(\d{3})+(?!\d))/g, ',');
          return prefix + parts.join('.') + suffix;
        }
        function tick(now) {
          if (now < startTs) { el.textContent = fmt(0); win.requestAnimationFrame(tick); return; }
          var p = Math.min(1, (now - startTs) / 750);
          el.textContent = fmt(target * (1 - Math.pow(1 - p, 3)));
          if (p < 1) win.requestAnimationFrame(tick); else el.textContent = fmt(target);
        }
        win.requestAnimationFrame(tick);
      });
    };

    win._agCleanup = function () {
      aborter.abort();
      obs.disconnect();
    };

    if (doc.fonts && doc.fonts.ready) { doc.fonts.ready.then(function () { win._agSync(); }); }
  }

  var RUNTIME_VER = 'v5';
  if (win._agRuntimeVer !== RUNTIME_VER) {
    if (typeof win._agCleanup === 'function') {
      try { win._agCleanup(); } catch (_) {}
    }
    var oldScript = doc.getElementById('agParentRuntime');
    if (oldScript) oldScript.remove();

    var s = doc.createElement('script');
    s.id = 'agParentRuntime';
    s.textContent = '(' + installParentRuntime.toString() + ')(' + JSON.stringify(RUNTIME_VER) + ');';
    doc.head.appendChild(s);
  }

  if (win._agSync) {
    win._agSync();
    win.setTimeout(win._agSync, 40);
    win.setTimeout(win._agSync, 180);
  }
  if (__ANIMATE__ && win._agRunCountups) {
    win.setTimeout(win._agRunCountups, 30);
  }
})();
</script>
"""


LOGO_SVG_32 = (
    '<svg width="32" height="32" viewBox="0 0 48 48" fill="none" aria-label="AgroCool Bio-Vault">'
    '<g class="ag-logo-ring" transform="rotate(-90 24 24)" stroke-width="4.5" stroke-linecap="round">'
    '<circle cx="24" cy="24" r="17" pathLength="100" stroke="#15803D" stroke-dasharray="17 83"/>'
    '<circle cx="24" cy="24" r="17" pathLength="100" stroke="#15803D" stroke-dasharray="17 83" stroke-dashoffset="-25"/>'
    '<circle cx="24" cy="24" r="17" pathLength="100" stroke="#15803D" stroke-dasharray="17 83" stroke-dashoffset="-50"/>'
    '<circle cx="24" cy="24" r="17" pathLength="100" stroke="#0F766E" stroke-opacity=".5" stroke-dasharray="17 83" stroke-dashoffset="-75"/>'
    '</g><path class="ag-logo-drop" d="M24 14c-5 6-7 9-7 12.5a7 7 0 0014 0C31 23 29 20 24 14z" fill="#0F766E"/></svg>'
)


def render_navbar(active_nav: str, view_mode: str, animate_now: bool, heatwave: bool) -> None:
    is_mgmt = view_mode == "management"
    nav_track_html = ""
    if is_mgmt:
        nav_links = "".join(
            f'<button type="button" class="nav-item {"active" if key == active_nav else ""}" data-ag-action="nav_{key}">{label}</button>'
            for key, label in NAV_ITEMS
        )
        nav_track_html = f'<div class="spring-track" id="agNavTrack" data-active="{active_nav}"><div class="spring-pill" id="agNavPill"></div>{nav_links}</div>'

    farmer_cls = "active" if view_mode == "farmer" else ""
    mgmt_cls = "active" if is_mgmt else ""
    search_btn_html = (
        '<button type="button" class="cmd-trigger" data-ag-cmd-open="1" title="Quick search (Ctrl+K)">'
        '<span class="cmd-label">Search</span><span class="cmd-kbd">Ctrl K</span></button>'
        if is_mgmt else ""
    )

    navbar_html = (
        f'<div class="ag-nav-wrap" id="agNavWrap">'
        f'<div class="ag-navbar">'
        f'<div class="ag-brand" data-ag-action="nav_overview" role="button" tabindex="0" style="cursor:pointer;">'
        f'<div class="ag-logo">{LOGO_SVG_32}</div>'
        f'<div><div class="ag-brand-name">AgroCool<span class="ag-brand-sub"> Bio-Vault</span></div>'
        f'<div class="ag-brand-tag">Chill the harvest, <strong style="color:#15803D; font-weight:700;">grow the profit</strong></div></div>'
        f'</div>'
        f'<div class="ag-nav-right">'
        f'<div class="spring-track" id="agModeTrack" data-active="{view_mode}"><div class="spring-pill" id="agModePill"></div>'
        f'<button type="button" class="mode-item {farmer_cls}" data-ag-action="mode_farmer">Farmer</button>'
        f'<button type="button" class="mode-item {mgmt_cls}" data-ag-action="mode_management">Management</button></div>'
        f'{search_btn_html}'
        f'</div></div>'
        f'{f"<div class=ag-subnav-row>{nav_track_html}</div>" if nav_track_html else ""}'
        f'</div>'
    )
    st.markdown(navbar_html, unsafe_allow_html=True)

    js = (
        CONTROLLER_JS
        .replace("__CMD_JSON__", json.dumps(PALETTE_ITEMS))
        .replace("__ANIMATE__", "true" if animate_now else "false")
        .replace("__STATE__", f"{view_mode}:{active_nav}:{int(heatwave)}:{int(animate_now)}")
    )
    with st.container(key="agctrl"):
        embed_html(js, height=1)


# ============================================================================
# 5. CARD + CHART HELPERS
# ============================================================================
def animated_number_span(
    value: float,
    *,
    decimals: int = 1,
    prefix: str = "",
    suffix: str = "",
    comma: bool = False,
    animate_now: bool = False,
) -> str:
    formatted = f"{value:,.{decimals}f}" if comma else f"{value:.{decimals}f}"
    display = f"{prefix}{formatted}{suffix}"
    if not animate_now:
        return display
    return (
        f'<span data-countup="true" data-target="{value:.4f}" data-decimals="{decimals}" '
        f'data-prefix="{prefix}" data-suffix="{suffix}" data-comma="{"1" if comma else "0"}">{display}</span>'
    )


def render_kpi_card(
    *,
    label: str,
    value_html: str,
    badge_text: str = "",
    badge_cls: str = "badge-slate",
    icon: str,
    icon_bg: str,
    animate_now: bool = False,
    stagger_idx: int = 0,
    tooltip: str = "",
    subtitle_html: str = "",
    extra_html: str = "",
    badge_html: str = "",
) -> str:
    anim_cls = "awake-card" if animate_now else ""
    anim_style = f"animation-delay:{stagger_idx * 60}ms;" if animate_now else ""
    tip_esc = (
        tooltip.replace("&", "&amp;").replace('"', "&quot;").replace("<", "&lt;").replace(">", "&gt;")
        if tooltip else ""
    )
    tip_el = f'<span class="kpi-tip" tabindex="0" data-tip="{tip_esc}" aria-label="Info">?</span>' if tip_esc else ""
    badge_block = badge_html if badge_html else (f'<span class="kpi-badge {badge_cls}">{badge_text}</span>' if badge_text else "")
    sub_block = f'<div class="kpi-sub">{subtitle_html}</div>' if subtitle_html else ""
    return (
        f'<div class="kpi-card {anim_cls}" style="{anim_style}">'
        f'<div class="kpi-top"><span class="kpi-label">{label}</span>'
        f'<span class="kpi-top-right">{tip_el}<span class="kpi-icon" style="background:{icon_bg};">{icon}</span></span></div>'
        f'<div class="kpi-value">{value_html}</div>'
        f'{badge_block}{extra_html}{sub_block}</div>'
    )


def style_plotly(
    fig: go.Figure,
    title: str,
    x_title: str,
    y_title: str,
    *,
    height: int = 400,
    legend: bool = True,
    right_margin: int = 96,
) -> go.Figure:
    """Reusable chart style: title on top, horizontal legend ABOVE plot, generous margins."""
    fig.update_layout(
        template="plotly_white",
        title=dict(
            text=f"<b>{title}</b>",
            x=0, xanchor="left", y=0.98, yanchor="top",
            pad=dict(t=4, b=8),
            font=dict(family="Plus Jakarta Sans", size=14, color=INK),
        ),
        font=dict(family="Plus Jakarta Sans", color="#334155", size=12),
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#FFFFFF",
        height=height,
        margin=dict(l=50, r=right_margin, t=82, b=50),
        showlegend=legend,
        legend=dict(
            orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0,
            font=dict(size=12), tracegroupgap=4,
        ),
        hoverlabel=dict(font=dict(family="Plus Jakarta Sans", size=12)),
    )
    fig.update_xaxes(title=dict(text=x_title, standoff=10, font=dict(size=12.5)), tickfont=dict(size=12), automargin=True, gridcolor="#E2E8E4", zeroline=False)
    fig.update_yaxes(title=dict(text=y_title, standoff=10, font=dict(size=12.5)), tickfont=dict(size=12), automargin=True, gridcolor="#E2E8E4", zeroline=False)
    return fig


def chart_container(name: str, animate_now: bool):
    """Keyed container so the left-to-right reveal only plays when allowed by the rerun guard."""
    return st.container(key=f"{'reveal' if animate_now else 'static'}_{name}")
