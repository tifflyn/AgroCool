"""
AgroCool Bio-vault — Flagship 3D Digital Twin, Farmer Monitor & ROI Dashboard (English)

Two audiences, one app:
- Farmer Mode (default): 3D Bio-vault + 3 big jargon-free cards + 3 plain-language status chips.
- Management Mode: compact input strip -> live 3D twin + KPIs -> deep dives (trends, ROI, ESP32 weights).

Run locally:
    streamlit run dashboard.py
"""

from __future__ import annotations

import tempfile
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, r2_score
from sklearn.model_selection import GroupShuffleSplit
from sklearn.preprocessing import StandardScaler

from ml.train_model import FEATURE_COLUMNS, load_dataset
from ui.interactions import (
    AQUA,
    DEFAULT_AMBIENT,
    HEATWAVE_TEMP,
    LEAF,
    MANGO,
    TOMATO,
    animated_number_span,
    chart_container,
    inject_theme_css,
    render_action_bridge,
    render_kpi_card,
    render_navbar,
    render_status_chip,
    style_plotly,
)
from ui.vault_3d import render_vault_3d

# ============================================================================
# 1. PAGE CONFIG, THEME, STATE
# ============================================================================
st.set_page_config(
    page_title="AgroCool Bio-vault | 3D Digital Twin & Farmer Monitor",
    page_icon="🥭",
    layout="wide",
    initial_sidebar_state="collapsed",
)
inject_theme_css()

SRC_JSON = "Sample JSON"
SRC_CSV = "Sample CSV"
SRC_UPLOAD = "Upload file"
DATA_SOURCES = [SRC_JSON, SRC_CSV, SRC_UPLOAD]

DEFAULT_STATE = {
    "view_mode": "farmer",
    "active_nav": "overview",
    "cam_preset": "iso",
    "exploded_3d": False,
    "heatwave": False,
    "data_source": SRC_JSON,
    "ambient_ref": DEFAULT_AMBIENT,
    "vtot_ls": 6.0,
    "work_split_pct": 40,
    "scrubber_on": True,
}
for _k, _v in DEFAULT_STATE.items():
    st.session_state.setdefault(_k, _v)

# Keep widget state alive while those widgets are not rendered (e.g. when switching modes)
for _k in ("data_source", "sel_batch", "sel_step", "ambient_ref", "vtot_ls", "work_split_pct", "scrubber_on"):
    if _k in st.session_state:
        st.session_state[_k] = st.session_state[_k]

st.session_state.heatwave = abs(float(st.session_state.ambient_ref) - HEATWAVE_TEMP) < 0.01

view_mode: str = st.session_state.view_mode
active_nav: str = st.session_state.active_nav

# Rerun guard: count-up / chart reveal only on first load or a major view switch
current_view_key = f"{view_mode}:{active_nav}"
animate_now = st.session_state.get("intro_played_key") != current_view_key
st.session_state.intro_played_key = current_view_key

# ============================================================================
# 2. CONSTANTS, ML AND DATA HELPERS
# ============================================================================
ADVICE = {
    "A": "Fresh (Grade A) — safe to hold 2–3 days for a better market price.",
    "B": "Good (Grade B) — plan to sell within the next 24–48 hours.",
    "C": "Ripening fast (Grade C) — sell today or prioritise for processing.",
    "D": "Urgent (Grade D) — high spoilage risk. Move produce immediately.",
}
GRADE_COLOR = {"A": LEAF, "B": "#D97706", "C": "#EA580C", "D": TOMATO}

BANANA_KEY = "Banana (Pisang Berangan / Mas)"
CROP_PRESETS = {
    BANANA_KEY: {"price_rm_kg": 4.00, "fama_range": "RM 3.00–4.50/kg (farm-gate)", "batch_kg": 15.0, "batches_per_month": 8, "spoilage_ambient": 30, "spoilage_agrocool": 10, "distress_bonus": 0.50},
    "Tomato (Tanah Tinggi / Lowland)": {"price_rm_kg": 4.00, "fama_range": "RM 2.50–5.00/kg (farm-gate)", "batch_kg": 15.0, "batches_per_month": 10, "spoilage_ambient": 35, "spoilage_agrocool": 12, "distress_bonus": 0.60},
    "Red Chili (Cili Merah Kulai)": {"price_rm_kg": 9.00, "fama_range": "RM 7.00–11.00/kg (farm-gate)", "batch_kg": 10.0, "batches_per_month": 8, "spoilage_ambient": 28, "spoilage_agrocool": 10, "distress_bonus": 1.00},
    "Mustard Greens (Sawi Hijau)": {"price_rm_kg": 3.20, "fama_range": "RM 2.00–4.00/kg (farm-gate)", "batch_kg": 12.0, "batches_per_month": 12, "spoilage_ambient": 40, "spoilage_agrocool": 15, "distress_bonus": 0.40},
}

OPEN_CRATE_RH = 62.0  # typical outdoor afternoon humidity used for the open-crate baseline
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
    model = Ridge(alpha=1.0).fit(scaler.fit_transform(X.iloc[train_idx]), y.iloc[train_idx])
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


def predict_hours(w: dict, temp: float, rh: float, gas: float, thermal: float) -> float:
    return max(0.0, w["bias"] + w["w_temp"] * temp + w["w_rh"] * rh + w["w_gas"] * gas + w["w_thermal"] * thermal)


def classify_grade(rem_hours: float) -> str:
    if rem_hours >= 48.0:
        return "A"
    if rem_hours >= 24.0:
        return "B"
    if rem_hours >= 8.0:
        return "C"
    return "D"


def get_active_dataset(uploaded_file=None) -> tuple[pd.DataFrame, str]:
    src = st.session_state.data_source
    if src == SRC_UPLOAD:
        if uploaded_file is not None:
            suffix = Path(uploaded_file.name).suffix
            with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
                tmp.write(uploaded_file.getvalue())
                tmp_path = Path(tmp.name)
            try:
                st.session_state._up_df = load_dataset(tmp_path)
                st.session_state._up_name = uploaded_file.name
            except Exception as exc:  # noqa: BLE001
                st.error(f"Could not load uploaded file: {exc}")
            finally:
                tmp_path.unlink(missing_ok=True)
        if "_up_df" in st.session_state:
            return st.session_state._up_df, st.session_state._up_name
    path = DATA_DIR / ("sample_trial.csv" if src == SRC_CSV else "sample_trial.json")
    if not path.exists():
        path = DATA_DIR / "sample_trial.json"
    return load_repo_dataset(str(path)), f"data/{path.name}"


def batch_step_controls(df: pd.DataFrame, col_batch, col_step) -> tuple[object, int, int]:
    batches = list(df["BatchID"].unique())
    if st.session_state.get("sel_batch") not in batches:
        st.session_state.pop("sel_batch", None)
    batch = col_batch.selectbox("Crate batch", batches, key="sel_batch")
    max_idx = max(0, int((df["BatchID"] == batch).sum()) - 1)
    if max_idx >= 1:
        cur = int(st.session_state.get("sel_step", min(2, max_idx)))
        st.session_state.sel_step = min(max(cur, 0), max_idx)
        step_idx = col_step.slider("Storage checkpoint", 0, max_idx, key="sel_step")
    else:
        step_idx = 0
        col_step.caption("This batch has a single reading.")
    return batch, int(step_idx), max_idx


def build_context(df: pd.DataFrame, weights: dict, batch, step_idx: int, max_idx: int) -> dict:
    batch_df = df[df["BatchID"] == batch].reset_index(drop=True)
    row = batch_df.iloc[min(step_idx, len(batch_df) - 1)]
    temp_now, rh_now = float(row["Temp"]), float(row["RH"])
    gas_now, thermal_now = float(row["Gas"]), float(row["Thermal_Hours"])
    pred_rem = predict_hours(weights, temp_now, rh_now, gas_now, thermal_now)
    progress = step_idx / max(1, max_idx)
    return {
        "batch": batch,
        "step": step_idx,
        "temp": temp_now,
        "rh": rh_now,
        "gas": gas_now,
        "thermal": thermal_now,
        "label_hours": float(row["Remaining_Hours"]),
        "pred_rem": pred_rem,
        "grade": classify_grade(pred_rem),
        "water_pct": max(8, int(round((1.0 - 0.72 * progress) * 100))),
        "scrubber_pct": max(12, int(round((1.0 - 0.35 * progress) * 100))),
        "ambient": float(st.session_state.ambient_ref),
    }


def estimate_vs_open_crate(weights: dict, ctx: dict) -> tuple[float, float, float]:
    """Model estimate for an identical crate left open at outside conditions."""
    elapsed_h = ctx["thermal"] / max(ctx["temp"], 1.0)
    open_hours = predict_hours(weights, ctx["ambient"], OPEN_CRATE_RH, ctx["gas"], ctx["ambient"] * elapsed_h)
    gain_h = max(0.0, ctx["pred_rem"] - open_hours)
    cooler = max(0.0, ctx["ambient"] - ctx["temp"])
    p = CROP_PRESETS[BANANA_KEY]
    saved_kg_yr = p["batch_kg"] * p["batches_per_month"] * 12 * (p["spoilage_ambient"] - p["spoilage_agrocool"]) / 100.0
    return cooler, gain_h, saved_kg_yr


def led_pill_html(grade: str) -> str:
    g = "#10B981" if grade == "A" else "#D9D2C3"
    y = "#F59E0B" if grade in ("B", "C") else "#D9D2C3"
    r = "#EF4444" if grade in ("C", "D") else "#D9D2C3"
    g_glow = "box-shadow:0 0 8px #10B981;" if grade == "A" else ""
    y_glow = "box-shadow:0 0 8px #F59E0B;" if grade in ("B", "C") else ""
    r_glow = "box-shadow:0 0 8px #EF4444;" if grade in ("C", "D") else ""
    return (
        f'<div class="led-pill"><span>ESP32 LEDs</span>'
        f'<span class="led-dot" style="background:{g};{g_glow}"></span>'
        f'<span class="led-dot" style="background:{y};{y_glow}"></span>'
        f'<span class="led-dot" style="background:{r};{r_glow}"></span></div>'
    )


# ============================================================================
# 3. NAVIGATION SHELL
# ============================================================================
render_action_bridge()
render_navbar(active_nav=active_nav, view_mode=view_mode, animate_now=animate_now, heatwave=bool(st.session_state.heatwave))


# ============================================================================
# 4. VIEWS
# ============================================================================
def render_3d(ctx: dict, height: int) -> None:
    render_vault_3d(
        temp_now=ctx["temp"],
        rh_now=ctx["rh"],
        gas_now=ctx["gas"],
        pred_rem=ctx["pred_rem"],
        grade=ctx["grade"],
        water_pct=ctx["water_pct"],
        scrubber_pct=ctx["scrubber_pct"],
        selected_batch=str(ctx["batch"]),
        ambient_temp=ctx["ambient"],
        vtot_ls=float(st.session_state.vtot_ls),
        work_split_pct=int(st.session_state.work_split_pct),
        scrubber_on=bool(st.session_state.scrubber_on),
        camera_preset=st.session_state.cam_preset,
        exploded_default=bool(st.session_state.exploded_3d),
        height=height,
    )


def farmer_status_chips(ctx: dict) -> str:
    t, rh, gas = ctx["temp"], ctx["rh"], ctx["gas"]
    if t <= 26.5:
        cool = ("Cool enough", LEAF, "Your produce is staying fresh.")
    elif t <= 29.0:
        cool = ("Getting warm", "#D97706", "Keep the lid closed and check the water tank.")
    else:
        cool = ("Too warm", TOMATO, "Move the crate to shade and refill the water tank.")
    if rh < 80:
        moist = ("Too dry", "#D97706", "Produce may shrivel. Check the wet pads and water tank.")
    elif rh <= 92:
        moist = ("Just right", LEAF, "Good moisture keeps weight and freshness.")
    else:
        moist = ("Too damp", TOMATO, "Mould risk. Open the lid briefly to air it out.")
    if gas < 250:
        air = ("Clean air", LEAF, "No ripening or spoilage gas build-up.")
    elif gas < 500:
        air = ("Gas rising", "#D97706", "Check that the purple scrubber is still working.")
    else:
        air = ("Spoilage gas high", TOMATO, "Remove soft or damaged fruit now.")
    return (
        render_status_chip(icon="🌡️", icon_bg="#E0F2FE", title="Crate temperature", status=f"{cool[0]} · {t:.1f} °C", status_color=cool[1], tip=cool[2]),
        render_status_chip(icon="💧", icon_bg="#E0F2FE", title="Moisture", status=f"{moist[0]} · {rh:.0f}%", status_color=moist[1], tip=moist[2]),
        render_status_chip(icon="🍃", icon_bg="#E8F5EC", title="Air quality", status=air[0], status_color=air[1], tip=air[2]),
    )


def render_impact_strip(weights: dict, ctx: dict) -> None:
    cooler, gain_h, saved_kg = estimate_vs_open_crate(weights, ctx)
    badge = f'<span class="impact-badge">🔥 Johor heatwave · {ctx["ambient"]:.0f} °C outside</span>' if st.session_state.heatwave else ""
    cls = "awake-card" if animate_now else ""
    tiles = [
        ("🌡️ Cooler by", animated_number_span(cooler, decimals=1, suffix=" °C", animate_now=animate_now), f"vs {ctx['ambient']:.0f} °C outside"),
        ("⏳ Extra shelf life", animated_number_span(gain_h, decimals=0, prefix="+", suffix=" h", animate_now=animate_now), "vs an open crate (model estimate)"),
        ("🍌 Food saved", animated_number_span(saved_kg, decimals=0, suffix=" kg/yr", animate_now=animate_now), "Banana preset · FAMA price range"),
    ]
    tiles_html = "".join(
        f'<div class="impact-tile accent-top {cls}" style="animation-delay:{i * 60}ms;"><div class="impact-lab">{lab}</div><div class="impact-num">{num}</div><div class="impact-sub">{sub}</div></div>'
        for i, (lab, num, sub) in enumerate(tiles)
    )
    st.markdown(
        f'<div class="impact-head"><div class="impact-title">AgroCool vs an open crate</div>{badge}</div><div class="impact-grid">{tiles_html}</div>',
        unsafe_allow_html=True,
    )


def render_farmer_overview(df: pd.DataFrame, weights: dict) -> None:
    with st.container(key="farmer_inputs"):
        c1, c2 = st.columns([1, 1.6], gap="medium")
        batch, step_idx, max_idx = batch_step_controls(df, c1, c2)
    ctx = build_context(df, weights, batch, step_idx, max_idx)
    render_3d(ctx, 500)

    grade = ctx["grade"]
    anim = "awake-card" if animate_now else ""
    scrubber_state = "fresh" if ctx["scrubber_pct"] > 35 else "replace soon"
    f1, f2, f3 = st.columns(3, gap="medium")
    with f1:
        hours_html = animated_number_span(ctx["pred_rem"], decimals=1, suffix=" hrs", animate_now=animate_now)
        st.markdown(
            f'<div class="farmer-card accent-top {anim}"><div class="farmer-eyebrow">Remaining freshness</div>'
            f'<div class="farmer-big-num">{hours_html}</div>'
            f'<div class="farmer-sub">About <strong>{ctx["pred_rem"] / 24.0:.1f} days</strong> of Grade-A shelf life left inside the Bio-vault.</div></div>',
            unsafe_allow_html=True,
        )
    with f2:
        st.markdown(
            f'<div class="farmer-card accent-top {anim}" style="animation-delay:60ms;">'
            f'<div style="display:flex; justify-content:space-between; align-items:center; gap:12px;"><div>'
            f'<div class="farmer-eyebrow">What to do</div>'
            f'<div style="font-size:0.96rem; font-weight:800; line-height:1.35;">{ADVICE[grade]}</div>{led_pill_html(grade)}</div>'
            f'<div class="grade-badge-lg" style="background:{GRADE_COLOR[grade]};">'
            f'<span style="font-size:0.6rem; letter-spacing:0.08em; opacity:0.9;">GRADE</span>'
            f'<span style="font-size:1.9rem; line-height:1;">{grade}</span></div></div></div>',
            unsafe_allow_html=True,
        )
    with f3:
        st.markdown(
            f'<div class="farmer-card accent-top {anim}" style="animation-delay:120ms;">'
            f'<div class="farmer-eyebrow">Simple crate care</div>'
            f'<div style="font-size:0.92rem; font-weight:800; color:#0369A1;">🌡️ {ctx["temp"]:.1f} °C inside '
            f'<span style="color:#6B7A70; font-weight:500;">({ctx["temp"] - ctx["ambient"]:+.1f} °C vs outside)</span></div>'
            f'<div class="care-row"><div class="care-head"><span>🚰 Water tank</span><span style="color:#0369A1;">{ctx["water_pct"]}%</span></div>'
            f'<div class="care-track"><div class="care-fill" style="width:{ctx["water_pct"]}%; background:linear-gradient(90deg,#38BDF8,#0284C7);"></div></div></div>'
            f'<div class="care-row"><div class="care-head"><span>🟣 Ethylene scrubber · {scrubber_state}</span><span style="color:#86198F;">{ctx["scrubber_pct"]}%</span></div>'
            f'<div class="care-track"><div class="care-fill" style="width:{ctx["scrubber_pct"]}%; background:linear-gradient(90deg,#E879F9,#A21CAF);"></div></div></div></div>',
            unsafe_allow_html=True,
        )

    st.write("")
    chips = farmer_status_chips(ctx)
    k1, k2, k3 = st.columns(3, gap="medium")
    for col, chip in zip((k1, k2, k3), chips):
        col.markdown(chip, unsafe_allow_html=True)

    if st.session_state.heatwave:
        render_impact_strip(weights, ctx)


def render_management_overview(df: pd.DataFrame, weights: dict, batch, step_idx: int, max_idx: int) -> None:
    ctx = build_context(df, weights, batch, step_idx, max_idx)
    col3d, colk = st.columns([2.3, 1], gap="medium")
    with col3d:
        render_3d(ctx, 500)
    with colk:
        grade = ctx["grade"]
        delta_t = ctx["temp"] - ctx["ambient"]
        t_cls = "badge-green" if ctx["temp"] <= 26.5 else ("badge-amber" if ctx["temp"] <= 29.0 else "badge-red")
        rh_ok = 82.0 <= ctx["rh"] <= 92.0
        gas_cls = "badge-green" if ctx["gas"] < 250 else ("badge-amber" if ctx["gas"] < 500 else "badge-red")
        gas_txt = "Low risk" if ctx["gas"] < 250 else ("Moderate" if ctx["gas"] < 500 else "High gas")
        cards = [
            render_kpi_card(label="Shelf life left", value_html=animated_number_span(ctx["pred_rem"], decimals=1, suffix=" h", animate_now=animate_now),
                            badge_text=f"Grade {grade} · MAE {weights['mae']:.1f} h", badge_cls="badge-green" if grade == "A" else ("badge-amber" if grade in ("B", "C") else "badge-red"),
                            icon="🌿", icon_bg="#E8F5EC", animate_now=animate_now, stagger_idx=0),
            render_kpi_card(label="Chamber temp", value_html=animated_number_span(ctx["temp"], decimals=1, suffix=" °C", animate_now=animate_now),
                            badge_text=f"{delta_t:+.1f} °C vs outside", badge_cls=t_cls, icon="🌡️", icon_bg="#E0F2FE", animate_now=animate_now, stagger_idx=1),
            render_kpi_card(label="Relative humidity", value_html=animated_number_span(ctx["rh"], decimals=1, suffix=" %", animate_now=animate_now),
                            badge_text="Optimal 85–90%" if rh_ok else ("Low moisture" if ctx["rh"] < 82.0 else "High moisture"), badge_cls="badge-aqua" if rh_ok else "badge-amber",
                            icon="💧", icon_bg="#E0F2FE", animate_now=animate_now, stagger_idx=2),
            render_kpi_card(label="Volatile gas", value_html=animated_number_span(ctx["gas"], decimals=0, suffix=" ppm", animate_now=animate_now),
                            badge_text=f"{gas_txt} · {ctx['thermal']:.0f} °C·h", badge_cls=gas_cls, icon="🫧", icon_bg="#FAE8FF", animate_now=animate_now, stagger_idx=3),
        ]
        st.markdown("".join(cards), unsafe_allow_html=True)

    with st.expander("⚙️ M-Cycle operating parameters (advanced)"):
        p1, p2, p3 = st.columns(3)
        p1.slider("Total intake flow V̇ (L/s)", 2.0, 10.0, step=0.2, key="vtot_ls")
        p2.slider("Working air split r (%)", 20, 60, step=2, key="work_split_pct")
        p3.toggle("KMnO₄–biochar scrubber fan", key="scrubber_on")

    render_impact_strip(weights, ctx)

    st.markdown('<div class="sec-title">Go deeper</div>', unsafe_allow_html=True)
    st.markdown(
        '<div class="deep-grid">'
        '<div class="deep-card" data-ag-action="nav_trends" role="button" tabindex="0"><div class="deep-title">📈 Batch Trends</div><div class="deep-desc">Cooled vs ambient temperature and shelf-life decay across every trial batch.</div></div>'
        '<div class="deep-card" data-ag-action="nav_roi" role="button" tabindex="0"><div class="deep-title">💰 ROI & Climate</div><div class="deep-desc">Malaysian FAMA crop presets, payback period and CO₂e avoided.</div></div>'
        '<div class="deep-card" data-ag-action="nav_hardware" role="button" tabindex="0"><div class="deep-title">🧠 Edge-AI & Hardware</div><div class="deep-desc">Ridge weights for the ESP32, accuracy (MAE / R²) and wiring pinout.</div></div>'
        '</div>',
        unsafe_allow_html=True,
    )


def render_trends_view(df: pd.DataFrame) -> None:
    cooled_palette = [LEAF, "#34A06B", "#0D9488"]
    ambient_palette = [MANGO, TOMATO, "#B45309"]

    def build(y_col: str) -> go.Figure:
        fig = go.Figure()
        ci = ai = 0
        for bid, grp in df.groupby("BatchID"):
            grp = grp.reset_index(drop=True)
            is_cooled = "cool" in str(bid).lower()
            color = cooled_palette[ci % 3] if is_cooled else ambient_palette[ai % 3]
            ci, ai = (ci + 1, ai) if is_cooled else (ci, ai + 1)
            fig.add_trace(go.Scatter(x=grp.index, y=grp[y_col], mode="lines+markers", name=str(bid),
                                     line=dict(color=color, width=2.8 if is_cooled else 2.2, dash="solid" if is_cooled else "dot"), marker=dict(size=5)))
        return fig

    c_left, c_right = st.columns(2, gap="medium")
    with c_left:
        fig_t = build("Temp")
        fig_t.add_hrect(y0=22, y1=26, fillcolor="rgba(31,122,77,0.09)", line_width=0)
        fig_t.add_annotation(xref="paper", x=1, yref="y", y=24, text="Target<br>22–26 °C", showarrow=False, xanchor="left", xshift=6, font=dict(size=10, color=LEAF))
        style_plotly(fig_t, "Chamber temperature: cooled vs ambient", "Reading checkpoint", "Temperature (°C)", right_margin=78)
        with chart_container("trend_temp", animate_now):
            st.plotly_chart(fig_t, width="stretch", config={"displayModeBar": False})
    with c_right:
        fig_l = build("Remaining_Hours")
        for y, txt in ((48, "Grade A<br>≥ 48 h"), (24, "Grade B<br>≥ 24 h")):
            fig_l.add_hline(y=y, line_dash="dot", line_color="#D9C9A8", line_width=1)
            fig_l.add_annotation(xref="paper", x=1, yref="y", y=y, text=txt, showarrow=False, xanchor="left", xshift=6, font=dict(size=10, color="#8A6D2F"))
        style_plotly(fig_l, "Remaining Grade-A shelf-life trajectory", "Reading checkpoint", "Remaining hours (h)", right_margin=78)
        with chart_container("trend_life", animate_now):
            st.plotly_chart(fig_l, width="stretch", config={"displayModeBar": False})

    st.markdown('<div class="sec-title">Batch comparison summary</div>', unsafe_allow_html=True)
    summary = (
        df.groupby("BatchID", as_index=False)
        .agg(Readings=("Temp", "count"), Avg_Temp_C=("Temp", "mean"), Avg_RH_Pct=("RH", "mean"), Peak_Gas_ppm=("Gas", "max"), Initial_Shelf_Life_h=("Remaining_Hours", "max"))
        .round(2)
    )
    st.dataframe(summary, width="stretch", hide_index=True)


def render_roi_view() -> None:
    left, right = st.columns([1.05, 1.55], gap="large")
    with left:
        st.markdown('<div class="sec-title" style="margin-top:0;">Malaysian farm & crop assumptions</div>', unsafe_allow_html=True)
        preset_name = st.selectbox("Malaysian crop preset", list(CROP_PRESETS.keys()))
        preset = CROP_PRESETS[preset_name]
        st.caption(f"FAMA reference range: **{preset['fama_range']}**")
        p1, p2 = st.columns(2)
        crate_cost = p1.number_input("Crate cost (RM)", 150.0, 2000.0, 500.0, 25.0)
        price_per_kg = p2.number_input("Farm-gate price (RM/kg)", 1.0, 30.0, float(preset["price_rm_kg"]), 0.20)
        batch_kg = st.slider("Produce per batch (kg)", 5.0, 35.0, float(preset["batch_kg"]), 1.0)
        batches_mo = st.slider("Batches per month", 2, 24, int(preset["batches_per_month"]), 1)
        s1, s2 = st.columns(2)
        spoil_amb = s1.slider("Spoilage: no cooling (%)", 10, 60, int(preset["spoilage_ambient"]), 1)
        spoil_cool = s2.slider("Spoilage: AgroCool (%)", 0, 30, int(preset["spoilage_agrocool"]), 1)
        distress_bonus = st.slider("Distress-sale price gain (RM/kg)", 0.0, 3.0, float(preset["distress_bonus"]), 0.10,
                                   help="Extra RM/kg earned by holding Grade-A produce 2–3 days instead of selling cheap on harvest day.")

    monthly_kg = batch_kg * batches_mo
    saved_kg_mo = monthly_kg * max(0.0, (spoil_amb - spoil_cool) / 100.0)
    saved_kg_yr = saved_kg_mo * 12.0
    sellable_kg_cool_mo = monthly_kg * (1.0 - spoil_cool / 100.0)
    extra_income_mo = saved_kg_mo * price_per_kg + sellable_kg_cool_mo * distress_bonus
    annual_extra = extra_income_mo * 12.0
    net_yr1 = annual_extra - crate_cost
    roi_pct = (net_yr1 / crate_cost) * 100.0 if crate_cost > 0 else 0.0
    payback = (crate_cost / extra_income_mo) if extra_income_mo > 0 else float("inf")

    with right:
        r1, r2 = st.columns(2)
        r1.markdown(render_kpi_card(label="Monthly extra income", value_html=animated_number_span(extra_income_mo, decimals=0, prefix="RM ", comma=True, animate_now=animate_now),
                                    badge_text=f"RM {annual_extra:,.0f} / year", badge_cls="badge-green", icon="💵", icon_bg="#E8F5EC", animate_now=animate_now, stagger_idx=0), unsafe_allow_html=True)
        payback_html = animated_number_span(payback, decimals=1, suffix=" mos", animate_now=animate_now) if np.isfinite(payback) else "N/A"
        r2.markdown(render_kpi_card(label="Payback period", value_html=payback_html, badge_text=f"1-yr net RM {net_yr1:,.0f} ({roi_pct:.0f}% ROI)", badge_cls="badge-purple",
                                    icon="⏳", icon_bg="#FAE8FF", animate_now=animate_now, stagger_idx=1), unsafe_allow_html=True)
        st.markdown(
            f'<div class="climate-banner"><div><div style="font-size:0.74rem; text-transform:uppercase; letter-spacing:0.06em; opacity:0.86;">Annual climate &amp; food security impact</div>'
            f'<div style="font-size:1.03rem; margin-top:3px;">Prevents <strong>{saved_kg_yr:.0f} kg/year</strong> of produce spoilage &amp; avoids ~<strong>{saved_kg_yr:.0f} kg CO₂e/year</strong></div></div>'
            f'<div style="font-size:1.65rem;">🌍</div></div>',
            unsafe_allow_html=True,
        )
        months = list(range(0, 13))
        cum = [-crate_cost + m * extra_income_mo for m in months]
        fig = go.Figure(go.Scatter(x=months, y=cum, mode="lines+markers", name="Cumulative net profit (RM)", line=dict(color=LEAF, width=3),
                                   marker=dict(size=6, color=LEAF), fill="tozeroy", fillcolor="rgba(31,122,77,0.10)"))
        fig.add_hline(y=0, line_dash="dash", line_color="#B8AD98", annotation_text="Break-even", annotation_position="top left", annotation_font=dict(size=10, color="#6B7A70"))
        style_plotly(fig, "12-month farmer cashflow & break-even", "Month", "Cumulative net profit (RM)", height=330, legend=False)
        with chart_container("roi_cash", animate_now):
            st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})

    with st.expander("📚 Data sources & methodology (Malaysian crop presets & climate impact)"):
        st.markdown(
            "* **Crop farm-gate price presets:** typical farm-gate (*Peringkat Ladang*) ranges published by **FAMA** (Federal Agricultural Marketing Authority Malaysia) via its Agri Market Information portal ([fama.gov.my](https://www.fama.gov.my)). Farmers can override any preset with their own price.\n"
            "* **Post-harvest loss benchmarks (20–40%):** based on **FAO** SDG Indicator 12.3 and tropical fruit & vegetable post-harvest loss assessments ([fao.org](https://www.fao.org)).\n"
            "* **Carbon factor (`1.0 kg CO₂e / kg` saved):** conservative estimate combining field-grown produce footprints and avoided landfill methane, informed by FAO *Food Wastage Footprint* studies."
        )


def render_hardware_view(weights: dict, source_label: str, df: pd.DataFrame) -> None:
    c1, c2 = st.columns(2, gap="large")
    with c1:
        st.markdown('<div class="sec-title" style="margin-top:0;">Exportable ESP32 Ridge regression weights</div>', unsafe_allow_html=True)
        st.caption(f"Leakage-free `GroupShuffleSplit` by `BatchID` + `StandardScaler`, trained on `{source_label}` ({len(df)} rows, {df['BatchID'].nunique()} batches).")
        w1, w2 = st.columns(2)
        w1.markdown(render_kpi_card(label="Unseen-batch MAE", value_html=animated_number_span(weights["mae"], decimals=2, suffix=" hrs", animate_now=animate_now),
                                    badge_text="Mean absolute error", badge_cls="badge-green", icon="🎯", icon_bg="#E8F5EC", animate_now=animate_now, stagger_idx=0), unsafe_allow_html=True)
        w2.markdown(render_kpi_card(label="Unseen-batch R²", value_html=animated_number_span(weights["r2"], decimals=3, animate_now=animate_now),
                                    badge_text="Explained variance", badge_cls="badge-aqua", icon="📐", icon_bg="#E0F2FE", animate_now=animate_now, stagger_idx=1), unsafe_allow_html=True)
        st.code(
            "// Paste into firmware/src/main.cpp (raw-space unscaled weights)\n"
            f"const float BIAS      = {weights['bias']:.4f}f;\n"
            f"const float W_TEMP    = {weights['w_temp']:.4f}f;\n"
            f"const float W_RH      = {weights['w_rh']:.4f}f;\n"
            f"const float W_GAS     = {weights['w_gas']:.4f}f;\n"
            f"const float W_THERMAL = {weights['w_thermal']:.4f}f;",
            language="cpp",
        )
    with c2:
        st.markdown('<div class="sec-title" style="margin-top:0;">ESP32 Dev Module pinout & edge loop</div>', unsafe_allow_html=True)
        pinout = pd.DataFrame([
            {"Component": "AHT20 (temp & RH)", "Interface": "I2C 3.3V", "ESP32 pin": "GPIO 21 (SDA), 22 (SCL)", "Role": "Chamber microclimate"},
            {"Component": "MQ-135 (spoilage gas)", "Interface": "Analog ADC", "ESP32 pin": "GPIO 34 (1k + 2k divider)", "Role": "Volatile headspace gas"},
            {"Component": "SSD1306 OLED 128x64", "Interface": "I2C 0x3C", "ESP32 pin": "GPIO 21 (SDA), 22 (SCL)", "Role": "Offline grade & hours"},
            {"Component": "Status LEDs G / Y / R", "Interface": "Digital out", "ESP32 pin": "GPIO 25, 26, 27 (220 Ω)", "Role": "Instant Grade A–D"},
            {"Component": "Internal NVS flash", "Interface": "Preferences.h", "ESP32 pin": "On-chip", "Role": "Persists thermalHours"},
        ])
        st.dataframe(pinout, width="stretch", hide_index=True)
        st.info("Inference runs locally on the ESP32 every 15 minutes, with no Wi-Fi or cloud needed.")


# ============================================================================
# 5. MANAGEMENT INPUT STRIP + ROUTER
# ============================================================================
def render_input_strip() -> tuple[pd.DataFrame, str, object, int, int]:
    with st.container(key="inputstrip"):
        c1, c2, c3, c4 = st.columns([1.25, 1.25, 1.6, 1.0], gap="medium")
        src = c1.selectbox("Dataset", DATA_SOURCES, key="data_source")
        uploaded = c1.file_uploader("Trial log (.csv / .json)", type=["csv", "json"], key="trial_upload") if src == SRC_UPLOAD else None
        df, label = get_active_dataset(uploaded)
        batch, step_idx, max_idx = batch_step_controls(df, c2, c3)
        c4.number_input("Outside temp (°C)", 25.0, 42.0, step=0.5, key="ambient_ref")
    return df, label, batch, step_idx, max_idx


if view_mode == "management":
    df, source_label, sel_batch, sel_step_idx, sel_max_idx = render_input_strip()
else:
    df, source_label = get_active_dataset(None)
    sel_batch, sel_step_idx, sel_max_idx = None, 0, 0

weights = fit_ridge_weights(df)

if active_nav == "trends":
    render_trends_view(df)
elif active_nav == "roi":
    render_roi_view()
elif active_nav == "hardware":
    render_hardware_view(weights, source_label, df)
elif view_mode == "farmer":
    render_farmer_overview(df, weights)
else:
    render_management_overview(df, weights, sel_batch, sel_step_idx, sel_max_idx)
