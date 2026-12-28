"""
Real 1-D Counterflow M-Cycle Heat & Mass Transfer + Multi-Layer Insulation Solver.

Governing physics implemented:
1. Psychrometrics (Magnus-Tetens saturation pressure, ideal-gas humidity ratio,
   moist-air enthalpy, exact bisection wet-bulb & Magnus dew-point temperatures).
2. Fan P-Q curve vs. laminar/turbulent parallel-plate Darcy-Weisbach & minor
   losses across upper plenum, manifold, dry/wet channels, and porous under-plate.
3. 1-D finite-difference counterflow Maisotsenko-cycle (M-Cycle) heat & mass
   transfer solver (Shah-London developing parallel-plate Nusselt correlation,
   Chilton-Colburn Lewis analogy Le = 0.865, aluminum plate + 0.4 mm wet
   cellulose pad wall conduction resistance, iterative wet-surface energy balance).
4. Face-by-face composite wall/bottom/lid UA thermal resistance network:
   - Prototype: 5 mm XPE foil + 25 mm coconut coir + 3 mm coroplast (33 mm) on
     4 walls & bottom; 3 mm HDPE + 5 mm XPE foil on lid.
   - Commercial 480 L bin: selectable PU foam / XPS / Composite insulation with
     adjustable wall & lid thickness.
5. Coupled steady-state chamber energy & moisture balance including
   temperature-dependent produce respiration heat (Q10 Arrhenius scaling) and
   fan/electronics dissipation.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

# ============================================================================
# PHYSICAL CONSTANTS & STANDARD THERMAL CONDUCTIVITIES [W / (m·K)]
# ============================================================================
P_ATM = 101325.0          # Atmospheric pressure [Pa]
CP_DA = 1006.0            # Dry air specific heat [J / (kg·K)]
CP_V = 1860.0             # Water vapor specific heat [J / (kg·K)]
LEWIS_NUM = 0.865         # Air-water vapor Lewis number [-]
K_AIR = 0.0262            # Air thermal conductivity ~28 °C [W / (m·K)]
MU_AIR = 1.85e-5          # Air dynamic viscosity ~28 °C [Pa·s]
PR_AIR = 0.71             # Air Prandtl number [-]

# Standard material thermal conductivities [W / (m·K)]
K_HDPE = 0.45             # Outer plastic crate shell / lid
K_XPE_FOIL = 0.036        # 5 mm XPE aluminum-foil faced foam
K_COCONUT_COIR = 0.047    # 25 mm coconut coir insulation mat/board
K_COROPLAST = 0.065       # 3 mm fluted polypropylene coroplast board
K_PU_FOAM = 0.024         # Commercial polyurethane (PU) foam
K_XPS_FOAM = 0.028        # Extruded polystyrene (XPS) foam
K_ALUMINUM = 205.0        # 1 mm aluminum M-Cycle plate
K_CELLULOSE_WET = 0.30    # 0.4 mm water-saturated hydrophilic cellulose pad

# Convective surface film coefficients [W / (m²·K)]
H_EXT_BASE = 12.0         # Shaded outdoor ambient film coefficient
H_INT_BASE = 6.0          # Gentle internal chamber air film coefficient

# Standard axial fan P-Q curve presets: (free_flow_ls, max_static_pa, watts_elec, width_mm, depth_mm)
FAN_PRESETS: dict[str, dict[str, float | str]] = {
    "8025 5V Axial (80×80×25 mm)": {
        "v_max_ls": 11.5,     # ~24.4 CFM free air
        "dp_max_pa": 22.0,    # ~2.2 mmH2O max static pressure
        "watts": 1.0,
        "width_mm": 80.0,
        "height_mm": 25.0,
    },
    "8025 12V Axial (80×80×25 mm)": {
        "v_max_ls": 18.0,     # ~38 CFM
        "dp_max_pa": 38.0,
        "watts": 2.0,
        "width_mm": 80.0,
        "height_mm": 25.0,
    },
    "12025 12V Axial (120×120×25 mm)": {
        "v_max_ls": 32.0,     # ~68 CFM
        "dp_max_pa": 48.0,
        "watts": 3.0,
        "width_mm": 120.0,
        "height_mm": 25.0,
    },
    "12038 12V High-Static (120×120×38 mm)": {
        "v_max_ls": 52.0,     # ~110 CFM
        "dp_max_pa": 115.0,
        "watts": 6.5,
        "width_mm": 120.0,
        "height_mm": 38.0,
    },
}

INSULATION_PRESETS: dict[str, dict[str, float | str]] = {
    "Composite (5mm XPE + Coir + 3mm Coroplast)": {
        "k_eff": 0.0462,
        "label": "5mm XPE foil + coconut coir + 3mm coroplast",
    },
    "Polyurethane (PU) Foam": {
        "k_eff": K_PU_FOAM,
        "label": "Closed-cell PU foam (k = 0.024 W/m·K)",
    },
    "Extruded Polystyrene (XPS)": {
        "k_eff": K_XPS_FOAM,
        "label": "Rigid XPS board (k = 0.028 W/m·K)",
    },
}


# ============================================================================
# 1. PSYCHROMETRIC FUNCTIONS
# ============================================================================
def sat_vapor_pressure(temp_c: float) -> float:
    """Saturation water vapor pressure [Pa] via Magnus-Tetens equation."""
    return 610.94 * math.exp((17.625 * temp_c) / (temp_c + 243.04))


def humidity_ratio(temp_c: float, rh_pct: float, p_atm: float = P_ATM) -> float:
    """Humidity ratio w [kg_water / kg_dry_air]."""
    phi = max(0.001, min(1.0, rh_pct / 100.0))
    pv = min(phi * sat_vapor_pressure(temp_c), 0.95 * p_atm)
    return 0.621945 * pv / (p_atm - pv)


def sat_humidity_ratio(temp_c: float, p_atm: float = P_ATM) -> float:
    """Saturation humidity ratio w_sat(T) [kg_water / kg_dry_air]."""
    pws = min(sat_vapor_pressure(temp_c), 0.95 * p_atm)
    return 0.621945 * pws / (p_atm - pws)


def relative_humidity_from_w(temp_c: float, w: float, p_atm: float = P_ATM) -> float:
    """Relative humidity [%] from temperature and humidity ratio."""
    pv = (w * p_atm) / (0.621945 + max(0.0, w))
    pws = sat_vapor_pressure(temp_c)
    return max(0.0, min(100.0, 100.0 * pv / max(pws, 1.0)))


def latent_heat_vaporization(temp_c: float) -> float:
    """Latent heat of vaporization of water h_fg [J / kg]."""
    return (2501.0 - 2.361 * temp_c) * 1000.0


def moist_air_enthalpy(temp_c: float, w: float) -> float:
    """Specific enthalpy of moist air [J / kg_dry_air]."""
    return CP_DA * temp_c + w * (2501000.0 + CP_V * temp_c)


def moist_air_density(temp_c: float, w: float, p_atm: float = P_ATM) -> float:
    """Moist air density [kg / m³]."""
    t_k = temp_c + 273.15
    return (p_atm / (287.055 * t_k)) * (1.0 + w) / (1.0 + 1.6078 * w)


def dew_point_temp(temp_c: float, rh_pct: float) -> float:
    """Dew-point temperature [°C] via Magnus formula."""
    phi = max(0.01, min(1.0, rh_pct / 100.0))
    b, c = 17.625, 243.04
    gamma = math.log(phi) + (b * temp_c) / (c + temp_c)
    return (c * gamma) / (b - gamma)


def wet_bulb_temp(temp_c: float, rh_pct: float, p_atm: float = P_ATM) -> float:
    """Exact psychrometric wet-bulb temperature [°C] via adiabatic saturation bisection."""
    w = humidity_ratio(temp_c, rh_pct, p_atm)
    h_target = moist_air_enthalpy(temp_c, w)
    lo = dew_point_temp(temp_c, rh_pct) - 1.0
    hi = temp_c
    for _ in range(32):
        mid = 0.5 * (lo + hi)
        h_mid = moist_air_enthalpy(mid, sat_humidity_ratio(mid, p_atm))
        if h_mid < h_target:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


# ============================================================================
# 2. CONFIGURATION & RESULT DATACLASSES
# ============================================================================
@dataclass
class BoxSimulationConfig:
    name: str
    # Outer & inner box dimensions [mm]
    outer_l_mm: float
    outer_w_mm: float
    outer_h_mm: float
    inner_l_mm: float
    inner_w_mm: float
    inner_h_mm: float

    # Insulation configuration
    insulation_mode: str = "prototype_composite"  # "prototype_composite" | "custom_single"
    wall_insul_mm: float = 33.0
    wall_insul_k: float = 0.0462                  # Used when insulation_mode == "custom_single"
    lid_hdpe_mm: float = 3.0
    lid_insul_mm: float = 5.0                     # 5 mm XPE foil on lid for prototype
    lid_insul_k: float = K_XPE_FOIL
    shell_hdpe_mm: float = 2.5
    # Prototype composite breakdown [mm]
    xpe_foil_mm: float = 5.0
    coir_mm: float = 25.0
    coroplast_mm: float = 3.0

    # M-Cycle geometry (| W | D | W | D | ... -> N_wet wet, N_dry dry, N_wet+N_dry+1 Al plates)
    core_orientation: str = "short_wall"          # "short_wall" (right short wall per FKT sketch) | "long_wall"
    n_wet_channels: int = 10
    n_dry_channels: int = 10
    pad_width_mm: float = 240.0
    pad_length_mm: float = 200.0                  # Axial airflow length (top to bottom)
    channel_gap_mm: float = 3.0                   # Nominal aluminum-to-aluminum spacing
    plate_thick_mm: float = 1.0                   # Aluminum plate thickness
    pad_dry_thick_mm: float = 0.4                 # Hydrophilic cellulose thickness (each wet side)
    underplate_height_mm: float = 25.0            # Bottom plenum clearance under porous plate

    # Fans & airflow
    fan_model: str = "8025 5V Axial (80×80×25 mm)"
    n_fans: int = 1
    fan_speed_pct: float = 65.0
    work_split_pct: float = 30.0                  # r = V_working / V_total [%]
    override_flow_ls: float | None = None         # Optional manual total flow override [L/s]
    # Ethylene control: "fan_purge" (ML active fan ventilation purge, KMnO4 scrubber removed) or "off"
    scrubber_mode: str = "fan_purge"
    scrubber_on: bool = False
    scrubber_watts: float = 0.0
    electronics_watts: float = 0.05               # ESP32 & regulator mounted OUTSIDE lid; only internal sensors (~0.05 W)
    reservoir_liters: float = 1.5
    baseline_gas_ppm: float = 220.0               # Unscrubbed headspace VOC/ethylene baseline [ppm]

    # Ambient & produce load
    ambient_temp_c: float = 33.0
    ambient_rh_pct: float = 70.0
    produce_kg: float = 7.5
    produce_load_mode: str = "full"               # "low" | "high" | "full" (adds packed-bed airflow resistance)
    # Crop respiration @ 20 °C [W/kg] (tropical climacteric banana ~0.11 W/kg @ 20 °C, Q10 = 2.1)
    resp_w_per_kg_20c: float = 0.11
    q10_resp: float = 2.1


@dataclass
class BoxSimulationResult:
    # Psychrometrics & supply air
    t_amb_c: float
    rh_amb_pct: float
    t_wb_c: float
    t_dp_c: float
    t_supply_c: float
    rh_supply_pct: float
    t_exhaust_c: float
    rh_exhaust_pct: float
    eps_wb: float
    eps_dp: float

    # Airflow & hydraulics
    v_total_ls: float
    v_product_ls: float
    v_working_ls: float
    vel_dry_ms: float
    vel_wet_ms: float
    re_dry: float
    re_wet: float
    dp_system_pa: float
    h_conv_dry: float
    h_conv_wet: float
    r_wall_core: float
    total_wetted_area_m2: float
    mcycle_stack_depth_mm: float

    # Water & energy balance
    evap_ml_hr: float
    tank_runtime_hr: float
    u_side_wm2k: float
    u_bottom_wm2k: float
    u_lid_wm2k: float
    ua_sides_wk: float
    ua_bottom_wk: float
    ua_lid_wk: float
    ua_total_wk: float
    q_sides_w: float
    q_bottom_w: float
    q_lid_w: float
    q_cond_total_w: float
    q_resp_w: float
    q_elec_w: float
    q_total_load_w: float
    q_cooling_w: float

    # Chamber output
    t_chamber_c: float
    rh_chamber_pct: float
    delta_t_vs_amb_c: float
    total_fan_watts: float

    # Passive / active KMnO4 scrubber factor for freshness prediction
    scrubber_mode: str = "passive"
    scrubber_gas_reduction_pct: float = 0.0
    eff_gas_ppm: float = 220.0
    chamber_ach: float = 0.0

    # Axial temperature profiles along the cooling block (top 0 mm -> bottom L_p mm)
    x_mm: list[float] = field(default_factory=list)
    t_dry_profile: list[float] = field(default_factory=list)
    t_wet_profile: list[float] = field(default_factory=list)
    t_surf_profile: list[float] = field(default_factory=list)
    rh_wet_profile: list[float] = field(default_factory=list)


# ============================================================================
# 3. INSULATION & UA NETWORK
# ============================================================================
def compute_insulation_ua(cfg: BoxSimulationConfig) -> tuple[float, float, float, float, float, float]:
    """Return (U_side, U_bottom, U_lid, UA_sides, UA_bottom, UA_lid) in SI units."""
    # Mean geometric dimensions [m]
    l_m = 0.5 * (cfg.outer_l_mm + cfg.inner_l_mm) / 1000.0
    w_m = 0.5 * (cfg.outer_w_mm + cfg.inner_w_mm) / 1000.0
    h_m = 0.5 * (cfg.outer_h_mm + cfg.inner_h_mm) / 1000.0

    a_sides = 2.0 * (l_m * h_m + w_m * h_m)
    a_bottom = l_m * w_m
    a_lid = l_m * w_m

    r_films = (1.0 / H_EXT_BASE) + (1.0 / H_INT_BASE)
    r_shell = (cfg.shell_hdpe_mm / 1000.0) / K_HDPE

    if cfg.insulation_mode == "prototype_composite":
        # 5 mm XPE Al-foil + 25 mm coconut coir + 3 mm plastic coroplast = 33 mm
        r_insul_wall = (
            (cfg.xpe_foil_mm / 1000.0) / K_XPE_FOIL
            + (cfg.coir_mm / 1000.0) / K_COCONUT_COIR
            + (cfg.coroplast_mm / 1000.0) / K_COROPLAST
        )
        # Radiant foil air-gap credit (modest low-e reduction when foil faces shell)
        r_foil_bonus = 0.04 if cfg.xpe_foil_mm > 0 else 0.0
        r_side = r_films + r_shell + r_insul_wall + r_foil_bonus
        r_bottom = r_side  # Same 33 mm composite + 5 mm XPE on bottom
    else:
        r_insul_wall = (cfg.wall_insul_mm / 1000.0) / max(cfg.wall_insul_k, 0.005)
        r_side = r_films + r_shell + r_insul_wall
        r_bottom = r_side

    # Lid: 3 mm HDPE + lid insulation (5 mm XPE foil on prototype; adjustable on commercial)
    r_lid = (
        r_films
        + (cfg.lid_hdpe_mm / 1000.0) / K_HDPE
        + (cfg.lid_insul_mm / 1000.0) / max(cfg.lid_insul_k, 0.005)
        + (0.04 if cfg.lid_insul_mm >= 4.0 and cfg.lid_insul_k <= 0.040 else 0.0)
    )

    u_side = 1.0 / r_side
    u_bottom = 1.0 / r_bottom
    u_lid = 1.0 / r_lid
    return u_side, u_bottom, u_lid, u_side * a_sides, u_bottom * a_bottom, u_lid * a_lid


# ============================================================================
# 4. SYSTEM PRESSURE DROP & FAN OPERATING POINT
# ============================================================================
def _channel_dp(v_m3s: float, n_ch: int, w_m: float, gap_m: float, len_m: float, rho: float, k_minor: float) -> tuple[float, float, float]:
    """Darcy-Weisbach friction + minor loss pressure drop [Pa] for parallel-plate channels."""
    area_tot = max(1e-6, n_ch * w_m * gap_m)
    dh = 2.0 * gap_m
    vel = v_m3s / area_tot
    re = max(1.0, rho * vel * dh / MU_AIR)
    if re < 2300.0:
        f_darcy = 96.0 / re
    else:
        f_darcy = 0.3164 / (re ** 0.25)
    q_dyn = 0.5 * rho * vel * vel
    dp = (f_darcy * (len_m / dh) + k_minor) * q_dyn
    return dp, vel, re


def _fan_width_coverage_factor(cfg: BoxSimulationConfig, fan: dict[str, float]) -> float:
    """Lateral header airflow distribution factor (0.25..1.0) across core width.

    Compact crates (<=300 mm wide) use a tall tapered intake hood (full 1.0 distribution);
    wide commercial flat-header cores (>300 mm) suffer lateral dead zones when fan span is too narrow.
    """
    if cfg.pad_width_mm <= 300.0:
        return 1.0
    reach_per_fan_mm = float(fan.get("width_mm", 120.0)) + 45.0
    cov = min(1.0, (max(1, int(cfg.n_fans)) * reach_per_fan_mm) / max(cfg.pad_width_mm, 1.0))
    return 0.25 + 0.75 * cov


def solve_fan_operating_point(cfg: BoxSimulationConfig, rho: float) -> tuple[float, float, float, float, float, float]:
    """Solve intersection of N parallel fan curves with M-Cycle + plenum system curve.

    Returns (v_total_ls, dp_sys_pa, vel_dry, re_dry, vel_wet, re_wet).
    """
    fan = FAN_PRESETS.get(cfg.fan_model, FAN_PRESETS["8025 5V Axial (80×80×25 mm)"])
    speed = max(0.05, cfg.fan_speed_pct / 100.0)
    # Fan affinity laws: Q ~ N, dP ~ N²
    v_max_tot_ls = float(fan["v_max_ls"]) * cfg.n_fans * speed
    dp_max_pa = float(fan["dp_max_pa"]) * (speed ** 2)

    w_eff_m = (cfg.pad_width_mm / 1000.0) * _fan_width_coverage_factor(cfg, fan)
    l_m = cfg.pad_length_mm / 1000.0
    gap_dry_m = max(0.001, cfg.channel_gap_mm / 1000.0)
    gap_wet_m = max(0.001, (cfg.channel_gap_mm - 2.0 * cfg.pad_dry_thick_mm) / 1000.0)
    r_frac = max(0.10, min(0.85, cfg.work_split_pct / 100.0))

    def sys_dp_from_vls(v_ls: float) -> tuple[float, float, float, float, float]:
        v_m3s = max(1e-6, v_ls / 1000.0)
        # Dry channel carries 100% intake top -> bottom; k_minor includes upper plenum turn + manifold + bottom exit
        dp_dry, vel_d, re_d = _channel_dp(v_m3s, cfg.n_dry_channels, w_eff_m, gap_dry_m, l_m, rho, k_minor=2.2)
        # Wet branch carries r_frac bottom -> top + side exhaust slots
        dp_wet, vel_w, re_w = _channel_dp(v_m3s * r_frac, cfg.n_wet_channels, w_eff_m, gap_wet_m, l_m, rho, k_minor=2.4)
        # Product branch turns under porous under-plate + flows upward through packed produce bed
        plenum_span_m = (cfg.inner_w_mm if cfg.core_orientation == "short_wall" else cfg.inner_l_mm) / 1000.0
        plenum_area = max(1e-4, plenum_span_m * (cfg.underplate_height_mm / 1000.0))
        v_plen = (v_m3s * (1.0 - r_frac)) / plenum_area
        k_bed = 2.6 if cfg.produce_load_mode == "full" else (1.9 if cfg.produce_load_mode == "high" else 1.5)
        dp_prod = k_bed * 0.5 * rho * v_plen * v_plen
        dp_tot = dp_dry + max(dp_wet, dp_prod)
        return dp_tot, vel_d, re_d, vel_w, re_w

    if cfg.override_flow_ls is not None and cfg.override_flow_ls > 0:
        v_op = float(cfg.override_flow_ls)
        dp_op, vel_d, re_d, vel_w, re_w = sys_dp_from_vls(v_op)
        return v_op, dp_op, vel_d, re_d, vel_w, re_w

    # Bisection for dP_fan(V) = dP_sys(V)
    lo, hi = 0.05, v_max_tot_ls * 0.999
    for _ in range(30):
        mid = 0.5 * (lo + hi)
        dp_fan = dp_max_pa * (1.0 - (mid / max(v_max_tot_ls, 1e-6)) ** 2)
        dp_sys, _, _, _, _ = sys_dp_from_vls(mid)
        if dp_fan > dp_sys:
            lo = mid
        else:
            hi = mid
    v_op = 0.5 * (lo + hi)
    dp_op, vel_d, re_d, vel_w, re_w = sys_dp_from_vls(v_op)
    return v_op, dp_op, vel_d, re_d, vel_w, re_w


# ============================================================================
# 5. 1-D FINITE-DIFFERENCE COUNTERFLOW M-CYCLE SOLVER
# ============================================================================
def _parallel_plate_nusselt(re: float, dh_m: float, len_m: float) -> float:
    """Developing laminar (Shah-London) or Gnielinski turbulent Nusselt number."""
    if re < 2300.0:
        gz = (dh_m / max(len_m, 1e-4)) * re * PR_AIR
        return 7.54 + (0.03 * gz) / (1.0 + 0.016 * (gz ** (2.0 / 3.0)))
    f = (0.79 * math.log(re) - 1.64) ** -2
    return ((f / 8.0) * (re - 1000.0) * PR_AIR) / (1.0 + 12.7 * math.sqrt(f / 8.0) * (PR_AIR ** (2.0 / 3.0) - 1.0))


def _solve_surface_temp(
    t_dry: float,
    t_wet: float,
    w_wet: float,
    r_wall: float,
    h_cw: float,
    h_m_rho: float,
) -> float:
    """Solve wet-film energy balance for interface temperature T_s [°C]:
    (T_d - T_s) / R_wall = h_cw * (T_s - T_w) + h_m * rho * h_fg(T_s) * (w_sat(T_s) - w_w)
    """
    lo = min(t_dry, t_wet) - 15.0
    hi = max(t_dry, t_wet) + 2.0
    inv_rw = 1.0 / r_wall
    for _ in range(24):
        mid = 0.5 * (lo + hi)
        lhs = (t_dry - mid) * inv_rw
        rhs = h_cw * (mid - t_wet) + h_m_rho * latent_heat_vaporization(mid) * (sat_humidity_ratio(mid) - w_wet)
        if lhs > rhs:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def solve_mcycle_simulation(cfg: BoxSimulationConfig, n_nodes: int = 36) -> BoxSimulationResult:
    """Run full coupled M-Cycle counterflow + composite insulation + chamber energy balance."""
    t_in = float(cfg.ambient_temp_c)
    rh_in = float(cfg.ambient_rh_pct)
    w_in = humidity_ratio(t_in, rh_in)
    rho = moist_air_density(t_in, w_in)
    cp_air = CP_DA + CP_V * w_in
    t_wb = wet_bulb_temp(t_in, rh_in)
    t_dp = dew_point_temp(t_in, rh_in)

    # 1. Airflow operating point
    v_tot_ls, dp_sys, vel_d, re_d, vel_w, re_w = solve_fan_operating_point(cfg, rho)
    r_frac = max(0.10, min(0.85, cfg.work_split_pct / 100.0))
    v_work_ls = v_tot_ls * r_frac
    v_prod_ls = v_tot_ls * (1.0 - r_frac)

    m_dot_dry = (v_tot_ls / 1000.0) * rho       # 100% intake travels top -> bottom in dry channels
    m_dot_wet = (v_work_ls / 1000.0) * rho      # r% splits at bottom and flows bottom -> top in wet channels
    m_dot_prod = (v_prod_ls / 1000.0) * rho     # (1-r)% enters produce chamber through porous under-plate

    # 2. Core heat & mass transfer coefficients
    fan_spec = FAN_PRESETS.get(cfg.fan_model, FAN_PRESETS["8025 5V Axial (80×80×25 mm)"])
    w_m = cfg.pad_width_mm / 1000.0
    w_eff_m = w_m * _fan_width_coverage_factor(cfg, fan_spec)
    l_m = cfg.pad_length_mm / 1000.0
    gap_dry_m = max(0.001, cfg.channel_gap_mm / 1000.0)
    gap_wet_m = max(0.001, (cfg.channel_gap_mm - 2.0 * cfg.pad_dry_thick_mm) / 1000.0)

    dh_d = 2.0 * gap_dry_m
    dh_w = 2.0 * gap_wet_m
    nu_d = _parallel_plate_nusselt(re_d, dh_d, l_m)
    nu_w = _parallel_plate_nusselt(re_w, dh_w, l_m)
    h_cd = nu_d * K_AIR / dh_d
    h_cw = nu_w * K_AIR / dh_w
    h_m_rho = h_cw / (cp_air * (LEWIS_NUM ** (2.0 / 3.0)))  # h_m * rho [kg / (m²·s)]

    # Wall conduction resistance: dry convective film + 1 mm aluminum + 0.4 mm wet cellulose pad
    r_wall = (
        (1.0 / h_cd)
        + ((cfg.plate_thick_mm / 1000.0) / K_ALUMINUM)
        + ((cfg.pad_dry_thick_mm / 1000.0) / K_CELLULOSE_WET)
    )

    # Effective heat-transfer area between alternating dry and wet channels:
    # - Symmetric | W | D | ... | W | (N_wet = N_dry + 1): 2 * N_dry shared walls
    # - Equal | W | D | ... | W | D | (N_wet = N_dry): 2 * N_dry - 1 shared walls (outer dry channel is 1-sided)
    # Total wetted cellulose area across both sides of every wet channel is 2 * N_wet * W * L.
    n_shared_walls = max(
        1,
        min(2 * cfg.n_dry_channels, 2 * cfg.n_wet_channels, cfg.n_wet_channels + cfg.n_dry_channels - 1),
    )
    area_exchange = float(n_shared_walls) * w_eff_m * l_m
    total_wetted_area = 2.0 * cfg.n_wet_channels * w_m * l_m
    da = area_exchange / n_nodes

    # 3. Iterative 1-D finite-difference counterflow relaxation (exponential stepping = unconditionally stable)
    t_dry = np.linspace(t_in, t_wb, n_nodes + 1)
    t_wet = np.linspace(t_in - 2.0, t_wb, n_nodes + 1)
    w_wet = np.full(n_nodes + 1, w_in)
    t_surf = np.full(n_nodes, t_wb)

    ntu_d_cell = da / max(r_wall * m_dot_dry * cp_air, 1e-9)
    exp_d = math.exp(-min(20.0, ntu_d_cell))
    ntu_hw_cell = (da * h_cw) / max(m_dot_wet * cp_air, 1e-9)
    exp_hw = math.exp(-min(20.0, ntu_hw_cell))
    ntu_mw_cell = (da * h_m_rho) / max(m_dot_wet, 1e-9)
    exp_mw = math.exp(-min(20.0, ntu_mw_cell))

    for _ in range(70):
        t_dry_prev = t_dry.copy()
        # Forward march along dry channels (top i=0 -> bottom i=n_nodes)
        t_dry[0] = t_in
        for i in range(n_nodes):
            tw_cell = 0.5 * (t_wet[i] + t_wet[i + 1])
            ww_cell = 0.5 * (w_wet[i] + w_wet[i + 1])
            ts = _solve_surface_temp(float(t_dry[i]), float(tw_cell), float(ww_cell), r_wall, h_cw, h_m_rho)
            t_surf[i] = ts
            t_next = ts + (float(t_dry[i]) - ts) * exp_d
            t_dry[i + 1] = max(t_dp + 0.10, t_next)

        # Boundary at bottom of cooling block: working air branches from cooled dry exit
        t_wet[n_nodes] = t_dry[n_nodes]
        w_wet[n_nodes] = w_in

        # Backward march along wet channels (bottom i=n_nodes -> top i=0)
        for i in range(n_nodes - 1, -1, -1):
            td_cell = 0.5 * (t_dry[i] + t_dry[i + 1])
            ts = _solve_surface_temp(float(td_cell), float(t_wet[i + 1]), float(w_wet[i + 1]), r_wall, h_cw, h_m_rho)
            t_surf[i] = ts
            ws_ts = sat_humidity_ratio(ts)
            w_new = ws_ts - (ws_ts - float(w_wet[i + 1])) * exp_mw
            t_new = ts - (ts - float(t_wet[i + 1])) * exp_hw
            # Enforce physical saturation ceiling (RH <= 100%)
            w_sat_new = sat_humidity_ratio(t_new)
            if w_new > w_sat_new:
                w_new = w_sat_new
            t_wet[i] = 0.60 * t_new + 0.40 * float(t_wet[i])
            w_wet[i] = 0.60 * w_new + 0.40 * float(w_wet[i])

        if float(np.max(np.abs(t_dry - t_dry_prev))) < 1e-3:
            break

    t_supply = float(t_dry[n_nodes])
    rh_supply = relative_humidity_from_w(t_supply, w_in)
    t_exhaust = float(t_wet[0])
    rh_exhaust = relative_humidity_from_w(t_exhaust, float(w_wet[0]))

    eps_wb = (t_in - t_supply) / max(0.1, t_in - t_wb)
    eps_dp = (t_in - t_supply) / max(0.1, t_in - t_dp)

    # Water evaporation rate [mL/hr] (density of liquid water = 1000 kg/m³ -> 1 kg/s = 3.6e6 mL/hr)
    m_evap_kgs = max(0.0, m_dot_wet * max(0.0, float(w_wet[0]) - w_in))
    evap_ml_hr = m_evap_kgs * 3_600_000.0
    tank_runtime_hr = (cfg.reservoir_liters * 1000.0) / evap_ml_hr if evap_ml_hr > 0.5 else 999.0

    # 4. Multi-layer wall conduction & steady-state chamber energy balance
    u_side, u_bottom, u_lid, ua_sides, ua_bottom, ua_lid = compute_insulation_ua(cfg)
    ua_total = ua_sides + ua_bottom + ua_lid

    fan_spec = FAN_PRESETS.get(cfg.fan_model, FAN_PRESETS["8025 5V Axial (80×80×25 mm)"])
    total_fan_watts = float(fan_spec["watts"]) * cfg.n_fans * ((cfg.fan_speed_pct / 100.0) ** 2.2)
    # Effective ethylene control mode (KMnO4 scrubber removed; ML active fan ventilation purge)
    scrub_mode = "fan_purge" if cfg.scrubber_mode in ("fan_purge", "passive") else ("active" if (cfg.scrubber_on and cfg.scrubber_mode == "active") else "off")
    q_scrub_fan = cfg.scrubber_watts if scrub_mode == "active" else 0.0
    # Only the product-air fraction of intake fan heat + internal sensor/active-scrubber heat enters chamber
    # (ESP32 & voltage regulator are mounted outside the insulated lid -> ~0.05 W internal sensor probes only)
    q_elec = total_fan_watts * (1.0 - r_frac) + q_scrub_fan + cfg.electronics_watts

    # Solve steady-state chamber balance iteratively (respiration heat depends on T_chamber):
    # m_dot_prod * cp_air * (T_ch - T_supply) = UA_total * (T_amb - T_ch) + Q_resp(T_ch) + Q_elec
    t_ch = t_supply + 2.0
    q_resp = 0.0
    for _ in range(25):
        q_resp = cfg.produce_kg * cfg.resp_w_per_kg_20c * (cfg.q10_resp ** ((t_ch - 20.0) / 10.0))
        num = ua_total * t_in + q_resp + q_elec + (m_dot_prod * cp_air) * t_supply
        den = ua_total + (m_dot_prod * cp_air)
        t_ch_new = num / max(den, 1e-6)
        t_ch = 0.5 * t_ch + 0.5 * t_ch_new

    q_sides = ua_sides * (t_in - t_ch)
    q_bottom = ua_bottom * (t_in - t_ch)
    q_lid = ua_lid * (t_in - t_ch)
    q_cond_total = q_sides + q_bottom + q_lid
    q_total_load = q_cond_total + q_resp + q_elec
    q_cooling = m_dot_prod * cp_air * max(0.0, t_ch - t_supply)

    # Chamber RH balance: cooled product air (w_in) + produce transpiration (~0.045 g/hr per kg per kPa VPD)
    vpd_kpa = max(0.05, (sat_vapor_pressure(t_ch) * (1.0 - rh_supply / 100.0)) / 1000.0)
    m_transp_kgs = (cfg.produce_kg * 0.045 * vpd_kpa) / 3_600_000.0
    w_ch = w_in + m_transp_kgs / max(m_dot_prod, 1e-5)
    rh_ch = min(96.0, max(45.0, relative_humidity_from_w(t_ch, w_ch)))

    # Active fan ethylene gas-purge ventilation dilution (replaces KMnO4 scrubber)
    inner_vol_m3 = max(0.005, (cfg.inner_l_mm * cfg.inner_w_mm * cfg.inner_h_mm) / 1e9)
    chamber_ach = ((v_prod_ls / 1000.0) * 3600.0) / inner_vol_m3
    if scrub_mode == "fan_purge":
        # Higher fan speed (e.g., 85-100% ML gas-purge boost) increases ACH and flushes ethylene headspace
        purge_boost = 0.22 if cfg.fan_speed_pct >= 80.0 else 0.0
        scrub_eff = min(0.50, max(0.12, 0.12 + 0.16 * (chamber_ach / (chamber_ach + 60.0)) + purge_boost))
    elif scrub_mode == "active":
        scrub_eff = 0.68
    else:
        scrub_eff = 0.0
    eff_gas_ppm = max(40.0, cfg.baseline_gas_ppm * (1.0 - scrub_eff))

    n_plates = cfg.n_wet_channels + cfg.n_dry_channels + 1
    stack_depth_mm = n_plates * cfg.plate_thick_mm + (cfg.n_wet_channels + cfg.n_dry_channels) * cfg.channel_gap_mm

    x_axis = np.linspace(0.0, cfg.pad_length_mm, n_nodes + 1).tolist()
    t_surf_ext = np.append(t_surf, t_surf[-1]).tolist()
    rh_wet_prof = [relative_humidity_from_w(float(t_wet[i]), float(w_wet[i])) for i in range(n_nodes + 1)]

    return BoxSimulationResult(
        t_amb_c=t_in,
        rh_amb_pct=rh_in,
        t_wb_c=t_wb,
        t_dp_c=t_dp,
        t_supply_c=t_supply,
        rh_supply_pct=rh_supply,
        t_exhaust_c=t_exhaust,
        rh_exhaust_pct=rh_exhaust,
        eps_wb=eps_wb,
        eps_dp=eps_dp,
        v_total_ls=v_tot_ls,
        v_product_ls=v_prod_ls,
        v_working_ls=v_work_ls,
        vel_dry_ms=vel_d,
        vel_wet_ms=vel_w,
        re_dry=re_d,
        re_wet=re_w,
        dp_system_pa=dp_sys,
        h_conv_dry=h_cd,
        h_conv_wet=h_cw,
        r_wall_core=r_wall,
        total_wetted_area_m2=total_wetted_area,
        mcycle_stack_depth_mm=stack_depth_mm,
        evap_ml_hr=evap_ml_hr,
        tank_runtime_hr=tank_runtime_hr,
        u_side_wm2k=u_side,
        u_bottom_wm2k=u_bottom,
        u_lid_wm2k=u_lid,
        ua_sides_wk=ua_sides,
        ua_bottom_wk=ua_bottom,
        ua_lid_wk=ua_lid,
        ua_total_wk=ua_total,
        q_sides_w=q_sides,
        q_bottom_w=q_bottom,
        q_lid_w=q_lid,
        q_cond_total_w=q_cond_total,
        q_resp_w=q_resp,
        q_elec_w=q_elec,
        q_total_load_w=q_total_load,
        q_cooling_w=q_cooling,
        t_chamber_c=t_ch,
        rh_chamber_pct=rh_ch,
        delta_t_vs_amb_c=t_ch - t_in,
        total_fan_watts=total_fan_watts,
        scrubber_mode=scrub_mode,
        scrubber_gas_reduction_pct=scrub_eff * 100.0,
        eff_gas_ppm=eff_gas_ppm,
        chamber_ach=chamber_ach,
        x_mm=x_axis,
        t_dry_profile=t_dry.tolist(),
        t_wet_profile=t_wet.tolist(),
        t_surf_profile=t_surf_ext,
        rh_wet_profile=rh_wet_prof,
    )


def sweep_air_split(cfg: BoxSimulationConfig, r_values: list[int] | None = None) -> list[dict[str, float]]:
    """Sweep working air split r (%) to identify optimal supply & chamber temperatures."""
    if r_values is None:
        r_values = [20, 25, 30, 33, 36, 40, 45, 50, 55, 60, 67, 75]
    out: list[dict[str, float]] = []
    for r in r_values:
        c = BoxSimulationConfig(**{**cfg.__dict__, "work_split_pct": float(r)})
        res = solve_mcycle_simulation(c, n_nodes=24)
        out.append({
            "r_pct": float(r),
            "t_supply_c": round(res.t_supply_c, 2),
            "t_chamber_c": round(res.t_chamber_c, 2),
            "q_cooling_w": round(res.q_cooling_w, 2),
            "evap_ml_hr": round(res.evap_ml_hr, 1),
            "eps_wb_pct": round(res.eps_wb * 100.0, 1),
            "v_product_ls": round(res.v_product_ls, 2),
        })
    return out


def sweep_commercial_grid(
    cfg: BoxSimulationConfig,
    fan_counts: list[int] | None = None,
    insul_mm_list: list[int] | None = None,
) -> tuple[list[int], list[int], list[list[float]]]:
    """2D optimization sweep of steady-state chamber temperature [°C] over (insulation mm, fan count)."""
    if fan_counts is None:
        fan_counts = [1, 2, 3, 4, 6, 8]
    if insul_mm_list is None:
        insul_mm_list = [20, 30, 35, 45, 60]
    shell_mm = cfg.shell_hdpe_mm
    z_matrix: list[list[float]] = []
    for t_ins in insul_mm_list:
        row_vals: list[float] = []
        for nf in fan_counts:
            c = BoxSimulationConfig(
                **{
                    **cfg.__dict__,
                    "n_fans": int(nf),
                    "override_flow_ls": None,
                    "wall_insul_mm": float(t_ins),
                    "lid_insul_mm": float(t_ins),
                    "inner_l_mm": max(400.0, cfg.outer_l_mm - 2.0 * (t_ins + shell_mm)),
                    "inner_w_mm": max(300.0, cfg.outer_w_mm - 2.0 * (t_ins + shell_mm)),
                    "inner_h_mm": max(300.0, cfg.outer_h_mm - 2.0 * (t_ins + shell_mm)),
                }
            )
            res = solve_mcycle_simulation(c, n_nodes=20)
            row_vals.append(round(res.t_chamber_c, 2))
        z_matrix.append(row_vals)
    return fan_counts, insul_mm_list, z_matrix


def make_prototype_config(**overrides) -> BoxSimulationConfig:
    """Upgraded short-side field prototype: 470×330×300 mm outer (404×263×271 mm interior).

    Matches FKT sketch layout:
    - Cooling core on the RIGHT short-side wall (263 mm interior width -> 240 mm plate width with side seals)
    - Vertical partition with slim water reservoir trough mounted along top of partition on cooling-space side
    - 10W / 10D (21 × 1.0 mm Al plates, 3.0 mm gap -> 81.0 mm stack depth, leaving ~315 mm cooling space)
    - 240 × 200 mm pads (0.96 m² wetted cellulose area; 0.4 mm dry thickness on both wet sides)
    - 33 mm composite insulation on 4 walls + bottom; 3 mm HDPE + 5 mm XPE foil lid
    - External ESP32/regulator outside lid (~0.05 W internal sensors) + passive KMnO4 scrubber (0 W fan heat)
    """
    base = dict(
        name="Current Prototype (470×330×300 mm)",
        outer_l_mm=470.0,
        outer_w_mm=330.0,
        outer_h_mm=300.0,
        inner_l_mm=404.0,
        inner_w_mm=263.0,
        inner_h_mm=271.0,
        insulation_mode="prototype_composite",
        wall_insul_mm=33.0,
        xpe_foil_mm=5.0,
        coir_mm=25.0,
        coroplast_mm=3.0,
        lid_hdpe_mm=3.0,
        lid_insul_mm=5.0,
        lid_insul_k=K_XPE_FOIL,
        shell_hdpe_mm=2.5,
        core_orientation="short_wall",
        n_wet_channels=10,
        n_dry_channels=10,
        pad_width_mm=240.0,
        pad_length_mm=200.0,
        channel_gap_mm=3.0,
        plate_thick_mm=1.0,
        pad_dry_thick_mm=0.4,
        underplate_height_mm=25.0,
        fan_model="8025 5V Axial (80×80×25 mm)",
        n_fans=1,
        fan_speed_pct=65.0,
        work_split_pct=30.0,
        scrubber_mode="fan_purge",
        scrubber_on=False,
        scrubber_watts=0.0,
        electronics_watts=0.05,
        reservoir_liters=1.5,
        produce_kg=7.5,
        produce_load_mode="full",
    )
    base.update(overrides)
    return BoxSimulationConfig(**base)


def make_commercial_config(**overrides) -> BoxSimulationConfig:
    """Commercial 480 L Euro-pallet wholesale bin: 1,200×800×680 mm, ~140 kg payload."""
    wall_mm = float(overrides.get("wall_insul_mm", 35.0))
    lid_mm = float(overrides.get("lid_insul_mm", wall_mm))
    shell_mm = 4.0
    base = dict(
        name="Commercial Wholesale Bin (480 L · 1,200×800×680 mm)",
        outer_l_mm=1200.0,
        outer_w_mm=800.0,
        outer_h_mm=680.0,
        inner_l_mm=max(400.0, 1200.0 - 2.0 * (wall_mm + shell_mm)),
        inner_w_mm=max(300.0, 800.0 - 2.0 * (wall_mm + shell_mm)),
        inner_h_mm=max(300.0, 680.0 - (wall_mm + shell_mm) - (lid_mm + 4.0)),
        insulation_mode="custom_single",
        wall_insul_mm=wall_mm,
        wall_insul_k=K_PU_FOAM,
        lid_hdpe_mm=4.0,
        lid_insul_mm=lid_mm,
        lid_insul_k=K_PU_FOAM,
        shell_hdpe_mm=shell_mm,
        core_orientation="short_wall",
        n_wet_channels=16,
        n_dry_channels=16,
        pad_width_mm=660.0,
        pad_length_mm=480.0,
        channel_gap_mm=3.0,
        plate_thick_mm=1.0,
        pad_dry_thick_mm=0.4,
        underplate_height_mm=45.0,
        fan_model="12025 12V Axial (120×120×25 mm)",
        n_fans=4,
        fan_speed_pct=80.0,
        work_split_pct=30.0,
        reservoir_liters=12.0,
        produce_kg=140.0,
        produce_load_mode="full",
    )
    base.update(overrides)
    # Re-sync inner dims if wall_insul_mm or lid_insul_mm was passed in overrides
    w_mm = float(base["wall_insul_mm"])
    l_mm = float(base["lid_insul_mm"])
    base["inner_l_mm"] = max(400.0, 1200.0 - 2.0 * (w_mm + shell_mm))
    base["inner_w_mm"] = max(300.0, 800.0 - 2.0 * (w_mm + shell_mm))
    base["inner_h_mm"] = max(300.0, 680.0 - (w_mm + shell_mm) - (l_mm + 4.0))
    return BoxSimulationConfig(**base)
