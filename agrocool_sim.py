import numpy as np
import pandas as pd
import streamlit as st
import plotly.graph_objects as go
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler

st.set_page_config(page_title="AgroCool Bio-vault 3D Digital Twin (685×485×410 mm)", layout="wide")

# ==========================================
# 1. TEAMMATE'S RIDGE ML SHELF-LIFE MODEL
# ==========================================
@st.cache_resource
def train_ml_model():
    np.random.seed(42)
    rows = []
    for batch_id in range(30):
        base_temp = np.random.uniform(22.0, 36.0)
        base_rh = np.random.uniform(82.0, 92.0) if base_temp < 27 else np.random.uniform(55.0, 75.0)
        total_life_hrs = max(36.0, 150.0 - (base_temp - 20.0) * 6.5 + np.random.normal(0, 5))
        thermal_hours = 0.0
        for hr in range(int(total_life_hrs)):
            temp = base_temp + np.random.normal(0, 0.5)
            rh = np.clip(base_rh + np.random.normal(0, 1.5), 40, 99)
            thermal_hours += temp * 1.0
            progress = hr / total_life_hrs
            gas_ppm = 120 + (progress ** 2) * 750 + np.random.normal(0, 15)
            rem_hours = total_life_hrs - hr
            rows.append([batch_id, temp, rh, gas_ppm, thermal_hours, rem_hours])

    df = pd.DataFrame(rows, columns=["BatchID", "Temp", "RH", "GasPPM", "ThermalHours", "Remaining_Hours"])
    X = df[["Temp", "RH", "GasPPM", "ThermalHours"]]
    y = df["Remaining_Hours"]

    scaler = StandardScaler()
    model = Ridge(alpha=1.0).fit(scaler.fit_transform(X), y)
    raw_coefs = model.coef_ / scaler.scale_
    raw_intercept = model.intercept_ - np.sum(raw_coefs * scaler.mean_)
    return raw_intercept, raw_coefs

BIAS, (W_TEMP, W_RH, W_GAS, W_THERMAL) = train_ml_model()

# ==========================================
# 2. HELPER TO DRAW 3D SOLID CAD BLOCKS
# ==========================================
def add_3d_box(fig, x0, x1, y0, y1, z0, z1, color, opacity=0.35, name="", show_edges=True):
    x = [x0, x1, x1, x0, x0, x1, x1, x0]
    y = [y0, y0, y1, y1, y0, y0, y1, y1]
    z = [z0, z0, z0, z0, z1, z1, z1, z1]
    i = [7, 0, 0, 0, 4, 4, 6, 6, 4, 0, 3, 2]
    j = [3, 4, 1, 2, 5, 6, 5, 2, 0, 1, 6, 3]
    k = [0, 7, 2, 3, 6, 7, 1, 1, 5, 5, 7, 6]
    fig.add_trace(go.Mesh3d(
        x=x, y=y, z=z, i=i, j=j, k=k,
        color=color, opacity=opacity, name=name, showlegend=bool(name), flatshading=True
    ))
    if show_edges:
        ex = [x0, x1, x1, x0, x0, None, x0, x1, x1, x0, x0, None, x0, x0, None, x1, x1, None, x1, x1, None, x0, x0]
        ey = [y0, y0, y1, y1, y0, None, y0, y0, y1, y1, y0, None, y0, y0, None, y0, y0, None, y1, y1, None, y1, y1]
        ez = [z0, z0, z0, z0, z0, None, z1, z1, z1, z1, z1, None, z0, z1, None, z0, z1, None, z0, z1, None, z0, z1]
        fig.add_trace(go.Scatter3d(
            x=ex, y=ey, z=ez, mode="lines",
            line=dict(color="#1e293b", width=2), showlegend=False, hoverinfo="skip"
        ))

# ==========================================
# 3. SIDEBAR SIMULATION GAME LEVERS
# ==========================================
st.sidebar.header("🎛️ AgroCool Simulation Levers")

t_ext = st.sidebar.slider("🌡️ External Ambient Temp (°C)", 25.0, 42.0, 34.0, 0.5)
rh_ext = st.sidebar.slider("🌫️ External Ambient Humidity (%RH)", 40.0, 95.0, 62.0, 1.0)

st.sidebar.subheader("⚖️ Air Split & Produce Load Modes")
lambda_choice = st.sidebar.radio(
    "🔀 M-Cycle Air Split Ratio (Product : Working)",
    [
        "1:1 (Balanced — 50% Product / 50% Exhaust)",
        "1:2 (Sub-WB Boost — 33% Product / 67% Exhaust)",
        "1:3 (Max Dew-Point Push — 25% Product / 75% Exhaust)"
    ],
    index=1
)

fruit_mode = st.sidebar.radio(
    "🥭 Fruit Load Inside Crate (685×485×410 mm)",
    ["Low Load (6 kg — ~20% Full)", "Full Crate (32 kg — ~85% Full)"]
)
is_full = "Full Crate" in fruit_mode
fruit_kg = 32.0 if is_full else 6.0

st.sidebar.subheader("⚙️ Fans, Drip & Inspection")
fan_pct = st.sidebar.slider("🌀 Rear M-Cycle Intake Fans Speed (%)", 0, 100, 95, 5)
circ_fan_pct = st.sidebar.slider("🔄 Inline Scrubber-Mounted Fan Speed (%)", 0, 100, 85, 5)
water_flow = st.sidebar.slider("💧 Water Drip Rate on BC Pads (mL/hr)", 0, 100, 70, 5)
sim_hour = st.sidebar.slider("⏱️ Elapsed Storage Time (Hours)", 0, 72, 12, 1)
lid_open = st.sidebar.checkbox("🔓 Raise Lid (Inspect Interior)", value=True)

st.sidebar.markdown("---")
st.sidebar.info(
    "**Locked Hardware Specs:**\n"
    "- **Exhaust Routing:** Opposite Wall (`0%` Recirculation)\n"
    "- **Reservoir Fill:** Malaysian Tap Water (`27.0°C`)"
)

# ==========================================
# 4. THERMODYNAMIC ENGINE (685 × 485 × 410 mm)
# ==========================================
L, W, H = 685.0, 485.0, 410.0
WALL = 25.0

A_ext = 2 * ((L/1000)*(W/1000) + (L/1000)*(H/1000) + (W/1000)*(H/1000))  # ~1.62 m²
k_xps = 0.028
UA_wall = (k_xps * A_ext) / (WALL / 1000.0)  # ~1.82 W/K

# A. Opposite-Side Exhaust Routing -> Zero Exhaust Short-Circuiting (0%)
t_intake = t_ext
rh_intake = rh_ext

# B. Stull Wet-Bulb & Magnus Dew-Point on Clean Intake Air
t_wb = (t_intake * np.arctan(0.151977 * np.sqrt(rh_intake + 8.313659))
        + np.arctan(t_intake + rh_intake) - np.arctan(rh_intake - 1.676331)
        + 0.00391838 * (rh_intake ** 1.5) * np.arctan(0.023101 * rh_intake) - 4.686035)

b_mag, c_mag = 17.625, 243.04
gamma = np.log(rh_intake / 100.0) + (b_mag * t_intake) / (c_mag + t_intake)
t_dp = (c_mag * gamma) / (b_mag - gamma)

# C. Selectable M-Cycle Air Split Ratio (λ = m_pro / m_wor)
# Format: (eps_wb_max, product_flow_multiplier, evap_water_multiplier, short_label)
if lambda_choice.startswith("1:1"):
    eps_max, flow_mult, water_mult, lambda_tag = 1.07, 1.00, 0.85, "1:1"
elif lambda_choice.startswith("1:2"):
    eps_max, flow_mult, water_mult, lambda_tag = 1.18, 0.85, 1.00, "1:2"
else:  # 1:3
    eps_max, flow_mult, water_mult, lambda_tag = 1.24, 0.68, 1.18, "1:3"

airflow_factor = ((fan_pct / 100.0) ** 0.75) * flow_mult
bed_permeability = 0.85  # Granular KMnO4 biochar bed resistance
circ_factor = ((circ_fan_pct / 100.0) ** 0.75) * bed_permeability

# Higher working-air fraction (1:2 and 1:3) evaporates slightly more water in wet channels
water_req = (20.0 + 45.0 * (fan_pct / 100.0)) * water_mult
wetness_factor = min(1.0, water_flow / max(1.0, water_req))

eps_wb = eps_max * min(1.0, (fan_pct / 100.0) ** 0.65) * wetness_factor
t_supply_air = max(t_dp + 0.3, t_intake - eps_wb * (t_intake - t_wb))

# Remaining water in 2.5L (2500 mL) reservoir at elapsed sim_hour
actual_evap_rate = min(water_flow, water_req) * (fan_pct / 100.0)
water_rem_ml = max(0.0, 2500.0 - actual_evap_rate * sim_hour)

# D. Normal Malaysian Tap Water (27.0°C) in 2.5L Reservoir
t_water_init = 27.0
water_sink_decay = np.exp(-sim_hour / 24.0)
t_water_now = t_wb + (t_water_init - t_wb) * water_sink_decay
q_water_exchange = (t_supply_air - t_water_now) * 0.45 * wetness_factor

# E. Heat Balance Inside Chamber
q_resp = fruit_kg * 0.32
q_int_fan = 1.8 * (circ_fan_pct / 100.0)
cooling_cap = 1.8 + 18.5 * airflow_factor * (0.90 + 0.16 * circ_factor)

t_core = (UA_wall * t_ext + q_resp + q_int_fan - q_water_exchange + cooling_cap * t_supply_air) / (UA_wall + cooling_cap)
packing_penalty = (1.25 if is_full else 0.0) * (1.15 - 0.35 * airflow_factor - 0.38 * circ_factor)
t_core = round(float(t_core + max(0.0, packing_penalty)), 1)

rh_int = round(float(np.clip(68.0 + 22.0 * wetness_factor + (2.5 if is_full else 0.0), 50.0, 95.0)), 1)

# ==========================================
# 5. SPATIAL 3D TEMPERATURE CLOUD & PROBES
# ==========================================
X_START, X_END = 155.0, L - WALL
Y_START, Y_END = WALL, W - WALL
Z_START, Z_END = WALL + 30.0, H - WALL

nx, ny, nz = 15, 11, 9
xg = np.linspace(X_START + 10, X_END - 10, nx)
yg = np.linspace(Y_START + 10, Y_END - 10, ny)
zg = np.linspace(Z_START + 10, Z_END - 10, nz)
X, Y, Z = np.meshgrid(xg, yg, zg, indexing="ij")

norm_x = (X - xg.min()) / (xg.max() - xg.min())
norm_z = (Z - zg.min()) / (zg.max() - zg.min())

mixing_factor = 1.0 - 0.48 * circ_factor
spread = (3.4 if is_full else 1.7) * (1.20 - 0.45 * airflow_factor) * mixing_factor
T_field = (t_core - 0.45 * spread) + spread * (0.65 * norm_x + 0.35 * norm_z)

probes = [
    {"name": "P1: M-Cycle Outlet",  "x": 170, "y": 242, "z": 140, "T": round(t_supply_air + 0.2, 1)},
    {"name": "P2: Scrubber Outlet", "x": 455, "y": 242, "z": 200, "T": round(t_core - 0.05 * spread, 1)},
    {"name": "P3: Produce Core",    "x": 510, "y": 242, "z": 160, "T": t_core},
    {"name": "P4: Upper Canopy",    "x": 480, "y": 242, "z": 345, "T": round(t_core + 0.45 * spread, 1)},
    {"name": "P5: Far Wall",        "x": 635, "y": 242, "z": 210, "T": round(t_core + 0.60 * spread, 1)},
]

# ==========================================
# 6. ML SHELF-LIFE PREDICTION
# ==========================================
scrub_efficiency = 0.60 + 0.45 * circ_factor
thermal_hrs_now = t_core * sim_hour
base_gas = 140.0 if is_full else 115.0
gas_growth = (190.0 if is_full else 90.0) / scrub_efficiency
gas_ppm_now = base_gas + ((sim_hour / 72.0) ** 2) * gas_growth

rem_hours = max(0.0, BIAS + W_TEMP * t_core + W_RH * rh_int + W_GAS * gas_ppm_now + W_THERMAL * thermal_hrs_now)
grade = "Grade A" if rem_hours >= 48 else ("Grade B" if rem_hours >= 24 else ("Grade C" if rem_hours >= 8 else "Grade D"))

# ==========================================
# 7. BUILD 3D PARAMETRIC BOX MODEL
# ==========================================
fig = go.Figure()

# A. Outer Crate Shell
add_3d_box(fig, 0, L, 0, W, 0, H, color="#94a3b8", opacity=0.12, name="Crate Shell (685×485×410 mm)")

# B. Rear M-Cycle Core & 2.5L Tap-Water Reservoir
add_3d_box(fig, WALL, 145, WALL, 235, WALL, 330, color="#3b82f6", opacity=0.45, name=f"8-Plate M-Cycle Core (λ={lambda_tag})")
add_3d_box(fig, WALL, 145, 240, W - WALL, 230, 365, color="#38bdf8", opacity=0.35, name="2.5L Reservoir (27°C Tap)")

# C. Two 12V Intake Fans on Left Wall (y = 0)
add_3d_box(fig, 40, 130, -8, 4, 215, 305, color="#1e293b", opacity=0.85, name="12V Intake Fans (y=0)")
add_3d_box(fig, 40, 130, -8, 4, 105, 195, color="#1e293b", opacity=0.85, name="")

# D. Opposite-Side Wet Exhaust Vent on Right Wall (y = W) -> Prevents Short-Circuiting
add_3d_box(fig, 45, 125, W - 4, W + 8, 120, 220, color="#dc2626", opacity=0.85, name="Opposite Exhaust Vent (y=W)")
if fan_pct > 0:
    # Scale exhaust cone slightly with working-air fraction (larger for 1:2 and 1:3)
    exhaust_cone_size = 18 if lambda_tag == "1:1" else (23 if lambda_tag == "1:2" else 28)
    fig.add_trace(go.Cone(
        x=[85], y=[W + 38], z=[170],
        u=[0], v=[35], w=[0],
        colorscale="Reds", showscale=False, sizemode="absolute", sizeref=exhaust_cone_size,
        name="Warm Wet Exhaust (Away)"
    ))

# E. 3 cm Slatted False Floor
add_3d_box(fig, X_START, X_END, Y_START, Y_END, WALL, WALL + 30, color="#cbd5e1", opacity=0.4, name="3 cm False Floor")

# F. Central Perforated Divider + Horizontally Stacked Fan & KMnO4 Scrubber
mid_x = (X_START + X_END) / 2
add_3d_box(fig, mid_x - 4, mid_x + 4, Y_START + 20, Y_END - 20, Z_START, Z_END - 30, color="#64748b", opacity=0.30, name="Perforated Divider")
add_3d_box(fig, mid_x - 40, mid_x - 18, 190, 295, 150, 250, color="#f97316", opacity=0.88, name="Inline Scrubber Fan")
add_3d_box(fig, mid_x - 18, mid_x + 22, 185, 300, 145, 255, color="#a855f7", opacity=0.72, name="KMnO₄ Scrubber")

if circ_fan_pct > 0:
    fig.add_trace(go.Cone(
        x=[mid_x - 75, mid_x + 42], y=[242.5, 242.5], z=[200, 200],
        u=[30, 30], v=[0, 0], w=[0, 0],
        colorscale="Blues", showscale=False, sizemode="absolute", sizeref=18,
        name="Scrubbed Airflow"
    ))

# G. Front Electronics Bay & OLED Display
add_3d_box(fig, L - 110, L - 30, W - 4, W + 8, 130, 210, color="#0f172a", opacity=0.9, name="ESP32 & OLED Display")

# H. Lid with 12W Solar Panel
lid_z0 = H + (110 if lid_open else 2)
lid_z1 = lid_z0 + 22
add_3d_box(fig, 0, L, 0, W, lid_z0, lid_z1, color="#94a3b8", opacity=0.35, name="Insulated Lid")
add_3d_box(fig, 60, 240, 260, 440, lid_z1, lid_z1 + 6, color="#1d4ed8", opacity=0.85, name="12W Solar Panel")

# I. Translucent Blue -> Red Volumetric Temperature Cloud
fig.add_trace(go.Volume(
    x=X.flatten(), y=Y.flatten(), z=Z.flatten(),
    value=T_field.flatten(), isomin=20.0, isomax=36.0, opacity=0.16,
    surface_count=14, colorscale="RdBu_r",
    colorbar=dict(title="Internal Temp (°C)", x=1.02), name="Thermal Field"
))

# J. Fruits & Vegetables Inside Chamber
n_fruits = 65 if is_full else 14
rng = np.random.default_rng(12)
fx = rng.uniform(X_START + 25, X_END - 25, n_fruits)
fy = rng.uniform(Y_START + 25, Y_END - 25, n_fruits)
fz = rng.uniform(Z_START + 15, (Z_END - 25) if is_full else (Z_START + 75), n_fruits)
fig.add_trace(go.Scatter3d(
    x=fx, y=fy, z=fz, mode="markers",
    marker=dict(size=10, color="#22c55e", opacity=0.65, line=dict(color="#14532d", width=1)),
    name=f"Produce ({int(fruit_kg)} kg)"
))

# K. Floating 3D Temperature Probe Callouts
fig.add_trace(go.Scatter3d(
    x=[p["x"] for p in probes], y=[p["y"] for p in probes], z=[p["z"] for p in probes],
    mode="markers+text", marker=dict(size=7, color="#0f172a", symbol="diamond"),
    text=[f"{p['name']}<br><b>{p['T']}°C</b>" for p in probes],
    textposition="top center", textfont=dict(size=11, color="#0f172a"), name="Temp Probes"
))

fig.update_layout(
    height=640, margin=dict(l=0, r=0, t=20, b=0),
    legend=dict(orientation="h", yanchor="bottom", y=1.01, xanchor="left", x=0),
    scene=dict(
        xaxis=dict(title="Length (685 mm)", range=[-20, L + 20]),
        yaxis=dict(title="Width (485 mm)", range=[-45, W + 65]),
        zaxis=dict(title="Height (410 mm)", range=[0, H + 160]),
        aspectmode="data", camera=dict(eye=dict(x=1.45, y=-1.55, z=0.95))
    )
)

# ==========================================
# 8. TOP METRICS & DIAGNOSTICS
# ==========================================
st.title("❄️ AgroCool Bio-vault — 3D Digital Twin (685 × 485 × 410 mm Commercial Crate)")

c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Produce Core Temp", f"{t_core} °C", f"{round(t_core - t_ext, 1)} °C vs Ambient", delta_color="inverse")
c2.metric(f"M-Cycle Supply (λ={lambda_tag})", f"{t_supply_air:.1f} °C", f"ε_wb: {eps_wb*100:.0f}% | DP: {t_dp:.1f}°C")
c3.metric("Internal Humidity", f"{rh_int} %", "Target: 85–90%")
c4.metric("Predicted Shelf Life", f"{rem_hours:.1f} hrs", grade)
c5.metric("2.5L Tank Remaining", f"{int(water_rem_ml)} mL", f"Evap: {actual_evap_rate:.1f} mL/hr")

if 22.0 <= t_core <= 26.0:
    st.success(f"✅ **Target Reached ({t_core}°C):** With `λ = {lambda_tag}` and opposite-side exhaust routing, **{int(fruit_kg)} kg** of produce stays inside the 22–26°C Grade-A zone.")
elif t_core < 22.0:
    st.info(f"❄️ **Sub-22°C Cooling ({t_core}°C):** Reduce M-Cycle fan speed slightly to conserve reservoir water.")
else:
    st.warning(f"⚠️ **Above Target ({t_core}°C > 26°C):** Try adjusting the air split ratio (`1:1` vs `1:2` vs `1:3`), increasing fan speed, or checking ambient humidity ({int(rh_ext)}%).")

st.plotly_chart(fig, use_container_width=True)