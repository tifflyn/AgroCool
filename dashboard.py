"""
AgroCool Bio-vault — Farmer Monitoring & ROI Dashboard (Streamlit Web App)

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
# PAGE CONFIG & STYLING
# ============================================================================
st.set_page_config(
    page_title="AgroCool Bio-vault | Farmer Monitor & ROI",
    page_icon="❄️",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    .hero-card {
        padding: 1.15rem 1.35rem;
        border-radius: 14px;
        border-left: 6px solid #10b981;
        background: rgba(16, 185, 129, 0.10);
        margin-bottom: 1rem;
    }
    .hero-card.grade-b {
        border-left-color: #f59e0b;
        background: rgba(245, 158, 11, 0.12);
    }
    .hero-card.grade-c {
        border-left-color: #f97316;
        background: rgba(249, 115, 22, 0.14);
    }
    .hero-card.grade-d {
        border-left-color: #ef4444;
        background: rgba(239, 68, 68, 0.14);
    }
    .led-row {
        display: inline-flex;
        align-items: center;
        gap: 8px;
        font-family: monospace;
        font-size: 0.85rem;
        margin-top: 0.4rem;
    }
    .led-dot {
        display: inline-block;
        width: 12px;
        height: 12px;
        border-radius: 50%;
        border: 1px solid rgba(255,255,255,0.25);
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# ============================================================================
# LOCALIZATION (EN / BM)
# ============================================================================
TEXT = {
    "EN": {
        "title": "❄️ AgroCool Bio-vault — Farmer Monitoring Dashboard",
        "subtitle": "Offline Edge-AI Freshness Monitor, Cooled vs. Ambient Trends & Smallholder ROI Calculator",
        "tab_live": "📡 Live Crate Monitor",
        "tab_trends": "📈 Batch Trends",
        "tab_roi": "💰 ROI & Climate Impact",
        "advice_A": "Fresh (Grade A) — Safe to hold 2–3 days for better market price.",
        "advice_B": "Good (Grade B) — Plan to sell within the next 24–48 hours.",
        "advice_C": "Ripening Fast (Grade C) — Sell today or prioritize for processing.",
        "advice_D": "Urgent (Grade D) — High spoilage risk. Move produce immediately.",
    },
    "BM": {
        "title": "❄️ AgroCool Bio-vault — Papan Pemuka Pemantauan Petani",
        "subtitle": "Pemantau Kesegaran Edge-AI Luar Talian, Trend Penyejukan & Kalkulator ROI Petani",
        "tab_live": "📡 Pantau Kotak Langsung",
        "tab_trends": "📈 Trend Kelompok",
        "tab_roi": "💰 Kalkulator ROI & Impak",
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


def led_html(grade: str) -> str:
    g_on = "#22c55e" if grade == "A" else "#334155"
    y_on = "#eab308" if grade in ("B", "C") else "#334155"
    r_on = "#ef4444" if grade in ("C", "D") else "#334155"
    return (
        f'<div class="led-row">'
        f'<span>ESP32 Status LEDs:</span>'
        f'<span class="led-dot" style="background:{g_on};" title="Green (GPIO 25)"></span>'
        f'<span class="led-dot" style="background:{y_on};" title="Yellow (GPIO 26)"></span>'
        f'<span class="led-dot" style="background:{r_on};" title="Red (GPIO 27)"></span>'
        f"</div>"
    )


# ============================================================================
# SIDEBAR: LANGUAGE & DATA SOURCE
# ============================================================================
st.sidebar.header("⚙️ Dashboard Settings")
lang = st.sidebar.radio("🌐 Language / Bahasa", ["EN", "BM"], horizontal=True)
t = TEXT[lang]

st.sidebar.subheader("📂 Produce Trial Dataset")
data_source = st.sidebar.radio(
    "Select data source",
    ["Sample JSON (data/sample_trial.json)", "Sample CSV (data/sample_trial.csv)", "Upload .csv / .json"],
)

df = None
active_source_label = ""

if data_source.startswith("Sample JSON"):
    json_path = DATA_DIR / "sample_trial.json"
    if json_path.exists():
        df = load_repo_dataset(str(json_path))
        active_source_label = "data/sample_trial.json"
elif data_source.startswith("Sample CSV"):
    csv_path = DATA_DIR / "sample_trial.csv"
    if csv_path.exists():
        df = load_repo_dataset(str(csv_path))
        active_source_label = "data/sample_trial.csv"
else:
    uploaded = st.sidebar.file_uploader(
        "Upload ESP32 / trial log (.csv or .json)",
        type=["csv", "json"],
    )
    if uploaded is not None:
        suffix = Path(uploaded.name).suffix
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            tmp.write(uploaded.getvalue())
            tmp_path = Path(tmp.name)
        try:
            df = load_dataset(tmp_path)
            active_source_label = uploaded.name
        except Exception as exc:
            st.sidebar.error(f"Could not load file: {exc}")
        finally:
            tmp_path.unlink(missing_ok=True)
    else:
        fallback = DATA_DIR / "sample_trial.json"
        if fallback.exists():
            df = load_repo_dataset(str(fallback))
            active_source_label = "data/sample_trial.json (default)"

if df is None or df.empty:
    st.error("No dataset available. Place `sample_trial.csv` or `sample_trial.json` in `data/` or upload a file.")
    st.stop()

weights = fit_ridge_weights(df)

st.sidebar.markdown("---")
st.sidebar.caption(f"**Active Dataset:** `{active_source_label}`")
st.sidebar.caption(f"**Rows:** {len(df)} | **Batches:** {df['BatchID'].nunique()}")
st.sidebar.caption(f"**Ridge Model MAE:** {weights['mae']:.2f} hrs (R² = {weights['r2']:.3f})")

# ============================================================================
# HEADER & TABS
# ============================================================================
st.title(t["title"])
st.caption(t["subtitle"])

tab_live, tab_trends, tab_roi = st.tabs([t["tab_live"], t["tab_trends"], t["tab_roi"]])

# ============================================================================
# TAB 1: LIVE CRATE MONITOR
# ============================================================================
with tab_live:
    col_sel1, col_sel2, col_sel3 = st.columns([2, 2, 1.5])
    batch_list = list(df["BatchID"].unique())
    selected_batch = col_sel1.selectbox("📦 Select Crate Batch", batch_list, index=0)

    batch_df = df[df["BatchID"] == selected_batch].reset_index(drop=True)
    max_idx = max(0, len(batch_df) - 1)
    step_idx = col_sel2.slider(
        "⏱️ Reading Checkpoint (scrub to replay batch)",
        0,
        max_idx,
        min(2, max_idx),
    )
    ambient_ref = col_sel3.number_input("☀️ Outside Ambient (°C)", 25.0, 42.0, 33.0, 0.5)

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

    st.markdown(
        f"""
        <div class="hero-card grade-{grade.lower()}">
            <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px;">
                <div>
                    <div style="font-size:0.85rem; opacity:0.8; font-weight:600;">CURRENT CRATE STATUS · {selected_batch}</div>
                    <div style="font-size:2rem; font-weight:800; line-height:1.15;">Grade {grade} · {pred_rem:.1f} hrs left</div>
                    <div style="font-size:1rem; margin-top:0.25rem;">{advice}</div>
                    {led_html(grade)}
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    m1, m2, m3, m4 = st.columns(4)
    delta_t = temp_now - ambient_ref
    m1.metric("🌡️ Chamber Temp", f"{temp_now:.1f} °C", f"{delta_t:+.1f} °C vs Ambient", delta_color="inverse")

    rh_status = "Optimal (85–90%)" if 82.0 <= rh_now <= 92.0 else ("Dry Risk" if rh_now < 82.0 else "Condensation Risk")
    m2.metric("💧 Relative Humidity (RH)", f"{rh_now:.1f} %", rh_status)

    gas_status = "Low Risk" if gas_now < 250 else ("Moderate" if gas_now < 500 else "High Spoilage Gas")
    m3.metric("🫧 Volatile Gas (MQ-135)", f"{gas_now:.0f} ppm", gas_status, delta_color="off")

    m4.metric("🔥 Cumulative Thermal Dose", f"{thermal_now:.0f} °C·h", f"Actual label: {row['Remaining_Hours']:.0f} h")

    # Hardware care quick indicators (estimated from thermal/time progress)
    progress_frac = step_idx / max(1, max_idx)
    water_pct = max(5, int(round((1.0 - 0.72 * progress_frac) * 100)))
    scrubber_pct = max(10, int(round((1.0 - 0.35 * progress_frac) * 100)))

    st.markdown("#### 🛠️ Crate Maintenance Status (Estimated)")
    h1, h2 = st.columns(2)
    with h1:
        st.write(f"🚰 **Water Reservoir Level:** `{water_pct}%`")
        st.progress(water_pct / 100.0)
    with h2:
        st.write(f"🟣 **KMnO₄–Biochar Scrubber Media Life:** `{scrubber_pct}%`")
        st.progress(scrubber_pct / 100.0)

    with st.expander("🧠 Exportable ESP32 Ridge Weights (from current dataset)"):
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
    st.subheader("Cooled Bio-vault vs. Ambient Control Comparison")

    c_left, c_right = st.columns(2)

    with c_left:
        fig_temp = go.Figure()
        for bid, grp in df.groupby("BatchID"):
            grp = grp.reset_index(drop=True)
            is_cooled = "cool" in str(bid).lower()
            fig_temp.add_trace(
                go.Scatter(
                    x=grp.index,
                    y=grp["Temp"],
                    mode="lines+markers",
                    name=str(bid),
                    line=dict(width=2.5 if is_cooled else 2, dash="solid" if is_cooled else "dot"),
                )
            )
        fig_temp.add_hrect(y0=22, y1=26, fillcolor="rgba(16,185,129,0.12)", line_width=0, annotation_text="Target 22–26°C")
        fig_temp.update_layout(
            title="Chamber Temperature Across Readings",
            xaxis_title="Reading Checkpoint",
            yaxis_title="Temperature (°C)",
            height=360,
            margin=dict(l=10, r=10, t=40, b=10),
        )
        st.plotly_chart(fig_temp, width="stretch")

    with c_right:
        fig_life = go.Figure()
        for bid, grp in df.groupby("BatchID"):
            grp = grp.reset_index(drop=True)
            is_cooled = "cool" in str(bid).lower()
            fig_life.add_trace(
                go.Scatter(
                    x=grp.index,
                    y=grp["Remaining_Hours"],
                    mode="lines+markers",
                    name=str(bid),
                    line=dict(width=2.5 if is_cooled else 2, dash="solid" if is_cooled else "dot"),
                )
            )
        fig_life.update_layout(
            title="Remaining Grade-A Shelf Life Trajectory",
            xaxis_title="Reading Checkpoint",
            yaxis_title="Remaining Hours (h)",
            height=360,
            margin=dict(l=10, r=10, t=40, b=10),
        )
        st.plotly_chart(fig_life, width="stretch")

    st.markdown("#### 📋 Batch Summary Table")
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
    st.subheader("💰 Smallholder Farmer ROI & Climate Impact Calculator")
    st.write(
        "Estimate how fast an **AgroCool Bio-vault** pays for itself using Malaysian farm-gate "
        "crop presets — or adjust any slider to match your own farm's selling prices."
    )

    preset_name = st.selectbox("🌱 Choose Malaysian Crop Preset", list(CROP_PRESETS.keys()))
    preset = CROP_PRESETS[preset_name]
    st.caption(f"Reference range: **{preset['fama_range']}** (FAMA Malaysia — adjust freely below)")

    r1, r2, r3 = st.columns(3)
    with r1:
        crate_cost = st.number_input("Crate Cost (RM)", 150.0, 2000.0, 500.0, 25.0)
        price_per_kg = st.number_input("Farm-Gate Price (RM/kg)", 1.0, 30.0, float(preset["price_rm_kg"]), 0.20)
    with r2:
        batch_kg = st.slider("Produce per Batch (kg)", 5.0, 35.0, float(preset["batch_kg"]), 1.0)
        batches_mo = st.slider("Batches per Month", 2, 24, int(preset["batches_per_month"]), 1)
    with r3:
        spoil_amb = st.slider("Spoilage Without Cooling (%)", 10, 60, int(preset["spoilage_ambient"]), 1)
        spoil_cool = st.slider("Spoilage With AgroCool (%)", 0, 30, int(preset["spoilage_agrocool"]), 1)

    distress_bonus = st.slider(
        "Optional: Extra Price Earned by Avoiding Same-Day Distress Sale (RM/kg)",
        0.0,
        3.0,
        float(preset["distress_bonus"]),
        0.10,
        help="Holding Grade-A produce 2–3 days lets farmers sell at normal market price instead of discounted same-day clearance.",
    )

    # ROI Calculations
    monthly_kg = batch_kg * batches_mo
    spoilage_reduction_frac = max(0.0, (spoil_amb - spoil_cool) / 100.0)
    saved_kg_mo = monthly_kg * spoilage_reduction_frac
    saved_kg_yr = saved_kg_mo * 12.0

    sellable_kg_cool_mo = monthly_kg * (1.0 - spoil_cool / 100.0)
    spoilage_rev_saved_mo = saved_kg_mo * price_per_kg
    distress_rev_gain_mo = sellable_kg_cool_mo * distress_bonus
    total_extra_income_mo = spoilage_rev_saved_mo + distress_rev_gain_mo

    annual_extra_income = total_extra_income_mo * 12.0
    net_profit_yr1 = annual_extra_income - crate_cost
    roi_yr1_pct = (net_profit_yr1 / crate_cost) * 100.0 if crate_cost > 0 else 0.0
    payback_months = (crate_cost / total_extra_income_mo) if total_extra_income_mo > 0 else float("inf")

    # Conservative carbon factor: ~1.0 kg CO2e / kg avoided tropical produce production + landfill methane
    co2e_saved_yr = saved_kg_yr * 1.0

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("🥬 Produce Saved / Month", f"{saved_kg_mo:.1f} kg", f"{saved_kg_yr:.0f} kg / year")
    k2.metric("💵 Extra Income / Month", f"RM {total_extra_income_mo:,.0f}", f"RM {annual_extra_income:,.0f} / year")
    payback_str = f"{payback_months:.1f} months" if np.isfinite(payback_months) else "N/A"
    k3.metric("⏳ Payback Period", payback_str, "Break-even time")
    k4.metric("📈 1-Year Net Profit", f"RM {net_profit_yr1:,.0f}", f"{roi_yr1_pct:.0f}% ROI")

    st.success(
        f"🌍 **Annual Climate Impact:** Preventing **{saved_kg_yr:.0f} kg/year** of post-harvest food waste "
        f"avoids approximately **{co2e_saved_yr:.0f} kg CO₂e/year** in wasted agricultural production and landfill methane."
    )

    # 12-Month Cumulative Cashflow Chart
    months = list(range(0, 13))
    cum_net = [-crate_cost + m * total_extra_income_mo for m in months]
    fig_roi = go.Figure()
    fig_roi.add_trace(
        go.Scatter(
            x=months,
            y=cum_net,
            mode="lines+markers",
            name="Cumulative Net Profit (RM)",
            line=dict(color="#10b981", width=3),
            fill="tozeroy",
            fillcolor="rgba(16,185,129,0.12)",
        )
    )
    fig_roi.add_hline(y=0, line_dash="dash", line_color="#94a3b8", annotation_text="Break-Even (RM 0)")
    fig_roi.update_layout(
        title="12-Month Farmer Cashflow & Break-Even Projection",
        xaxis_title="Month",
        yaxis_title="Cumulative Net Profit (RM)",
        height=340,
        margin=dict(l=10, r=10, t=40, b=10),
    )
    st.plotly_chart(fig_roi, width="stretch")

    with st.expander("📚 Data Sources & Methodology (Malaysian Crop Presets & Climate Impact)"):
        st.markdown(
            """
            * **Malaysian Crop Farm-Gate Price Presets:** Derived from typical farm-gate (*Peringkat Ladang*) price ranges published by **FAMA (Federal Agricultural Marketing Authority Malaysia / Lembaga Pemasaran Pertanian Persekutuan)** via the *Agri Market Information (AMI) / Harga Pasaran Terkini* portal ([fama.gov.my](https://www.fama.gov.my)). Prices fluctuate by season, grade, and state; farmers can directly override the preset with their own selling price.
            * **Post-Harvest Loss Benchmarks (20–40%):** Based on **FAO (Food and Agriculture Organization of the United Nations)** SDG Indicator 12.3 and tropical fruit & vegetable post-harvest loss assessments in developing regions lacking cold-chain infrastructure ([fao.org](https://www.fao.org)).
            * **Carbon Footprint Factor (`1.0 kg CO₂e / kg` produce saved):** Conservative estimate combining field-grown fruit/vegetable production footprints and avoided anaerobic landfill methane (CH₄) emissions from FAO *Food Wastage Footprint* studies.
            """
        )
