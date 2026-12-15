"""
AgroCool Bio-vault — Flagship 3D Digital Twin, Farmer Monitor & ROI Dashboard (English)

Two audiences, one app:
- Farmer Mode (default): 3D Bio-vault + 3 big jargon-free cards + 3 plain-language status chips.
- Management Mode: compact input strip -> live 3D twin + KPIs -> deep dives (trends, ROI, ESP32 weights).

Run locally:
    streamlit run dashboard.py
"""

from __future__ import annotations

import importlib
import inspect
import os
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import requests
import streamlit as st
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, r2_score
from sklearn.model_selection import GroupShuffleSplit
from sklearn.preprocessing import StandardScaler

import physics.mcycle_solver as _mcycle_mod
import ui.interactions as _interactions_mod
import ui.vault_3d as _vault_3d_mod
from ml.train_model import FEATURE_COLUMNS, load_dataset


def _sync_local_module(mod, *, force_reload: bool = False):
    """Ensure local helper modules stay in sync after Streamlit Cloud git hot-reloads."""
    src = getattr(mod, "__file__", None)
    if not src or not os.path.exists(src):
        return mod
    mtime = os.path.getmtime(src)
    prev = getattr(mod, "_loaded_mtime", None)
    if force_reload or (prev is not None and prev != mtime):
        mod = importlib.reload(mod)
        st.cache_data.clear()
    setattr(mod, "_loaded_mtime", mtime)
    return mod


_mcycle_mod = _sync_local_module(
    _mcycle_mod,
    force_reload="core_orientation" not in getattr(_mcycle_mod.BoxSimulationConfig, "__dataclass_fields__", {}),
)
_interactions_mod = _sync_local_module(_interactions_mod)
_vault_3d_mod = _sync_local_module(
    _vault_3d_mod,
    force_reload="produce_load_mode" not in inspect.signature(_vault_3d_mod.render_vault_3d).parameters,
)

from physics.mcycle_solver import (
    FAN_PRESETS,
    INSULATION_PRESETS,
    BoxSimulationConfig,
    BoxSimulationResult,
    make_commercial_config,
    make_prototype_config,
    solve_mcycle_simulation,
    sweep_air_split,
    sweep_commercial_grid,
)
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

SRC_LIVE = "Live (Supabase)"
SRC_JSON = "Sample JSON"
SRC_CSV = "Sample CSV"
SRC_UPLOAD = "Upload file"
DATA_SOURCES = [SRC_LIVE, SRC_JSON, SRC_CSV, SRC_UPLOAD]

# Public read-only Supabase configuration (enforced read-only by Postgres RLS; override via st.secrets or env vars)
DEFAULT_SUPABASE_URL = "https://dqsbyampdopmislvhqwf.supabase.co"
DEFAULT_SUPABASE_PUBLISHABLE_KEY = "sb_publishable_v1lsSlbTxowpjqAnoOT_og_n37K6nz_"

DEFAULT_STATE = {
    "view_mode": "farmer",
    "active_nav": "overview",
    "cam_preset": "iso",
    "exploded_3d": False,
    "heatwave": False,
    "data_source": SRC_LIVE,
    "ambient_ref": DEFAULT_AMBIENT,
    "ambient_rh": 65.0,
    "vtot_ls": 6.0,
    "work_split_pct": 30,
    "scrubber_on": True,
    # Prototype simulation defaults (470x330x300 mm, 404x263x271 mm interior, FKT short-side core + partition trough reservoir)
    "proto_load": "Full load (7.5 kg)",
    "proto_work_split": 30,
    "proto_fan_speed": 65,
    "proto_n_wet": 10,
    "proto_n_dry": 10,
    "proto_plate_t": 1.0,
    "proto_gap_mm": 3.0,
    "proto_pad_w": 240,
    "proto_pad_l": 200,
    "proto_pad_t": 0.4,
    "proto_lid_insul_mm": 20,
    "proto_underplate_h": 25,
    "proto_scrubber": True,
    "proto_override_flow": False,
    "proto_manual_vtot": 4.5,
    # Commercial 480 L bin simulation defaults (1,200x800x680 mm)
    "comm_load": "Full load (140 kg)",
    "comm_n_fans": 3,
    "comm_fan_model": "12025 12V Axial (120×120×25 mm)",
    "comm_fan_speed": 100,
    "comm_insul_type": "Polyurethane (PU) Foam",
    "comm_wall_insul_mm": 35,
    "comm_lid_insul_mm": 35,
    "comm_work_split": 40,
    "comm_n_wet": 10,
    "comm_pad_w": 520,
    "comm_pad_l": 460,
    "comm_gap_mm": 3.5,
    "comm_underplate_h": 45,
    "comm_scrubber": True,
}
for _k, _v in DEFAULT_STATE.items():
    st.session_state.setdefault(_k, _v)

# Keep widget state alive while those widgets are not rendered (e.g. when switching modes)
for _k in (
    "data_source", "sel_batch", "sel_step", "ambient_ref", "ambient_rh", "vtot_ls", "work_split_pct", "scrubber_on",
    "proto_load", "proto_work_split", "proto_fan_speed", "proto_n_wet", "proto_n_dry", "proto_plate_t", "proto_gap_mm",
    "proto_pad_w", "proto_pad_l", "proto_pad_t", "proto_lid_insul_mm", "proto_underplate_h", "proto_scrubber",
    "proto_override_flow", "proto_manual_vtot",
    "comm_load", "comm_n_fans", "comm_fan_model", "comm_fan_speed", "comm_insul_type", "comm_wall_insul_mm",
    "comm_lid_insul_mm", "comm_work_split", "comm_n_wet", "comm_pad_w", "comm_pad_l", "comm_gap_mm",
    "comm_underplate_h", "comm_scrubber",
):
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
    "A": "Fresh (Grade A) — you can hold it for a better market price.",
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


def _get_supabase_config() -> tuple[str, str]:
    url = os.environ.get("SUPABASE_URL", "")
    key = os.environ.get("SUPABASE_PUBLISHABLE_KEY") or os.environ.get("SUPABASE_ANON_KEY", "")
    try:
        url = url or str(st.secrets.get("SUPABASE_URL", ""))
        key = key or str(st.secrets.get("SUPABASE_PUBLISHABLE_KEY") or st.secrets.get("SUPABASE_ANON_KEY", ""))
    except Exception:  # noqa: BLE001
        pass
    return (url or DEFAULT_SUPABASE_URL).rstrip("/"), (key or DEFAULT_SUPABASE_PUBLISHABLE_KEY).strip()


@st.cache_data(ttl=15, show_spinner=False)
def fetch_supabase_readings(url: str, key: str) -> pd.DataFrame:
    resp = requests.get(
        f"{url}/rest/v1/readings",
        params={
            "select": "crate_id,batch_id,temp,rh,gas,thermal_hours,remaining_hours,created_at",
            "order": "created_at.asc",
            "limit": "2000",
        },
        headers={"apikey": key},
        timeout=6,
    )
    resp.raise_for_status()
    rows = resp.json()
    if not rows:
        raise ValueError("No rows in public.readings yet.")
    raw = pd.DataFrame(rows).rename(columns={
        "batch_id": "BatchID",
        "temp": "Temp",
        "rh": "RH",
        "gas": "Gas",
        "thermal_hours": "Thermal_Hours",
        "remaining_hours": "Remaining_Hours",
        "created_at": "Created_At",
        "crate_id": "Crate_ID",
    })
    for col in FEATURE_COLUMNS + ["Remaining_Hours"]:
        raw[col] = pd.to_numeric(raw[col], errors="coerce")
    return raw.dropna(subset=["BatchID"] + FEATURE_COLUMNS).reset_index(drop=True)


@st.cache_data
def load_repo_dataset(file_path_str: str) -> pd.DataFrame:
    return load_dataset(Path(file_path_str))


@st.cache_data
def fit_ridge_weights(df: pd.DataFrame) -> dict:
    labeled = df.dropna(subset=FEATURE_COLUMNS + ["Remaining_Hours"]).reset_index(drop=True)
    if len(labeled) < 4 or labeled["BatchID"].nunique() < 2:
        fallback_path = DATA_DIR / "sample_trial.json"
        if fallback_path.exists():
            labeled = load_repo_dataset(str(fallback_path))
    X = labeled[FEATURE_COLUMNS]
    y = labeled["Remaining_Hours"]
    if labeled["BatchID"].nunique() >= 2:
        gss = GroupShuffleSplit(n_splits=1, test_size=0.2, random_state=42)
        train_idx, test_idx = next(gss.split(X, y, groups=labeled["BatchID"]))
    else:
        train_idx = np.arange(len(labeled))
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
    if src == SRC_LIVE:
        sb_url, sb_key = _get_supabase_config()
        try:
            live_df = fetch_supabase_readings(sb_url, sb_key)
            st.session_state._sb_online = True
            return live_df, "Supabase (public.readings)"
        except Exception:  # noqa: BLE001
            st.session_state._sb_online = False
            fallback = DATA_DIR / "sample_trial.json"
            return load_repo_dataset(str(fallback)), "data/sample_trial.json (offline fallback)"
    st.session_state._sb_online = False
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
    raw_batches = list(df["BatchID"].unique())
    # Put LIVE* batches at the top so Live (Supabase) opens directly on the active crate
    batches = sorted(raw_batches, key=lambda b: (0 if str(b).upper().startswith("LIVE") else 1, str(b)))
    prev_batch = st.session_state.get("_last_batch_seen")
    if st.session_state.get("sel_batch") not in batches:
        st.session_state.sel_batch = batches[0]
    batch = col_batch.selectbox("Crate batch", batches, key="sel_batch")
    max_idx = max(0, int((df["BatchID"] == batch).sum()) - 1)
    is_live_batch = str(batch).upper().startswith("LIVE")
    if batch != prev_batch:
        st.session_state._last_batch_seen = batch
        st.session_state.sel_step = max_idx if is_live_batch else min(2, max_idx)
    if max_idx >= 1:
        default_step = max_idx if is_live_batch else min(2, max_idx)
        cur = int(st.session_state.get("sel_step", default_step))
        st.session_state.sel_step = min(max(cur, 0), max_idx)
        step_idx = col_step.slider(
            "Time in storage (reading #)", 0, max_idx, key="sel_step",
            help="Each step is one logged sensor reading from this batch (about 6 hours apart in the sample data, "
                 "or 15 minutes apart for LIVE_Crate01). Move it to replay the crate through time; "
                 "for LIVE batches it defaults to the latest reading.",
        )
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
    raw_label = row["Remaining_Hours"]
    label_hours = float(pred_rem if pd.isna(raw_label) else raw_label)
    progress = min(1.0, thermal_now / 2200.0) if str(batch).upper().startswith("LIVE") else (step_idx / max(1, max_idx))
    return {
        "batch": batch,
        "step": step_idx,
        "temp": temp_now,
        "rh": rh_now,
        "gas": gas_now,
        "thermal": thermal_now,
        "label_hours": label_hours,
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


def grade_countdown(pred_rem: float, grade: str) -> tuple[str | None, float]:
    """Hours until the predicted shelf life crosses into the next lower grade (conditions unchanged)."""
    limits = {"A": (48.0, "B"), "B": (24.0, "C"), "C": (8.0, "D")}
    if grade not in limits:
        return None, 0.0
    lim, nxt = limits[grade]
    return nxt, max(0.0, pred_rem - lim)


def next_action(ctx: dict) -> str:
    if ctx["water_pct"] < 15:
        return "💦 Refill the water tank now."
    if ctx["scrubber_pct"] < 20:
        return "🟣 Replace the scrubber cartridge now."
    if ctx["water_pct"] < 30:
        return "💦 Refill the water tank soon."
    if ctx["scrubber_pct"] < 35:
        return "🟣 The scrubber is wearing out. Prepare a spare cartridge."
    if ctx["grade"] in ("C", "D"):
        return "🚚 Sell this batch first."
    return "✅ Nothing to do. Keep the lid closed."


def explain_prediction(weights: dict, df: pd.DataFrame, ctx: dict) -> tuple[float, list[tuple[str, float]]]:
    """Hours added or removed by each factor versus the average reading in the trial data."""
    feats = [
        ("Temperature", "w_temp", "Temp", ctx["temp"]),
        ("Humidity", "w_rh", "RH", ctx["rh"]),
        ("Spoilage gas", "w_gas", "Gas", ctx["gas"]),
        ("Heat exposure", "w_thermal", "Thermal_Hours", ctx["thermal"]),
    ]
    base = weights["bias"] + sum(weights[k] * float(df[col].mean()) for _, k, col, _ in feats)
    deltas = [(label, weights[k] * (val - float(df[col].mean()))) for label, k, col, val in feats]
    return base, deltas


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
        if st.session_state.data_source == SRC_LIVE and st.session_state.get("_sb_online"):
            st.caption(f"🟢 Connected to **Supabase (`AgroCool`)** · {len(df)} readings across {df['BatchID'].nunique()} batches (refreshes every 15 s)")
        elif st.session_state.data_source == SRC_LIVE:
            st.caption("🟠 Supabase unreachable — showing bundled offline trial data (`data/sample_trial.json`).")
    ctx = build_context(df, weights, batch, step_idx, max_idx)
    render_3d(ctx, 500)

    grade = ctx["grade"]
    anim = "awake-card" if animate_now else ""
    scrubber_state = "fresh" if ctx["scrubber_pct"] > 35 else "wearing out"
    nxt, hrs_to_next = grade_countdown(ctx["pred_rem"], grade)
    if nxt:
        countdown = f'<div class="countdown-pill">⏳ Drops to Grade {nxt} in about {hrs_to_next:.0f} h</div>'
    else:
        countdown = '<div class="countdown-pill urgent">🚨 Sell now. Quality is already low.</div>'
    f1, f2, f3 = st.columns(3, gap="medium")
    with f1:
        hours_html = animated_number_span(ctx["pred_rem"], decimals=1, suffix=" hrs", animate_now=animate_now)
        st.markdown(
            f'<div class="farmer-card accent-top {anim}"><div class="farmer-eyebrow">Remaining freshness</div>'
            f'<div class="farmer-big-num">{hours_html}</div>'
            f'<div class="farmer-sub">About <strong>{ctx["pred_rem"] / 24.0:.1f} days</strong> left if conditions stay the same.</div>'
            f'{countdown}</div>',
            unsafe_allow_html=True,
        )
    with f2:
        st.markdown(
            f'<div class="farmer-card accent-top {anim}" style="animation-delay:60ms;">'
            f'<div style="display:flex; justify-content:space-between; align-items:center; gap:12px;"><div>'
            f'<div class="farmer-eyebrow">What to do</div>'
            f'<div style="font-size:0.96rem; font-weight:800; line-height:1.35;">{ADVICE[grade]}</div></div>'
            f'<div class="grade-badge-lg" style="background:{GRADE_COLOR[grade]};">'
            f'<span style="font-size:0.6rem; letter-spacing:0.08em; opacity:0.9;">GRADE</span>'
            f'<span style="font-size:1.9rem; line-height:1;">{grade}</span></div></div></div>',
            unsafe_allow_html=True,
        )
    with f3:
        st.markdown(
            f'<div class="farmer-card accent-top {anim}" style="animation-delay:120ms;">'
            f'<div class="farmer-eyebrow">Crate care (estimated)</div>'
            f'<div class="care-row" style="margin-top:0;"><div class="care-head"><span>💦 Water tank</span><span style="color:#0369A1;">{ctx["water_pct"]}%</span></div>'
            f'<div class="care-track"><div class="care-fill" style="width:{ctx["water_pct"]}%; background:linear-gradient(90deg,#38BDF8,#0284C7);"></div></div></div>'
            f'<div class="care-row"><div class="care-head"><span>🟣 Scrubber · {scrubber_state}</span><span style="color:#86198F;">{ctx["scrubber_pct"]}%</span></div>'
            f'<div class="care-track"><div class="care-fill" style="width:{ctx["scrubber_pct"]}%; background:linear-gradient(90deg,#E879F9,#A21CAF);"></div></div></div>'
            f'<div class="next-action">{next_action(ctx)}</div>'
            f'<div class="est-note">Levels are estimated from time in storage. The crate has no level sensors.</div></div>',
            unsafe_allow_html=True,
        )

    st.write("")
    chips = farmer_status_chips(ctx)
    k1, k2, k3 = st.columns(3, gap="medium")
    for col, chip in zip((k1, k2, k3), chips):
        col.markdown(chip, unsafe_allow_html=True)

    if st.session_state.heatwave:
        render_impact_strip(weights, ctx)


@st.cache_data
def run_cached_solver(cfg_dict: dict) -> BoxSimulationResult:
    return solve_mcycle_simulation(BoxSimulationConfig(**cfg_dict))


@st.cache_data
def run_cached_split_sweep(cfg_dict: dict) -> list[dict[str, float]]:
    return sweep_air_split(BoxSimulationConfig(**cfg_dict))


@st.cache_data
def run_cached_comm_grid(cfg_dict: dict) -> tuple[list[int], list[int], list[list[float]]]:
    return sweep_commercial_grid(BoxSimulationConfig(**cfg_dict))


def _ratio_caption(r_pct: int) -> str:
    """Explain working air split r (%) in both Working:Product and Product:Working ratios."""
    prod = 100 - r_pct
    wp = f"1:{prod / r_pct:.2f}" if r_pct > 0 else "0"
    pw = f"1:{r_pct / prod:.2f}" if prod > 0 else "∞"
    return f"Working **{r_pct}%** / Product **{prod}%** · `W:P ≈ {wp}` · `P:W ≈ {pw}`"


def _render_physics_kpis(sim: BoxSimulationResult, weights: dict, ctx: dict) -> tuple[float, str, float]:
    """Render the 4 live physics-coupled KPI cards (including passive scrubber freshness factor)."""
    elapsed_h = ctx["thermal"] / max(ctx["temp"], 1.0)
    sim_thermal = sim.t_chamber_c * elapsed_h
    sim_rem = predict_hours(weights, sim.t_chamber_c, sim.rh_chamber_pct, sim.eff_gas_ppm, sim_thermal)
    unscrubbed_rem = predict_hours(weights, sim.t_chamber_c, sim.rh_chamber_pct, ctx["gas"], sim_thermal)
    scrub_gain_h = max(0.0, sim_rem - unscrubbed_rem)
    sim_grade = classify_grade(sim_rem)
    t_cls = "badge-green" if sim.t_chamber_c <= 26.5 else ("badge-amber" if sim.t_chamber_c <= 29.0 else "badge-red")
    rh_ok = 80.0 <= sim.rh_chamber_pct <= 92.0
    scrub_tag = f" · Passive -{sim.scrubber_gas_reduction_pct:.0f}% gas (+{scrub_gain_h:.1f} h)" if sim.scrubber_gas_reduction_pct > 0 else " · Scrubber OFF"
    cards = [
        render_kpi_card(
            label="Simulated chamber temp",
            value_html=f"{sim.t_chamber_c:.1f} °C",
            badge_text=f"{sim.delta_t_vs_amb_c:+.1f} °C vs {sim.t_amb_c:.0f} °C outside",
            badge_cls=t_cls,
            icon="🌡️",
            icon_bg="#E0F2FE",
            animate_now=False,
            stagger_idx=0,
        ),
        render_kpi_card(
            label="M-Cycle supply air",
            value_html=f"{sim.t_supply_c:.1f} °C",
            badge_text=f"ε_wb {sim.eps_wb * 100:.0f}% · WB {sim.t_wb_c:.1f}° / DP {sim.t_dp_c:.1f}°",
            badge_cls="badge-aqua",
            icon="🌀",
            icon_bg="#E0F2FE",
            animate_now=False,
            stagger_idx=1,
        ),
        render_kpi_card(
            label="Chamber RH & Edge-AI",
            value_html=f"{sim.rh_chamber_pct:.1f}%",
            badge_text=f"Grade {sim_grade} · {sim_rem:.1f} h{scrub_tag}",
            badge_cls="badge-green" if (rh_ok and sim_grade == "A") else "badge-amber",
            icon="🌿",
            icon_bg="#E8F5EC",
            animate_now=False,
            stagger_idx=2,
        ),
        render_kpi_card(
            label="Cooling power & water",
            value_html=f"{sim.q_cooling_w:.1f} W",
            badge_text=f"Evap {sim.evap_ml_hr:.1f} mL/h · Tank {min(sim.tank_runtime_hr, 999):.0f} h",
            badge_cls="badge-purple",
            icon="💧",
            icon_bg="#FAE8FF",
            animate_now=False,
            stagger_idx=3,
        ),
    ]
    st.markdown("".join(cards), unsafe_allow_html=True)
    return sim_rem, sim_grade, scrub_gain_h


def _render_heat_balance_table(cfg: BoxSimulationConfig, sim: BoxSimulationResult, scrub_gain_h: float = 0.0) -> None:
    """Display transparent wall-by-wall U-values, heat gains, passive scrubber & hydraulic diagnostics."""
    n_plates = cfg.n_wet_channels + cfg.n_dry_channels + 1
    rows = [
        {
            "Component": "4 Side walls (insulated)",
            "Spec": (
                f"{cfg.xpe_foil_mm:.0f} mm XPE + {cfg.coir_mm:.0f} mm coir + {cfg.coroplast_mm:.0f} mm coroplast = {cfg.wall_insul_mm:.0f} mm"
                if cfg.insulation_mode == "prototype_composite"
                else f"{cfg.wall_insul_mm:.0f} mm wall insulation (k={cfg.wall_insul_k:.3f} W/m·K)"
            ),
            "U-value (W/m²·K)": round(sim.u_side_wm2k, 3),
            "UA (W/K)": round(sim.ua_sides_wk, 3),
            "Heat load (W)": round(sim.q_sides_w, 2),
        },
        {
            "Component": "Bottom floor (insulated)",
            "Spec": (
                f"{cfg.wall_insul_mm:.0f} mm composite + {cfg.xpe_foil_mm:.0f} mm XPE foil"
                if cfg.insulation_mode == "prototype_composite"
                else f"{cfg.wall_insul_mm:.0f} mm floor insulation"
            ),
            "U-value (W/m²·K)": round(sim.u_bottom_wm2k, 3),
            "UA (W/K)": round(sim.ua_bottom_wk, 3),
            "Heat load (W)": round(sim.q_bottom_w, 2),
        },
        {
            "Component": "Top lid",
            "Spec": f"{cfg.lid_hdpe_mm:.0f} mm HDPE + {cfg.lid_insul_mm:.0f} mm lid insulation",
            "U-value (W/m²·K)": round(sim.u_lid_wm2k, 3),
            "UA (W/K)": round(sim.ua_lid_wk, 3),
            "Heat load (W)": round(sim.q_lid_w, 2),
        },
        {
            "Component": f"Produce respiration ({cfg.produce_kg:.0f} kg)",
            "Spec": f"Q10 = {cfg.q10_resp:.1f} Arrhenius scaling at {sim.t_chamber_c:.1f} °C",
            "U-value (W/m²·K)": None,
            "UA (W/K)": None,
            "Heat load (W)": round(sim.q_resp_w, 2),
        },
        {
            "Component": "Fans & external electronics",
            "Spec": f"{cfg.n_fans} × {cfg.fan_model} ({sim.total_fan_watts:.1f} W) · ESP32/regulator outside lid (~{cfg.electronics_watts:.2f} W internal sensors)",
            "U-value (W/m²·K)": None,
            "UA (W/K)": None,
            "Heat load (W)": round(sim.q_elec_w, 2),
        },
        {
            "Component": "Passive KMnO₄ scrubber (no fan)",
            "Spec": (
                f"Passive mesh cartridge · -{sim.scrubber_gas_reduction_pct:.0f}% VOC/ethylene ({cfg.baseline_gas_ppm:.0f}→{sim.eff_gas_ppm:.0f} ppm, +{scrub_gain_h:.1f} h shelf life)"
                if sim.scrubber_mode == "passive"
                else "Scrubber disabled (0% gas reduction)"
            ),
            "U-value (W/m²·K)": None,
            "UA (W/K)": None,
            "Heat load (W)": 0.0,
        },
        {
            "Component": "TOTAL COOLING LOAD = M-CYCLE COOLING",
            "Spec": (
                f"{n_plates}×{cfg.plate_thick_mm:.1f} mm Al ({cfg.n_wet_channels}W/{cfg.n_dry_channels}D, {cfg.channel_gap_mm:.1f} mm gap, depth {sim.mcycle_stack_depth_mm:.1f} mm, {sim.total_wetted_area_m2:.2f} m² wet) · "
                f"V̇={sim.v_total_ls:.2f} L/s · ΔP={sim.dp_system_pa:.1f} Pa"
            ),
            "U-value (W/m²·K)": None,
            "UA (W/K)": round(sim.ua_total_wk, 3),
            "Heat load (W)": round(sim.q_total_load_w, 2),
        },
    ]
    st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)


def _render_split_sweep_chart(sweep_rows: list[dict[str, float]], sim: BoxSimulationResult, title: str, key_suffix: str) -> None:
    df_sw = pd.DataFrame(sweep_rows)
    best_row = df_sw.loc[df_sw["t_chamber_c"].idxmin()]
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=df_sw["r_pct"], y=df_sw["t_chamber_c"], mode="lines+markers", name="Chamber temp (°C)", line=dict(color=LEAF, width=3), marker=dict(size=6)))
    fig.add_trace(go.Scatter(x=df_sw["r_pct"], y=df_sw["t_supply_c"], mode="lines+markers", name="M-Cycle supply (°C)", line=dict(color=AQUA, width=2.5), marker=dict(size=5)))
    fig.add_hline(y=sim.t_wb_c, line_dash="dot", line_color="#94A3B8", annotation_text=f"Wet-bulb {sim.t_wb_c:.1f} °C", annotation_position="top right", annotation_font=dict(size=10, color="#64748B"))
    fig.add_hline(y=sim.t_dp_c, line_dash="dash", line_color="#0284C7", annotation_text=f"Dew-point {sim.t_dp_c:.1f} °C", annotation_position="bottom right", annotation_font=dict(size=10, color="#0284C7"))
    for r_mark, lbl in ((25, "W:P 1:3"), (33, "W:P 1:2"), (50, "1:1"), (67, "P:W 1:2")):
        fig.add_vline(x=r_mark, line_dash="dot", line_color="#E5DDD0", line_width=1, annotation_text=lbl, annotation_position="top", annotation_font=dict(size=9, color="#8A7D68"))
    fig.add_trace(go.Scatter(x=[best_row["r_pct"]], y=[best_row["t_chamber_c"]], mode="markers", name=f"Optimal r={int(best_row['r_pct'])}%", marker=dict(size=12, color=MANGO, symbol="star", line=dict(color="#1C2B22", width=1))))
    style_plotly(fig, title, "Working air split r (%)", "Temperature (°C)", height=320)
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False}, key=f"split_sweep_{key_suffix}")


def _render_axial_profile_chart(sim: BoxSimulationResult, key_suffix: str) -> None:
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=sim.x_mm, y=sim.t_dry_profile, mode="lines", name="Dry product channel (top→bottom)", line=dict(color=AQUA, width=3)))
    fig.add_trace(go.Scatter(x=sim.x_mm, y=sim.t_wet_profile, mode="lines", name="Wet working channel (bottom→top)", line=dict(color="#E11D48", width=2.5)))
    fig.add_trace(go.Scatter(x=sim.x_mm, y=sim.t_surf_profile, mode="lines", name="Wet cellulose pad surface", line=dict(color=LEAF, width=2, dash="dot")))
    fig.add_hline(y=sim.t_wb_c, line_dash="dot", line_color="#94A3B8", annotation_text=f"WB {sim.t_wb_c:.1f} °C", annotation_position="top right", annotation_font=dict(size=10, color="#64748B"))
    style_plotly(fig, "1-D counterflow axial temperature profile", "Distance down plate (mm · 0=top fan, max=bottom plenum)", "Temperature (°C)", height=320)
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False}, key=f"axial_prof_{key_suffix}")


def _render_prototype_sim_tab(ctx: dict, weights: dict) -> None:
    amb_t = float(st.session_state.ambient_ref)
    amb_rh = float(st.session_state.ambient_rh)

    with st.container(border=True):
        c1, c2, c3 = st.columns([1.35, 1.25, 1.1], gap="medium")
        proto_load_opts = ["Low load (2.5 kg)", "High load (5.0 kg)", "Full load (7.5 kg)"]
        if st.session_state.get("proto_load") not in proto_load_opts:
            st.session_state.proto_load = "Full load (7.5 kg)"
        load_choice = c1.segmented_control(
            "Banana produce load",
            proto_load_opts,
            key="proto_load",
        ) or "Full load (7.5 kg)"
        if "Full" in load_choice:
            prod_kg, load_mode, load_badge = 7.5, "full", "Full load (7.5 kg)"
        elif "High" in load_choice:
            prod_kg, load_mode, load_badge = 5.0, "high", "High load (5 kg)"
        else:
            prod_kg, load_mode, load_badge = 2.5, "low", "Low load (2.5 kg)"
        c1.caption("Max banana box capacity: **~6.3–7.5 kg** in `~18 L` net space (`0.35–0.42 kg/L`).")

        r_pct = c2.slider("Working air split r (%)", 20, 75, step=1, key="proto_work_split")
        c2.caption(_ratio_caption(int(r_pct)))

        fan_spd = c3.slider("8025 5V top fan speed (%)", 20, 100, step=5, key="proto_fan_speed")
        c3.caption("1 × 80×80×25 mm 5V axial fan · top-to-bottom flow")

        with st.expander("⚙️ Prototype M-Cycle core (short wall 263 mm), plate thickness & lid insulation"):
            g1, g2, g3, g4, g5 = st.columns(5)
            n_wet = g1.slider("Wet channels (W)", 4, 14, step=1, key="proto_n_wet", help="Number of wet (cellulose-lined) channels on the right short wall (default 10W for finalized FKT AutoCAD build).")
            n_dry = g2.slider("Dry channels (D)", 3, 14, step=1, key="proto_n_dry", help="Number of dry (product-air) channels (default 10D for finalized 10W/10D FKT AutoCAD build; 21 × 1.0 mm Al plates).")
            plate_t = g3.number_input("Al plate thickness (mm)", 0.3, 2.0, step=0.1, key="proto_plate_t", help="Fixed at 1.0 mm for purchased aluminum sheets; editable to compare thinner plates.")
            gap_mm = g4.slider("Plate gap (mm)", 2.5, 8.0, step=0.5, key="proto_gap_mm")
            lid_insul = g5.slider("Lid insulation (mm XPE)", 5, 40, step=5, key="proto_lid_insul_mm")

            m1, m2, m3, m4 = st.columns(4)
            pad_w = m1.number_input("Pad width on short wall (mm)", 140, 255, step=5, key="proto_pad_w", help="Default 240 mm inside 263 mm short interior wall (leaves ~11.5 mm per side for framing & wet exhaust seals).")
            pad_l = m2.number_input("Pad flow length (mm)", 140, 240, step=5, key="proto_pad_l", help="Default 200 mm inside 271 mm interior height (leaves 71 mm for bottom plenum + top 8025 fan & manifold).")
            pad_t = m3.number_input("Cellulose dry thickness (mm)", 0.2, 1.0, step=0.05, key="proto_pad_t")
            under_h = m4.number_input("Porous under-plate height (mm)", 15, 50, step=5, key="proto_underplate_h")

            stack_mm = (int(n_wet) + int(n_dry) + 1) * float(plate_t) + (int(n_wet) + int(n_dry)) * float(gap_mm)
            rem_len_mm = max(0.0, 404.0 - stack_mm - 8.0)
            st.caption(
                f"Short-wall stack: **{int(n_wet)}W / {int(n_dry)}D** ({int(n_wet) + int(n_dry) + 1} × {float(plate_t):.1f} mm Al plates) · "
                f"Stack depth = **{stack_mm:.1f} mm** (leaves **~{rem_len_mm:.0f} × 263 mm** produce space) · "
                f"Pad face = **{int(pad_w)} × {int(pad_l)} mm** · Top partition water reservoir + external lid ESP32."
            )

            h1, h2, h3 = st.columns([1.2, 1.0, 1.4], vertical_alignment="bottom")
            scrub_on = h1.toggle("Passive KMnO₄ scrubber (no fan)", key="proto_scrubber")
            use_ov = h2.toggle("Manual flow override", key="proto_override_flow")
            manual_v = h3.slider("Manual V̇_tot (L/s)", 0.8, 12.0, step=0.2, key="proto_manual_vtot", disabled=not use_ov)

    cfg = make_prototype_config(
        ambient_temp_c=amb_t,
        ambient_rh_pct=amb_rh,
        produce_kg=prod_kg,
        produce_load_mode=load_mode,
        work_split_pct=float(r_pct),
        fan_speed_pct=float(fan_spd),
        n_wet_channels=int(n_wet),
        n_dry_channels=int(n_dry),
        plate_thick_mm=float(plate_t),
        channel_gap_mm=float(gap_mm),
        lid_insul_mm=float(lid_insul),
        pad_width_mm=float(pad_w),
        pad_length_mm=float(pad_l),
        pad_dry_thick_mm=float(pad_t),
        underplate_height_mm=float(under_h),
        scrubber_mode="passive" if scrub_on else "off",
        scrubber_on=bool(scrub_on),
        scrubber_watts=0.0,
        baseline_gas_ppm=float(ctx["gas"]),
        override_flow_ls=float(manual_v) if use_ov else None,
    )
    sim = run_cached_solver(cfg.__dict__)
    sweep_rows = run_cached_split_sweep(cfg.__dict__)
    fan_spec = FAN_PRESETS[cfg.fan_model]

    col3d, colk = st.columns([2.25, 1], gap="medium")
    with colk:
        sim_rem, sim_grade, scrub_gain_h = _render_physics_kpis(sim, weights, ctx)
    with col3d:
        render_vault_3d(
            temp_now=sim.t_chamber_c,
            rh_now=sim.rh_chamber_pct,
            gas_now=sim.eff_gas_ppm,
            pred_rem=sim_rem,
            grade=sim_grade,
            water_pct=ctx["water_pct"],
            scrubber_pct=ctx["scrubber_pct"],
            selected_batch=load_badge,
            ambient_temp=amb_t,
            ambient_rh=amb_rh,
            supply_temp=sim.t_supply_c,
            vtot_ls=sim.v_total_ls,
            v_prod_ls=sim.v_product_ls,
            work_split_pct=int(r_pct),
            scrubber_on=bool(scrub_on),
            scrubber_mode=sim.scrubber_mode,
            scrubber_gas_reduction_pct=sim.scrubber_gas_reduction_pct,
            camera_preset=st.session_state.cam_preset,
            exploded_default=bool(st.session_state.exploded_3d),
            height=525,
            box_mode="prototype",
            box_label="PROTOTYPE 470×330×300",
            outer_l_mm=cfg.outer_l_mm,
            outer_w_mm=cfg.outer_w_mm,
            outer_h_mm=cfg.outer_h_mm,
            inner_l_mm=cfg.inner_l_mm,
            inner_w_mm=cfg.inner_w_mm,
            inner_h_mm=cfg.inner_h_mm,
            insulation_mode="prototype_composite",
            wall_insul_mm=cfg.wall_insul_mm,
            wall_insul_k=0.0462,
            lid_hdpe_mm=cfg.lid_hdpe_mm,
            lid_insul_mm=cfg.lid_insul_mm,
            shell_hdpe_mm=cfg.shell_hdpe_mm,
            insul_desc=f"5 mm XPE aluminum-foil foam + 25 mm coconut coir + 3 mm plastic coroplast board (33 mm) on sides & bottom; 3 mm HDPE + {cfg.lid_insul_mm:.0f} mm XPE foil on lid.",
            core_orientation="short_wall",
            n_wet_channels=cfg.n_wet_channels,
            n_dry_channels=cfg.n_dry_channels,
            pad_width_mm=cfg.pad_width_mm,
            pad_length_mm=cfg.pad_length_mm,
            channel_gap_mm=cfg.channel_gap_mm,
            plate_thick_mm=cfg.plate_thick_mm,
            pad_dry_thick_mm=cfg.pad_dry_thick_mm,
            underplate_height_mm=cfg.underplate_height_mm,
            n_fans=cfg.n_fans,
            fan_model=cfg.fan_model,
            fan_width_mm=float(fan_spec["width_mm"]),
            fan_height_mm=float(fan_spec["height_mm"]),
            fan_watts=sim.total_fan_watts,
            dp_pa=sim.dp_system_pa,
            eps_wb_pct=sim.eps_wb * 100.0,
            evap_ml_hr=sim.evap_ml_hr,
            tank_runtime_hr=sim.tank_runtime_hr,
            reservoir_l=cfg.reservoir_liters,
            u_side=sim.u_side_wm2k,
            u_lid=sim.u_lid_wm2k,
            q_cond=sim.q_cond_total_w,
            q_resp=sim.q_resp_w,
            produce_kg=cfg.produce_kg,
            produce_load_mode=load_mode,
        )

    best_pt = min(sweep_rows, key=lambda x: x["t_chamber_c"])
    if sim.vel_dry_ms > 1.2:
        st.info(
            f"Air velocity in the {cfg.n_dry_channels} dry channels is **{sim.vel_dry_ms:.2f} m/s** (`V̇ = {sim.v_total_ls:.1f} L/s`, `ε_wb = {sim.eps_wb*100:.0f}%`). "
            f"Lowering PWM fan speed to **50–70%** or tightening gap to **3.0 mm** pushes supply air below wet-bulb (**{sim.t_wb_c:.1f} °C**). "
            f"Lowest chamber temp at current speed occurs around **r = {int(best_pt['r_pct'])}%** (**{best_pt['t_chamber_c']:.1f} °C**).",
            title="Prototype M-Cycle insight",
        )
    else:
        st.success(
            f"Sub-wet-bulb / high-efficiency operating point! Optimal air split at current fan speed is **r = {int(best_pt['r_pct'])}%** working air (chamber **{best_pt['t_chamber_c']:.1f} °C**, supply **{best_pt['t_supply_c']:.1f} °C**, `ε_wb = {best_pt['eps_wb_pct']:.0f}%`).",
            title="Prototype operating point",
        )

    ch1, ch2 = st.columns(2, gap="medium")
    with ch1:
        _render_split_sweep_chart(sweep_rows, sim, "Working air split r (%) sweep — Prototype", "proto")
    with ch2:
        _render_axial_profile_chart(sim, "proto")

    st.markdown('<div class="sec-title">Composite insulation & thermal energy balance (Prototype)</div>', unsafe_allow_html=True)
    _render_heat_balance_table(cfg, sim, scrub_gain_h)


def _render_commercial_sim_tab(ctx: dict, weights: dict) -> None:
    amb_t = float(st.session_state.ambient_ref)
    amb_rh = float(st.session_state.ambient_rh)

    with st.container(border=True):
        r1c1, r1c2, r1c3, r1c4 = st.columns([1.45, 0.9, 1.25, 1.1], gap="medium")
        comm_load_opts = ["Low load (50 kg)", "High load (100 kg)", "Full load (140 kg)"]
        if st.session_state.get("comm_load") not in comm_load_opts:
            st.session_state.comm_load = "Full load (140 kg)"
        load_choice = r1c1.segmented_control(
            "Commercial banana load",
            comm_load_opts,
            key="comm_load",
        ) or "Full load (140 kg)"
        if "Full" in load_choice:
            prod_kg, load_mode, load_badge = 140.0, "full", "Full load (140 kg)"
        elif "High" in load_choice:
            prod_kg, load_mode, load_badge = 100.0, "high", "High load (100 kg)"
        else:
            prod_kg, load_mode, load_badge = 50.0, "low", "Low load (50 kg)"

        n_fans = r1c2.slider("Number of top fans", 1, 8, step=1, key="comm_n_fans")
        fan_model = r1c3.selectbox("Fan model", list(FAN_PRESETS.keys()), key="comm_fan_model")
        r_pct = r1c4.slider("Working air split r (%)", 20, 75, step=1, key="comm_work_split")
        r1c4.caption(_ratio_caption(int(r_pct)))

        r2c1, r2c2, r2c3, r2c4 = st.columns([1.35, 1.1, 1.1, 1.0], gap="medium")
        insul_type = r2c1.selectbox("Insulation material", list(INSULATION_PRESETS.keys()), key="comm_insul_type")
        wall_mm = r2c2.slider("Wall & floor insulation (mm)", 15, 80, step=5, key="comm_wall_insul_mm")
        lid_mm = r2c3.slider("Lid insulation (mm)", 5, 60, step=5, key="comm_lid_insul_mm")
        fan_spd = r2c4.slider("Fan speed (%)", 20, 100, step=5, key="comm_fan_speed")

        with st.expander("⚙️ Commercial M-Cycle core sizing (480 L bin · 1,200×800×680 mm Euro-pallet)"):
            m1, m2, m3, m4, m5 = st.columns(5, vertical_alignment="bottom")
            n_wet = m1.slider("Wet channels (W)", 4, 18, step=1, key="comm_n_wet")
            pad_w = m2.number_input("Core width (mm)", 250, 950, step=20, key="comm_pad_w")
            pad_l = m3.number_input("Plate length (mm)", 220, 520, step=20, key="comm_pad_l")
            gap_mm = m4.slider("Plate gap (mm)", 3.0, 8.0, step=0.5, key="comm_gap_mm")
            under_h = m5.number_input("Porous floor height (mm)", 25, 80, step=5, key="comm_underplate_h")
            scrub_on = st.toggle("Passive KMnO₄ scrubber (no fan, commercial cartridge)", key="comm_scrubber")

    insul_k = float(INSULATION_PRESETS[insul_type]["k_eff"])
    cfg = make_commercial_config(
        ambient_temp_c=amb_t,
        ambient_rh_pct=amb_rh,
        produce_kg=prod_kg,
        produce_load_mode=load_mode,
        n_fans=int(n_fans),
        fan_model=fan_model,
        fan_speed_pct=float(fan_spd),
        wall_insul_mm=float(wall_mm),
        wall_insul_k=insul_k,
        lid_insul_mm=float(lid_mm),
        lid_insul_k=insul_k,
        work_split_pct=float(r_pct),
        n_wet_channels=int(n_wet),
        n_dry_channels=max(3, int(n_wet) - 1),
        pad_width_mm=float(pad_w),
        pad_length_mm=float(pad_l),
        channel_gap_mm=float(gap_mm),
        underplate_height_mm=float(under_h),
        scrubber_mode="passive" if scrub_on else "off",
        scrubber_on=bool(scrub_on),
        scrubber_watts=0.0,
        baseline_gas_ppm=float(ctx["gas"]),
    )
    sim = run_cached_solver(cfg.__dict__)
    sweep_rows = run_cached_split_sweep(cfg.__dict__)
    fan_counts, insul_list, z_mat = run_cached_comm_grid(cfg.__dict__)
    fan_spec = FAN_PRESETS[cfg.fan_model]

    col3d, colk = st.columns([2.25, 1], gap="medium")
    with colk:
        sim_rem, sim_grade, scrub_gain_h = _render_physics_kpis(sim, weights, ctx)
    with col3d:
        render_vault_3d(
            temp_now=sim.t_chamber_c,
            rh_now=sim.rh_chamber_pct,
            gas_now=sim.eff_gas_ppm,
            pred_rem=sim_rem,
            grade=sim_grade,
            water_pct=ctx["water_pct"],
            scrubber_pct=ctx["scrubber_pct"],
            selected_batch=load_badge,
            ambient_temp=amb_t,
            ambient_rh=amb_rh,
            supply_temp=sim.t_supply_c,
            vtot_ls=sim.v_total_ls,
            v_prod_ls=sim.v_product_ls,
            work_split_pct=int(r_pct),
            scrubber_on=bool(scrub_on),
            scrubber_mode=sim.scrubber_mode,
            scrubber_gas_reduction_pct=sim.scrubber_gas_reduction_pct,
            camera_preset=st.session_state.cam_preset,
            exploded_default=bool(st.session_state.exploded_3d),
            height=525,
            box_mode="commercial",
            box_label="COMMERCIAL 480L BIN",
            outer_l_mm=cfg.outer_l_mm,
            outer_w_mm=cfg.outer_w_mm,
            outer_h_mm=cfg.outer_h_mm,
            inner_l_mm=cfg.inner_l_mm,
            inner_w_mm=cfg.inner_w_mm,
            inner_h_mm=cfg.inner_h_mm,
            insulation_mode="custom_single",
            wall_insul_mm=cfg.wall_insul_mm,
            wall_insul_k=cfg.wall_insul_k,
            lid_hdpe_mm=cfg.lid_hdpe_mm,
            lid_insul_mm=cfg.lid_insul_mm,
            shell_hdpe_mm=cfg.shell_hdpe_mm,
            insul_title=f"{cfg.wall_insul_mm:.0f} mm {insul_type}",
            insul_desc=f"{INSULATION_PRESETS[insul_type]['label']} on walls/floor ({cfg.wall_insul_mm:.0f} mm) and lid ({cfg.lid_insul_mm:.0f} mm).",
            core_orientation="long_wall",
            n_wet_channels=cfg.n_wet_channels,
            n_dry_channels=cfg.n_dry_channels,
            pad_width_mm=cfg.pad_width_mm,
            pad_length_mm=cfg.pad_length_mm,
            channel_gap_mm=cfg.channel_gap_mm,
            plate_thick_mm=cfg.plate_thick_mm,
            pad_dry_thick_mm=cfg.pad_dry_thick_mm,
            underplate_height_mm=cfg.underplate_height_mm,
            n_fans=cfg.n_fans,
            fan_model=cfg.fan_model,
            fan_width_mm=float(fan_spec["width_mm"]),
            fan_height_mm=float(fan_spec["height_mm"]),
            fan_watts=sim.total_fan_watts,
            dp_pa=sim.dp_system_pa,
            eps_wb_pct=sim.eps_wb * 100.0,
            evap_ml_hr=sim.evap_ml_hr,
            tank_runtime_hr=sim.tank_runtime_hr,
            reservoir_l=cfg.reservoir_liters,
            u_side=sim.u_side_wm2k,
            u_lid=sim.u_lid_wm2k,
            q_cond=sim.q_cond_total_w,
            q_resp=sim.q_resp_w,
            produce_kg=cfg.produce_kg,
            produce_load_mode=load_mode,
        )

    # Identify best (fans, insulation) cell in the 2D sweep
    best_t, best_f, best_ins = 999.0, n_fans, wall_mm
    for r_idx, t_ins in enumerate(insul_list):
        for c_idx, nf in enumerate(fan_counts):
            if z_mat[r_idx][c_idx] < best_t:
                best_t, best_f, best_ins = z_mat[r_idx][c_idx], nf, t_ins
    st.info(
        f"Across the sweep for **{prod_kg:.0f} kg** ({fan_model}, {insul_type}), lowest chamber temperature is **{best_t:.1f} °C** at **{best_f} fans** and **{best_ins} mm** insulation. "
        f"Current selection ({n_fans} fans, {wall_mm} mm walls): **{sim.t_chamber_c:.1f} °C**, **{sim.total_fan_watts:.1f} W** fan power, **{sim.evap_ml_hr:.0f} mL/hr** evaporation.",
        title="Commercial 480 L bin optimization",
    )

    ch1, ch2 = st.columns(2, gap="medium")
    with ch1:
        fig_hm = go.Figure(
            data=go.Heatmap(
                z=z_mat,
                x=[f"{nf} fan{'s' if nf > 1 else ''}" for nf in fan_counts],
                y=[f"{t_i} mm" for t_i in insul_list],
                colorscale=[[0.0, "#1F7A4D"], [0.5, "#F59E0B"], [1.0, "#E8452C"]],
                text=[[f"{v:.1f}°C" for v in row] for row in z_mat],
                texttemplate="%{text}",
                textfont=dict(size=11, color="#FFFFFF"),
                colorbar=dict(title="T_ch (°C)", thickness=12),
            )
        )
        style_plotly(fig_hm, "Optimization map: Fans × Insulation thickness (°C)", "Number of top axial fans", "Wall & lid insulation", height=320, legend=False)
        st.plotly_chart(fig_hm, width="stretch", config={"displayModeBar": False}, key="comm_heatmap")
    with ch2:
        _render_split_sweep_chart(sweep_rows, sim, "Working air split r (%) sweep — Commercial 480 L", "comm")

    st.markdown('<div class="sec-title">Commercial bin insulation & thermal energy balance (480 L)</div>', unsafe_allow_html=True)
    _render_heat_balance_table(cfg, sim, scrub_gain_h)


def render_why_this_grade(df: pd.DataFrame, weights: dict, ctx: dict) -> None:
    """Explain the prediction (waterfall) and show model-vs-actual for the selected batch."""
    grade = ctx["grade"]
    nxt, hrs_to_next = grade_countdown(ctx["pred_rem"], grade)
    pill = (
        f'<span class="countdown-pill">⏳ Drops to Grade {nxt} in about {hrs_to_next:.0f} h if conditions stay the same</span>'
        if nxt else '<span class="countdown-pill urgent">🚨 Already Grade D</span>'
    )
    st.markdown(f'<div class="sec-title">Why Grade {grade}?</div>{pill}', unsafe_allow_html=True)

    base, deltas = explain_prediction(weights, df, ctx)
    final = base + sum(d for _, d in deltas)
    labels = ["Average reading"] + [lab for lab, _ in deltas] + ["This reading"]
    values = [base] + [d for _, d in deltas] + [final]
    fig_w = go.Figure(go.Waterfall(
        x=labels, y=values, measure=["absolute"] + ["relative"] * len(deltas) + ["total"],
        text=[f"{base:.0f} h"] + [f"{d:+.1f} h" for _, d in deltas] + [f"{final:.0f} h"],
        textposition="outside", connector=dict(line=dict(color="#D9C9A8", width=1)),
        increasing=dict(marker=dict(color=LEAF)), decreasing=dict(marker=dict(color=TOMATO)),
        totals=dict(marker=dict(color="#1C2B22")),
    ))
    style_plotly(fig_w, "Hours added or removed by each factor", "", "Predicted remaining hours (h)", height=360, legend=False)
    fig_w.update_yaxes(rangemode="tozero")

    batch_df = df[df["BatchID"] == ctx["batch"]].reset_index(drop=True)
    preds = [predict_hours(weights, r.Temp, r.RH, r.Gas, r.Thermal_Hours) for r in batch_df.itertuples()]
    fig_m = go.Figure()
    if batch_df["Remaining_Hours"].notna().any():
        fig_m.add_trace(go.Scatter(x=batch_df.index, y=batch_df["Remaining_Hours"], mode="lines+markers", name="Measured (trial label)",
                                   line=dict(color=MANGO, width=2.2, dash="dot"), marker=dict(size=5)))
    fig_m.add_trace(go.Scatter(x=batch_df.index, y=preds, mode="lines+markers", name="Model prediction",
                               line=dict(color=LEAF, width=2.8), marker=dict(size=5)))
    fig_m.add_vline(x=ctx["step"], line_dash="dot", line_color="#1C2B22", line_width=1)
    for y, txt in ((48, "Grade A<br>≥ 48 h"), (24, "Grade B<br>≥ 24 h")):
        fig_m.add_hline(y=y, line_dash="dot", line_color="#D9C9A8", line_width=1)
        fig_m.add_annotation(xref="paper", x=1, yref="y", y=y, text=txt, showarrow=False, xanchor="left", xshift=6, font=dict(size=10, color="#8A6D2F"))
    style_plotly(fig_m, f"Model vs measured · {ctx['batch']}", "Reading #", "Remaining hours (h)", height=360, right_margin=78)

    c1, c2 = st.columns(2, gap="medium")
    with c1:
        with chart_container("why_waterfall", animate_now):
            st.plotly_chart(fig_w, width="stretch", config={"displayModeBar": False})
    with c2:
        with chart_container("why_model", animate_now):
            st.plotly_chart(fig_m, width="stretch", config={"displayModeBar": False})
    st.caption(
        f"Bars show how much this reading is above or below the average reading in the trial data. "
        f"The model is typically off by about ±{weights['mae']:.1f} h on batches it has not seen."
    )


def render_management_overview(df: pd.DataFrame, weights: dict, batch, step_idx: int, max_idx: int) -> None:
    ctx = build_context(df, weights, batch, step_idx, max_idx)

    tab_proto, tab_comm = st.tabs([
        "📦 Current Prototype (470 × 330 × 300 mm)",
        "🚛 Commercial Wholesale Bin (480 L · 1,200 × 800 × 680 mm)",
    ])
    with tab_proto:
        _render_prototype_sim_tab(ctx, weights)
    with tab_comm:
        _render_commercial_sim_tab(ctx, weights)

    render_why_this_grade(df, weights, ctx)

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
            grp = grp.dropna(subset=[y_col]).reset_index(drop=True)
            if grp.empty:
                continue
            is_cooled = "cool" in str(bid).lower() or str(bid).upper().startswith("LIVE")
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
        c1, c2, c3, c4, c5 = st.columns([1.15, 1.1, 1.35, 0.9, 0.9], gap="medium")
        src = c1.selectbox("Dataset", DATA_SOURCES, key="data_source")
        uploaded = c1.file_uploader("Trial log (.csv / .json)", type=["csv", "json"], key="trial_upload") if src == SRC_UPLOAD else None
        df, label = get_active_dataset(uploaded)
        batch, step_idx, max_idx = batch_step_controls(df, c2, c3)
        c4.number_input("Outside temp (°C)", 25.0, 42.0, step=0.5, key="ambient_ref")
        c5.number_input("Outside RH (%)", 40.0, 95.0, step=1.0, key="ambient_rh")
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
