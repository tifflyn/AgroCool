# AgroCool Bio-Vault Prototype — M-Cycle Parametric Optimization Report

**Team:** NOT A FRIDGE (`GSC26-055`)  
**Model:** 1-D Finite-Difference Counterflow M-Cycle Heat & Mass Transfer + Multi-Layer Insulation Solver ([`physics/mcycle_solver.py`](../physics/mcycle_solver.py))  
**Objective:** Determine (1) the optimal number of M-Cycle wet/dry (`W/D`) channels, (2) the optimal PWM fan speed incorporating electrical watt/voltage usage, (3) the optimal aluminum plate gap (`2.5–6.0 mm`) with a coupled **`3.0 mm @ 65%` vs. `2.5 mm @ 100%`** trade-off comparison, (4) the optimal working air split ratio `r (%)` (`20–75%`), and (5) the daily evaporative water demand & reservoir volume across Malaysian humidity, temperature, and fan-speed conditions to guide **humidity-triggered pump `ON / OFF` switching** for the short-side field prototype.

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
| | Lid Insulation | **`3 mm` HDPE + `5 mm` XPE Al-foil** | Total enclosure thermal conductance `UA = 0.839 W/K` (`U_lid = 2.30 W/(m²·K)`) |
| **M-Cycle Core** | Pad Dimensions (`Width × Length`) | **`240 mm × 200 mm`** | Short-side wall; `200 mm` top-to-bottom airflow length |
| | Aluminum Plate Thickness | **`1.0 mm`** | Purchased aluminum sheets (`k = 205 W/(m·K)`) |
| | Nominal Plate Gap | **`3.0 mm`** | Aluminum-to-aluminum channel pitch |
| | Cellulose Paper Dry Thickness | **`0.4 mm`** | Lined on both faces of every wet channel (`2W` sheets total) |
| | Working Air Split Ratio (`r`) | **`38%`** | `38%` working (exhaust) / `62%` cooled product airflow |
| **Hardware & Load** | Cooling Fan | `1 × 8025 5V` Axial Fan | `80 × 80 × 25 mm` (`11.5 L/s` free air, `22 Pa` max static, `1.0 W` rated) |
| | Produce Payload | **`7.5 kg` (Full Load)** | Bananas (`0.11 W/kg` @ `20 °C`, `Q10 = 2.1`) |
| | Ethylene Control & Electronics | Active MQ-135 Gas-Purge Fan Override (no chemical scrubber) + External ESP32 (`0.05 W`) | Boosts fan speed when ethylene ppm spikes, then falls back to ML optimal cooling PWM; only internal sensors inside chamber |
| | Water Reservoir | `1.5 L` | Top-partition gravity/capillary feed trough |

---

## 2. Study 1 — Optimal Number of W/D Channels (`W = 6` to `14`)

**Controlled Variable:** Fan speed fixed at **`65%` PWM** (`P_fan = 0.39 W`).  
**Manipulated Variable:** Number of wet channels `W` from `6` to `14` (alternating stack `|W|D|W|...|W|`, giving `D = W − 1` dry channels and `2W` total aluminum plates).

### 2.1 Simulation Results Table (W/D Channels Sweep)

| Wet Channels (`W`) | Core Pattern (`W/D`) | Total Al Plates (`2W`) | Stack Depth (mm) | Remaining Cooling Space (mm) | Wetted Area (m²) | Total Flow `V_tot` (L/s) | Pressure Drop `ΔP` (Pa) | M-Cycle Supply `T_supply` (°C) | Wet-Bulb Eff. `ε_wb` (%) | **Chamber Temp `T_chamber` (°C)** | Chamber RH (%) | Evap Rate (mL/h) | `1.5 L` Tank Runtime (h) |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| 6 | 6W / 5D | 12 | 45.0 | 351.0 | 0.576 | 2.84 | 8.0 | 24.66 | 118.8 | 27.65 | 78.9 | 25.4 | 59.0 |
| 7 | 7W / 6D | 14 | 53.0 | 343.0 | 0.672 | 3.22 | 7.6 | 24.55 | 120.4 | 27.29 | 80.5 | 28.9 | 51.9 |
| 8 | 8W / 7D | 16 | 61.0 | 335.0 | 0.768 | 3.56 | 7.2 | 24.45 | 121.9 | 27.01 | 81.9 | 31.7 | 47.3 |
| 9 | 9W / 8D | 18 | 69.0 | 327.0 | 0.864 | 3.86 | 6.8 | 24.35 | 123.3 | 26.77 | 83.0 | 34.2 | 43.9 |
| **10 (`×`)** | **10W / 9D** | **20** | **77.0** | **319.0** | **0.960** | **4.12** | **6.5** | **24.26** | **124.6** | **26.58** | **83.9** | **36.2** | **41.4** |
| 11 | 11W / 10D | 22 | 85.0 | 311.0 | 1.056 | 4.35 | 6.2 | 24.18 | 125.7 | 26.42 | 84.8 | 38.0 | 39.5 |
| 12 | 12W / 11D | 24 | 93.0 | 303.0 | 1.152 | 4.55 | 5.9 | 24.11 | 126.7 | 26.27 | 85.5 | 39.4 | 38.1 |
| 13 | 13W / 12D | 26 | 101.0 | 295.0 | 1.248 | 4.73 | 5.6 | 24.04 | 127.6 | 26.15 | 86.1 | 40.6 | 36.9 |
| 14 | 14W / 13D | 28 | 109.0 | 287.0 | 1.344 | 4.89 | 5.3 | 23.99 | 128.5 | 26.05 | 86.6 | 41.6 | 36.1 |

### 2.2 Optimization Graph — Temperature vs. W/D Channels

![Study 1: Temperature vs. M-Cycle W/D Channels](figures/wd_channels_optimization.png)

### 2.3 Engineering Selection (`× Optimal = W = 10` / `10W / 9D`)

- **Diminishing Thermal Returns Beyond `W = 10`:** Increasing from `6W/5D` to `10W/9D` lowers `T_chamber` by **`-1.07 °C`** (`27.65 → 26.58 °C`) as parallel flow area rises and system static pressure drops from `8.0` to `6.5 Pa`. Adding 4 more wet channels (`10W → 14W`, `+8` aluminum plates and `+32 mm` depth) yields only **`-0.53 °C`** more (`~0.10–0.16 °C` per extra wet channel).
- **Exact Mechanical Fit with the `8025` Fan:** At `W = 10`, the core stack thickness is **`77.0 mm`**, matching the **`80 mm`** `8025` axial fan housing cleanly with minimal plenum transition loss. Above `W = 10`, the stack exceeds the fan depth (`85–109 mm`) and eats into the produce chamber (shrinking cooling space length from `319 mm` down to `287 mm`).
- **Strong Humidity Preservation Achieved:** `W = 10` maintains **`83.9% RH`** (climbing to **`84.8% RH`** on the finalized `10W / 10D` core at `r = 30%`), while achieving sub-wet-bulb supply air (`24.26 °C`, `ε_wb = 124.6%`) and `41.4 h` runtime per `1.5 L` fill.
- **Final AutoCAD Build Implementation (`10W / 10D`):** While the symmetric parametric sweeps in Studies 1–4 use the `|W|D|...|W|` (`10W / 9D`, `20`-plate, `18` shared walls) baseline, the finalized FKT AutoCAD core uses **`10W / 10D`** (`|W|D|...|W|D|`, **`21 × 1.0 mm` Al plates**, **`20` cellulose sheets**, **`19` shared heat-exchange walls**, **`81.0 mm` stack depth**, `315 mm` cooling space). Adding the 10th dry channel requires only `+1` aluminum plate (zero extra cellulose), matches the `80 mm` fan housing within `1 mm`, lowers pressure drop (`6.2 → 6.0 Pa`), and improves cooling to **`26.42 °C` (`84.8% RH`)** at `65%` fan and `r = 30%` with the `5 mm` XPE foil lid. For best thermal boundary performance, the outermost dry channel is positioned on the inner partition (produce-chamber) side and the outermost wet channel against the insulated outer wall.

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
| 40% | 2.00* | 1.94 | 2.9 | 23.74 | 27.88 | 77.8 | 0.13 | 44.3 | 0.800 | 236.1 | 65.1 | 13.9 | 107.9 |
| 45% | 2.25* | 2.35 | 3.5 | 23.74 | 27.39 | 80.1 | 0.17 | 36.5 | 0.511 | 182.2 | 60.2 | 18.1 | 83.1 |
| 50% | 2.50* | 2.77 | 4.2 | 23.80 | 27.03 | 81.7 | 0.22 | 30.2 | 0.309 | 144.5 | 55.4 | 22.4 | 66.8 |
| 55% | 2.75 | 3.21 | 4.9 | 23.93 | 26.80 | 82.8 | 0.27 | 25.3 | 0.182 | 117.2 | 50.9 | 27.0 | 55.6 |
| 60% | 3.00 | 3.66 | 5.7 | 24.08 | 26.66 | 83.6 | 0.33 | 21.3 | 0.109 | 96.8 | 46.6 | 31.6 | 47.5 |
| **65% (`×`)** | **3.25** | **4.12** | **6.5** | **24.26** | **26.58** | **83.9** | **0.39** | **18.1** | **0.076** | **81.1** | **42.6** | **36.2** | **41.4** |
| 70% | 3.50 | 4.58 | 7.3 | 24.45 | 26.55 | 84.1 | 0.46 | 15.5 | 0.075 | 68.9 | 39.0 | 40.9 | 36.7 |
| 75% | 3.75 | 5.05 | 8.1 | 24.64 | 26.56 | 84.1 | 0.53 | 13.4 | 0.096 | 59.2 | 35.7 | 45.3 | 33.1 |
| 80% | 4.00 | 5.53 | 9.0 | 24.83 | 26.59 | 83.9 | 0.61 | 11.7 | 0.131 | 51.4 | 32.7 | 49.5 | 30.3 |
| 85% | 4.25 | 6.01 | 9.9 | 25.02 | 26.64 | 83.6 | 0.70 | 10.2 | 0.186 | 45.0 | 30.0 | 54.0 | 27.8 |
| 90% | 4.50 | 6.50 | 10.8 | 25.21 | 26.71 | 83.3 | 0.79 | 9.0 | 0.250 | 39.7 | 27.5 | 58.3 | 25.7 |
| 95% | 4.75 | 6.99 | 11.7 | 25.40 | 26.80 | 82.9 | 0.89 | 8.0 | 0.323 | 35.2 | 25.3 | 62.6 | 23.9 |
| 100% | 5.00 | 7.48 | 12.7 | 25.58 | 26.89 | 82.5 | 1.00 | 7.2 | 0.401 | 31.4 | 23.3 | 66.9 | 22.4 |

*\*Note: Below `~2.5–3.0 V` (`≤ 50%`), many `5 V` brushless DC `8025` fans are near their stall/startup voltage floor unless driven via PWM kick-start.*

### 3.3 Dual-Axis Optimization Graph — Temperature & Fan Power vs. Fan Speed

![Study 2: Temperature & Fan Power vs. Fan Speed](figures/fan_speed_optimization.png)

### 3.4 Engineering Selection (`× Optimal = 65%` PWM / `3.25 V` eff. / `0.39 W`)

Including the watt-usage factor confirms **`65%` fan speed** as the **practical multi-objective optimum** (`J = 0.076`, effectively tied with `70%` at `J = 0.075` while cutting fan power by `-15.2%`):

1. **Virtually Identical Low Temperature to `70%`:** `65%` reaches **`26.58 °C`** (`83.9% RH`) versus `70%` at `26.55 °C` — a **`0.03 °C` difference** that is well below AHT20 sensor accuracy (`±0.3 °C`).
2. **Lower Voltage, Significant Battery Savings:** Dropping from `70%` (`3.50 V`, `0.46 W`) to **`65%` (`3.25 V`, `0.39 W`)** cuts fan watt usage by **`-15.2%`**, extending fan-only battery runtime on a `10,000 mAh` power bank by **`+12.2 hours`** (`68.9 h → 81.1 h`) and full-system runtime (with ESP32) by **`+3.6 hours`** (`39.0 h → 42.6 h`). Compared to `100%` (`5.00 V`, `1.00 W`), `65%` saves **`-61%` fan power**, runs **`2.58×` longer on battery** (fan load), and is **`0.31 °C` cooler**!
3. **Reliable Low-Voltage Fan Operation:** At `3.25 V` effective (`65%` PWM), the `5 V` brushless fan stays comfortably above its `~2.5–3.0 V` startup threshold, avoiding stall issues that occur at `40–50%`.
4. **Bonus Water Savings:** Evaporation drops from `40.9 mL/h` (`70%`) to **`36.2 mL/h`** (`65%`), extending the `1.5 L` reservoir runtime by **`+4.7 hours`** (`36.7 h → 41.4 h`) — matching the `42.6 h` full-system battery runtime so battery and water need servicing on the same ~42-hour cycle!

---

## 4. Study 3 — Optimal M-Cycle Plate Gap (`2.5 mm` to `6.0 mm`)

**Controlled Variables:** M-Cycle core fixed at **`10W / 9D`** (`20 × 1.0 mm` Al plates, `0.4 mm` cellulose on both sides of each wet channel = `0.8 mm` total liner thickness per wet channel) and fan speed fixed at **`65%` PWM** (`3.25 V` eff., `0.39 W`, max fan static pressure `ΔP_max = 9.3 Pa`).  
**Manipulated Variable:** Nominal aluminum-to-aluminum plate gap from **`2.5 mm`** to **`6.0 mm`** in `0.5 mm` steps.

### 4.1 Simulation Results Table (Plate Gap Sweep @ `10W / 9D`, `65%` Fan)

| Nominal Plate Gap (mm) | Open Wet Air Gap `H_eff` (mm) | Core Stack Depth (mm) | Remaining Cooling Space (mm) | Total Flow `V_tot` (L/s) | Pressure Drop `ΔP` (Pa) | Dry Conv. `h_dry` (W/m²·K) | M-Cycle Supply `T_supply` (°C) | Wet-Bulb Eff. `ε_wb` (%) | **Chamber Temp `T_chamber` (°C)** | Chamber RH (%) | Evap Rate (mL/h) | `1.5 L` Tank Runtime (h) |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| 2.5 *(Choked)* | 1.7 | 67.5 | 328.5 | 2.77 | 8.0 | 39.9 | 23.74 | 132.0 | 27.03 | 81.8 | 20.4 | 73.5 |
| **3.0 (`×`)** | **2.2** | **77.0** | **319.0** | **4.12** | **6.5** | **33.6** | **24.26** | **124.6** | **26.58** | **83.9** | **36.2** | **41.4** |
| 3.5 | 2.7 | 86.5 | 309.5 | 5.10 | 5.0 | 29.0 | 25.02 | 113.8 | 26.84 | 82.7 | 46.2 | 32.5 |
| 4.0 | 3.2 | 96.0 | 300.0 | 5.77 | 3.8 | 25.6 | 25.69 | 104.2 | 27.23 | 80.8 | 52.1 | 28.8 |
| 4.5 | 3.7 | 105.5 | 290.5 | 6.21 | 2.9 | 22.9 | 26.23 | 96.4 | 27.60 | 79.1 | 55.5 | 27.0 |
| 5.0 | 4.2 | 115.0 | 281.0 | 6.52 | 2.2 | 20.7 | 26.68 | 90.1 | 27.94 | 77.6 | 57.4 | 26.1 |
| 5.5 | 4.7 | 124.5 | 271.5 | 6.70 | 1.8 | 18.9 | 27.04 | 84.9 | 28.22 | 76.3 | 58.2 | 25.8 |
| 6.0 | 5.2 | 134.0 | 262.0 | 6.80 | 1.6 | 17.4 | 27.34 | 80.7 | 28.47 | 75.2 | 58.3 | 25.7 |

### 4.2 Optimization Graph — Temperature vs. Plate Gap

![Study 3: Temperature vs. M-Cycle Plate Gap](figures/plate_gap_optimization.png)

### 4.3 Engineering Selection (`× Global Optimum = 3.0 mm` Plate Gap)

- **Below `3.0 mm` (`2.5 mm` — Flow-Choked Regime):** Subtracting `0.8 mm` of wet cellulose leaves only a `1.7 mm` open wet passage. Because laminar channel resistance scales as $\Delta P \propto 1 / H_{\text{eff}}^3$, narrowing from `3.0 mm` (`2.2 mm` open) to `2.5 mm` (`1.7 mm` open) increases resistance by **`2.17×`** (`ΔP = 8.0 Pa` against the `65%` fan's `9.3 Pa` stall limit), choking total airflow by **`-33%`** (`4.12 → 2.77 L/s`) and driving `T_chamber` up to **`27.03 °C`** (`+0.45 °C` warmer).
- **At `3.0 mm` (Marked `×` — Sharp Global Minimum):** Balances strong laminar heat transfer (`h_dry = 33.6 W/(m²·K)`) with healthy airflow (`4.12 L/s`, `ΔP = 6.5 Pa`), reaching the exact minimum **`T_chamber = 26.58 °C`** and **`83.9% RH`**, while keeping total core stack depth at **`77.0 mm`** (matching the `80 mm` fan frame).
- **Above `3.0 mm` (`3.5–6.0 mm` — Convection-Limited Regime):** Wider channels drop the convective heat-transfer coefficient (`h_dry` falls from `33.6` down to `17.4 W/(m²·K)` since $h \propto 1/D_h$), warming `T_supply` above the wet-bulb line (`24.26 → 27.34 °C`, `ε_wb` drops from `124.6% → 80.7%`), pushing `T_chamber` steadily up to **`28.47 °C`**, and expanding the core stack to `134 mm` (losing `57 mm` of produce storage length).

---

## 5. Coupled Trade-Off Comparison: `3.0 mm @ 65%` Fan vs. `2.5 mm @ 100%` Fan

Narrowing the gap to `2.5 mm` **can** produce slightly lower chamber temperatures (`~0.24–0.28 °C` cooler) **only if** the `8025 5V` fan is pushed to **`100%` speed (`5.00 V`)** to overcome the `16.9 Pa` channel pressure drop. The table below compares both coupled operating points side by side on the `10W / 9D` (`20`-plate, `5 mm` XPE lid) prototype:

| Performance / Design Metric | **`3.0 mm` Gap @ `65%` Fan (`×` Optimized)** | `2.5 mm` Gap @ `100%` Fan (Max-Cooling Mode) | Advantage of `3.0 mm @ 65%` |
| :--- | :---: | :---: | :--- |
| **Fan PWM Speed / Effective Voltage** | **`65%` (`3.25 V` eff.)** | `100%` (`5.00 V` full) | **`-1.75 V` (`-35%` lower voltage)** |
| **Fan Electrical Power (`P_fan`)** | **`0.39 W`** | `1.00 W` | **`-61.0%` less watt usage** (`2.56×` lower draw) |
| **Total Airflow / Pressure Drop** | `4.12 L/s` / `6.5 Pa` | `5.54 L/s` / `16.9 Pa` | `-62%` lower static resistance; quieter operation |
| **Chamber Temp — Sunny (`33 °C, 58% RH`)** | **`26.58 °C`** (`T_supply = 24.26 °C`) | `26.30 °C` (`T_supply = 24.44 °C`) | Only `+0.28 °C` difference (`ε_wb = 124.6%` vs `122.1%`) |
| **Chamber Temp — Worst-Case (`33 °C, 65% RH`)** | **`27.96 °C`** (`RH = 86.8%`) | `27.72 °C` (`RH = 88.0%`) | Only `+0.24 °C` difference |
| **Chamber RH — Sunny (`33 °C, 58% RH`)** | **`83.9% RH`** (`84.8%` on `10W/10D`) | `85.3% RH` | Both comfortably preserve banana hydration |
| **Cooling COP (`Q_cooling / P_fan`)** | **`18.1`** | `7.6` | **`2.38×` higher electrical cooling efficiency** |
| **`10,000 mAh` Battery Life (Fan Only)** | **`81.1 h`** (`3.4 days`) | `31.4 h` (`1.3 days`) | **`+49.7 h` (`2.58×` longer fan runtime)** |
| **`10,000 mAh` Battery Life (Fan + ESP32)** | **`42.6 h`** (`1.8 days`) | `23.3 h` (`1.0 day`) | **`+19.3 h` (`+83%` longer system runtime)** |
| **`1.5 L` Water Tank Runtime (`58% RH`)** | **`41.4 h`** (`36.2 mL/h`) | `30.9 h` (`48.6 mL/h`) | **`+10.5 h` (`-25.5%` lower water evaporation)** |
| **Open Wet Channel Gap (`H_eff`)** | **`2.2 mm`** | `1.7 mm` | Much lower risk of swollen wet cellulose bridging/clogging |
| **Core Stack Depth** | `77.0 mm` (exact fit to `80 mm` fan) | `67.5 mm` | Clean `80 mm` fan-to-core alignment |

### Conclusion of Coupled Trade-Off

**`3.0 mm` plate gap @ `65%` fan speed (`3.25 V`, `0.39 W`) is the overall optimized prototype configuration.** Pushing to `2.5 mm @ 100%` (`5.00 V`, `1.00 W`) buys only **`0.24–0.28 °C`** of extra cooling at a steep practical penalty: **`2.56×` higher fan power (`+156%` more energy)**, **`-19.3 h` shorter full-system battery life**, **`-10.5 h` shorter water runtime**, and a tight **`1.7 mm`** open wet gap that is prone to wet-cellulose swelling and airflow blockage in hand-built assembly. By contrast, **`3.0 mm @ 65%`** delivers sub-wet-bulb cooling (`T_supply = 24.26 °C`, `T_chamber = 26.58 °C`, `83.9% RH`), operates reliably at low voltage (`3.25 V`), maximizes energy efficiency (`COP = 18.1`), and aligns battery (`42.6 h`) and water (`41.4 h`) servicing on the same ~42-hour field cycle.

---

## 6. Study 4 — Optimal Working Air Split Ratio `r (%)` (`20%` to `75%`)

**Controlled Variables:** M-Cycle core locked at **`10W / 9D`** (`20 × 1.0 mm` Al plates), **`3.0 mm`** plate gap, and **`65%` PWM** fan speed (`3.25 V` eff., `0.39 W`).  
**Manipulated Variable:** Working (exhaust) air split ratio $r = \dot{V}_{\text{working}} / \dot{V}_{\text{total}}$ from **`20%`** to **`75%`** in `5%` increments (corresponding to Product : Working splits from `80:20` down to `25:75` / `1:3`).

### 6.1 Simulation Results Table (Working Air Split Sweep @ `10W / 9D`, `3.0 mm`, `65%` Fan, `5 mm` XPE Lid)

| Working Split `r` (%) | Product : Working Ratio | Total Flow `V_tot` (L/s) | Product Flow `V_prod` (L/s) | Working Flow `V_work` (L/s) | Pressure Drop `ΔP` (Pa) | M-Cycle Supply `T_supply` (°C) | Wet-Bulb Eff. `ε_wb` (%) | **Chamber Temp `T_chamber` (°C)** | Chamber RH (%) | Evap Rate (mL/h) | `1.5 L` Tank Runtime (h) |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| 20% | 80 : 20 (`4:1`) | 4.60 | 3.68 | 0.92 | 5.8 | 25.11 | 112.5 | 26.71 | 83.3 | 31.7 | 47.3 |
| 25% | 75 : 25 (`3:1`) | 4.46 | 3.34 | 1.11 | 6.0 | 24.77 | 117.3 | 26.56 | 84.1 | 34.0 | 44.1 |
| **30% (`×`)** | **70 : 30 (`~2.3:1`)** | **4.32** | **3.03** | **1.30** | **6.2** | **24.52** | **120.8** | **26.50** | **84.3** | **35.3** | **42.5** |
| 35% | 65 : 35 (`~1.9:1`) | 4.19 | 2.72 | 1.47 | 6.4 | 24.35 | 123.3 | 26.54 | 84.2 | 36.1 | 41.5 |
| 40% | 60 : 40 (`1.5:1`) | 4.07 | 2.44 | 1.63 | 6.5 | 24.21 | 125.3 | 26.62 | 83.7 | 36.2 | 41.4 |
| 45% | 55 : 45 (`~1.2:1`) | 3.94 | 2.17 | 1.78 | 6.7 | 24.10 | 126.9 | 26.76 | 83.0 | 36.1 | 41.6 |
| 50% | 50 : 50 (`1:1`) | 3.83 | 1.91 | 1.91 | 6.9 | 24.01 | 128.1 | 26.96 | 82.1 | 35.7 | 42.0 |
| 55% | 45 : 55 | 3.72 | 1.67 | 2.04 | 7.0 | 23.95 | 129.1 | 27.22 | 80.9 | 35.2 | 42.6 |
| 60% | 40 : 60 | 3.61 | 1.44 | 2.17 | 7.1 | 23.89 | 129.8 | 27.53 | 79.4 | 34.6 | 43.3 |
| 65% | 35 : 65 | 3.51 | 1.23 | 2.28 | 7.3 | 23.85 | 130.5 | 27.92 | 77.6 | 34.0 | 44.2 |
| 70% | 30 : 70 (`~1:2.3`) | 3.41 | 1.02 | 2.39 | 7.4 | 23.81 | 131.0 | 28.40 | 75.5 | 33.3 | 45.1 |
| 75% | 25 : 75 (`1:3`) | 3.31 | 0.83 | 2.48 | 7.5 | 23.78 | 131.4 | 28.99 | 72.9 | 32.6 | 46.0 |

### 6.2 Optimization Graph — Temperature vs. Working Air Split Ratio `r (%)`

![Study 4: Temperature vs. Working Air Split Ratio](figures/working_split_optimization.png)

### 6.3 Engineering Selection (`× Global Optimum = r = 30%`; Sweet Spot `30%–35%`)

- **Too Low Working Split (`r = 20%`):** Only `0.92 L/s` enters the wet evaporation channels, which saturates quickly and weakens evaporative pre-cooling (`T_supply` warms to `25.11 °C`, `ε_wb = 112.5%`), raising `T_chamber` to **`26.71 °C`**.
- **Global Optimum (`r = 30%` — Marked `×`; Flat Band `30–35%`):** Diverts `30%` (`1.30 L/s`) to the wet channels for strong sub-wet-bulb cooling (`T_supply = 24.52 °C`, `ε_wb = 120.8%`) while delivering **`70%` (`3.03 L/s`)** of chilled product air through the porous floor. This hits the lowest chamber temperature **`T_chamber = 26.50 °C`** (`26.42 °C` on the finalized `10W / 10D` core), peak chamber humidity **`84.3% RH`** (`84.8% RH` on `10W / 10D`), and **`42.5 h`** tank runtime.
- **Too High Working Split (`r = 50%–75%`, i.e., `1:1` to `1:3`):** Although supply temperature approaches dew-point (`24.01 → 23.78 °C`), dumping `50–75%` of the fan's airflow out the exhaust ports starves the produce chamber (`V_prod` drops from `3.03 L/s` down to `0.83 L/s` at `1:3`). Because $\Delta T_{\text{chamber}} \approx Q_{\text{load}} / (\dot{m}_{\text{prod}} c_p)$, chamber temperature climbs sharply from `26.96 °C` (`1:1`) to **`28.99 °C`** (`1:3`) and RH drops to `72.9%`. This matches established M-Cycle literature (`r ≈ 0.30–0.35`).

---

## 7. Study 5 — Evaporative Water Demand, Humidity-Triggered Pump `ON / OFF` Logic & 24-Hour Reservoir Sizing

**Controlled Hardware:** Finalized **`10W / 10D`** AutoCAD core (`21 × 1.0 mm` Al plates, `20` wet `300 gsm` cellulose sheets of `240 × 200 × 0.4 mm` = **`0.96 m²` wetted area**), **`3.0 mm`** plate gap (`2.2 mm` open wet gap), **`r = 30%`** working split, **`20 × 2.0 mm`** boiled 100% unbleached cotton threads (`2` per wet channel at `60 mm` & `180 mm`), fed via a sealed `Ø 5.5 × 13 cm` bottle plenum → `10 × 4 mm` Tees → `20` level needles by a **`5V/6V` water pump operated strictly in `ON / OFF` switching mode**.

**Why Humidity-Triggered `ON / OFF` Switching (Instead of Continuous Dripping-Rate Control):**
- **Hardware constraint:** Continuously modulating pump dripping speed requires a dedicated pump speed/flow driver board not included in the prototype build.
- **Thermal & Electrical Protection (FKE Safety Rule):** Running the mini DC water pump continuously causes rapid motor/ESP32 overheating and burn-out risk. Strict intermittent **`ON / OFF`** switching (short wetting burst followed by mandatory **`OFF`** cooldown) protects both the pump and ESP32.
- **Sensorless Trigger (`RH` Proxy):** Because no water-level or pad-wetness sensor is installed, measured **Relative Humidity (`RH`)** is used to decide when to switch the pump **`ON`** (low `RH` → rapid evaporation drying out the pads) vs. keep it **`OFF`** (high `RH` → slow evaporation, preventing motor overheating and water leakage).
- **Daily Water Budget Rule (`1.20×` Evaporation Reference):** Water evaporates in the `10` wet channels at $\dot{m}_{\text{evap}} = \dot{m}_{\text{working}} (w_{\text{exhaust}} - w_{\text{in}})$. Computing `1.20×` evaporation across Malaysian weather conditions establishes the minimum **24-hour reservoir size (`1.5 L`)** and quantifies how strongly **`RH`** drives pump **`ON`** frequency.

### 7.1 Daily Evaporative Water Demand vs. Humidity & Temperature (`65%` Optimal Fan, `V_work = 1.34 L/s`)

| Ambient RH (%) | `25 °C` Night — `1.20×` Evap (mL/h) | `30 °C` Morning/Eve — `1.20×` Evap (mL/h) | `33 °C` Sunny — `1.20×` Evap (mL/h) | **`35 °C` Hot-Dry — `1.20×` Evap (mL/h)** | 24 h Volume @ `33 °C` (L) | Humidity-Triggered Pump `ON / OFF` Action |
| :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| 40% | 53.7 | 61.6 | 66.0 | 68.8 | 1.58 L | Frequent short **`ON`** bursts (with cooldown `OFF`) |
| **50% (`×` Peak)** | 43.9 | 49.9 | 53.3 | **55.4** | 1.28 L | Regular short **`ON`** bursts (peak hot-dry demand) |
| **58% (`×` Sunny)** | — | — | **43.7** | — | **1.05 L** | Moderate intermittent **`ON / OFF`** cycling |
| 60% | 34.4 | 38.9 | 41.3 | 42.9 | 0.99 L | Moderate intermittent **`ON / OFF`** cycling |
| 70% | 25.3 | 28.4 | 30.1 | 31.2 | 0.72 L | Infrequent short **`ON`** bursts (long `OFF` cooldown) |
| 80% | 16.5 | 18.4 | 19.4 | 20.1 | 0.47 L | Mostly **`OFF`** (slow drying) |
| **88% (`×` Night)** | **9.7** *(at `25 °C`)* | — | — | — | *0.23 L (`25 °C`)* | **Hold `OFF`** (zero overheating, zero night leak) |
| 90% | 8.0 | 8.9 | 9.4 | 9.7 | 0.23 L | **Hold `OFF`** |

### 7.2 Effect of Fan Speed on Evaporative Water Demand & 24-Hour Water Tank Sizing

| Weather Scenario (`10W / 10D`, `r = 30%`) | `55%` Fan (`0.27 W`) — `1.20×` Evap | **`65%` Fan (`0.39 W`) — `1.20×` Evap** | `100%` Fan (`1.00 W`) — `1.20×` Evap | 24 h Tank Needed (`65%` Fan) |
| :--- | :---: | :---: | :---: | :---: |
| Cool Night (`25 °C, 88% RH`) | `7.3 mL/h` | **`9.7 mL/h`** | `17.3 mL/h` | `0.23 L` |
| Warm Humid (`33 °C, 65% RH`) | `26.8 mL/h` | **`35.6 mL/h`** | `65.2 mL/h` | `0.86 L` |
| Normal Sunny (`33 °C, 58% RH`) | `32.9 mL/h` | **`43.7 mL/h`** | `79.4 mL/h` | `1.05 L` |
| Hot-Dry Peak (`35 °C, 50% RH`) | `41.6 mL/h` | **`55.4 mL/h`** | `100.9 mL/h` | **`1.33 L`** (`+0.15 L` heel → **`1.5 L` min**) |

### 7.3 Optimization Graph — Evaporative Water Demand vs. Humidity & Temperature

![Study 5: Evaporative Water Demand vs. Ambient Humidity & Temperature](figures/water_drip_optimization.png)

### 7.4 Engineering Takeaways (Why Humidity Controls Pump `ON / OFF` & Why `1.5 L` Tank Is Locked)

1. **Humidity (`RH`) Is the #1 Driver of Water Demand (`~7×` Swing):** Dropping humidity from `90%` to `40%` multiplies evaporation nearly **`7×`** (`9.4 → 66.0 mL/h` at `33 °C`). This confirms that **Relative Humidity (`RH`) alone is a reliable trigger** for deciding when the pump needs to switch **`ON`** vs. stay **`OFF`**—even without a dedicated water-level or pad-wetness sensor!
2. **Temperature Effect Is Moderate (`+23%` from `25 °C → 35 °C` at `50% RH`):** Warmer air increases saturation vapor capacity, raising peak hot-dry demand to `55.4 mL/h` (`1.33 L/day` + `0.15 L` heel → **`1.5 L` external reservoir minimum**).
3. **Fan Speed Scales Evaporation Almost Linearly (`1.82×` from `65% → 100%`):** Controlling fan speed at its optimal **`55–65%` PWM** cuts daily water consumption by **`-45%`** compared to running at `100%`.
4. **Safe `ON / OFF` Duty Cycling Prevents Burnout & Overnight Flooding:** Keeping the pump **`OFF`** during high-humidity nighttime periods (`RH ≥ 80%`) and enforcing short **`ON`** bursts with mandatory **`OFF`** cooldowns during dry afternoons protects the mini DC pump and ESP32 from overheating while stretching a **`1.5 L`** bottle cleanly across a full `24–48 h` Malaysian cycle.

---

## 8. Final Locked Prototype Design Summary (`10W / 10D` AutoCAD Build)

| Optimized Design Variable | Final Selected Value (`×`) | Key Performance Result (`33 °C, 58% RH, 7.5 kg Full Load`) |
| :--- | :---: | :--- |
| **M-Cycle Channels (`W/D`)** | **`10W / 10D`** (`21 × 1.0 mm` Al plates, `20` `300 gsm` cellulose sheets) | `81.0 mm` stack depth (matches `80 mm` fan within `1 mm`), `315 mm` cooling space; outer `D` faces partition, outer `W` faces insulated outer wall |
| **Nominal Plate Gap** | **`3.0 mm`** (`2.2 mm` open wet channel gap) | Sharp thermal minimum at `65%` fan (`ΔP = 6.0 Pa`); safe against cellulose swelling |
| **Fan Speed / Voltage (`1 × 8025 5V`)** | **`65%` PWM (`3.25 V` eff., `0.39 W`)** *(ML Eco-Trim `55–65%`)* | **`-61%` fan energy vs. `5.0 V`**, `COP = 18.5` |
| **Working Air Split Ratio (`r`)** | **`30%` working / `70%` product** *(sweet spot `30–35%`)* | Global thermal minimum; delivers `3.13 L/s` product air (`V_tot = 4.47 L/s`) |
| **Enclosure Insulation** | **`33 mm` composite walls/floor + `5 mm` XPE Al-foil lid** | Total enclosure conductance **`UA = 0.839 W/K`** (`U_lid = 2.30 W/(m²·K)`) |
| **Water Delivery & Pump Control** | **`5V/6V` Pump (Humidity-Triggered `ON / OFF` Switching) + `1.5 L` Reservoir + `Ø 5.5 × 13 cm` Bottle Plenum + `10` Tees + `20` Needles/Threads** | No continuous drip-rate driver board needed; **`RH`** triggers short **`ON`** bursts & holds **`OFF`** at high humidity to prevent pump/ESP32 overheating and night leaking |
| **Steady-State Chamber Conditions** | **`26.42 °C`** / **`84.8% RH`** (`T_supply = 24.48 °C`) | `-6.58 °C` below ambient, `ε_wb = 121.4%` *(Worst-case `65% RH`: `27.79 °C`, `87.6% RH`)* |
| **Field Endurance (`10,000 mAh` + `1.5 L`)** | **`42.6 h` system battery** (`81.1 h` fan-only) / **`24–48 h` water** | Synchronized off-grid field cycle |

> **Next Document:** See [ml_digital_twin.md](ml_digital_twin.md) for the updated **Fan Speed ML & Humidity-Triggered Pump `ON / OFF` Digital Twin** creation workflow and ESP32 deployment guide.
