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
from datetime import datetime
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

from ml.train_controller import predict_ml_control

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
    "proto_work_split": 30,
    "proto_fan_speed": 65,
    "proto_n_wet": 10,
    "proto_ml_auto": True,
    "proto_ml_eco_fan": True,
    "proto_manual_drip_ml_hr": 44.0,
    # Commercial 480 L bin simulation defaults (1,200x800x680 mm)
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
    # Shared ROI & OPEX defaults (Net BOM CAPEX excl. tools + 3-item consumables OPEX)
    "roi_preset": "Banana (Pisang Berangan / Mas)",
    "roi_capex": 640.56,
    "roi_p_normal": 5.00,
    "roi_batch_kg": 7.5,
    "roi_batches_mo": 8,
    "roi_spoil_amb": 30,
    "roi_spoil_cool": 8,
    "roi_distress_bonus": 1.00,
    "roi_kmno4_cost": 4.00,
    "roi_kmno4_life": 3,
    "roi_cellulose_cost": 20.71,
    "roi_cellulose_life_mo": 6,
    "roi_coir_cost": 23.92,
    "roi_coir_life_mo": 18,
}
for _k, _v in DEFAULT_STATE.items():
    st.session_state.setdefault(_k, _v.copy() if isinstance(_v, dict) else _v)

# Keep widget state alive while those widgets are not rendered (e.g. when switching modes)
for _k in (
    "farmer_crate_idx", "farmer_grade_filter", "farmer_intake_mode", "farmer_thermal_offset",
    "farmer_fan_override", "farmer_pump_override", "farmer_pump_last_pulse_sec", "farmer_pump_last_pulse_at",
    "farmer_water_refilled_at", "farmer_scrubber_replaced_at",
    "data_source", "sel_batch", "sel_step", "ambient_ref", "ambient_rh", "vtot_ls", "work_split_pct", "scrubber_on",
    "proto_work_split", "proto_fan_speed", "proto_n_wet",
    "proto_ml_auto", "proto_ml_eco_fan", "proto_manual_drip_ml_hr",
    "comm_n_fans", "comm_fan_model", "comm_fan_speed", "comm_insul_type", "comm_wall_insul_mm",
    "comm_lid_insul_mm", "comm_work_split", "comm_n_wet", "comm_pad_w", "comm_pad_l", "comm_gap_mm",
    "comm_underplate_h", "comm_scrubber",
    "roi_preset", "roi_capex", "roi_p_normal", "roi_batch_kg", "roi_batches_mo",
    "roi_spoil_amb", "roi_spoil_cool", "roi_distress_bonus",
    "roi_kmno4_cost", "roi_kmno4_life", "roi_cellulose_cost", "roi_cellulose_life_mo",
    "roi_coir_cost", "roi_coir_life_mo",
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

BANANA_KEY = "Banana (Pisang Berangan / Mas)"
CROP_PRESETS = {
    BANANA_KEY: {"price_rm_kg": 5.00, "fama_range": "RM 4.00–5.50/kg (fresh farm-gate / retail)", "batch_kg": 7.5, "batches_per_month": 8, "spoilage_ambient": 30, "spoilage_agrocool": 8, "distress_bonus": 1.00},
    "Tomato (Tanah Tinggi / Lowland)": {"price_rm_kg": 4.50, "fama_range": "RM 2.50–5.00/kg (farm-gate)", "batch_kg": 6.0, "batches_per_month": 10, "spoilage_ambient": 35, "spoilage_agrocool": 10, "distress_bonus": 0.80},
    "Red Chili (Cili Merah Kulai)": {"price_rm_kg": 9.00, "fama_range": "RM 7.00–11.00/kg (farm-gate)", "batch_kg": 5.0, "batches_per_month": 8, "spoilage_ambient": 28, "spoilage_agrocool": 8, "distress_bonus": 1.20},
    "Mustard Greens (Sawi Hijau)": {"price_rm_kg": 3.50, "fama_range": "RM 2.00–4.00/kg (farm-gate)", "batch_kg": 4.0, "batches_per_month": 12, "spoilage_ambient": 40, "spoilage_agrocool": 12, "distress_bonus": 0.50},
}


def compute_roi_metrics(
    *,
    produce_kg_per_batch: float = 7.5,
    batches_per_month: int = 8,
    spoil_no_cool: float = 0.30,
    spoil_cool: float = 0.08,
    p_normal: float = 5.00,
    distress_bonus: float = 1.00,
    capex: float = 640.56,
    kmno4_cost: float = 4.00,
    kmno4_life_batches: int = 3,
    cellulose_cost: float = 20.71,
    cellulose_life_months: int = 6,
    coir_cost: float = 23.92,
    coir_life_months: int = 18,
    grade: str = "A",
) -> dict:
    """Single source of truth for non-double-counted Normal-Price ROI & 3-item OPEX metrics."""
    q_batch = max(0.0, float(produce_kg_per_batch))
    n_mo = max(1, int(batches_per_month))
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

    kmno4_mo = (k_cost / k_life) * n_mo
    cellulose_mo = cel_cost / cel_life_mo
    coir_mo = c_cost / c_life_mo
    opex_mo = kmno4_mo + cellulose_mo + coir_mo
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

    # Monthly & 12-Month (Management Mode steady-state AgroCool operation)
    saved_kg_mo = q_mo * (s0 - s1)
    saved_kg_yr = saved_kg_mo * 12.0
    baseline_sellable_kg_mo = q_mo * (1.0 - s0)
    agrocool_sellable_kg_mo = q_mo * (1.0 - s1)
    open_crate_rev_mo = baseline_sellable_kg_mo * p_dist
    agrocool_rev_mo = agrocool_sellable_kg_mo * p_norm
    gross_benefit_mo = (saved_kg_mo * p_norm) + (baseline_sellable_kg_mo * b_val)
    net_benefit_mo = gross_benefit_mo - opex_mo
    annual_net_benefit = net_benefit_mo * 12.0
    net_profit_1yr = annual_net_benefit - cap
    roi_1yr_pct = (net_profit_1yr / cap) * 100.0 if cap > 0 else 0.0
    payback_months = (cap / net_benefit_mo) if net_benefit_mo > 0 else None

    return {
        "q_batch": q_batch,
        "n_mo": n_mo,
        "q_mo": q_mo,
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
        "capex": cap,
        "kmno4_cost": k_cost,
        "kmno4_life": k_life,
        "cellulose_cost": cel_cost,
        "cellulose_life_mo": cel_life_mo,
        "coir_cost": c_cost,
        "coir_life_mo": c_life_mo,
        "kmno4_mo": kmno4_mo,
        "cellulose_mo": cellulose_mo,
        "coir_mo": coir_mo,
        "opex_per_batch": opex_per_batch,
        "opex_mo": opex_mo,
        "opex_yr": opex_yr,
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
    st.latex(r"\text{OPEX}_{\text{mo}} = \left(\frac{\text{KMnO}_4}{\text{Life}_{\text{batches}}} \times N_{\text{mo}}\right) + \frac{\text{Cellulose}}{\text{Life}_{\text{mo}}} + \frac{\text{Coir}}{\text{Life}_{\text{mo}}}, \qquad \text{OPEX}_{\text{batch}} = \frac{\text{OPEX}_{\text{mo}}}{N_{\text{mo}}}")
    st.latex(r"\text{Net Protected Gain}_{\text{batch}} = \text{Gross Gain}_{\text{batch}} - \text{OPEX}_{\text{batch}}")
    st.info("Hardware CAPEX is excluded from per-batch farmer earnings because the AgroCool crate is a reusable multi-year asset — full CAPEX payback & 1-year ROI are tracked in **Management Mode → ROI & Climate**.")

    st.markdown("#### 2. Live-Substituted Calculation")
    st.markdown(
        f"- **Est. Crate Value:** `{m['agrocool_sellable_kg_batch']:.2f} kg × RM {m['p_batch_achieved']:.2f} =` **RM {m['est_crate_value_batch']:.2f}**\n"
        f"- **Open-Crate Baseline Revenue:** `{m['baseline_sellable_kg_batch']:.2f} kg × RM {m['p_distress']:.2f} =` **RM {m['open_crate_rev_batch']:.2f}**\n"
        f"- **Gross Gain (Per Batch):** `({m['saved_kg_batch']:.2f} kg × RM {m['p_batch_achieved']:.2f}) + ({m['baseline_sellable_kg_batch']:.2f} kg × RM {m['b_batch_eff']:.2f}) = RM {m['saved_kg_batch'] * m['p_batch_achieved']:.2f} + RM {m['baseline_sellable_kg_batch'] * m['b_batch_eff']:.2f} =` **RM {m['gross_benefit_batch']:.2f}**\n"
        f"- **Monthly OPEX (3 Consumables):** `KMnO₄ RM {m['kmno4_mo']:.2f} + Cellulose Pad RM {m['cellulose_mo']:.2f} + Coconut Coir RM {m['coir_mo']:.2f} =` **RM {m['opex_mo']:.2f}/mo** → `÷ {m['n_mo']} batches =` **RM {m['opex_per_batch']:.2f}/batch**\n"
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
        f"| OPEX (3 items) | KMnO₄ (`RM {m['kmno4_mo']:.2f}`) + Cellulose (`RM {m['cellulose_mo']:.2f}`) + Coir (`RM {m['coir_mo']:.2f}`) | `RM {m['opex_mo']:.2f}/mo` (`RM {m['opex_per_batch']:.2f}/batch`) |\n"
        f"| Solar Power | Off-grid 12W solar lid electricity cost | `RM 0.00` |"
    )
    st.caption("Note: Water consumption cost (< RM 0.10/mo) is negligible. Default spoilage rates can be replaced directly with measured bench-trial values in Management Mode.")


@st.dialog("Management ROI & Maintenance Formula", width="large")
def show_mgmt_roi_dialog(m: dict, focus_label: str) -> None:
    st.caption(f"Opened from **{focus_label}** · Monthly throughput `{m['q_mo']:.1f} kg/mo` (`{m['q_batch']:.1f} kg × {m['n_mo']} batches`)")

    st.markdown("#### 1. Symbolic Formulas (Normal-Price Non-Double-Counted Form)")
    st.latex(r"\text{Gross Benefit}_{\text{mo}} = \left(Q_{\text{saved,mo}} \times P_{\text{normal}}\right) + \left(Q_{\text{base,mo}} \times B\right)")
    st.latex(r"\text{OPEX}_{\text{mo}} = \underbrace{\left(\frac{\text{KMnO}_4}{\text{Life}_{\text{batches}}} \times N_{\text{mo}}\right)}_{\text{Scrubber}} + \underbrace{\frac{\text{Cellulose}}{\text{Life}_{\text{mo}}}}_{\text{Wicking Pad}} + \underbrace{\frac{\text{Coir}}{\text{Life}_{\text{mo}}}}_{\text{Insulation Pad}}")
    st.latex(r"\text{Net Benefit}_{\text{mo}} = \text{Gross Benefit}_{\text{mo}} - \text{OPEX}_{\text{mo}}")
    st.latex(r"\text{1-Yr Net Profit} = (\text{Net Benefit}_{\text{mo}} \times 12) - \text{CAPEX}")
    st.latex(r"\text{1-Yr ROI (\%)} = \frac{\text{1-Yr Net Profit}}{\text{CAPEX}} \times 100\%, \qquad \text{Payback (mo)} = \frac{\text{CAPEX}}{\text{Net Benefit}_{\text{mo}}}")

    st.markdown("#### 2. Live-Substituted Calculation")
    payback_str = f"**{m['payback_months']:.1f} months**" if m["payback_months"] is not None else "**N/A (No payback)**"
    st.markdown(
        f"- **Gross Benefit / mo:** `({m['saved_kg_mo']:.2f} kg × RM {m['p_normal']:.2f}) + ({m['baseline_sellable_kg_mo']:.2f} kg × RM {m['distress_bonus']:.2f}) = RM {m['saved_kg_mo'] * m['p_normal']:.2f} + RM {m['baseline_sellable_kg_mo'] * m['distress_bonus']:.2f} =` **RM {m['gross_benefit_mo']:.2f}/mo**\n"
        f"- **Maintenance OPEX / mo (3 Consumables):**\n"
        f"  - `KMnO₄ Scrubber:` `(RM {m['kmno4_cost']:.2f} / {m['kmno4_life']} batches) × {m['n_mo']} = RM {m['kmno4_mo']:.2f}/mo`\n"
        f"  - `Cellulose Wicking Pad:` `RM {m['cellulose_cost']:.2f} / {m['cellulose_life_mo']} mo = RM {m['cellulose_mo']:.2f}/mo`\n"
        f"  - `Coconut Coir Pad:` `RM {m['coir_cost']:.2f} / {m['coir_life_mo']} mo = RM {m['coir_mo']:.2f}/mo`\n"
        f"  - **Total OPEX:** `RM {m['kmno4_mo']:.2f} + RM {m['cellulose_mo']:.2f} + RM {m['coir_mo']:.2f} =` **RM {m['opex_mo']:.2f}/mo** (`RM {m['opex_yr']:.2f}/yr` · `RM {m['opex_per_batch']:.2f}/batch`)\n"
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
        f"| KMnO₄ | Ethylene scrubber (`RM {m['kmno4_cost']:.2f}` / `{m['kmno4_life']}` batches) | `RM {m['kmno4_mo']:.2f}/mo` |\n"
        f"| Cellulose Pad | Wicking pad (`RM {m['cellulose_cost']:.2f}` / `{m['cellulose_life_mo']}` mo) | `RM {m['cellulose_mo']:.2f}/mo` |\n"
        f"| Coconut Coir | Insulation pad (`RM {m['coir_cost']:.2f}` / `{m['coir_life_mo']}` mo) | `RM {m['coir_mo']:.2f}/mo` |\n"
        f"| Solar Power | Off-grid 12W solar lid electricity cost | `RM 0.00` |"
    )
    st.caption("Note: Evaporative water cost (< RM 0.10/mo) is negligible. Default spoilage rates can be replaced directly with measured bench-trial values.")

OPEN_CRATE_RH = 62.0  # typical outdoor afternoon humidity used for the open-crate baseline
DATA_DIR = Path(__file__).parent / "data"

# Calibration constants for data-driven Water & Scrubber estimates
# (replace with measured post-trial Google Sheets values once field trials complete)
DEFAULT_WATER_DAYS_PER_FILL = 3.5       # placeholder until Total_Water_Used_L trial data is collected
DEFAULT_SCRUBBER_DAYS_PER_PACK = 14.0   # placeholder until Scrubber_Depletion_pct trial data is collected
SCRUBBER_DISPLAY_LABEL = "Zeolite / KMnO₄ scrubber"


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
    n_batches = int(labeled["BatchID"].nunique())
    if n_batches >= 4:
        gss = GroupShuffleSplit(n_splits=1, test_size=0.2, random_state=42)
        train_idx, test_idx = next(gss.split(X, y, groups=labeled["BatchID"]))
        validation_mode = "cross_batch"
    else:
        train_idx = np.arange(len(labeled))
        test_idx = train_idx
        validation_mode = "small_trial"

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
        "x_mean": {
            "Temp": float(X["Temp"].mean()),
            "RH": float(X["RH"].mean()),
            "Gas": float(X["Gas"].mean()),
            "Thermal_Hours": float(X["Thermal_Hours"].mean()),
        },
        "mae": float(mean_absolute_error(y.iloc[test_idx], preds)),
        "r2": float(r2_score(y.iloc[test_idx], preds)),
        "validation_mode": validation_mode,
        "n_batches": n_batches,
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


CONTROL_BATCH_KEYWORDS = (
    "indoor", "hightemperature", "high_temp", "hightemp",
    "ambient", "dorm", "room", "car", "control", "uncooled",
)


def is_control_batch(batch_id) -> bool:
    """Return True for control/comparison batches (e.g., B02_Indoor, B03_HighTemperature)."""
    low = str(batch_id).lower()
    return any(kw in low for kw in CONTROL_BATCH_KEYWORDS)


def is_cooled_batch(batch_id) -> bool:
    """Return True for cooled AgroCool vault batches (e.g., B01_AgroCool, LIVE*, DEMO_Grade*)."""
    return not is_control_batch(batch_id)


def format_batch_label(batch_id) -> str:
    """Human-readable label for dropdowns, legends, and summary tables."""
    bid = str(batch_id)
    low = bid.lower()
    if any(k in low for k in ("indoor", "dorm", "room")):
        return f"{bid} (Indoor Control)"
    if any(k in low for k in ("hightemperature", "high_temp", "hightemp", "car")):
        return f"{bid} (High Temperature Control)"
    if is_control_batch(bid):
        return f"{bid} (Control)"
    return bid


def batch_group_label(batch_id) -> str:
    low = str(batch_id).lower()
    if any(k in low for k in ("indoor", "dorm", "room")):
        return "Indoor Control"
    if any(k in low for k in ("hightemperature", "high_temp", "hightemp", "car")):
        return "High Temperature Control"
    if is_control_batch(batch_id):
        return "Control"
    return "Cooled Vault"


def summarize_batch_counts(df: pd.DataFrame) -> tuple[int, int, int]:
    """Return (n_total, n_cooled, n_control) unique batches from the active dataset."""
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
    ("Crate 01", "Pisang Berangan", 7.5, BANANA_KEY, "A", 66.0),
    ("Crate 02", "Tomato", 6.0, "Tomato (Tanah Tinggi / Lowland)", "B", 34.0),
    ("Crate 03", "Kulai Chilli", 5.0, "Red Chili (Cili Merah Kulai)", "C", 15.0),
    ("Crate 04", "Sawi Hijau", 4.0, "Mustard Greens (Sawi Hijau)", "D", 4.0),
]


def _pick_farmer_crates(df: pd.DataFrame, weights: dict) -> list[dict]:
    """Build Farmer Mode crate cards strictly from cooled AgroCool vault batches (excluding controls)."""
    cooled_batches = _sort_batches([b for b in df["BatchID"].unique() if is_cooled_batch(b)])
    if not cooled_batches:
        return []

    intake_modes = st.session_state.get("farmer_intake_mode", {})
    thermal_offsets = st.session_state.get("farmer_thermal_offset", {})

    picked = []
    for crate_idx, batch_id in enumerate(cooled_batches):
        spec = FARMER_CRATE_SPECS[crate_idx % len(FARMER_CRATE_SPECS)]
        _, crop_short, weight_kg, preset_key, _, _ = spec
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
    _, n_cooled, n_control = summarize_batch_counts(df)
    crates = _pick_farmer_crates(df, weights)
    if not crates:
        st.warning("No cooled AgroCool vault batches found in the active dataset. Switch to Management Mode to inspect control batches.")
        return
    for idx, item in enumerate(crates):
        item["orig_idx"] = idx

    # Keep cooled crates in ascending order; urgent Grade C/D cards are highlighted in red
    crates_sorted = crates

    n_urgent = sum(1 for it in crates_sorted if it["ctx"]["grade"] in ("C", "D"))
    n_soon = sum(1 for it in crates_sorted if it["ctx"]["grade"] == "B")
    n_fresh = sum(1 for it in crates_sorted if it["ctx"]["grade"] == "A")

    active_filter = st.session_state.get("farmer_grade_filter", "all")
    filter_defs = [
        ("all", f"All ({len(crates_sorted)})", ""),
        ("urgent", f"🚨 Urgent ({n_urgent})", "urgent-pill"),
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

    sb_status = (
        f'🟢 Live Supabase · {len(df)} readings · {n_cooled} cooled ({n_control} control in Management)'
        if st.session_state.data_source == SRC_LIVE and st.session_state.get("_sb_online")
        else f'🟠 Offline trial · {len(df)} readings · {n_cooled} cooled ({n_control} control in Management)'
    )

    # --- Top Row: Grade Filter Pills + Horizontal Scrollable Strip (Urgent-First) ---
    pill_styles = {
        "A": ("#DCFCE7", "#166534"),
        "B": ("#FEF3C7", "#92400E"),
        "C": ("#FEE2E2", "#B91C1C"),
        "D": ("#FEE2E2", "#991B1B"),
    }
    grade_labels = {"A": "Fresh", "B": "Sell Soon", "C": "Urgent", "D": "Urgent"}
    cards_html = []
    for item in visible_crates:
        c_ctx = item["ctx"]
        g = c_ctx["grade"]
        bg, fg = pill_styles.get(g, ("#F1F5F9", "#334155"))
        is_urgent = g in ("C", "D")
        cls_parts = ["crate-card"]
        if is_urgent:
            cls_parts.append("urgent")
        if item["orig_idx"] == active_idx:
            cls_parts.append("active")
        cards_html.append(
            f'<div class="{" ".join(cls_parts)}" data-ag-action="farmer_crate_{item["orig_idx"]}" role="button" tabindex="0">'
            f'<div><div class="crate-id">{item["crate_id"]} · {c_ctx["batch"]} · Grade {g}</div>'
            f'<div class="crate-crop">{item["crop_short"]} · {item["weight_kg"]:.1f} kg</div>'
            f'<div class="crate-meta">{c_ctx["pred_rem"]:.1f} hrs left</div></div>'
            f'<span class="crate-pill" style="background:{bg}; color:{fg};">Grade {g} · {grade_labels[g]}</span>'
            f'</div>'
        )

    bar_l, bar_r = st.columns([4.2, 1.15], gap="small", vertical_alignment="center")
    with bar_l:
        st.markdown(
            f'<div class="crate-filter-bar" style="margin-bottom:0;">'
            f'<div class="crate-filter-pills">{filter_pills_html}</div>'
            f'<div style="font-size:0.76rem; color:var(--muted); font-weight:600;">{sb_status}</div>'
            f'</div>',
            unsafe_allow_html=True,
        )
    active_crate = crates[active_idx]
    with bar_r:
        with st.popover("+ Start New Batch", use_container_width=True):
            st.markdown(f"**{active_crate['crate_id']} · {active_crate['crop_short']} ({active_crate['weight_kg']:.1f} kg)**")
            st.caption("Reset storage clock to start of cooled trial with initial field heat exposure.")
            intake_opts = [
                "Freshly Picked — starts at 0 °C·h",
                "1-Day Old — ~24 h ambient exposure, +740 °C·h",
            ]
            default_opt = 1 if active_crate["intake_mode"] == "day_old" else 0
            choice = st.radio(
                "Produce condition at intake",
                intake_opts,
                index=default_opt,
                key=f"intake_radio_{active_idx}",
            )
            if st.button("Confirm & Start Batch", key=f"confirm_intake_{active_idx}", use_container_width=True):
                is_day_old = choice.startswith("1-Day Old")
                st.session_state.farmer_intake_mode[active_idx] = "day_old" if is_day_old else "fresh"
                st.session_state.farmer_thermal_offset[active_idx] = 740.0 if is_day_old else 0.0
                st.rerun()
            if active_crate["intake_mode"] is not None:
                if st.button("Restore Demo Crate", key=f"restore_intake_{active_idx}", use_container_width=True):
                    st.session_state.farmer_intake_mode[active_idx] = None
                    st.session_state.farmer_thermal_offset[active_idx] = 0.0
                    st.rerun()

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

    grade = ctx["grade"]
    preset = CROP_PRESETS[sel["preset_key"]]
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
        grade=grade,
    )

    # --- Middle Hero Row (36% Compact 3D Snapshot Left / 64% Enlarged Grade & Value Right) ---
    hero_l, hero_r = st.columns([0.36, 0.64], gap="medium", vertical_alignment="top")
    with hero_l:
        with st.container(border=True, key="farmer_snapshot_card"):
            st.markdown(
                f'<div class="farmer-eyebrow" style="margin-bottom:0;">'
                f'{sel["crate_id"].upper()} · {sel["crop_short"]} · {sel["weight_kg"]:.1f} kg</div>',
                unsafe_allow_html=True,
            )
            hero_ctx = dict(ctx_live)
            hero_ctx["batch"] = f"{sel['crate_id']} · {sel['crop_short']}"
            render_3d(hero_ctx, 265, produce_kg=sel["weight_kg"], viewer_mode="farmer_compact")

            st.markdown(
                f'<div style="display:grid; grid-template-columns:1fr 1fr; gap:10px; margin-top:2px;">'
                f'<div style="background:#F8FAFC; border:1px solid #E2E8E4; border-radius:12px; padding:12px 14px;">'
                f'<div style="font-size:0.68rem; font-weight:800; text-transform:uppercase; letter-spacing:.06em; color:var(--muted);">Chamber Temp</div>'
                f'<div style="font-family:\'JetBrains Mono\',monospace; font-variant-numeric:tabular-nums; font-size:1.18rem; font-weight:700; color:#0F172A; margin-top:4px;">{ctx["temp"]:.1f} °C</div>'
                f'</div>'
                f'<div style="background:#F8FAFC; border:1px solid #E2E8E4; border-radius:12px; padding:12px 14px;">'
                f'<div style="font-size:0.68rem; font-weight:800; text-transform:uppercase; letter-spacing:.06em; color:var(--muted);">Humidity</div>'
                f'<div style="font-family:\'JetBrains Mono\',monospace; font-variant-numeric:tabular-nums; font-size:1.18rem; font-weight:700; color:#0F172A; margin-top:4px;">{ctx["rh"]:.0f}% RH</div>'
                f'</div></div>'
                f'<div style="font-size:0.75rem; color:#64748B; margin-top:14px; line-height:1.4;">'
                f'Full M-Cycle &amp; airflow cutaway available in Management Mode.</div>',
                unsafe_allow_html=True,
            )

    with hero_r:
        anim = "awake-card" if animate_now else ""
        hours_html = animated_number_span(ctx["pred_rem"], decimals=1, suffix=" hrs", animate_now=animate_now)
        nxt, hrs_to_next = grade_countdown(ctx["pred_rem"], grade)
        countdown = (
            f'<div class="countdown-pill" style="margin-top:0;">⏳ Drops to Grade {nxt} in ~{hrs_to_next:.0f} h</div>'
            if nxt else '<div class="countdown-pill urgent" style="margin-top:0;">🚨 Urgent — sell or process today</div>'
        )
        led_map = {
            "A": ("#22C55E", "Green LED"),
            "B": ("#F59E0B", "Yellow LED"),
            "C": ("#EA580C", "Amber/Red LED"),
            "D": ("#DC2626", "Red LED"),
        }
        led_col, led_lbl = led_map.get(grade, ("#22C55E", "Green LED"))
        intake_badge_html = ""
        if sel["intake_mode"] == "day_old":
            intake_badge_html = '<span class="intake-badge day-old" style="margin-top:0;">Intake: 1-Day Old (+740 °C·h)</span>'
        elif sel["intake_mode"] == "fresh":
            intake_badge_html = '<span class="intake-badge fresh" style="margin-top:0;">Intake: Freshly Picked (0 °C·h)</span>'
        if is_manual:
            fan_txt = "ML Auto" if fan_ov == "Auto" else fan_ov
            pump_txt = "ML Auto" if pump_ov == "Auto" else pump_ov
            ctrl_badge_html = f'<span class="intake-badge day-old" style="margin-top:0;">Manual Backup Active · Fan {fan_txt} · {pump_txt}</span>'
        else:
            ctrl_badge_html = '<span class="intake-badge fresh" style="margin-top:0;">Control: ML Auto</span>'

        # Compact A -> B -> C -> D horizontal status indicator bar
        grade_steps_html = "".join(
            f'<span style="display:inline-flex; align-items:center; justify-content:center; padding:4px 11px; border-radius:999px; font-size:0.74rem; font-weight:800; '
            f'{"background:" + GRADE_COLOR[g_step] + "; color:#FFFFFF; box-shadow:0 2px 6px rgba(15,23,42,0.16);" if g_step == grade else "background:#F1F5F3; color:#64748B; border:1px solid #E2E8E4;"}">'
            f'Grade {g_step}</span>'
            + ('<span style="color:#94A3B8; font-size:0.72rem; font-weight:700;">→</span>' if g_step != "D" else "")
            for g_step in ("A", "B", "C", "D")
        )

        with st.container(border=True, key="farmer_decision_card"):
            st.markdown(
                f'<div style="height:4px; border-radius:4px; background:{GRADE_COLOR[grade]}; margin:0 0 2px 0;"></div>',
                unsafe_allow_html=True,
            )
            if is_manual:
                dh_l, dh_r = st.columns([0.78, 0.22], vertical_alignment="center")
                dh_l.markdown(
                    f'<div style="display:flex; flex-wrap:wrap; align-items:center; gap:6px;">'
                    f'<span class="farmer-eyebrow" style="margin-bottom:0; margin-right:6px;">Primary decision · {sel["crate_id"].upper()}</span>'
                    f'<span class="led-pill" style="margin-top:0;"><span class="led-dot" style="background:{led_col};"></span>{led_lbl}</span>'
                    f'{ctrl_badge_html}{intake_badge_html}</div>',
                    unsafe_allow_html=True,
                )
                with dh_r:
                    with st.container(key="farmer_reset_ml_btn"):
                        if st.button("Reset to ML Auto", key=f"reset_ml_auto_top_{active_idx}", use_container_width=True):
                            st.session_state.farmer_fan_override[active_idx] = "Auto"
                            st.session_state.farmer_pump_override[active_idx] = "Auto"
                            st.session_state.farmer_pump_last_pulse_sec[active_idx] = 0
                            st.session_state.farmer_pump_last_pulse_at[active_idx] = None
                            st.rerun()
            else:
                st.markdown(
                    f'<div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">'
                    f'<div class="farmer-eyebrow" style="margin-bottom:0;">Primary decision · {sel["crate_id"].upper()}</div>'
                    f'<div style="display:flex; flex-wrap:wrap; align-items:center; gap:6px;">'
                    f'<span class="led-pill" style="margin-top:0;"><span class="led-dot" style="background:{led_col};"></span>{led_lbl}</span>'
                    f'{ctrl_badge_html}{intake_badge_html}</div></div>',
                    unsafe_allow_html=True,
                )

            st.markdown(
                f'<div class="{anim}">'
                f'<div style="display:flex; justify-content:space-between; align-items:center; gap:18px; flex-wrap:wrap; margin:4px 0 14px 0;">'
                f'<div>'
                f'<div style="font-family:\'JetBrains Mono\',monospace; font-variant-numeric:tabular-nums; font-size:clamp(2.6rem,4.4vw,3.5rem); font-weight:800; color:{GRADE_COLOR[grade]}; letter-spacing:-0.03em; line-height:1.02;">{hours_html}</div>'
                f'<div style="font-size:1.0rem; color:#334155; margin-top:6px;">About <strong>{ctx["pred_rem"] / 24.0:.1f} days</strong> of Grade-A shelf life left.</div>'
                f'</div>'
                f'<div style="width:104px; height:104px; border-radius:50%; background:{GRADE_COLOR[grade]}; color:#FFFFFF; display:flex; flex-direction:column; align-items:center; justify-content:center; box-shadow:0 10px 22px rgba(15,23,42,0.18); flex-shrink:0;">'
                f'<span style="font-size:0.68rem; font-weight:800; letter-spacing:0.1em; opacity:0.92;">GRADE</span>'
                f'<span style="font-size:2.75rem; font-weight:800; line-height:1;">{grade}</span></div></div>'
                f'<div style="font-size:1.04rem; font-weight:800; color:#0F172A; line-height:1.4; margin-bottom:14px;">{ADVICE[grade]}</div>'
                f'<div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px; padding-top:14px; border-top:1px solid #E2E8E4;">'
                f'<div style="display:inline-flex; align-items:center; gap:5px; flex-wrap:wrap;">{grade_steps_html}</div>'
                f'{countdown}'
                f'</div></div>',
                unsafe_allow_html=True,
            )

        # Enlarged Crate Value & Net Gain Card with top-right "?" button -> @st.dialog
        with st.container(border=True, key="farmer_roi_card"):
            fh_l, fh_r = st.columns([0.90, 0.10], vertical_alignment="center")
            fh_l.markdown(
                '<div class="farmer-eyebrow" style="margin-bottom:0;">Est. crate value &amp; net gain</div>',
                unsafe_allow_html=True,
            )
            if fh_r.button("?", key="roi_help_farmer_batch", help="View formula & calculation breakdown"):
                show_farmer_roi_dialog(farmer_roi, sel["crate_id"], sel["crop_short"])
            net_gain = farmer_roi["net_protected_gain_batch"]
            gain_bg = "#DCFCE7" if net_gain >= 0 else "#FEE2E2"
            gain_fg = "#166534" if net_gain >= 0 else "#B91C1C"
            gain_sign = "+" if net_gain >= 0 else "-"
            st.markdown(
                f'<div style="display:flex; align-items:center; flex-wrap:wrap; gap:14px; margin-top:2px;">'
                f'<div style="font-family:\'JetBrains Mono\',monospace; font-variant-numeric:tabular-nums; font-size:2.0rem; font-weight:800; color:#0F172A; line-height:1.1;">RM {farmer_roi["est_crate_value_batch"]:.2f}</div>'
                f'<div class="micro-roi-gain" style="margin-top:0; font-size:0.84rem; padding:5px 12px; background:{gain_bg}; color:{gain_fg};">'
                f'{gain_sign}RM {abs(net_gain):.2f} net protected vs. open crate (RM {farmer_roi["open_crate_rev_batch"]:.2f})</div>'
                f'</div>'
                f'<div class="est-note" style="margin-top:12px;">Gross gain RM {farmer_roi["gross_benefit_batch"]:.2f} − OPEX RM {farmer_roi["opex_per_batch"]:.2f}/batch · '
                f'{sel["weight_kg"]:.1f} kg {sel["crop_short"]} (RM {farmer_roi["p_batch_achieved"]:.2f}/kg)</div>',
                unsafe_allow_html=True,
            )

    st.write("")

    # --- Bottom Row: 4 Equal-Height Health, Inline Backup Controls & Solar Telemetry Cards ---
    t, rh = ctx["temp"], ctx["rh"]
    if t <= 26.5:
        t_stat, t_col, t_tip = ("Cool enough", LEAF, "Produce is staying crisp and fresh.")
    elif t <= 29.0:
        t_stat, t_col, t_tip = ("Getting warm", "#D97706", "Keep lid closed and check water tank.")
    else:
        t_stat, t_col, t_tip = ("Too warm", TOMATO, "Move crate to shade and refill water.")

    if rh < 80:
        rh_stat, rh_col, rh_tip = ("Too Dry", "#D97706", "Produce may shrivel. Check wet pads.")
    elif rh <= 92:
        rh_stat, rh_col, rh_tip = ("Optimal", LEAF, "Ideal moisture preserves weight.")
    else:
        rh_stat, rh_col, rh_tip = ("Too Humid", TOMATO, "Mould risk. Crack lid briefly to vent.")
    rh_pos = min(97.0, max(3.0, ((rh - 50.0) / 50.0) * 100.0))

    crate_key_slug = f"{sel['crate_id'].lower().replace(' ', '_')}_{active_idx}"
    fan_pct_num = None if fan_ov == "Auto" else (0 if fan_ov == "Off" else int(str(fan_ov).replace("%", "")))

    with st.container(key="farmer_bottom_row"):
        b1, b2, b3, b4 = st.columns(4, gap="medium")

        # Card 1: CRATE TEMPERATURE + Fan Backup Popover (draggable slider)
        with b1:
            with st.container(border=True, key="farmer_bento_0"):
                st.markdown(
                    f'<div><div class="farmer-eyebrow">🌡️ Crate temperature</div>'
                    f'<div class="bento-val">{t:.1f} °C</div>'
                    f'<div style="font-size:0.82rem; font-weight:700; color:{t_col}; margin-top:6px;">{t_stat} · Internal chamber sensor</div>'
                    f'<div class="chip-tip" style="margin-top:6px;">{t_tip}</div></div>',
                    unsafe_allow_html=True,
                )
                with st.container(key="farmer_bento_foot_0"):
                    fan_btn_lbl = f"Fan Backup · {fan_ov}"
                    with st.popover(fan_btn_lbl, use_container_width=True):
                        is_fan_manual = fan_ov != "Auto"
                        fan_mode_tag = "ML Auto" if not is_fan_manual else f"Manual ({fan_ov})"
                        st.markdown(f"**Fan Backup:** `{fan_mode_tag}`")
                        fan_mode_choice = st.radio(
                            "Fan control mode",
                            ["ML Auto", "Manual"],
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
                            disabled=(fan_mode_choice == "ML Auto"),
                            key=f"fan_speed_slider_{crate_key_slug}",
                        )
                        new_fan_ov = "Auto" if fan_mode_choice == "ML Auto" else f"{int(slider_val)}%"
                        if new_fan_ov != fan_ov:
                            st.session_state.farmer_fan_override[active_idx] = new_fan_ov
                            st.rerun()
                        if fan_mode_choice == "Manual":
                            st.caption(f"Fan locked to **{int(slider_val)}%**. ML freshness monitoring continues.")
                        else:
                            st.caption("Managed automatically by Edge-AI.")

        # Card 2: HUMIDITY + Water Pump Popover (moved from Water & Scrubber)
        with b2:
            with st.container(border=True, key="farmer_bento_1"):
                st.markdown(
                    f'<div><div class="farmer-eyebrow">💧 Humidity</div>'
                    f'<div class="bento-val">{rh:.0f}% RH <span style="font-size:0.82rem; font-weight:700; color:{rh_col};">· {rh_stat}</span></div>'
                    f'<div class="rh-zone-wrap" style="margin-top:10px;"><div class="rh-zone-bar"><div class="rh-marker" style="left:{rh_pos:.1f}%;"></div></div>'
                    f'<div class="rh-zone-labels"><span>&lt;80% Dry</span><span>80–92% Optimal</span><span>&gt;92% Humid</span></div></div>'
                    f'<div class="chip-tip" style="margin-top:8px;">{rh_tip}</div></div>',
                    unsafe_allow_html=True,
                )
                with st.container(key="farmer_bento_foot_1"):
                    pump_high_rh_warn = (pump_ov == "Pump ON") and (rh > 92.0)
                    if pump_high_rh_warn:
                        st.markdown(
                            '<div style="font-size:0.72rem; font-weight:700; color:#92400E; background:#FEF3C7; border:1px solid #FDE68A; border-radius:8px; padding:5px 8px; line-height:1.35;">'
                            '⚠ RH &gt;92% — prolonged pumping may cause condensation or mold.</div>',
                            unsafe_allow_html=True,
                        )
                    pump_short = {"Auto": "Auto", "Pump ON": "ON", "Pump OFF": "OFF"}.get(pump_ov, "Auto")
                    pump_btn_lbl = f"Water Pump · {pump_short}" + (" ⚠" if pump_high_rh_warn else "")
                    with st.popover(pump_btn_lbl, use_container_width=True):
                        pump_mode_tag = "ML Auto" if pump_ov == "Auto" else f"Manual ({pump_ov})"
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

        # Card 3: WATER & SCRUBBER (Est. badge + Maintenance Popover)
        with b3:
            with st.container(border=True, key="farmer_bento_2"):
                st.markdown(
                    f'<div><div class="farmer-eyebrow" style="display:flex; align-items:center;">💦 Water &amp; Scrubber<span class="est-pill" title="Estimated from trial usage rate — not a live tank sensor.">Est.</span></div>'
                    f'<div class="care-row" style="margin-top:6px;"><div class="care-head"><span>Water tank (~{water_days_left:.1f} d)</span><span style="color:#0284C7;">{water_pct}%</span></div>'
                    f'<div class="care-track"><div class="care-fill" style="width:{water_pct}%; background:linear-gradient(90deg,#38BDF8,#0284C7);"></div></div></div>'
                    f'<div class="care-row"><div class="care-head"><span>{SCRUBBER_DISPLAY_LABEL} (~{scrubber_days_left:.0f} d)</span><span style="color:#A21CAF;">{scrubber_pct}%</span></div>'
                    f'<div class="care-track"><div class="care-fill" style="width:{scrubber_pct}%; background:linear-gradient(90deg,#E879F9,#A21CAF);"></div></div></div>'
                    f'<div class="est-note" style="margin-top:6px;">Estimated from trial usage rate — not a live tank sensor.</div>'
                    f'<div class="next-action" style="margin-top:8px; font-size:0.78rem; padding:6px 8px;">{next_action(ctx_live)}</div></div>',
                    unsafe_allow_html=True,
                )
                with st.container(key="farmer_bento_foot_2"):
                    with st.popover("Maintenance", use_container_width=True):
                        st.markdown(f"**{sel['crate_id']} · Maintenance Resets**")
                        if st.button("Refilled Water", key=f"refill_water_{crate_key_slug}", use_container_width=True):
                            now_iso = datetime.now().isoformat(timespec="seconds")
                            st.session_state.farmer_water_refilled_at[active_idx] = now_iso
                            st.toast(f"{sel['crate_id']}: Water tank reset to 100% ({now_iso[11:]})")
                            st.rerun()
                        if st.button("Replaced Scrubber", key=f"replace_scrub_{crate_key_slug}", use_container_width=True):
                            now_iso = datetime.now().isoformat(timespec="seconds")
                            st.session_state.farmer_scrubber_replaced_at[active_idx] = now_iso
                            st.toast(f"{sel['crate_id']}: Scrubber life reset to 100% ({now_iso[11:]})")
                            st.rerun()
                        st.caption("Resets the data-driven estimate timer (no live tank/scrubber sensor).")

        # Card 4: SOLAR & BATTERY (3-State Real Telemetry Ready + ESP32 Payload Popover)
        with b4:
            with st.container(border=True, key="farmer_bento_3"):
                sol_chg = ctx.get("solar_charging")
                batt_live = ctx.get("battery_pct")
                batt_v = ctx.get("battery_v")

                if batt_live is not None and sol_chg is not None:
                    chg_lbl = "Charging" if sol_chg else "On Battery"
                    chg_cls = "badge-green" if sol_chg else "badge-slate"
                    v_str = f" · {batt_v:.2f} V" if batt_v is not None else ""
                    solar_body = (
                        f'<div><div class="farmer-eyebrow">☀️ Solar &amp; Battery</div>'
                        f'<div class="bento-val">{batt_live:.0f}% <span class="kpi-badge {chg_cls}" style="vertical-align:middle; margin-top:0;">{chg_lbl}{v_str}</span></div>'
                        f'<div class="care-row" style="margin-top:10px;"><div class="care-track"><div class="care-fill" style="width:{batt_live:.0f}%; background:linear-gradient(90deg,#4ADE80,#15803D);"></div></div></div>'
                        f'<div class="chip-tip" style="margin-top:8px;">Lid solar panel · off-grid power for fan &amp; ESP32.</div></div>'
                    )
                elif sol_chg is not None:
                    sol_head = "Solar Charging" if sol_chg else "On Battery (No Sun)"
                    sol_col = LEAF if sol_chg else "#475569"
                    solar_body = (
                        f'<div><div class="farmer-eyebrow">☀️ Solar &amp; Battery</div>'
                        f'<div class="bento-val" style="font-size:1.25rem; color:{sol_col};">{sol_head}</div>'
                        f'<div class="chip-tip" style="margin-top:8px;">Charger status pin detected · Lid solar panel · off-grid power for fan &amp; ESP32.</div></div>'
                    )
                else:
                    solar_body = (
                        f'<div><div class="farmer-eyebrow">☀️ Solar &amp; Battery</div>'
                        f'<div style="font-size:1.12rem; font-weight:800; color:#0F172A; margin-top:2px;">Awaiting Solar Sensor</div>'
                        f'<span class="kpi-badge badge-slate" style="margin-top:6px;">No live signal</span>'
                        f'<div class="care-row" style="margin-top:10px;"><div class="care-track"><div class="care-fill" style="width:0%; background:#CBD5E1;"></div></div></div>'
                        f'<div class="chip-tip" style="margin-top:8px;">Connect charger status pin, voltage divider, or INA219 to display live power status. Lid solar panel · off-grid power for fan &amp; ESP32.</div></div>'
                    )

                st.markdown(solar_body, unsafe_allow_html=True)
                with st.container(key="farmer_bento_foot_3"):
                    with st.popover("ESP32 Payload", use_container_width=True):
                        st.json({
                            "crate_id": sel["crate_id"].lower().replace(" ", "-"),
                            "mode": "manual_backup" if is_manual else "ml_auto",
                            "fan_pct": "ml_auto" if fan_pct_num is None else fan_pct_num,
                            "pump_state": ("ON" if pump_ov == "Pump ON" else "OFF") if pump_ov != "Auto" else "ml_auto",
                            "pulse_sec": pulse_sec_val,
                            "updated_at": pulse_at_val or datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
                        })
                        st.caption("UI preview — connect Supabase `device_commands` for two-way remote actuation.")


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
            icon=_SVG["thermometer"],
            icon_bg="#E0F2FE",
            animate_now=False,
            stagger_idx=0,
        ),
        render_kpi_card(
            label="M-Cycle supply air",
            value_html=f"{sim.t_supply_c:.1f} °C",
            badge_text=f"ε_wb {sim.eps_wb * 100:.0f}% · WB {sim.t_wb_c:.1f}° / DP {sim.t_dp_c:.1f}°",
            badge_cls="badge-aqua",
            icon=_SVG["wind"],
            icon_bg="#E0F2FE",
            animate_now=False,
            stagger_idx=1,
        ),
        render_kpi_card(
            label="Chamber RH & Edge-AI",
            value_html=f"{sim.rh_chamber_pct:.1f}%",
            badge_text=f"Grade {sim_grade} · {sim_rem:.1f} h{scrub_tag}",
            badge_cls="badge-green" if (rh_ok and sim_grade == "A") else "badge-amber",
            icon=_SVG["leaf"],
            icon_bg="#DCFCE7",
            animate_now=False,
            stagger_idx=2,
        ),
        render_kpi_card(
            label="Cooling power & water",
            value_html=f"{sim.q_cooling_w:.1f} W",
            badge_text=f"Est. Tank {ctx['water_pct']}% · Scrubber {ctx['scrubber_pct']}% · {sim.evap_ml_hr:.0f} mL/h",
            badge_cls="badge-purple",
            icon=_SVG["droplet"],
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
        fig.add_vline(x=r_mark, line_dash="dot", line_color="#CBD5E1", line_width=1, annotation_text=lbl, annotation_position="bottom", annotation_yshift=8, annotation_font=dict(size=9, color="#64748B"))
    fig.add_trace(go.Scatter(x=[best_row["r_pct"]], y=[best_row["t_chamber_c"]], mode="markers", name=f"Optimal r={int(best_row['r_pct'])}%", marker=dict(size=12, color=MANGO, symbol="star", line=dict(color="#0F172A", width=1))))
    style_plotly(fig, title, "Working air split r (%)", "Temperature (°C)", height=340, right_margin=96)
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False}, key=f"split_sweep_{key_suffix}")


def _render_axial_profile_chart(sim: BoxSimulationResult, key_suffix: str) -> None:
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=sim.x_mm, y=sim.t_dry_profile, mode="lines", name="Dry product channel (top→bottom)", line=dict(color=AQUA, width=3)))
    fig.add_trace(go.Scatter(x=sim.x_mm, y=sim.t_wet_profile, mode="lines", name="Wet working channel (bottom→top)", line=dict(color="#E11D48", width=2.5)))
    fig.add_trace(go.Scatter(x=sim.x_mm, y=sim.t_surf_profile, mode="lines", name="Wet cellulose pad surface", line=dict(color=LEAF, width=2, dash="dot")))
    fig.add_hline(y=sim.t_wb_c, line_dash="dot", line_color="#94A3B8", annotation_text=f"WB {sim.t_wb_c:.1f} °C", annotation_position="top right", annotation_font=dict(size=10, color="#64748B"))
    style_plotly(fig, "1-D counterflow axial temperature profile", "Distance down plate (mm · 0=top fan, max=bottom plenum)", "Temperature (°C)", height=340, right_margin=96)
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False}, key=f"axial_prof_{key_suffix}")


def _render_ml_machine_monitor(cfg: BoxSimulationConfig, sim: BoxSimulationResult, weights: dict) -> None:
    """Render live ML-adjusted peristaltic pump dosing, cotton-thread drip rate, 5V pulse & fan telemetry."""
    is_proto = cfg.insulation_mode == "prototype_composite"
    n_threads = 20 if is_proto else 40
    valve_ref_ml_hr = 55.0 if is_proto else 220.0
    dosing_ml_hr = max(0.1, float(sim.evap_ml_hr))
    vs_valve_pct = ((dosing_ml_hr - valve_ref_ml_hr) / valve_ref_ml_hr) * 100.0

    # Standard 20 drops/mL (0.05 mL/drop) across cotton wicking threads
    drops_per_min = (dosing_ml_hr * 20.0) / 60.0
    per_thread_min = drops_per_min / n_threads
    sec_per_drop = 60.0 / max(per_thread_min, 1e-4)

    # 5V peristaltic pump @ 0.8 mL/s over a 5-min (300 s) control window
    ml_per_5min = dosing_ml_hr / 12.0
    pulse_s = ml_per_5min / 0.8
    duty_pct = (pulse_s / 300.0) * 100.0
    avg_pump_w = 1.5 * (duty_pct / 100.0)

    fan_v_rail = 5.0 if is_proto else 12.0
    fan_v_now = fan_v_rail * (float(cfg.fan_speed_pct) / 100.0)
    tank_h = min(float(sim.tank_runtime_hr), 999.0)

    st.markdown(
        f'<div style="background:#FFFFFF; border:1px solid var(--line); border-radius:16px; padding:1rem 1.25rem; margin:0.65rem 0 0.85rem; box-shadow:0 3px 12px rgba(15,23,42,0.04);">'
        f'<div style="display:grid; grid-template-columns:repeat(4, minmax(0, 1fr)); gap:16px;">'
        f'<div><div style="font-size:0.75rem; font-weight:700; color:var(--muted);">Peristaltic pump dosing</div>'
        f'<div style="font-family:\'JetBrains Mono\',monospace; font-variant-numeric:tabular-nums; font-size:1.55rem; font-weight:700; color:var(--ink); margin:4px 0;">{dosing_ml_hr:.1f} mL/h</div>'
        f'<span class="kpi-badge badge-green">↑ ML Auto · {vs_valve_pct:+.0f}% vs {valve_ref_ml_hr:.0f} mL/h valve</span></div>'
        f'<div><div style="font-size:0.75rem; font-weight:700; color:var(--muted);">Drip rate ({n_threads} cotton threads)</div>'
        f'<div style="font-family:\'JetBrains Mono\',monospace; font-variant-numeric:tabular-nums; font-size:1.55rem; font-weight:700; color:var(--ink); margin:4px 0;">{drops_per_min:.1f} drops/min</div>'
        f'<span class="kpi-badge badge-slate">↑ {per_thread_min:.2f}/thread (1 / {sec_per_drop:.0f}s)</span></div>'
        f'<div><div style="font-size:0.75rem; font-weight:700; color:var(--muted);">5V pump pulse (0.8 mL/s)</div>'
        f'<div style="font-family:\'JetBrains Mono\',monospace; font-variant-numeric:tabular-nums; font-size:1.55rem; font-weight:700; color:var(--ink); margin:4px 0;">{pulse_s:.1f} s / 5 min</div>'
        f'<span class="kpi-badge badge-slate">↑ Duty {duty_pct:.1f}% · {avg_pump_w:.3f} W avg</span></div>'
        f'<div><div style="font-size:0.75rem; font-weight:700; color:var(--muted);">Fan speed &amp; tank runtime</div>'
        f'<div style="font-family:\'JetBrains Mono\',monospace; font-variant-numeric:tabular-nums; font-size:1.55rem; font-weight:700; color:var(--ink); margin:4px 0;">{cfg.fan_speed_pct:.0f}% · {tank_h:.0f} h</div>'
        f'<span class="kpi-badge badge-green">↑ {fan_v_now:.2f} V · ML R²={weights["r2"]:.3f}</span></div>'
        f'</div></div>',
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
        render_impact_strip(weights, ctx)


def _render_prototype_sim_tab(df: pd.DataFrame, ctx: dict, weights: dict) -> None:
    amb_t = float(st.session_state.ambient_ref)
    amb_rh = float(st.session_state.ambient_rh)

    with st.container(border=True):
        # ML Digital Twin Auto-Control Bar (5V peristaltic pump dosing + optional 55–65% eco-fan trim)
        ml_c1, ml_c2, ml_c3 = st.columns([1.45, 1.25, 1.15], vertical_alignment="bottom")
        ml_auto = ml_c1.toggle(
            "ML Digital Twin Auto-Drip (5V peristaltic pump)",
            key="proto_ml_auto",
            help="Live-adjusts 5V peristaltic pump dosing (1.20× evap across 20 boiled cotton threads) as you drag ambient temperature and humidity — preventing night-time leaking and afternoon dry-out.",
        )
        ml_eco_fan = ml_c2.toggle(
            "ML Eco-Fan Trim (55–65% PWM)",
            key="proto_ml_eco_fan",
            disabled=not ml_auto,
            help="Optional: trims fan down to 55% during cool nights or light load (-31% fan power, only +0.03 °C) while holding 65% peak cooling in hot afternoons.",
        )
        if ml_auto:
            ml_c3.caption("🤖 **Digital Twin active** · Drag Temp/RH above to watch pump & fan auto-adjust")
        else:
            ml_c3.slider(
                "Manual pump drip rate (mL/h)",
                5.0,
                100.0,
                step=1.0,
                key="proto_manual_drip_ml_hr",
                help="Fixed manual peristaltic dosing rate to compare against ML Auto-Drip.",
            )

        prod_kg, load_mode, load_badge = 7.5, "full", f"{ctx['batch']} (7.5 kg)"
        c2, c3 = st.columns([1.2, 1.1], gap="medium")
        r_pct = c2.slider("Working air split r (%)", 20, 75, step=1, key="proto_work_split")
        c2.caption(_ratio_caption(int(r_pct)))

        # Compute ML Digital Twin predictions (live from ambient T, RH & produce load)
        n_threads_est = max(2, int(st.session_state.get("proto_n_wet", 10)) * 2)
        eco_fan_active = bool(ml_auto and ml_eco_fan)
        manual_fan_val = c3.slider(
            "Top fan speed (%)",
            20,
            100,
            step=5,
            key="proto_fan_speed",
            disabled=eco_fan_active,
        )
        ml_ctrl = predict_ml_control(
            amb_t,
            amb_rh,
            prod_kg,
            eco_fan_trim=eco_fan_active,
            manual_fan_pct=float(manual_fan_val),
            n_threads=n_threads_est,
        )
        fan_spd = float(ml_ctrl["fan_speed_pct"]) if eco_fan_active else float(manual_fan_val)
        if eco_fan_active:
            c3.caption(
                f"ML Eco-Fan: **{fan_spd:.0f}%** (`{ml_ctrl['v_eff']:.2f} V` · `-{ml_ctrl['fan_saved_vs_100_pct']:.0f}%` watts vs 5V)"
            )
        else:
            c3.caption(f"1 × 8025 5V axial fan · `{5.0 * fan_spd / 100.0:.2f} V` eff. · top-to-bottom flow")

        st.markdown(
            '<div style="background:#F8FAFC; border:1px solid var(--line); border-radius:10px; padding:9px 12px; margin:8px 0 10px 0; font-size:0.78rem; color:var(--muted);">'
            '<strong style="color:var(--ink);">Prototype Hardware Specifications (Locked):</strong> '
            '10W / 10D Al Core (1.0 mm) · 3.0 mm Gap · 20 mm XPE Lid · 240×200 mm Cellulose Pad · 25 mm Plenum · Passive KMnO₄ Scrubber'
            '</div>',
            unsafe_allow_html=True,
        )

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
        lid_insul_mm=20.0,
        pad_width_mm=240.0,
        pad_length_mm=200.0,
        pad_dry_thick_mm=0.4,
        underplate_height_mm=25.0,
        scrubber_mode="passive",
        scrubber_on=True,
        scrubber_watts=0.0,
        baseline_gas_ppm=float(ctx["gas"]),
        override_flow_ls=None,
    )
    sim = run_cached_solver(cfg.__dict__)
    sweep_rows = run_cached_split_sweep(cfg.__dict__)
    fan_spec = FAN_PRESETS[cfg.fan_model]

    # Live peristaltic pump dosing telemetry (ML Auto-Drip vs Manual fixed rate)
    n_threads_live = max(2, cfg.n_wet_channels * 2)
    if ml_auto:
        # Scale ML prediction proportionally if core channels/gap differ from the 10W/10D baseline
        base_ml_drip = float(ml_ctrl["drip_rate_ml_hr"])
        phys_target_drip = 1.20 * sim.evap_ml_hr
        is_default_geom = (cfg.n_wet_channels == 10 and cfg.n_dry_channels == 10 and abs(cfg.channel_gap_mm - 3.0) < 0.05 and int(r_pct) == 30)
        eff_drip = base_ml_drip if is_default_geom else max(3.0, round(phys_target_drip, 1))
    else:
        eff_drip = float(st.session_state.proto_manual_drip_ml_hr)

    eff_dpm = round((eff_drip / 60.0) / 0.05, 1)
    eff_dpm_thread = eff_dpm / max(1, n_threads_live)
    eff_sec_drop = 60.0 / max(eff_dpm_thread, 0.01)
    eff_pulse = round((eff_drip / 12.0) / 0.80, 1)  # 5V mini peristaltic pump @ 0.80 mL/s
    eff_duty_pct = min(100.0, 100.0 * eff_pulse / 300.0)
    eff_pump_w = 1.50 * (eff_duty_pct / 100.0)
    eff_water_saved = max(0.0, 100.0 * (1.0 - eff_drip / 55.3))
    eff_tank_hr = (cfg.reservoir_liters * 1000.0) / max(eff_drip, 0.5)

    with st.container(border=True):
        m1, m2, m3, m4 = st.columns(4)
        r2_str = f"ML R²={ml_ctrl['drip_r2']:.3f}" if ml_auto else "Manual mode"
        drip_delta = f"ML Auto · -{eff_water_saved:.0f}% vs 55 mL/h valve" if ml_auto else "Manual fixed dosing"
        m1.metric(
            "Peristaltic pump dosing",
            f"{eff_drip:.1f} mL/h",
            delta=drip_delta,
            delta_color="normal" if ml_auto else "off",
        )
        m2.metric(
            f"Drip rate ({n_threads_live} cotton threads)",
            f"{eff_dpm:.1f} drops/min",
            delta=f"{eff_dpm_thread:.2f}/thread (1 / {eff_sec_drop:.0f}s)",
            delta_color="off",
        )
        m3.metric(
            "5V pump pulse (0.8 mL/s)",
            f"{eff_pulse:.1f} s / 5 min",
            delta=f"Duty {eff_duty_pct:.1f}% · {eff_pump_w:.3f} W avg",
            delta_color="off",
        )
        m4.metric(
            "Fan speed & tank runtime",
            f"{fan_spd:.0f}% · {min(eff_tank_hr, 999):.0f} h",
            delta=f"{5.0 * fan_spd / 100.0:.2f} V · {r2_str}",
            delta_color="normal" if ml_auto else "off",
        )

    if not ml_auto:
        if eff_drip < 1.05 * sim.evap_ml_hr:
            st.warning(
                f"Manual dosing (**{eff_drip:.1f} mL/h**) is below the required wetting rate (**{1.20 * sim.evap_ml_hr:.1f} mL/h** for `{sim.evap_ml_hr:.1f} mL/h` evap). Lower cellulose edges risk drying out — turn on **ML Auto-Drip** to compensate automatically.",
                title="Cellulose dry-out risk (manual drip too low)",
            )
        elif eff_drip > 1.45 * sim.evap_ml_hr:
            st.warning(
                f"Manual dosing (**{eff_drip:.1f} mL/h**) exceeds evaporation (**{sim.evap_ml_hr:.1f} mL/h**) by **+{eff_drip - sim.evap_ml_hr:.1f} mL/h** — excess water will drip out the bottom of the wet channels. Turn on **ML Auto-Drip** to eliminate leaking and save water.",
                title="Excess drip / night-leaking risk (manual drip too high)",
            )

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
            scrubber_on=True,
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

    _render_ml_machine_monitor(cfg, sim, weights)

    best_pt = min(sweep_rows, key=lambda x: x["t_chamber_c"])
    if sim.vel_dry_ms > 1.2:
        st.info(
            f"Air velocity in the {cfg.n_dry_channels} dry channels is **{sim.vel_dry_ms:.2f} m/s** (`V̇ = {sim.v_total_ls:.1f} L/s`, `ε_wb = {sim.eps_wb*100:.0f}%`). "
            f"Lowering PWM fan speed to **50–70%** pushes supply air below wet-bulb (**{sim.t_wb_c:.1f} °C**). "
            f"Lowest chamber temp at current speed occurs around **r = {int(best_pt['r_pct'])}%** (**{best_pt['t_chamber_c']:.1f} °C**).",
            title="Prototype M-Cycle insight",
        )
    else:
        st.success(
            f"Sub-wet-bulb / high-efficiency operating point! Optimal air split at current fan speed is **r = {int(best_pt['r_pct'])}%** working air (chamber **{best_pt['t_chamber_c']:.1f} °C**, supply **{sim.t_supply_c:.1f} °C**, `ε_wb = {best_pt['eps_wb_pct']:.0f}%`).",
            title="Prototype operating point",
        )

    _render_management_subtabs(df, weights, ctx, cfg, sim, sweep_rows, scrub_gain_h, "proto")


def _render_commercial_sim_tab(df: pd.DataFrame, ctx: dict, weights: dict) -> None:
    amb_t = float(st.session_state.ambient_ref)
    amb_rh = float(st.session_state.ambient_rh)

    with st.container(border=True):
        prod_kg, load_mode, load_badge = 140.0, "full", "480 L Bin (140 kg)"
        r1c2, r1c3, r1c4 = st.columns([1.0, 1.35, 1.25], gap="medium")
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
            ui_mode="management",
        )

    _render_ml_machine_monitor(cfg, sim, weights)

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

    fig_hm = go.Figure(
        data=go.Heatmap(
            z=z_mat,
            x=[f"{nf} fan{'s' if nf > 1 else ''}" for nf in fan_counts],
            y=[f"{t_i} mm" for t_i in insul_list],
            colorscale=[[0.0, "#15803D"], [0.5, "#F59E0B"], [1.0, "#DC2626"]],
            text=[[f"{v:.1f}°C" for v in row] for row in z_mat],
            texttemplate="%{text}",
            textfont=dict(size=11, color="#FFFFFF"),
            colorbar=dict(title="T_ch (°C)", thickness=12),
        )
    )
    style_plotly(fig_hm, "Optimization map: Fans × Insulation thickness (°C)", "Number of top axial fans", "Wall & lid insulation", height=320, legend=False)
    _render_management_subtabs(df, weights, ctx, cfg, sim, sweep_rows, scrub_gain_h, "comm", comm_heatmap_fig=fig_hm)


def render_why_this_grade(df: pd.DataFrame, weights: dict, ctx: dict, *, key_prefix: str = "mgmt") -> None:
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
        "Linear SHAP attribution by sensor<br><sup style='color:#475569;font-weight:500'>Linear SHAP waterfall: starts from the dataset average, showing how much each sensor adds or subtracts relative to typical storage.</sup>",
        "",
        "Predicted remaining hours (h)",
        height=370,
        legend=False,
        right_margin=32,
    )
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
    style_plotly(fig_m, f"Model vs measured · {ctx['batch']}", "Reading #", "Remaining hours (h)", height=360, right_margin=96)

    c1, c2 = st.columns(2, gap="medium")
    with c1:
        with chart_container(f"{key_prefix}_why_waterfall", animate_now):
            st.plotly_chart(fig_w, width="stretch", config={"displayModeBar": False}, key=f"{key_prefix}_waterfall_chart")
    with c2:
        with chart_container(f"{key_prefix}_why_model", animate_now):
            st.plotly_chart(fig_m, width="stretch", config={"displayModeBar": False}, key=f"{key_prefix}_model_chart")
    st.caption(
        f"Bars show how much this reading is above or below the average reading in the trial data. "
        f"The model is typically off by about ±{weights['mae']:.1f} h on batches it has not seen."
    )


def render_management_overview(df: pd.DataFrame, weights: dict, batch, step_idx: int, max_idx: int) -> None:
    ctx = build_context(df, weights, batch, step_idx, max_idx)

    tab_proto, tab_comm = st.tabs([
        "Current Prototype (470 × 330 × 300 mm)",
        "Commercial Wholesale Bin (480 L · 1,200 × 800 × 680 mm)",
    ])
    with tab_proto:
        _render_prototype_sim_tab(df, ctx, weights)
    with tab_comm:
        _render_commercial_sim_tab(df, ctx, weights)


def render_trends_view(df: pd.DataFrame, weights: dict, sel_batch=None) -> None:
    crates = _pick_farmer_crates(df, weights)
    batch_to_crates: dict[str, list[str]] = {}
    for item in crates:
        bid = str(item["ctx"]["batch"])
        batch_to_crates.setdefault(bid, []).append(f"{item['crate_id']} ({item['crop_short']})")

    cooled_palette = [LEAF, "#34A06B", "#0D9488"]
    ambient_palette = [MANGO, TOMATO, "#B45309"]

    def build(y_col: str) -> go.Figure:
        fig = go.Figure()
        ci = ai = 0
        for bid, grp in df.groupby("BatchID"):
            grp = grp.dropna(subset=[y_col]).reset_index(drop=True)
            if grp.empty:
                continue
            is_cooled = is_cooled_batch(bid)
            is_active = sel_batch is not None and str(bid) == str(sel_batch)
            color = cooled_palette[ci % 3] if is_cooled else ambient_palette[ai % 3]
            ci, ai = (ci + 1, ai) if is_cooled else (ci, ai + 1)
            lbl = format_batch_label(bid)
            trace_name = f"{lbl} ★" if is_active else lbl
            fig.add_trace(go.Scatter(
                x=grp.index, y=grp[y_col], mode="lines+markers", name=trace_name,
                line=dict(color=color, width=3.6 if is_active else (2.4 if is_cooled else 2.0), dash="solid" if is_cooled else "dot"),
                marker=dict(size=7 if is_active else 5),
            ))
        return fig

    c_left, c_right = st.columns(2, gap="medium")
    with c_left:
        fig_t = build("Temp")
        fig_t.add_hrect(y0=22, y1=26, fillcolor="rgba(31,122,77,0.09)", line_width=0)
        fig_t.add_annotation(xref="paper", x=1, yref="y", y=24, text="Target<br>22–26 °C", showarrow=False, xanchor="left", xshift=6, font=dict(size=10, color=LEAF))
        style_plotly(fig_t, "Chamber temperature: AgroCool vs Indoor & High Temperature controls", "Reading checkpoint", "Temperature (°C)", right_margin=96)
        with chart_container("trend_temp", animate_now):
            st.plotly_chart(fig_t, width="stretch", config={"displayModeBar": False})
    with c_right:
        fig_l = build("Remaining_Hours")
        for y, txt in ((48, "Grade A<br>≥ 48 h"), (24, "Grade B<br>≥ 24 h")):
            fig_l.add_hline(y=y, line_dash="dot", line_color="#CBD5E1", line_width=1)
            fig_l.add_annotation(xref="paper", x=1, yref="y", y=y, text=txt, showarrow=False, xanchor="left", xshift=6, font=dict(size=10, color="#64748B"))
        style_plotly(fig_l, "Remaining Grade-A shelf-life trajectory", "Reading checkpoint", "Remaining hours (h)", right_margin=96)
        with chart_container("trend_life", animate_now):
            st.plotly_chart(fig_l, width="stretch", config={"displayModeBar": False})

    st.markdown('<div class="sec-title">Batch comparison summary</div>', unsafe_allow_html=True)
    summary = (
        df.groupby("BatchID", as_index=False)
        .agg(Readings=("Temp", "count"), Avg_Temp_C=("Temp", "mean"), Avg_RH_Pct=("RH", "mean"), Peak_Gas_ppm=("Gas", "max"), Initial_Shelf_Life_h=("Remaining_Hours", "max"))
        .round(2)
    )
    summary.insert(0, "Active", summary["BatchID"].map(lambda b: "● Selected" if (sel_batch is not None and str(b) == str(sel_batch)) else ""))
    summary.insert(1, "Group", summary["BatchID"].map(batch_group_label))
    summary.insert(2, "Crate", summary["BatchID"].map(lambda b: ", ".join(batch_to_crates.get(str(b), [batch_group_label(b)]))))
    st.dataframe(summary, width="stretch", hide_index=True)


def _on_roi_preset_change() -> None:
    p = CROP_PRESETS[st.session_state.roi_preset]
    st.session_state.roi_p_normal = float(p["price_rm_kg"])
    st.session_state.roi_batch_kg = float(p["batch_kg"])
    st.session_state.roi_batches_mo = int(p["batches_per_month"])
    st.session_state.roi_spoil_amb = int(p["spoilage_ambient"])
    st.session_state.roi_spoil_cool = int(p["spoilage_agrocool"])
    st.session_state.roi_distress_bonus = float(p["distress_bonus"])


def _render_roi_kpi_card_with_help(
    *,
    label: str,
    value_text: str,
    badge_text: str,
    badge_cls: str,
    btn_key: str,
    metrics: dict,
) -> None:
    with st.container(border=True):
        h_l, h_r = st.columns([0.84, 0.16], vertical_alignment="top")
        h_l.markdown(f'<div class="kpi-label" style="margin-top:4px;">{label}</div>', unsafe_allow_html=True)
        if h_r.button("?", key=btn_key, help="View formula & calculation breakdown"):
            show_mgmt_roi_dialog(metrics, label)
        st.markdown(
            f'<div class="kpi-value" style="margin-top:2px;">{value_text}</div>'
            f'<span class="kpi-badge {badge_cls}">{badge_text}</span>',
            unsafe_allow_html=True,
        )


def render_roi_view() -> None:
    left, right = st.columns([1.05, 1.55], gap="large")
    with left:
        st.markdown('<div class="sec-title" style="margin-top:0;">Malaysian farm & crop assumptions</div>', unsafe_allow_html=True)
        preset_name = st.selectbox("Malaysian crop preset", list(CROP_PRESETS.keys()), key="roi_preset", on_change=_on_roi_preset_change)
        preset = CROP_PRESETS[preset_name]
        st.caption(f"FAMA reference range: **{preset['fama_range']}**")
        p1, p2 = st.columns(2)
        crate_cost = p1.number_input("Manufacturing CAPEX (RM)", 150.0, 2000.0, step=25.0, key="roi_capex")
        p_normal = p2.number_input("Normal market price P_normal (RM/kg)", 1.0, 30.0, step=0.20, key="roi_p_normal")
        batch_kg = st.slider("Produce per batch (kg)", 2.5, 35.0, step=0.5, key="roi_batch_kg")
        batches_mo = st.slider("Batches per month", 2, 24, step=1, key="roi_batches_mo")
        s1, s2 = st.columns(2)
        spoil_amb = s1.slider("Spoilage: no cooling (%)", 10, 60, step=1, key="roi_spoil_amb")
        spoil_cool = s2.slider("Spoilage: AgroCool (%)", 0, 30, step=1, key="roi_spoil_cool")
        max_b = max(0.1, float(p_normal))
        if float(st.session_state.roi_distress_bonus) > max_b:
            st.session_state.roi_distress_bonus = max_b
        distress_bonus = st.slider(
            "Distress-sale discount avoided B (RM/kg)", 0.0, min(5.0, max_b), step=0.10, key="roi_distress_bonus",
            help="Derived distressed price P_distress = max(0, P_normal − B). Avoids double-counting saved produce.",
        )
        st.caption(f"Derived baseline distressed price: **`P_distress = RM {max(0.0, p_normal - distress_bonus):.2f}/kg`**")

        with st.expander("Maintenance / OPEX (Consumables)", expanded=True):
            o1, o2 = st.columns(2)
            kmno4_cost = o1.number_input("KMnO₄ scrubber refill (RM)", 0.0, 50.0, step=0.50, key="roi_kmno4_cost")
            kmno4_life = o2.number_input("KMnO₄ life (batches)", 1, 30, step=1, key="roi_kmno4_life")
            o3, o4 = st.columns(2)
            cellulose_cost = o3.number_input("Cellulose wicking pad (RM)", 0.0, 100.0, step=0.50, key="roi_cellulose_cost")
            cellulose_life_mo = o4.slider("Cellulose pad life (months)", 1, 12, step=1, key="roi_cellulose_life_mo")
            o5, o6 = st.columns(2)
            coir_cost = o5.number_input("Coconut coir pad (RM)", 0.0, 100.0, step=0.50, key="roi_coir_cost")
            coir_life_mo = o6.slider("Coir pad life (months)", 12, 24, step=1, key="roi_coir_life_mo")
            st.caption("Electricity: **RM 0** (off-grid 12W solar lid) · Water: **negligible** (< RM 0.10/mo).")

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
    )

    with right:
        r1, r2, r3 = st.columns(3, gap="small")
        with r1:
            _render_roi_kpi_card_with_help(
                label="Unit Build Cost (CAPEX)",
                value_text=f"RM {m['capex']:,.2f}",
                badge_text="Net BOM excl. tools · editable",
                badge_cls="badge-slate",
                btn_key="roi_help_mgmt_capex",
                metrics=m,
            )
        with r2:
            _render_roi_kpi_card_with_help(
                label="Maintenance Fee (OPEX)",
                value_text=f"RM {m['opex_mo']:,.2f}/mo",
                badge_text=f"RM {m['opex_yr']:,.2f}/yr · RM {m['opex_per_batch']:.2f}/batch",
                badge_cls="badge-amber",
                btn_key="roi_help_mgmt_opex",
                metrics=m,
            )
        with r3:
            _render_roi_kpi_card_with_help(
                label="1-Yr Net Profit",
                value_text=f"RM {m['net_profit_1yr']:,.2f}",
                badge_text=f"Net RM {m['net_benefit_mo']:,.2f}/mo − CAPEX",
                badge_cls="badge-green" if m["net_profit_1yr"] >= 0 else "badge-red",
                btn_key="roi_help_mgmt_profit",
                metrics=m,
            )

        r4, r5 = st.columns(2, gap="small")
        with r4:
            _render_roi_kpi_card_with_help(
                label="1-Yr ROI",
                value_text=f"{m['roi_1yr_pct']:.1f}%",
                badge_text="Annual return on CAPEX",
                badge_cls="badge-aqua" if m["roi_1yr_pct"] >= 0 else "badge-red",
                btn_key="roi_help_mgmt_roi",
                metrics=m,
            )
        with r5:
            payback_str = f"{m['payback_months']:.1f} mo" if m["payback_months"] is not None else "N/A"
            _render_roi_kpi_card_with_help(
                label="Payback Period",
                value_text=payback_str,
                badge_text="Time to recover CAPEX",
                badge_cls="badge-purple" if m["payback_months"] is not None else "badge-red",
                btn_key="roi_help_mgmt_payback",
                metrics=m,
            )

        st.markdown(
            f'<div class="climate-banner"><div><div style="font-size:0.74rem; text-transform:uppercase; letter-spacing:0.06em; opacity:0.86;">Annual climate &amp; food security impact</div>'
            f'<div style="font-size:1.03rem; margin-top:3px;">Prevents <strong>{m["saved_kg_yr"]:.0f} kg/year</strong> of produce spoilage &amp; avoids ~<strong>{m["saved_kg_yr"]:.0f} kg CO₂e/year</strong></div></div>'
            f'</div>',
            unsafe_allow_html=True,
        )
        months = list(range(0, 13))
        cum = [-m["capex"] + mo * m["net_benefit_mo"] for mo in months]
        fig = go.Figure(go.Scatter(
            x=months, y=cum, mode="lines+markers", name="Cumulative net profit (RM)",
            line=dict(color=LEAF, width=3), marker=dict(size=6, color=LEAF),
            fill="tozeroy", fillcolor="rgba(21,128,61,0.10)",
        ))
        fig.add_hline(y=0, line_dash="dash", line_color="#94A3B8", annotation_text="Break-even", annotation_position="top left", annotation_font=dict(size=10, color="#475569"))
        if m["payback_months"] is not None and 0.0 < m["payback_months"] <= 12.0:
            fig.add_vline(
                x=m["payback_months"], line_dash="dot", line_color=MANGO, line_width=1.5,
                annotation_text=f"Payback {m['payback_months']:.1f} mo", annotation_position="bottom right",
                annotation_font=dict(size=10, color="#92400E"),
            )
        style_plotly(fig, "12-month farmer cashflow & break-even (net of OPEX)", "Month", "Cumulative net profit (RM)", height=330, legend=False, right_margin=32)
        with chart_container("roi_cash", animate_now):
            st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})

    with st.expander("Data sources & methodology (Malaysian crop presets & climate impact)"):
        st.markdown(
            "* **Crop farm-gate price presets:** typical farm-gate (*Peringkat Ladang*) ranges published by **FAMA** (Federal Agricultural Marketing Authority Malaysia) via its Agri Market Information portal ([fama.gov.my](https://www.fama.gov.my)). Farmers can override any preset with their own price.\n"
            "* **Post-harvest loss benchmarks (20–40%):** based on **FAO** SDG Indicator 12.3 and tropical fruit & vegetable post-harvest loss assessments ([fao.org](https://www.fao.org)).\n"
            "* **Carbon factor (`1.0 kg CO₂e / kg` saved):** conservative estimate combining field-grown produce footprints and avoided landfill methane, informed by FAO *Food Wastage Footprint* studies."
        )


def render_hardware_view(weights: dict, source_label: str, df: pd.DataFrame) -> None:
    is_small_trial = weights.get("validation_mode") == "small_trial"
    c1, c2 = st.columns(2, gap="large")
    with c1:
        st.markdown('<div class="sec-title" style="margin-top:0;">Exportable ESP32 Ridge regression weights</div>', unsafe_allow_html=True)
        if is_small_trial:
            st.caption(
                f"Real-World Validation Mode (<4 batches): cross-batch `GroupShuffleSplit` activates automatically once 4+ batches are collected · "
                f"trained on `{source_label}` ({len(df)} rows, {df['BatchID'].nunique()} batches)."
            )
        else:
            st.caption(f"Leakage-free `GroupShuffleSplit` by `BatchID` + `StandardScaler`, trained on `{source_label}` ({len(df)} rows, {df['BatchID'].nunique()} batches).")
        w1, w2 = st.columns(2)
        w1.markdown(render_kpi_card(label="In-sample MAE" if is_small_trial else "Unseen-batch MAE",
                                    value_html=animated_number_span(weights["mae"], decimals=2, suffix=" hrs", animate_now=animate_now),
                                    badge_text="In-sample fit (<4 batches)" if is_small_trial else "Mean absolute error",
                                    badge_cls="badge-amber" if is_small_trial else "badge-green",
                                    icon=_SVG["target"], icon_bg="#FEF3C7" if is_small_trial else "#DCFCE7",
                                    animate_now=animate_now, stagger_idx=0), unsafe_allow_html=True)
        w2.markdown(render_kpi_card(label="In-sample R²" if is_small_trial else "Unseen-batch R²",
                                    value_html=animated_number_span(weights["r2"], decimals=3, animate_now=animate_now),
                                    badge_text="In-sample variance" if is_small_trial else "Explained variance",
                                    badge_cls="badge-amber" if is_small_trial else "badge-aqua",
                                    icon=_SVG["cpu"], icon_bg="#FEF3C7" if is_small_trial else "#E0F2FE",
                                    animate_now=animate_now, stagger_idx=1), unsafe_allow_html=True)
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
        batch, step_idx, max_idx = batch_step_controls(df, c2, c3, weights=fit_ridge_weights(df))
        c4.number_input("Outside temp (°C)", 25.0, 42.0, step=0.5, key="ambient_ref")
        c5.number_input("Outside RH (%)", 40.0, 95.0, step=1.0, key="ambient_rh")
        n_total, n_cooled, n_control = summarize_batch_counts(df)
        conn_icon = "🟢" if (src == SRC_LIVE and st.session_state.get("_sb_online")) else "🟠"
        st.caption(
            f"{conn_icon} **{label}** · All **{n_total}** batches (**{n_cooled}** cooled + **{n_control}** control) · **{len(df)}** readings"
        )
    return df, label, batch, step_idx, max_idx


if view_mode == "management" and active_nav in ("overview", "trends"):
    df, source_label, sel_batch, sel_step_idx, sel_max_idx = render_input_strip()
else:
    df, source_label = get_active_dataset(None)
    sel_batch, sel_step_idx, sel_max_idx = None, 0, 0

weights = fit_ridge_weights(df)

if view_mode == "farmer":
    render_farmer_overview(df, weights)
elif active_nav == "trends":
    render_trends_view(df, weights, sel_batch)
elif active_nav == "roi":
    render_roi_view()
elif active_nav == "hardware":
    render_hardware_view(weights, source_label, df)
else:
    render_management_overview(df, weights, sel_batch, sel_step_idx, sel_max_idx)
