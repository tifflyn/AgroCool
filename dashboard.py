"""
AgroCool Bio-vault — Flagship 3D Digital Twin, Farmer Monitor & ROI Dashboard (English / BI)

Dual-Mode Pitch Architecture:
- Farmer Mode (default): Centered live-synced 3D Bio-vault + 3 oversized, jargon-free farmer cards.
- Management / Pro Mode: Left single-open accordion drawer + centered 3D Bio-vault + full KPI grid,
  Batch Trends (Cooled vs. Ambient), Malaysian FAMA ROI & Climate Calculator, and ESP32 Ridge weights.

Run locally:
    streamlit run dashboard.py
"""

from __future__ import annotations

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
from ui.interactions import (
    animated_number_span,
    inject_theme_css,
    render_kpi_card,
    render_navbar_and_controller,
    render_plotly_chart,
    style_plotly_light,
)
from ui.vault_3d import render_vault_3d

# ============================================================================
# 1. PAGE CONFIG & GLOBAL THEME
# ============================================================================
st.set_page_config(
    page_title="AgroCool Bio-vault | 3D Digital Twin & Farmer Monitor",
    page_icon="🌿",
    layout="wide",
    initial_sidebar_state="collapsed",
)
inject_theme_css()

# ============================================================================
# 2. SESSION STATE & QUERY-PARAM ROUTING
# ============================================================================
qp = st.query_params


def _qp_str(key: str, default: str) -> str:
    val = qp.get(key, default)
    return str(val) if val is not None else default


if "view_mode" not in st.session_state:
    st.session_state.view_mode = "farmer"
if "active_nav" not in st.session_state:
    st.session_state.active_nav = "overview"
if "cam_preset" not in st.session_state:
    st.session_state.cam_preset = "iso"
if "exploded_3d" not in st.session_state:
    st.session_state.exploded_3d = False
if "open_accordion" not in st.session_state:
    st.session_state.open_accordion = "dataset"
if "data_source" not in st.session_state:
    st.session_state.data_source = "Sample JSON (data/sample_trial.json)"
if "vtot_ls" not in st.session_state:
    st.session_state.vtot_ls = 6.0
if "work_split_pct" not in st.session_state:
    st.session_state.work_split_pct = 40
if "scrubber_on" not in st.session_state:
    st.session_state.scrubber_on = True
if "ambient_ref" not in st.session_state:
    st.session_state.ambient_ref = 33.0

# Sync incoming query parameters from top navbar / mega-panel / Ctrl+K command palette
if "mode" in qp and _qp_str("mode", "") in ("farmer", "management"):
    st.session_state.view_mode = _qp_str("mode", "farmer")
if "nav" in qp and _qp_str("nav", "") in ("overview", "trends", "roi", "hardware"):
    st.session_state.active_nav = _qp_str("nav", "overview")
if "cam" in qp and _qp_str("cam", "") in ("iso", "mcycle", "bottom", "top"):
    st.session_state.cam_preset = _qp_str("cam", "iso")
if "explode" in qp:
    st.session_state.exploded_3d = _qp_str("explode", "0") == "1"
if "acc" in qp and _qp_str("acc", "") in ("dataset", "sim3d", "model"):
    st.session_state.open_accordion = _qp_str("acc", "dataset")

view_mode: str = st.session_state.view_mode
active_nav: str = st.session_state.active_nav

# Rerun Guard: only play Data Awakening count-up & line-draw on initial load or major mode/nav switch
current_view_key = f"{view_mode}:{active_nav}"
animate_now = st.session_state.get("intro_played_key") != current_view_key
st.session_state.intro_played_key = current_view_key

# ============================================================================
# 3. MALAYSIAN FAMA CROP PRESETS & ML HELPERS
# ============================================================================
ADVICE = {
    "A": "Fresh (Grade A) — Safe to hold 2–3 days for a better market price.",
    "B": "Good (Grade B) — Plan to sell within the next 24–48 hours.",
    "C": "Ripening Fast (Grade C) — Sell today or prioritize for processing.",
    "D": "Urgent (Grade D) — High spoilage risk. Move produce immediately.",
}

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


def get_active_dataset(uploaded_file=None) -> tuple[pd.DataFrame, str]:
    src = st.session_state.data_source
    if src == "Upload .csv / .json" and uploaded_file is not None:
        suffix = Path(uploaded_file.name).suffix
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            tmp.write(uploaded_file.getvalue())
            tmp_path = Path(tmp.name)
        try:
            loaded = load_dataset(tmp_path)
            st.session_state._uploaded_df = loaded
            st.session_state._uploaded_name = uploaded_file.name
            return loaded, uploaded_file.name
        except Exception as exc:
            st.error(f"Could not load uploaded file: {exc}")
        finally:
            tmp_path.unlink(missing_ok=True)
    elif src == "Upload .csv / .json" and "_uploaded_df" in st.session_state:
        return st.session_state._uploaded_df, st.session_state._uploaded_name

    if src.startswith("Sample CSV"):
        p = DATA_DIR / "sample_trial.csv"
        if p.exists():
            return load_repo_dataset(str(p)), "data/sample_trial.csv"

    p = DATA_DIR / "sample_trial.json"
    return load_repo_dataset(str(p)), "data/sample_trial.json"


# ============================================================================
# 4. RENDER TOP HORIZONTAL NAVBAR + HOVER MEGA-PANEL + CTRL+K PALETTE
# ============================================================================
render_navbar_and_controller(
    active_nav=active_nav,
    view_mode=view_mode,
    animate_now=animate_now,
)

# ============================================================================
# 5. SHARED VIEW RENDERERS (TRENDS, ROI, HARDWARE)
# ============================================================================
def render_trends_view(df: pd.DataFrame) -> None:
    cooled_palette = ["#1B5E20", "#2D6A4F", "#0D9488"]
    ambient_palette = ["#D97706", "#EA580C", "#DC2626"]

    c_left, c_right = st.columns(2, gap="medium")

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
            fillcolor="rgba(27, 94, 32, 0.09)",
            line_width=0,
            annotation_text="Target 22–26 °C",
            annotation_position="top left",
            annotation_font_color="#1B5E20",
        )
        style_plotly_light(fig_temp, "Chamber Temperature: Cooled vs. Ambient", "Reading Checkpoint", "Temp (°C)")
        render_plotly_chart(fig_temp, animate_now=animate_now)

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
        render_plotly_chart(fig_life, animate_now=animate_now)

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


def render_roi_view() -> None:
    left_col, right_col = st.columns([1.05, 1.55], gap="large")

    with left_col:
        st.markdown('<div class="sec-title" style="margin-top:0;">Malaysian Farm & Crop Assumptions</div>', unsafe_allow_html=True)
        preset_name = st.selectbox("Malaysian Crop Preset", list(CROP_PRESETS.keys()))
        preset = CROP_PRESETS[preset_name]
        st.caption(f"FAMA reference range: **{preset['fama_range']}**")

        p1, p2 = st.columns(2)
        crate_cost = p1.number_input("Crate Cost (RM)", 150.0, 2000.0, 500.0, 25.0)
        price_per_kg = p2.number_input("Farm-Gate Price (RM/kg)", 1.0, 30.0, float(preset["price_rm_kg"]), 0.20)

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
        r1, r2 = st.columns(2)
        income_html = animated_number_span(
            total_extra_income_mo, decimals=0, prefix="RM ", comma=True, animate_now=animate_now
        )
        r1.markdown(
            render_kpi_card(
                label="Monthly Extra Income",
                value_html=income_html,
                badge_text=f"RM {annual_extra_income:,.0f} / year",
                badge_cls="badge-green",
                icon="💵",
                icon_bg="#ECFDF5",
                animate_now=animate_now,
                stagger_idx=0,
            ),
            unsafe_allow_html=True,
        )
        payback_html = (
            animated_number_span(payback_months, decimals=1, suffix=" mos", animate_now=animate_now)
            if np.isfinite(payback_months)
            else "N/A"
        )
        r2.markdown(
            render_kpi_card(
                label="Payback Period",
                value_html=payback_html,
                badge_text=f"1-Yr Net: RM {net_profit_yr1:,.0f} ({roi_yr1_pct:.0f}% ROI)",
                badge_cls="badge-purple",
                icon="⏳",
                icon_bg="#FAF5FF",
                animate_now=animate_now,
                stagger_idx=1,
            ),
            unsafe_allow_html=True,
        )

        st.markdown(
            f'<div class="climate-banner">'
            f'<div>'
            f'<div style="font-size:0.74rem; text-transform:uppercase; letter-spacing:0.06em; opacity:0.86;">Annual Climate &amp; Food Security Impact</div>'
            f'<div style="font-size:1.03rem; margin-top:3px;">Prevents <strong>{saved_kg_yr:.0f} kg/year</strong> of produce spoilage &amp; avoids ~<strong>{co2e_saved_yr:.0f} kg CO₂e/year</strong></div>'
            f'</div>'
            f'<div style="font-size:1.65rem;">🌍</div>'
            f'</div>',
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
                line=dict(color="#1B5E20", width=3),
                marker=dict(size=6, color="#1B5E20"),
                fill="tozeroy",
                fillcolor="rgba(27, 94, 32, 0.10)",
            )
        )
        fig_roi.add_hline(y=0, line_dash="dash", line_color="#94A3B8", annotation_text="Break-Even (RM 0)")
        style_plotly_light(fig_roi, "12-Month Farmer Cashflow & Break-Even", "Month", "Cumulative Net Profit (RM)", height=310)
        render_plotly_chart(fig_roi, animate_now=animate_now)

    with st.expander("📚 Data Sources & Methodology (Malaysian Crop Presets & Climate Impact)"):
        st.markdown(
            """
            * **Malaysian Crop Farm-Gate Price Presets:** Derived from typical farm-gate (*Peringkat Ladang*) price ranges published by **FAMA (Federal Agricultural Marketing Authority Malaysia)** via the *Agri Market Information (AMI) / Harga Pasaran Terkini* portal ([fama.gov.my](https://www.fama.gov.my)). Farmers can override any preset with their own selling price.
            * **Post-Harvest Loss Benchmarks (20–40%):** Based on **FAO (Food and Agriculture Organization of the United Nations)** SDG Indicator 12.3 and tropical fruit & vegetable post-harvest loss assessments ([fao.org](https://www.fao.org)).
            * **Carbon Footprint Factor (`1.0 kg CO₂e / kg` saved):** Conservative estimate combining field-grown fruit/vegetable production footprints and avoided anaerobic landfill methane (CH₄) emissions from FAO *Food Wastage Footprint* studies.
            """
        )


def render_hardware_view(weights: dict, source_label: str, df: pd.DataFrame) -> None:
    c1, c2 = st.columns([1.15, 1.15], gap="large")
    with c1:
        st.markdown('<div class="sec-title" style="margin-top:0;">Exportable ESP32 Ridge Regression Weights</div>', unsafe_allow_html=True)
        st.caption(
            f"Trained with leakage-free `GroupShuffleSplit` by `BatchID` + `StandardScaler` on `{source_label}` "
            f"({len(df)} rows, {df['BatchID'].nunique()} batches)."
        )
        w1, w2 = st.columns(2)
        w1.markdown(
            render_kpi_card(
                label="Unseen-Batch MAE",
                value_html=animated_number_span(weights["mae"], decimals=2, suffix=" hrs", animate_now=animate_now),
                badge_text="Mean Absolute Error",
                badge_cls="badge-green",
                icon="🎯",
                icon_bg="#ECFDF5",
                animate_now=animate_now,
                stagger_idx=0,
            ),
            unsafe_allow_html=True,
        )
        w2.markdown(
            render_kpi_card(
                label="Unseen-Batch R²",
                value_html=animated_number_span(weights["r2"], decimals=3, animate_now=animate_now),
                badge_text="Explained Variance",
                badge_cls="badge-aqua",
                icon="📐",
                icon_bg="#E0F2FE",
                animate_now=animate_now,
                stagger_idx=1,
            ),
            unsafe_allow_html=True,
        )
        st.write("")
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
        st.markdown('<div class="sec-title" style="margin-top:0;">ESP32 Dev Module Pinout & Edge Loop</div>', unsafe_allow_html=True)
        pinout = pd.DataFrame(
            [
                {"Component": "AHT20 (Temp & RH)", "Interface": "I2C (3.3V)", "ESP32 Pin": "GPIO 21 (SDA), GPIO 22 (SCL)", "Role": "Chamber microclimate sensing"},
                {"Component": "MQ-135 (Spoilage Gas)", "Interface": "Analog ADC", "ESP32 Pin": "GPIO 34 (1k + 2k divider)", "Role": "Volatile headspace gas (ppm)"},
                {"Component": "SSD1306 OLED (128x64)", "Interface": "I2C (0x3C)", "ESP32 Pin": "GPIO 21 (SDA), GPIO 22 (SCL)", "Role": "Offline grade & hours display"},
                {"Component": "Status LEDs (G / Y / R)", "Interface": "Digital Out", "ESP32 Pin": "GPIO 25, 26, 27 (220Ω)", "Role": "Instant Grade A–D indicator"},
                {"Component": "Internal NVS Flash", "Interface": "Preferences.h", "ESP32 Pin": "On-chip Flash", "Role": "Persists thermalHours off-grid"},
            ]
        )
        st.dataframe(pinout, width="stretch", hide_index=True)
        st.info("Inference runs locally on the ESP32 every 15 minutes with zero Wi-Fi or cloud dependency.")


# ============================================================================
# 6. SINGLE-OPEN LEFT ACCORDION HELPER (MANAGEMENT MODE)
# ============================================================================
def accordion_button(key: str, title: str) -> bool:
    is_open = st.session_state.open_accordion == key
    chevron = "▾" if is_open else "▸"
    if st.button(f"{chevron}  {title}", key=f"acc_btn_{key}", width="stretch"):
        st.session_state.open_accordion = None if is_open else key
        st.rerun()
    return st.session_state.open_accordion == key


# ============================================================================
# 7. MAIN WORKSPACE: FARMER MODE vs. MANAGEMENT / PRO MODE
# ============================================================================
if view_mode == "farmer":
    # Load default dataset (or previously uploaded dataset) cleanly
    df, active_source_label = get_active_dataset()
    weights = fit_ridge_weights(df)

    if active_nav == "trends":
        render_trends_view(df)
    elif active_nav == "roi":
        render_roi_view()
    elif active_nav == "hardware":
        render_hardware_view(weights, active_source_label, df)
    else:
        # FARMER MODE HERO: Compact Batch Picker + Centered 3D Bio-vault + 3 Oversized Farmer Cards
        fc1, fc2 = st.columns([2.2, 2.8])
        batch_list = list(df["BatchID"].unique())
        selected_batch = fc1.selectbox("Select Crate Batch", batch_list, index=0)
        batch_df = df[df["BatchID"] == selected_batch].reset_index(drop=True)
        max_idx = max(0, len(batch_df) - 1)
        step_idx = fc2.slider("Replay Storage Checkpoint", 0, max_idx, min(2, max_idx))

        row = batch_df.iloc[step_idx]
        temp_now = float(row["Temp"])
        rh_now = float(row["RH"])
        gas_now = float(row["Gas"])
        thermal_now = float(row["Thermal_Hours"])
        ambient_ref = float(st.session_state.ambient_ref)

        pred_rem = max(
            0.0,
            weights["bias"]
            + weights["w_temp"] * temp_now
            + weights["w_rh"] * rh_now
            + weights["w_gas"] * gas_now
            + weights["w_thermal"] * thermal_now,
        )
        grade = classify_grade(pred_rem)
        progress_frac = step_idx / max(1, max_idx)
        water_pct = max(8, int(round((1.0 - 0.72 * progress_frac) * 100)))
        scrubber_pct = max(12, int(round((1.0 - 0.35 * progress_frac) * 100)))

        # Centerpiece Live-Synced 3D Bio-vault
        render_vault_3d(
            temp_now=temp_now,
            rh_now=rh_now,
            gas_now=gas_now,
            pred_rem=pred_rem,
            grade=grade,
            water_pct=water_pct,
            scrubber_pct=scrubber_pct,
            selected_batch=selected_batch,
            ambient_temp=ambient_ref,
            vtot_ls=st.session_state.vtot_ls,
            work_split_pct=st.session_state.work_split_pct,
            scrubber_on=st.session_state.scrubber_on,
            camera_preset=st.session_state.cam_preset,
            exploded_default=st.session_state.exploded_3d,
            height=495,
        )

        # 3 Oversized, Jargon-Free Farmer Cards
        grade_bg = {"A": "#1B5E20", "B": "#D97706", "C": "#EA580C", "D": "#DC2626"}[grade]
        scrubber_state = "Fresh (Purple)" if scrubber_pct > 35 else "Replace Soon (Brown)"
        anim_cls = "awake-card" if animate_now else ""

        f1, f2, f3 = st.columns(3, gap="medium")

        with f1:
            hours_html = animated_number_span(pred_rem, decimals=1, suffix=" hrs", animate_now=animate_now)
            days_est = pred_rem / 24.0
            st.markdown(
                f'<div class="farmer-card {anim_cls}" style="animation-delay:0ms;">'
                f'<div class="farmer-eyebrow">Remaining Freshness</div>'
                f'<div class="farmer-big-num">{hours_html}</div>'
                f'<div class="farmer-sub">About <strong>{days_est:.1f} days</strong> of Grade-A shelf life left inside the Bio-vault.</div>'
                f'</div>',
                unsafe_allow_html=True,
            )

        with f2:
            st.markdown(
                f'<div class="farmer-card {anim_cls}" style="animation-delay:60ms;">'
                f'<div style="display:flex; justify-content:space-between; align-items:center; gap:12px;">'
                f'<div>'
                f'<div class="farmer-eyebrow">Market Action Advice</div>'
                f'<div style="font-size:0.96rem; font-weight:700; color:#0F172A; line-height:1.35;">{ADVICE[grade]}</div>'
                f'{led_pill_html(grade)}'
                f'</div>'
                f'<div class="grade-badge-lg" style="background:{grade_bg};">'
                f'<span style="font-size:0.60rem; letter-spacing:0.08em; opacity:0.9;">GRADE</span>'
                f'<span style="font-size:1.85rem; line-height:1;">{grade}</span>'
                f'</div>'
                f'</div>'
                f'</div>',
                unsafe_allow_html=True,
            )

        with f3:
            delta_t = temp_now - ambient_ref
            st.markdown(
                f'<div class="farmer-card {anim_cls}" style="animation-delay:120ms;">'
                f'<div class="farmer-eyebrow">Simple Crate Care</div>'
                f'<div style="font-size:0.92rem; font-weight:700; color:#0284C7;">'
                f'🌡️ {temp_now:.1f} °C inside <span style="color:#64748B; font-weight:500;">({delta_t:+.1f} °C vs outside)</span>'
                f'</div>'
                f'<div class="care-row">'
                f'<div class="care-head"><span>🚰 Water Tank</span><span style="color:#0284C7;">{water_pct}%</span></div>'
                f'<div class="care-track"><div class="care-fill" style="width:{water_pct}%; background:linear-gradient(90deg,#38BDF8,#0284C7);"></div></div>'
                f'</div>'
                f'<div class="care-row">'
                f'<div class="care-head"><span>🟣 Ethylene Scrubber · {scrubber_state}</span><span style="color:#7E22CE;">{scrubber_pct}%</span></div>'
                f'<div class="care-track"><div class="care-fill" style="width:{scrubber_pct}%; background:linear-gradient(90deg,#C084FC,#7E22CE);"></div></div>'
                f'</div>'
                f'</div>',
                unsafe_allow_html=True,
            )

else:
    # ========================================================================
    # MANAGEMENT / PRO MODE: Left Single-Open Accordion Drawer + Full Workspace
    # ========================================================================
    col_drawer, col_main = st.columns([1.05, 3.05], gap="large")

    uploaded_file = None
    selected_batch = None
    step_idx = 2

    with col_drawer:
        st.markdown('<div class="sec-title" style="margin-top:0;">Control Drawer</div>', unsafe_allow_html=True)

        # Accordion 1: Dataset & Batch Replay
        if accordion_button("dataset", "1. Dataset & Batch Replay"):
            st.markdown('<div class="acc-body">', unsafe_allow_html=True)
            st.session_state.data_source = st.radio(
                "Data Source",
                [
                    "Sample JSON (data/sample_trial.json)",
                    "Sample CSV (data/sample_trial.csv)",
                    "Upload .csv / .json",
                ],
                index=[
                    "Sample JSON (data/sample_trial.json)",
                    "Sample CSV (data/sample_trial.csv)",
                    "Upload .csv / .json",
                ].index(st.session_state.data_source),
            )
            if st.session_state.data_source == "Upload .csv / .json":
                uploaded_file = st.file_uploader("Upload trial log", type=["csv", "json"])
            df, active_source_label = get_active_dataset(uploaded_file)

            batch_list = list(df["BatchID"].unique())
            selected_batch = st.selectbox("Active Batch", batch_list, index=0)
            batch_df = df[df["BatchID"] == selected_batch].reset_index(drop=True)
            max_idx = max(0, len(batch_df) - 1)
            step_idx = st.slider("Checkpoint", 0, max_idx, min(2, max_idx))
            st.session_state.ambient_ref = st.number_input(
                "Outside Ambient (°C)", 25.0, 42.0, float(st.session_state.ambient_ref), 0.5
            )
            st.markdown("</div>", unsafe_allow_html=True)
        else:
            df, active_source_label = get_active_dataset()
            batch_list = list(df["BatchID"].unique())
            selected_batch = batch_list[0]
            batch_df = df[df["BatchID"] == selected_batch].reset_index(drop=True)
            max_idx = max(0, len(batch_df) - 1)
            step_idx = min(2, max_idx)

        weights = fit_ridge_weights(df)

        # Accordion 2: 3D Bio-vault Operating Controls
        if accordion_button("sim3d", "2. 3D Bio-vault Controls"):
            st.markdown('<div class="acc-body">', unsafe_allow_html=True)
            st.session_state.vtot_ls = st.slider(
                "Total Intake Flow V̇_tot (L/s)", 2.0, 10.0, float(st.session_state.vtot_ls), 0.2
            )
            st.session_state.work_split_pct = st.slider(
                "Working Air Split r (%)", 20, 60, int(st.session_state.work_split_pct), 2
            )
            st.session_state.scrubber_on = st.toggle(
                "KMnO₄–Biochar Scrubber Fan", value=bool(st.session_state.scrubber_on)
            )
            cam_map = {"Isometric": "iso", "M-Cycle Core": "mcycle", "Bottom Split": "bottom", "Top Airflow": "top"}
            inv_cam = {v: k for k, v in cam_map.items()}
            chosen_cam = st.selectbox(
                "3D Camera Preset", list(cam_map.keys()), index=list(cam_map.keys()).index(inv_cam[st.session_state.cam_preset])
            )
            st.session_state.cam_preset = cam_map[chosen_cam]
            st.session_state.exploded_3d = st.checkbox("Exploded View", value=bool(st.session_state.exploded_3d))
            st.markdown("</div>", unsafe_allow_html=True)

        # Accordion 3: Edge-AI Model Health
        if accordion_button("model", "3. Edge-AI Model Health"):
            st.markdown('<div class="acc-body">', unsafe_allow_html=True)
            st.caption(f"**Dataset:** `{active_source_label}`")
            st.caption(f"**Rows:** {len(df)} · **Batches:** {df['BatchID'].nunique()}")
            st.caption(f"**Unseen MAE:** `{weights['mae']:.2f} hrs`")
            st.caption(f"**Unseen R²:** `{weights['r2']:.3f}`")
            st.markdown('<a href="?mode=management&nav=hardware" target="_self" style="font-size:0.82rem;font-weight:700;color:#1B5E20;">→ Open ESP32 C++ Weights</a>', unsafe_allow_html=True)
            st.markdown("</div>", unsafe_allow_html=True)

    with col_main:
        if active_nav == "trends":
            render_trends_view(df)
        elif active_nav == "roi":
            render_roi_view()
        elif active_nav == "hardware":
            render_hardware_view(weights, active_source_label, df)
        else:
            row = batch_df.iloc[step_idx]
            temp_now = float(row["Temp"])
            rh_now = float(row["RH"])
            gas_now = float(row["Gas"])
            thermal_now = float(row["Thermal_Hours"])
            ambient_ref = float(st.session_state.ambient_ref)

            pred_rem = max(
                0.0,
                weights["bias"]
                + weights["w_temp"] * temp_now
                + weights["w_rh"] * rh_now
                + weights["w_gas"] * gas_now
                + weights["w_thermal"] * thermal_now,
            )
            grade = classify_grade(pred_rem)
            progress_frac = step_idx / max(1, max_idx)
            water_pct = max(8, int(round((1.0 - 0.72 * progress_frac) * 100)))
            scrubber_pct = max(12, int(round((1.0 - 0.35 * progress_frac) * 100)))

            # Centered Live-Synced 3D Bio-vault
            render_vault_3d(
                temp_now=temp_now,
                rh_now=rh_now,
                gas_now=gas_now,
                pred_rem=pred_rem,
                grade=grade,
                water_pct=water_pct,
                scrubber_pct=scrubber_pct,
                selected_batch=selected_batch,
                ambient_temp=ambient_ref,
                vtot_ls=st.session_state.vtot_ls,
                work_split_pct=st.session_state.work_split_pct,
                scrubber_on=st.session_state.scrubber_on,
                camera_preset=st.session_state.cam_preset,
                exploded_default=st.session_state.exploded_3d,
                height=470,
            )

            # Full 4-KPI Telemetry Grid
            delta_t = temp_now - ambient_ref
            t_cls = "badge-green" if temp_now <= 26.5 else ("badge-amber" if temp_now <= 29.0 else "badge-red")
            rh_ok = 82.0 <= rh_now <= 92.0
            rh_txt = "Optimal (85–90%)" if rh_ok else ("Low Moisture" if rh_now < 82.0 else "High Moisture")
            gas_txt = "Low Risk" if gas_now < 250 else ("Moderate" if gas_now < 500 else "High Gas")
            gas_cls = "badge-green" if gas_now < 250 else ("badge-amber" if gas_now < 500 else "badge-red")

            k1, k2, k3, k4 = st.columns(4)
            k1.markdown(
                render_kpi_card(
                    label="Shelf Life Left",
                    value_html=animated_number_span(pred_rem, decimals=1, suffix=" h", animate_now=animate_now),
                    badge_text=f"Grade {grade} · MAE {weights['mae']:.1f}h",
                    badge_cls="badge-green" if grade == "A" else ("badge-amber" if grade in ("B", "C") else "badge-red"),
                    icon="🌿",
                    icon_bg="#ECFDF5",
                    animate_now=animate_now,
                    stagger_idx=0,
                ),
                unsafe_allow_html=True,
            )
            k2.markdown(
                render_kpi_card(
                    label="Chamber Temp",
                    value_html=animated_number_span(temp_now, decimals=1, suffix=" °C", animate_now=animate_now),
                    badge_text=f"{delta_t:+.1f} °C vs Ambient",
                    badge_cls=t_cls,
                    icon="🌡️",
                    icon_bg="#E0F2FE",
                    animate_now=animate_now,
                    stagger_idx=1,
                ),
                unsafe_allow_html=True,
            )
            k3.markdown(
                render_kpi_card(
                    label="Relative Humidity",
                    value_html=animated_number_span(rh_now, decimals=1, suffix=" %", animate_now=animate_now),
                    badge_text=rh_txt,
                    badge_cls="badge-aqua" if rh_ok else "badge-amber",
                    icon="💧",
                    icon_bg="#E0F2FE",
                    animate_now=animate_now,
                    stagger_idx=2,
                ),
                unsafe_allow_html=True,
            )
            k4.markdown(
                render_kpi_card(
                    label="Volatile Gas",
                    value_html=animated_number_span(gas_now, decimals=0, suffix=" ppm", animate_now=animate_now),
                    badge_text=f"{gas_txt} · {thermal_now:.0f} °C·h",
                    badge_cls=gas_cls,
                    icon="🫧",
                    icon_bg="#FAF5FF",
                    animate_now=animate_now,
                    stagger_idx=3,
                ),
                unsafe_allow_html=True,
            )

            st.write("")
            with st.expander("🔌 Exportable ESP32 Ridge Regression Weights (copy to main.cpp)"):
                st.code(
                    f"const float BIAS      = {weights['bias']:.4f}f;\n"
                    f"const float W_TEMP    = {weights['w_temp']:.4f}f;\n"
                    f"const float W_RH      = {weights['w_rh']:.4f}f;\n"
                    f"const float W_GAS     = {weights['w_gas']:.4f}f;\n"
                    f"const float W_THERMAL = {weights['w_thermal']:.4f}f;",
                    language="cpp",
                )
