# AgroCool Bio-Vault Prototype — M-Cycle Parametric Optimization Report

**Team:** NOT A FRIDGE (`GSC26-055`)  
**Model:** 1-D Finite-Difference Counterflow M-Cycle Heat & Mass Transfer + Multi-Layer Insulation Solver ([`physics/mcycle_solver.py`](../physics/mcycle_solver.py))  
**Objective:** Determine (1) the optimal number of M-Cycle wet/dry (`W/D`) channels and (2) the optimal PWM fan speed for the short-side field prototype under typical sunny Malaysian afternoon conditions (`33.0 °C`, `58% RH`).

---

## 1. Fixed Simulation Variables

All parameters below were held constant across both parametric studies unless explicitly varied:

| Category | Parameter | Fixed Value | Notes / Physics Basis |
| :--- | :--- | :--- | :--- |
| **Ambient Conditions** | External Dry-Bulb Temperature (`T_amb`) | **`33.0 °C`** | Typical sunny Malaysian afternoon |
| | External Relative Humidity (`RH_amb`) | **`58.0%`** | Psychrometric `T_wb = 25.98 °C`, `T_dp = 23.64 °C` |
| **Box Geometry** | Outer Enclosure (`L × W × H`) | `470 × 330 × 300 mm` | `40 L` insulated prototype crate |
| | Interior Cavity (`L × W × H`) | `404 × 263 × 271 mm` | Short-side cooling core layout |
| | Porous Under-Plate Height | **`25.0 mm`** | Bottom distribution plenum clearance |
| **Insulation Layers** | 4 Side Walls + Bottom | **`33.0 mm` composite** | `5 mm` XPE Al-foil (`k = 0.036`) + `25 mm` coconut coir (`k = 0.047`) + `3 mm` coroplast (`k = 0.065`) |
| | Lid Insulation | **`3 mm` HDPE + `20 mm` XPE Al-foil** | Total enclosure thermal conductance `UA = 0.694 W/K` |
| **M-Cycle Core** | Pad Dimensions (`Width × Length`) | **`240 mm × 200 mm`** | Short-side wall; `200 mm` top-to-bottom airflow length |
| | Aluminum Plate Thickness | **`1.0 mm`** | Purchased aluminum sheets (`k = 205 W/(m·K)`) |
| | Nominal Plate Gap | **`3.0 mm`** | Aluminum-to-aluminum channel pitch |
| | Cellulose Paper Dry Thickness | **`0.4 mm`** | Lined on both faces of every wet channel (`2W` sheets total) |
| | Working Air Split Ratio (`r`) | **`38%`** | `38%` working (exhaust) / `62%` cooled product airflow |
| **Hardware & Load** | Cooling Fan | `1 × 8025 5V` Axial Fan | `80 × 80 × 25 mm` (`11.5 L/s` free air, `22 Pa` max static, `1.0 W` rated) |
| | Produce Payload | **`7.5 kg` (Full Load)** | Bananas (`0.11 W/kg` @ `20 °C`, `Q10 = 2.1`) |
| | Scrubber & Electronics | Passive KMnO₄ (`0 W`) + External ESP32 (`0.05 W`) | Fanless side-wall scrubber; only internal sensors inside chamber |
| | Water Reservoir | `1.5 L` | Top-partition gravity/capillary feed trough |

---

## 2. Study 1 — Optimal Number of W/D Channels (`W = 6` to `14`)

**Controlled Variable:** Fan speed fixed at **`65%` PWM** (`P_fan = 0.39 W`).  
**Manipulated Variable:** Number of wet channels `W` from `6` to `14` (alternating stack `|W|D|W|...|W|`, giving `D = W − 1` dry channels and `2W` total aluminum plates).

### 2.1 Simulation Results Table (W/D Channels Sweep)

| Wet Channels (`W`) | Core Pattern (`W/D`) | Total Al Plates (`2W`) | Stack Depth (mm) | Remaining Cooling Space (mm) | Wetted Area (m²) | Total Flow `V_tot` (L/s) | Pressure Drop `ΔP` (Pa) | M-Cycle Supply `T_supply` (°C) | Wet-Bulb Eff. `ε_wb` (%) | **Chamber Temp `T_chamber` (°C)** | Chamber RH (%) | Evap Rate (mL/h) | `1.5 L` Tank Runtime (h) |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| 6 | 6W / 5D | 12 | 45.0 | 351.0 | 0.576 | 2.84 | 8.0 | 24.66 | 118.8 | 27.36 | 80.2 | 25.4 | 59.0 |
| 7 | 7W / 6D | 14 | 53.0 | 343.0 | 0.672 | 3.22 | 7.6 | 24.55 | 120.4 | 27.01 | 81.8 | 28.9 | 51.9 |
| 8 | 8W / 7D | 16 | 61.0 | 335.0 | 0.768 | 3.56 | 7.2 | 24.45 | 121.9 | 26.74 | 83.2 | 31.7 | 47.3 |
| 9 | 9W / 8D | 18 | 69.0 | 327.0 | 0.864 | 3.86 | 6.8 | 24.35 | 123.3 | 26.51 | 84.3 | 34.2 | 43.9 |
| **10 (`×`)** | **10W / 9D** | **20** | **77.0** | **319.0** | **0.960** | **4.12** | **6.5** | **24.26** | **124.6** | **26.32** | **85.2** | **36.2** | **41.4** |
| 11 | 11W / 10D | 22 | 85.0 | 311.0 | 1.056 | 4.35 | 6.2 | 24.18 | 125.7 | 26.16 | 86.0 | 38.0 | 39.5 |
| 12 | 12W / 11D | 24 | 93.0 | 303.0 | 1.152 | 4.55 | 5.9 | 24.11 | 126.7 | 26.03 | 86.7 | 39.4 | 38.1 |
| 13 | 13W / 12D | 26 | 101.0 | 295.0 | 1.248 | 4.73 | 5.6 | 24.04 | 127.6 | 25.91 | 87.3 | 40.6 | 36.9 |
| 14 | 14W / 13D | 28 | 109.0 | 287.0 | 1.344 | 4.89 | 5.3 | 23.99 | 128.5 | 25.81 | 87.9 | 41.6 | 36.1 |

### 2.2 Optimization Graph — Temperature vs. W/D Channels

![Study 1: Temperature vs. M-Cycle W/D Channels](figures/wd_channels_optimization.png)

### 2.3 Engineering Selection (`× Optimal = W = 10` / `10W / 9D`)

- **Diminishing Thermal Returns Beyond `W = 10`:** Increasing from `6W/5D` to `10W/9D` lowers `T_chamber` by **`-1.04 °C`** (`27.36 → 26.32 °C`) as parallel flow area rises and system static pressure drops from `8.0` to `6.5 Pa`. Adding 4 more wet channels (`10W → 14W`, `+8` aluminum plates and `+32 mm` depth) yields only **`-0.51 °C`** more (`~0.10–0.13 °C` per extra wet channel).
- **Exact Mechanical Fit with the `8025` Fan:** At `W = 10`, the core stack thickness is **`77.0 mm`**, matching the **`80 mm`** `8025` axial fan housing cleanly with minimal plenum transition loss. Above `W = 10`, the stack exceeds the fan depth (`85–109 mm`) and eats into the produce chamber (shrinking cooling space length from `319 mm` down to `287 mm`).
- **Target Humidity Threshold Achieved:** `W = 10` is the **first configuration to enter the `85–90% RH` target produce preservation band** (`85.2% RH`), while achieving sub-wet-bulb supply air (`24.26 °C`, `ε_wb = 124.6%`) and `41.4 h` runtime per `1.5 L` fill.

---

## 3. Study 2 — Optimal Fan Speed with Watt-Usage & Voltage Factor (`40%` to `100%`)

**Controlled Variable:** M-Cycle core fixed at **`W = 10`** (`10W / 9D` = `20` aluminum plates, matching the dashboard slider setting `10` selected from Study 1).  
**Manipulated Variable:** `8025 5V` axial fan PWM speed from **`40%`** to **`100%`** in `5%` increments (`V_eff = 5.0 V × Duty`).

### 3.1 Governing Power & Multi-Objective Optimization Equations

- **Fan Affinity Power Law:** $P_{\text{fan}} = P_{\text{rated}} \cdot \left(\frac{\text{Speed}\%}{100}\right)^{2.2}$ (where $P_{\text{rated}} = 1.00\text{ W}$ at `5.0 V`). Because power grows super-linearly while cooling flattens past `60%`, running at a lower voltage/duty cycle yields major battery savings.
- **Cooling Coefficient of Performance:** $\text{COP}_{\text{cool}} = \frac{Q_{\text{cooling}}}{P_{\text{fan}}}$ (watts of heat removed per watt of fan electricity).
- **Thermal–Power Composite Cost Index ($J$, lower is better):** balances low chamber temperature (`80%` weight) with low electrical watt consumption (`20%` weight):

$$J = 0.80 \cdot \frac{T_{\text{ch}} - T_{\min}}{T_{\max} - T_{\min}} + 0.20 \cdot \frac{P_{\text{fan}} - P_{\min}}{P_{\max} - P_{\min}}$$

- **Battery Runtime Basis:** Standard `10,000 mAh` (`3.7 V` Li-ion = `37.0 Wh`) portable power bank at `85%` DC-DC boost efficiency (`31.45 Wh` usable energy). Both **fan-only runtime** (`31.45 Wh / P_fan`) and **full-system runtime** (fan + `0.35 W` external ESP32/sensors) are reported below.

### 3.2 Simulation Results Table (Fan Speed, Voltage, Watt Usage & Battery Runtime)

| Fan Speed (%) | Eff. Voltage `V_eff` (V) | Total Flow `V_tot` (L/s) | Pressure Drop `ΔP` (Pa) | M-Cycle Supply `T_supply` (°C) | **Chamber Temp `T_chamber` (°C)** | Chamber RH (%) | **Fan Power `P_fan` (W)** | Cooling COP (`Q_cool / P_fan`) | **Thermal–Power Cost `J` (↓)** | Battery Life — Fan Only (h) | Battery Life — Fan + ESP32 (h) | Evap Rate (mL/h) | `1.5 L` Tank Runtime (h) |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| 40% | 2.00* | 1.94 | 2.9 | 23.74 | 27.51 | 79.5 | 0.13 | 40.4 | 0.800 | 236.1 | 65.1 | 13.9 | 107.9 |
| 45% | 2.25* | 2.35 | 3.5 | 23.74 | 27.03 | 81.7 | 0.17 | 32.9 | 0.489 | 182.2 | 60.2 | 18.1 | 83.1 |
| 50% | 2.50* | 2.77 | 4.2 | 23.80 | 26.70 | 83.3 | 0.22 | 27.2 | 0.281 | 144.5 | 55.4 | 22.4 | 66.8 |
| 55% | 2.75 | 3.21 | 4.9 | 23.93 | 26.50 | 84.3 | 0.27 | 22.6 | 0.159 | 117.2 | 50.9 | 27.0 | 55.6 |
| 60% | 3.00 | 3.66 | 5.7 | 24.08 | 26.38 | 85.0 | 0.33 | 19.0 | 0.093 | 96.8 | 46.6 | 31.6 | 47.5 |
| **65% (`×`)** | **3.25** | **4.12** | **6.5** | **24.26** | **26.32** | **85.2** | **0.39** | **16.1** | **0.066** | **81.1** | **42.6** | **36.2** | **41.4** |
| 70% | 3.50 | 4.58 | 7.3 | 24.45 | 26.31 | 85.3 | 0.46 | 13.8 | 0.076 | 68.9 | 39.0 | 40.9 | 36.7 |
| 75% | 3.75 | 5.05 | 8.1 | 24.64 | 26.34 | 85.1 | 0.53 | 11.9 | 0.112 | 59.2 | 35.7 | 45.3 | 33.1 |
| 80% | 4.00 | 5.53 | 9.0 | 24.83 | 26.39 | 84.9 | 0.61 | 10.4 | 0.164 | 51.4 | 32.7 | 49.5 | 30.3 |
| 85% | 4.25 | 6.01 | 9.9 | 25.02 | 26.46 | 84.6 | 0.70 | 9.1 | 0.231 | 45.0 | 30.0 | 54.0 | 27.8 |
| 90% | 4.50 | 6.50 | 10.8 | 25.21 | 26.54 | 84.1 | 0.79 | 8.0 | 0.305 | 39.7 | 27.5 | 58.3 | 25.7 |
| 95% | 4.75 | 6.99 | 11.7 | 25.40 | 26.64 | 83.7 | 0.89 | 7.1 | 0.395 | 35.2 | 25.3 | 62.6 | 23.9 |
| 100% | 5.00 | 7.48 | 12.7 | 25.58 | 26.74 | 83.2 | 1.00 | 6.4 | 0.487 | 31.4 | 23.3 | 66.9 | 22.4 |

*\*Note: Below `~2.5–3.0 V` (`≤ 50%`), many `5 V` brushless DC `8025` fans are near their stall/startup voltage floor unless driven via PWM kick-start.*

### 3.3 Dual-Axis Optimization Graph — Temperature & Fan Power vs. Fan Speed

![Study 2: Temperature & Fan Power vs. Fan Speed](figures/fan_speed_optimization.png)

### 3.4 Engineering Selection (`× Optimal = 65%` PWM / `3.25 V` eff. / `0.39 W`)

Including the watt-usage factor confirms **`65%` fan speed** as the **global multi-objective optimum** (`J = 0.066`, lowest across the entire `40–100%` sweep — and remains optimal across every cooling-priority weighting from `70/30` to `85/15`):

1. **Same Low Temperature as `70%`:** `65%` reaches **`26.32 °C`** (`85.2% RH`) versus `70%` at `26.31 °C` — a **`0.01 °C` difference** that is well below typical DHT22/DS18B20 sensor resolution (`±0.1–0.5 °C`).
2. **Lower Voltage, Significant Battery Savings:** Dropping from `70%` (`3.50 V`, `0.46 W`) to **`65%` (`3.25 V`, `0.39 W`)** cuts fan watt usage by **`-15.2%`**, extending fan-only battery runtime on a `10,000 mAh` power bank by **`+12.2 hours`** (`68.9 h → 81.1 h`) and full-system runtime (with ESP32) by **`+3.6 hours`** (`39.0 h → 42.6 h`). Compared to `100%` (`5.00 V`, `1.00 W`), `65%` saves **`-61%` fan power**, runs **`2.58×` longer on battery** (fan load), and is **`0.42 °C` cooler**!
3. **Reliable Low-Voltage Fan Operation:** At `3.25 V` effective (`65%` PWM), the `5 V` brushless fan stays comfortably above its `~2.5–3.0 V` startup threshold, avoiding stall issues that occur at `40–50%`.
4. **Bonus Water Savings:** Evaporation drops from `40.9 mL/h` (`70%`) to **`36.2 mL/h`** (`65%`), extending the `1.5 L` reservoir runtime by **`+4.7 hours`** (`36.7 h → 41.4 h`) — matching the `42.6 h` full-system battery runtime so battery and water need servicing on the same ~42-hour cycle!

---

## 4. Final Recommended Prototype Operating Point

| Parameter | Recommended Optimal Setting (`×`) | Comparison vs. `70%` (Thermal-Only Min) | Comparison vs. `100%` (Full `5 V`) |
| :--- | :---: | :---: | :---: |
| **M-Cycle Core (`W/D`)** | **`10W / 9D`** (`20 × 1.0 mm` Al plates, `20` cellulose sheets) | Same (`77.0 mm` stack, `319 mm` cooling space) | Same |
| **Fan Speed / Effective Voltage** | **`65%` PWM (`3.25 V` eff.)** | `-0.25 V` lower | `-1.75 V` lower |
| **Steady-State Chamber Temp** | **`26.32 °C`** (`-6.68 °C` vs. `33 °C`) | `+0.01 °C` (virtually identical) | **`-0.42 °C` cooler** |
| **Chamber Relative Humidity** | **`85.2% RH`** (inside `85–90%` Grade-A band) | `-0.1% RH` | `+2.0% RH` better |
| **Fan Power Usage (`P_fan`)** | **`0.39 W`** (`COP = 16.1`) | **`-15.2%` less power** | **`-61.0%` less power** |
| **`10,000 mAh` Battery Runtime** | **`81.1 h` fan-only / `42.6 h` with ESP32** | **`+12.2 h` fan / `+3.6 h` system** | **`+49.7 h` fan / `+19.3 h` system** |
| **`1.5 L` Water Tank Runtime** | **`41.4 h`** (`36.2 mL/h`) | **`+4.7 h` longer** | **`+19.0 h` longer** |
