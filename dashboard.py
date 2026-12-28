"""
AgroCool Bio-vault — Flagship 3D Digital Twin, Farmer Monitor & ROI Dashboard (English)

Two audiences, one app:
- Farmer Mode (default): 3D Bio-vault + 3 big jargon-free cards + 3 plain-language status chips.
- Management Mode: compact input strip -> live 3D twin + KPIs -> deep dives (trends, ROI, ESP32 weights).

Run locally:
    streamlit run dashboard.py
"""

from __future__ import annotations

import base64
import importlib
import inspect
import math
import os
import re
import tempfile
from datetime import datetime, timedelta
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

import ml.train_controller as _controller_mod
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


_controller_mod = _sync_local_module(_controller_mod)
_mcycle_mod = _sync_local_module(
    _mcycle_mod,
    force_reload="core_orientation" not in getattr(_mcycle_mod.BoxSimulationConfig, "__dataclass_fields__", {}),
)
_interactions_mod = _sync_local_module(_interactions_mod)
_vault_3d_mod = _sync_local_module(
    _vault_3d_mod,
    force_reload="viewer_mode" not in inspect.signature(_vault_3d_mod.render_vault_3d).parameters,
)

from ml.train_controller import (
    GAS_PURGE_MIN_FAN_PCT,
    GAS_PURGE_OFF_PPM,
    GAS_PURGE_ON_PPM,
    PUMP_DRY_ON_RH_PCT,
    PUMP_OFF_MAX_RH_PCT,
    PUMP_OFF_TEMP_C,
    PUMP_ON_MAX_RH_PCT,
    PUMP_ON_TEMP_C,
    compute_fan_duty_pct,
    compute_gas_purge_active,
    compute_pump_on,
    get_esp32_fan_model,
    predict_ml_control,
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
    handle_action,
    inject_theme_css,
    render_action_bridge,
    render_kpi_card,
    render_navbar,
    style_plotly,
)
from ui.vault_3d import render_vault_3d

# ============================================================================
# 1. PAGE CONFIG, THEME, STATE
# ============================================================================
SHOW_DEMO_MENU = True

_FAVICON_PATH = Path(__file__).resolve().parent / "assets" / "agrocool_favicon.svg"
st.set_page_config(
    page_title="AgroCool Bio-Vault | 3D Digital Twin & Farmer Monitor",
    page_icon=str(_FAVICON_PATH) if _FAVICON_PATH.exists() else ":material/eco:",
    layout="wide",
    initial_sidebar_state="collapsed",
)
inject_theme_css()

SRC_LIVE = "Live (Supabase)"
SRC_UPLOAD = "Upload file"
DATA_SOURCES = [SRC_LIVE, SRC_UPLOAD]

# Way 2 filter: legacy seeded demo batches hidden by default (kept intact in Supabase)
LEGACY_SEEDED_BATCH_IDS = {
    "B02_Cooled",
    "B03_Cooled",
    "B04_Ambient",
    "B05_Ambient",
    "LIVE_Crate01",
}
SUPABASE_ROW_LIMIT = 2000

# Public read-only Supabase configuration (enforced read-only by Postgres RLS; override via st.secrets or env vars)
DEFAULT_SUPABASE_URL = "https://dqsbyampdopmislvhqwf.supabase.co"
DEFAULT_SUPABASE_PUBLISHABLE_KEY = "sb_publishable_v1lsSlbTxowpjqAnoOT_og_n37K6nz_"

DEFAULT_STATE = {
    "view_mode": "farmer",
    "active_nav": "overview",
    "farmer_crate_idx": 0,
    "farmer_grade_filter": "all",
    "farmer_intake_mode": {0: None, 1: None, 2: None, 3: None},
    "farmer_thermal_offset": {0: 0.0, 1: 0.0, 2: 0.0, 3: 0.0},
    "farmer_fan_override": {},
    "farmer_pump_override": {},
    "farmer_pump_last_pulse_sec": {},
    "farmer_pump_last_pulse_at": {},
    "farmer_water_refilled_at": {},
    "farmer_scrubber_replaced_at": {},
    "farmer_battery_replaced_at": {},
    "farmer_grade_preview_on": False,
    "farmer_grade_preview_rem_h": 64.0,
    "farmer_page_mode": "Real Data",
    "farmer_sales": [],
    "farmer_empty_crates": {},
    "farmer_sold_batches": [],
    "farmer_demo_sales": [
        {"crate_id": "Crate 01", "batch_id": "B01_Demo_A", "fruit": "Banana", "weight_kg": 7.5, "grade_at_sale": "A", "estimated_value_rm": 34.50, "amount_rm": 34.50, "sold_at": "2026-12-12T10:15:00"},
        {"crate_id": "Crate 02", "batch_id": "B02_Demo_A", "fruit": "Banana", "weight_kg": 7.5, "grade_at_sale": "A", "estimated_value_rm": 34.50, "amount_rm": 36.00, "sold_at": "2026-12-16T11:30:00"},
        {"crate_id": "Crate 03", "batch_id": "B03_Demo_B", "fruit": "Banana", "weight_kg": 7.5, "grade_at_sale": "B", "estimated_value_rm": 31.80, "amount_rm": 32.50, "sold_at": "2026-12-20T09:45:00"},
        {"crate_id": "Crate 01", "batch_id": "B04_Demo_A", "fruit": "Banana", "weight_kg": 7.5, "grade_at_sale": "A", "estimated_value_rm": 34.50, "amount_rm": 38.00, "sold_at": "2026-12-23T14:20:00"},
    ],
    "farmer_demo_empty_crates": {},
    "farmer_custom_fruit": {},
    "farmer_custom_weight": {},
    "farmer_added_crates": {"Real Data": [], "Demo Data": []},
    "show_legacy_seeded": False,
    "live_auto_refresh": False,
    "live_refresh_interval": "30s",
    "cam_preset": "iso",
    "exploded_3d": False,
    "heatwave": False,
    "data_source": SRC_LIVE,
    "ambient_ref": DEFAULT_AMBIENT,
    "ambient_rh": 65.0,
    "vtot_ls": 6.0,
    "work_split_pct": 30,
    "scrubber_on": False,
    # Prototype simulation defaults (470x330x300 mm, 404x263x271 mm interior, FKT short-side core + partition trough reservoir)
    "proto_work_split": 30,
    "proto_fan_speed": 65,
    "proto_n_wet": 10,
    "proto_ml_auto": True,
    "proto_ml_eco_fan": True,
    "proto_pump_on_min": 2,
    "proto_manual_drip_ml_hr": 44.0,
    # Commercial 480 L bin simulation defaults (1,200x800x680 mm, short-wall scaled M-core)
    "comm_n_fans": 4,
    "comm_fan_model": "12025 12V Axial (120×120×25 mm)",
    "comm_fan_speed": 80,
    "comm_insul_type": "Polyurethane (PU) Foam",
    "comm_wall_insul_mm": 35,
    "comm_lid_insul_mm": 35,
    "comm_work_split": 30,
    "comm_n_wet": 16,
    "comm_pad_w": 660,
    "comm_pad_l": 480,
    "comm_gap_mm": 3.0,
    "comm_underplate_h": 45,
    "comm_scrubber": True,
    # Shared ROI & OPEX defaults (Net BOM CAPEX excl. tools + 3-item consumables OPEX)
    "custom_crop_presets": {},
    "roi_preset": "Banana",
    "roi_capex": 640.56,
    "roi_p_normal": 5.00,
    "roi_batch_kg": 7.5,
    "roi_batches_mo": 8,
    "roi_spoil_amb": 30,
    "roi_spoil_cool": 8,
    "roi_distress_bonus": 1.00,
    "roi_kmno4_cost": 0.00,
    "roi_kmno4_life": 3,
    "roi_cellulose_cost": 20.71,
    "roi_cellulose_life_mo": 6,
    "roi_coir_cost": 23.92,
    "roi_coir_life_mo": 18,
    "roi_battery_cost": 45.00,
    "roi_battery_life_mo": 6,
    "roi_sync_boxes": True,
    "roi_num_boxes": 1,
}
for _k, _v in DEFAULT_STATE.items():
    st.session_state.setdefault(_k, _v.copy() if isinstance(_v, dict) else _v)

# Restore saved Auto-refresh preference from URL query params (persists across browser refreshes)
if "_ar_restored" not in st.session_state:
    if "ar" in st.query_params:
        st.session_state.live_auto_refresh = str(st.query_params.get("ar", "0")) == "1"
    if str(st.query_params.get("iv", "")) in ("3s", "15s", "30s"):
        st.session_state.live_refresh_interval = str(st.query_params.get("iv"))
    st.session_state._ar_restored = True


def _save_live_refresh_prefs() -> None:
    st.query_params["ar"] = "1" if bool(st.session_state.get("live_auto_refresh", False)) else "0"
    st.query_params["iv"] = str(st.session_state.get("live_refresh_interval", "30s"))

# Keep widget state alive while those widgets are not rendered (e.g. when switching modes)
for _k in (
    "farmer_crate_idx", "farmer_grade_filter", "farmer_intake_mode", "farmer_thermal_offset",
    "farmer_fan_override", "farmer_pump_override", "farmer_pump_last_pulse_sec", "farmer_pump_last_pulse_at",
    "farmer_water_refilled_at", "farmer_scrubber_replaced_at", "farmer_battery_replaced_at",
    "farmer_grade_preview_on", "farmer_grade_preview_rem_h",
    "farmer_page_mode", "farmer_sales", "farmer_empty_crates", "farmer_sold_batches",
    "farmer_demo_sales", "farmer_demo_empty_crates",
    "farmer_custom_fruit", "farmer_custom_weight", "farmer_added_crates",
    "show_legacy_seeded", "live_auto_refresh", "live_refresh_interval",
    "data_source", "sel_batch", "sel_step", "ambient_ref", "ambient_rh", "vtot_ls", "work_split_pct", "scrubber_on",
    "proto_work_split", "proto_fan_speed", "proto_n_wet",
    "proto_ml_auto", "proto_ml_eco_fan", "proto_pump_on_min", "proto_manual_drip_ml_hr",
    "comm_n_fans", "comm_fan_model", "comm_fan_speed", "comm_insul_type", "comm_wall_insul_mm",
    "comm_lid_insul_mm", "comm_work_split", "comm_n_wet", "comm_pad_w", "comm_pad_l", "comm_gap_mm",
    "comm_underplate_h", "comm_scrubber",
    "custom_crop_presets", "roi_preset", "roi_capex", "roi_p_normal", "roi_batch_kg", "roi_batches_mo",
    "roi_spoil_amb", "roi_spoil_cool", "roi_distress_bonus",
    "roi_kmno4_cost", "roi_kmno4_life", "roi_cellulose_cost", "roi_cellulose_life_mo",
    "roi_coir_cost", "roi_coir_life_mo",
    "roi_battery_cost", "roi_battery_life_mo",
    "roi_sync_boxes", "roi_num_boxes",
):
    if _k in st.session_state:
        st.session_state[_k] = st.session_state[_k]

st.session_state.heatwave = abs(float(st.session_state.ambient_ref) - HEATWAVE_TEMP) < 0.01

view_mode: str = st.session_state.view_mode
if view_mode == "farmer":
    st.session_state.active_nav = "overview"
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

BANANA_KEY = "Banana"
CROP_PRESETS = {
    BANANA_KEY: {
        "price_rm_kg": 5.00,
        "fama_range": "RM 4.00–5.50/kg (fresh farm-gate / retail)",
        "batch_kg": 7.5,
        "batches_per_month": 8,
        "spoilage_ambient": 30,
        "spoilage_agrocool": 8,
        "distress_bonus": 1.00,
    },
}


def get_all_crop_presets() -> dict[str, dict]:
    """Return built-in Banana preset merged with any user-added custom crop presets."""
    merged = dict(CROP_PRESETS)
    custom = st.session_state.get("custom_crop_presets", {})
    if isinstance(custom, dict):
        merged.update(custom)
    return merged


def compute_roi_metrics(
    *,
    produce_kg_per_batch: float = 7.5,
    batches_per_month: int = 8,
    spoil_no_cool: float = 0.30,
    spoil_cool: float = 0.08,
    p_normal: float = 5.00,
    distress_bonus: float = 1.00,
    capex: float = 640.56,
    kmno4_cost: float = 0.00,
    kmno4_life_batches: int = 3,
    cellulose_cost: float = 20.71,
    cellulose_life_months: int = 6,
    coir_cost: float = 23.92,
    coir_life_months: int = 18,
    battery_cost: float = 45.00,
    battery_life_months: int = 6,
    n_units: int = 1,
    grade: str = "A",
) -> dict:
    """Single source of truth for non-double-counted Normal-Price ROI & 4-item OPEX metrics (supports multi-box fleet scaling)."""
    q_batch = max(0.0, float(produce_kg_per_batch))
    n_mo = max(1, int(batches_per_month))
    n_u = max(1, int(n_units))
    q_mo = q_batch * n_mo

    s0 = min(1.0, max(0.0, float(spoil_no_cool)))
    s1 = min(1.0, max(0.0, float(spoil_cool)))
    p_norm = max(0.0, float(p_normal))
    b_val = min(max(0.0, float(distress_bonus)), p_norm)
    p_dist = max(0.0, p_norm - b_val)
    cap = max(0.0, float(capex))

    k_cost = max(0.0, float(kmno4_cost))
    k_life = max(1, int(kmno4_life_batches))
    cel_cost = max(0.0, float(cellulose_cost))
    cel_life_mo = max(1, int(cellulose_life_months))
    c_cost = max(0.0, float(coir_cost))
    c_life_mo = max(1, int(coir_life_months))
    bat_cost = max(0.0, float(battery_cost))
    bat_life_mo = max(1, int(battery_life_months))

    kmno4_mo = (k_cost / k_life) * n_mo
    cellulose_mo = cel_cost / cel_life_mo
    coir_mo = c_cost / c_life_mo
    battery_mo = bat_cost / bat_life_mo
    opex_mo = kmno4_mo + cellulose_mo + coir_mo + battery_mo
    opex_yr = opex_mo * 12.0
    opex_per_batch = opex_mo / n_mo

    # Per-batch (Farmer Mode) with consistent Grade A-D adjustment
    if grade in ("A", "B"):
        s1_batch = s1
        p_batch_achieved = p_norm
        b_batch_eff = b_val
        grade_note = "Fresh holdable quality — earns full normal market price (P_normal)."
    elif grade == "C":
        s1_batch = s1
        p_batch_achieved = p_dist
        b_batch_eff = 0.0
        grade_note = "Grade C (sell today) — freshness hold bonus B is forfeited (sells at P_distress), but spoilage reduction still protects kg."
    else:
        s1_batch = max(s1, s0 * 0.75)
        p_batch_achieved = p_dist
        b_batch_eff = 0.0
        grade_note = "Grade D (urgent spoilage risk) — freshness hold bonus forfeited and effective spoilage rises toward open-crate baseline."

    saved_kg_batch = q_batch * (s0 - s1_batch)
    baseline_sellable_kg_batch = q_batch * (1.0 - s0)
    agrocool_sellable_kg_batch = q_batch * (1.0 - s1_batch)
    open_crate_rev_batch = baseline_sellable_kg_batch * p_dist
    est_crate_value_batch = agrocool_sellable_kg_batch * p_batch_achieved
    gross_benefit_batch = (saved_kg_batch * p_batch_achieved) + (baseline_sellable_kg_batch * b_batch_eff)
    net_protected_gain_batch = gross_benefit_batch - opex_per_batch

    # Monthly & 12-Month (Management Mode steady-state AgroCool operation, scaled by n_units boxes)
    saved_kg_mo = q_mo * (s0 - s1) * n_u
    saved_kg_yr = saved_kg_mo * 12.0
    baseline_sellable_kg_mo = q_mo * (1.0 - s0) * n_u
    agrocool_sellable_kg_mo = q_mo * (1.0 - s1) * n_u
    open_crate_rev_mo = baseline_sellable_kg_mo * p_dist
    agrocool_rev_mo = agrocool_sellable_kg_mo * p_norm
    gross_benefit_mo = ((saved_kg_mo * p_norm) + (baseline_sellable_kg_mo * b_val))
    total_capex = cap * n_u
    total_opex_mo = opex_mo * n_u
    total_opex_yr = opex_yr * n_u
    net_benefit_mo = gross_benefit_mo - total_opex_mo
    annual_net_benefit = net_benefit_mo * 12.0
    net_profit_1yr = annual_net_benefit - total_capex
    roi_1yr_pct = (net_profit_1yr / total_capex) * 100.0 if total_capex > 0 else 0.0
    payback_months = (total_capex / net_benefit_mo) if net_benefit_mo > 0 else None

    return {
        "n_units": n_u,
        "unit_capex": cap,
        "q_batch": q_batch,
        "n_mo": n_mo,
        "q_mo": q_mo * n_u,
        "s0": s0,
        "s1": s1,
        "s1_batch": s1_batch,
        "p_normal": p_norm,
        "distress_bonus": b_val,
        "p_distress": p_dist,
        "p_batch_achieved": p_batch_achieved,
        "b_batch_eff": b_batch_eff,
        "grade": grade,
        "grade_note": grade_note,
        "capex": total_capex,
        "kmno4_cost": k_cost,
        "kmno4_life": k_life,
        "cellulose_cost": cel_cost,
        "cellulose_life_mo": cel_life_mo,
        "coir_cost": c_cost,
        "coir_life_mo": c_life_mo,
        "battery_cost": bat_cost,
        "battery_life_mo": bat_life_mo,
        "kmno4_mo": kmno4_mo * n_u,
        "cellulose_mo": cellulose_mo * n_u,
        "coir_mo": coir_mo * n_u,
        "battery_mo": battery_mo * n_u,
        "opex_per_batch": opex_per_batch,
        "opex_mo": total_opex_mo,
        "opex_yr": total_opex_yr,
        # Farmer per-batch
        "saved_kg_batch": saved_kg_batch,
        "baseline_sellable_kg_batch": baseline_sellable_kg_batch,
        "agrocool_sellable_kg_batch": agrocool_sellable_kg_batch,
        "open_crate_rev_batch": open_crate_rev_batch,
        "est_crate_value_batch": est_crate_value_batch,
        "gross_benefit_batch": gross_benefit_batch,
        "net_protected_gain_batch": net_protected_gain_batch,
        # Management monthly / annual
        "saved_kg_mo": saved_kg_mo,
        "saved_kg_yr": saved_kg_yr,
        "baseline_sellable_kg_mo": baseline_sellable_kg_mo,
        "agrocool_sellable_kg_mo": agrocool_sellable_kg_mo,
        "open_crate_rev_mo": open_crate_rev_mo,
        "agrocool_rev_mo": agrocool_rev_mo,
        "gross_benefit_mo": gross_benefit_mo,
        "net_benefit_mo": net_benefit_mo,
        "annual_net_benefit": annual_net_benefit,
        "net_profit_1yr": net_profit_1yr,
        "roi_1yr_pct": roi_1yr_pct,
        "payback_months": payback_months,
    }


@st.dialog("Per-Batch Value & Protected Gain Formula", width="large")
def show_farmer_roi_dialog(m: dict, crate_label: str, crop_label: str) -> None:
    st.caption(f"Live breakdown for **{crate_label} · {crop_label}** (`{m['q_batch']:.1f} kg`, **Grade {m['grade']}**) — {m['grade_note']}")

    st.markdown("#### 1. Symbolic Formulas")
    st.latex(r"\text{Est. Crate Value} = Q_{\text{batch}}(1 - s_1) \times P_{\text{achieved}}")
    st.latex(r"\text{Gross Gain}_{\text{batch}} = \left(Q_{\text{saved}} \times P_{\text{achieved}}\right) + \left(Q_{\text{base}} \times B_{\text{eff}}\right)")
    st.latex(r"\text{OPEX}_{\text{mo}} = \frac{\text{Cellulose}}{\text{Life}_{\text{mo}}} + \frac{\text{Coir}}{\text{Life}_{\text{mo}}} + \frac{\text{Battery}}{\text{Life}_{\text{mo}}}, \qquad \text{OPEX}_{\text{batch}} = \frac{\text{OPEX}_{\text{mo}}}{N_{\text{mo}}}")
    st.latex(r"\text{Net Protected Gain}_{\text{batch}} = \text{Gross Gain}_{\text{batch}} - \text{OPEX}_{\text{batch}}")
    st.info("Hardware CAPEX is excluded from per-batch farmer earnings because the AgroCool crate is a reusable multi-year asset — full CAPEX payback & 1-year ROI are tracked in **Management Mode → ROI & Climate**.")

    st.markdown("#### 2. Live-Substituted Calculation")
    st.markdown(
        f"- **Est. Crate Value:** `{m['agrocool_sellable_kg_batch']:.2f} kg × RM {m['p_batch_achieved']:.2f} =` **RM {m['est_crate_value_batch']:.2f}**\n"
        f"- **Open-Crate Baseline Revenue:** `{m['baseline_sellable_kg_batch']:.2f} kg × RM {m['p_distress']:.2f} =` **RM {m['open_crate_rev_batch']:.2f}**\n"
        f"- **Gross Gain (Per Batch):** `({m['saved_kg_batch']:.2f} kg × RM {m['p_batch_achieved']:.2f}) + ({m['baseline_sellable_kg_batch']:.2f} kg × RM {m['b_batch_eff']:.2f}) = RM {m['saved_kg_batch'] * m['p_batch_achieved']:.2f} + RM {m['baseline_sellable_kg_batch'] * m['b_batch_eff']:.2f} =` **RM {m['gross_benefit_batch']:.2f}**\n"
        f"- **Monthly OPEX (3 Maintenance Items):** `Cellulose Pad RM {m['cellulose_mo']:.2f} + Coconut Coir RM {m['coir_mo']:.2f} + Battery RM {m['battery_mo']:.2f} =` **RM {m['opex_mo']:.2f}/mo** → `÷ {m['n_mo']} batches =` **RM {m['opex_per_batch']:.2f}/batch**\n"
        f"- **Net Protected Gain:** `RM {m['gross_benefit_batch']:.2f} − RM {m['opex_per_batch']:.2f} =` **RM {m['net_protected_gain_batch']:.2f} / batch**"
    )

    st.success(
        f"**Zero Double-Counting Cross-Check:**  \n"
        f"`AgroCool Crate Value − Open-Crate Revenue = RM {m['est_crate_value_batch']:.2f} − RM {m['open_crate_rev_batch']:.2f} = RM {m['est_crate_value_batch'] - m['open_crate_rev_batch']:.2f}` "
        f"(matches Gross Gain `RM {m['gross_benefit_batch']:.2f}` exactly)."
    )

    st.markdown("#### 3. Variable Glossary")
    st.markdown(
        f"| Symbol | Meaning | Current Value |\n"
        f"| :--- | :--- | :--- |\n"
        f"| $Q_{{\\text{{batch}}}}$ | Produce weight in crate | `{m['q_batch']:.1f} kg` |\n"
        f"| $s_0,\\ s_1$ | Spoilage rate (no cooling vs. AgroCool) | `{m['s0']*100:.0f}%` / `{m['s1_batch']*100:.0f}%` |\n"
        f"| $P_{{\\text{{normal}}}}$ | Fresh market selling price | `RM {m['p_normal']:.2f}/kg` |\n"
        f"| $B$ | Distress-sale discount avoided | `RM {m['distress_bonus']:.2f}/kg` (eff. `RM {m['b_batch_eff']:.2f}`) |\n"
        f"| $P_{{\\text{{distress}}}}$ | Baseline distressed price ($P_{{\\text{{normal}}}} - B$) | `RM {m['p_distress']:.2f}/kg` |\n"
        f"| OPEX (3 items) | Cellulose (`RM {m['cellulose_mo']:.2f}`) + Coir (`RM {m['coir_mo']:.2f}`) + Battery (`RM {m['battery_mo']:.2f}`) | `RM {m['opex_mo']:.2f}/mo` (`RM {m['opex_per_batch']:.2f}/batch`) |\n"
        f"| Solar Power | Off-grid 12W solar lid electricity cost | `RM 0.00` |"
    )
    st.caption("Note: Water consumption cost (< RM 0.10/mo) is negligible. Default spoilage rates can be replaced directly with measured bench-trial values in Management Mode.")


@st.dialog("Management ROI & Maintenance Formula", width="large")
def show_mgmt_roi_dialog(m: dict, focus_label: str) -> None:
    st.caption(f"Opened from **{focus_label}** · Monthly throughput `{m['q_mo']:.1f} kg/mo` (`{m['q_batch']:.1f} kg × {m['n_mo']} batches`)")

    st.markdown("#### 1. Symbolic Formulas (Normal-Price Non-Double-Counted Form)")
    st.latex(r"\text{Gross Benefit}_{\text{mo}} = \left(Q_{\text{saved,mo}} \times P_{\text{normal}}\right) + \left(Q_{\text{base,mo}} \times B\right)")
    st.latex(r"\text{OPEX}_{\text{mo}} = \underbrace{\frac{\text{Cellulose}}{\text{Life}_{\text{mo}}}}_{\text{Wicking Pad}} + \underbrace{\frac{\text{Coir}}{\text{Life}_{\text{mo}}}}_{\text{Insulation Pad}} + \underbrace{\frac{\text{Battery}}{\text{Life}_{\text{mo}}}}_{\text{Battery Pack}}")
    st.latex(r"\text{Net Benefit}_{\text{mo}} = \text{Gross Benefit}_{\text{mo}} - \text{OPEX}_{\text{mo}}")
    st.latex(r"\text{1-Yr Net Profit} = (\text{Net Benefit}_{\text{mo}} \times 12) - \text{CAPEX}")
    st.latex(r"\text{1-Yr ROI (\%)} = \frac{\text{1-Yr Net Profit}}{\text{CAPEX}} \times 100\%, \qquad \text{Payback (mo)} = \frac{\text{CAPEX}}{\text{Net Benefit}_{\text{mo}}}")

    st.markdown("#### 2. Live-Substituted Calculation")
    payback_str = f"**{m['payback_months']:.1f} months**" if m["payback_months"] is not None else "**N/A (No payback)**"
    st.markdown(
        f"- **Gross Benefit / mo:** `({m['saved_kg_mo']:.2f} kg × RM {m['p_normal']:.2f}) + ({m['baseline_sellable_kg_mo']:.2f} kg × RM {m['distress_bonus']:.2f}) = RM {m['saved_kg_mo'] * m['p_normal']:.2f} + RM {m['baseline_sellable_kg_mo'] * m['distress_bonus']:.2f} =` **RM {m['gross_benefit_mo']:.2f}/mo**\n"
        f"- **Maintenance OPEX / mo (3 Consumables):**\n"
        f"  - `Cellulose Wicking Pad:` `RM {m['cellulose_cost']:.2f} / {m['cellulose_life_mo']} mo = RM {m['cellulose_mo']:.2f}/mo`\n"
        f"  - `Coconut Coir Pad:` `RM {m['coir_cost']:.2f} / {m['coir_life_mo']} mths = RM {m['coir_mo']:.2f}/mo`\n"
        f"  - `Battery Replacement:` `RM {m['battery_cost']:.2f} / {m['battery_life_mo']} mths = RM {m['battery_mo']:.2f}/mo`\n"
        f"  - **Total OPEX:** `RM {m['cellulose_mo']:.2f} + RM {m['coir_mo']:.2f} + RM {m['battery_mo']:.2f} =` **RM {m['opex_mo']:.2f}/mo** (`RM {m['opex_yr']:.2f}/yr` · `RM {m['opex_per_batch']:.2f}/batch`)\n"
        f"- **Net Monthly Benefit:** `RM {m['gross_benefit_mo']:.2f} − RM {m['opex_mo']:.2f} =` **RM {m['net_benefit_mo']:.2f}/mo** (`RM {m['annual_net_benefit']:,.2f}/yr`)\n"
        f"- **1-Yr Net Profit:** `RM {m['annual_net_benefit']:,.2f} − RM {m['capex']:.2f} (CAPEX) =` **RM {m['net_profit_1yr']:.2f}**\n"
        f"- **1-Yr ROI:** `(RM {m['net_profit_1yr']:.2f} / RM {m['capex']:.2f}) × 100% =` **{m['roi_1yr_pct']:.1f}%**\n"
        f"- **Payback Period:** `RM {m['capex']:.2f} / RM {m['net_benefit_mo']:.2f} =` {payback_str}"
    )

    st.success(
        f"**Zero Double-Counting Cross-Check:**  \n"
        f"`AgroCool Revenue − Open-Crate Revenue = RM {m['agrocool_rev_mo']:.2f} − RM {m['open_crate_rev_mo']:.2f} = RM {m['agrocool_rev_mo'] - m['open_crate_rev_mo']:.2f}/mo` "
        f"(matches Gross Benefit `RM {m['gross_benefit_mo']:.2f}/mo` exactly)."
    )

    st.markdown("#### 3. Variable Glossary")
    st.markdown(
        f"| Symbol | Meaning | Current Value |\n"
        f"| :--- | :--- | :--- |\n"
        f"| $Q_{{\\text{{mo}}}}$ | Monthly produce throughput | `{m['q_mo']:.1f} kg/mo` (`{m['q_batch']:.1f} kg × {m['n_mo']}`) |\n"
        f"| $s_0,\\ s_1$ | Spoilage rate (no cooling vs. AgroCool) | `{m['s0']*100:.0f}%` / `{m['s1']*100:.0f}%` |\n"
        f"| $P_{{\\text{{normal}}}}$ | Fresh market selling price | `RM {m['p_normal']:.2f}/kg` |\n"
        f"| $B$ | Distress-sale discount avoided | `RM {m['distress_bonus']:.2f}/kg` |\n"
        f"| $P_{{\\text{{distress}}}}$ | Baseline distressed price ($P_{{\\text{{normal}}}} - B$) | `RM {m['p_distress']:.2f}/kg` |\n"
        f"| CAPEX | Net BOM build cost (excl. reusable tools) | `RM {m['capex']:.2f}` |\n"
        f"| Cellulose Pad | Wicking pad (`RM {m['cellulose_cost']:.2f}` / `{m['cellulose_life_mo']}` mo) | `RM {m['cellulose_mo']:.2f}/mo` |\n"
        f"| Coconut Coir | Insulation pad (`RM {m['coir_cost']:.2f}` / `{m['coir_life_mo']}` mths) | `RM {m['coir_mo']:.2f}/mo` |\n"
        f"| Battery | Solar battery pack (`RM {m['battery_cost']:.2f}` / `{m['battery_life_mo']}` mths) | `RM {m['battery_mo']:.2f}/mo` |\n"
        f"| Solar Power | Off-grid 12W solar lid electricity cost | `RM 0.00` |"
    )
    st.caption("Note: Evaporative water cost (< RM 0.10/mo) is negligible. Default spoilage rates can be replaced directly with measured bench-trial values.")

OPEN_CRATE_RH = 62.0  # typical outdoor afternoon humidity used for the open-crate baseline
DATA_DIR = Path(__file__).parent / "data"

# Calibration constants for data-driven Water & Scrubber estimates
# (replace with measured post-trial Google Sheets values once field trials complete)
DEFAULT_WATER_DAYS_PER_FILL = 3.5       # placeholder until Total_Water_Used_L trial data is collected
DEFAULT_SCRUBBER_DAYS_PER_PACK = 14.0   # placeholder until Scrubber_Depletion_pct trial data is collected
SCRUBBER_DISPLAY_LABEL = "Active fan ethylene gas-purge"


def compute_consumable_estimates(
    ctx: dict,
    water_refilled_at: str | None = None,
    scrubber_replaced_at: str | None = None,
) -> tuple[int, float, int, float]:
    """Compute remaining % and estimated days left for water tank and ethylene scrubber."""
    batch_elapsed_days = (ctx["thermal"] / max(ctx["temp"], 1.0)) / 24.0
    now = datetime.now()

    if water_refilled_at:
        try:
            w_elapsed = max(0.0, (now - datetime.fromisoformat(water_refilled_at)).total_seconds() / 86400.0)
        except ValueError:
            w_elapsed = 0.0
    else:
        w_elapsed = batch_elapsed_days

    if scrubber_replaced_at:
        try:
            s_elapsed = max(0.0, (now - datetime.fromisoformat(scrubber_replaced_at)).total_seconds() / 86400.0)
        except ValueError:
            s_elapsed = 0.0
    else:
        s_elapsed = batch_elapsed_days

    w_days_left = max(0.0, DEFAULT_WATER_DAYS_PER_FILL - w_elapsed)
    s_days_left = max(0.0, DEFAULT_SCRUBBER_DAYS_PER_PACK - s_elapsed)
    w_pct = int(round(min(100.0, max(0.0, (w_days_left / max(DEFAULT_WATER_DAYS_PER_FILL, 0.1)) * 100.0))))
    s_pct = int(round(min(100.0, max(0.0, (s_days_left / max(DEFAULT_SCRUBBER_DAYS_PER_PACK, 0.1)) * 100.0))))
    return w_pct, w_days_left, s_pct, s_days_left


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
            "select": "*",
            "order": "created_at.asc",
            "limit": str(SUPABASE_ROW_LIMIT),
        },
        headers={"apikey": key},
        timeout=6,
    )
    resp.raise_for_status()
    rows = resp.json()
    if not rows:
        return pd.DataFrame(columns=["BatchID", *FEATURE_COLUMNS, "Remaining_Hours", "Created_At", "Crate_ID"])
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
        if col in raw.columns:
            raw[col] = pd.to_numeric(raw[col], errors="coerce")
        else:
            raw[col] = np.nan
    return raw.dropna(subset=["BatchID"] + FEATURE_COLUMNS).reset_index(drop=True)


def fetch_supabase_marker(url: str, key: str, *, include_legacy: bool = False) -> tuple[str, int]:
    """Lightweight 1-row PostgREST marker query used by smart auto-refresh to avoid blind reruns."""
    params = {
        "select": "id,created_at,batch_id",
        "order": "created_at.desc,id.desc",
        "limit": "1",
    }
    if not include_legacy:
        legacy_csv = ",".join(sorted(LEGACY_SEEDED_BATCH_IDS))
        params["batch_id"] = f"not.in.({legacy_csv})"
    resp = requests.get(
        f"{url}/rest/v1/readings",
        params=params,
        headers={"apikey": key, "Prefer": "count=exact"},
        timeout=4,
    )
    resp.raise_for_status()
    rows = resp.json()
    total_cnt = 0
    content_range = resp.headers.get("content-range", "")
    if "/" in content_range:
        tail = content_range.split("/")[-1].strip()
        if tail.isdigit():
            total_cnt = int(tail)
    if not rows:
        return ("empty", total_cnt)
    top = rows[0]
    return (f"{top.get('id', '')}|{top.get('created_at', '')}|{top.get('batch_id', '')}", total_cnt)


def build_local_preview_dataset() -> pd.DataFrame:
    """In-memory local placeholder dataset (1 Cooled + 1 Ambient Control) used only when Supabase has 0 real trial rows."""
    now = datetime.now()
    rows: list[dict] = []
    # B01_AgroCool (crate-01, Cooled Pisang Berangan): starts Grade A (~90 h), cools steadily ~23–25 °C / 85–88% RH
    cooled_pts = [
        (0.0, 24.8, 85.2, 130.0, 0.0, 90.0),
        (3.0, 24.3, 85.8, 136.0, 73.5, 87.5),
        (6.0, 23.9, 86.4, 142.0, 146.0, 85.0),
        (9.0, 23.6, 86.9, 148.0, 217.0, 82.5),
        (12.0, 23.5, 87.2, 154.0, 287.5, 80.0),
        (15.0, 23.7, 87.5, 160.0, 358.5, 77.5),
        (18.0, 23.6, 87.7, 166.0, 429.5, 75.0),
        (21.0, 23.4, 87.9, 172.0, 500.0, 72.5),
        (24.0, 23.5, 88.0, 178.0, 570.5, 70.0),
        (27.0, 23.6, 87.8, 184.0, 641.0, 67.5),
        (30.0, 23.5, 87.6, 190.0, 711.5, 65.0),
        (33.0, 23.4, 87.4, 196.0, 782.0, 62.5),
    ]
    for hrs, t_c, rh, gas, th, rem in cooled_pts:
        ts = (now - timedelta(hours=33.0 - hrs)).isoformat(timespec="seconds")
        rows.append({
            "BatchID": "B01_AgroCool",
            "Crate_ID": "crate-01",
            "Temp": t_c,
            "RH": rh,
            "Gas": gas,
            "Thermal_Hours": th,
            "Remaining_Hours": rem,
            "Created_At": ts,
            "solar_charging": None,
            "battery_pct": None,
            "battery_v": None,
        })
    # B02_Ambient (crate-02, Uncooled Ambient Control): warmer ~31–33 °C / 65–70% RH, declines faster from ~42 h -> Grade D
    ambient_pts = [
        (0.0, 31.2, 69.5, 165.0, 0.0, 42.0),
        (3.0, 31.6, 68.8, 192.0, 94.0, 38.0),
        (6.0, 32.1, 67.9, 222.0, 190.0, 34.0),
        (9.0, 32.6, 66.8, 254.0, 287.5, 30.0),
        (12.0, 32.9, 65.9, 288.0, 386.0, 26.0),
        (15.0, 33.0, 65.2, 322.0, 485.0, 22.0),
        (18.0, 32.7, 66.0, 358.0, 583.5, 18.0),
        (21.0, 32.3, 66.8, 394.0, 681.0, 14.5),
        (24.0, 32.5, 66.2, 430.0, 778.5, 11.0),
        (27.0, 32.8, 65.6, 466.0, 876.5, 8.0),
        (30.0, 33.0, 65.1, 502.0, 975.5, 5.5),
        (33.0, 32.6, 65.8, 536.0, 1074.0, 3.5),
    ]
    for hrs, t_c, rh, gas, th, rem in ambient_pts:
        ts = (now - timedelta(hours=33.0 - hrs)).isoformat(timespec="seconds")
        rows.append({
            "BatchID": "B02_Ambient",
            "Crate_ID": "crate-02",
            "Temp": t_c,
            "RH": rh,
            "Gas": gas,
            "Thermal_Hours": th,
            "Remaining_Hours": rem,
            "Created_At": ts,
            "solar_charging": None,
            "battery_pct": None,
            "battery_v": None,
        })
    return pd.DataFrame(rows)


@st.cache_data
def load_repo_dataset(file_path_str: str) -> pd.DataFrame:
    return load_dataset(Path(file_path_str))


_ESP32_WEIGHTS_HEADER = Path(__file__).parent / "firmware" / "ml_export" / "model_weights.h"
_ESP32_FALLBACK_WEIGHTS: dict[str, float] = {
    "bias": 110.448645,
    "w_temp": -3.170107,
    "w_rh": 0.633933,
    "w_gas": -0.016773,
    "w_thermal": -0.034138,
}


@st.cache_data
def load_esp32_firmware_weights() -> dict:
    """Parse SHELF_* Ridge weights directly from firmware/ml_export/model_weights.h (read-only single source of truth)."""
    parsed = dict(_ESP32_FALLBACK_WEIGHTS)
    header_loaded = False
    if _ESP32_WEIGHTS_HEADER.exists():
        try:
            text = _ESP32_WEIGHTS_HEADER.read_text(encoding="utf-8")
            key_map = {
                "SHELF_BIAS": "bias",
                "SHELF_W_TEMP": "w_temp",
                "SHELF_W_RH": "w_rh",
                "SHELF_W_GAS": "w_gas",
                "SHELF_W_THERMAL": "w_thermal",
            }
            found = 0
            for c_name, py_key in key_map.items():
                m = re.search(rf"static\s+constexpr\s+float\s+{c_name}\s*=\s*([-+0-9.eE]+)f?\s*;", text)
                if m:
                    parsed[py_key] = float(m.group(1))
                    found += 1
            header_loaded = found == len(key_map)
        except Exception:  # noqa: BLE001
            header_loaded = False
    return {
        **parsed,
        "header_loaded": header_loaded,
        "header_path": "firmware/ml_export/model_weights.h",
    }


def fit_ridge_weights(df: pd.DataFrame) -> dict:
    """Return synced ESP32 firmware weights for preview/small trials (<4 real batches);
    calibrate via GroupShuffleSplit Ridge only when >=4 real non-legacy trial batches exist."""
    fw = load_esp32_firmware_weights()
    default_x_mean = {"Temp": 25.0, "RH": 85.0, "Gas": 200.0, "Thermal_Hours": 250.0}

    if df.empty or "BatchID" not in df.columns:
        return {
            "bias": fw["bias"],
            "w_temp": fw["w_temp"],
            "w_rh": fw["w_rh"],
            "w_gas": fw["w_gas"],
            "w_thermal": fw["w_thermal"],
            "x_mean": default_x_mean,
            "mae": None,
            "r2": None,
            "validation_mode": "esp32_firmware_baseline",
            "weight_source": "esp32_firmware",
            "n_batches": 0,
        }

    labeled = df.dropna(subset=FEATURE_COLUMNS + ["Remaining_Hours"]).reset_index(drop=True)
    x_mean = (
        {
            "Temp": float(labeled["Temp"].mean()),
            "RH": float(labeled["RH"].mean()),
            "Gas": float(labeled["Gas"].mean()),
            "Thermal_Hours": float(labeled["Thermal_Hours"].mean()),
        }
        if not labeled.empty else default_x_mean
    )

    is_preview = bool(st.session_state.get("_is_preview_data", False))
    real_batches = 0 if is_preview else int(labeled["BatchID"].nunique())

    if is_preview or real_batches < 4 or len(labeled) < 8:
        return {
            "bias": fw["bias"],
            "w_temp": fw["w_temp"],
            "w_rh": fw["w_rh"],
            "w_gas": fw["w_gas"],
            "w_thermal": fw["w_thermal"],
            "x_mean": x_mean,
            "mae": None,
            "r2": None,
            "validation_mode": "esp32_firmware_baseline",
            "weight_source": "esp32_firmware",
            "n_batches": real_batches,
        }

    X = labeled[FEATURE_COLUMNS]
    y = labeled["Remaining_Hours"]
    gss = GroupShuffleSplit(n_splits=1, test_size=0.2, random_state=42)
    train_idx, test_idx = next(gss.split(X, y, groups=labeled["BatchID"]))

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
        "x_mean": x_mean,
        "mae": float(mean_absolute_error(y.iloc[test_idx], preds)),
        "r2": float(r2_score(y.iloc[test_idx], preds)),
        "validation_mode": "cross_batch",
        "weight_source": "live_calibrated",
        "n_batches": real_batches,
    }


def predict_hours(w: dict, temp: float, rh: float, gas: float, thermal: float) -> float:
    """Exact parity with AgroCoolML::predictRemainingHours() in firmware/ml_export/agrocool_ml_module.h."""
    vals = (float(temp), float(rh), float(gas), float(thermal))
    if not all(math.isfinite(v) for v in vals):
        return 0.0
    raw = w["bias"] + w["w_temp"] * vals[0] + w["w_rh"] * vals[1] + w["w_gas"] * vals[2] + w["w_thermal"] * vals[3]
    return raw if raw > 0.0 else 0.0


def classify_grade(rem_hours: float) -> str:
    if rem_hours >= 48.0:
        return "A"
    if rem_hours >= 24.0:
        return "B"
    if rem_hours >= 8.0:
        return "C"
    return "D"


def get_active_dataset(uploaded_file=None) -> tuple[pd.DataFrame, str]:
    src = st.session_state.get("data_source", SRC_LIVE)
    if src not in DATA_SOURCES:
        src = SRC_LIVE
        st.session_state.data_source = SRC_LIVE
    show_legacy = bool(st.session_state.get("show_legacy_seeded", False))
    st.session_state._is_preview_data = False
    st.session_state._sb_row_cap_hit = False

    if src == SRC_LIVE:
        sb_url, sb_key = _get_supabase_config()
        try:
            raw_df = fetch_supabase_readings(sb_url, sb_key)
            st.session_state._sb_online = True
            st.session_state._sb_error = ""
            st.session_state._sb_row_cap_hit = len(raw_df) >= SUPABASE_ROW_LIMIT
            if not show_legacy and not raw_df.empty:
                live_df = raw_df[~raw_df["BatchID"].astype(str).isin(LEGACY_SEEDED_BATCH_IDS)].reset_index(drop=True)
            else:
                live_df = raw_df
            if not live_df.empty:
                return live_df, "Supabase (public.readings)"
            # Zero non-legacy rows yet: automatically serve local placeholder preview until ESP32 uploads begin
            st.session_state._is_preview_data = True
            return build_local_preview_dataset(), "Preview Data (Local Placeholder)"
        except Exception as exc:  # noqa: BLE001
            st.session_state._sb_online = False
            st.session_state._sb_error = str(exc)
            return pd.DataFrame(), "Supabase (offline)"

    st.session_state._sb_online = False
    st.session_state._sb_error = ""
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
        if "_up_df" in st.session_state and not st.session_state._up_df.empty:
            up_df = st.session_state._up_df
            if not show_legacy:
                up_df = up_df[~up_df["BatchID"].astype(str).isin(LEGACY_SEEDED_BATCH_IDS)].reset_index(drop=True)
            return up_df, st.session_state._up_name
        return pd.DataFrame(), "No file uploaded"
    return pd.DataFrame(), "No data loaded"


def is_control_batch(batch_id) -> bool:
    """Return True for control/ambient batches (batch_id contains 'ambient' or 'control', case-insensitive)."""
    low = str(batch_id).lower()
    return ("ambient" in low) or ("control" in low)


def is_cooled_batch(batch_id) -> bool:
    """Return True for cooled AgroCool vault batches (all non-control batches, e.g., B01_AgroCool)."""
    return not is_control_batch(batch_id)


def format_batch_label(batch_id) -> str:
    """Human-readable label for dropdowns, legends, and summary tables."""
    bid = str(batch_id)
    low = bid.lower()
    if "ambient" in low:
        return f"{bid} (Ambient Control)"
    if "control" in low:
        return f"{bid} (Control)"
    return bid


def batch_group_label(batch_id) -> str:
    low = str(batch_id).lower()
    if "ambient" in low:
        return "Ambient Control"
    if "control" in low:
        return "Control"
    return "Cooled Vault"


def summarize_batch_counts(df: pd.DataFrame) -> tuple[int, int, int]:
    """Return (n_total, n_cooled, n_control) unique batches from the active dataset."""
    if df.empty or "BatchID" not in df.columns:
        return 0, 0, 0
    uniq = list(df["BatchID"].unique())
    n_cooled = sum(1 for b in uniq if is_cooled_batch(b))
    n_control = len(uniq) - n_cooled
    return len(uniq), n_cooled, n_control


def _sort_batches(raw_batches: list) -> list:
    """Order cooled vault batches first (B01_AgroCool / LIVE* on top), then control benchmarks."""
    def _key(b):
        s = str(b)
        low = s.lower()
        is_ctrl = is_control_batch(s)
        is_primary = low.startswith("live") or "agrocool" in low
        return (1 if is_ctrl else 0, 0 if is_primary else 1, s)
    return sorted(raw_batches, key=_key)


def batch_step_controls(df: pd.DataFrame, col_batch, col_step, weights: dict | None = None) -> tuple[object, int, int]:
    if df.empty or "BatchID" not in df.columns:
        col_batch.selectbox("Crate / Batch", ["No batches available"], disabled=True, key="sel_batch_empty")
        col_step.caption("Load live data or upload a trial file to scrub readings.")
        return None, 0, 0
    batches = _sort_batches(list(df["BatchID"].unique()))
    prev_batch = st.session_state.get("_last_batch_seen")
    if st.session_state.get("sel_batch") not in batches:
        st.session_state.sel_batch = batches[0]
    batch = col_batch.selectbox(
        "Crate / Batch",
        batches,
        format_func=format_batch_label,
        key="sel_batch",
    )
    max_idx = max(0, int((df["BatchID"] == batch).sum()) - 1)
    if batch != prev_batch:
        st.session_state._last_batch_seen = batch
        st.session_state.sel_step = max_idx

    if max_idx >= 1:
        cur = int(st.session_state.get("sel_step", max_idx))
        st.session_state.sel_step = min(max(cur, 0), max_idx)
        step_idx = col_step.slider(
            "Time in storage (reading #)", 0, max_idx, key="sel_step",
            help="Each step is one logged sensor reading from this batch. Defaults to the latest reading to match Farmer Mode.",
        )
    else:
        step_idx = 0
        col_step.caption("This batch has a single reading.")
    return batch, int(step_idx), max_idx


def build_context(df: pd.DataFrame, weights: dict, batch, step_idx: int, max_idx: int, *, thermal_offset: float = 0.0) -> dict:
    batch_df = df[df["BatchID"] == batch].reset_index(drop=True)
    row = batch_df.iloc[min(step_idx, len(batch_df) - 1)]
    temp_now, rh_now = float(row["Temp"]), float(row["RH"])
    gas_now, elapsed_thermal = float(row["Gas"]), float(row["Thermal_Hours"])
    effective_thermal = elapsed_thermal + float(thermal_offset)
    pred_rem = predict_hours(weights, temp_now, rh_now, gas_now, effective_thermal)
    raw_label = row["Remaining_Hours"]
    label_hours = float(pred_rem if (pd.isna(raw_label) or thermal_offset != 0.0) else raw_label)
    progress = min(1.0, effective_thermal / 2200.0) if str(batch).upper().startswith("LIVE") else (step_idx / max(1, max_idx))
    raw_solar = row.get("solar_charging") if hasattr(row, "get") else None
    solar_charging = None if (raw_solar is None or pd.isna(raw_solar)) else bool(raw_solar)
    raw_batt = row.get("battery_pct") if hasattr(row, "get") else None
    battery_pct = None if (raw_batt is None or pd.isna(raw_batt)) else float(min(100.0, max(0.0, float(raw_batt))))
    raw_bv = row.get("battery_v") if hasattr(row, "get") else None
    battery_v = None if (raw_bv is None or pd.isna(raw_bv)) else float(raw_bv)
    return {
        "batch": batch,
        "step": step_idx,
        "temp": temp_now,
        "rh": rh_now,
        "gas": gas_now,
        "thermal": effective_thermal,
        "thermal_offset": float(thermal_offset),
        "label_hours": label_hours,
        "pred_rem": pred_rem,
        "grade": classify_grade(pred_rem),
        "water_pct": max(8, int(round((1.0 - 0.72 * progress) * 100))),
        "scrubber_pct": max(12, int(round((1.0 - 0.35 * progress) * 100))),
        "ambient": float(st.session_state.ambient_ref),
        "solar_charging": solar_charging,
        "battery_pct": battery_pct,
        "battery_v": battery_v,
    }


def estimate_vs_open_crate(
    weights: dict,
    ctx: dict,
    *,
    sim: BoxSimulationResult | None = None,
    cfg: BoxSimulationConfig | None = None,
) -> tuple[float, float, float, str]:
    """Compare cooled AgroCool performance against an identical open crate at ambient conditions."""
    amb_t = float(sim.t_amb_c if sim is not None else ctx["ambient"])
    cooled_t = float(sim.t_chamber_c if sim is not None else ctx["temp"])
    cooled_rh = float(sim.rh_chamber_pct if sim is not None else ctx["rh"])
    cooled_gas = float(sim.eff_gas_ppm if sim is not None else ctx["gas"])

    elapsed_h = ctx["thermal"] / max(ctx["temp"], 1.0)
    cooled_hours = predict_hours(weights, cooled_t, cooled_rh, cooled_gas, cooled_t * elapsed_h)
    open_hours = predict_hours(weights, amb_t, OPEN_CRATE_RH, ctx["gas"], amb_t * elapsed_h)
    gain_h = max(0.0, cooled_hours - open_hours)
    cooler = max(0.0, amb_t - cooled_t)

    # Dynamic annual food saved scaled by active ROI batch parameters & achieved cooling delta
    batch_kg = float(cfg.produce_kg if cfg is not None else st.session_state.get("roi_batch_kg", 7.5))
    batches_mo = float(st.session_state.get("roi_batches_mo", 8))
    spoil_amb = float(st.session_state.get("roi_spoil_amb", 30)) / 100.0
    spoil_cool = float(st.session_state.get("roi_spoil_cool", 8)) / 100.0
    cooling_factor = min(1.25, max(0.0, cooler / 5.5))
    saved_kg_yr = max(0.0, batch_kg * batches_mo * 12.0 * max(0.0, spoil_amb - spoil_cool) * cooling_factor)

    basis = f"Simulated AgroCool ({cooled_t:.1f} °C) vs {amb_t:.1f} °C outside (open-crate baseline)"
    return cooler, gain_h, saved_kg_yr, basis


def grade_countdown(pred_rem: float, grade: str) -> tuple[str | None, float]:
    """Hours until the predicted shelf life crosses into the next lower grade (conditions unchanged)."""
    limits = {"A": (48.0, "B"), "B": (24.0, "C"), "C": (8.0, "D")}
    if grade not in limits:
        return None, 0.0
    lim, nxt = limits[grade]
    return nxt, max(0.0, pred_rem - lim)


def next_action(ctx: dict) -> str:
    if ctx["water_pct"] < 15:
        return "Refill water tank now"
    if ctx["water_pct"] < 30:
        return "Refill water tank soon"
    if ctx["grade"] in ("C", "D"):
        return "Sell this batch first"
    return "All good · Keep lid closed"


def explain_prediction(weights: dict, df: pd.DataFrame, ctx: dict) -> tuple[float, list[tuple[str, float]]]:
    """Mean-centered Linear SHAP attribution relative to the training dataset mean."""
    feats = [
        ("Temperature", "w_temp", "Temp", ctx["temp"]),
        ("Humidity", "w_rh", "RH", ctx["rh"]),
        ("Spoilage gas", "w_gas", "Gas", ctx["gas"]),
        ("Heat exposure", "w_thermal", "Thermal_Hours", ctx["thermal"]),
    ]
    x_mean = weights.get("x_mean") or {col: float(df[col].mean()) for _, _, col, _ in feats}
    base = weights["bias"] + sum(weights[k] * float(x_mean[col]) for _, k, col, _ in feats)
    deltas = [(label, weights[k] * (val - float(x_mean[col]))) for label, k, col, val in feats]
    return base, deltas


# ============================================================================
# 3. NAVIGATION SHELL
# ============================================================================
render_action_bridge()
render_navbar(active_nav=active_nav, view_mode=view_mode, animate_now=animate_now, heatwave=bool(st.session_state.heatwave))


# ============================================================================
# 4. VIEWS
# ============================================================================
def render_3d(ctx: dict, height: int, produce_kg: float = 7.5, viewer_mode: str = "full") -> None:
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
        produce_kg=produce_kg,
        ui_mode="farmer",
        show_ambient=False,
        viewer_mode=viewer_mode,
    )


FARMER_CRATE_SPECS = [
    ("Crate 01", "Banana", 7.5, BANANA_KEY, "A", 66.0),
    ("Crate 02", "Banana", 7.5, BANANA_KEY, "B", 34.0),
    ("Crate 03", "Banana", 7.5, BANANA_KEY, "C", 15.0),
    ("Crate 04", "Banana", 7.5, BANANA_KEY, "D", 4.0),
]

FARMER_GRADE_THEMES = {
    "A": {
        "primary": "#15803D",
        "accent": "#16A34A",
        "text": "#166534",
        "tint": "#DCFCE7",
        "border": "#86EFAC",
        "card_border": "#BBF7D0",
        "bg": "#F0FDF4",
        "wash": "rgba(21, 128, 61, 0.08)",
        "led_label": "Green LED",
    },
    "B": {
        "primary": "#EAB308",
        "accent": "#CA8A04",
        "text": "#854D0E",
        "tint": "#FEF9C3",
        "border": "#FDE047",
        "card_border": "#FEF08A",
        "bg": "#FEFCE8",
        "wash": "rgba(234, 179, 8, 0.10)",
        "led_label": "Yellow LED",
    },
    "C": {
        "primary": "#EA580C",
        "accent": "#F97316",
        "text": "#9A3412",
        "tint": "#FFEDD5",
        "border": "#FDBA74",
        "card_border": "#FED7AA",
        "bg": "#FFF7ED",
        "wash": "rgba(234, 88, 12, 0.09)",
        "led_label": "Orange LED",
    },
    "D": {
        "primary": "#DC2626",
        "accent": "#EF4444",
        "text": "#991B1B",
        "tint": "#FEE2E2",
        "border": "#FCA5A5",
        "card_border": "#FECACA",
        "bg": "#FEF2F2",
        "wash": "rgba(220, 38, 38, 0.09)",
        "led_label": "Red LED",
    },
}


def _pick_farmer_crates(df: pd.DataFrame, weights: dict) -> list[dict]:
    """Build Farmer Mode crate cards strictly from cooled AgroCool vault batches (excluding controls)."""
    cooled_batches = _sort_batches([b for b in df["BatchID"].unique() if is_cooled_batch(b)])
    if not cooled_batches:
        return []

    intake_modes = st.session_state.get("farmer_intake_mode", {})
    thermal_offsets = st.session_state.get("farmer_thermal_offset", {})
    custom_fruits = st.session_state.get("farmer_custom_fruit", {})
    custom_weights = st.session_state.get("farmer_custom_weight", {})

    picked = []
    for crate_idx, batch_id in enumerate(cooled_batches):
        spec = FARMER_CRATE_SPECS[crate_idx % len(FARMER_CRATE_SPECS)]
        _, crop_short, weight_kg, preset_key, _, _ = spec
        crop_short = str(custom_fruits.get(("Real Data", crate_idx), crop_short))
        weight_kg = float(custom_weights.get(("Real Data", crate_idx), weight_kg))
        crate_id = f"Crate {crate_idx + 1:02d}"
        batch_df = df[df["BatchID"] == batch_id].reset_index(drop=True)
        max_idx = max(0, len(batch_df) - 1)

        intake_mode = intake_modes.get(crate_idx)
        offset_val = float(thermal_offsets.get(crate_idx, 0.0)) if intake_mode is not None else 0.0
        step_idx = 0 if intake_mode is not None else max_idx

        ctx = build_context(df, weights, batch_id, step_idx, max_idx, thermal_offset=offset_val)
        picked.append({
            "crate_id": crate_id,
            "crop_short": crop_short,
            "weight_kg": weight_kg,
            "preset_key": preset_key,
            "intake_mode": intake_mode,
            "thermal_offset": offset_val,
            "ctx": ctx,
        })
    return picked


def render_impact_strip(
    weights: dict,
    ctx: dict,
    *,
    sim: BoxSimulationResult | None = None,
    cfg: BoxSimulationConfig | None = None,
) -> None:
    cooler, gain_h, saved_kg, basis = estimate_vs_open_crate(weights, ctx, sim=sim, cfg=cfg)
    amb_disp = float(sim.t_amb_c if sim is not None else ctx["ambient"])
    badge = f'<span class="impact-badge">🔥 Johor heatwave · {amb_disp:.0f} °C outside</span>' if st.session_state.heatwave else ""
    cls = "awake-card" if animate_now else ""
    tiles = [
        ("🌡️ Cooler by", animated_number_span(cooler, decimals=1, suffix=" °C", animate_now=animate_now), f"vs {amb_disp:.1f} °C outside"),
        ("⏳ Extra shelf life", animated_number_span(gain_h, decimals=1, prefix="+", suffix=" h", animate_now=animate_now), "Edge-AI model · cooled vs open crate"),
        ("🍌 Food saved", animated_number_span(saved_kg, decimals=0, suffix=" kg/yr", animate_now=animate_now), f"{(cfg.produce_kg if cfg is not None else 7.5):.1f} kg/batch · scaled by cooling delta"),
    ]
    tiles_html = "".join(
        f'<div class="impact-tile accent-top {cls}" style="animation-delay:{i * 60}ms;"><div class="impact-lab">{lab}</div><div class="impact-num">{num}</div><div class="impact-sub">{sub}</div></div>'
        for i, (lab, num, sub) in enumerate(tiles)
    )
    st.markdown(
        f'<div class="impact-head"><div class="impact-title">AgroCool vs an open crate</div>{badge}</div>'
        f'<div style="font-size:0.75rem; color:var(--muted); margin:-4px 0 10px 0;">Basis: {basis}</div>'
        f'<div class="impact-grid">{tiles_html}</div>',
        unsafe_allow_html=True,
    )


def _set_grade_preview(rem_hours: float) -> None:
    st.session_state.farmer_grade_preview_on = True
    st.session_state.farmer_grade_preview_rem_h = float(rem_hours)


def _exit_grade_preview() -> None:
    st.session_state.farmer_grade_preview_on = False


def render_preview_data_banner() -> None:
    """Display unmistakable amber banner whenever local placeholder data is active."""
    if not st.session_state.get("_is_preview_data"):
        return
    st.markdown(
        '<div style="background:#FFFBEB; border:1px solid #F59E0B; border-left:5px solid #D97706; '
        'border-radius:12px; padding:10px 14px; margin:0 0 12px 0; display:flex; align-items:center; '
        'justify-content:space-between; flex-wrap:wrap; gap:8px; box-shadow:0 2px 8px rgba(217,119,6,0.08);">'
        '<div style="display:flex; align-items:center; flex-wrap:wrap; gap:10px;">'
        '<span style="background:#FEF3C7; color:#92400E; border:1px solid #FCD34D; border-radius:999px; '
        'padding:2px 10px; font-size:0.72rem; font-weight:800; letter-spacing:0.04em; text-transform:uppercase;">'
        'Preview Data (Not Live)</span>'
        '<span style="font-size:0.84rem; color:#78350F; font-weight:600;">'
        'No real trial rows found in Supabase yet. Displaying local placeholder data for UI testing — '
        'automatically switches to live data once ESP32 uploads begin.</span>'
        '</div></div>',
        unsafe_allow_html=True,
    )


def _run_live_marker_check(interval_label: str) -> None:
    """Lightweight marker poll inside @st.fragment: reruns full app ONLY when a new row arrives."""
    sb_url, sb_key = _get_supabase_config()
    include_legacy = bool(st.session_state.get("show_legacy_seeded", False))
    now_str = datetime.now().strftime("%H:%M:%S")
    try:
        new_marker = fetch_supabase_marker(sb_url, sb_key, include_legacy=include_legacy)
        st.session_state._live_last_checked = now_str
        prev_marker = st.session_state.get("_live_marker")
        if prev_marker is None:
            st.session_state._live_marker = new_marker
        elif new_marker != prev_marker:
            st.session_state._live_marker = new_marker
            st.session_state._live_new_row_toast = True
            fetch_supabase_readings.clear()
            st.rerun(scope="app")
        st.caption(f"Live check ({interval_label}) · Last checked {now_str}")
    except Exception:  # noqa: BLE001
        st.caption(f"Live check ({interval_label}) · Retrying… ({now_str})")


if hasattr(st, "fragment"):
    @st.fragment(run_every=3)
    def _live_poller_3s() -> None:
        _run_live_marker_check("3s")

    @st.fragment(run_every=15)
    def _live_poller_15s() -> None:
        _run_live_marker_check("15s")

    @st.fragment(run_every=30)
    def _live_poller_30s() -> None:
        _run_live_marker_check("30s")
else:
    def _live_poller_3s() -> None:
        st.caption("Auto-refresh requires Streamlit ≥ 1.37 (`@st.fragment`). Use manual Refresh.")

    def _live_poller_15s() -> None:
        _live_poller_3s()

    def _live_poller_30s() -> None:
        _live_poller_3s()


def render_live_refresh_controls(*, key_prefix: str, paused_reason: str | None = None) -> None:
    """Render compact inline Auto-refresh toggle, 3s/15s/30s selector, manual Refresh button & flicker-free poller."""
    if st.session_state.pop("_live_new_row_toast", False):
        st.toast("New reading received from Supabase — view updated.")

    if st.session_state.get("data_source") != SRC_LIVE:
        return

    c_tog, c_int, c_btn, c_stat = st.columns([1.05, 0.85, 0.72, 2.38], gap="small", vertical_alignment="center")
    auto_on = c_tog.toggle(
        "Auto-refresh",
        key="live_auto_refresh",
        help="Checks Supabase every 3s/15s/30s using a 1-row marker query. Updates the page only when a new reading arrives (no flicker).",
    )
    interval = c_int.selectbox(
        "Interval",
        ["3s", "15s", "30s"],
        key="live_refresh_interval",
        label_visibility="collapsed",
        disabled=not auto_on,
    )
    if c_btn.button("Refresh", key=f"{key_prefix}_manual_refresh", use_container_width=True):
        fetch_supabase_readings.clear()
        st.session_state.pop("_live_marker", None)
        st.session_state._live_last_checked = datetime.now().strftime("%H:%M:%S")
        st.rerun()

    with c_stat:
        if auto_on and paused_reason:
            st.caption(f"Auto-refresh paused ({paused_reason})")
        elif auto_on:
            if interval == "3s":
                _live_poller_3s()
            elif interval == "15s":
                _live_poller_15s()
            else:
                _live_poller_30s()
        else:
            last_chk = st.session_state.get("_live_last_checked", "")
            cap_note = f" · Safety cap ({SUPABASE_ROW_LIMIT} rows) reached" if st.session_state.get("_sb_row_cap_hit") else ""
            if last_chk:
                st.caption(f"Auto-refresh off · Last checked {last_chk}{cap_note}")
            else:
                st.caption(f"Auto-refresh off · Turn ON for 3s live pitch updates{cap_note}")


def _format_updated_ago(df: pd.DataFrame, batch_id) -> tuple[str, bool]:
    """Return (status_label, is_live_pulse) for Farmer Mode top-bar trust stamp."""
    if st.session_state.get("_is_preview_data"):
        return "Preview data · Not live", False
    if st.session_state.get("data_source") != SRC_LIVE:
        return "Uploaded trial log", False
    if df.empty or "Created_At" not in df.columns:
        return "Updated recently", True
    sub = df[df["BatchID"] == batch_id]["Created_At"].dropna()
    if sub.empty:
        return "Updated recently", True
    try:
        latest_ts = pd.to_datetime(sub.iloc[-1], utc=True)
        now_utc = pd.Timestamp.now(tz="UTC")
        diff_min = max(0, int((now_utc - latest_ts).total_seconds() // 60))
        if diff_min < 1:
            return "Updated just now", True
        if diff_min < 60:
            return f"Updated {diff_min} min ago", True
        diff_hr = diff_min // 60
        if diff_hr < 48:
            return f"Updated {diff_hr} hr ago", True
        return f"Updated {diff_hr // 24} d ago", True
    except Exception:  # noqa: BLE001
        return "Updated recently", True


def _render_inline_sparkline(
    values: list[float],
    *,
    ideal_low: float,
    ideal_high: float,
    stroke_color: str = "#15803D",
) -> str:
    """Axis-free inline SVG sparkline over a faint green ideal-range band (real data only; hidden if <2 pts)."""
    clean = [float(v) for v in values if v is not None and not pd.isna(v)]
    if len(clean) < 2:
        return ""
    pts_val = clean[-24:]
    w, h = 86.0, 26.0
    pad_y = 3.0
    v_min = min(min(pts_val), ideal_low) - 0.8
    v_max = max(max(pts_val), ideal_high) + 0.8
    span = max(0.5, v_max - v_min)

    def _y(val: float) -> float:
        return pad_y + (1.0 - (val - v_min) / span) * (h - 2.0 * pad_y)

    band_y1 = max(0.0, min(h, _y(ideal_high)))
    band_y2 = max(0.0, min(h, _y(ideal_low)))
    band_h = max(2.0, band_y2 - band_y1)

    n = len(pts_val)
    coords = []
    for i, val in enumerate(pts_val):
        x = 2.0 + (i / max(1, n - 1)) * (w - 6.0)
        coords.append((x, _y(val)))
    poly = " ".join(f"{x:.1f},{y:.1f}" for x, y in coords)
    lx, ly = coords[-1]
    return (
        f'<svg width="86" height="26" viewBox="0 0 86 26" style="display:block; flex-shrink:0;" aria-hidden="true">'
        f'<rect x="0" y="{band_y1:.1f}" width="86" height="{band_h:.1f}" rx="3" fill="rgba(21,128,61,0.12)"/>'
        f'<polyline fill="none" stroke="{stroke_color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" points="{poly}"/>'
        f'<circle cx="{lx:.1f}" cy="{ly:.1f}" r="2.6" fill="{stroke_color}"/>'
        f'</svg>'
    )


def _render_grade_countdown_ring(grade: str, rem_hours: float, nxt: str | None, hrs_to_next: float) -> str:
    """Circular SVG progress ring around Grade A-D showing remaining time inside the current stage."""
    if grade == "A":
        frac = min(1.0, max(0.06, (rem_hours - 48.0) / 48.0))
    elif grade == "B":
        frac = min(1.0, max(0.06, (rem_hours - 24.0) / 24.0))
    elif grade == "C":
        frac = min(1.0, max(0.06, (rem_hours - 8.0) / 16.0))
    else:
        frac = min(1.0, max(0.06, rem_hours / 8.0))

    gt = FARMER_GRADE_THEMES.get(grade, FARMER_GRADE_THEMES["A"])
    ring_col = gt["primary"]
    text_col = gt["text"]

    r = 44.0
    circ = 2.0 * np.pi * r
    dash_off = circ * (1.0 - frac)
    sub_lbl = f"Drops to Grade {nxt} in ~{int(round(hrs_to_next))} h" if nxt else f"End in ~{int(round(max(0.0, rem_hours)))} h"
    return (
        f'<div style="display:flex; flex-direction:column; align-items:center; flex-shrink:0;">'
        f'<svg width="108" height="108" viewBox="0 0 108 108" aria-label="Grade {grade}">'
        f'<circle cx="54" cy="54" r="{r:.1f}" fill="#FFFFFF" stroke="#E5ECE8" stroke-width="7"/>'
        f'<circle class="ring-arc" cx="54" cy="54" r="{r:.1f}" fill="none" stroke="{ring_col}" stroke-width="7" '
        f'stroke-linecap="round" stroke-dasharray="{circ:.2f}" stroke-dashoffset="{dash_off:.2f}" '
        f'transform="rotate(-90 54 54)"/>'
        f'<text x="54" y="42" text-anchor="middle" style="font-family:\'Plus Jakarta Sans\',sans-serif; font-size:10px; font-weight:800; letter-spacing:0.1em; fill:#475569;">GRADE</text>'
        f'<text x="54" y="72" text-anchor="middle" style="font-family:\'Plus Jakarta Sans\',sans-serif; font-size:34px; font-weight:800; fill:{text_col};">{grade}</text>'
        f'</svg>'
        f'<div style="font-family:\'JetBrains Mono\',monospace; font-size:0.72rem; font-weight:700; color:{text_col}; background:{gt["tint"]}; border:1px solid {gt["border"]}; border-radius:999px; padding:2px 9px; margin-top:4px; white-space:nowrap;">{sub_lbl}</div>'
        f'</div>'
    )


def _load_ripeness_asset_uri(grade_letter: str) -> str | None:
    """Return base64 data URI if assets/ripeness_grade_{a..d}.{png,jpg,webp} exists."""
    assets_dir = Path(__file__).resolve().parent / "assets"
    for ext, mime in (("png", "image/png"), ("jpg", "image/jpeg"), ("jpeg", "image/jpeg"), ("webp", "image/webp")):
        p = assets_dir / f"ripeness_grade_{grade_letter.lower()}.{ext}"
        if p.exists():
            try:
                b64 = base64.b64encode(p.read_bytes()).decode("ascii")
                return f"data:{mime};base64,{b64}"
            except Exception:  # noqa: BLE001
                return None
    return None


def _banana_stage_svg(grade_letter: str) -> str:
    """Clean shaded SVG banana-stage illustration fallback (green-yellow -> yellow -> speckled -> dark-spotted)."""
    palettes = {
        "A": ("#A3C639", "#6B8E23", "#4D7C0F", ""),
        "B": ("#FACC15", "#EAB308", "#78350F", ""),
        "C": ("#F5B700", "#D97706", "#5C2D0C", '<circle cx="24" cy="21" r="1.4" fill="#78350F"/><circle cx="31" cy="24" r="1.6" fill="#78350F"/><circle cx="38" cy="20" r="1.3" fill="#78350F"/>'),
        "D": ("#B47B2B", "#78350F", "#451A03", '<ellipse cx="22" cy="21" rx="2.6" ry="1.8" fill="#451A03"/><ellipse cx="30" cy="24" rx="3.0" ry="2.0" fill="#451A03"/><ellipse cx="38" cy="20" rx="2.4" ry="1.7" fill="#451A03"/><circle cx="34" cy="18" r="1.6" fill="#451A03"/>'),
    }
    fill_main, fill_shade, tip_col, spots = palettes.get(grade_letter, palettes["A"])
    gid = f"banGrad{grade_letter}"
    return (
        f'<svg width="56" height="34" viewBox="0 0 56 34" aria-hidden="true">'
        f'<defs><linearGradient id="{gid}" x1="0%" y1="0%" x2="100%" y2="100%">'
        f'<stop offset="0%" stop-color="{fill_main}"/><stop offset="100%" stop-color="{fill_shade}"/>'
        f'</linearGradient></defs>'
        f'<path d="M9 11 C15 26, 36 30, 48 16 C43 22, 23 21, 13 9 Z" fill="url(#{gid})" stroke="{fill_shade}" stroke-width="0.9"/>'
        f'<path d="M11 10 C18 22, 36 24, 46 15" fill="none" stroke="rgba(255,255,255,0.45)" stroke-width="1.3" stroke-linecap="round"/>'
        f'<rect x="7" y="8" width="4.5" height="3.2" rx="1.2" transform="rotate(-24 9 9)" fill="{tip_col}"/>'
        f'<circle cx="48.2" cy="15.8" r="1.4" fill="{tip_col}"/>'
        f'{spots}</svg>'
    )


def _format_updated_ago_short(df: pd.DataFrame, batch_id) -> str:
    """Compute 'Updated just now / 2 min ago / 1 h ago / 2 d ago' from the latest reading timestamp."""
    if df.empty or "Created_At" not in df.columns:
        return "Updated just now"
    sub = df[df["BatchID"] == batch_id]["Created_At"].dropna()
    if sub.empty:
        return "Updated just now"
    try:
        latest_ts = pd.to_datetime(sub.iloc[-1], utc=True)
        now_utc = pd.Timestamp.now(tz="UTC")
        diff_min = max(0, int((now_utc - latest_ts).total_seconds() // 60))
        if diff_min < 1:
            return "Updated just now"
        if diff_min < 60:
            return f"Updated {diff_min} min ago"
        diff_hr = diff_min // 60
        if diff_hr < 48:
            return f"Updated {diff_hr} h ago"
        return f"Updated {diff_hr // 24} d ago"
    except Exception:  # noqa: BLE001
        return "Updated just now"


def _build_farmer_demo_crates() -> tuple[list[dict], pd.DataFrame]:
    """Build 4 representative Demo Data crates covering Grades A, B, C, and D with realistic telemetry."""
    specs = [
        ("Crate 01", "B01_Demo_A", "Banana", 7.5, 23.4, 87.0, 145.0, 220.0, 66.0, "A", 82, 92, 4, 10),
        ("Crate 02", "B02_Demo_B", "Banana", 7.5, 25.8, 84.0, 265.0, 680.0, 34.0, "B", 60, 84, 6, 10),
        ("Crate 03", "B03_Demo_C", "Banana", 7.5, 28.4, 79.0, 440.0, 1280.0, 14.0, "C", 36, 72, 8, 10),
        ("Crate 04", "B04_Demo_D", "Banana", 7.5, 31.6, 71.0, 690.0, 1960.0, 4.0, "D", 18, 58, 10, 10),
    ]
    now = datetime.now()
    rows = []
    crates = []
    intake_modes = st.session_state.get("farmer_intake_mode", {})
    thermal_offsets = st.session_state.get("farmer_thermal_offset", {})
    custom_fruits = st.session_state.get("farmer_custom_fruit", {})
    custom_weights = st.session_state.get("farmer_custom_weight", {})

    demo_power = [
        (True, 92.0, 12.6),
        (True, 76.0, 12.3),
        (False, 26.0, 11.4),
        (False, 12.0, 10.9),
    ]
    for idx, (cid, bid, crop, kg, t_end, rh_end, gas_end, th_end, rem_end, grd, wp, sp, step, mx_step) in enumerate(specs):
        crop = str(custom_fruits.get(("Demo Data", idx), crop))
        kg = float(custom_weights.get(("Demo Data", idx), kg))
        sol_on, bat_p, bat_v = demo_power[idx % len(demo_power)]
        # Generate 6 smooth points for sparklines
        for k in range(6):
            frac = k / 5.0
            ts = (now - timedelta(minutes=15 * (5 - k))).isoformat(timespec="seconds")
            rows.append({
                "BatchID": bid,
                "Temp": round(t_end - 0.6 * (1.0 - frac), 2),
                "RH": round(rh_end + 1.5 * (1.0 - frac), 1),
                "Gas": round(gas_end * (0.7 + 0.3 * frac), 1),
                "Thermal_Hours": round(th_end * (0.6 + 0.4 * frac), 1),
                "Remaining_Hours": round(rem_end + 4.0 * (1.0 - frac), 1),
                "Created_At": ts,
            })
        intake_mode = intake_modes.get(idx)
        offset_val = float(thermal_offsets.get(idx, 0.0)) if intake_mode is not None else 0.0
        eff_rem = rem_end if intake_mode is None else (88.0 if intake_mode == "fresh" else 56.0)
        eff_grade = classify_grade(eff_rem)
        ctx = {
            "batch": bid,
            "step": step,
            "max_step": mx_step,
            "progress": step / max(1, mx_step),
            "temp": t_end,
            "rh": rh_end,
            "gas": gas_end,
            "thermal": th_end + offset_val,
            "thermal_offset": offset_val,
            "actual_rem": eff_rem,
            "pred_rem": eff_rem,
            "grade": eff_grade,
            "water_pct": wp,
            "scrubber_pct": sp,
            "ambient": float(st.session_state.ambient_ref),
            "solar_charging": sol_on,
            "battery_pct": bat_p,
            "battery_v": bat_v,
        }
        crates.append({
            "crate_id": cid,
            "crop_short": crop,
            "weight_kg": kg,
            "preset_key": BANANA_KEY,
            "intake_mode": intake_mode,
            "thermal_offset": offset_val,
            "ctx": ctx,
            "orig_idx": idx,
        })
    return crates, pd.DataFrame(rows)


def _append_added_farmer_crates(
    crates: list[dict],
    df_active: pd.DataFrame,
    page_mode: str,
) -> tuple[list[dict], pd.DataFrame]:
    """Append farmer-created crates (from Start New Batch) with realistic initial simulated telemetry."""
    added_map = st.session_state.get("farmer_added_crates", {})
    added_list = list(added_map.get(page_mode, [])) if isinstance(added_map, dict) else []
    if not added_list:
        return crates, df_active

    custom_fruits = st.session_state.get("farmer_custom_fruit", {})
    custom_weights = st.session_state.get("farmer_custom_weight", {})
    now = datetime.now()
    extra_rows = []
    out_crates = list(crates)

    for entry in added_list:
        idx = len(out_crates)
        cid = f"Crate {idx + 1:02d}"
        bid = str(entry.get("batch_id") or f"B{idx + 1:02d}_New")
        crop = str(custom_fruits.get((page_mode, idx), entry.get("fruit", "Banana")))
        kg = float(custom_weights.get((page_mode, idx), entry.get("weight_kg", 7.5)))
        intake_mode = entry.get("intake_mode", "fresh")
        offset_val = float(entry.get("thermal_offset", 0.0))
        is_day_old = intake_mode == "day_old"

        # Initial simulated telemetry (fake data until live sensors bind to the new crate)
        t_end = 24.8 if is_day_old else 23.2
        rh_end = 85.0 if is_day_old else 87.0
        gas_end = 215.0 if is_day_old else 120.0
        th_end = 740.0 if is_day_old else 60.0
        rem_end = 56.0 if is_day_old else 84.0
        eff_grade = classify_grade(rem_end)
        wp = 96 if is_day_old else 100
        sp = 98 if is_day_old else 100

        for k in range(6):
            frac = k / 5.0
            ts = (now - timedelta(minutes=10 * (5 - k))).isoformat(timespec="seconds")
            extra_rows.append({
                "BatchID": bid,
                "Temp": round(t_end + 0.5 * (1.0 - frac), 2),
                "RH": round(rh_end - 1.2 * (1.0 - frac), 1),
                "Gas": round(gas_end * (0.85 + 0.15 * frac), 1),
                "Thermal_Hours": round(th_end * (0.8 + 0.2 * frac), 1),
                "Remaining_Hours": round(rem_end + 1.5 * (1.0 - frac), 1),
                "Created_At": ts,
            })

        ctx = {
            "batch": bid,
            "step": 0,
            "max_step": 10,
            "progress": 0.05 if not is_day_old else 0.25,
            "temp": t_end,
            "rh": rh_end,
            "gas": gas_end,
            "thermal": th_end,
            "thermal_offset": offset_val,
            "actual_rem": rem_end,
            "pred_rem": rem_end,
            "grade": eff_grade,
            "water_pct": wp,
            "scrubber_pct": sp,
            "ambient": float(st.session_state.ambient_ref),
            "solar_charging": None,
            "battery_pct": None,
            "battery_v": None,
        }
        out_crates.append({
            "crate_id": cid,
            "crop_short": crop,
            "weight_kg": kg,
            "preset_key": BANANA_KEY,
            "intake_mode": intake_mode,
            "thermal_offset": offset_val,
            "ctx": ctx,
            "orig_idx": idx,
        })

    df_merged = pd.concat([df_active, pd.DataFrame(extra_rows)], ignore_index=True) if extra_rows else df_active
    return out_crates, df_merged


@st.dialog("Mark batch as sold")
def show_mark_sold_dialog(
    *,
    active_idx: int,
    crate_id: str,
    batch_id: str,
    fruit: str,
    weight_kg: float,
    grade_at_sale: str,
    estimated_value_rm: float,
    sales_state_key: str = "farmer_sales",
    empty_state_key: str = "farmer_empty_crates",
    page_mode: str = "Real Data",
) -> None:
    cur_kg = float(max(0.1, round(float(weight_kg), 2)))
    st.markdown(f"**{crate_id} · {fruit} ({cur_kg:.1f} kg · Grade {grade_at_sale})**")
    sold_kg = st.number_input(
        "Weight sold (kg)",
        min_value=0.1,
        max_value=cur_kg,
        value=cur_kg,
        step=0.5,
        format="%.1f",
        key=f"sale_kg_input_{sales_state_key}_{active_idx}",
    )
    prorated_est = round(float(estimated_value_rm) * (float(sold_kg) / cur_kg), 2)
    st.caption(f"Estimated for {sold_kg:.1f} kg: RM {prorated_est:.2f} (full crate {cur_kg:.1f} kg: RM {estimated_value_rm:.2f})")
    amount_rm = st.number_input(
        "Amount received (RM)",
        min_value=0.01,
        value=float(max(0.01, prorated_est)),
        step=0.50,
        format="%.2f",
        key=f"sale_amount_input_{sales_state_key}_{active_idx}",
    )
    remaining_kg = round(cur_kg - float(sold_kg), 2)
    if remaining_kg > 0.05:
        st.info(f"Partial sale: {remaining_kg:.1f} kg will remain active in {crate_id}.")
    else:
        st.warning("Full sale: confirming archives this batch and empties the crate until you start a new batch.")
    c_ok, c_cancel = st.columns(2, gap="small")
    if c_ok.button("Confirm sale", key=f"confirm_sale_btn_{sales_state_key}_{active_idx}", type="primary", use_container_width=True):
        sale_rec = {
            "crate_id": crate_id,
            "batch_id": str(batch_id),
            "fruit": fruit,
            "weight_kg": round(float(sold_kg), 2),
            "grade_at_sale": str(grade_at_sale),
            "estimated_value_rm": prorated_est,
            "amount_rm": round(float(amount_rm), 2),
            "sold_at": datetime.now().isoformat(timespec="seconds"),
        }
        sales = list(st.session_state.get(sales_state_key, []))
        sales.append(sale_rec)
        st.session_state[sales_state_key] = sales
        if remaining_kg > 0.05:
            st.session_state.farmer_custom_weight[(page_mode, active_idx)] = remaining_kg
            st.session_state[empty_state_key][active_idx] = False
            st.session_state._sale_toast_msg = (
                f"Partial sale recorded: {sold_kg:.1f} kg for RM {sale_rec['amount_rm']:.2f} "
                f"({remaining_kg:.1f} kg remaining)"
            )
        else:
            archived = list(st.session_state.get("farmer_sold_batches", []))
            archived.append({"batch_id": str(batch_id), "crate_id": crate_id, "sold_at": sale_rec["sold_at"]})
            st.session_state.farmer_sold_batches = archived
            st.session_state[empty_state_key][active_idx] = True
            st.session_state._sale_toast_msg = f"Sale recorded: {sold_kg:.1f} kg for RM {sale_rec['amount_rm']:.2f}"
        st.rerun()
    if c_cancel.button("Cancel", key=f"cancel_sale_btn_{sales_state_key}_{active_idx}", use_container_width=True):
        st.rerun()


@st.dialog("Edit sale amount")
def show_edit_sale_dialog(sale_idx: int, sales_state_key: str = "farmer_sales") -> None:
    sales = list(st.session_state.get(sales_state_key, []))
    if sale_idx < 0 or sale_idx >= len(sales):
        st.warning("Sale record not found.")
        return
    rec = sales[sale_idx]
    sold_date = str(rec.get("sold_at", ""))[:10]
    st.markdown(f"**{rec.get('crate_id', 'Crate')} · {rec.get('fruit', 'Banana')} ({float(rec.get('weight_kg', 0)):.1f} kg)**")
    st.caption(f"Sold on {sold_date} · Estimated: RM {float(rec.get('estimated_value_rm', 0)):.2f}")
    new_amt = st.number_input(
        "Amount received (RM)",
        min_value=0.01,
        value=float(max(0.01, round(float(rec.get("amount_rm", 0.01)), 2))),
        step=0.50,
        format="%.2f",
        key=f"edit_sale_amt_{sales_state_key}_{sale_idx}",
    )
    c_save, c_cancel = st.columns(2, gap="small")
    if c_save.button("Save", key=f"save_sale_amt_{sales_state_key}_{sale_idx}", type="primary", use_container_width=True):
        sales[sale_idx] = {**rec, "amount_rm": round(float(new_amt), 2)}
        st.session_state[sales_state_key] = sales
        st.session_state._sale_toast_msg = f"Sale updated: RM {float(new_amt):.2f}"
        st.rerun()
    if c_cancel.button("Cancel", key=f"cancel_edit_sale_{sales_state_key}_{sale_idx}", use_container_width=True):
        st.rerun()


def _render_banana_ripeness_strip(active_grade: str) -> str:
    """4-stage banana reference cards: full color, 75% opacity inactive, NO grayscale, single border, fixed-size image box."""
    stages = [("A", "Fresh"), ("B", "Peak"), ("C", "Ripe"), ("D", "Overripe")]
    gt_g = FARMER_GRADE_THEMES.get(active_grade, FARMER_GRADE_THEMES["A"])
    tiles = []
    for g, lbl in stages:
        is_act = g == active_grade
        uri = _load_ripeness_asset_uri(g)
        vis_html = (
            f'<img src="{uri}" alt="Grade {g} {lbl}" />'
            if uri else _banana_stage_svg(g)
        )
        cls = "ripeness-tile active" if is_act else "ripeness-tile inactive"
        tile_style = f' style="border:2px solid {gt_g["primary"]};"' if is_act else ""
        title_col = gt_g["text"] if is_act else "#334155"
        sub_col = gt_g["text"] if is_act else "#475569"
        now_html = (
            f'<span class="ripeness-now" style="color:{gt_g["text"]}; background:{gt_g["tint"]};">Now</span>'
            if is_act else '<span style="height:20px; display:inline-block;"></span>'
        )
        tiles.append(
            f'<div class="{cls}"{tile_style}>'
            f'{now_html}'
            f'<div class="ripeness-vis">{vis_html}</div>'
            f'<div class="ripeness-grade" style="color:{title_col};">Grade {g}</div>'
            f'<div class="ripeness-label" style="color:{sub_col};">{lbl}</div>'
            f'</div>'
        )
    return (
        f'<div style="padding-top:12px; border-top:1px solid #E2E8E4;">'
        f'<div style="display:flex; align-items:center; justify-content:space-between; gap:8px;">'
        f'<span style="font-size:13px; font-weight:700; color:#475569;">Color reference</span>'
        f'<span class="kpi-tip" tabindex="0" data-tip="Visual reference only. Grade is predicted from temperature, humidity, and gas readings." aria-label="Info">?</span>'
        f'</div>'
        f'<div class="ripeness-strip">{"".join(tiles)}</div>'
        f'</div>'
    )


def _switch_farmer_page_mode(target_mode: str) -> None:
    st.session_state.farmer_page_mode = target_mode
    if target_mode == "Real Data":
        st.session_state.farmer_grade_preview_on = False


def render_farmer_overview(df: pd.DataFrame, weights: dict) -> None:
    # Two clean Farmer Mode page versions: Real Data vs Demo Data (1-click toggle at right end of filter bar)
    page_mode = st.session_state.get("farmer_page_mode", "Real Data")
    is_demo_page = page_mode == "Demo Data"

    if is_demo_page:
        crates, df_active = _build_farmer_demo_crates()
        sales_state_key = "farmer_demo_sales"
        empty_state_key = "farmer_demo_empty_crates"
    else:
        sales_state_key = "farmer_sales"
        empty_state_key = "farmer_empty_crates"
        if df.empty or "BatchID" not in df.columns:
            if st.session_state.get("data_source") == SRC_UPLOAD:
                st.info("No trial file uploaded yet. Switch to Management Mode → **Upload file** to load a `.csv`/`.json` log, or switch Dataset back to **Live (Supabase)**.")
            else:
                err = st.session_state.get("_sb_error", "")
                detail = f" ({err})" if err else ""
                st.warning(f"Could not fetch live Supabase readings{detail}. Click **Refresh** or switch to Management Mode → **Upload file**.")
            return
        crates = _pick_farmer_crates(df, weights)
        df_active = df
        if not crates:
            st.warning("No cooled AgroCool vault batches found in the active dataset. Switch to Management Mode to inspect control batches.")
            return
        for idx, item in enumerate(crates):
            item["orig_idx"] = idx

    # Append any new crates started via "Start New Batch"
    crates, df_active = _append_added_farmer_crates(crates, df_active, page_mode)

    # Keep cooled crates in ascending order; urgent Grade C/D cards are highlighted
    crates_sorted = crates

    n_urgent = sum(1 for it in crates_sorted if it["ctx"]["grade"] in ("C", "D"))
    n_soon = sum(1 for it in crates_sorted if it["ctx"]["grade"] == "B")
    n_fresh = sum(1 for it in crates_sorted if it["ctx"]["grade"] == "A")

    active_filter = st.session_state.get("farmer_grade_filter", "all")
    filter_defs = [
        ("all", f"All ({len(crates_sorted)})", ""),
        ("urgent", f"Urgent ({n_urgent})", "urgent-pill"),
        ("soon", f"Sell Soon ({n_soon})", ""),
        ("fresh", f"Fresh ({n_fresh})", ""),
    ]
    filter_pills_html = "".join(
        f'<button type="button" class="cf-pill {extra_cls} {"active" if active_filter == key else ""}" '
        f'data-ag-action="farmer_filter_{key}">{label}</button>'
        for key, label, extra_cls in filter_defs
    )

    if active_filter == "urgent":
        visible_crates = [it for it in crates_sorted if it["ctx"]["grade"] in ("C", "D")]
    elif active_filter == "soon":
        visible_crates = [it for it in crates_sorted if it["ctx"]["grade"] == "B"]
    elif active_filter == "fresh":
        visible_crates = [it for it in crates_sorted if it["ctx"]["grade"] == "A"]
    else:
        visible_crates = crates_sorted
    if not visible_crates:
        visible_crates = crates_sorted

    active_idx = int(st.session_state.get("farmer_crate_idx", visible_crates[0]["orig_idx"]))
    if active_idx not in {it["orig_idx"] for it in visible_crates}:
        active_idx = visible_crates[0]["orig_idx"]
        st.session_state.farmer_crate_idx = active_idx

    sel = crates[active_idx]
    ctx = sel["ctx"]
    preview_on = is_demo_page and bool(st.session_state.get("farmer_grade_preview_on", False))
    active_grade_for_theme = (
        classify_grade(float(st.session_state.get("farmer_grade_preview_rem_h", 64.0)))
        if preview_on else ctx["grade"]
    )
    gt_green = FARMER_GRADE_THEMES["A"]
    gt_decision = FARMER_GRADE_THEMES.get(active_grade_for_theme, gt_green)

    # Fixed Grade-A Green Page Theme; ONLY Primary Decision card shifts border/accent color for Grades B-D
    st.markdown(
        f'<style>'
        f':root {{'
        f'  --grade-primary:{gt_green["primary"]}; --grade-accent:{gt_green["accent"]}; --grade-text:{gt_green["text"]};'
        f'  --grade-tint:{gt_green["tint"]}; --grade-border:{gt_green["border"]}; --grade-card-border:#E2E8E4;'
        f'  --grade-bg:{gt_green["bg"]}; --grade-wash:{gt_green["wash"]};'
        f'}}'
        f'.stApp {{'
        f'  background:var(--grade-bg) !important;'
        f'  background-image:radial-gradient(circle at 10% 4%, var(--grade-wash), transparent 48%),'
        f'                   radial-gradient(circle at 90% 96%, var(--grade-wash), transparent 46%) !important;'
        f'}}'
        f'.ag-navbar {{ border-color:#E2E8E4 !important; }}'
        f'.ag-navbar::before {{ background:var(--grade-primary) !important; }}'
        f'.crate-card.active {{ border:2px solid {gt_decision["primary"]} !important; background:{gt_decision["tint"]} !important; box-shadow:0 2px 8px rgba(15,23,42,0.035) !important; transition:border-color 250ms ease, background-color 250ms ease !important; }}'
        f'.cf-pill.active:not(.urgent-pill) {{ background:var(--grade-primary) !important; border-color:var(--grade-primary) !important; color:#FFFFFF !important; }}'
        f'.st-key-farmer_decision_card {{ border:2px solid {gt_decision["primary"]} !important; transition:border-color 250ms ease !important; }}'
        f'.st-key-farmer_snapshot_card, .st-key-farmer_roi_card, .st-key-farmer_bento_0, .st-key-farmer_bento_1, .st-key-farmer_bento_2, .st-key-farmer_earnings_card {{'
        f'  border:1px solid #E2E8E4 !important;'
        f'}}'
        f'.st-key-farmer_crate_strip_card {{'
        f'  background:#FFFFFF !important; border:1px solid #E2E8E4 !important; border-left:4px solid #15803D !important;'
        f'  border-radius:14px !important; padding:16px 20px 18px 20px !important;'
        f'  box-shadow:0 2px 8px rgba(15,23,42,0.035) !important;'
        f'}}'
        f'.st-key-farmer_crate_strip_card > [data-testid="stVerticalBlock"] {{ gap:4px !important; padding-bottom:4px !important; }}'
        f'</style>',
        unsafe_allow_html=True,
    )

    _sale_toast = st.session_state.pop("_sale_toast_msg", None)
    if _sale_toast:
        st.toast(_sale_toast)
    if st.session_state.pop("_live_new_row_toast", False):
        st.toast("New reading received from Supabase — view updated.")

    is_preview_data = is_demo_page or bool(st.session_state.get("_is_preview_data"))
    active_crate = crates[active_idx]
    crate_is_empty = bool(st.session_state.get(empty_state_key, {}).get(active_idx, False))

    # Keep orange PREVIEW DATA (NOT LIVE) banner untouched (DO NOT TOUCH)
    if is_demo_page:
        st.markdown(
            '<div style="background:#FFFBEB; border:1px solid #F59E0B; border-left:5px solid #D97706; '
            'border-radius:12px; padding:10px 14px; margin:0 0 12px 0; display:flex; align-items:center; '
            'justify-content:space-between; flex-wrap:wrap; gap:8px;">'
            '<div style="display:flex; align-items:center; flex-wrap:wrap; gap:10px;">'
            '<span style="background:#FEF3C7; color:#92400E; border:1px solid #FCD34D; border-radius:999px; '
            'padding:2px 10px; font-size:13px; font-weight:800; letter-spacing:0.04em; text-transform:uppercase;">'
            'Demo Data</span>'
            '<span style="font-size:13px; color:#78350F; font-weight:600;">'
            'Interactive 4-crate showcase (Grades A–D) with sample earnings. Click Live Data for real Supabase telemetry.</span>'
            '</div></div>',
            unsafe_allow_html=True,
        )
    else:
        render_preview_data_banner()

    # Filter chips row (left) + Live Refresh (Demo page ONLY) + 1-click Demo / Live Data switch button (far right)
    updated_ago_str = _format_updated_ago_short(df_active, ctx["batch"])
    if is_demo_page:
        bar_l, bar_demo_ctrl, bar_switch = st.columns([3.85, 1.25, 1.05], gap="small", vertical_alignment="center")
    else:
        bar_l, bar_switch = st.columns([5.10, 0.95], gap="small", vertical_alignment="center")

    with bar_l:
        st.markdown(
            f'<div class="crate-filter-bar" style="margin-bottom:0;">'
            f'<div class="crate-filter-pills">{filter_pills_html}</div>'
            f'</div>',
            unsafe_allow_html=True,
        )
    if is_demo_page:
        with bar_demo_ctrl:
            with st.container(key="farmer_demo_menu"):
                with st.popover("Live Refresh", use_container_width=True):
                    st.markdown("**Live Refresh**")
                    demo_auto_on = st.toggle(
                        "Auto-refresh",
                        key="live_auto_refresh",
                        on_change=_save_live_refresh_prefs,
                        help="Checks Supabase every 3s/15s/30s using a 1-row marker query. Updates the page only when a new reading arrives (no flicker).",
                    )
                    st.selectbox(
                        "Interval",
                        ["3s", "15s", "30s"],
                        key="live_refresh_interval",
                        on_change=_save_live_refresh_prefs,
                        disabled=not demo_auto_on,
                    )
                    if st.button("Refresh", key="farmer_manual_refresh", use_container_width=True):
                        fetch_supabase_readings.clear()
                        st.session_state.pop("_live_marker", None)
                        st.session_state._live_last_checked = datetime.now().strftime("%H:%M:%S")
                        st.rerun()
                    if not demo_auto_on:
                        st.caption("Auto-refresh off · Turn ON for 3s live pitch updates")
                    else:
                        st.caption(f"Auto-refresh active ({st.session_state.get('live_refresh_interval', '30s')})")
                    st.divider()
                    st.markdown("**Grade Preview**")
                    st.toggle(
                        "Enable Grade Preview",
                        key="farmer_grade_preview_on",
                        help="Walk through Grades A, B, C, and D for judge demos without modifying live data.",
                    )
                    cur_prev_on = bool(st.session_state.get("farmer_grade_preview_on", False))
                    st.slider(
                        "Remaining shelf-life hours",
                        min_value=0.0,
                        max_value=80.0,
                        step=0.5,
                        key="farmer_grade_preview_rem_h",
                        disabled=not cur_prev_on,
                        help="Grade A >= 48 h · Grade B 24-48 h · Grade C 8-24 h · Grade D < 8 h",
                    )
                    q1, q2, q3, q4 = st.columns(4, gap="small")
                    q1.button("A", key="gp_jump_a", use_container_width=True, on_click=_set_grade_preview, args=(64.0,), help="Grade A · Fresh (64 h)")
                    q2.button("B", key="gp_jump_b", use_container_width=True, on_click=_set_grade_preview, args=(34.0,), help="Grade B · Sell Soon (34 h)")
                    q3.button("C", key="gp_jump_c", use_container_width=True, on_click=_set_grade_preview, args=(14.0,), help="Grade C · Urgent (14 h)")
                    q4.button("D", key="gp_jump_d", use_container_width=True, on_click=_set_grade_preview, args=(4.0,), help="Grade D · Spoiling (4 h)")
        with bar_switch:
            with st.container(key="farmer_page_toggle"):
                st.button(
                    "Live Data",
                    icon=":material/sensors:",
                    key="farmer_switch_to_live_btn",
                    on_click=_switch_farmer_page_mode,
                    args=("Real Data",),
                    use_container_width=True,
                )
    else:
        with bar_switch:
            with st.container(key="farmer_page_toggle"):
                st.button(
                    "Demo",
                    icon=":material/science:",
                    key="farmer_switch_to_demo_btn",
                    on_click=_switch_farmer_page_mode,
                    args=("Demo Data",),
                    use_container_width=True,
                )

    # Background auto-refresh poller (Demo page ONLY)
    if (
        is_demo_page
        and bool(st.session_state.get("live_auto_refresh", False))
        and not preview_on
    ):
        _iv = st.session_state.get("live_refresh_interval", "30s")
        with st.container(key="farmer_bg_poller"):
            if _iv == "3s":
                _live_poller_3s()
            elif _iv == "15s":
                _live_poller_15s()
            else:
                _live_poller_30s()

    # Crate strip: crisp white card with 4px left green bar, single status/sync pill (no duplicate preview warning), and filled-green "+ New Batch"
    if is_demo_page:
        strip_status_txt = f"Demo showcase · {len(crates)} crates"
        strip_dot_col = "#15803D"
        strip_pill_bg, strip_pill_fg, strip_pill_bd = "#F0FDF4", "#166534", "#BBF7D0"
        dot_cls = ""
    else:
        _, item_live = _format_updated_ago(df_active, ctx["batch"])
        strip_status_txt = f"Live · {updated_ago_str}" if item_live else updated_ago_str
        strip_dot_col = "#15803D" if item_live else "#64748B"
        strip_pill_bg = "#F0FDF4" if item_live else "#F8FAF9"
        strip_pill_fg = "#166534" if item_live else "#475569"
        strip_pill_bd = "#BBF7D0" if item_live else "#E2E8E4"
        dot_cls = "live-dot-pulse" if item_live else ""

    crate_crop_line = "Crate empty" if crate_is_empty else f"{sel['crop_short']} · {sel['weight_kg']:.1f} kg"
    with st.container(border=True, key="farmer_crate_strip_card"):
        cs_info, cs_tag, cs_btn = st.columns([3.15, 1.45, 1.15], gap="small", vertical_alignment="center")
        cs_info.markdown(
            f'<div><div class="crate-id" style="font-size:13px; color:#475569;">{sel["crate_id"]} · {ctx["batch"]}</div>'
            f'<div class="crate-crop" style="font-size:1.05rem; color:#0F172A;">{crate_crop_line}</div></div>',
            unsafe_allow_html=True,
        )
        cs_tag.markdown(
            f'<div style="display:flex; justify-content:flex-end;">'
            f'<span class="crate-pill" style="display:inline-flex; align-items:center; gap:7px; background:{strip_pill_bg}; color:{strip_pill_fg}; border:1px solid {strip_pill_bd}; font-size:13px;">'
            f'<span class="{dot_cls}" style="width:7px; height:7px; border-radius:50%; background:{strip_dot_col}; display:inline-block;"></span>'
            f'{strip_status_txt}</span></div>',
            unsafe_allow_html=True,
        )
        with cs_btn:
            with st.container(key="farmer_start_batch_btn"):
                with st.popover("+ New Batch", use_container_width=True):
                    next_num = len(crates) + 1
                    st.markdown(f"**Add Crate {next_num:02d} · New Batch**")
                    st.caption("Creates a new crate box with initial simulated sensor readings.")
                    fruit_in = st.text_input(
                        "Fruit",
                        value="Banana",
                        key=f"intake_fruit_{page_mode}_{next_num}",
                    )
                    weight_in = st.number_input(
                        "Weight (kg)",
                        min_value=0.1,
                        max_value=50.0,
                        value=7.5,
                        step=0.5,
                        format="%.1f",
                        key=f"intake_weight_{page_mode}_{next_num}",
                    )
                    intake_opts = [
                        "Freshly Picked — starts at 0 °C·h",
                        "1-Day Old — ~24 h ambient exposure, +740 °C·h",
                    ]
                    choice = st.radio(
                        "Produce condition at intake",
                        intake_opts,
                        index=0,
                        key=f"intake_radio_{page_mode}_{next_num}",
                    )
                    can_add_more = len(crates) < 12
                    if not can_add_more:
                        st.caption("Maximum of 12 crates reached.")
                    if st.button(
                        "Confirm & Start Batch",
                        key=f"confirm_intake_{page_mode}_{next_num}",
                        type="primary",
                        disabled=not can_add_more,
                        use_container_width=True,
                    ):
                        is_day_old = choice.startswith("1-Day Old")
                        clean_fruit = fruit_in.strip() or "Banana"
                        slug = "".join(ch for ch in clean_fruit if ch.isalnum())[:12] or "Batch"
                        added_map = dict(st.session_state.get("farmer_added_crates", {"Real Data": [], "Demo Data": []}))
                        mode_list = list(added_map.get(page_mode, []))
                        mode_list.append({
                            "batch_id": f"B{next_num:02d}_{slug}",
                            "fruit": clean_fruit,
                            "weight_kg": round(float(weight_in), 2),
                            "intake_mode": "day_old" if is_day_old else "fresh",
                            "thermal_offset": 740.0 if is_day_old else 0.0,
                            "created_at": datetime.now().isoformat(timespec="seconds"),
                        })
                        added_map[page_mode] = mode_list
                        st.session_state.farmer_added_crates = added_map
                        new_idx = len(crates)
                        st.session_state.farmer_crate_idx = new_idx
                        st.session_state.farmer_grade_filter = "all"
                        st.session_state[empty_state_key][new_idx] = False
                        st.session_state._sale_toast_msg = f"Added Crate {next_num:02d} · {clean_fruit} ({float(weight_in):.1f} kg)"
                        st.rerun()
                    added_for_mode = st.session_state.get("farmer_added_crates", {}).get(page_mode, [])
                    if added_for_mode:
                        if st.button("Remove Added Crates", key=f"clear_added_crates_{page_mode}", use_container_width=True):
                            added_map = dict(st.session_state.get("farmer_added_crates", {"Real Data": [], "Demo Data": []}))
                            added_map[page_mode] = []
                            st.session_state.farmer_added_crates = added_map
                            st.session_state.farmer_crate_idx = 0
                            st.rerun()

    # Multi-crate switcher (always visible in Demo Data with 4 Grade A-D crates, or when >1 real crate exists)
    if len(visible_crates) > 1:
        cards_html = []
        for item in visible_crates:
            c_ctx = item["ctx"]
            g = c_ctx["grade"]
            g_t = FARMER_GRADE_THEMES.get(g, FARMER_GRADE_THEMES["A"])
            cls_parts = ["crate-card"]
            if item["orig_idx"] == active_idx:
                cls_parts.append("active")
            cards_html.append(
                f'<div class="{" ".join(cls_parts)}" data-ag-action="farmer_crate_{item["orig_idx"]}" role="button" tabindex="0">'
                f'<div><div class="crate-id" style="font-size:13px; color:#475569;">{item["crate_id"]}</div>'
                f'<div class="crate-crop" style="font-size:0.95rem;">{item["crop_short"]} · {item["weight_kg"]:.1f} kg</div></div>'
                f'<span class="crate-pill" style="background:{g_t["tint"]}; color:{g_t["text"]}; border:1px solid {g_t["border"]}; font-size:13px;">Grade {g} · {int(round(c_ctx["pred_rem"]))}h</span>'
                f'</div>'
            )
        st.markdown(f'<div class="crate-strip">{"".join(cards_html)}</div>', unsafe_allow_html=True)

    sel = crates[active_idx]
    ctx = sel["ctx"]
    # Keep Management Mode's batch & checkpoint in sync with the active Farmer crate
    st.session_state.sel_batch = ctx["batch"]
    st.session_state.sel_step = int(ctx["step"])
    st.session_state._last_batch_seen = ctx["batch"]
    st.session_state._last_mgmt_crate_idx = active_idx

    # Per-crate inline backup override state & data-driven consumable estimates
    fan_ov = st.session_state.farmer_fan_override.get(active_idx, "Auto")
    pump_ov = st.session_state.farmer_pump_override.get(active_idx, "Auto")
    pulse_sec_val = int(st.session_state.farmer_pump_last_pulse_sec.get(active_idx, 0))
    pulse_at_val = st.session_state.farmer_pump_last_pulse_at.get(active_idx)
    is_manual = (fan_ov != "Auto") or (pump_ov != "Auto")

    water_refilled_at = st.session_state.farmer_water_refilled_at.get(active_idx)
    scrubber_replaced_at = st.session_state.farmer_scrubber_replaced_at.get(active_idx)
    water_pct, water_days_left, scrubber_pct, scrubber_days_left = compute_consumable_estimates(
        ctx, water_refilled_at=water_refilled_at, scrubber_replaced_at=scrubber_replaced_at
    )
    ctx_live = dict(ctx)
    ctx_live["water_pct"] = water_pct
    ctx_live["scrubber_pct"] = scrubber_pct

    # Apply Grade Preview override ONLY to displayed Farmer snapshot metrics when enabled
    if preview_on:
        disp_rem = float(st.session_state.get("farmer_grade_preview_rem_h", 64.0))
        grade = classify_grade(disp_rem)
        ctx_live["pred_rem"] = disp_rem
        ctx_live["grade"] = grade
    else:
        disp_rem = float(ctx["pred_rem"])
        grade = ctx["grade"]
    preset = get_all_crop_presets().get(sel["preset_key"], CROP_PRESETS[BANANA_KEY])
    farmer_roi = compute_roi_metrics(
        produce_kg_per_batch=sel["weight_kg"],
        batches_per_month=int(st.session_state.roi_batches_mo),
        spoil_no_cool=preset["spoilage_ambient"] / 100.0,
        spoil_cool=preset["spoilage_agrocool"] / 100.0,
        p_normal=float(preset["price_rm_kg"]),
        distress_bonus=float(preset["distress_bonus"]),
        capex=float(st.session_state.roi_capex),
        kmno4_cost=float(st.session_state.roi_kmno4_cost),
        kmno4_life_batches=int(st.session_state.roi_kmno4_life),
        cellulose_cost=float(st.session_state.roi_cellulose_cost),
        cellulose_life_months=int(st.session_state.roi_cellulose_life_mo),
        coir_cost=float(st.session_state.roi_coir_cost),
        coir_life_months=int(st.session_state.roi_coir_life_mo),
        battery_cost=float(st.session_state.roi_battery_cost),
        battery_life_months=int(st.session_state.roi_battery_life_mo),
        grade=grade,
    )

    # --- Middle Row: Left 3D Orientation + Real Sparklines (38%) / Right Decision Hero + Crate Value (62%) ---
    t, rh = ctx["temp"], ctx["rh"]
    if t <= 26.5:
        t_word, t_pill_cls = "Cool", "badge-green"
    elif t <= 29.0:
        t_word, t_pill_cls = "Warm", "badge-amber"
    else:
        t_word, t_pill_cls = "Hot", "badge-red"

    if rh < 80:
        rh_word, rh_pill_cls = "Dry", "badge-amber"
    elif rh <= 92:
        rh_word, rh_pill_cls = "Optimal", "badge-green"
    else:
        rh_word, rh_pill_cls = "Humid", "badge-red"

    # Real-data-only sparklines from active batch telemetry (hidden cleanly if <2 points)
    active_b_df = df_active[df_active["BatchID"] == ctx["batch"]].reset_index(drop=True)
    temp_spark_svg = _render_inline_sparkline(
        active_b_df["Temp"].tolist() if "Temp" in active_b_df.columns else [],
        ideal_low=22.0,
        ideal_high=25.0,
        stroke_color="#15803D" if t <= 26.5 else ("#D97706" if t <= 29.0 else "#DC2626"),
    )
    rh_spark_svg = _render_inline_sparkline(
        active_b_df["RH"].tolist() if "RH" in active_b_df.columns else [],
        ideal_low=80.0,
        ideal_high=92.0,
        stroke_color="#0F766E" if 80.0 <= rh <= 92.0 else "#D97706",
    )

    with st.container(key="farmer_hero_row"):
        hero_l, hero_r = st.columns([0.38, 0.62], gap="medium")
        with hero_l:
            with st.container(border=True, key="farmer_snapshot_card"):
                hero_ctx = dict(ctx_live)
                hero_ctx["batch"] = f"{sel['crate_id']} · {sel['crop_short']}"
                render_3d(hero_ctx, 246, produce_kg=sel["weight_kg"], viewer_mode="farmer_compact")

                st.markdown(
                    f'<div style="display:grid; grid-template-columns:1fr 1fr; gap:10px; margin-top:6px;">'
                    f'<div style="background:#F8FAF9; border:1px solid #E2E8E4; border-radius:14px; padding:14px 14px 12px; display:flex; flex-direction:column; justify-content:space-between; gap:8px;">'
                    f'<div style="font-size:0.75rem; font-weight:800; text-transform:uppercase; letter-spacing:.05em; color:#334155;">Chamber Temp</div>'
                    f'<div style="font-family:\'JetBrains Mono\',monospace; font-variant-numeric:tabular-nums; font-size:clamp(1.75rem,2.3vw,2.15rem); font-weight:800; color:#0F172A; line-height:1.05;">{t:.1f}°C</div>'
                    f'<div style="display:flex; align-items:center; justify-content:space-between; gap:6px; margin-top:2px;">'
                    f'<span class="kpi-badge {t_pill_cls}" style="margin-top:0; font-size:0.75rem;">{t_word}</span>'
                    f'{temp_spark_svg}'
                    f'</div></div>'
                    f'<div style="background:#F8FAF9; border:1px solid #E2E8E4; border-radius:14px; padding:14px 14px 12px; display:flex; flex-direction:column; justify-content:space-between; gap:8px;">'
                    f'<div style="font-size:0.75rem; font-weight:800; text-transform:uppercase; letter-spacing:.05em; color:#334155;">Humidity</div>'
                    f'<div style="font-family:\'JetBrains Mono\',monospace; font-variant-numeric:tabular-nums; font-size:clamp(1.75rem,2.3vw,2.15rem); font-weight:800; color:#0F172A; line-height:1.05;">{rh:.0f}% <span style="font-family:\'Plus Jakarta Sans\',sans-serif; font-size:0.95rem; font-weight:700; color:#475569;">RH</span></div>'
                    f'<div style="display:flex; align-items:center; justify-content:space-between; gap:6px; margin-top:2px;">'
                    f'<span class="kpi-badge {rh_pill_cls}" style="margin-top:0; font-size:0.75rem;">{rh_word}</span>'
                    f'{rh_spark_svg}'
                    f'</div></div></div>',
                    unsafe_allow_html=True,
                )

        with hero_r:
            nxt, hrs_to_next = grade_countdown(disp_rem, grade)
            short_action = {
                "A": "Sell at Grade A · Safe to hold",
                "B": "Dispatch soon · Local market",
                "C": "Sell today · Urgent",
                "D": "Sort out & clear",
            }.get(grade, "Sell at Grade A · Safe to hold")

            gt_act = FARMER_GRADE_THEMES.get(grade, FARMER_GRADE_THEMES["A"])
            accent_col = gt_act["primary"]
            led_col = gt_act["primary"]
            led_pulse_cls = {"A": "crate-led-green", "B": "crate-led-amber", "C": "crate-led-amber", "D": "crate-led-red"}.get(grade, "crate-led-green")

            intake_badge_html = ""
            if sel["intake_mode"] == "day_old":
                intake_badge_html = '<span class="intake-badge day-old" style="margin-top:0; font-size:0.75rem;">Intake: 1-Day Old (+740 °C·h)</span>'
            elif sel["intake_mode"] == "fresh":
                intake_badge_html = f'<span class="intake-badge" style="margin-top:0; font-size:0.75rem; background:{gt_act["tint"]}; color:{gt_act["text"]}; border:1px solid {gt_act["border"]};">Intake: Freshly Picked</span>'
            if is_manual:
                fan_txt = "Auto" if fan_ov == "Auto" else f"Manual {fan_ov}"
                pump_txt = "Auto" if pump_ov == "Auto" else ("Manual ON" if pump_ov == "Pump ON" else "Manual OFF")
                ctrl_badge_html = f'<span class="intake-badge day-old" style="margin-top:0; font-size:0.75rem;">Fan: {fan_txt} · Pump: {pump_txt}</span>'
            else:
                ctrl_badge_html = f'<span class="intake-badge" style="margin-top:0; font-size:0.75rem; background:{gt_act["tint"]}; color:{gt_act["text"]}; border:1px solid {gt_act["border"]};">Control: Auto</span>'
            preview_badge_html = (
                f'<span class="intake-badge" style="margin-top:0; font-size:0.75rem; background:{gt_act["tint"]}; color:{gt_act["text"]}; border:1px solid {gt_act["border"]};">Grade Preview Active</span>'
                if preview_on else ""
            )

            ring_svg_html = _render_grade_countdown_ring(grade, disp_rem, nxt, hrs_to_next)
            ripeness_html = _render_banana_ripeness_strip(grade)
            whole_hrs = int(round(max(0.0, disp_rem)))

            # Level 1 Hero Card: PRIMARY DECISION
            with st.container(border=True, key="farmer_decision_card"):
                st.markdown(
                    f'<div style="height:3px; border-radius:3px; background:{accent_col}; margin:-4px 0 4px 0;"></div>',
                    unsafe_allow_html=True,
                )
                if preview_on or is_manual:
                    dh_l, dh_r = st.columns([0.76, 0.24], vertical_alignment="center")
                    dh_l.markdown(
                        f'<div style="display:flex; flex-wrap:wrap; align-items:center; gap:8px;">'
                        f'<span class="farmer-eyebrow" style="margin-bottom:0; font-size:0.75rem; color:#334155;">Primary Decision</span>'
                        f'<span class="led-pill" style="margin-top:0; font-size:0.75rem; color:#334155;">'
                        f'<span class="led-dot {led_pulse_cls}" style="background:{led_col};"></span>Crate light</span>'
                        f'{preview_badge_html}{ctrl_badge_html}{intake_badge_html}</div>',
                        unsafe_allow_html=True,
                    )
                    with dh_r:
                        with st.container(key="farmer_reset_ml_btn"):
                            if preview_on:
                                st.button(
                                    "Exit Preview",
                                    key="exit_grade_preview_top",
                                    use_container_width=True,
                                    on_click=_exit_grade_preview,
                                )
                            elif is_manual:
                                if st.button("Reset to Auto", key=f"reset_ml_auto_top_{active_idx}", use_container_width=True):
                                    st.session_state.farmer_fan_override[active_idx] = "Auto"
                                    st.session_state.farmer_pump_override[active_idx] = "Auto"
                                    st.session_state.farmer_pump_last_pulse_sec[active_idx] = 0
                                    st.session_state.farmer_pump_last_pulse_at[active_idx] = None
                                    st.rerun()
                else:
                    st.markdown(
                        f'<div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">'
                        f'<div class="farmer-eyebrow" style="margin-bottom:0; font-size:13px; color:#334155;">Primary Decision</div>'
                        f'<div style="display:flex; flex-wrap:wrap; align-items:center; gap:8px;">'
                        f'<span class="led-pill" style="margin-top:0; font-size:13px; color:#334155;">'
                        f'<span class="led-dot {led_pulse_cls}" style="background:{led_col};"></span>Crate light</span>'
                        f'{ctrl_badge_html}{intake_badge_html}</div></div>',
                        unsafe_allow_html=True,
                    )

                if crate_is_empty:
                    st.markdown(
                        f'<div style="padding:26px 4px 18px 4px;">'
                        f'<div style="font-size:28px; font-weight:700; color:#0F172A; line-height:1.25; letter-spacing:-0.02em;">'
                        f'Crate is empty. Start a new batch when you are ready to load.</div>'
                        f'<div style="font-size:13px; color:#475569; margin-top:10px;">Use the green Start New Batch button above to begin tracking a new harvest.</div>'
                        f'</div>',
                        unsafe_allow_html=True,
                    )
                else:
                    st.markdown(
                        f'<div>'
                        f'<div style="display:flex; justify-content:space-between; align-items:center; gap:18px; flex-wrap:wrap; margin:4px 0 10px 0;">'
                        f'<div style="flex:1; min-width:210px;">'
                        f'<div style="font-size:30px; font-weight:700; color:#0F172A; line-height:1.18; letter-spacing:-0.02em;">{short_action}</div>'
                        f'<div style="display:flex; align-items:baseline; gap:6px; margin-top:8px;">'
                        f'<span style="font-family:\'JetBrains Mono\',monospace; font-variant-numeric:tabular-nums; font-size:1.85rem; font-weight:800; color:#334155; letter-spacing:-0.02em; line-height:1;">~{whole_hrs}</span>'
                        f'<span style="font-family:\'Plus Jakarta Sans\',sans-serif; font-size:1.05rem; font-weight:600; color:#475569;">hrs left</span>'
                        f'</div>'
                        f'</div>'
                        f'{ring_svg_html}'
                        f'</div>'
                        f'{ripeness_html}'
                        f'</div>',
                        unsafe_allow_html=True,
                    )

    st.write("")

    # --- Bottom Row: 3 Equal-Height Action Cards with Unified Top-Right Header Status Pills ---
    crate_key_slug = f"{sel['crate_id'].lower().replace(' ', '_')}_{active_idx}"
    fan_pct_num = None if fan_ov == "Auto" else (0 if fan_ov == "Off" else int(str(fan_ov).replace("%", "")))

    with st.container(key="farmer_bottom_row"):
        b1, b2, b3 = st.columns(3, gap="medium")

        # Card 1: CONTROL PANEL
        with b1:
            with st.container(border=True, key="farmer_bento_0"):
                fan_state_txt = "Auto" if fan_ov == "Auto" else f"{fan_ov} · Manual"
                pump_state_txt = "Auto" if pump_ov == "Auto" else ("ON · Manual" if pump_ov == "Pump ON" else "OFF · Manual")
                pump_high_rh_warn = (pump_ov == "Pump ON") and (rh > 92.0)
                ctrl_hdr_txt = "Manual override active" if is_manual else "Crate is looking after itself"
                ctrl_hdr_bg = "#FEF3C7" if is_manual else gt_green["tint"]
                ctrl_hdr_fg = "#92400E" if is_manual else gt_green["text"]
                ctrl_hdr_bd = "#FDE68A" if is_manual else gt_green["border"]

                st.markdown(
                    f'<div style="display:flex; justify-content:space-between; align-items:center; gap:8px; flex-wrap:wrap; margin-bottom:10px;">'
                    f'<div class="farmer-eyebrow" style="margin-bottom:0; font-size:13px; color:#334155; white-space:nowrap;">Control Panel</div>'
                    f'<span style="font-size:13px; font-weight:700; padding:2px 9px; border-radius:999px; white-space:nowrap; '
                    f'background:{ctrl_hdr_bg}; color:{ctrl_hdr_fg}; border:1px solid {ctrl_hdr_bd};">{ctrl_hdr_txt}</span>'
                    f'</div>',
                    unsafe_allow_html=True,
                )

                # Row 1: Fan
                fr_l, fr_r = st.columns([1.05, 1.05], gap="small", vertical_alignment="center")
                fr_l.markdown(
                    f'<div style="font-size:0.86rem; font-weight:700; color:#0F172A;">Fan</div>'
                    f'<div style="font-family:\'JetBrains Mono\',monospace; font-size:0.78rem; color:#475569; margin-top:2px;">{fan_state_txt}</div>',
                    unsafe_allow_html=True,
                )
                with fr_r:
                    with st.popover("Fan Control", use_container_width=True):
                        is_fan_manual = fan_ov != "Auto"
                        fan_mode_tag = "Auto" if not is_fan_manual else f"Manual ({fan_ov})"
                        st.markdown(f"**Fan Backup:** `{fan_mode_tag}`")
                        fan_mode_choice = st.radio(
                            "Fan control mode",
                            ["Auto", "Manual"],
                            index=1 if is_fan_manual else 0,
                            horizontal=True,
                            label_visibility="collapsed",
                            key=f"fan_mode_radio_{crate_key_slug}",
                        )
                        cur_slider_val = 60 if fan_pct_num is None else fan_pct_num
                        slider_val = st.slider(
                            "Fan speed (%)",
                            0, 100,
                            value=int(cur_slider_val),
                            step=5,
                            disabled=(fan_mode_choice == "Auto"),
                            key=f"fan_speed_slider_{crate_key_slug}",
                        )
                        new_fan_ov = "Auto" if fan_mode_choice == "Auto" else f"{int(slider_val)}%"
                        if new_fan_ov != fan_ov:
                            st.session_state.farmer_fan_override[active_idx] = new_fan_ov
                            st.rerun()
                        if fan_mode_choice == "Manual":
                            st.caption(f"Fan locked to **{int(slider_val)}%**. Freshness monitoring continues.")
                        else:
                            st.caption("Managed automatically by the crate.")

                if pump_high_rh_warn:
                    st.markdown(
                        '<div style="font-size:0.74rem; font-weight:700; color:#92400E; background:#FEF3C7; border:1px solid #FDE68A; border-radius:8px; padding:5px 9px; line-height:1.35;">'
                        'RH &gt;92% — prolonged pumping may cause condensation.</div>',
                        unsafe_allow_html=True,
                    )

                # Anchored bottom row: Water Pump Control
                with st.container(key="farmer_bento_foot_0"):
                    pr_l, pr_r = st.columns([1.05, 1.05], gap="small", vertical_alignment="center")
                    pr_l.markdown(
                        f'<div style="font-size:0.86rem; font-weight:700; color:#0F172A;">Water Pump</div>'
                        f'<div style="font-family:\'JetBrains Mono\',monospace; font-size:0.78rem; color:#475569; margin-top:2px;">{pump_state_txt}</div>',
                        unsafe_allow_html=True,
                    )
                    with pr_r:
                        pump_btn_lbl = "Pump Control !" if pump_high_rh_warn else "Pump Control"
                        with st.popover(pump_btn_lbl, use_container_width=True):
                            pump_mode_tag = "Auto" if pump_ov == "Auto" else f"Manual ({pump_ov})"
                            st.markdown(f"**Pump Backup:** `{pump_mode_tag}`")
                            pump_opts = ["Auto", "Pump ON", "Pump OFF"]
                            pump_choice = st.radio(
                                "Pump backup mode",
                                pump_opts,
                                index=pump_opts.index(pump_ov) if pump_ov in pump_opts else 0,
                                horizontal=True,
                                label_visibility="collapsed",
                                key=f"pump_radio_inline_{crate_key_slug}",
                            )
                            if pump_choice != pump_ov:
                                st.session_state.farmer_pump_override[active_idx] = pump_choice
                                st.rerun()
                            if st.button("Pump 30s", key=f"pump_pulse_inline_{crate_key_slug}", use_container_width=True):
                                now_ts = datetime.now().strftime("%H:%M:%S")
                                st.session_state.farmer_pump_last_pulse_sec[active_idx] = 30
                                st.session_state.farmer_pump_last_pulse_at[active_idx] = now_ts
                                pulse_sec_val, pulse_at_val = 30, now_ts
                                st.toast(f"{sel['crate_id']}: 30 s pump pulse triggered at {now_ts}")
                            if pump_high_rh_warn:
                                st.warning("RH >92% — prolonged pumping may cause condensation or mold.")
                            if pulse_at_val:
                                st.caption(f"Last manual pulse: **30 s** at `{pulse_at_val}`.")
                            st.caption("Pump guardrail triggers automatically above 92% RH.")

        # Card 2: MAINTENANCE PANEL (Water tank + KMnO4 filter + Battery 6-month cycle)
        with b2:
            with st.container(border=True, key="farmer_bento_1"):
                maint_status = next_action(ctx_live)
                maint_ok = maint_status.startswith("All good")
                maint_bg = gt_green["tint"] if maint_ok else "#FEF3C7"
                maint_fg = gt_green["text"] if maint_ok else "#92400E"
                maint_bd = gt_green["border"] if maint_ok else "#FDE68A"
                w_col = "#DC2626" if water_pct < 10 else ("#D97706" if water_pct < 25 else gt_green["primary"])
                s_col = "#DC2626" if scrubber_pct < 10 else ("#D97706" if scrubber_pct < 25 else gt_green["accent"])

                # 6-month (180-day) battery replacement lifecycle estimate
                batt_cycle_days = 180.0
                batt_rep_at = st.session_state.get("farmer_battery_replaced_at", {}).get(active_idx)
                if batt_rep_at:
                    try:
                        elapsed_d = max(0.0, (datetime.now() - datetime.fromisoformat(batt_rep_at)).total_seconds() / 86400.0)
                    except Exception:  # noqa: BLE001
                        elapsed_d = 0.0
                else:
                    # Estimate from active batch elapsed days (or small initial wear in Demo Data)
                    elapsed_d = float(ctx.get("step", 0)) * 0.5 if is_demo_page else 0.0
                batt_days_left = max(0.0, batt_cycle_days - elapsed_d)
                batt_life_pct = int(max(0, min(100, round((batt_days_left / batt_cycle_days) * 100.0))))
                b_col = "#DC2626" if batt_life_pct < 10 else ("#D97706" if batt_life_pct < 25 else gt_green["primary"])

                st.markdown(
                    f'<div><div style="display:flex; justify-content:space-between; align-items:center; gap:6px; flex-wrap:nowrap;">'
                    f'<div class="farmer-eyebrow" style="margin-bottom:0; font-size:13px; color:#334155; display:flex; align-items:center; white-space:nowrap;">Maintenance<span class="est-pill">Est.</span></div>'
                    f'<span style="font-size:13px; font-weight:700; padding:2px 9px; border-radius:999px; white-space:nowrap; '
                    f'background:{maint_bg}; color:{maint_fg}; border:1px solid {maint_bd};">{maint_status}</span>'
                    f'</div>'
                    f'<div class="care-row" style="margin-top:10px;"><div class="care-head" style="font-size:13px; color:#334155;"><span>Water tank</span><span style="color:{gt_green["text"]}; font-family:\'JetBrains Mono\',monospace;">{water_pct}% · ~{water_days_left:.1f} d</span></div>'
                    f'<div class="care-track" style="background:#E5ECE8;"><div class="care-fill" style="width:{water_pct}%; background:{w_col};"></div></div></div>'
                    f'<div class="care-row"><div class="care-head" style="font-size:13px; color:#334155;"><span>Battery (6-month)</span><span style="color:{gt_green["text"]}; font-family:\'JetBrains Mono\',monospace;">{batt_life_pct}% · ~{batt_days_left:.0f} d</span></div>'
                    f'<div class="care-track" style="background:#E5ECE8;"><div class="care-fill" style="width:{batt_life_pct}%; background:{b_col};"></div></div></div>'
                    f'</div>',
                    unsafe_allow_html=True,
                )
                with st.container(key="farmer_bento_foot_1"):
                    with st.popover("Maintenance", use_container_width=True):
                        st.markdown(f"**{sel['crate_id']} · Maintenance Resets**")
                        if st.button("Refilled Water", key=f"refill_water_{crate_key_slug}", use_container_width=True):
                            now_iso = datetime.now().isoformat(timespec="seconds")
                            st.session_state.farmer_water_refilled_at[active_idx] = now_iso
                            st.toast(f"{sel['crate_id']}: Water tank reset to 100% ({now_iso[11:]})")
                            st.rerun()
                        if st.button("Replaced Battery (6 months)", key=f"replace_batt_{crate_key_slug}", use_container_width=True):
                            now_iso = datetime.now().isoformat(timespec="seconds")
                            st.session_state.farmer_battery_replaced_at[active_idx] = now_iso
                            st.toast(f"{sel['crate_id']}: Battery 6-month timer reset to 100% ({now_iso[11:]})")
                            st.rerun()
                        st.caption("Resets the data-driven estimate timer (Water & 6-month battery cycle).")

        # Card 3: SOLAR POWER (Solar panel ON/OFF & live charging detection)
        with b3:
            with st.container(border=True, key="farmer_bento_2"):
                sol_chg = ctx.get("solar_charging")
                batt_live = ctx.get("battery_pct")

                if sol_chg is True:
                    sol_hdr_txt = "Solar ON · Charging"
                    sol_hdr_bg, sol_hdr_fg, sol_hdr_bd = gt_green["tint"], gt_green["text"], gt_green["border"]
                    sol_panel_txt = "ON"
                    sol_panel_col = gt_green["text"]
                    sol_chg_txt = "Charging battery"
                    sol_chg_col = gt_green["text"]
                elif sol_chg is False:
                    sol_hdr_txt = "Solar OFF · On battery"
                    sol_hdr_bg, sol_hdr_fg, sol_hdr_bd = "#FEF3C7", "#92400E", "#FDE68A"
                    sol_panel_txt = "OFF"
                    sol_panel_col = "#92400E"
                    sol_chg_txt = "Not charging"
                    sol_chg_col = "#64748B"
                else:
                    sol_hdr_txt = "Standby · Sensor pending"
                    sol_hdr_bg, sol_hdr_fg, sol_hdr_bd = "#F1F5F9", "#475569", "#CBD5E1"
                    sol_panel_txt = "Waiting for sensor"
                    sol_panel_col = "#64748B"
                    sol_chg_txt = "Waiting for sensor"
                    sol_chg_col = "#64748B"

                st.markdown(
                    f'<div><div style="display:flex; justify-content:space-between; align-items:center; gap:6px; flex-wrap:nowrap;">'
                    f'<div class="farmer-eyebrow" style="margin-bottom:0; font-size:13px; color:#334155; white-space:nowrap;">Solar Power</div>'
                    f'<span style="font-size:13px; font-weight:700; padding:2px 9px; border-radius:999px; white-space:nowrap; '
                    f'background:{sol_hdr_bg}; color:{sol_hdr_fg}; border:1px solid {sol_hdr_bd};">{sol_hdr_txt}</span>'
                    f'</div>'
                    f'<div class="care-row" style="margin-top:12px;">'
                    f'<div class="care-head" style="font-size:13px; color:#334155;"><span>Solar panel</span><span style="color:{sol_panel_col}; font-weight:700;">{sol_panel_txt}</span></div>'
                    f'</div>'
                    f'<div class="care-row" style="margin-top:12px;">'
                    f'<div class="care-head" style="font-size:13px; color:#334155;"><span>Charging status</span><span style="color:{sol_chg_col}; font-weight:700;">{sol_chg_txt}</span></div>'
                    f'</div></div>',
                    unsafe_allow_html=True,
                )
                with st.container(key="farmer_bento_foot_2"):
                    with st.popover("ESP32 Payload", use_container_width=True):
                        esp_payload = {
                            "crate_id": sel["crate_id"],
                            "batch_id": str(ctx["batch"]),
                            "mode": "manual" if is_manual else "ml_auto",
                            "fan_pct": fan_pct_num if fan_pct_num is not None else "auto",
                            "pump_state": pump_ov.lower().replace(" ", "_"),
                            "solar_charging": sol_chg,
                            "battery_pct": batt_live,
                            "updated_at": pulse_at_val or datetime.now().strftime("%H:%M:%S"),
                        }
                        st.json(esp_payload)
                        st.caption("UI preview — connect Supabase device_commands for two-way remote actuation.")

    # --- Full-Width EST. CRATE VALUE & NET GAIN Card (directly above EARNINGS, matching width) ---
    st.write("")
    roi_help_tip = (
        f"Gross gain RM {farmer_roi['gross_benefit_batch']:.2f} − OPEX RM {farmer_roi['opex_per_batch']:.2f}/batch · "
        f"{sel['weight_kg']:.1f} kg {sel['crop_short']} (RM {farmer_roi['p_batch_achieved']:.2f}/kg). Click for full formula."
    )
    with st.container(border=True, key="farmer_roi_card"):
        net_gain = farmer_roi["net_protected_gain_batch"]
        gross_gain = farmer_roi["gross_benefit_batch"]
        opex_batch = farmer_roi["opex_per_batch"]
        gain_bg = gt_green["tint"] if net_gain >= 0 else "#FEE2E2"
        gain_fg = gt_green["text"] if net_gain >= 0 else "#B91C1C"
        gain_bd = gt_green["border"] if net_gain >= 0 else "#FCA5A5"
        gain_sign = "+" if net_gain >= 0 else "-"
        gain_pill_txt = (
            f"{gain_sign}RM {abs(net_gain):.2f} net vs ambient "
            f"(RM {gross_gain:.2f} − RM {opex_batch:.2f} OPEX)"
        )
        open_val = max(0.0, float(farmer_roi["open_crate_rev_batch"]))
        agro_val = max(0.0, float(farmer_roi["est_crate_value_batch"]))
        max_bar_val = max(open_val, agro_val, 1.0)
        open_bar_pct = int(round((open_val / max_bar_val) * 100.0))
        agro_bar_pct = int(round((agro_val / max_bar_val) * 100.0))
        if is_demo_page:
            roi_telemetry_src = "Demo showcase dataset"
        elif st.session_state.get("_is_preview_data"):
            roi_telemetry_src = "Local preview dataset (awaiting ESP32 Supabase)"
        elif st.session_state.get("data_source") == SRC_UPLOAD:
            roi_telemetry_src = "Uploaded CSV/JSON trial file"
        else:
            roi_telemetry_src = "Live Supabase (public.readings)"
        roi_source_note = (
            f"Data source: FAMA Malaysia price reference ({preset['fama_range']}) · "
            f"Telemetry: {roi_telemetry_src}"
        )

        fh_l, fh_r = st.columns([0.94, 0.06], vertical_alignment="center")
        fh_l.markdown(
            '<div class="farmer-eyebrow" style="margin-bottom:0; font-size:13px; color:#334155;">Est. Crate Value &amp; Net Gain</div>',
            unsafe_allow_html=True,
        )
        if fh_r.button("?", key="roi_help_farmer_batch", help=roi_help_tip):
            show_farmer_roi_dialog(farmer_roi, sel["crate_id"], sel["crop_short"])

        if crate_is_empty:
            st.markdown(
                f'<div style="font-family:\'JetBrains Mono\',monospace; font-size:2.05rem; font-weight:800; color:#475569; line-height:1.1; margin-top:4px;">--</div>'
                f'<div style="font-size:13px; color:#475569; margin-top:6px;">No active batch in crate</div>'
                f'<div style="font-size:13px; color:#64748B; margin-top:12px; padding-top:8px; border-top:1px solid #EEF2EF;">{roi_source_note}</div>',
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                f'<div style="display:grid; grid-template-columns:0.42fr 0.58fr; gap:24px; align-items:center; margin-top:6px;">'
                f'<div>'
                f'<div style="font-family:\'JetBrains Mono\',monospace; font-variant-numeric:tabular-nums; font-size:2.2rem; font-weight:800; color:#0F172A; line-height:1.08;">RM {agro_val:.2f}</div>'
                f'<div class="micro-roi-gain" style="margin-top:8px; font-size:13px; padding:5px 12px; background:{gain_bg}; color:{gain_fg}; border:1px solid {gain_bd};">'
                f'{gain_pill_txt}</div>'
                f'</div>'
                f'<div style="border-left:1px solid #E2E8E4; padding-left:22px; display:flex; flex-direction:column; gap:10px;">'
                f'<div><div style="display:flex; justify-content:space-between; font-size:13px; font-weight:700; color:#475569; margin-bottom:4px;">'
                f'<span>Ambient</span><span style="font-family:\'JetBrains Mono\',monospace;">RM {open_val:.2f}</span></div>'
                f'<div style="width:100%; height:8px; background:#E5ECE8; border-radius:999px; overflow:hidden;">'
                f'<div class="care-fill" style="width:{open_bar_pct}%; height:100%; background:#CBD5E1; border-radius:999px;"></div></div></div>'
                f'<div><div style="display:flex; justify-content:space-between; font-size:13px; font-weight:700; color:{gt_green["text"]}; margin-bottom:4px;">'
                f'<span>AgroCool</span><span style="font-family:\'JetBrains Mono\',monospace;">RM {agro_val:.2f}</span></div>'
                f'<div style="width:100%; height:8px; background:#E5ECE8; border-radius:999px; overflow:hidden;">'
                f'<div class="care-fill" style="width:{agro_bar_pct}%; height:100%; background:{gt_green["primary"]}; border-radius:999px;"></div></div></div>'
                f'</div></div>'
                f'<div style="font-size:13px; color:#64748B; margin-top:12px; padding-top:8px; border-top:1px solid #EEF2EF;">{roi_source_note}</div>',
                unsafe_allow_html=True,
            )

    # --- Section E: Full-Width EARNINGS Card (Farmer Mode) ---
    st.write("")
    sales_list = list(st.session_state.get(sales_state_key, []))
    total_earned = sum(float(s["amount_rm"]) for s in sales_list)
    n_sold = len(sales_list)
    batch_word = "batch" if n_sold == 1 else "batches"

    with st.container(border=True, key="farmer_earnings_card"):
        st.markdown(
            '<div class="farmer-eyebrow" style="margin-bottom:8px; font-size:13px; color:#334155;">Earnings</div>',
            unsafe_allow_html=True,
        )
        e_left, e_right = st.columns([0.38, 0.62], gap="large", vertical_alignment="top")
        with e_left:
            st.markdown(
                f'<div style="font-size:13px; font-weight:700; text-transform:uppercase; letter-spacing:.06em; color:#475569;">Total Earned</div>'
                f'<div style="font-family:\'JetBrains Mono\',monospace; font-variant-numeric:tabular-nums; font-size:2.15rem; font-weight:800; color:#0F172A; line-height:1.1; margin-top:4px;">RM {total_earned:,.2f}</div>'
                f'<div style="font-size:13px; color:#475569; margin:4px 0 14px 0;">from {n_sold} {batch_word}</div>',
                unsafe_allow_html=True,
            )
            if st.button(
                "Mark batch as sold",
                key=f"mark_sold_btn_{sales_state_key}_{active_idx}",
                disabled=crate_is_empty,
                use_container_width=True,
            ):
                show_mark_sold_dialog(
                    active_idx=active_idx,
                    crate_id=sel["crate_id"],
                    batch_id=str(ctx["batch"]),
                    fruit=sel["crop_short"],
                    weight_kg=float(sel["weight_kg"]),
                    grade_at_sale=grade,
                    estimated_value_rm=float(farmer_roi["est_crate_value_batch"]),
                    sales_state_key=sales_state_key,
                    empty_state_key=empty_state_key,
                    page_mode=page_mode,
                )
            if crate_is_empty:
                st.caption("No active batch")

            # Compact Sales Log below "Mark batch as sold" / "No active batch" with Edit & Delete icons
            if sales_list:
                st.markdown(
                    '<div style="font-size:13px; font-weight:700; color:#334155; margin:12px 0 6px 0; padding-top:10px; border-top:1px solid #E2E8E4;">Sales log</div>',
                    unsafe_allow_html=True,
                )
                for s_idx in range(len(sales_list) - 1, -1, -1):
                    rec = sales_list[s_idx]
                    raw_dt = str(rec.get("sold_at", ""))
                    try:
                        dt_disp = datetime.fromisoformat(raw_dt).strftime("%d %b %Y")
                    except Exception:  # noqa: BLE001
                        dt_disp = raw_dt[:10] if raw_dt else "--"
                    kg_disp = float(rec.get("weight_kg", 0.0))
                    amt_disp = float(rec.get("amount_rm", 0.0))
                    r_info, r_edit, r_del = st.columns([3.4, 0.55, 0.55], gap="small", vertical_alignment="center")
                    r_info.markdown(
                        f'<div style="font-size:13px; color:#0F172A; line-height:1.35;">'
                        f'<span style="color:#475569;">{dt_disp}</span> · '
                        f'<span>{kg_disp:.1f} kg</span> · '
                        f'<strong style="font-family:\'JetBrains Mono\',monospace;">RM {amt_disp:,.2f}</strong>'
                        f'</div>',
                        unsafe_allow_html=True,
                    )
                    with r_edit:
                        with st.container(key=f"sale_edit_{sales_state_key}_{s_idx}"):
                            if st.button("", icon=":material/edit:", key=f"btn_sale_edit_{sales_state_key}_{s_idx}", help="Edit amount"):
                                show_edit_sale_dialog(s_idx, sales_state_key=sales_state_key)
                    with r_del:
                        with st.container(key=f"sale_del_{sales_state_key}_{s_idx}"):
                            if st.button("", icon=":material/delete:", key=f"btn_sale_del_{sales_state_key}_{s_idx}", help="Delete record"):
                                updated_sales = [x for j, x in enumerate(sales_list) if j != s_idx]
                                st.session_state[sales_state_key] = updated_sales
                                st.session_state._sale_toast_msg = "Sale record deleted"
                                st.rerun()

        with e_right:
            if not sales_list:
                st.markdown(
                    '<div style="height:175px; display:flex; align-items:center; justify-content:center; '
                    'background:#F8FAF9; border:1px dashed #CBD5E1; border-radius:12px; color:#475569; font-size:14px; font-weight:600; text-align:center; padding:16px;">'
                    'No sales yet. Your earnings will appear here.</div>',
                    unsafe_allow_html=True,
                )
            else:
                labels = [f"#{i + 1} · {s['batch_id']}" for i, s in enumerate(sales_list)]
                amounts = [float(s["amount_rm"]) for s in sales_list]
                cum_totals = list(np.cumsum(amounts))
                fig_e = go.Figure()
                fig_e.add_trace(
                    go.Bar(
                        x=labels,
                        y=amounts,
                        name="Batch sale (RM)",
                        marker_color="#15803D",
                        text=[f"RM {v:,.2f}" for v in amounts],
                        textposition="outside",
                        textfont=dict(size=13, color="#0F172A"),
                        cliponaxis=False,
                    )
                )
                fig_e.add_trace(
                    go.Scatter(
                        x=labels,
                        y=cum_totals,
                        name="Cumulative (RM)",
                        mode="lines+markers",
                        line=dict(color="#0F766E", width=2.5),
                        marker=dict(size=7, color="#0F766E"),
                    )
                )
                max_y = max(cum_totals) if cum_totals else 10.0
                fig_e.update_layout(
                    template="plotly_white",
                    paper_bgcolor="#FFFFFF",
                    plot_bgcolor="#FFFFFF",
                    height=220,
                    margin=dict(l=46, r=16, t=34, b=36),
                    font=dict(family="Plus Jakarta Sans, sans-serif", size=13, color="#334155"),
                    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0, font=dict(size=13)),
                    yaxis=dict(range=[0, max_y * 1.22], gridcolor="#EEF2EF", zeroline=False, tickprefix="RM "),
                    xaxis=dict(showgrid=False, zeroline=False),
                )
                st.plotly_chart(fig_e, width="stretch", config={"displayModeBar": False}, key="farmer_earnings_chart")
            if is_preview_data:
                st.caption("Preview data")

    # D3: Centered footer slogan (exact wording, no full stop, "grow the profit" bold)
    st.markdown(
        '<div class="farmer-footer-slogan">Chill the harvest, <strong>grow the profit</strong></div>',
        unsafe_allow_html=True,
    )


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


_SVG = {
    "thermometer": '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#0284C7" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="M14 14.76V3.5a2.5 2.5 0 0 0-5 0v11.26a4.5 4.5 0 1 0 5 0z"/></svg>',
    "wind": '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#0284C7" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="M9.59 4.59A2 2 0 1 1 11 8H2m10.59 11.41A2 2 0 1 0 14 16H2m15.73-8.27A2.5 2.5 0 1 1 19.5 12H2"/></svg>',
    "leaf": '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#15803D" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="M11 20A7 7 0 0 1 9.8 6.1C15.5 5 17 4.48 19 2c1 2 2 4.18 2 8 0 5.5-4.78 10-10 10z"/><path d="M2 21c0-3 1.85-5.36 5.08-6C9.5 14.52 12 13 13 12"/></svg>',
    "droplet": '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#A21CAF" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="M12 2.69l5.66 5.66a8 8 0 1 1-11.31 0z"/></svg>',
    "dollar": '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#15803D" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><line x1="12" y1="1" x2="12" y2="23"/><path d="M17 5H9.5a3.5 3.5 0 0 0 0 7h5a3.5 3.5 0 0 1 0 7H6"/></svg>',
    "clock": '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#A21CAF" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/></svg>',
    "target": '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#15803D" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><circle cx="12" cy="12" r="6"/><circle cx="12" cy="12" r="2"/></svg>',
    "cpu": '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#0284C7" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><rect x="4" y="4" width="16" height="16" rx="2"/><rect x="9" y="9" width="6" height="6"/><line x1="9" y1="1" x2="9" y2="4"/><line x1="15" y1="1" x2="15" y2="4"/><line x1="9" y1="20" x2="9" y2="23"/><line x1="15" y1="20" x2="15" y2="23"/></svg>',
}


def _render_physics_kpis(
    sim: BoxSimulationResult,
    weights: dict,
    ctx: dict,
    *,
    drip_ml_hr: float | None = None,
) -> tuple[float, str, float]:
    """Render the 4 plain-English physics-coupled KPI cards with technical details in '?' tooltips."""
    elapsed_h = ctx["thermal"] / max(ctx["temp"], 1.0)
    sim_thermal = sim.t_chamber_c * elapsed_h
    sim_rem = predict_hours(weights, sim.t_chamber_c, sim.rh_chamber_pct, sim.eff_gas_ppm, sim_thermal)
    unscrubbed_rem = predict_hours(weights, sim.t_chamber_c, sim.rh_chamber_pct, ctx["gas"], sim_thermal)
    scrub_gain_h = max(0.0, sim_rem - unscrubbed_rem)
    sim_grade = classify_grade(sim_rem)
    t_cls = "badge-green" if sim.t_chamber_c <= 26.5 else ("badge-amber" if sim.t_chamber_c <= 29.0 else "badge-red")
    rh_ok = 80.0 <= sim.rh_chamber_pct <= 92.0
    disp_drip = float(sim.evap_ml_hr if drip_ml_hr is None else drip_ml_hr)

    # Card 1: PREDICTED BOX TEMP
    cool_drop_box = max(0.0, sim.t_amb_c - sim.t_chamber_c)
    box_badge = (
        f"↓ {cool_drop_box:.1f} °C cooler than {sim.t_amb_c:.0f} °C outside"
        if sim.t_chamber_c <= sim.t_amb_c
        else f"↑ {sim.t_chamber_c - sim.t_amb_c:.1f} °C above {sim.t_amb_c:.0f} °C outside"
    )
    tip_box = (
        f"Modeled steady-state chamber air temperature under the Simulate Weather ambient assumption "
        f"({sim.t_amb_c:.1f} °C / {sim.rh_amb_pct:.0f}% RH). Distinct from raw live ESP32 sensor readings."
    )

    # Card 2: COLD AIR FROM COOLER + mini horizontal cooling-range scale bar
    drop_sup = max(0.0, sim.t_amb_c - sim.t_supply_c)
    past_wb = sim.t_wb_c - sim.t_supply_c
    if past_wb > 0.05:
        sup_badge = f"↓ {drop_sup:.1f} °C drop · {past_wb:.1f} °C past fan limit"
    else:
        sup_badge = f"↓ {drop_sup:.1f} °C drop · Normal evaporative cooling range"

    span = max(0.5, sim.t_amb_c - sim.t_dp_c)
    wb_pct = min(90.0, max(10.0, ((sim.t_amb_c - sim.t_wb_c) / span) * 100.0))
    sup_pct = min(98.0, max(2.0, ((sim.t_amb_c - sim.t_supply_c) / span) * 100.0))
    dot_col = "#15803D" if past_wb > 0.05 else "#0F766E"
    cooling_bar_html = (
        f'<div class="cool-scale-wrap">'
        f'<div class="cool-scale-bar">'
        f'<div class="cool-scale-wb" style="left:{wb_pct:.1f}%;" title="Normal cooler limit (Wet-bulb {sim.t_wb_c:.1f}°C)"></div>'
        f'<div class="cool-scale-dot" style="left:{sup_pct:.1f}%; background:{dot_col};" title="Cooler out ({sim.t_supply_c:.1f}°C)"></div>'
        f'</div>'
        f'<div class="cool-scale-labels">'
        f'<span>Out {sim.t_amb_c:.0f}°</span>'
        f'<span>Normal {sim.t_wb_c:.1f}°</span>'
        f'<span style="color:{dot_col};">Cooler {sim.t_supply_c:.1f}°</span>'
        f'<span>Limit {sim.t_dp_c:.1f}°</span>'
        f'</div></div>'
    )
    tip_sup = (
        f"Wet-bulb (WB {sim.t_wb_c:.1f}°C): lowest temp a normal evaporative fan reaches. "
        f"Dew-point (DP {sim.t_dp_c:.1f}°C): physical condensation limit without a compressor. "
        f"ε_wb = {sim.eps_wb * 100:.0f}% means ({sim.t_amb_c:.1f}−{sim.t_supply_c:.1f})/({sim.t_amb_c:.1f}−{sim.t_wb_c:.1f}) — theoretical 1-D steady-state upper bound."
    )

    # Card 3: HUMIDITY & FRESHNESS
    purge_on = compute_gas_purge_active(float(ctx["gas"]))
    scrub_sub = (
        "Active fan gas-purge: <strong>Purging</strong> (≥250 ppm → fan boosted)"
        if purge_on
        else "Active fan gas-purge: <strong>Standby</strong> (optimal cooling)"
    )
    tip_rh = (
        f"Edge-AI Ridge shelf-life prediction using simulated chamber temp ({sim.t_chamber_c:.1f}°C), RH ({sim.rh_chamber_pct:.1f}%), "
        f"and active fan gas-purge ventilation ({ctx['gas']:.0f}→{sim.eff_gas_ppm:.0f} ppm)."
    )

    # Card 4: COOLING & CONSUMABLES
    cons_pills_html = (
        f'<div class="kpi-pill-row">'
        f'<span class="kpi-badge badge-teal">Tank {ctx["water_pct"]}% est.</span>'
        f'<span class="kpi-badge {"badge-amber" if purge_on else "badge-green"}">Fan purge: {"Active" if purge_on else "Standby"}</span>'
        f'</div>'
    )
    tip_cool = (
        f"Net sensible cooling delivered to the produce chamber: ṁ_prod · c_p · (T_box − T_supply) = {sim.q_cooling_w:.1f} W "
        f"(balances conduction + respiration + fan heat; distinct from total latent evaporation). "
        f"Tank % is a usage-rate estimate resettable in Farmer Mode → Maintenance."
    )

    cards = [
        render_kpi_card(
            label="Predicted box temp",
            value_html=f"{sim.t_chamber_c:.1f} °C",
            badge_text=box_badge,
            badge_cls=t_cls,
            icon=_SVG["thermometer"],
            icon_bg="#CCFBF1",
            tooltip=tip_box,
            subtitle_html="Simulated air temperature around produce",
            animate_now=False,
            stagger_idx=0,
        ),
        render_kpi_card(
            label="Cold air from cooler",
            value_html=f"{sim.t_supply_c:.1f} °C",
            badge_text=sup_badge,
            badge_cls="badge-teal",
            icon=_SVG["wind"],
            icon_bg="#CCFBF1",
            tooltip=tip_sup,
            extra_html=cooling_bar_html,
            animate_now=False,
            stagger_idx=1,
        ),
        render_kpi_card(
            label="Humidity & freshness",
            value_html=f"{sim.rh_chamber_pct:.1f}% RH",
            badge_text=f"Grade {sim_grade} · {sim_rem:.1f} h left",
            badge_cls="badge-green" if (rh_ok and sim_grade == "A") else "badge-amber",
            icon=_SVG["leaf"],
            icon_bg="#DCFCE7",
            tooltip=tip_rh,
            subtitle_html=scrub_sub,
            animate_now=False,
            stagger_idx=2,
        ),
        render_kpi_card(
            label="Cooling & consumables",
            value_html=f'{sim.q_cooling_w:.1f} W<span class="kpi-value-tag">net cooling</span>',
            badge_html=cons_pills_html,
            icon=_SVG["droplet"],
            icon_bg="#DCFCE7",
            tooltip=tip_cool,
            subtitle_html=f"Core evaporation: <strong>{sim.evap_ml_hr:.1f} mL/h</strong> (physics est.)",
            animate_now=False,
            stagger_idx=3,
        ),
    ]
    st.markdown("".join(cards), unsafe_allow_html=True)
    return sim_rem, sim_grade, scrub_gain_h


def _render_heat_balance_table(cfg: BoxSimulationConfig, sim: BoxSimulationResult, scrub_gain_h: float = 0.0) -> None:
    """Display transparent wall-by-wall U-values, heat gains, active fan ethylene purge & hydraulic diagnostics in a word-wrapping HTML table."""
    n_plates = cfg.n_wet_channels + cfg.n_dry_channels + 1
    is_proto = cfg.insulation_mode == "prototype_composite"
    rows = [
        (
            "4 Side walls (insulated)",
            (
                f"{cfg.xpe_foil_mm:.0f} mm XPE + {cfg.coir_mm:.0f} mm coir + {cfg.coroplast_mm:.0f} mm coroplast = {cfg.wall_insul_mm:.0f} mm"
                if is_proto
                else f"{cfg.wall_insul_mm:.0f} mm wall insulation (k={cfg.wall_insul_k:.3f} W/m·K)"
            ),
            f"{sim.u_side_wm2k:.3f}",
            f"{sim.ua_sides_wk:.3f}",
            f"{sim.q_sides_w:.2f}",
            False,
        ),
        (
            "Bottom floor (insulated)",
            (
                f"{cfg.wall_insul_mm:.0f} mm composite — same stack as side walls"
                if is_proto
                else f"{cfg.wall_insul_mm:.0f} mm floor insulation — same stack as side walls"
            ),
            f"{sim.u_bottom_wm2k:.3f}",
            f"{sim.ua_bottom_wk:.3f}",
            f"{sim.q_bottom_w:.2f}",
            False,
        ),
        (
            "Top lid",
            f"{cfg.lid_hdpe_mm:.0f} mm HDPE + {cfg.lid_insul_mm:.0f} mm {'XPE foil' if is_proto else 'lid insulation'}",
            f"{sim.u_lid_wm2k:.3f}",
            f"{sim.ua_lid_wk:.3f}",
            f"{sim.q_lid_w:.2f}",
            False,
        ),
        (
            f"Produce respiration ({cfg.produce_kg:.1f} kg)",
            f"Q10 = {cfg.q10_resp:.1f} Arrhenius scaling at {sim.t_chamber_c:.1f} °C",
            "—",
            "—",
            f"{sim.q_resp_w:.2f}",
            False,
        ),
        (
            "Fans & external electronics",
            f"{cfg.n_fans} × {cfg.fan_model} ({sim.total_fan_watts:.1f} W) · ESP32/regulator outside lid (~{cfg.electronics_watts:.2f} W internal sensors)",
            "—",
            "—",
            f"{sim.q_elec_w:.2f}",
            False,
        ),
        (
            "Active fan ethylene gas-purge",
            f"ML fan boost ≥{GAS_PURGE_MIN_FAN_PCT}% PWM at ≥{GAS_PURGE_ON_PPM:.0f} ppm gas; returns to optimal cooling ≤{GAS_PURGE_OFF_PPM:.0f} ppm (−{sim.scrubber_gas_reduction_pct:.0f}% ventilation dilution)",
            "—",
            "—",
            "0.00",
            False,
        ),
        (
            "TOTAL COOLING LOAD = M-CYCLE COOLING",
            (
                f"{n_plates}×{cfg.plate_thick_mm:.1f} mm Al ({cfg.n_wet_channels}W/{cfg.n_dry_channels}D, {cfg.channel_gap_mm:.1f} mm gap, depth {sim.mcycle_stack_depth_mm:.1f} mm, {sim.total_wetted_area_m2:.2f} m² wet) · "
                f"V̇={sim.v_total_ls:.2f} L/s · ΔP={sim.dp_system_pa:.1f} Pa"
            ),
            "—",
            f"{sim.ua_total_wk:.3f}",
            f"{sim.q_total_load_w:.2f}",
            True,
        ),
    ]

    tr_html = []
    for idx, (comp, spec, u_val, ua_val, q_val, is_tot) in enumerate(rows):
        row_bg = "#F0FDF4" if is_tot else ("#FFFFFF" if idx % 2 == 0 else "#F8FAFC")
        fw = "800" if is_tot else "600"
        border_top = "2px solid #86EFAC" if is_tot else "1px solid #E2E8E4"
        tr_html.append(
            f'<tr style="background:{row_bg}; border-top:{border_top};">'
            f'<td style="padding:10px 12px; font-weight:{fw}; color:#0F172A; white-space:normal; width:24%;">{comp}</td>'
            f'<td style="padding:10px 12px; color:#334155; white-space:normal; word-wrap:break-word; line-height:1.42; width:46%;">{spec}</td>'
            f'<td style="padding:10px 12px; text-align:right; font-family:\'JetBrains Mono\',monospace; font-variant-numeric:tabular-nums; color:#334155; white-space:nowrap;">{u_val}</td>'
            f'<td style="padding:10px 12px; text-align:right; font-family:\'JetBrains Mono\',monospace; font-variant-numeric:tabular-nums; color:#334155; white-space:nowrap;">{ua_val}</td>'
            f'<td style="padding:10px 12px; text-align:right; font-family:\'JetBrains Mono\',monospace; font-variant-numeric:tabular-nums; font-weight:{fw}; color:#0F172A; white-space:nowrap;">{q_val}</td>'
            f'</tr>'
        )

    st.markdown(
        '<div style="background:#FFFFFF; border:1px solid #E2E8E4; border-radius:14px; overflow-x:auto; box-shadow:0 2px 10px rgba(15,23,42,0.03);">'
        '<table style="width:100%; border-collapse:collapse; font-size:0.82rem; text-align:left;">'
        '<thead><tr style="background:#F1F5F3; border-bottom:1px solid #E2E8E4;">'
        '<th style="padding:10px 12px; font-size:0.72rem; font-weight:800; text-transform:uppercase; letter-spacing:.05em; color:#475569;">Component</th>'
        '<th style="padding:10px 12px; font-size:0.72rem; font-weight:800; text-transform:uppercase; letter-spacing:.05em; color:#475569;">Spec</th>'
        '<th style="padding:10px 12px; text-align:right; font-size:0.72rem; font-weight:800; text-transform:uppercase; letter-spacing:.05em; color:#475569; white-space:nowrap;">U-value (W/m²·K)</th>'
        '<th style="padding:10px 12px; text-align:right; font-size:0.72rem; font-weight:800; text-transform:uppercase; letter-spacing:.05em; color:#475569; white-space:nowrap;">UA (W/K)</th>'
        '<th style="padding:10px 12px; text-align:right; font-size:0.72rem; font-weight:800; text-transform:uppercase; letter-spacing:.05em; color:#475569; white-space:nowrap;">Heat load (W)</th>'
        '</tr></thead>'
        f'<tbody>{"".join(tr_html)}</tbody>'
        '</table></div>',
        unsafe_allow_html=True,
    )


def _render_split_sweep_chart(sweep_rows: list[dict[str, float]], sim: BoxSimulationResult, title: str, key_suffix: str) -> None:
    df_sw = pd.DataFrame(sweep_rows)
    best_row = df_sw.loc[df_sw["t_chamber_c"].idxmin()]
    opt_r = int(best_row["r_pct"])
    opt_box = float(best_row["t_chamber_c"])
    conclusion_title = (
        f"Box is coldest ({opt_box:.1f} °C) at {opt_r}% wet exhaust / {100 - opt_r}% cooled air"
    )

    st.markdown(
        f'<div style="font-size:0.95rem; font-weight:800; color:#0F172A; margin-top:4px;">{conclusion_title}</div>'
        f'<div style="font-size:12px; color:#475569; line-height:1.4; min-height:2.2rem; margin:2px 0 4px;">'
        f'Simulated split sweep ({title}). Past the ★ star, too little cold air enters the box so it warms back up.</div>',
        unsafe_allow_html=True,
    )

    fig = go.Figure()
    fig.add_trace(go.Scatter(x=df_sw["r_pct"], y=df_sw["t_chamber_c"], mode="lines+markers", name="Box temp (°C)", line=dict(color=LEAF, width=3), marker=dict(size=6)))
    fig.add_trace(go.Scatter(x=df_sw["r_pct"], y=df_sw["t_supply_c"], mode="lines+markers", name="Cooler air out (°C)", line=dict(color="#0F766E", width=2.5), marker=dict(size=5)))
    fig.add_trace(go.Scatter(x=[best_row["r_pct"]], y=[best_row["t_chamber_c"]], mode="markers", name=f"Optimal r={opt_r}%", marker=dict(size=12, color="#D97706", symbol="star", line=dict(color="#0F172A", width=1))))

    fig.add_hline(y=sim.t_wb_c, line_dash="dot", line_color="#94A3B8", line_width=1.2)
    fig.add_annotation(
        xref="paper", x=0.99, yref="y", y=sim.t_wb_c,
        text=f"Wet-bulb {sim.t_wb_c:.1f} °C",
        showarrow=False, xanchor="right", yanchor="bottom", yshift=4,
        bgcolor="rgba(255,255,255,0.92)", borderpad=3,
        font=dict(size=12, color="#475569"),
    )
    fig.add_hline(y=sim.t_dp_c, line_dash="dash", line_color="#0F766E", line_width=1.2)
    fig.add_annotation(
        xref="paper", x=0.99, yref="y", y=sim.t_dp_c,
        text=f"Dew-point {sim.t_dp_c:.1f} °C",
        showarrow=False, xanchor="right", yanchor="top", yshift=-4,
        bgcolor="rgba(255,255,255,0.92)", borderpad=3,
        font=dict(size=12, color="#0F766E"),
    )

    y_min = min(sim.t_dp_c, float(df_sw["t_supply_c"].min())) - 0.8
    y_max = max(float(df_sw["t_chamber_c"].max()), sim.t_wb_c) + 0.8
    style_plotly(fig, "", "Air sent to wet exhaust r (%)", "Temperature (°C)", height=340, legend=True, right_margin=24)
    fig.update_layout(
        margin=dict(t=48, b=52, l=52, r=24),
        legend=dict(orientation="h", yanchor="bottom", y=1.04, xanchor="left", x=0, font=dict(size=12)),
    )
    fig.update_xaxes(tickvals=[20, 30, 40, 50, 60, 70], ticktext=["20%", "30%", "40%", "50%", "60%", "70%"])
    fig.update_yaxes(range=[y_min, y_max])
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False}, key=f"split_sweep_{key_suffix}")


def _render_axial_profile_chart(sim: BoxSimulationResult, key_suffix: str) -> None:
    drop_c = max(0.0, sim.t_amb_c - sim.t_supply_c)
    conclusion_title = (
        f"Outside air drops {drop_c:.1f} °C ({sim.t_amb_c:.0f} °C → {sim.t_supply_c:.1f} °C) down the M-Cycle core"
    )
    st.markdown(
        f'<div style="font-size:0.95rem; font-weight:800; color:#0F172A; margin-top:4px;">{conclusion_title}</div>'
        f'<div style="font-size:12px; color:#475569; line-height:1.4; min-height:2.2rem; margin:2px 0 4px;">'
        f'Simulated 1-D counterflow profile: dry product air cools going down (teal) against rising wet exhaust (amber).</div>',
        unsafe_allow_html=True,
    )

    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=sim.x_mm, y=sim.t_dry_profile, mode="lines",
        name=f"Air going down (cooled to {sim.t_supply_c:.1f}°C)",
        line=dict(color="#0F766E", width=3),
    ))
    fig.add_trace(go.Scatter(
        x=sim.x_mm, y=sim.t_wet_profile, mode="lines",
        name="Exhaust going up (carries heat out)",
        line=dict(color="#D97706", width=2.5),
    ))
    fig.add_trace(go.Scatter(
        x=sim.x_mm, y=sim.t_surf_profile, mode="lines",
        name="Wet cellulose pad surface",
        line=dict(color=LEAF, width=2, dash="dot"),
        visible="legendonly",
    ))

    fig.add_hline(y=sim.t_wb_c, line_dash="dot", line_color="#94A3B8", line_width=1.2)
    fig.add_annotation(
        xref="paper", x=0.99, yref="y", y=sim.t_wb_c,
        text=f"WB {sim.t_wb_c:.1f} °C",
        showarrow=False, xanchor="right", yanchor="bottom", yshift=4,
        bgcolor="rgba(255,255,255,0.92)", borderpad=3,
        font=dict(size=12, color="#475569"),
    )

    if sim.x_mm and sim.t_dry_profile:
        fig.add_annotation(
            x=sim.x_mm[0], y=sim.t_dry_profile[0],
            text=f"{sim.t_amb_c:.0f}°C in",
            showarrow=False, xanchor="left", yanchor="bottom", xshift=4, yshift=5,
            bgcolor="rgba(255,255,255,0.92)", borderpad=3,
            font=dict(size=12, color="#0F766E"),
        )
        fig.add_annotation(
            x=sim.x_mm[-1], y=sim.t_dry_profile[-1],
            text=f"{sim.t_supply_c:.1f}°C out",
            showarrow=False, xanchor="right", yanchor="top", xshift=-4, yshift=-6,
            bgcolor="rgba(255,255,255,0.92)", borderpad=3,
            font=dict(size=12, color="#0F766E"),
        )

    y_min = min(float(min(sim.t_dry_profile)), float(min(sim.t_wet_profile)), sim.t_wb_c) - 1.0
    y_max = max(float(max(sim.t_dry_profile)), float(max(sim.t_wet_profile)), sim.t_amb_c) + 1.2
    style_plotly(fig, "", "Distance down plate (mm · 0=top fan, max=bottom plenum)", "Temperature (°C)", height=340, legend=True, right_margin=24)
    fig.update_layout(
        margin=dict(t=48, b=52, l=52, r=24),
        legend=dict(orientation="h", yanchor="bottom", y=1.04, xanchor="left", x=0, font=dict(size=12)),
    )
    fig.update_yaxes(range=[y_min, y_max])
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False}, key=f"axial_prof_{key_suffix}")


def _render_ml_machine_monitor(
    cfg: BoxSimulationConfig,
    sim: BoxSimulationResult,
    weights: dict,
    *,
    drip_ml_hr: float | None = None,
    ml_auto: bool = True,
    drip_r2: float | None = None,
    pump_on: bool | None = None,
    pump_on_min: int = 2,
    fan_ml_auto: bool = True,
) -> None:
    """Render unified ML actuator telemetry: Binary ON/OFF water pump (minutes/cycle) + Variable Fan PWM."""
    is_proto = cfg.insulation_mode == "prototype_composite"
    fan_v_rail = 5.0 if is_proto else 12.0
    fan_v_now = fan_v_rail * (float(cfg.fan_speed_pct) / 100.0)
    tank_h = min((cfg.reservoir_liters * 1000.0) / max(sim.evap_ml_hr, 0.5), 999.0)

    if pump_on is None:
        pump_on = compute_pump_on(sim.t_chamber_c, sim.rh_chamber_pct, prev_pump_on=False)

    # Plain-English trigger reason directly from ml/train_controller.py thresholds
    if not ml_auto:
        pump_reason = f"Manual schedule ({pump_on_min} min / 15-min cycle)"
    elif sim.rh_chamber_pct >= PUMP_OFF_MAX_RH_PCT:
        pump_reason = f"Guardrail OFF: RH ≥ {PUMP_OFF_MAX_RH_PCT:.0f}% (mold prevention)"
    elif sim.rh_chamber_pct <= PUMP_DRY_ON_RH_PCT:
        pump_reason = f"Triggered ON: RH ≤ {PUMP_DRY_ON_RH_PCT:.0f}% (dry pad/chamber)"
    elif sim.t_chamber_c >= PUMP_ON_TEMP_C and sim.rh_chamber_pct <= PUMP_ON_MAX_RH_PCT:
        pump_reason = f"Triggered ON: Temp ≥ {PUMP_ON_TEMP_C:.1f} °C & RH ≤ {PUMP_ON_MAX_RH_PCT:.0f}%"
    elif sim.t_chamber_c <= PUMP_OFF_TEMP_C:
        pump_reason = f"Standby OFF: cooled to ≤ {PUMP_OFF_TEMP_C:.1f} °C"
    else:
        pump_reason = f"Hysteresis deadband ({PUMP_OFF_TEMP_C:.1f}–{PUMP_ON_TEMP_C:.1f} °C)"

    eff_on_min = int(pump_on_min) if pump_on else 0
    cycle_min = 15
    duty_pct = (eff_on_min / cycle_min) * 100.0
    fan_model = get_esp32_fan_model()
    fan_r2 = float(fan_model.get("r2", 0.0))

    pump_state_txt = "ON" if pump_on else "OFF"
    pump_badge_txt = "ML Auto · Binary ON/OFF" if ml_auto else "Manual ON/OFF"
    pump_badge_cls = "badge-green" if (ml_auto and pump_on) else ("badge-teal" if ml_auto else "badge-amber")

    shelf_fit_note = (
        f"Shelf-life R² = {weights['r2']:.3f}"
        if weights.get("r2") is not None
        else "Shelf-life: ESP32 firmware baseline (pending field calibration)"
    )
    r2_note = (
        f"ESP32 ML controller: Fan Ridge R² = {fan_r2:.3f} · {shelf_fit_note}"
    )

    pump_cards = [
        render_kpi_card(
            label="Water pump state",
            value_html=pump_state_txt,
            badge_text=pump_badge_txt,
            badge_cls=pump_badge_cls,
            icon=_SVG["droplet"],
            icon_bg="#DCFCE7" if pump_on else "#F1F5F9",
            subtitle_html=pump_reason,
            animate_now=False,
            stagger_idx=0,
        ),
        render_kpi_card(
            label="Pump ON duration",
            value_html=f"{eff_on_min} min / {cycle_min} min",
            badge_text=f"Duty {duty_pct:.0f}% · {'Active' if pump_on else 'Standby'}",
            badge_cls="badge-teal" if pump_on else "badge-slate",
            icon=_SVG["cpu"],
            icon_bg="#CCFBF1",
            subtitle_html="Binary ON/OFF schedule (no mL/min sensor)",
            animate_now=False,
            stagger_idx=1,
        ),
        render_kpi_card(
            label="Fan speed (PWM)",
            value_html=f"{cfg.fan_speed_pct:.0f}%",
            badge_text=f"{fan_v_now:.2f} V eff. · {'ML Ridge' if fan_ml_auto else 'Manual'}",
            badge_cls="badge-green" if fan_ml_auto else "badge-amber",
            icon=_SVG["wind"],
            icon_bg="#DCFCE7",
            subtitle_html=f"Variable speed from Temp, RH & Gas (R² = {fan_r2:.3f})",
            animate_now=False,
            stagger_idx=2,
        ),
        render_kpi_card(
            label="Core evaporation · Tank",
            value_html=f"{sim.evap_ml_hr:.1f} mL/h",
            badge_text=f"~{tank_h:.0f} h est. ({cfg.reservoir_liters:.1f} L tank)",
            badge_cls="badge-teal",
            icon=_SVG["droplet"],
            icon_bg="#CCFBF1",
            subtitle_html="Simulated pad evaporation rate",
            animate_now=False,
            stagger_idx=3,
        ),
    ]
    st.markdown(
        f'<div style="display:flex; align-items:center; justify-content:space-between; flex-wrap:wrap; gap:8px; margin:12px 0 4px 0;">'
        f'<div style="font-size:12.5px; font-weight:800; text-transform:uppercase; letter-spacing:.06em; color:#334155;">Pump &amp; water</div>'
        f'<div style="font-family:\'JetBrains Mono\',monospace; font-size:12px; color:#475569;">{r2_note}</div>'
        f'</div>'
        f'<div class="mgmt-kpi-grid-4">{"".join(pump_cards)}</div>',
        unsafe_allow_html=True,
    )


def _render_management_subtabs(
    df: pd.DataFrame,
    weights: dict,
    ctx: dict,
    cfg: BoxSimulationConfig,
    sim: BoxSimulationResult,
    sweep_rows: list[dict[str, float]],
    scrub_gain_h: float,
    key_prefix: str,
    comm_heatmap_fig=None,
) -> None:
    """Group lower analytics into 3 clean sub-tabs for 5-second judge scannability."""
    sub_thermal, sub_ai, sub_balance = st.tabs([
        "Thermal & Airflow",
        "Explainable Edge-AI",
        "Heat Balance & Impact",
    ])
    with sub_thermal:
        ch1, ch2 = st.columns(2, gap="medium")
        if comm_heatmap_fig is not None:
            with ch1:
                st.plotly_chart(comm_heatmap_fig, width="stretch", config={"displayModeBar": False}, key=f"{key_prefix}_heatmap")
            with ch2:
                _render_split_sweep_chart(sweep_rows, sim, "Working air split r (%) sweep — Commercial 480 L", key_prefix)
        else:
            with ch1:
                _render_split_sweep_chart(sweep_rows, sim, "Working air split r (%) sweep — Prototype", key_prefix)
            with ch2:
                _render_axial_profile_chart(sim, key_prefix)
    with sub_ai:
        render_why_this_grade(df, weights, ctx, key_prefix=key_prefix)
    with sub_balance:
        st.markdown('<div class="sec-title" style="margin-top:0.2rem;">Composite insulation &amp; thermal energy balance</div>', unsafe_allow_html=True)
        _render_heat_balance_table(cfg, sim, scrub_gain_h)
        st.write("")
        render_impact_strip(weights, ctx, sim=sim, cfg=cfg)


def _render_prototype_sim_tab(df: pd.DataFrame, ctx: dict, weights: dict) -> None:
    amb_t = float(st.session_state.ambient_ref)
    amb_rh = float(st.session_state.ambient_rh)
    prod_kg, load_mode, load_badge = 7.5, "full", f"{ctx['batch']} (7.5 kg)"

    # Read current engineering control state (updated immediately on rerun from expander widgets below)
    ml_auto = bool(st.session_state.get("proto_ml_auto", True))
    ml_eco_fan = bool(st.session_state.get("proto_ml_eco_fan", True))
    eco_fan_active = bool(ml_eco_fan)
    r_pct = int(st.session_state.get("proto_work_split", 30))
    manual_fan_val = int(st.session_state.get("proto_fan_speed", 65))
    pump_on_min = int(st.session_state.get("proto_pump_on_min", 2))

    # Refactored ESP32 ML Fan Speed controller (3-feature linear Ridge: Temp, RH, Gas -> 0..100%)
    ml_fan_duty = compute_fan_duty_pct(amb_t, amb_rh, float(ctx["gas"]))
    fan_spd = float(ml_fan_duty) if eco_fan_active else float(manual_fan_val)

    cfg = make_prototype_config(
        ambient_temp_c=amb_t,
        ambient_rh_pct=amb_rh,
        produce_kg=prod_kg,
        produce_load_mode=load_mode,
        work_split_pct=float(r_pct),
        fan_speed_pct=float(fan_spd),
        n_wet_channels=10,
        n_dry_channels=10,
        plate_thick_mm=1.0,
        channel_gap_mm=3.0,
        lid_insul_mm=5.0,
        pad_width_mm=240.0,
        pad_length_mm=200.0,
        pad_dry_thick_mm=0.4,
        underplate_height_mm=25.0,
        scrubber_mode="fan_purge",
        scrubber_on=False,
        scrubber_watts=0.0,
        baseline_gas_ppm=float(ctx["gas"]),
        override_flow_ls=None,
    )
    sim = run_cached_solver(cfg.__dict__)
    sweep_rows = run_cached_split_sweep(cfg.__dict__)
    fan_spec = FAN_PRESETS[cfg.fan_model]

    # Binary ON/OFF water pump decision from refactored ml/train_controller.py (zero mL/min pump calibration)
    pump_on_eff = (
        compute_pump_on(sim.t_chamber_c, sim.rh_chamber_pct, prev_pump_on=False)
        if ml_auto
        else (pump_on_min > 0)
    )
    eff_drip = sim.evap_ml_hr
    eff_dpm = round((eff_drip / 60.0) / 0.05, 1)
    eff_pulse = round(float(pump_on_min * 60) / 3.0, 1) if pump_on_eff else 0.0
    eff_tank_hr = (cfg.reservoir_liters * 1000.0) / max(sim.evap_ml_hr, 0.5)

    # 1. Above the fold: 3D Bio-vault viewer + 4 live KPI cards
    col3d, colk = st.columns([2.25, 1], gap="medium")
    with colk:
        sim_rem, sim_grade, scrub_gain_h = _render_physics_kpis(sim, weights, ctx, drip_ml_hr=eff_drip)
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
            scrubber_on=True,
            scrubber_mode=sim.scrubber_mode,
            scrubber_gas_reduction_pct=sim.scrubber_gas_reduction_pct,
            camera_preset=st.session_state.cam_preset,
            exploded_default=bool(st.session_state.exploded_3d),
            height=625,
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
            tank_runtime_hr=eff_tank_hr,
            reservoir_l=cfg.reservoir_liters,
            u_side=sim.u_side_wm2k,
            u_lid=sim.u_lid_wm2k,
            q_cond=sim.q_cond_total_w,
            q_resp=sim.q_resp_w,
            produce_kg=cfg.produce_kg,
            produce_load_mode=load_mode,
            ui_mode="management",
            ml_auto_drip=bool(ml_auto),
            drip_rate_ml_hr=eff_drip,
            drops_per_min=eff_dpm,
            pump_pulse_sec_5min=eff_pulse,
        )

    # 2. Single kept ML control output strip (Binary ON/OFF pump + Variable Fan PWM)
    _render_ml_machine_monitor(
        cfg,
        sim,
        weights,
        ml_auto=ml_auto,
        pump_on=pump_on_eff,
        pump_on_min=(2 if pump_on_eff else 0) if ml_auto else pump_on_min,
        fan_ml_auto=eco_fan_active,
    )

    if not ml_auto and pump_on_eff and sim.rh_chamber_pct >= PUMP_OFF_MAX_RH_PCT:
        st.warning(
            f"Chamber humidity is **{sim.rh_chamber_pct:.1f}% RH** (≥ {PUMP_OFF_MAX_RH_PCT:.0f}% guardrail). "
            f"Running the pump manually for **{pump_on_min} min / cycle** may cause condensation — turn on **ML Auto Pump** for automatic high-RH shutoff.",
            title="High-humidity guardrail (manual pump ON)",
        )

    # 3. Collapsible 3-row M-Cycle Engineering Controls expander
    with st.expander("M-Cycle Engineering Controls", expanded=False):
        with st.container(key="mcycle_eng_card"):
            h_left, h_tog1, h_tog2 = st.columns([1.35, 1.35, 1.15], vertical_alignment="center")
            pill_cls = "badge-green" if (ml_auto and eco_fan_active) else "badge-amber"
            pill_txt = "ML Auto Control" if (ml_auto and eco_fan_active) else "Manual Override"
            h_left.markdown(
                f'<div style="display:flex; align-items:center; gap:8px; flex-wrap:wrap;">'
                f'<span style="font-size:12px; font-weight:800; text-transform:uppercase; letter-spacing:.07em; color:var(--muted);">M-CYCLE &amp; ACTUATOR MODEL</span>'
                f'<span class="kpi-badge {pill_cls}" style="margin-top:0;">{pill_txt}</span>'
                f'</div>',
                unsafe_allow_html=True,
            )
            h_tog1.toggle(
                "ML Auto Pump (Binary ON/OFF)",
                key="proto_ml_auto",
                help=f"Binary ON/OFF pump controller (ml/train_controller.py): ON if Temp ≥ {PUMP_ON_TEMP_C:.1f} °C (RH ≤ {PUMP_ON_MAX_RH_PCT:.0f}%) or RH ≤ {PUMP_DRY_ON_RH_PCT:.0f}%; OFF if RH ≥ {PUMP_OFF_MAX_RH_PCT:.0f}% or Temp ≤ {PUMP_OFF_TEMP_C:.1f} °C.",
            )
            h_tog2.toggle(
                "ML Auto Fan Speed (0–100% PWM)",
                key="proto_ml_eco_fan",
                help="3-feature linear Ridge fan controller (Temp, RH, Gas -> 0–100% PWM duty cycle) exported to ESP32.",
            )
            st.caption("Adjust ambient conditions via **Simulate Weather** above to watch binary pump ON/OFF and variable fan PWM auto-adjust.")

            # Row 2 — Always-Visible 3-Column Slider Grid
            s1, s2, s3 = st.columns(3, gap="medium")
            with s1:
                st.slider(
                    "Working Air Split r (%)",
                    min_value=20,
                    max_value=75,
                    step=1,
                    key="proto_work_split",
                    help=_ratio_caption(int(r_pct)),
                )
                st.caption(f"{r_pct}% wet exhaust · {100 - r_pct}% cooled crate air · Range 20–75%")
            with s2:
                if eco_fan_active:
                    st.slider(
                        "Top Fan Speed (%)",
                        min_value=0,
                        max_value=100,
                        value=int(round(fan_spd)),
                        step=5,
                        disabled=True,
                        key="proto_fan_speed_auto_disp",
                        help="Managed automatically by ML Auto Fan Speed (Ridge model). Turn off to edit manually.",
                    )
                    st.caption(f"ML Auto: **{fan_spd:.0f}% · {5.0 * fan_spd / 100.0:.2f} V** eff. · Range 0–100%")
                else:
                    st.slider(
                        "Top Fan Speed (%)",
                        min_value=20,
                        max_value=100,
                        step=5,
                        key="proto_fan_speed",
                        help="Manual PWM fan duty cycle for the 1 × 8025 5V top axial fan.",
                    )
                    st.caption(f"Manual: **{fan_spd:.0f}% · {5.0 * fan_spd / 100.0:.2f} V** eff. · Range 20–100%")
            with s3:
                if ml_auto:
                    auto_pump_min = 2 if pump_on_eff else 0
                    st.slider(
                        "Pump ON Duration (min / 15-min cycle)",
                        min_value=0,
                        max_value=15,
                        value=int(auto_pump_min),
                        step=1,
                        disabled=True,
                        key="proto_pump_on_min_auto_disp",
                        help="Managed automatically by ML Auto Pump (Binary ON/OFF). Turn off ML Auto Pump to set duration manually.",
                    )
                    st.caption(
                        f"ML Auto: **{'ON' if pump_on_eff else 'OFF'}** · Runs **{auto_pump_min} min** / 15 min"
                    )
                else:
                    st.slider(
                        "Pump ON Duration (min / 15-min cycle)",
                        min_value=0,
                        max_value=15,
                        step=1,
                        key="proto_pump_on_min",
                        help="Manual ON duration (minutes per 15-min cycle) when ML Auto Pump is OFF.",
                    )
                    st.caption(
                        f"Manual: **{'ON' if pump_on_min > 0 else 'OFF'}** · Runs **{pump_on_min} min** / 15 min"
                    )

            # Row 3 — Locked Hardware Specs Footer
            st.markdown(
                '<div style="border-top:1px solid var(--line); margin-top:10px; padding-top:12px;">'
                '<div style="background:#F8FAFC; border:1px solid var(--line); border-radius:10px; padding:10px 14px; font-size:0.78rem; color:var(--muted);">'
                '<strong style="color:var(--ink);">Prototype Hardware Specifications (Locked):</strong> '
                '10W / 10D Al Core (1.0 mm) · 3.0 mm Gap · 5 mm XPE Lid · 240×200 mm Cellulose Pad · 25 mm Plenum · ML Active Fan Ethylene Gas-Purge (≥250 ppm → ≥85% PWM)'
                '</div></div>',
                unsafe_allow_html=True,
            )

    best_pt = min(sweep_rows, key=lambda x: x["t_chamber_c"])
    best_r = int(best_pt["r_pct"])
    past_wb_banner = sim.t_wb_c - sim.t_supply_c
    wb_diff_txt = (
        f"−{past_wb_banner:.1f} °C colder"
        if past_wb_banner > 0.05
        else f"{abs(past_wb_banner):.1f} °C within normal range"
    )
    op_sentence = (
        f"Simulated prototype reaches its coldest steady-state box temperature at {best_r}% wet exhaust / {100 - best_r}% cooled air."
        if sim.vel_dry_ms <= 1.2
        else f"Channel airflow is fast ({sim.vel_dry_ms:.2f} m/s); lowering fan speed to 50–70% pushes supply air below wet-bulb ({sim.t_wb_c:.1f} °C)."
    )
    st.markdown(
        f'<div class="mgmt-op-banner">'
        f'<div style="display:flex; align-items:center; justify-content:space-between; flex-wrap:wrap; gap:8px;">'
        f'<span style="font-size:13px; font-weight:800; color:#166534;">Prototype operating point · Simulated</span>'
        f'<span style="font-size:12px; color:#475569;">Supply air {sim.t_supply_c:.1f} °C vs wet-bulb {sim.t_wb_c:.1f} °C</span>'
        f'</div>'
        f'<div style="font-size:13px; color:#0F172A; margin-top:4px;">{op_sentence}</div>'
        f'<div class="mgmt-op-grid">'
        f'<div class="mgmt-op-chip"><div class="mgmt-op-chip-lbl">Optimal air split</div>'
        f'<div class="mgmt-op-chip-val">{best_r}% wet exhaust / {100 - best_r}% cooled air</div></div>'
        f'<div class="mgmt-op-chip"><div class="mgmt-op-chip-lbl">Box temperature</div>'
        f'<div class="mgmt-op-chip-val">{best_pt["t_chamber_c"]:.1f} °C</div></div>'
        f'<div class="mgmt-op-chip"><div class="mgmt-op-chip-lbl">vs Standard water cooler</div>'
        f'<div class="mgmt-op-chip-val" style="color:#0F766E;">{wb_diff_txt}</div></div>'
        f'</div></div>',
        unsafe_allow_html=True,
    )

    _render_management_subtabs(df, weights, ctx, cfg, sim, sweep_rows, scrub_gain_h, "proto")


def _render_commercial_sim_tab(df: pd.DataFrame, ctx: dict, weights: dict) -> None:
    amb_t = float(st.session_state.ambient_ref)
    amb_rh = float(st.session_state.ambient_rh)
    prod_kg, load_mode, load_badge = 140.0, "full", "480 L Bin (140 kg)"

    n_fans = int(st.session_state.get("comm_n_fans", 4))
    fan_model = str(st.session_state.get("comm_fan_model", "12025 12V Axial (120×120×25 mm)"))
    r_pct = int(st.session_state.get("comm_work_split", 30))
    insul_type = str(st.session_state.get("comm_insul_type", "Polyurethane (PU) Foam"))
    wall_mm = int(st.session_state.get("comm_wall_insul_mm", 35))
    lid_mm = int(st.session_state.get("comm_lid_insul_mm", 35))
    fan_spd = int(st.session_state.get("comm_fan_speed", 80))
    n_wet = int(st.session_state.get("comm_n_wet", 16))
    pad_w = int(st.session_state.get("comm_pad_w", 660))
    pad_l = int(st.session_state.get("comm_pad_l", 480))
    gap_mm = float(st.session_state.get("comm_gap_mm", 3.0))
    under_h = int(st.session_state.get("comm_underplate_h", 45))
    scrub_on = bool(st.session_state.get("comm_scrubber", True))

    insul_k = float(INSULATION_PRESETS[insul_type]["k_eff"])
    cfg = make_commercial_config(
        ambient_temp_c=amb_t,
        ambient_rh_pct=amb_rh,
        produce_kg=prod_kg,
        produce_load_mode=load_mode,
        core_orientation="short_wall",
        n_fans=int(n_fans),
        fan_model=fan_model,
        fan_speed_pct=float(fan_spd),
        wall_insul_mm=float(wall_mm),
        wall_insul_k=insul_k,
        lid_insul_mm=float(lid_mm),
        lid_insul_k=insul_k,
        work_split_pct=float(r_pct),
        n_wet_channels=int(n_wet),
        n_dry_channels=int(n_wet),
        pad_width_mm=float(pad_w),
        pad_length_mm=float(pad_l),
        channel_gap_mm=float(gap_mm),
        underplate_height_mm=float(under_h),
        scrubber_mode="fan_purge" if scrub_on else "off",
        scrubber_on=False,
        scrubber_watts=0.0,
        baseline_gas_ppm=float(ctx["gas"]),
    )
    sim = run_cached_solver(cfg.__dict__)
    sweep_rows = run_cached_split_sweep(cfg.__dict__)
    fan_counts, insul_list, z_mat = run_cached_comm_grid(cfg.__dict__)
    fan_spec = FAN_PRESETS[cfg.fan_model]
    comm_drip = max(5.0, round(1.20 * sim.evap_ml_hr, 1))

    col3d, colk = st.columns([2.25, 1], gap="medium")
    with colk:
        sim_rem, sim_grade, scrub_gain_h = _render_physics_kpis(sim, weights, ctx, drip_ml_hr=comm_drip)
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
            height=625,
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
            core_orientation=cfg.core_orientation,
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
            tank_runtime_hr=(cfg.reservoir_liters * 1000.0) / max(comm_drip, 0.5),
            reservoir_l=cfg.reservoir_liters,
            u_side=sim.u_side_wm2k,
            u_lid=sim.u_lid_wm2k,
            q_cond=sim.q_cond_total_w,
            q_resp=sim.q_resp_w,
            produce_kg=cfg.produce_kg,
            produce_load_mode=load_mode,
            ui_mode="management",
        )

    _render_ml_machine_monitor(cfg, sim, weights, drip_ml_hr=comm_drip, ml_auto=True)

    with st.expander("M-Cycle Engineering Controls", expanded=False):
        r1c2, r1c3, r1c4 = st.columns([1.0, 1.35, 1.25], gap="medium")
        r1c2.slider("Number of top fans", 1, 8, step=1, key="comm_n_fans")
        r1c3.selectbox("Fan model", list(FAN_PRESETS.keys()), key="comm_fan_model")
        r1c4.slider("Working Air Split r (%)", 20, 75, step=1, key="comm_work_split", help=_ratio_caption(int(r_pct)))
        r1c4.caption(f"{r_pct}% wet exhaust · {100 - r_pct}% cooled crate air · Range 20–75%")

        r2c1, r2c2, r2c3, r2c4 = st.columns([1.35, 1.1, 1.1, 1.0], gap="medium")
        r2c1.selectbox("Insulation material", list(INSULATION_PRESETS.keys()), key="comm_insul_type")
        r2c2.slider("Wall & floor insulation (mm)", 15, 80, step=5, key="comm_wall_insul_mm")
        r2c3.slider("Lid insulation (mm)", 5, 60, step=5, key="comm_lid_insul_mm")
        r2c4.slider("Fan speed (%)", 20, 100, step=5, key="comm_fan_speed")

        st.markdown('<div style="border-top:1px solid var(--line); margin:10px 0 8px; padding-top:8px; font-size:0.74rem; font-weight:800; text-transform:uppercase; letter-spacing:.06em; color:var(--muted);">Commercial M-Cycle core sizing (480 L bin · 1,200×800×680 mm Euro-pallet · Right Short Wall)</div>', unsafe_allow_html=True)
        m1, m2, m3, m4, m5 = st.columns(5, vertical_alignment="bottom")
        m1.slider("Wet channels (W)", 4, 26, step=1, key="comm_n_wet")
        m2.number_input("Core width (mm)", 250, 720, step=20, key="comm_pad_w")
        m3.number_input("Plate length (mm)", 220, 520, step=20, key="comm_pad_l")
        m4.slider("Plate gap (mm)", 3.0, 8.0, step=0.5, key="comm_gap_mm")
        m5.number_input("Porous floor height (mm)", 25, 80, step=5, key="comm_underplate_h")
        st.toggle("ML active fan ethylene gas-purge (≥250 ppm boost → ≤180 ppm optimal)", key="comm_scrubber")

    # Identify best (fans, insulation) cell in the 2D sweep
    best_t, best_f, best_ins = 999.0, n_fans, wall_mm
    for r_idx, t_ins in enumerate(insul_list):
        for c_idx, nf in enumerate(fan_counts):
            if z_mat[r_idx][c_idx] < best_t:
                best_t, best_f, best_ins = z_mat[r_idx][c_idx], nf, t_ins
    vol_now_l = int(round((cfg.inner_l_mm * cfg.inner_w_mm * cfg.inner_h_mm) / 1e6))
    vol_60_l = int(round(((cfg.outer_l_mm - 2 * (60 + cfg.shell_hdpe_mm)) * (cfg.outer_w_mm - 2 * (60 + cfg.shell_hdpe_mm)) * (cfg.outer_h_mm - 2 * (60 + cfg.shell_hdpe_mm))) / 1e6))
    vol_saved_l = max(0, vol_now_l - vol_60_l)
    st.info(
        f"Across the sweep for **{prod_kg:.0f} kg** ({fan_model} @ **{fan_spd}% PWM**, {insul_type}), **`{best_f} fans`** achieves full uniform airflow coverage across the `{pad_w} mm` core (coldest column: **{best_t:.1f} °C** at `{best_ins} mm`). "
        f"**★ Selected design (`{n_fans} fans`, `{wall_mm} mm` walls):** **{sim.t_chamber_c:.1f} °C**, **{sim.total_fan_watts:.1f} W** fan power, **{sim.evap_ml_hr:.0f} mL/hr** evaporation — preserving **~{vol_saved_l} L** more usable produce cargo volume than `60 mm` insulation for only `~{max(0.0, sim.t_chamber_c - best_t):.1f} °C` trade-off.",
        title="Commercial 480 L bin optimization",
    )

    sel_f_idx = fan_counts.index(n_fans) if n_fans in fan_counts else -1
    sel_i_idx = insul_list.index(wall_mm) if wall_mm in insul_list else -1
    fig_hm = go.Figure(
        data=go.Heatmap(
            z=z_mat,
            x=[f"{nf} fan{'s' if nf > 1 else ''}" for nf in fan_counts],
            y=[f"{t_i} mm" for t_i in insul_list],
            colorscale=[[0.0, "#15803D"], [0.5, "#F59E0B"], [1.0, "#DC2626"]],
            text=[[f"{v:.1f}°C{' ★' if (ri == sel_i_idx and ci == sel_f_idx) else ''}" for ci, v in enumerate(row)] for ri, row in enumerate(z_mat)],
            texttemplate="%{text}",
            textfont=dict(size=11, color="#FFFFFF"),
            colorbar=dict(title="T_ch (°C)", thickness=12),
        )
    )
    if sel_f_idx >= 0 and sel_i_idx >= 0:
        fig_hm.add_shape(
            type="rect",
            x0=sel_f_idx - 0.5, x1=sel_f_idx + 0.5,
            y0=sel_i_idx - 0.5, y1=sel_i_idx + 0.5,
            line=dict(color="#FFFFFF", width=3),
            fillcolor="rgba(255,255,255,0)",
        )
    style_plotly(fig_hm, "Optimization map: Fans × Insulation thickness (°C)", "Number of top axial fans", "Wall & lid insulation", height=320, legend=False)
    _render_management_subtabs(df, weights, ctx, cfg, sim, sweep_rows, scrub_gain_h, "comm", comm_heatmap_fig=fig_hm)


def render_why_this_grade(df: pd.DataFrame, weights: dict, ctx: dict, *, key_prefix: str = "mgmt") -> None:
    """Explain the prediction (formula, grade rules, waterfall) and show model-vs-actual for the selected batch."""
    grade = ctx["grade"]
    nxt, hrs_to_next = grade_countdown(ctx["pred_rem"], grade)
    pill = (
        f'<span class="countdown-pill">Drops to Grade {nxt} in about {hrs_to_next:.0f} h if conditions stay the same</span>'
        if nxt else '<span class="countdown-pill urgent">Already Grade D (&lt; 8 h remaining)</span>'
    )
    st.markdown(f'<div class="sec-title">Why Grade {grade}?</div>{pill}', unsafe_allow_html=True)

    # Live shelf-life formula + substituted values + Grade A-D classification rules
    b0 = float(weights["bias"])
    wt = float(weights["w_temp"])
    wr = float(weights["w_rh"])
    wg = float(weights["w_gas"])
    wth = float(weights["w_thermal"])

    def _signed_term(val: float, sym: str, dp: int = 4) -> str:
        sgn = "+" if val >= 0 else "−"
        return f" {sgn} {abs(val):.{dp}f}·{sym}"

    def _signed_sub(val: float, x_str: str, dp: int = 4) -> str:
        sgn = "+" if val >= 0 else "−"
        return f" {sgn} {abs(val):.{dp}f}({x_str})"

    eq_gen = (
        f"Remaining Hours = max(0, {b0:.4f}"
        + _signed_term(wt, "Temp", 4)
        + _signed_term(wr, "RH", 4)
        + _signed_term(wg, "Gas", 4)
        + _signed_term(wth, "ThermalHours", 4)
        + ")"
    )
    eq_sub = (
        f"= {b0:.4f}"
        + _signed_sub(wt, f"{ctx['temp']:.1f}", 4)
        + _signed_sub(wr, f"{ctx['rh']:.1f}", 4)
        + _signed_sub(wg, f"{ctx['gas']:.0f}", 4)
        + _signed_sub(wth, f"{ctx['thermal']:.0f}", 4)
        + f" = <strong>{ctx['pred_rem']:.1f} h</strong> → <strong>Grade {grade}</strong>"
    )
    is_fw_baseline = weights.get("weight_source", "esp32_firmware") == "esp32_firmware"
    model_sync_note = (
        "Synced with ESP32 model_weights.h (computed in full float precision) · Prototype baseline (pending field calibration)"
        if is_fw_baseline
        else f"Calibrated on live trial data ({weights.get('n_batches', 0)} batches · computed in full float precision)"
    )
    rule_chips = []
    for g_k, g_rng in (("A", "≥ 48 h"), ("B", "24–48 h"), ("C", "8–24 h"), ("D", "< 8 h")):
        is_cur = g_k == grade
        bg = "#DCFCE7" if (is_cur and g_k == "A") else ("#FEF3C7" if is_cur else "#F8FAF9")
        fg = "#166534" if (is_cur and g_k == "A") else ("#92400E" if is_cur else "#475569")
        bd = "#86EFAC" if (is_cur and g_k == "A") else ("#FCD34D" if is_cur else "#E2E8E4")
        fw = "800" if is_cur else "600"
        rule_chips.append(
            f'<span style="display:inline-flex; align-items:center; padding:2px 9px; border-radius:999px; '
            f'background:{bg}; color:{fg}; border:1px solid {bd}; font-size:12px; font-weight:{fw};">'
            f'Grade {g_k}: {g_rng}</span>'
        )
    st.markdown(
        f'<div style="background:#FFFFFF; border:1px solid #E2E8E4; border-left:4px solid #15803D; border-radius:14px; '
        f'padding:12px 16px; margin:10px 0 14px 0; box-shadow:0 2px 8px rgba(15,23,42,0.03);">'
        f'<div style="font-size:12px; font-weight:800; text-transform:uppercase; letter-spacing:.05em; color:#475569; margin-bottom:6px;">'
        f'Shelf-life &amp; Grade prediction formula (Ridge model)</div>'
        f'<div style="font-family:\'JetBrains Mono\',monospace; font-size:13px; color:#0F172A; background:#F8FAF9; '
        f'border:1px solid #E2E8E4; border-radius:10px; padding:8px 12px; line-height:1.6; overflow-wrap:break-word;">'
        f'<div>{eq_gen}</div>'
        f'<div style="color:#0F766E; margin-top:2px;">{eq_sub}</div>'
        f'</div>'
        f'<div style="display:flex; align-items:center; flex-wrap:wrap; gap:8px; margin-top:9px;">'
        f'<span style="font-size:12px; font-weight:700; color:#475569;">Grade thresholds:</span>'
        f'{"".join(rule_chips)}'
        f'</div>'
        f'<div style="font-size:12px; color:#64748B; margin-top:7px;">{model_sync_note}</div>'
        f'</div>',
        unsafe_allow_html=True,
    )

    base, deltas = explain_prediction(weights, df, ctx)
    final = base + sum(d for _, d in deltas)
    labels = ["Dataset Avg"] + [lab for lab, _ in deltas] + ["Predicted"]
    values = [base] + [d for _, d in deltas] + [final]
    running = base
    cum_peaks = [base, final]
    for _, d in deltas:
        running += d
        cum_peaks.append(running)
    max_y = max(max(cum_peaks), 10.0)
    fig_w = go.Figure(go.Waterfall(
        x=labels, y=values, measure=["absolute"] + ["relative"] * len(deltas) + ["total"],
        text=[f"{base:.1f} h"] + [f"{d:+.1f} h" for _, d in deltas] + [f"{final:.1f} h"],
        textposition="outside", cliponaxis=False, connector=dict(line=dict(color="#CBD5E1", width=1)),
        increasing=dict(marker=dict(color=LEAF)), decreasing=dict(marker=dict(color=TOMATO)),
        totals=dict(marker=dict(color="#0F172A")),
    ))
    style_plotly(
        fig_w,
        "",
        "",
        "Predicted remaining hours (h)",
        height=355,
        legend=False,
        right_margin=28,
    )
    fig_w.update_layout(margin=dict(t=24, b=64, l=52, r=28))
    fig_w.update_yaxes(range=[0, max_y * 1.18])

    batch_df = df[df["BatchID"] == ctx["batch"]].reset_index(drop=True)
    preds = [predict_hours(weights, r.Temp, r.RH, r.Gas, r.Thermal_Hours) for r in batch_df.itertuples()]
    fig_m = go.Figure()
    if batch_df["Remaining_Hours"].notna().any():
        fig_m.add_trace(go.Scatter(x=batch_df.index, y=batch_df["Remaining_Hours"], mode="lines+markers", name="Measured (trial label)",
                                   line=dict(color=MANGO, width=2.2, dash="dot"), marker=dict(size=5)))
    fig_m.add_trace(go.Scatter(x=batch_df.index, y=preds, mode="lines+markers", name="Model prediction",
                               line=dict(color=LEAF, width=2.8), marker=dict(size=5)))
    fig_m.add_vline(x=ctx["step"], line_dash="dot", line_color="#0F172A", line_width=1)
    for y, txt in ((48, "Grade A<br>≥ 48 h"), (24, "Grade B<br>≥ 24 h")):
        fig_m.add_hline(y=y, line_dash="dot", line_color="#CBD5E1", line_width=1)
        fig_m.add_annotation(xref="paper", x=1, yref="y", y=y, text=txt, showarrow=False, xanchor="left", xshift=6, font=dict(size=10, color="#64748B"))
    style_plotly(fig_m, "", "Reading #", "Remaining hours (h)", height=355, right_margin=96)
    fig_m.update_layout(margin=dict(t=46, b=52, l=52, r=96))

    if st.session_state.get("_is_preview_data"):
        src_cue = "Preview Data (Not Live)"
    elif st.session_state.get("data_source") == SRC_LIVE:
        src_cue = "Live (Supabase)"
    else:
        src_cue = str(st.session_state.get("_up_name", "Uploaded file"))

    c1, c2 = st.columns(2, gap="medium")
    with c1:
        st.markdown(
            '<div style="font-size:0.96rem; font-weight:800; color:#0F172A; margin-top:8px;">Linear SHAP attribution by sensor</div>'
            '<div style="font-size:0.78rem; color:#475569; line-height:1.4; min-height:2.2rem; margin:2px 0 4px;">'
            'Starts from the dataset average and shows how many hours each sensor adds or subtracts relative to a typical reading.</div>',
            unsafe_allow_html=True,
        )
        with chart_container(f"{key_prefix}_why_waterfall", animate_now):
            st.plotly_chart(fig_w, width="stretch", config={"displayModeBar": False}, key=f"{key_prefix}_waterfall_chart")
        st.caption("Individual bar values are rounded to 0.1 h and may differ by ±0.1 h from the exact total.")
    with c2:
        st.markdown(
            f'<div style="font-size:0.96rem; font-weight:800; color:#0F172A; margin-top:8px;">Model vs measured · {ctx["batch"]}</div>'
            f'<div style="font-size:0.78rem; color:#475569; line-height:1.4; min-height:2.2rem; margin:2px 0 4px;">'
            f'Source: <strong>{src_cue}</strong> · Vertical dashed line marks the active reading checkpoint.</div>',
            unsafe_allow_html=True,
        )
        with chart_container(f"{key_prefix}_why_model", animate_now):
            st.plotly_chart(fig_m, width="stretch", config={"displayModeBar": False}, key=f"{key_prefix}_model_chart")
        if weights.get("mae") is not None:
            st.caption(
                f"Held-out validation MAE: ±{weights['mae']:.1f} h on unseen trial batches."
            )
        else:
            st.caption(
                "Using synced ESP32 firmware baseline weights (model_weights.h); field-trial MAE activates once calibrated on live batches."
            )


def render_management_overview(df: pd.DataFrame, weights: dict, batch, step_idx: int, max_idx: int) -> None:
    if df.empty or batch is None:
        return
    ctx = build_context(df, weights, batch, step_idx, max_idx)
    if is_control_batch(batch):
        st.markdown(
            '<div style="display:inline-flex; align-items:center; gap:8px; background:#F1F5F9; border:1px solid #CBD5E1; '
            'color:#334155; border-radius:999px; padding:4px 12px; font-size:0.76rem; font-weight:700; margin-bottom:8px;">'
            '<span>Viewing Control Batch</span><span style="color:#94A3B8;">·</span>'
            '<span>Showing Simulated AgroCool Comparison</span></div>',
            unsafe_allow_html=True,
        )

    unit_opt = st.segmented_control(
        "Unit model",
        ["Prototype 40L (470×330×300 mm)", "Commercial Bin 480L"],
        default="Prototype 40L (470×330×300 mm)",
        key="mgmt_overview_unit_mode",
        label_visibility="collapsed",
    ) or "Prototype 40L (470×330×300 mm)"
    if unit_opt.startswith("Prototype"):
        _render_prototype_sim_tab(df, ctx, weights)
    else:
        _render_commercial_sim_tab(df, ctx, weights)


def render_trends_view(df: pd.DataFrame, weights: dict, sel_batch=None) -> None:
    if df.empty or "BatchID" not in df.columns:
        return
    st.session_state.show_legacy_seeded = False

    crates = _pick_farmer_crates(df, weights)
    batch_to_crates: dict[str, list[str]] = {}
    for item in crates:
        bid = str(item["ctx"]["batch"])
        batch_to_crates.setdefault(bid, []).append(f"{item['crate_id']} ({item['crop_short']})")

    # Compact cooled-crate selector (always paired with Ambient Control for direct comparison)
    cooled_ids = _sort_batches([b for b in df["BatchID"].unique() if is_cooled_batch(b)])
    ctrl_ids = _sort_batches([b for b in df["BatchID"].unique() if not is_cooled_batch(b)])
    opt_labels = ["All cooled crates"] + [
        f"{b} · {', '.join(batch_to_crates[str(b)])}" if str(b) in batch_to_crates else str(b)
        for b in cooled_ids
    ]
    sel_col, info_col = st.columns([1.8, 3.2], gap="medium", vertical_alignment="center")
    chosen_lbl = sel_col.selectbox(
        "Compare cooled crate vs Ambient Control",
        opt_labels,
        key="trends_cooled_crate_sel",
    )
    if chosen_lbl == "All cooled crates":
        keep_ids = set(cooled_ids) | set(ctrl_ids)
        active_bid = sel_batch if sel_batch is not None else (cooled_ids[0] if cooled_ids else None)
    else:
        chosen_bid = cooled_ids[opt_labels.index(chosen_lbl) - 1]
        keep_ids = {chosen_bid} | set(ctrl_ids)
        active_bid = chosen_bid
    df_view = df[df["BatchID"].isin(keep_ids)].copy()
    ctrl_names = ", ".join(str(c) for c in ctrl_ids) if ctrl_ids else "None"
    info_col.markdown(
        f'<div style="font-size:12.5px; color:#475569; padding-top:16px;">'
        f'Comparing against Ambient Control: <strong style="color:#0F172A;">{ctrl_names}</strong>'
        f'</div>',
        unsafe_allow_html=True,
    )
    sel_batch = active_bid
    df = df_view

    is_prev = bool(st.session_state.get("_is_preview_data"))
    data_badge = (
        '<span class="kpi-badge badge-amber" style="margin:0; font-size:12px; padding:1px 8px; white-space:nowrap;">Preview data</span>'
        if is_prev
        else '<span class="kpi-badge badge-green" style="margin:0; font-size:12px; padding:1px 8px; white-space:nowrap;">Live trial</span>'
    )

    # B1: 4 AgroCool vs Ambient Control comparison cards (matching all 4 summary metrics)
    cooled_df = df[df["BatchID"].map(is_cooled_batch)]
    ctrl_df = df[~df["BatchID"].map(is_cooled_batch)]
    has_both = (not cooled_df.empty) and (not ctrl_df.empty)

    c_avg_t = float(cooled_df["Temp"].mean()) if not cooled_df.empty else float(df["Temp"].mean())
    a_avg_t = float(ctrl_df["Temp"].mean()) if not ctrl_df.empty else None
    c_avg_rh = float(cooled_df["RH"].mean()) if not cooled_df.empty else float(df["RH"].mean())
    a_avg_rh = float(ctrl_df["RH"].mean()) if not ctrl_df.empty else None
    c_life = float(cooled_df.groupby("BatchID")["Remaining_Hours"].max().mean()) if not cooled_df.empty else float(df["Remaining_Hours"].max())
    a_life = float(ctrl_df.groupby("BatchID")["Remaining_Hours"].max().mean()) if not ctrl_df.empty else None
    c_gas = float(cooled_df["Gas"].max()) if not cooled_df.empty else float(df["Gas"].max())
    a_gas = float(ctrl_df["Gas"].max()) if not ctrl_df.empty else None

    t_delta = (
        f"↓ {a_avg_t - c_avg_t:.1f} °C cooler vs ambient"
        if (has_both and a_avg_t is not None)
        else "No ambient control in dataset"
    )
    rh_ok = 80.0 <= c_avg_rh <= 92.0
    rh_delta = (
        f"Optimal 80–92% · +{c_avg_rh - a_avg_rh:.0f}% vs ambient"
        if (has_both and a_avg_rh is not None and rh_ok)
        else (f"{c_avg_rh - a_avg_rh:+.0f}% vs ambient" if (has_both and a_avg_rh is not None) else "Target 80–92% RH")
    )
    l_delta = (
        f"+{c_life - a_life:.0f} h longer vs ambient"
        if (has_both and a_life is not None)
        else "No ambient control in dataset"
    )
    g_pct = ((a_gas - c_gas) / max(a_gas, 1.0)) * 100.0 if (has_both and a_gas is not None and a_gas > 0) else 0.0
    g_delta = (
        f"↓ {g_pct:.0f}% lower vs ambient"
        if (has_both and a_gas is not None)
        else "No ambient control in dataset"
    )

    st.markdown(
        f'<div class="mgmt-kpi-grid-4" style="margin:4px 0 14px 0;">'
        f'<div class="kpi-card" style="margin-bottom:0;">'
        f'<div class="kpi-top"><span class="kpi-label" style="font-size:12px;">Avg temp (°C)</span>{data_badge}</div>'
        f'<div class="kpi-value" style="font-size:1.45rem;">{c_avg_t:.1f} °C <span style="font-size:12.5px; font-weight:600; color:#475569;">vs {f"{a_avg_t:.1f}°" if a_avg_t is not None else "—"}</span></div>'
        f'<div style="margin-top:8px;"><span class="kpi-badge badge-green" style="margin:0; font-size:12px;">{t_delta}</span></div>'
        f'</div>'
        f'<div class="kpi-card" style="margin-bottom:0;">'
        f'<div class="kpi-top"><span class="kpi-label" style="font-size:12px;">Avg humidity (%)</span>{data_badge}</div>'
        f'<div class="kpi-value" style="font-size:1.45rem;">{c_avg_rh:.1f}% <span style="font-size:12.5px; font-weight:600; color:#475569;">vs {f"{a_avg_rh:.0f}%" if a_avg_rh is not None else "—"}</span></div>'
        f'<div style="margin-top:8px;"><span class="kpi-badge {"badge-green" if rh_ok else "badge-amber"}" style="margin:0; font-size:12px;">{rh_delta}</span></div>'
        f'</div>'
        f'<div class="kpi-card" style="margin-bottom:0;">'
        f'<div class="kpi-top"><span class="kpi-label" style="font-size:12px;">Peak gas (ppm)</span>{data_badge}</div>'
        f'<div class="kpi-value" style="font-size:1.45rem;">{c_gas:.0f} <span style="font-size:12.5px; font-weight:600; color:#475569;">vs {f"{a_gas:.0f} ppm" if a_gas is not None else "—"}</span></div>'
        f'<div style="margin-top:8px;"><span class="kpi-badge badge-green" style="margin:0; font-size:12px;">{g_delta}</span></div>'
        f'</div>'
        f'<div class="kpi-card" style="margin-bottom:0;">'
        f'<div class="kpi-top"><span class="kpi-label" style="font-size:12px;">Initial shelf life (h)</span>{data_badge}</div>'
        f'<div class="kpi-value" style="font-size:1.45rem;">{c_life:.0f} h <span style="font-size:12.5px; font-weight:600; color:#475569;">vs {f"{a_life:.0f} h" if a_life is not None else "—"}</span></div>'
        f'<div style="margin-top:8px;"><span class="kpi-badge badge-teal" style="margin:0; font-size:12px;">{l_delta}</span></div>'
        f'</div>'
        f'</div>',
        unsafe_allow_html=True,
    )

    cooled_palette = [LEAF, "#0F766E", "#16A34A"]
    ambient_palette = ["#D97706", "#B45309", "#92400E"]

    # B3: Compute real elapsed "Hours in storage" from Created_At timestamps (never guess interval)
    has_real_ts = "Created_At" in df.columns and df["Created_At"].notna().any()
    x_axis_title = "Hours in storage (h)" if has_real_ts else "Reading # (no timestamps)"

    def build(y_col: str) -> go.Figure:
        fig = go.Figure()
        ci = ai = 0
        for bid, grp in df.groupby("BatchID"):
            grp = grp.dropna(subset=[y_col]).reset_index(drop=True)
            if grp.empty:
                continue
            if has_real_ts and grp["Created_At"].notna().all():
                ts_parsed = pd.to_datetime(grp["Created_At"], utc=True, errors="coerce")
                if ts_parsed.notna().all():
                    x_vals = ((ts_parsed - ts_parsed.iloc[0]).dt.total_seconds() / 3600.0).round(2)
                else:
                    x_vals = grp.index
            else:
                x_vals = grp.index
            is_cooled = is_cooled_batch(bid)
            is_active = sel_batch is not None and str(bid) == str(sel_batch)
            color = cooled_palette[ci % 3] if is_cooled else ambient_palette[ai % 3]
            ci, ai = (ci + 1, ai) if is_cooled else (ci, ai + 1)
            lbl = format_batch_label(bid)
            trace_name = f"{lbl} ★" if is_active else lbl
            fig.add_trace(go.Scatter(
                x=x_vals, y=grp[y_col], mode="lines+markers", name=trace_name,
                line=dict(color=color, width=3.6 if is_active else (2.4 if is_cooled else 2.2), dash="solid" if is_cooled else "dot"),
                marker=dict(size=7 if is_active else 5),
            ))
        return fig

    c_left, c_right = st.columns(2, gap="medium")
    with c_left:
        fig_t = build("Temp")
        fig_t.add_hrect(y0=22, y1=26, fillcolor="rgba(21,128,61,0.09)", line_width=0)
        fig_t.add_annotation(
            xref="paper", x=1.01, yref="y", y=24,
            text="<b>Target</b><br>22–26 °C",
            showarrow=False, xanchor="left",
            bgcolor="rgba(255,255,255,0.92)", borderpad=3,
            font=dict(size=12.5, color=LEAF),
        )
        style_plotly(fig_t, "Chamber temperature: AgroCool vs Ambient control", x_axis_title, "Temperature (°C)", right_margin=108)
        with chart_container("trend_temp", animate_now):
            st.plotly_chart(fig_t, width="stretch", config={"displayModeBar": False})
    with c_right:
        fig_l = build("Remaining_Hours")
        for y, txt, col in (
            (48, "<b>Grade A</b><br>≥ 48 h", "#15803D"),
            (24, "<b>Grade B</b><br>≥ 24 h", "#D97706"),
        ):
            fig_l.add_hline(y=y, line_dash="dot", line_color="#94A3B8", line_width=1.4)
            fig_l.add_annotation(
                xref="paper", x=1.01, yref="y", y=y,
                text=txt, showarrow=False, xanchor="left",
                bgcolor="rgba(255,255,255,0.92)", borderpad=3,
                font=dict(size=13, color=col),
            )
        style_plotly(fig_l, "Remaining Grade-A shelf-life trajectory", x_axis_title, "Remaining hours (h)", right_margin=108)
        with chart_container("trend_life", animate_now):
            st.plotly_chart(fig_l, width="stretch", config={"displayModeBar": False})

    # B2: Merged Batch column + renamed headers + bold green better value per column
    st.markdown('<div class="sec-title">Batch comparison summary</div>', unsafe_allow_html=True)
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
    has_multi = len(summary) >= 2
    best_temp = float(summary["Avg_Temp_C"].min()) if has_multi else None
    best_rh_dist = float((summary["Avg_RH_Pct"] - 85.0).abs().min()) if has_multi else None
    best_gas = float(summary["Peak_Gas_ppm"].min()) if has_multi else None
    best_life = float(summary["Initial_Shelf_Life_h"].max()) if has_multi else None

    def _fmt_cell(val: float, fmt: str, is_best: bool) -> str:
        txt = fmt.format(val)
        if is_best:
            return f'<strong style="color:#15803D; font-weight:800;">{txt}</strong>'
        return f'<span style="color:#334155;">{txt}</span>'

    tr_rows = []
    for idx, row in summary.iterrows():
        bid = str(row["BatchID"])
        is_sel = sel_batch is not None and bid == str(sel_batch)
        grp_lbl = batch_group_label(bid)
        crate_lbl = ", ".join(batch_to_crates.get(bid, []))
        sel_pill = (
            ' <span class="kpi-badge badge-green" style="margin:0 0 0 6px; font-size:12px; padding:1px 8px;">Selected</span>'
            if is_sel else ""
        )
        sub_parts = [p for p in (crate_lbl, grp_lbl) if p and p != grp_lbl] + [grp_lbl]
        batch_cell = (
            f'<div style="font-weight:800; color:#0F172A;">{bid}{sel_pill}</div>'
            f'<div style="font-size:12px; color:#475569; margin-top:2px;">{" · ".join(sub_parts)}</div>'
        )
        t_cell = _fmt_cell(float(row["Avg_Temp_C"]), "{:.2f}", best_temp is not None and abs(float(row["Avg_Temp_C"]) - best_temp) < 1e-6)
        rh_cell = _fmt_cell(float(row["Avg_RH_Pct"]), "{:.1f}", best_rh_dist is not None and abs(abs(float(row["Avg_RH_Pct"]) - 85.0) - best_rh_dist) < 1e-6)
        g_cell = _fmt_cell(float(row["Peak_Gas_ppm"]), "{:.0f}", best_gas is not None and abs(float(row["Peak_Gas_ppm"]) - best_gas) < 1e-6)
        l_cell = _fmt_cell(float(row["Initial_Shelf_Life_h"]), "{:.1f}", best_life is not None and abs(float(row["Initial_Shelf_Life_h"]) - best_life) < 1e-6)
        row_bg = "#F0FDF4" if is_sel else ("#FFFFFF" if idx % 2 == 0 else "#F8FAFC")
        tr_rows.append(
            f'<tr style="background:{row_bg}; border-top:1px solid #E2E8E4;">'
            f'<td style="padding:10px 14px;">{batch_cell}</td>'
            f'<td style="padding:10px 14px; text-align:right; font-family:\'JetBrains Mono\',monospace; color:#334155;">{int(row["Readings"])}</td>'
            f'<td style="padding:10px 14px; text-align:right; font-family:\'JetBrains Mono\',monospace;">{t_cell}</td>'
            f'<td style="padding:10px 14px; text-align:right; font-family:\'JetBrains Mono\',monospace;">{rh_cell}</td>'
            f'<td style="padding:10px 14px; text-align:right; font-family:\'JetBrains Mono\',monospace;">{g_cell}</td>'
            f'<td style="padding:10px 14px; text-align:right; font-family:\'JetBrains Mono\',monospace;">{l_cell}</td>'
            f'</tr>'
        )

    st.markdown(
        '<div style="background:#FFFFFF; border:1px solid #E2E8E4; border-radius:14px; overflow-x:auto; box-shadow:0 2px 10px rgba(15,23,42,0.03);">'
        '<table style="width:100%; border-collapse:collapse; font-size:13px; text-align:left;">'
        '<thead><tr style="background:#F1F5F3; border-bottom:1px solid #E2E8E4;">'
        '<th style="padding:10px 14px; font-size:12px; font-weight:800; text-transform:uppercase; letter-spacing:.04em; color:#475569;">Batch</th>'
        '<th style="padding:10px 14px; text-align:right; font-size:12px; font-weight:800; text-transform:uppercase; letter-spacing:.04em; color:#475569;">Readings</th>'
        '<th style="padding:10px 14px; text-align:right; font-size:12px; font-weight:800; text-transform:uppercase; letter-spacing:.04em; color:#475569;">Avg temp (°C)</th>'
        '<th style="padding:10px 14px; text-align:right; font-size:12px; font-weight:800; text-transform:uppercase; letter-spacing:.04em; color:#475569;">Avg humidity (%)</th>'
        '<th style="padding:10px 14px; text-align:right; font-size:12px; font-weight:800; text-transform:uppercase; letter-spacing:.04em; color:#475569;">Peak gas (ppm)</th>'
        '<th style="padding:10px 14px; text-align:right; font-size:12px; font-weight:800; text-transform:uppercase; letter-spacing:.04em; color:#475569;">Initial shelf life (h)</th>'
        '</tr></thead>'
        f'<tbody>{"".join(tr_rows)}</tbody>'
        '</table></div>',
        unsafe_allow_html=True,
    )


CO2E_FACTOR_KG_PER_KG = 1.0  # Conservative kg CO2e avoided per kg of produce saved (FAO Food Wastage Footprint)

ROI_SCENARIOS = {
    "Conservative (20/12%)": (20, 12),
    "Base (30/8%)": (30, 8),
    "Optimistic (40/5%)": (40, 5),
}


def _on_roi_preset_change() -> None:
    presets = get_all_crop_presets()
    p = presets.get(st.session_state.get("roi_preset"), CROP_PRESETS[BANANA_KEY])
    st.session_state.roi_p_normal = float(p["price_rm_kg"])
    st.session_state.roi_batch_kg = float(p["batch_kg"])
    st.session_state.roi_batches_mo = int(p["batches_per_month"])
    st.session_state.roi_spoil_amb = int(p["spoilage_ambient"])
    st.session_state.roi_spoil_cool = int(p["spoilage_agrocool"])
    st.session_state.roi_distress_bonus = float(p["distress_bonus"])


def _apply_roi_scenario(scenario_label: str) -> None:
    pair = ROI_SCENARIOS.get(scenario_label)
    if pair is not None:
        st.session_state.roi_spoil_amb = int(pair[0])
        st.session_state.roi_spoil_cool = int(pair[1])


def _reset_roi_defaults() -> None:
    st.session_state.roi_preset = BANANA_KEY
    st.session_state.roi_capex = float(DEFAULT_STATE["roi_capex"])
    st.session_state.roi_p_normal = float(DEFAULT_STATE["roi_p_normal"])
    st.session_state.roi_batch_kg = float(DEFAULT_STATE["roi_batch_kg"])
    st.session_state.roi_batches_mo = int(DEFAULT_STATE["roi_batches_mo"])
    st.session_state.roi_spoil_amb = int(DEFAULT_STATE["roi_spoil_amb"])
    st.session_state.roi_spoil_cool = int(DEFAULT_STATE["roi_spoil_cool"])
    st.session_state.roi_distress_bonus = float(DEFAULT_STATE["roi_distress_bonus"])
    st.session_state.roi_kmno4_cost = float(DEFAULT_STATE["roi_kmno4_cost"])
    st.session_state.roi_kmno4_life = int(DEFAULT_STATE["roi_kmno4_life"])
    st.session_state.roi_cellulose_cost = float(DEFAULT_STATE["roi_cellulose_cost"])
    st.session_state.roi_cellulose_life_mo = int(DEFAULT_STATE["roi_cellulose_life_mo"])
    st.session_state.roi_coir_cost = float(DEFAULT_STATE["roi_coir_cost"])
    st.session_state.roi_coir_life_mo = int(DEFAULT_STATE["roi_coir_life_mo"])
    st.session_state.roi_battery_cost = float(DEFAULT_STATE["roi_battery_cost"])
    st.session_state.roi_battery_life_mo = int(DEFAULT_STATE["roi_battery_life_mo"])
    st.session_state.roi_sync_boxes = True
    st.session_state.roi_num_boxes = 1


def render_roi_view(df: pd.DataFrame | None = None, weights: dict | None = None) -> None:
    all_presets = get_all_crop_presets()
    pending_preset = st.session_state.pop("_pending_roi_preset", None)
    if pending_preset and pending_preset in all_presets:
        st.session_state.roi_preset = pending_preset
        _on_roi_preset_change()
    if st.session_state.get("roi_preset") not in all_presets:
        st.session_state.roi_preset = BANANA_KEY

    # Detect active cooled AgroCool boxes (from live/preview dataset + any Farmer-added crates)
    active_crates_list: list[dict] = []
    if df is not None and not df.empty and weights is not None:
        base_cooled = _pick_farmer_crates(df, weights)
        active_crates_list, _ = _append_added_farmer_crates(base_cooled, df, "Real Data")
    n_active_cooled = max(1, len(active_crates_list))
    avg_active_kg = (
        round(sum(float(c.get("weight_kg", 7.5)) for c in active_crates_list) / len(active_crates_list), 2)
        if active_crates_list else float(st.session_state.get("roi_batch_kg", 7.5))
    )

    with st.container(key="roi_sticky_layout"):
        left, right = st.columns([1.05, 1.55], gap="large")
        with left:
            hdr_l, hdr_r = st.columns([0.62, 0.38], gap="small", vertical_alignment="center")
            hdr_l.markdown('<div class="sec-title" style="margin:0;">Farm &amp; crop assumptions</div>', unsafe_allow_html=True)
            hdr_r.button(
                "Reset defaults",
                key="roi_reset_defaults_btn",
                on_click=_reset_roi_defaults,
                use_container_width=True,
                help="Reset all ROI & OPEX inputs to default assumptions",
            )

            # Fleet size: auto-sync with active cooled boxes or manual what-if box count
            sync_l, sync_r = st.columns([0.62, 0.38], gap="small", vertical_alignment="center")
            sync_boxes = sync_l.toggle(
                f"Sync active cooled boxes ({n_active_cooled} active)",
                key="roi_sync_boxes",
                help="Automatically multiplies CAPEX, OPEX, net profit, and CO₂e avoided by your current active cooled AgroCool crates (and uses their average kg/box).",
            )
            if sync_boxes:
                n_boxes = int(n_active_cooled)
                sync_r.number_input(
                    "Boxes",
                    min_value=1, max_value=100,
                    value=n_boxes,
                    step=1,
                    disabled=True,
                    key="roi_num_boxes_synced_disp",
                    label_visibility="collapsed",
                )
            else:
                n_boxes = int(sync_r.number_input(
                    "Boxes",
                    min_value=1, max_value=100,
                    step=1,
                    key="roi_num_boxes",
                    label_visibility="collapsed",
                ))
            st.caption(
                f"Scaling total CAPEX, profit & CO₂e for **{n_boxes} AgroCool {'box' if n_boxes == 1 else 'boxes'}**"
                + (f" (auto-synced · avg **{avg_active_kg:.1f} kg/box**)" if sync_boxes else " (manual fleet estimate)")
            )

            # Row 1: Crop preset + "+ Add Crop" popover aligned with selectbox
            pr_l, pr_r = st.columns([0.72, 0.28], gap="small", vertical_alignment="bottom")
            preset_name = pr_l.selectbox(
                "Crop preset",
                list(all_presets.keys()),
                key="roi_preset",
                on_change=_on_roi_preset_change,
            )
            with pr_r:
                with st.container(key="roi_add_crop_btn"):
                    with st.popover("+ Add Crop", use_container_width=True):
                        st.markdown("**Add Custom Crop Preset**")
                        c_name = st.text_input("Crop name", placeholder="e.g., Papaya (Eksotika)", key="cc_name")
                        cc1, cc2 = st.columns(2, gap="small")
                        c_price = cc1.number_input("Market price (RM/kg)", 0.50, 50.0, value=4.50, step=0.20, key="cc_price")
                        c_kg = cc2.number_input("Produce / batch (kg)", 1.0, 50.0, value=7.5, step=0.5, key="cc_kg")
                        cc3, cc4 = st.columns(2, gap="small")
                        c_s0 = cc3.number_input("Ambient loss (%)", 5, 80, value=30, step=1, key="cc_s0")
                        c_s1 = cc4.number_input("AgroCool loss (%)", 0, 50, value=8, step=1, key="cc_s1")
                        c_disc = st.number_input("Distress discount (RM/kg)", 0.0, 20.0, value=1.00, step=0.10, key="cc_disc")
                        c_note = st.text_input("Price note / source (optional)", placeholder="e.g., FAMA farm-gate RM 3.50–5.00/kg", key="cc_note")
                        if st.button("Save Crop", key="cc_save_btn", use_container_width=True):
                            clean_name = c_name.strip()
                            if not clean_name:
                                st.warning("Enter a crop name first.")
                            elif clean_name == BANANA_KEY:
                                st.warning("Built-in Banana preset is protected. Choose a different name.")
                            else:
                                new_spec = {
                                    "price_rm_kg": float(c_price),
                                    "fama_range": c_note.strip() or f"Custom user preset (RM {c_price:.2f}/kg)",
                                    "batch_kg": float(c_kg),
                                    "batches_per_month": int(st.session_state.get("roi_batches_mo", 8)),
                                    "spoilage_ambient": int(c_s0),
                                    "spoilage_agrocool": int(c_s1),
                                    "distress_bonus": float(min(c_disc, c_price)),
                                }
                                custom_map = dict(st.session_state.get("custom_crop_presets", {}))
                                custom_map[clean_name] = new_spec
                                st.session_state.custom_crop_presets = custom_map
                                st.session_state._pending_roi_preset = clean_name
                                st.toast(f"Saved custom crop: {clean_name}")
                                st.rerun()

                        custom_keys = [k for k in st.session_state.get("custom_crop_presets", {}) if k != BANANA_KEY]
                        if custom_keys:
                            st.markdown('<div style="border-top:1px solid #E2E8E4; margin:8px 0 6px; padding-top:8px; font-size:12px; font-weight:700; color:#475569;">Manage custom crops</div>', unsafe_allow_html=True)
                            del_l, del_r = st.columns([0.68, 0.32], gap="small", vertical_alignment="bottom")
                            del_target = del_l.selectbox("Remove", custom_keys, key="cc_del_select", label_visibility="collapsed")
                            if del_r.button("Delete", key="cc_del_btn", use_container_width=True):
                                custom_map = dict(st.session_state.get("custom_crop_presets", {}))
                                custom_map.pop(del_target, None)
                                st.session_state.custom_crop_presets = custom_map
                                if st.session_state.get("roi_preset") == del_target:
                                    st.session_state._pending_roi_preset = BANANA_KEY
                                st.toast(f"Deleted custom crop: {del_target}")
                                st.rerun()

            preset = all_presets.get(preset_name, CROP_PRESETS[BANANA_KEY])
            st.caption(f"Price source — **FAMA**: {preset['fama_range']}")

            # Row 2: Equal-height 2-col number inputs with true source captions (R5)
            p1, p2 = st.columns(2, gap="small")
            crate_cost = p1.number_input("CAPEX (RM)", 150.0, 2000.0, step=25.0, key="roi_capex")
            p1.caption("Source: **team estimate** (net BOM)")
            p_normal = p2.number_input("Market price (RM/kg)", 1.0, 30.0, step=0.20, key="roi_p_normal")
            p2.caption("Source: **FAMA** (Malaysia)")

            # Row 3: 2 sliders (average kg per batch — does not require fixed weight)
            if sync_boxes:
                batch_kg = float(avg_active_kg)
                st.slider(
                    "Avg. produce per batch (kg) · synced from active boxes",
                    1.0, 35.0,
                    value=float(min(35.0, max(1.0, round(avg_active_kg * 2) / 2.0))),
                    step=0.5,
                    disabled=True,
                    key="roi_batch_kg_synced_disp",
                    help="Average kg across your active cooled boxes. Turn off 'Sync active cooled boxes' to enter a custom average.",
                )
            else:
                batch_kg = st.slider(
                    "Avg. produce per batch (kg) · team estimate",
                    1.0, 35.0,
                    step=0.5,
                    key="roi_batch_kg",
                    help="Approximate average kg loaded per box per batch (does not need to be fixed every time).",
                )
            batches_mo = st.slider("Batches per month (per box) · team estimate", 2, 24, step=1, key="roi_batches_mo")

            # Row 4: Spoilage inputs with true source captions
            s1, s2 = st.columns(2, gap="small")
            spoil_amb = s1.number_input("Ambient loss (%)", 5, 80, step=1, key="roi_spoil_amb")
            s1.caption("Source: **FAO** (20–40% range)")
            spoil_cool = s2.number_input("AgroCool loss (%)", 0, 50, step=1, key="roi_spoil_cool")
            s2.caption("Source: **team estimate**")

            max_b = max(0.1, float(p_normal))
            if float(st.session_state.roi_distress_bonus) > max_b:
                st.session_state.roi_distress_bonus = max_b
            p_distress_preview = max(0.0, float(p_normal) - float(st.session_state.roi_distress_bonus))

            kmno4_mo_prev = (float(st.session_state.roi_kmno4_cost) / max(1, int(st.session_state.roi_kmno4_life))) * int(batches_mo)
            cell_mo_prev = float(st.session_state.roi_cellulose_cost) / max(1, int(st.session_state.roi_cellulose_life_mo))
            coir_mo_prev = float(st.session_state.roi_coir_cost) / max(1, int(st.session_state.roi_coir_life_mo))
            bat_mo_prev = float(st.session_state.roi_battery_cost) / max(1, int(st.session_state.roi_battery_life_mo))
            opex_mo_preview = kmno4_mo_prev + cell_mo_prev + coir_mo_prev + bat_mo_prev

            # Row 5: Collapsed secondary expanders
            with st.expander(f"Pricing & distress-sale · P_distress RM {p_distress_preview:.2f}/kg (team estimate)", expanded=False):
                distress_bonus = st.number_input("Distress discount B (RM/kg)", 0.0, min(10.0, max_b), step=0.10, key="roi_distress_bonus")
                st.caption(f"Derived distressed baseline: **P_distress = RM {max(0.0, float(p_normal) - float(distress_bonus)):.2f}/kg** (P_normal − B) · Source: **team estimate**.")

            with st.expander(f"Maintenance / OPEX · RM {opex_mo_preview:.2f}/month (team estimate)", expanded=False):
                kmno4_cost = 0.0
                kmno4_life = 3
                o3, o4 = st.columns(2, gap="small")
                cellulose_cost = o3.number_input("Cellulose pad (RM)", 0.0, 100.0, step=0.50, key="roi_cellulose_cost")
                cellulose_life_mo = o4.number_input("Cellulose life (months)", 1, 24, step=1, key="roi_cellulose_life_mo")
                o5, o6 = st.columns(2, gap="small")
                coir_cost = o5.number_input("Coconut coir (RM)", 0.0, 100.0, step=0.50, key="roi_coir_cost")
                coir_life_mo = o6.number_input("Coir life (months)", 1, 36, step=1, key="roi_coir_life_mo")
                o7, o8 = st.columns(2, gap="small")
                battery_cost = o7.number_input("Battery replacement (RM)", 0.0, 300.0, step=5.0, key="roi_battery_cost")
                battery_life_mo = o8.number_input("Battery life (months)", 6, 60, step=6, key="roi_battery_life_mo")
                st.caption("Electricity: **RM 0** (off-grid solar lid) · Ethylene control: **RM 0** (ML active fan gas-purge) · Water: **negligible** (< RM 0.10/month).")

        m = compute_roi_metrics(
            produce_kg_per_batch=float(batch_kg),
            batches_per_month=int(batches_mo),
            spoil_no_cool=float(spoil_amb) / 100.0,
            spoil_cool=float(spoil_cool) / 100.0,
            p_normal=float(p_normal),
            distress_bonus=float(distress_bonus),
            capex=float(crate_cost),
            kmno4_cost=float(kmno4_cost),
            kmno4_life_batches=int(kmno4_life),
            cellulose_cost=float(cellulose_cost),
            cellulose_life_months=int(cellulose_life_mo),
            coir_cost=float(coir_cost),
            coir_life_months=int(coir_life_mo),
            battery_cost=float(battery_cost),
            battery_life_months=int(battery_life_mo),
            n_units=int(n_boxes),
        )

        # Pull recorded sales from Farmer Mode -> EARNINGS (Real Data or Demo Data, whichever is active)
        active_farmer_mode = st.session_state.get("farmer_page_mode", "Real Data")
        farmer_sales_key = "farmer_demo_sales" if active_farmer_mode == "Demo Data" else "farmer_sales"
        farmer_sales = list(st.session_state.get(farmer_sales_key, []))
        n_logged_sales = len(farmer_sales)
        total_logged_rm = sum(float(s.get("amount_rm", 0.0)) for s in farmer_sales)
        total_logged_kg = sum(float(s.get("weight_kg", 0.0)) for s in farmer_sales)
        using_farmer_earnings = n_logged_sales > 0 and total_logged_rm > 0.0

        if using_farmer_earnings:
            avg_sale_batch = total_logged_rm / n_logged_sales
            # Realized per-batch gross gain = actual logged sale/batch - ambient baseline/batch
            realized_gross_batch = avg_sale_batch - m["open_crate_rev_batch"]
            realized_net_batch = realized_gross_batch - m["opex_per_batch"]
            eff_net_benefit_mo = realized_net_batch * int(batches_mo) * int(n_boxes)
            eff_annual_net = eff_net_benefit_mo * 12.0
            eff_net_profit_1yr = eff_annual_net - m["capex"]
            eff_roi_1yr_pct = (eff_net_profit_1yr / m["capex"]) * 100.0 if m["capex"] > 0 else 0.0
            eff_payback_mths = (m["capex"] / eff_net_benefit_mo) if eff_net_benefit_mo > 0 else None
        else:
            avg_sale_batch = 0.0
            eff_net_benefit_mo = m["net_benefit_mo"]
            eff_annual_net = m["annual_net_benefit"]
            eff_net_profit_1yr = m["net_profit_1yr"]
            eff_roi_1yr_pct = m["roi_1yr_pct"]
            eff_payback_mths = m["payback_months"]

        co2e_saved_yr = m["saved_kg_yr"] * CO2E_FACTOR_KG_PER_KG
        fleet_lbl = f"{n_boxes} {'box' if n_boxes == 1 else 'boxes'}"

        with right:
            # R2: Payback Period as the largest primary card; 4 secondary cards below; bottom text lines replacing "?"
            payback_str = f"{eff_payback_mths:.1f} mths" if eff_payback_mths is not None else "N/A"
            pb_badge_cls = "badge-green" if (eff_payback_mths is not None and eff_payback_mths <= 12.0) else "badge-amber"
            pb_badge_txt = (
                "From Farmer Earnings · Recovers within 1 yr"
                if (using_farmer_earnings and eff_payback_mths is not None and eff_payback_mths <= 12.0)
                else ("Recovers CAPEX within 1 year" if (eff_payback_mths is not None and eff_payback_mths <= 12.0) else "Longer than 12 months")
            )
            pb_basis_note = (
                f"Based on {n_logged_sales} Farmer Mode {'sale' if n_logged_sales == 1 else 'sales'} (RM {total_logged_rm:,.2f} logged · avg RM {avg_sale_batch:.2f}/batch)"
                if using_farmer_earnings
                else "Projected from assumed inputs (no Farmer Mode sales recorded yet)"
            )
            st.markdown(
                f'<div class="roi-hero-payback">'
                f'<div style="display:flex; align-items:center; justify-content:space-between; gap:8px; flex-wrap:wrap;">'
                f'<span class="roi-sec-lbl">Payback period</span>'
                f'<span class="kpi-badge {pb_badge_cls}" style="margin:0; font-size:12px;">{pb_badge_txt}</span>'
                f'</div>'
                f'<div style="font-family:\'JetBrains Mono\',monospace; font-variant-numeric:tabular-nums; font-size:2.35rem; font-weight:800; color:#0F172A; line-height:1.1; margin:6px 0 8px;">{payback_str}</div>'
                f'<div class="roi-sec-foot">CAPEX (RM {m["capex"]:,.2f}) ÷ monthly net benefit (RM {eff_net_benefit_mo:,.2f}/mo after OPEX) · {pb_basis_note}</div>'
                f'</div>',
                unsafe_allow_html=True,
            )

            roi_badge_cls = "badge-teal" if eff_roi_1yr_pct >= 0 else "badge-amber"
            prof_badge_cls = "badge-green" if eff_net_profit_1yr >= 0 else "badge-amber"
            prof_badge_txt = (
                f"Farmer Earnings ({n_logged_sales} logged)"
                if using_farmer_earnings
                else "Projected · No Farmer sales yet"
            )
            prof_foot = (
                f"Farmer Earnings: RM {total_logged_rm:,.2f} ({total_logged_kg:.1f} kg, avg RM {avg_sale_batch:.2f}/batch) annualized − OPEX − CAPEX."
                if using_farmer_earnings
                else f"12 × RM {eff_net_benefit_mo:,.2f}/mo projected net minus RM {m['capex']:,.2f} CAPEX. Log sales in Farmer Mode to use actual earnings."
            )
            capex_foot = (
                f"RM {m['unit_capex']:,.2f}/box × {n_boxes} boxes"
                if n_boxes > 1 else "Prototype hardware build cost excluding reusable tools."
            )
            st.markdown(
                f'<div class="roi-sec-grid">'
                f'<div class="roi-sec-card">'
                f'<div style="display:flex; justify-content:space-between; align-items:center; gap:6px;">'
                f'<span class="roi-sec-lbl">1-yr ROI</span>'
                f'<span class="kpi-badge {roi_badge_cls}" style="margin:0; font-size:12px;">Annual return</span></div>'
                f'<div class="roi-sec-val">{eff_roi_1yr_pct:.1f}%</div>'
                f'<div class="roi-sec-foot">1-year net profit divided by total CAPEX (RM {m["capex"]:,.2f}).</div>'
                f'</div>'
                f'<div class="roi-sec-card">'
                f'<div style="display:flex; justify-content:space-between; align-items:center; gap:6px;">'
                f'<span class="roi-sec-lbl">1-yr net profit ({fleet_lbl})</span>'
                f'<span class="kpi-badge {prof_badge_cls}" style="margin:0; font-size:12px;">{prof_badge_txt}</span></div>'
                f'<div class="roi-sec-val">RM {eff_net_profit_1yr:,.2f}</div>'
                f'<div class="roi-sec-foot">{prof_foot}</div>'
                f'</div>'
                f'<div class="roi-sec-card">'
                f'<div style="display:flex; justify-content:space-between; align-items:center; gap:6px;">'
                f'<span class="roi-sec-lbl">{"Total CAPEX" if n_boxes > 1 else "Unit CAPEX"}</span>'
                f'<span class="kpi-badge badge-slate" style="margin:0; font-size:12px;">{fleet_lbl} · BOM</span></div>'
                f'<div class="roi-sec-val">RM {m["capex"]:,.2f}</div>'
                f'<div class="roi-sec-foot">{capex_foot}</div>'
                f'</div>'
                f'<div class="roi-sec-card">'
                f'<div style="display:flex; justify-content:space-between; align-items:center; gap:6px;">'
                f'<span class="roi-sec-lbl">Monthly OPEX</span>'
                f'<span class="kpi-badge badge-amber" style="margin:0; font-size:12px;">RM {m["opex_per_batch"]:.2f}/batch</span></div>'
                f'<div class="roi-sec-val">RM {m["opex_mo"]:,.2f}/mo</div>'
                f'<div class="roi-sec-foot">Cellulose + coir + battery replacement (RM {m["opex_yr"]:,.0f}/yr; solar &amp; fan purge = RM 0).</div>'
                f'</div>'
                f'</div>',
                unsafe_allow_html=True,
            )

            # R3: Climate banner + factor note read directly from CO2E_FACTOR_KG_PER_KG
            st.markdown(
                f'<div class="climate-banner" style="margin-bottom:6px;"><div>'
                f'<div style="font-size:12px; text-transform:uppercase; letter-spacing:0.06em; opacity:0.88;">Annual climate &amp; food security impact (model estimate)</div>'
                f'<div style="font-size:1.05rem; margin-top:3px;">Prevents <strong>{m["saved_kg_yr"]:.0f} kg/year</strong> of produce spoilage &amp; avoids ~<strong>{co2e_saved_yr:.0f} kg CO₂e/year</strong></div>'
                f'</div></div>'
                f'<div style="font-size:12px; color:#475569; margin:0 0 12px 2px;">'
                f'Estimated at {CO2E_FACTOR_KG_PER_KG:.1f} kg CO₂e per kg of produce saved.</div>',
                unsafe_allow_html=True,
            )

            months = list(range(0, 13))
            cum = [-m["capex"] + mo * eff_net_benefit_mo for mo in months]
            fig = go.Figure(go.Scatter(
                x=months, y=cum, mode="lines+markers", name="Cumulative net profit (RM)",
                line=dict(color=LEAF, width=3), marker=dict(size=6, color=LEAF),
                fill="tozeroy", fillcolor="rgba(21,128,61,0.10)",
            ))
            fig.add_hline(y=0, line_dash="dash", line_color="#94A3B8", annotation_text="Break-even", annotation_position="top left", annotation_font=dict(size=12, color="#475569"))
            if eff_payback_mths is not None and 0.0 < eff_payback_mths <= 12.0:
                fig.add_vline(
                    x=eff_payback_mths, line_dash="dot", line_color=MANGO, line_width=1.6,
                    annotation_text=f"Payback {eff_payback_mths:.1f} mths",
                    annotation_position="bottom right",
                    annotation_yshift=14,
                    annotation_bgcolor="rgba(255,255,255,0.92)",
                    annotation_bordercolor="#FDE68A",
                    annotation_borderwidth=1,
                    annotation_borderpad=4,
                    annotation_font=dict(size=12, color="#92400E"),
                )
            style_plotly(fig, "", "Month", "Cumulative net profit (RM)", height=300, legend=False, right_margin=28)
            fig.update_layout(margin=dict(t=22, b=48, l=54, r=28))
            with st.container(border=True, key="roi_cash_card"):
                st.markdown(
                    '<div style="font-size:0.96rem; font-weight:800; color:#0F172A; margin-bottom:2px;">12-month farmer cashflow &amp; break-even (net of OPEX)</div>'
                    '<div style="font-size:12px; color:#475569; margin-bottom:4px;">Starts at −CAPEX in Month 0 and climbs by monthly net benefit after consumables OPEX.</div>',
                    unsafe_allow_html=True,
                )
                with chart_container("roi_cash", animate_now):
                    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})

    with st.expander("Data sources & methodology (Malaysian crop presets & climate impact)"):
        st.markdown(
            "* **Crop farm-gate price presets (`FAMA`):** typical farm-gate (*Peringkat Ladang*) ranges published by **FAMA** (Federal Agricultural Marketing Authority Malaysia) via its Agri Market Information portal ([fama.gov.my](https://www.fama.gov.my)). Farmers can override any preset with their own price.\n"
            "* **Post-harvest loss benchmarks (`FAO`, 20–40%):** based on **FAO** SDG Indicator 12.3 and tropical fruit & vegetable post-harvest loss assessments ([fao.org](https://www.fao.org)).\n"
            f"* **Carbon factor (`{CO2E_FACTOR_KG_PER_KG:.1f} kg CO₂e / kg` saved):** conservative estimate combining field-grown produce footprints and avoided landfill methane, informed by FAO *Food Wastage Footprint* studies.\n"
            "* **Unit CAPEX, batch weight, cadence, distress discount & OPEX (`team estimate`):** based on prototype purchasing receipts and trial operating assumptions."
        )


def render_hardware_view(weights: dict, source_label: str, df: pd.DataFrame) -> None:
    if df.empty or weights.get("validation_mode") == "empty":
        st.warning("No dataset loaded yet. Switch to **Overview & 3D Vault** to sync live Supabase data or upload a `.csv` / `.json` trial file.")
        return
    is_small_trial = weights.get("validation_mode") == "small_trial"
    is_preview = bool(st.session_state.get("_is_preview_data"))
    real_batches = 0 if is_preview else int(df["BatchID"].nunique())
    val_target = 4
    val_pct = min(100, int(round((real_batches / val_target) * 100.0)))

    # Single source of truth for exported Ridge weights (formula, plain-English strip & C++ block)
    exported_w = {
        "BIAS": float(weights["bias"]),
        "W_TEMP": float(weights["w_temp"]),
        "W_RH": float(weights["w_rh"]),
        "W_GAS": float(weights["w_gas"]),
        "W_THERMAL": float(weights["w_thermal"]),
    }

    c1, c2 = st.columns(2, gap="large")
    with c1:
        st.markdown('<div class="sec-title" style="margin-top:0;">ESP32 Ridge shelf-life model weights</div>', unsafe_allow_html=True)

        is_fw_baseline = weights.get("weight_source", "esp32_firmware") == "esp32_firmware"
        if is_fw_baseline:
            src_pill = '<span class="kpi-badge badge-amber" style="margin:0; font-size:12px;">ESP32 Firmware Weights · Prototype baseline (pending field calibration)</span>'
        else:
            src_pill = f'<span class="kpi-badge badge-green" style="margin:0; font-size:12px;">Calibrated on live trial data ({weights.get("n_batches", 0)} batches)</span>'

        st.markdown(
            f'<div style="display:flex; align-items:center; flex-wrap:wrap; gap:8px; margin:2px 0 10px 0;">'
            f'{src_pill}'
            f'<span style="font-size:12.5px; color:#475569; font-weight:600;">{len(df)} rows · {df["BatchID"].nunique()} batches in view</span>'
            f'</div>',
            unsafe_allow_html=True,
        )

        # Honest validation status: hide misleading 24-row in-sample R²/MAE when on prototype baseline
        if is_fw_baseline or weights.get("mae") is None or weights.get("r2") is None:
            st.markdown(
                '<div style="background:#FFFFFF; border:1px solid #E2E8E4; border-left:4px solid #D97706; border-radius:12px; '
                'padding:11px 14px; margin-bottom:12px; display:flex; align-items:center; justify-content:space-between; flex-wrap:wrap; gap:8px;">'
                '<span style="font-size:13px; font-weight:700; color:#0F172A;">Validation: Pending field trial calibration</span>'
                '<span class="kpi-badge badge-teal" style="margin:0; font-size:12px;">Exact parity with model_weights.h</span>'
                '</div>',
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                f'<div style="display:grid; grid-template-columns:1fr 1fr; gap:10px; margin-bottom:12px;">'
                f'<div style="background:#FFFFFF; border:1px solid #E2E8E4; border-radius:12px; padding:11px 14px; display:flex; align-items:baseline; justify-content:space-between; gap:8px; box-shadow:0 1px 4px rgba(15,23,42,0.03);">'
                f'<span style="font-size:12px; font-weight:700; color:#475569;">MAE (held-out)</span>'
                f'<span style="font-family:\'JetBrains Mono\',monospace; font-size:16px; font-weight:800; color:#0F172A;">{weights["mae"]:.2f} h</span>'
                f'</div>'
                f'<div style="background:#FFFFFF; border:1px solid #E2E8E4; border-radius:12px; padding:11px 14px; display:flex; align-items:baseline; justify-content:space-between; gap:8px; box-shadow:0 1px 4px rgba(15,23,42,0.03);">'
                f'<span style="font-size:12px; font-weight:700; color:#475569;">R² (held-out)</span>'
                f'<span style="font-family:\'JetBrains Mono\',monospace; font-size:16px; font-weight:800; color:#0F172A;">{weights["r2"]:.3f}</span>'
                f'</div>'
                f'</div>',
                unsafe_allow_html=True,
            )

        # Wrapped formula with 4-decimal precision so hand calculation matches Remaining Hours within +/-0.1 h
        def _term_4dp(val: float, sym: str) -> str:
            sign = "+" if val >= 0 else "−"
            return f" {sign} {abs(val):.4f}·{sym}"

        def _fmt_signed(val: float, decimals: int = 2) -> str:
            sign = "+" if val >= 0 else "−"
            return f"{sign}{abs(val):.{decimals}f}"

        eq_wrapped = (
            f"Remaining Hours = max(0, {exported_w['BIAS']:.4f}"
            + _term_4dp(exported_w["W_TEMP"], "Temp")
            + _term_4dp(exported_w["W_RH"], "RH")
            + _term_4dp(exported_w["W_GAS"], "Gas")
            + _term_4dp(exported_w["W_THERMAL"], "ThermalHours")
            + ")"
        )

        with st.container(border=True, key="hw_formula_card"):
            st.markdown(
                f'<div style="font-size:12px; font-weight:800; text-transform:uppercase; letter-spacing:.06em; color:#475569; margin-bottom:6px;">'
                f'Shelf-life prediction formula (Ridge model)</div>'
                f'<div style="font-family:\'JetBrains Mono\',monospace; font-size:13.5px; font-weight:700; color:#0F172A; '
                f'background:#F8FAF9; border:1px solid #E2E8E4; border-radius:10px; padding:10px 12px; '
                f'line-height:1.65; white-space:normal; overflow-wrap:break-word;">{eq_wrapped}</div>'
                f'<div style="font-size:12px; color:#334155; line-height:1.5; margin-top:8px;">'
                f'<strong>{_fmt_signed(exported_w["W_TEMP"], 2)} h</strong> per +1 °C · '
                f'<strong>{_fmt_signed(exported_w["W_RH"], 2)} h</strong> per +1% RH '
                f'<span style="color:#64748B;">(within safe humidity bounds)</span> · '
                f'<strong>{_fmt_signed(exported_w["W_GAS"] * 100.0, 2)} h</strong> per +100 ppm gas · '
                f'<strong>{_fmt_signed(exported_w["W_THERMAL"] * 100.0, 2)} h</strong> per +100 thermal-hrs'
                f'</div>'
                f'<div style="font-size:12px; color:#64748B; margin-top:6px;">Synced with ESP32 model_weights.h (computed in full float precision)</div>',
                unsafe_allow_html=True,
            )

        # Collapsed C++ Firmware Expander (exact 6-decimal float constants matching model_weights.h)
        with st.expander("Developer: Copy C++ Firmware Weights (full precision · model_weights.h)", expanded=False):
            st.code(
                "// Raw-space unscaled weights synced with firmware/ml_export/model_weights.h\n"
                f"static constexpr float SHELF_BIAS      = {exported_w['BIAS']:.6f}f;\n"
                f"static constexpr float SHELF_W_TEMP    = {exported_w['W_TEMP']:.6f}f;\n"
                f"static constexpr float SHELF_W_RH      = {exported_w['W_RH']:.6f}f;\n"
                f"static constexpr float SHELF_W_GAS     = {exported_w['W_GAS']:.6f}f;\n"
                f"static constexpr float SHELF_W_THERMAL = {exported_w['W_THERMAL']:.6f}f;\n\n"
                "// Variable Fan Speed Ridge Model + Active Ethylene Gas-Purge Hysteresis\n"
                "static constexpr float FAN_BIAS              = -39.075799f;\n"
                "static constexpr float FAN_W_TEMP            =   3.013818f;\n"
                "static constexpr float FAN_W_RH              =   0.152734f;\n"
                "static constexpr float FAN_W_GAS             =   0.044841f;\n"
                "static constexpr float GAS_PURGE_ON_PPM      = 250.0f;\n"
                "static constexpr float GAS_PURGE_OFF_PPM     = 180.0f;\n"
                "static constexpr int   GAS_PURGE_MIN_FAN_PCT = 85;",
                language="cpp",
            )

        # E3: Predicted vs Measured chart (real measured shelf-life values ONLY; empty state otherwise)
        st.markdown('<div class="sec-title" style="margin-top:14px;">Predicted vs measured shelf life</div>', unsafe_allow_html=True)
        real_eval_df = pd.DataFrame() if is_preview else df.dropna(subset=["Temp", "RH", "Gas", "Thermal_Hours", "Remaining_Hours"]).copy()
        if real_eval_df.empty:
            st.markdown(
                '<div style="background:#FFFFFF; border:1px dashed #CBD5E1; border-radius:14px; padding:26px 18px; text-align:center;">'
                '<div style="font-size:14px; font-weight:800; color:#334155;">Waiting for trial results</div>'
                '<div style="font-size:12.5px; color:#64748B; margin-top:4px;">'
                'This chart plots only real measured shelf-life values. It will populate automatically once live bench-trial batches are logged or uploaded.'
                '</div></div>',
                unsafe_allow_html=True,
            )
        else:
            preds = (
                exported_w["BIAS"]
                + exported_w["W_TEMP"] * real_eval_df["Temp"].astype(float)
                + exported_w["W_RH"] * real_eval_df["RH"].astype(float)
                + exported_w["W_GAS"] * real_eval_df["Gas"].astype(float)
                + exported_w["W_THERMAL"] * real_eval_df["Thermal_Hours"].astype(float)
            ).clip(lower=0.0)
            actuals = real_eval_df["Remaining_Hours"].astype(float)
            lim_max = max(float(actuals.max()), float(preds.max()), 10.0) * 1.08
            fig_pm = go.Figure()
            fig_pm.add_trace(go.Scatter(
                x=[0, lim_max], y=[0, lim_max], mode="lines",
                name="Ideal (y = x)", line=dict(color="#94A3B8", dash="dash", width=1.5),
            ))
            fig_pm.add_trace(go.Scatter(
                x=actuals, y=preds, mode="markers",
                name="Trial readings",
                marker=dict(size=8, color=LEAF, opacity=0.85, line=dict(color="#FFFFFF", width=1)),
            ))
            style_plotly(fig_pm, "", "Measured shelf life (h)", "Predicted shelf life (h)", height=280, legend=True, right_margin=24)
            fig_pm.update_layout(margin=dict(t=36, b=48, l=52, r=24))
            st.plotly_chart(fig_pm, width="stretch", config={"displayModeBar": False}, key="hw_pred_vs_meas")

    with c2:
        # E4: Accurate Edge-to-Cloud flow diagram (only what the code actually does)
        st.markdown('<div class="sec-title" style="margin-top:0;">Edge-to-cloud execution flow</div>', unsafe_allow_html=True)
        st.markdown(
            '<div style="background:#FFFFFF; border:1px solid #E2E8E4; border-radius:14px; padding:14px 16px; margin-bottom:14px; box-shadow:0 2px 8px rgba(15,23,42,0.03);">'
            '<div style="display:grid; grid-template-columns:1fr auto 1fr auto 1fr auto 1fr; align-items:center; gap:6px;">'
            '<div style="background:#F0FDF4; border:1px solid #BBF7D0; border-radius:10px; padding:9px 8px; text-align:center;">'
            '<div style="font-size:12.5px; font-weight:800; color:#166534;">Sensors</div>'
            '<div style="font-size:12px; color:#334155; margin-top:2px;">AHT20 · MQ-135</div>'
            '</div>'
            '<div style="font-size:16px; font-weight:800; color:#0F766E; text-align:center;">→</div>'
            '<div style="background:#F0FDFA; border:1px solid #99F6E4; border-radius:10px; padding:9px 8px; text-align:center;">'
            '<div style="font-size:12.5px; font-weight:800; color:#0F766E;">ESP32</div>'
            '<div style="font-size:12px; color:#334155; margin-top:2px;">Ridge · 15 min</div>'
            '</div>'
            '<div style="font-size:16px; font-weight:800; color:#0F766E; text-align:center;">→</div>'
            '<div style="background:#FFFBEB; border:1px solid #FDE68A; border-radius:10px; padding:9px 8px; text-align:center;">'
            '<div style="font-size:12.5px; font-weight:800; color:#92400E;">LEDs + Supabase</div>'
            '<div style="font-size:12px; color:#334155; margin-top:2px;">Offline LED · POST</div>'
            '</div>'
            '<div style="font-size:16px; font-weight:800; color:#0F766E; text-align:center;">→</div>'
            '<div style="background:#F0FDF4; border:1px solid #BBF7D0; border-radius:10px; padding:9px 8px; text-align:center;">'
            '<div style="font-size:12.5px; font-weight:800; color:#166534;">Dashboard</div>'
            '<div style="font-size:12px; color:#334155; margin-top:2px;">Farmer · Mgmt</div>'
            '</div>'
            '</div>'
            '<div style="font-size:12px; color:#475569; margin-top:10px; padding-top:8px; border-top:1px solid #EEF2EF; line-height:1.45;">'
            'Local Ridge inference &amp; actuator decisions run on the ESP32 every <strong>15 min</strong> with no Wi-Fi required; '
            'when Wi-Fi is available, readings POST to Supabase on the same 15-min cadence.'
            '</div></div>',
            unsafe_allow_html=True,
        )

        st.markdown('<div class="sec-title" style="margin-top:0;">ESP32 Dev Module pinout</div>', unsafe_allow_html=True)
        pinout_rows = [
            ("AHT20 (temp & RH)", "I²C 3.3V", "GPIO 21 (SDA), 22 (SCL)", "Chamber microclimate"),
            ("MQ-135 (spoilage gas)", "Analog ADC", "GPIO 34 (5V → 1 kΩ + 2 kΩ divider)", "Volatile headspace gas"),
            ("SSD1306 OLED 128×64", "I²C 0x3C", "GPIO 21 (SDA), 22 (SCL)", "Offline grade & hours"),
            ("Status LEDs G / Y / R", "Digital out", "GPIO 25, 26, 27 (220 Ω)", "Grade A: G (≥48h) · B: Y · C: Y+R · D: R (<8h)"),
            ("Internal NVS flash", "Preferences.h", "On-chip", "Persists cumulative thermalHours"),
        ]
        pin_tr = []
        for idx, (comp, iface, pin, role) in enumerate(pinout_rows):
            bg = "#FFFFFF" if idx % 2 == 0 else "#F8FAFC"
            pin_tr.append(
                f'<tr style="background:{bg}; border-top:1px solid #E2E8E4;">'
                f'<td style="padding:10px 12px; font-weight:700; color:#0F172A; white-space:normal;">{comp}</td>'
                f'<td style="padding:10px 12px; color:#334155; white-space:nowrap;">{iface}</td>'
                f'<td style="padding:10px 12px; font-family:\'JetBrains Mono\',monospace; font-size:12px; color:#334155; white-space:normal; word-wrap:break-word;">{pin}</td>'
                f'<td style="padding:10px 12px; color:#334155; white-space:normal; word-wrap:break-word; line-height:1.4;">{role}</td>'
                f'</tr>'
            )
        st.markdown(
            '<div style="background:#FFFFFF; border:1px solid #E2E8E4; border-radius:14px; overflow-x:auto; box-shadow:0 2px 10px rgba(15,23,42,0.03); margin-bottom:10px;">'
            '<table style="width:100%; border-collapse:collapse; font-size:12.5px; text-align:left;">'
            '<thead><tr style="background:#F1F5F3; border-bottom:1px solid #E2E8E4;">'
            '<th style="padding:10px 12px; font-size:12px; font-weight:800; text-transform:uppercase; letter-spacing:.04em; color:#475569;">Component</th>'
            '<th style="padding:10px 12px; font-size:12px; font-weight:800; text-transform:uppercase; letter-spacing:.04em; color:#475569;">Interface</th>'
            '<th style="padding:10px 12px; font-size:12px; font-weight:800; text-transform:uppercase; letter-spacing:.04em; color:#475569;">ESP32 pin</th>'
            '<th style="padding:10px 12px; font-size:12px; font-weight:800; text-transform:uppercase; letter-spacing:.04em; color:#475569;">Role</th>'
            '</tr></thead>'
            f'<tbody>{"".join(pin_tr)}</tbody>'
            '</table></div>',
            unsafe_allow_html=True,
        )
        st.caption("Actuator (fan PWM, binary ON/OFF water pump) & solar voltage-divider pin mappings: confirm against final prototype wiring once `firmware/src/main.cpp` is committed.")


def _apply_weather_preset(temp_c: float, rh_pct: float) -> None:
    st.session_state.ambient_ref = float(temp_c)
    st.session_state.ambient_rh = float(rh_pct)
    st.session_state.heatwave = float(temp_c) >= 36.0


def render_management_headline_strip(
    df: pd.DataFrame,
    weights: dict,
    batch,
    step_idx: int,
    max_idx: int,
) -> None:
    """G2: Shared 4 headline numbers shown under the header across all Management tabs."""
    amb_t = float(st.session_state.ambient_ref)
    amb_rh = float(st.session_state.ambient_rh)
    r_pct = int(st.session_state.get("proto_work_split", 30))
    ml_auto = bool(st.session_state.get("proto_ml_auto", True))
    ml_eco = bool(st.session_state.get("proto_ml_eco_fan", True))
    manual_fan = int(st.session_state.get("proto_fan_speed", 65))
    ml_ctrl = predict_ml_control(amb_t, amb_rh, 7.5, eco_fan_trim=bool(ml_auto and ml_eco), manual_fan_pct=float(manual_fan))
    fan_spd = float(ml_ctrl["fan_speed_pct"]) if (ml_auto and ml_eco) else float(manual_fan)

    if batch is None and not df.empty and "BatchID" in df.columns:
        cooled = _sort_batches([b for b in df["BatchID"].unique() if is_cooled_batch(b)])
        batch = cooled[0] if cooled else df["BatchID"].iloc[0]
        bdf = df[df["BatchID"] == batch]
        max_idx = max(0, len(bdf) - 1)
        step_idx = max_idx

    if batch is not None and not df.empty:
        ctx = build_context(df, weights, batch, step_idx, max_idx)
        base_gas = float(ctx["gas"])
    else:
        ctx = {"temp": amb_t, "rh": amb_rh, "gas": 160.0, "thermal": 200.0, "ambient": amb_t, "pred_rem": 60.0, "grade": "A", "batch": "Simulated"}
        base_gas = 160.0

    cfg = make_prototype_config(
        ambient_temp_c=amb_t,
        ambient_rh_pct=amb_rh,
        produce_kg=7.5,
        produce_load_mode="full",
        work_split_pct=float(r_pct),
        fan_speed_pct=float(fan_spd),
        n_wet_channels=10,
        n_dry_channels=10,
        plate_thick_mm=1.0,
        channel_gap_mm=3.0,
        lid_insul_mm=20.0,
        pad_width_mm=240.0,
        pad_length_mm=200.0,
        pad_dry_thick_mm=0.4,
        underplate_height_mm=25.0,
        scrubber_mode="fan_purge",
        scrubber_on=False,
        scrubber_watts=0.0,
        baseline_gas_ppm=base_gas,
        override_flow_ls=None,
    )
    sim = run_cached_solver(cfg.__dict__)
    cooler_c, gain_h, _, _ = estimate_vs_open_crate(weights, ctx, sim=sim, cfg=cfg)

    roi_m = compute_roi_metrics(
        produce_kg_per_batch=float(st.session_state.roi_batch_kg),
        batches_per_month=int(st.session_state.roi_batches_mo),
        spoil_no_cool=float(st.session_state.roi_spoil_amb) / 100.0,
        spoil_cool=float(st.session_state.roi_spoil_cool) / 100.0,
        p_normal=float(st.session_state.roi_p_normal),
        distress_bonus=float(st.session_state.roi_distress_bonus),
        capex=float(st.session_state.roi_capex),
        kmno4_cost=float(st.session_state.roi_kmno4_cost),
        kmno4_life_batches=int(st.session_state.roi_kmno4_life),
        cellulose_cost=float(st.session_state.roi_cellulose_cost),
        cellulose_life_months=int(st.session_state.roi_cellulose_life_mo),
        coir_cost=float(st.session_state.roi_coir_cost),
        coir_life_months=int(st.session_state.roi_coir_life_mo),
        battery_cost=float(st.session_state.roi_battery_cost),
        battery_life_months=int(st.session_state.roi_battery_life_mo),
    )
    payback_str = f"{roi_m['payback_months']:.1f} mths" if roi_m["payback_months"] is not None else "N/A"
    net_yr_val = float(roi_m["annual_net_benefit"])
    is_prev = bool(st.session_state.get("_is_preview_data"))
    data_tag = "Preview · Sim" if is_prev else "Simulated"

    pill_s = "margin:0; font-size:12px; padding:1px 8px; white-space:nowrap; flex-shrink:0;"
    st.markdown(
        f'<div class="mgmt-headline-grid">'
        f'<div class="mgmt-headline-card">'
        f'<div class="mgmt-headline-lbl"><span>Cooler vs ambient</span><span class="kpi-badge badge-amber" style="{pill_s}">{data_tag}</span></div>'
        f'<div class="mgmt-headline-val">−{cooler_c:.1f} °C</div>'
        f'<div class="mgmt-headline-sub">Box {sim.t_chamber_c:.1f} °C vs {amb_t:.0f} °C outside</div>'
        f'</div>'
        f'<div class="mgmt-headline-card teal">'
        f'<div class="mgmt-headline-lbl"><span>Extra shelf life</span><span class="kpi-badge badge-teal" style="{pill_s}">{data_tag}</span></div>'
        f'<div class="mgmt-headline-val">+{gain_h:.1f} h</div>'
        f'<div class="mgmt-headline-sub">AgroCool vs open crate</div>'
        f'</div>'
        f'<div class="mgmt-headline-card">'
        f'<div class="mgmt-headline-lbl"><span>Payback period</span><span class="kpi-badge badge-amber" style="{pill_s}">Assumed ROI</span></div>'
        f'<div class="mgmt-headline-val">{payback_str}</div>'
        f'<div class="mgmt-headline-sub">At RM {roi_m["capex"]:.2f} unit CAPEX</div>'
        f'</div>'
        f'<div class="mgmt-headline-card teal">'
        f'<div class="mgmt-headline-lbl"><span>Net benefit / year</span><span class="kpi-badge badge-green" style="{pill_s}">After OPEX</span></div>'
        f'<div class="mgmt-headline-val">RM {net_yr_val:,.0f}/yr</div>'
        f'<div class="mgmt-headline-sub">RM {roi_m["net_benefit_mo"]:.2f}/mo net gain</div>'
        f'</div>'
        f'</div>',
        unsafe_allow_html=True,
    )


# ============================================================================
# 5. MANAGEMENT INPUT STRIP + ROUTER
# ============================================================================
def render_input_strip() -> tuple[pd.DataFrame, str, object, int, int]:
    if st.session_state.get("data_source") not in DATA_SOURCES:
        st.session_state.data_source = SRC_LIVE
    with st.container(key="inputstrip"):
        c1, c2, c3, c4, c5 = st.columns([1.05, 1.15, 1.35, 1.20, 0.55], gap="small", vertical_alignment="bottom")
        src = c1.selectbox("Dataset", DATA_SOURCES, key="data_source")
        uploaded = c1.file_uploader("Trial log (.csv / .json)", type=["csv", "json"], key="trial_upload") if src == SRC_UPLOAD else None
        df, label = get_active_dataset(uploaded)
        batch, step_idx, max_idx = batch_step_controls(df, c2, c3, weights=fit_ridge_weights(df))

        amb_t = float(st.session_state.ambient_ref)
        amb_rh = float(st.session_state.ambient_rh)
        with c4:
            with st.popover(f"Simulate Weather · {amb_t:.0f}°C / {amb_rh:.0f}%", use_container_width=True):
                st.markdown(
                    '<span style="display:inline-block; background:#DCFCE7; color:#166534; border:1px solid #86EFAC; '
                    'border-radius:999px; padding:2px 9px; font-size:12px; font-weight:800; letter-spacing:0.03em; margin-bottom:2px;">'
                    'M-Cycle What-If Simulation</span>',
                    unsafe_allow_html=True,
                )
                st.caption("Assumed ambient air entering the cooler — used for M-Cycle physics modeling only (does not edit live Supabase readings).")
                st.button(
                    "Typical Afternoon (33°C / 65%)",
                    key="weather_preset_typical",
                    use_container_width=True,
                    on_click=_apply_weather_preset,
                    args=(33.0, 65.0),
                )
                st.button(
                    "Peak Heatwave (37°C / 55%)",
                    key="weather_preset_heatwave",
                    use_container_width=True,
                    on_click=_apply_weather_preset,
                    args=(37.0, 55.0),
                )
                st.button(
                    "Rainy / High Humidity (27°C / 90%)",
                    key="weather_preset_rainy",
                    use_container_width=True,
                    on_click=_apply_weather_preset,
                    args=(27.0, 90.0),
                )
                w1, w2 = st.columns(2, gap="small")
                w1.number_input("Outside temp (°C)", 25.0, 42.0, step=0.5, key="ambient_ref")
                w2.number_input("Outside RH (%)", 40.0, 95.0, step=1.0, key="ambient_rh")
        with c5:
            with st.container(key="mgmt_reset_btn"):
                st.button(
                    "↺ Reset",
                    key="mgmt_reset_demo_btn",
                    use_container_width=True,
                    help="Reset demo state (default batch, 33 °C ambient, Overview)",
                    on_click=handle_action,
                    args=("reset_demo",),
                )

        # G1: Compact single status line inside toolbar (small Preview data tag left, Live check + refresh icon right)
        n_total, n_cooled, n_control = summarize_batch_counts(df)
        st_left, st_right, st_ref = st.columns([3.3, 1.35, 0.30], gap="small", vertical_alignment="center")
        with st_left:
            if src == SRC_LIVE:
                if st.session_state.get("_is_preview_data"):
                    st.markdown(
                        f'<div style="display:flex; align-items:center; gap:8px; flex-wrap:wrap; font-size:12.5px; color:#475569;">'
                        f'<span class="kpi-badge badge-amber" style="margin:0; font-size:12px;">Preview data</span>'
                        f'<span>All <strong>{n_total}</strong> batches ({n_cooled} cooled + {n_control} control) · {len(df)} readings</span>'
                        f'</div>',
                        unsafe_allow_html=True,
                    )
                elif st.session_state.get("_sb_online") and not df.empty:
                    st.markdown(
                        f'<div style="display:flex; align-items:center; gap:8px; flex-wrap:wrap; font-size:12.5px; color:#475569;">'
                        f'<span class="kpi-badge badge-green" style="margin:0; font-size:12px;">Live Supabase</span>'
                        f'<span>All <strong>{n_total}</strong> batches ({n_cooled} cooled + {n_control} control) · {len(df)} readings</span>'
                        f'</div>',
                        unsafe_allow_html=True,
                    )
                else:
                    err = st.session_state.get("_sb_error", "")
                    detail = f" ({err})" if err else ""
                    st.warning(f"Unable to load live Supabase readings{detail}. Click Refresh or switch Dataset to Upload file.")
            else:
                if not df.empty:
                    st.markdown(
                        f'<div style="display:flex; align-items:center; gap:8px; flex-wrap:wrap; font-size:12.5px; color:#475569;">'
                        f'<span class="kpi-badge badge-teal" style="margin:0; font-size:12px;">Uploaded file</span>'
                        f'<span>{label} · {n_total} batches · {len(df)} readings</span>'
                        f'</div>',
                        unsafe_allow_html=True,
                    )
                else:
                    st.info("Upload a `.csv` or `.json` trial file above to inspect batches, charts, and Edge-AI telemetry.")

        if src == SRC_LIVE:
            auto_on = bool(st.session_state.get("live_auto_refresh", False))
            iv = st.session_state.get("live_refresh_interval", "30s")
            last_chk = str(st.session_state.get("_live_last_checked") or datetime.now().strftime("%H:%M"))[:5]
            live_lbl = f"Live check {iv} · {last_chk}" if auto_on else f"Live check off · {last_chk}"
            with st_right:
                with st.popover(live_lbl, use_container_width=True):
                    st.toggle(
                        "Auto-refresh",
                        key="live_auto_refresh",
                        on_change=_save_live_refresh_prefs,
                        help="Checks Supabase using a lightweight 1-row marker query; reruns only when a new reading arrives.",
                    )
                    st.selectbox(
                        "Interval",
                        ["3s", "15s", "30s"],
                        key="live_refresh_interval",
                        on_change=_save_live_refresh_prefs,
                        disabled=not bool(st.session_state.get("live_auto_refresh", False)),
                    )
            with st_ref:
                with st.container(key="farmer_refresh_icon"):
                    if st.button("", icon=":material/refresh:", key="mgmt_inline_refresh_btn", help="Refresh live readings now"):
                        fetch_supabase_readings.clear()
                        st.session_state.pop("_live_marker", None)
                        st.session_state._live_last_checked = datetime.now().strftime("%H:%M:%S")
                        st.rerun()
            if auto_on:
                with st.container(key="mgmt_bg_poller"):
                    if iv == "3s":
                        _live_poller_3s()
                    elif iv == "15s":
                        _live_poller_15s()
                    else:
                        _live_poller_30s()
    return df, label, batch, step_idx, max_idx


if view_mode == "management" and active_nav == "overview":
    df, source_label, sel_batch, sel_step_idx, sel_max_idx = render_input_strip()
else:
    df, source_label = get_active_dataset(None)
    sel_batch, sel_step_idx, sel_max_idx = None, 0, 0

weights = fit_ridge_weights(df)

if view_mode == "management" and active_nav == "overview":
    render_management_headline_strip(df, weights, sel_batch, sel_step_idx, sel_max_idx)

if view_mode == "farmer":
    render_farmer_overview(df, weights)
elif active_nav == "trends":
    render_trends_view(df, weights, sel_batch)
elif active_nav == "roi":
    render_roi_view(df, weights)
elif active_nav == "hardware":
    render_hardware_view(weights, source_label, df)
else:
    render_management_overview(df, weights, sel_batch, sel_step_idx, sel_max_idx)
