"""
Interactive UI Components & Micro-Interactions for AgroCool Bio-vault (English / BI).

Provides:
- Daylight Agri-Clean global theme CSS (warm linen #F6F8F4, white cards, deep leaf green)
- Top Horizontal Navbar with Sliding Spring Highlight Pills & Persistent Hover Mega-Panel
- Dual-Mode Switcher (Farmer Mode vs. Management Mode)
- Command Palette (Ctrl+K / Cmd+K + top search pill) with substring <mark> highlighting & keyboard nav
- Data Awakening: ease-out count-up KPI cards + progressive left-to-right chart draw (rerun-guarded)
- Single-open Left Accordion styling with 90-degree rotating chevron & vertical green accent rail
"""

from __future__ import annotations

import json
import streamlit as st
import streamlit.components.v1 as components
import plotly.graph_objects as go


# ============================================================================
# 1. GLOBAL DAYLIGHT AGRI-CLEAN CSS
# ============================================================================
def inject_theme_css() -> None:
    st.markdown(
        """
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&family=JetBrains+Mono:wght@500;600;700&display=swap');

        html, body, [class*="css"] {
            font-family: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, sans-serif;
            color: #0F172A;
        }
        .stApp {
            background-color: #F6F8F4;
        }

        /* Hide Streamlit default chrome */
        #MainMenu { visibility: hidden; }
        footer { visibility: hidden; }
        [data-testid="stDecoration"] { display: none; }
        [data-testid="stToolbar"] { visibility: hidden; }
        [data-testid="stDeployButton"] { display: none; }
        header[data-testid="stHeader"] {
            background: transparent;
            height: 0.25rem;
        }

        .block-container {
            padding-top: 1.0rem;
            padding-bottom: 2.5rem;
            max-width: 1320px;
        }

        /* Responsive Mobile & Tablet Breakpoints */
        @media (max-width: 1024px) {
            .block-container {
                padding-left: 1rem !important;
                padding-right: 1rem !important;
            }
            .ag-navbar {
                gap: 8px;
                padding: 10px 12px;
            }
        }

        @media (max-width: 680px) {
            .block-container {
                padding-top: 0.55rem !important;
                padding-left: 0.65rem !important;
                padding-right: 0.65rem !important;
                padding-bottom: 1.8rem !important;
            }
            .ag-navbar {
                flex-direction: column;
                align-items: stretch;
                padding: 10px;
                border-radius: 15px;
                gap: 8px;
            }
            .ag-brand-row {
                display: flex;
                justify-content: space-between;
                align-items: center;
                width: 100%;
            }
            #agNavTrack {
                width: 100%;
                overflow-x: auto;
                -webkit-overflow-scrolling: touch;
                scrollbar-width: none;
                display: flex;
            }
            #agNavTrack::-webkit-scrollbar { display: none; }
            .ag-nav-right {
                width: 100%;
                justify-content: space-between;
                gap: 6px;
            }
            #agModeTrack {
                flex: 1;
                display: flex;
            }
            #agModeTrack .mode-item {
                flex: 1;
                text-align: center;
                padding: 7px 8px;
                font-size: 0.80rem;
            }
            .nav-item {
                padding: 6px 11px;
                font-size: 0.80rem;
            }
            .cmd-trigger .cmd-label-full { display: none; }
            .cmd-trigger .cmd-kbd { display: none; }
            .cmd-trigger {
                padding: 7px 11px;
            }
            /* Prevent hover mega-panel from covering mobile touch screens */
            .ag-mega-panel { display: none !important; }

            /* Stacked Card Spacing & Fluid Typography on Phone */
            .farmer-card {
                padding: 1.05rem 1.15rem;
                border-radius: 16px;
                margin-bottom: 10px;
            }
            .kpi-card {
                padding: 0.9rem 1rem;
                border-radius: 14px;
                margin-bottom: 8px;
            }
            .grade-badge-lg {
                width: 60px;
                height: 60px;
            }
            .climate-banner {
                padding: 0.9rem 1.05rem;
            }
        }

        /* Allow mega-panel to overflow cleanly above cards */
        [data-testid="stVerticalBlock"],
        [data-testid="stMarkdownContainer"],
        .element-container {
            overflow: visible !important;
        }

        /* Top Horizontal Navbar */
        .ag-nav-wrap {
            position: relative;
            z-index: 999;
            margin-bottom: 1.05rem;
        }
        .ag-navbar {
            background: #FFFFFF;
            border: 1px solid #DCE6DD;
            border-radius: 18px;
            padding: 10px 16px;
            display: flex;
            align-items: center;
            justify-content: space-between;
            flex-wrap: wrap;
            gap: 12px;
            box-shadow: 0 4px 18px rgba(27, 94, 32, 0.055);
        }
        .ag-brand, .ag-brand * {
            text-decoration: none !important;
        }
        .ag-brand {
            display: flex;
            align-items: center;
            gap: 10px;
        }
        .ag-logo {
            width: 38px;
            height: 38px;
            border-radius: 11px;
            background: linear-gradient(135deg, #1B5E20, #2D6A4F);
            color: #FFFFFF;
            font-size: 1.2rem;
            display: flex;
            align-items: center;
            justify-content: center;
            box-shadow: 0 4px 12px rgba(27, 94, 32, 0.24);
        }
        .ag-brand-name {
            font-size: 1.06rem;
            font-weight: 800;
            color: #1B5E20;
            letter-spacing: -0.02em;
            line-height: 1.1;
        }
        .ag-brand-tag {
            font-size: 0.72rem;
            color: #64748B;
            font-weight: 500;
        }

        /* Sliding Spring Pill Track (shared by Top Nav & Dual-Mode Switcher) */
        .spring-track {
            position: relative;
            display: inline-flex;
            align-items: center;
            gap: 2px;
            background: #F1F5F0;
            border: 1px solid #DCE6DD;
            border-radius: 12px;
            padding: 4px;
        }
        .spring-pill {
            position: absolute;
            top: 4px;
            left: 4px;
            height: calc(100% - 8px);
            border-radius: 9px;
            background: #1B5E20;
            box-shadow: 0 3px 10px rgba(27, 94, 32, 0.22);
            transition: transform 0.38s cubic-bezier(0.34, 1.56, 0.64, 1),
                        width 0.38s cubic-bezier(0.34, 1.56, 0.64, 1);
            pointer-events: none;
            z-index: 0;
        }
        .spring-pill.mode-pill {
            background: #2D6A4F;
        }
        .nav-item, .mode-item {
            position: relative;
            z-index: 1;
            text-decoration: none !important;
            color: #334155 !important;
            font-size: 0.84rem;
            font-weight: 600;
            padding: 6px 13px;
            border-radius: 9px;
            cursor: pointer;
            transition: color 0.18s ease;
            white-space: nowrap;
        }
        .nav-item:hover, .mode-item:hover {
            color: #1B5E20 !important;
        }
        .nav-item.active, .mode-item.active {
            color: #FFFFFF !important;
        }

        /* Right-side Search Pill */
        .ag-nav-right {
            display: flex;
            align-items: center;
            gap: 10px;
            flex-wrap: wrap;
        }
        .cmd-trigger {
            display: inline-flex;
            align-items: center;
            gap: 8px;
            background: #F6F8F4;
            border: 1px solid #DCE6DD;
            border-radius: 999px;
            padding: 7px 13px;
            font-size: 0.80rem;
            font-weight: 600;
            color: #475569;
            cursor: pointer;
            transition: all 0.18s ease;
        }
        .cmd-trigger:hover {
            border-color: #2D6A4F;
            color: #1B5E20;
            background: #ECFDF5;
        }
        .cmd-kbd {
            font-family: 'JetBrains Mono', monospace;
            font-size: 0.70rem;
            background: #FFFFFF;
            border: 1px solid #CBD5E1;
            border-radius: 5px;
            padding: 1px 6px;
            color: #334155;
        }

        /* Persistent Hover Drop-Down Mega-Panel */
        .ag-mega-panel {
            position: absolute;
            top: calc(100% + 8px);
            left: 0;
            right: 0;
            background: #FFFFFF;
            border: 1px solid #DCE6DD;
            border-radius: 18px;
            padding: 16px 20px;
            box-shadow: 0 18px 42px rgba(15, 23, 42, 0.12);
            opacity: 0;
            visibility: hidden;
            transform: translateY(-6px);
            transition: opacity 0.20s ease, transform 0.22s cubic-bezier(0.22, 1, 0.36, 1), visibility 0.20s;
            z-index: 1000;
        }
        .ag-mega-panel.open {
            opacity: 1;
            visibility: visible;
            transform: translateY(0);
        }
        .mega-eyebrow {
            font-size: 0.72rem;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.06em;
            color: #2D6A4F;
            margin-bottom: 10px;
        }
        .mega-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
            gap: 10px;
        }
        .mega-card {
            display: flex;
            align-items: flex-start;
            gap: 11px;
            padding: 11px 13px;
            border-radius: 12px;
            border: 1px solid #EDF2EE;
            background: #FAFCFA;
            text-decoration: none !important;
            transition: all 0.16s ease;
        }
        .mega-card:hover {
            background: #ECFDF5;
            border-color: #6EE7B7;
            transform: translateY(-1px);
        }
        .mega-ico {
            width: 34px;
            height: 34px;
            border-radius: 10px;
            background: #FFFFFF;
            border: 1px solid #DCE6DD;
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 1.05rem;
            flex-shrink: 0;
        }
        .mega-title {
            font-size: 0.86rem;
            font-weight: 700;
            color: #0F172A;
            line-height: 1.25;
        }
        .mega-desc {
            font-size: 0.76rem;
            color: #64748B;
            margin-top: 2px;
            line-height: 1.35;
        }

        /* Staggered Fade-In & Data Awakening */
        @keyframes fadeSlideUp {
            from { opacity: 0; transform: translateY(10px); }
            to   { opacity: 1; transform: translateY(0); }
        }
        .awake-card {
            animation: fadeSlideUp 0.45s cubic-bezier(0.22, 1, 0.36, 1) both;
        }

        /* Progressive Left-to-Right Line Chart Reveal */
        @keyframes drawLineLR {
            from { clip-path: inset(0 100% 0 0); opacity: 0.6; }
            to   { clip-path: inset(0 0 0 0); opacity: 1; }
        }
        .chart-reveal-lr {
            animation: drawLineLR 0.85s cubic-bezier(0.22, 1, 0.36, 1) both;
        }

        /* Farmer Oversized Cards */
        .farmer-card {
            background: #FFFFFF;
            border: 1px solid #DCE6DD;
            border-radius: 20px;
            padding: 1.35rem 1.45rem;
            box-shadow: 0 6px 20px rgba(27, 94, 32, 0.05);
            height: 100%;
        }
        .farmer-eyebrow {
            font-size: 0.76rem;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.06em;
            color: #64748B;
            margin-bottom: 6px;
        }
        .farmer-big-num {
            font-family: 'JetBrains Mono', monospace;
            font-size: clamp(1.80rem, 4.5vw, 2.35rem);
            font-weight: 800;
            color: #1B5E20;
            letter-spacing: -0.03em;
            line-height: 1.1;
        }
        .farmer-sub {
            font-size: 0.90rem;
            color: #475569;
            margin-top: 8px;
            line-height: 1.45;
        }
        .grade-badge-lg {
            width: 72px;
            height: 72px;
            border-radius: 50%;
            display: flex;
            flex-direction: column;
            align-items: center;
            justify-content: center;
            color: #FFFFFF;
            font-weight: 800;
            box-shadow: 0 8px 18px rgba(15, 23, 42, 0.14);
            flex-shrink: 0;
        }
        .led-pill {
            display: inline-flex;
            align-items: center;
            gap: 7px;
            background: #F6F8F4;
            border: 1px solid #DCE6DD;
            padding: 4px 10px;
            border-radius: 999px;
            font-family: 'JetBrains Mono', monospace;
            font-size: 0.73rem;
            font-weight: 600;
            color: #334155;
            margin-top: 8px;
        }
        .led-dot { width: 10px; height: 10px; border-radius: 50%; display: inline-block; }

        /* Management Elevated KPI Cards */
        .kpi-card {
            background: #FFFFFF;
            border: 1px solid #DCE6DD;
            border-radius: 16px;
            padding: 1.05rem 1.2rem;
            box-shadow: 0 3px 12px rgba(15, 23, 42, 0.035);
            height: 100%;
        }
        .kpi-top {
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 0.45rem;
        }
        .kpi-label {
            font-size: 0.75rem;
            font-weight: 700;
            color: #64748B;
            text-transform: uppercase;
            letter-spacing: 0.05em;
        }
        .kpi-icon {
            width: 30px;
            height: 30px;
            border-radius: 9px;
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 0.95rem;
        }
        .kpi-value {
            font-family: 'JetBrains Mono', monospace;
            font-size: clamp(1.32rem, 3.6vw, 1.62rem);
            font-weight: 700;
            color: #0F172A;
            line-height: 1.15;
        }
        .kpi-badge {
            display: inline-block;
            margin-top: 0.45rem;
            padding: 3px 9px;
            border-radius: 999px;
            font-size: 0.73rem;
            font-weight: 600;
        }
        .badge-green  { background: #ECFDF5; color: #1B5E20; }
        .badge-aqua   { background: #E0F2FE; color: #0369A1; }
        .badge-amber  { background: #FFFBEB; color: #B45309; }
        .badge-red    { background: #FEF2F2; color: #DC2626; }
        .badge-slate  { background: #F1F5F9; color: #475569; }
        .badge-purple { background: #FAF5FF; color: #7E22CE; }

        /* Care Progress Bars */
        .care-row { margin-top: 10px; }
        .care-head {
            display: flex;
            justify-content: space-between;
            font-size: 0.80rem;
            font-weight: 600;
            color: #334155;
            margin-bottom: 4px;
        }
        .care-track {
            width: 100%;
            height: 9px;
            background: #EDF2EE;
            border-radius: 999px;
            overflow: hidden;
        }
        .care-fill { height: 100%; border-radius: 999px; }

        /* In-Place Single-Open Left Accordion (Management Mode) */
        .acc-header-wrap {
            margin-bottom: 6px;
        }
        .acc-body {
            border-left: 2.5px solid #2D6A4F;
            margin-left: 10px;
            padding-left: 12px;
            padding-top: 4px;
            padding-bottom: 8px;
            margin-bottom: 10px;
            animation: fadeSlideUp 0.28s ease both;
        }
        .acc-chevron {
            display: inline-block;
            transition: transform 0.22s ease;
            margin-right: 6px;
        }
        .acc-chevron.open {
            transform: rotate(90deg);
        }

        /* Climate Impact Banner */
        .climate-banner {
            background: linear-gradient(135deg, #1B5E20 0%, #2D6A4F 100%);
            color: #FFFFFF;
            border-radius: 16px;
            padding: 1.1rem 1.35rem;
            margin: 0.9rem 0;
            display: flex;
            justify-content: space-between;
            align-items: center;
            flex-wrap: wrap;
            gap: 12px;
            box-shadow: 0 8px 20px rgba(27, 94, 32, 0.18);
        }
        .climate-banner strong { color: #A7F3D0; }

        .sec-title {
            font-size: 1.02rem;
            font-weight: 700;
            color: #0F172A;
            margin: 0.85rem 0 0.5rem 0;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


# ============================================================================
# 2. TOP NAVBAR + PERSISTENT HOVER MEGA-PANEL + CTRL+K COMMAND PALETTE
# ============================================================================
NAV_ITEMS = [
    ("overview", "Overview & 3D Vault"),
    ("trends", "Batch Trends"),
    ("roi", "ROI & Climate"),
    ("hardware", "Edge-AI & Hardware"),
]

MEGA_MENUS = {
    "overview": {
        "eyebrow": "3D Bio-vault Digital Twin & Live Freshness",
        "items": [
            ("🧊", "Isometric 3D Crate", "Inspect the 40L Bio-vault with live OLED, LEDs & airflow", "?nav=overview&cam=iso&explode=0"),
            ("🌀", "M-Cycle Core Close-Up", "Zoom into the 8-plate perforated sub-wet-bulb heat exchanger", "?nav=overview&cam=mcycle&explode=0"),
            ("❖", "Exploded Assembly View", "Separate the solar lid, plates, produce & KMnO₄ cartridge", "?nav=overview&cam=iso&explode=1"),
            ("🌾", "Switch to Farmer Mode", "Calm, sun-readable 3-card view built for field operators", "?mode=farmer&nav=overview"),
        ],
    },
    "trends": {
        "eyebrow": "Post-Harvest Cooling & Spoilage Analytics",
        "items": [
            ("🌡️", "Cooled vs. Ambient Temp", "Compare chamber cooling stability against 22–26 °C target", "?mode=management&nav=trends"),
            ("⏳", "Shelf-Life Decay Curves", "Track Grade-A remaining hours across every trial batch", "?mode=management&nav=trends"),
            ("📂", "Upload Trial Dataset", "Load your own .csv or ThingSpeak/Firebase .json log", "?mode=management&nav=trends&acc=dataset"),
        ],
    },
    "roi": {
        "eyebrow": "Malaysian Smallholder Economics & Climate Impact",
        "items": [
            ("🍌", "FAMA Crop Presets", "Banana, Tomato, Red Chili & Sawi farm-gate benchmarks", "?mode=management&nav=roi"),
            ("💵", "12-Month Break-Even", "Calculate payback period, monthly extra income & Year-1 ROI", "?mode=management&nav=roi"),
            ("🌍", "Food Waste & CO₂e Saved", "Quantify annual post-harvest loss and methane avoided", "?mode=management&nav=roi"),
        ],
    },
    "hardware": {
        "eyebrow": "Offline ESP32 Edge-AI & Sensor Architecture",
        "items": [
            ("🧠", "ESP32 Ridge C++ Weights", "Copy-paste BIAS, W_TEMP, W_RH, W_GAS & W_THERMAL into main.cpp", "?mode=management&nav=hardware"),
            ("🔌", "Hardware Pinout & Sensors", "AHT20 (GPIO 21/22), MQ-135 (GPIO 34), OLED & 3 Status LEDs", "?mode=management&nav=hardware"),
            ("🟣", "Scrubber & Tank Care", "Inspect 1.5L water reservoir & 50g KMnO₄–Biochar media life", "?mode=management&nav=overview&cam=top"),
        ],
    },
}

COMMAND_PALETTE_ITEMS = [
    {"icon": "🌾", "title": "Switch to Farmer Mode", "desc": "Simple, sun-readable 3D vault & 3 oversized freshness cards", "url": "?mode=farmer&nav=overview"},
    {"icon": "📊", "title": "Switch to Management Mode", "desc": "Full digital twin, left accordion drawer & judge analytics", "url": "?mode=management&nav=overview"},
    {"icon": "🌀", "title": "Jump to 3D M-Cycle Core", "desc": "Focus camera on the 8-plate perforated evaporative core", "url": "?nav=overview&cam=mcycle&explode=0"},
    {"icon": "❖", "title": "Toggle 3D Exploded View", "desc": "Expand solar lid, aluminum plates & KMnO₄ scrubber assembly", "url": "?nav=overview&cam=iso&explode=1"},
    {"icon": "📈", "title": "Open Batch Trends", "desc": "Compare cooled AgroCool batches vs. ambient control logs", "url": "?mode=management&nav=trends"},
    {"icon": "💰", "title": "Open Malaysian FAMA ROI Calculator", "desc": "Estimate farmer payback, 1-year ROI & annual CO₂e avoided", "url": "?mode=management&nav=roi"},
    {"icon": "🧠", "title": "View ESP32 C++ Ridge Weights", "desc": "Inspect MAE/R² and copy the 5 unscaled weights for main.cpp", "url": "?mode=management&nav=hardware"},
    {"icon": "📂", "title": "Upload CSV / JSON Dataset", "desc": "Open the Dataset & Batch Replay accordion to upload trial logs", "url": "?mode=management&nav=overview&acc=dataset"},
]


def render_navbar_and_controller(active_nav: str, view_mode: str, animate_now: bool) -> None:
    """Render the non-clipping top horizontal navbar, hover mega-panel, and parent-DOM JS controller."""
    nav_links_html = "".join(
        f'<a class="nav-item {"active" if key == active_nav else ""}" '
        f'data-nav="{key}" href="?mode={view_mode}&nav={key}" target="_self">{label}</a>'
        for key, label in NAV_ITEMS
    )

    farmer_cls = "active" if view_mode == "farmer" else ""
    mgmt_cls = "active" if view_mode == "management" else ""

    navbar_html = (
        f'<div class="ag-nav-wrap" id="agNavWrap">'
        f'<div class="ag-navbar">'
        f'<a class="ag-brand" href="?mode={view_mode}&nav=overview" target="_self">'
        f'<div class="ag-logo">🌿</div>'
        f'<div>'
        f'<div class="ag-brand-name">AgroCool Bio-vault</div>'
        f'<div class="ag-brand-tag">40L Solar M-Cycle &amp; Offline Edge-AI</div>'
        f'</div>'
        f'</a>'
        f'<div class="spring-track" id="agNavTrack">'
        f'<div class="spring-pill" id="agNavPill"></div>'
        f'{nav_links_html}'
        f'</div>'
        f'<div class="ag-nav-right">'
        f'<div class="spring-track" id="agModeTrack">'
        f'<div class="spring-pill mode-pill" id="agModePill"></div>'
        f'<a class="mode-item {farmer_cls}" data-mode="farmer" href="?mode=farmer&nav=overview" target="_self">🌾 Farmer Mode</a>'
        f'<a class="mode-item {mgmt_cls}" data-mode="management" href="?mode=management&nav={active_nav}" target="_self">📊 Management Mode</a>'
        f'</div>'
        f'<button type="button" class="cmd-trigger" id="agCmdOpenBtn" title="Quick Search (Ctrl+K)">'
        f'<span>🔍</span><span class="cmd-label-full">Quick Search...</span>'
        f'<span class="cmd-kbd">Ctrl K</span>'
        f'</button>'
        f'</div>'
        f'</div>'
        f'<div class="ag-mega-panel" id="agMegaPanel">'
        f'<div class="mega-eyebrow" id="agMegaEyebrow"></div>'
        f'<div class="mega-grid" id="agMegaGrid"></div>'
        f'</div>'
        f'</div>'
    )
    st.markdown(navbar_html, unsafe_allow_html=True)

    mega_json = json.dumps(MEGA_MENUS)
    cmd_json = json.dumps(COMMAND_PALETTE_ITEMS)
    animate_flag = "true" if animate_now else "false"

    # Zero-height controller script operating on window.parent.document
    components.html(
        f"""
        <script>
        (function() {{
            const doc = window.parent.document;
            const win = window.parent;
            const MEGA_DATA = {mega_json};
            const CMD_ITEMS = {cmd_json};
            const ANIMATE_NOW = {animate_flag};

            // 1. Sliding Spring Highlight Pills (Top Nav + Dual-Mode Switcher)
            function positionPill(trackId, pillId, activeSelector) {{
                const track = doc.getElementById(trackId);
                const pill = doc.getElementById(pillId);
                if (!track || !pill) return;
                const active = track.querySelector(activeSelector);
                if (!active) return;
                const tr = track.getBoundingClientRect();
                const ar = active.getBoundingClientRect();
                pill.style.width = ar.width + 'px';
                pill.style.transform = `translateX(${{ar.left - tr.left + track.scrollLeft - 4}}px)`;
            }}

            function syncAllPills() {{
                positionPill('agNavTrack', 'agNavPill', '.nav-item.active');
                positionPill('agModeTrack', 'agModePill', '.mode-item.active');
            }}
            setTimeout(syncAllPills, 40);
            setTimeout(syncAllPills, 260);
            win.addEventListener('resize', syncAllPills);

            // 2. Persistent Hover Drop-Down Mega-Panel (zero flicker across nav items)
            const navWrap = doc.getElementById('agNavWrap');
            const megaPanel = doc.getElementById('agMegaPanel');
            const megaEyebrow = doc.getElementById('agMegaEyebrow');
            const megaGrid = doc.getElementById('agMegaGrid');
            let closeTimer = null;

            function renderMega(key) {{
                const data = MEGA_DATA[key];
                if (!data || !megaPanel) return;
                megaEyebrow.textContent = data.eyebrow;
                megaGrid.innerHTML = data.items.map(it => `
                    <a class="mega-card" href="${{it[3]}}" target="_self">
                        <div class="mega-ico">${{it[0]}}</div>
                        <div>
                            <div class="mega-title">${{it[1]}}</div>
                            <div class="mega-desc">${{it[2]}}</div>
                        </div>
                    </a>
                `).join('');
            }}

            if (navWrap && megaPanel) {{
                const canHover = win.matchMedia && win.matchMedia('(hover: hover) and (pointer: fine)').matches;
                if (canHover) {{
                    navWrap.querySelectorAll('.nav-item').forEach(el => {{
                        el.onmouseenter = () => {{
                            if (closeTimer) clearTimeout(closeTimer);
                            renderMega(el.dataset.nav);
                            megaPanel.classList.add('open');
                            const track = doc.getElementById('agNavTrack');
                            const pill = doc.getElementById('agNavPill');
                            if (track && pill) {{
                                const tr = track.getBoundingClientRect();
                                const er = el.getBoundingClientRect();
                                pill.style.width = er.width + 'px';
                                pill.style.transform = `translateX(${{er.left - tr.left + track.scrollLeft - 4}}px)`;
                            }}
                        }};
                    }});
                    megaPanel.onmouseenter = () => {{
                        if (closeTimer) clearTimeout(closeTimer);
                    }};
                    navWrap.onmouseleave = () => {{
                        closeTimer = setTimeout(() => {{
                            megaPanel.classList.remove('open');
                            positionPill('agNavTrack', 'agNavPill', '.nav-item.active');
                        }}, 130);
                    }};
                }}
            }}

            // 3. Command Palette Modal (Ctrl+K / Cmd+K + Top Search Pill)
            if (!doc.getElementById('agCmdStyles')) {{
                const stEl = doc.createElement('style');
                stEl.id = 'agCmdStyles';
                stEl.textContent = `
                    #agCmdBackdrop {{
                        position: fixed; inset: 0; z-index: 99999;
                        background: rgba(15, 23, 42, 0.36);
                        backdrop-filter: blur(6px);
                        -webkit-backdrop-filter: blur(6px);
                        display: none; align-items: flex-start; justify-content: center;
                        padding-top: 11vh;
                    }}
                    #agCmdBackdrop.open {{ display: flex; }}
                    #agCmdModal {{
                        width: min(580px, 92vw);
                        background: #FFFFFF;
                        border: 1px solid #DCE6DD;
                        border-radius: 18px;
                        box-shadow: 0 24px 60px rgba(15, 23, 42, 0.22);
                        overflow: hidden;
                        font-family: 'Plus Jakarta Sans', -apple-system, sans-serif;
                    }}
                    #agCmdInputWrap {{
                        display: flex; align-items: center; gap: 10px;
                        padding: 14px 18px;
                        border-bottom: 1px solid #EDF2EE;
                    }}
                    #agCmdInput {{
                        flex: 1; border: none; outline: none; font-size: 16px;
                        font-family: inherit; color: #0F172A; background: transparent;
                    }}
                    #agCmdList {{
                        max-height: 360px; overflow-y: auto; padding: 8px;
                    }}
                    .cmd-row {{
                        display: flex; align-items: center; gap: 12px;
                        padding: 10px 12px; border-radius: 11px;
                        cursor: pointer; text-decoration: none; color: #0F172A;
                        transition: background 0.12s ease;
                    }}
                    .cmd-row.sel, .cmd-row:hover {{
                        background: #ECFDF5;
                    }}
                    .cmd-row-ico {{
                        width: 34px; height: 34px; border-radius: 9px;
                        background: #F6F8F4; border: 1px solid #DCE6DD;
                        display: flex; align-items: center; justify-content: center;
                        font-size: 1rem; flex-shrink: 0;
                    }}
                    .cmd-row-title {{ font-size: 0.88rem; font-weight: 700; color: #0F172A; }}
                    .cmd-row-desc {{ font-size: 0.76rem; color: #64748B; }}
                    .cmd-row mark {{
                        background: #BBF7D0; color: #1B5E20; border-radius: 3px; padding: 0 2px;
                    }}
                    #agCmdFooter {{
                        padding: 8px 16px; background: #F6F8F4; border-top: 1px solid #EDF2EE;
                        font-size: 0.72rem; color: #64748B;
                        display: flex; justify-content: space-between;
                    }}
                `;
                doc.head.appendChild(stEl);
            }}

            let backdrop = doc.getElementById('agCmdBackdrop');
            if (!backdrop) {{
                backdrop = doc.createElement('div');
                backdrop.id = 'agCmdBackdrop';
                backdrop.innerHTML = `
                    <div id="agCmdModal" role="dialog" aria-modal="true">
                        <div id="agCmdInputWrap">
                            <span>🔍</span>
                            <input id="agCmdInput" type="text" placeholder="Jump to view, mode, 3D camera, ROI, or weights..." autocomplete="off" />
                            <span style="font-size:0.72rem;color:#94A3B8;font-family:monospace;">ESC</span>
                        </div>
                        <div id="agCmdList"></div>
                        <div id="agCmdFooter">
                            <span>↑↓ Navigate · ↵ Select · ESC Close</span>
                            <span>AgroCool Quick Command</span>
                        </div>
                    </div>
                `;
                doc.body.appendChild(backdrop);
            }}

            const inputEl = doc.getElementById('agCmdInput');
            const listEl = doc.getElementById('agCmdList');
            let filtered = CMD_ITEMS.slice();
            let selIdx = 0;

            function highlightMatch(text, q) {{
                if (!q) return text;
                const esc = q.replace(/[.*+?^${{}}()|[\\]\\\\]/g, '\\\\$&');
                return text.replace(new RegExp(`(${{esc}})`, 'ig'), '<mark>$1</mark>');
            }}

            function renderCmdList() {{
                const q = (inputEl.value || '').trim();
                const ql = q.toLowerCase();
                filtered = CMD_ITEMS.filter(it =>
                    !ql || it.title.toLowerCase().includes(ql) || it.desc.toLowerCase().includes(ql)
                );
                if (selIdx >= filtered.length) selIdx = 0;
                if (!filtered.length) {{
                    listEl.innerHTML = '<div style="padding:18px;text-align:center;color:#64748B;font-size:0.85rem;">No matching actions</div>';
                    return;
                }}
                listEl.innerHTML = filtered.map((it, idx) => `
                    <div class="cmd-row ${{idx === selIdx ? 'sel' : ''}}" data-idx="${{idx}}">
                        <div class="cmd-row-ico">${{it.icon}}</div>
                        <div>
                            <div class="cmd-row-title">${{highlightMatch(it.title, q)}}</div>
                            <div class="cmd-row-desc">${{highlightMatch(it.desc, q)}}</div>
                        </div>
                    </div>
                `).join('');
                listEl.querySelectorAll('.cmd-row').forEach(row => {{
                    row.onclick = () => {{
                        const item = filtered[parseInt(row.dataset.idx, 10)];
                        if (item) {{
                            closePalette();
                            win.location.search = item.url;
                        }}
                    }};
                }});
            }}

            function openPalette() {{
                backdrop.classList.add('open');
                inputEl.value = '';
                selIdx = 0;
                renderCmdList();
                setTimeout(() => inputEl.focus(), 20);
            }}
            function closePalette() {{
                backdrop.classList.remove('open');
            }}

            backdrop.onclick = (e) => {{ if (e.target === backdrop) closePalette(); }};
            inputEl.oninput = () => {{ selIdx = 0; renderCmdList(); }};
            inputEl.onkeydown = (e) => {{
                if (e.key === 'ArrowDown') {{
                    e.preventDefault();
                    selIdx = (selIdx + 1) % Math.max(1, filtered.length);
                    renderCmdList();
                }} else if (e.key === 'ArrowUp') {{
                    e.preventDefault();
                    selIdx = (selIdx - 1 + Math.max(1, filtered.length)) % Math.max(1, filtered.length);
                    renderCmdList();
                }} else if (e.key === 'Enter' && filtered[selIdx]) {{
                    e.preventDefault();
                    const url = filtered[selIdx].url;
                    closePalette();
                    win.location.search = url;
                }} else if (e.key === 'Escape') {{
                    e.preventDefault();
                    closePalette();
                }}
            }};

            const openBtn = doc.getElementById('agCmdOpenBtn');
            if (openBtn) openBtn.onclick = openPalette;

            if (!win._agCmdKeyBound) {{
                win._agCmdKeyBound = true;
                doc.addEventListener('keydown', (e) => {{
                    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {{
                        e.preventDefault();
                        const bd = doc.getElementById('agCmdBackdrop');
                        if (bd && bd.classList.contains('open')) bd.classList.remove('open');
                        else {{
                            const btn = doc.getElementById('agCmdOpenBtn');
                            if (btn) btn.click();
                        }}
                    }}
                }});
            }}

            // 4. Data Awakening: Ease-Out Numeric Count-Up (750ms, rerun-guarded)
            if (ANIMATE_NOW) {{
                setTimeout(() => {{
                    const nodes = doc.querySelectorAll('[data-countup="true"]');
                    nodes.forEach((el, idx) => {{
                        if (el.dataset.counted === '1') return;
                        el.dataset.counted = '1';
                        const target = parseFloat(el.dataset.target || '0');
                        const decimals = parseInt(el.dataset.decimals || '1', 10);
                        const prefix = el.dataset.prefix || '';
                        const suffix = el.dataset.suffix || '';
                        const comma = el.dataset.comma === '1';
                        const duration = 750;
                        const delay = idx * 60;
                        const startTs = performance.now() + delay;

                        function fmt(val) {{
                            const fixed = val.toFixed(decimals);
                            if (!comma) return prefix + fixed + suffix;
                            const parts = fixed.split('.');
                            parts[0] = parts[0].replace(/\\B(?=(\\d{{3}})+(?!\\d))/g, ',');
                            return prefix + parts.join('.') + suffix;
                        }}

                        function tick(now) {{
                            if (now < startTs) {{
                                el.textContent = fmt(0);
                                requestAnimationFrame(tick);
                                return;
                            }}
                            const p = Math.min(1, (now - startTs) / duration);
                            const eased = 1 - Math.pow(1 - p, 3);
                            el.textContent = fmt(target * eased);
                            if (p < 1) requestAnimationFrame(tick);
                            else el.textContent = fmt(target);
                        }}
                        requestAnimationFrame(tick);
                    }});
                }}, 30);
            }}
        }})();
        </script>
        """,
        height=0,
    )


# ============================================================================
# 3. ANIMATED KPI & PLOTLY CHART HELPERS (RERUN-GUARDED)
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
        f'<span data-countup="true" data-target="{value:.4f}" '
        f'data-decimals="{decimals}" data-prefix="{prefix}" '
        f'data-suffix="{suffix}" data-comma="{"1" if comma else "0"}">{display}</span>'
    )


def render_kpi_card(
    *,
    label: str,
    value_html: str,
    badge_text: str,
    badge_cls: str,
    icon: str,
    icon_bg: str,
    animate_now: bool = False,
    stagger_idx: int = 0,
) -> str:
    anim_cls = "awake-card" if animate_now else ""
    anim_style = f"animation-delay:{stagger_idx * 60}ms;" if animate_now else ""
    return (
        f'<div class="kpi-card {anim_cls}" style="{anim_style}">'
        f'<div class="kpi-top">'
        f'<span class="kpi-label">{label}</span>'
        f'<span class="kpi-icon" style="background:{icon_bg};">{icon}</span>'
        f'</div>'
        f'<div class="kpi-value">{value_html}</div>'
        f'<span class="kpi-badge {badge_cls}">{badge_text}</span>'
        f'</div>'
    )


def style_plotly_light(
    fig: go.Figure,
    title: str,
    x_title: str,
    y_title: str,
    height: int = 340,
) -> go.Figure:
    fig.update_layout(
        template="plotly_white",
        title=dict(text=title, font=dict(family="Plus Jakarta Sans", size=14, color="#0F172A")),
        font=dict(family="Plus Jakarta Sans", color="#334155", size=11.5),
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#FFFFFF",
        height=height,
        margin=dict(l=12, r=12, t=58, b=16),
        legend=dict(orientation="h", yanchor="bottom", y=1.01, xanchor="left", x=0, font=dict(size=10.5)),
        xaxis=dict(title=x_title, gridcolor="#EDF2EE", zeroline=False),
        yaxis=dict(title=y_title, gridcolor="#EDF2EE", zeroline=False),
    )
    return fig


def render_plotly_chart(fig: go.Figure, *, animate_now: bool) -> None:
    if animate_now:
        st.markdown('<div class="chart-reveal-lr">', unsafe_allow_html=True)
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
    if animate_now:
        st.markdown("</div>", unsafe_allow_html=True)
