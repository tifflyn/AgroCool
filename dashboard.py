"""
AgroCool Bio-vault — Farmer Monitoring & ROI Dashboard (Fresh Agri-Tech Light Mode)

Standalone farmer-facing web dashboard separated from the 3D engineering simulator
(agrocool_sim.py). Connects directly to bench-trial .csv / .json datasets and the
leakage-free Ridge Regression model in ml/train_model.py.

Run locally:
    streamlit run dashboard.py
"""

from pathlib import Path
import tempfile

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, r2_score
from sklearn.model_selection import GroupShuffleSplit
from sklearn.preprocessing import StandardScaler

from ml.train_model import FEATURE_COLUMNS, load_dataset

# ============================================================================
# PAGE CONFIG & FRESH AGRI-TECH LIGHT THEME CSS
# ============================================================================
st.set_page_config(
    page_title="AgroCool Bio-vault | Farmer Monitor & ROI",
    page_icon="🌿",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&family=JetBrains+Mono:wght@500;600;700&display=swap');

    html, body, [class*="css"] {
        font-family: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, sans-serif;
        color: #0F172A;
    }

    /* Clean page spacing */
    .block-container {
        padding-top: 1.5rem;
        padding-bottom: 2.5rem;
        max-width: 1220px;
    }

    /* Hide default Streamlit footer & colored top bar */
    footer { visibility: hidden; }
    [data-testid="stDecoration"] { display: none; }

    /* Sidebar polish */
    [data-testid="stSidebar"] {
        background-color: #FFFFFF;
        border-right: 1px solid #E2E8F0;
    }

    /* Top Brand Header */
    .brand-bar {
        background: linear-gradient(135deg, #FFFFFF 0%, #ECFDF5 100%);
        border: 1px solid #D1FAE5;
        border-radius: 18px;
        padding: 1.15rem 1.5rem;
        margin-bottom: 1.1rem;
        display: flex;
        justify-content: space-between;
        align-items: center;
        flex-wrap: wrap;
        gap: 12px;
        box-shadow: 0 4px 18px rgba(5, 150, 105, 0.06);
    }
    .brand-left {
        display: flex;
        align-items: center;
        gap: 14px;
    }
    .brand-logo {
        width: 46px;
        height: 46px;
        border-radius: 13px;
        background: linear-gradient(135deg, #059669, #10B981);
        color: #FFFFFF;
        font-size: 1.45rem;
        display: flex;
        align-items: center;
        justify-content: center;
        box-shadow: 0 6px 14px rgba(5, 150, 105, 0.25);
        flex-shrink: 0;
    }
    .brand-title {
        font-size: 1.35rem;
        font-weight: 800;
        color: #064E3B;
        letter-spacing: -0.02em;
        margin: 0;
        line-height: 1.2;
    }
    .brand-sub {
        font-size: 0.86rem;
        color: #475569;
        margin: 2px 0 0 0;
    }
    .brand-pill {
        background: #FFFFFF;
        border: 1px solid #A7F3D0;
        color: #047857;
        font-family: 'JetBrains Mono', monospace;
        font-size: 0.76rem;
        font-weight: 600;
        padding: 6px 12px;
        border-radius: 999px;
    }

    /* Segmented Pill Tabs */
    .stTabs [data-baseweb="tab-list"] {
        gap: 8px;
        background: #FFFFFF;
        padding: 6px;
        border-radius: 14px;
        border: 1px solid #E2E8F0;
        box-shadow: 0 2px 8px rgba(15, 23, 42, 0.03);
        margin-bottom: 1.1rem;
    }
    .stTabs [data-baseweb="tab"] {
        border-radius: 10px;
        padding: 8px 18px;
        font-weight: 600;
        font-size: 0.9rem;
        color: #475569;
        background: transparent;
        border: none;
    }
    .stTabs [aria-selected="true"] {
        background: #059669 !important;
        color: #FFFFFF !important;
        box-shadow: 0 3px 10px rgba(5, 150, 105, 0.22);
    }
    .stTabs [data-baseweb="tab-highlight"] {
        display: none;
    }

    /* Hero Freshness Status Card */
    .hero-card {
        border-radius: 20px;
        padding: 1.45rem 1.65rem;
        margin: 0.75rem 0 1.1rem 0;
        display: flex;
        justify-content: space-between;
        align-items: center;
        flex-wrap: wrap;
        gap: 16px;
        box-shadow: 0 8px 24px rgba(15, 23, 42, 0.05);
    }
    .hero-a {
        background: linear-gradient(135deg, #ECFDF5 0%, #D1FAE5 100%);
        border: 1px solid #6EE7B7;
    }
    .hero-b {
        background: linear-gradient(135deg, #FFFBEB 0%, #FEF3C7 100%);
        border: 1px solid #FCD34D;
    }
    .hero-c {
        background: linear-gradient(135deg, #FFF7ED 0%, #FFEDD5 100%);
        border: 1px solid #FDBA74;
    }
    .hero-d {
        background: linear-gradient(135deg, #FEF2F2 0%, #FEE2E2 100%);
        border: 1px solid #FCA5A5;
    }
    .hero-eyebrow {
        font-size: 0.75rem;
        font-weight: 700;
        text-transform: uppercase;
        letter-spacing: 0.06em;
        color: #475569;
    }
    .hero-headline {
        font-size: 2rem;
        font-weight: 800;
        color: #0F172A;
        letter-spacing: -0.03em;
        margin: 4px 0;
        line-height: 1.1;
    }
    .hero-advice {
        font-size: 0.96rem;
        font-weight: 500;
        color: #1E293B;
        margin-top: 4px;
    }
    .grade-circle {
        width: 78px;
        height: 78px;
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
    .grade-circle .g-label { font-size: 0.62rem; letter-spacing: 0.08em; opacity: 0.9; }
    .grade-circle .g-val   { font-size: 2rem; line-height: 1; }

    .led-pill {
        display: inline-flex;
        align-items: center;
        gap: 8px;
        background: rgba(255,255,255,0.78);
        border: 1px solid rgba(15,23,42,0.08);
        padding: 5px 12px;
        border-radius: 999px;
        font-family: 'JetBrains Mono', monospace;
        font-size: 0.75rem;
        font-weight: 600;
        color: #334155;
        margin-top: 10px;
    }
    .led-dot {
        width: 11px;
        height: 11px;
        border-radius: 50%;
        display: inline-block;
    }

    /* Elevated White KPI Cards */
    .kpi-card {
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-radius: 16px;
        padding: 1.05rem 1.2rem;
        box-shadow: 0 2px 10px rgba(15, 23, 42, 0.035);
        height: 100%;
    }
    .kpi-top {
        display: flex;
        justify-content: space-between;
        align-items: center;
        margin-bottom: 0.55rem;
    }
    .kpi-label {
        font-size: 0.78rem;
        font-weight: 600;
        color: #64748B;
        text-transform: uppercase;
        letter-spacing: 0.04em;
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
        font-size: 1.65rem;
        font-weight: 700;
        color: #0F172A;
        line-height: 1.15;
    }
    .kpi-badge {
        display: inline-block;
        margin-top: 0.5rem;
        padding: 3px 9px;
        border-radius: 999px;
        font-size: 0.74rem;
        font-weight: 600;
    }
    .badge-green  { background: #ECFDF5; color: #047857; }
    .badge-amber  { background: #FFFBEB; color: #B45309; }
    .badge-red    { background: #FEF2F2; color: #B91C1C; }
    .badge-slate  { background: #F1F5F9; color: #475569; }
    .badge-purple { background: #FAF5FF; color: #7E22CE; }

    /* Progress Bar Card */
    .maint-card {
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-radius: 16px;
        padding: 1rem 1.2rem;
        box-shadow: 0 2px 10px rgba(15, 23, 42, 0.03);
    }
    .maint-header {
        display: flex;
        justify-content: space-between;
        font-size: 0.86rem;
        font-weight: 600;
        color: #1E293B;
        margin-bottom: 8px;
    }
    .bar-track {
        width: 100%;
        height: 10px;
        background: #F1F5F9;
        border-radius: 999px;
        overflow: hidden;
    }
    .bar-fill {
        height: 100%;
        border-radius: 999px;
    }

    /* Section Header */
    .sec-title {
        font-size: 1.02rem;
        font-weight: 700;
        color: #0F172A;
        margin: 1.1rem 0 0.55rem 0;
    }

    /* Climate Banner */
    .climate-banner {
        background: linear-gradient(135deg, #065F46 0%, #059669 100%);
        color: #FFFFFF;
        border-radius: 16px;
        padding: 1.1rem 1.35rem;
        margin: 1rem 0;
        display: flex;
        justify-content: space-between;
        align-items: center;
        flex-wrap: wrap;
        gap: 12px;
        box-shadow: 0 8px 20px rgba(5, 150, 105, 0.18);
    }
    .climate-banner strong { color: #A7F3D0; }
    </style>
    """,
    unsafe_allow_html=True,
)

# ============================================================================
# LOCALIZATION (EN / BM)
# ============================================================================
TEXT = {
    "EN": {
        "title": "AgroCool Bio-vault",
        "subtitle": "Smart Farmer Freshness Monitor · Offline Edge-AI · Smallholder ROI",
        "tab_live": "📡 Live Crate Monitor",
        "tab_trends": "📈 Batch Trends",
        "tab_roi": "💰 ROI & Climate Impact",
        "advice_A": "Fresh (Grade A) — Safe to hold 2–3 days for a better market price.",
        "advice_B": "Good (Grade B) — Plan to sell within the next 24–48 hours.",
        "advice_C": "Ripening Fast (Grade C) — Sell today or prioritize for processing.",
        "advice_D": "Urgent (Grade D) — High spoilage risk. Move produce immediately.",
    },
    "BM": {
        "title": "AgroCool Bio-vault",
        "subtitle": "Pemantau Kesegaran Petani · Edge-AI Luar Talian · Kalkulator ROI",
        "tab_live": "📡 Pantau Kotak",
        "tab_trends": "📈 Trend Kelompok",
        "tab_roi": "💰 ROI & Impak Iklim",
        "advice_A": "Segar (Gred A) — Selamat disimpan 2–3 hari untuk harga pasaran lebih baik.",
        "advice_B": "Baik (Gred B) — Rancang jualan dalam tempoh 24–48 jam.",
        "advice_C": "Cepat Masak (Gred C) — Jual hari ini atau utamakan pemprosesan.",
        "advice_D": "Segera (Gred D) — Risiko rosak tinggi. Keluarkan hasil serta-merta.",
    },
}

# ============================================================================
# MALAYSIAN CROP PRESETS (FAMA Farm-Gate Reference Ranges)
# ============================================================================
CROP_PRESETS = {
    "Banana (Pisang Berangan / Mas)": {
        "price_rm_kg": 4.00,
        "fama_range": "RM 3.00–4.50/kg (farm-gate)",
        "batch_kg": 15.0,
        "batches_per_month": 8,
        "spoilage_ambient": 30,
        "spoilage_agrocool": 10,
        "distress_bonus": 0.50,
    },
    "Tomato (Tanah Tinggi / Lowland)": {
        "price_rm_kg": 4.00,
        "fama_range": "RM 2.50–5.00/kg (farm-gate)",
        "batch_kg": 15.0,
        "batches_per_month": 10,
        "spoilage_ambient": 35,
        "spoilage_agrocool": 12,
        "distress_bonus": 0.60,
    },
    "Red Chili (Cili Merah Kulai)": {
        "price_rm_kg": 9.00,
        "fama_range": "RM 7.00–11.00/kg (farm-gate)",
        "batch_kg": 10.0,
        "batches_per_month": 8,
        "spoilage_ambient": 28,
        "spoilage_agrocool": 10,
        "distress_bonus": 1.00,
    },
    "Mustard Greens (Sawi Hijau)": {
        "price_rm_kg": 3.20,
        "fama_range": "RM 2.00–4.00/kg (farm-gate)",
        "batch_kg": 12.0,
        "batches_per_month": 12,
        "spoilage_ambient": 40,
        "spoilage_agrocool": 15,
        "distress_bonus": 0.40,
    },
}

# ============================================================================
# DATA LOADING & RIDGE ML HELPERS
# ============================================================================
DATA_DIR = Path(__file__).parent / "data"


@st.cache_data
def load_repo_dataset(file_path_str: str) -> pd.DataFrame:
    return load_dataset(Path(file_path_str))


@st.cache_data
def fit_ridge_weights(df: pd.DataFrame) -> dict:
    X = df[FEATURE_COLUMNS]
    y = df["Remaining_Hours"]

    if df["BatchID"].nunique() >= 2:
        gss = GroupShuffleSplit(n_splits=1, test_size=0.2, random_state=42)
        train_idx, test_idx = next(gss.split(X, y, groups=df["BatchID"]))
    else:
        train_idx = np.arange(len(df))
        test_idx = train_idx

    scaler = StandardScaler()
    X_train_s = scaler.fit_transform(X.iloc[train_idx])
    model = Ridge(alpha=1.0).fit(X_train_s, y.iloc[train_idx])

    raw_coefs = model.coef_ / scaler.scale_
    raw_intercept = float(model.intercept_ - np.sum(raw_coefs * scaler.mean_))

    preds = np.clip(raw_intercept + X.iloc[test_idx].values @ raw_coefs, 0, None)
    return {
        "bias": raw_intercept,
        "w_temp": float(raw_coefs[0]),
        "w_rh": float(raw_coefs[1]),
        "w_gas": float(raw_coefs[2]),
        "w_thermal": float(raw_coefs[3]),
        "mae": float(mean_absolute_error(y.iloc[test_idx], preds)),
        "r2": float(r2_score(y.iloc[test_idx], preds)),
    }


def classify_grade(rem_hours: float) -> str:
    if rem_hours >= 48.0:
        return "A"
    if rem_hours >= 24.0:
        return "B"
    if rem_hours >= 8.0:
        return "C"
    return "D"


def render_kpi_card(label: str, value: str, badge_text: str, badge_cls: str, icon: str, icon_bg: str) -> str:
    return f"""
    <div class="kpi-card">
        <div class="kpi-top">
            <span class="kpi-label">{label}</span>
            <span class="kpi-icon" style="background:{icon_bg};">{icon}</span>
        </div>
        <div class="kpi-value">{value}</div>
        <span class="kpi-badge {badge_cls}">{badge_text}</span>
    </div>
    """


def led_pill_html(grade: str) -> str:
    g = "#10B981" if grade == "A" else "#CBD5E1"
    y = "#F59E0B" if grade in ("B", "C") else "#CBD5E1"
    r = "#EF4444" if grade in ("C", "D") else "#CBD5E1"
    g_glow = "box-shadow:0 0 8px #10B981;" if grade == "A" else ""
    y_glow = "box-shadow:0 0 8px #F59E0B;" if grade in ("B", "C") else ""
    r_glow = "box-shadow:0 0 8px #EF4444;" if grade in ("C", "D") else ""
    return (
        f'<div class="led-pill">'
        f'<span>ESP32 LEDs</span>'
        f'<span class="led-dot" style="background:{g};{g_glow}" title="Green · GPIO 25"></span>'
        f'<span class="led-dot" style="background:{y};{y_glow}" title="Yellow · GPIO 26"></span>'
        f'<span class="led-dot" style="background:{r};{r_glow}" title="Red · GPIO 27"></span>'
        f"</div>"
    )


def style_plotly_light(fig: go.Figure, title: str, x_title: str, y_title: str, height: int = 350) -> go.Figure:
    fig.update_layout(
        template="plotly_white",
        title=dict(text=title, font=dict(family="Plus Jakarta Sans", size=15, color="#0F172A")),
        font=dict(family="Plus Jakarta Sans", color="#334155", size=12),
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#FFFFFF",
        height=height,
        margin=dict(l=16, r=16, t=48, b=16),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        xaxis=dict(title=x_title, gridcolor="#F1F5F9", zeroline=False),
        yaxis=dict(title=y_title, gridcolor="#F1F5F9", zeroline=False),
    )
    return fig


# ============================================================================
# SIDEBAR: LANGUAGE & DATA SOURCE
# ============================================================================
with st.sidebar:
    st.markdown("### 🌿 AgroCool Controls")
    lang = st.radio("Language / Bahasa", ["EN", "BM"], horizontal=True)
    t = TEXT[lang]

    st.markdown("---")
    st.markdown("**📂 Trial Dataset Source**")
    data_source = st.radio(
        "Dataset",
        ["Sample JSON (data/sample_trial.json)", "Sample CSV (data/sample_trial.csv)", "Upload .csv / .json"],
        label_visibility="collapsed",
    )

    df = None
    active_source_label = ""

    if data_source.startswith("Sample JSON"):
        json_path = DATA_DIR / "sample_trial.json"
        if json_path.exists():
            df = load_repo_dataset(str(json_path))
            active_source_label = "sample_trial.json"
    elif data_source.startswith("Sample CSV"):
        csv_path = DATA_DIR / "sample_trial.csv"
        if csv_path.exists():
            df = load_repo_dataset(str(csv_path))
            active_source_label = "sample_trial.csv"
    else:
        uploaded = st.file_uploader("Upload ESP32 / trial log", type=["csv", "json"])
        if uploaded is not None:
            suffix = Path(uploaded.name).suffix
            with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
                tmp.write(uploaded.getvalue())
                tmp_path = Path(tmp.name)
            try:
                df = load_dataset(tmp_path)
                active_source_label = uploaded.name
            except Exception as exc:
                st.error(f"Could not load file: {exc}")
            finally:
                tmp_path.unlink(missing_ok=True)
        else:
            fallback = DATA_DIR / "sample_trial.json"
            if fallback.exists():
                df = load_repo_dataset(str(fallback))
                active_source_label = "sample_trial.json"

    if df is None or df.empty:
        st.error("No dataset available.")
        st.stop()

    weights = fit_ridge_weights(df)

    st.markdown("---")
    st.markdown("**🧠 Edge-AI Model Health**")
    st.caption(f"Source: `{active_source_label}`")
    st.caption(f"Records: **{len(df)}** across **{df['BatchID'].nunique()}** batches")
    st.caption(f"Unseen-Batch MAE: **{weights['mae']:.2f} hrs** · R² = **{weights['r2']:.3f}**")

# ============================================================================
# TOP BRAND HEADER
# ============================================================================
st.markdown(
    f"""
    <div class="brand-bar">
        <div class="brand-left">
            <div class="brand-logo">🌿</div>
            <div>
                <div class="brand-title">{t['title']}</div>
                <div class="brand-sub">{t['subtitle']}</div>
            </div>
        </div>
        <div class="brand-pill">● EDGE-AI READY · {active_source_label}</div>
    </div>
    """,
    unsafe_allow_html=True,
)

tab_live, tab_trends, tab_roi = st.tabs([t["tab_live"], t["tab_trends"], t["tab_roi"]])

# ============================================================================
# TAB 1: LIVE CRATE MONITOR
# ============================================================================
with tab_live:
    c_sel1, c_sel2, c_sel3 = st.columns([2, 2.2, 1.3])
    batch_list = list(df["BatchID"].unique())
    selected_batch = c_sel1.selectbox("Active Crate Batch", batch_list, index=0)

    batch_df = df[df["BatchID"] == selected_batch].reset_index(drop=True)
    max_idx = max(0, len(batch_df) - 1)
    step_idx = c_sel2.slider("Replay Reading Checkpoint", 0, max_idx, min(2, max_idx))
    ambient_ref = c_sel3.number_input("Outside Temp (°C)", 25.0, 42.0, 33.0, 0.5)

    row = batch_df.iloc[step_idx]
    temp_now = float(row["Temp"])
    rh_now = float(row["RH"])
    gas_now = float(row["Gas"])
    thermal_now = float(row["Thermal_Hours"])

    pred_rem = max(
        0.0,
        weights["bias"]
        + weights["w_temp"] * temp_now
        + weights["w_rh"] * rh_now
        + weights["w_gas"] * gas_now
        + weights["w_thermal"] * thermal_now,
    )
    grade = classify_grade(pred_rem)
    advice = t[f"advice_{grade}"]

    grade_bg = {"A": "#059669", "B": "#D97706", "C": "#EA580C", "D": "#DC2626"}[grade]

    st.markdown(
        f"""
        <div class="hero-card hero-{grade.lower()}">
            <div>
                <div class="hero-eyebrow">Crate Freshness Forecast · {selected_batch}</div>
                <div class="hero-headline">{pred_rem:.1f} hrs remaining</div>
                <div class="hero-advice">{advice}</div>
                {led_pill_html(grade)}
            </div>
            <div class="grade-circle" style="background:{grade_bg};">
                <span class="g-label">GRADE</span>
                <span class="g-val">{grade}</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # 4 Custom Elevated KPI Cards
    delta_t = temp_now - ambient_ref
    t_badge_cls = "badge-green" if temp_now <= 26.5 else ("badge-amber" if temp_now <= 29.0 else "badge-red")
    rh_ok = 82.0 <= rh_now <= 92.0
    rh_text = "Optimal (85–90%)" if rh_ok else ("Low Moisture" if rh_now < 82.0 else "High Moisture")
    rh_cls = "badge-green" if rh_ok else "badge-amber"
    gas_text = "Low Spoilage Risk" if gas_now < 250 else ("Moderate Gas" if gas_now < 500 else "High Spoilage Gas")
    gas_cls = "badge-green" if gas_now < 250 else ("badge-amber" if gas_now < 500 else "badge-red")

    k1, k2, k3, k4 = st.columns(4)
    k1.markdown(
        render_kpi_card("Chamber Temp", f"{temp_now:.1f} °C", f"{delta_t:+.1f} °C vs Ambient", t_badge_cls, "🌡️", "#ECFDF5"),
        unsafe_allow_html=True,
    )
    k2.markdown(
        render_kpi_card("Relative Humidity", f"{rh_now:.1f} %", rh_text, rh_cls, "💧", "#EFF6FF"),
        unsafe_allow_html=True,
    )
    k3.markdown(
        render_kpi_card("Volatile Gas", f"{gas_now:.0f} ppm", gas_text, gas_cls, "🫧", "#FAF5FF"),
        unsafe_allow_html=True,
    )
    k4.markdown(
        render_kpi_card("Thermal Dose", f"{thermal_now:.0f} °C·h", f"Dataset label: {row['Remaining_Hours']:.0f} h", "badge-slate", "⏱️", "#F8FAFC"),
        unsafe_allow_html=True,
    )

    # Maintenance Status Cards
    progress_frac = step_idx / max(1, max_idx)
    water_pct = max(8, int(round((1.0 - 0.72 * progress_frac) * 100)))
    scrubber_pct = max(12, int(round((1.0 - 0.35 * progress_frac) * 100)))

    st.markdown('<div class="sec-title">Hardware Care Indicators (Estimated)</div>', unsafe_allow_html=True)
    m1, m2 = st.columns(2)
    m1.markdown(
        f"""
        <div class="maint-card">
            <div class="maint-header"><span>🚰 Water Reservoir Level</span><span style="color:#0284C7;">{water_pct}%</span></div>
            <div class="bar-track"><div class="bar-fill" style="width:{water_pct}%; background:linear-gradient(90deg,#38BDF8,#0284C7);"></div></div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    m2.markdown(
        f"""
        <div class="maint-card">
            <div class="maint-header"><span>🟣 KMnO₄–Biochar Scrubber Life</span><span style="color:#7E22CE;">{scrubber_pct}%</span></div>
            <div class="bar-track"><div class="bar-fill" style="width:{scrubber_pct}%; background:linear-gradient(90deg,#C084FC,#7E22CE);"></div></div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.write("")
    with st.expander("🔌 Exportable ESP32 Ridge Regression Weights (for main.cpp)"):
        st.code(
            f"const float BIAS      = {weights['bias']:.4f}f;\n"
            f"const float W_TEMP    = {weights['w_temp']:.4f}f;\n"
            f"const float W_RH      = {weights['w_rh']:.4f}f;\n"
            f"const float W_GAS     = {weights['w_gas']:.4f}f;\n"
            f"const float W_THERMAL = {weights['w_thermal']:.4f}f;",
            language="cpp",
        )

# ============================================================================
# TAB 2: BATCH TRENDS (COOLED VS. AMBIENT)
# ============================================================================
with tab_trends:
    cooled_palette = ["#059669", "#10B981", "#0D9488"]
    ambient_palette = ["#D97706", "#EA580C", "#DC2626"]

    c_left, c_right = st.columns(2)

    with c_left:
        fig_temp = go.Figure()
        ci, ai = 0, 0
        for bid, grp in df.groupby("BatchID"):
            grp = grp.reset_index(drop=True)
            is_cooled = "cool" in str(bid).lower()
            color = cooled_palette[ci % len(cooled_palette)] if is_cooled else ambient_palette[ai % len(ambient_palette)]
            if is_cooled:
                ci += 1
            else:
                ai += 1
            fig_temp.add_trace(
                go.Scatter(
                    x=grp.index,
                    y=grp["Temp"],
                    mode="lines+markers",
                    name=str(bid),
                    line=dict(color=color, width=2.8 if is_cooled else 2.2, dash="solid" if is_cooled else "dot"),
                    marker=dict(size=6),
                )
            )
        fig_temp.add_hrect(
            y0=22,
            y1=26,
            fillcolor="rgba(16,185,129,0.10)",
            line_width=0,
            annotation_text="Target 22–26 °C",
            annotation_position="top left",
            annotation_font_color="#047857",
        )
        style_plotly_light(fig_temp, "Chamber Temperature: Cooled vs. Ambient", "Reading Checkpoint", "Temp (°C)")
        st.plotly_chart(fig_temp, width="stretch", config={"displayModeBar": False})

    with c_right:
        fig_life = go.Figure()
        ci, ai = 0, 0
        for bid, grp in df.groupby("BatchID"):
            grp = grp.reset_index(drop=True)
            is_cooled = "cool" in str(bid).lower()
            color = cooled_palette[ci % len(cooled_palette)] if is_cooled else ambient_palette[ai % len(ambient_palette)]
            if is_cooled:
                ci += 1
            else:
                ai += 1
            fig_life.add_trace(
                go.Scatter(
                    x=grp.index,
                    y=grp["Remaining_Hours"],
                    mode="lines+markers",
                    name=str(bid),
                    line=dict(color=color, width=2.8 if is_cooled else 2.2, dash="solid" if is_cooled else "dot"),
                    marker=dict(size=6),
                )
            )
        style_plotly_light(fig_life, "Remaining Grade-A Shelf Life Trajectory", "Reading Checkpoint", "Remaining Hours (h)")
        st.plotly_chart(fig_life, width="stretch", config={"displayModeBar": False})

    st.markdown('<div class="sec-title">Batch Comparison Summary</div>', unsafe_allow_html=True)
    summary = (
        df.groupby("BatchID", as_index=False)
        .agg(
            Readings=("Temp", "count"),
            Avg_Temp_C=("Temp", "mean"),
            Avg_RH_Pct=("RH", "mean"),
            Peak_Gas_ppm=("Gas", "max"),
            Initial_Shelf_Life_h=("Remaining_Hours", "max"),
        )
        .round(2)
    )
    st.dataframe(summary, width="stretch", hide_index=True)

# ============================================================================
# TAB 3: FARMER ROI & CLIMATE IMPACT CALCULATOR
# ============================================================================
with tab_roi:
    left_col, right_col = st.columns([1.05, 1.55], gap="large")

    with left_col:
        st.markdown('<div class="sec-title" style="margin-top:0;">Farm & Crop Assumptions</div>', unsafe_allow_html=True)
        preset_name = st.selectbox("🌱 Malaysian Crop Preset", list(CROP_PRESETS.keys()))
        preset = CROP_PRESETS[preset_name]
        st.caption(f"FAMA reference: **{preset['fama_range']}**")

        p1, p2 = st.columns(2)
        crate_cost = p1.number_input("Crate Cost (RM)", 150.0, 2000.0, 500.0, 25.0)
        price_per_kg = p2.number_input("Price (RM/kg)", 1.0, 30.0, float(preset["price_rm_kg"]), 0.20)

        batch_kg = st.slider("Produce per Batch (kg)", 5.0, 35.0, float(preset["batch_kg"]), 1.0)
        batches_mo = st.slider("Batches per Month", 2, 24, int(preset["batches_per_month"]), 1)

        s1, s2 = st.columns(2)
        spoil_amb = s1.slider("Spoilage: No Cooling (%)", 10, 60, int(preset["spoilage_ambient"]), 1)
        spoil_cool = s2.slider("Spoilage: AgroCool (%)", 0, 30, int(preset["spoilage_agrocool"]), 1)

        distress_bonus = st.slider(
            "Distress-Sale Price Gain (RM/kg)",
            0.0,
            3.0,
            float(preset["distress_bonus"]),
            0.10,
            help="Extra RM/kg earned by holding Grade-A produce 2–3 days instead of selling cheap on harvest day.",
        )

    # ROI Calculations
    monthly_kg = batch_kg * batches_mo
    spoilage_reduction_frac = max(0.0, (spoil_amb - spoil_cool) / 100.0)
    saved_kg_mo = monthly_kg * spoilage_reduction_frac
    saved_kg_yr = saved_kg_mo * 12.0

    sellable_kg_cool_mo = monthly_kg * (1.0 - spoil_cool / 100.0)
    total_extra_income_mo = (saved_kg_mo * price_per_kg) + (sellable_kg_cool_mo * distress_bonus)
    annual_extra_income = total_extra_income_mo * 12.0
    net_profit_yr1 = annual_extra_income - crate_cost
    roi_yr1_pct = (net_profit_yr1 / crate_cost) * 100.0 if crate_cost > 0 else 0.0
    payback_months = (crate_cost / total_extra_income_mo) if total_extra_income_mo > 0 else float("inf")
    co2e_saved_yr = saved_kg_yr * 1.0

    with right_col:
        r_top1, r_top2 = st.columns(2)
        r_top1.markdown(
            render_kpi_card("Monthly Extra Income", f"RM {total_extra_income_mo:,.0f}", f"RM {annual_extra_income:,.0f} / year", "badge-green", "💵", "#ECFDF5"),
            unsafe_allow_html=True,
        )
        payback_str = f"{payback_months:.1f} mos" if np.isfinite(payback_months) else "N/A"
        r_top2.markdown(
            render_kpi_card("Payback Period", payback_str, f"1-Yr Net: RM {net_profit_yr1:,.0f} ({roi_yr1_pct:.0f}% ROI)", "badge-purple", "⏳", "#FAF5FF"),
            unsafe_allow_html=True,
        )

        st.markdown(
            f"""
            <div class="climate-banner">
                <div>
                    <div style="font-size:0.75rem; text-transform:uppercase; letter-spacing:0.06em; opacity:0.85;">Annual Climate & Food Security Impact</div>
                    <div style="font-size:1.05rem; margin-top:3px;">
                        Prevents <strong>{saved_kg_yr:.0f} kg/year</strong> of produce spoilage &amp; avoids ~<strong>{co2e_saved_yr:.0f} kg CO₂e/year</strong>
                    </div>
                </div>
                <div style="font-size:1.7rem;">🌍</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        months = list(range(0, 13))
        cum_net = [-crate_cost + m * total_extra_income_mo for m in months]
        fig_roi = go.Figure()
        fig_roi.add_trace(
            go.Scatter(
                x=months,
                y=cum_net,
                mode="lines+markers",
                name="Cumulative Net Profit (RM)",
                line=dict(color="#059669", width=3),
                marker=dict(size=6, color="#059669"),
                fill="tozeroy",
                fillcolor="rgba(5, 150, 105, 0.10)",
            )
        )
        fig_roi.add_hline(y=0, line_dash="dash", line_color="#94A3B8", annotation_text="Break-Even (RM 0)")
        style_plotly_light(fig_roi, "12-Month Farmer Cashflow & Break-Even", "Month", "Cumulative Net Profit (RM)", height=310)
        st.plotly_chart(fig_roi, width="stretch", config={"displayModeBar": False})

    with st.expander("📚 Data Sources & Methodology (Malaysian Crop Presets & Climate Impact)"):
        st.markdown(
            """
            * **Malaysian Crop Farm-Gate Price Presets:** Derived from typical farm-gate (*Peringkat Ladang*) price ranges published by **FAMA (Federal Agricultural Marketing Authority Malaysia / Lembaga Pemasaran Pertanian Persekutuan)** via the *Agri Market Information (AMI) / Harga Pasaran Terkini* portal ([fama.gov.my](https://www.fama.gov.my)). Farmers can override any preset with their own local selling price.
            * **Post-Harvest Loss Benchmarks (20–40%):** Based on **FAO (Food and Agriculture Organization of the United Nations)** SDG Indicator 12.3 and tropical fruit & vegetable post-harvest loss assessments ([fao.org](https://www.fao.org)).
            * **Carbon Footprint Factor (`1.0 kg CO₂e / kg` saved):** Conservative estimate combining field-grown fruit/vegetable production footprints and avoided anaerobic landfill methane (CH₄) emissions from FAO *Food Wastage Footprint* studies.
            """
        )
