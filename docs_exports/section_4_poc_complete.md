# 4.0 PROOF OF CONCEPT ACTIVITIES (Verified Against GitHub Repo `tifflyn/AgroCool` @ `35049a2`)

> **Verification Status:** All physics, CAD mesh, ML, and firmware metrics below have been verified directly by executing the codebase (`physics/mcycle_solver.py`, `ml/train_model.py`, `ml/train_controller.py`, `ml/export_to_esp32.py`, `cad/prototype_cad_meshes.json`, and `firmware/ml_export/model_weights.h`). Unmeasured physical bench and empirical banana trial cells retain explicit `[AWAITING PHYSICAL TEST DATA]` placeholders.

Proof of Concept (POC) activities were structured into two complementary tracks: **Part A (Section 4.1)** validates the physical thermal design through coupled M-Cycle heat-and-mass-transfer simulation, parametric optimization, AutoCAD-to-web 3D Digital Twin modeling (both Streamlit and standalone Cloudflare Pages/Web Bluetooth interfaces), and component-level bench verification; **Part B (Section 4.2)** validates the camera-free Edge-AI shelf-life pipeline, variable Fan PWM with active ethylene gas-purge override, humidity-triggered binary water pump ON/OFF control, customizable 2.4-inch SPI TFT color display, and side-by-side empirical banana preservation trials.

---

## 4.1 SIMULATION-GUIDED DESIGN, PARAMETRIC OPTIMIZATION & 3D DIGITAL TWIN

### 4.1.1 Coupled M-Cycle Physics Solver & Parametric Optimization Studies

Prior to purchasing materials and fabricating the physical core, a 1-D finite-difference counterflow heat-and-mass-transfer M-Cycle solver (`physics/mcycle_solver.py`, 36 axial nodes) was developed to model laminar Darcy–Weisbach parallel-plate channel pressure drop, Shah–London developing Nusselt convection, Chilton–Colburn latent evaporation ($\text{Le} = 0.865$), multi-layer enclosure heat gain (`33 mm` composite walls/floor: `5 mm` XPE Al-foil + `25 mm` coconut coir + `3 mm` coroplast, plus `3 mm` HDPE + `5 mm` XPE Al-foil lid; total enclosure thermal conductance `UA = 0.839 W/K`, `U_lid = 2.30 W/(m²·K)`), and climacteric banana respiration heat (`0.11 W/kg` at `20 °C`, $Q_{10} = 2.1$).

Five parametric studies were executed under Malaysian sunny afternoon conditions (`33.0 °C`, `58.0% RH`, `T_wb = 25.98 °C`, `T_dp = 23.64 °C`, `7.5 kg` full load) to lock optimal prototype dimensions prior to AutoCAD drafting, as summarized in **Table 4.1** and **Figures 4.1(a)–(e)**.

| Optimization Study | Variable Swept | Selected Optimum | Verified Simulated Result & Engineering Justification |
| :--- | :--- | :--- | :--- |
| **Study 1: Channel Count** | $W = 6$ to $14$ wet channels (`65%` fan) | **`10W / 10D`** (`21 × 1.0 mm` Al plates, `240 × 200 mm`) | Diminishing thermal return past $W = 10$; finalized `10W / 10D` (`19` shared heat-exchange walls, `20` wet `300 gsm` cellulose faces, `0.96 m²` wetted area) has `81.0 mm` stack depth matching the `80 mm` fan frame cleanly while preserving `315 mm` produce length. |
| **Study 2: Fan Speed & Power** | `40%` to `100%` PWM (`1 × 8025 5V` axial fan, $P_{\text{fan}} = P_{\text{rated}}(\text{Duty})^{2.2}$) | **`65%` PWM** (`3.25 V` eff., `0.39 W`) | Within `0.03 °C` of `70%` PWM while cutting fan power by **`-61%`** vs. `100%` (`1.00 W`), achieving **`COP = 18.5`** (`10W/10D`), `81.1 h` fan-only and `42.6 h` full-system battery runtime (`10,000 mAh` power bank @ `85%` DC-DC efficiency). |
| **Study 3: Plate Gap** | `2.5 mm` to `6.0 mm` nominal spacing | **`3.0 mm` gap** (`2.2 mm` open wet gap) | Sharp global thermal minimum at `65%` fan (`ΔP = 6.0 Pa` on `10W/10D`). Narrower `2.5 mm` (`1.7 mm` open wet gap) chokes airflow (`+0.45 °C` @ `65%` fan) and risks wet-cellulose bridging; wider gaps reduce convective heat transfer ($h \propto 1/D_h$). |
| **Study 4: Working Air Split** | $r = 20\%$ to $75\%$ working air | **`r = 30%` working / `70%` product** | Global chamber minimum **`T_chamber = 26.42 °C`** (`ΔT = -6.58 °C` vs. ambient, `T_supply = 24.48 °C`, `ε_wb = 121.4%`, `84.8% RH`, `V_tot = 4.47 L/s`, `V_prod = 3.13 L/s`). Worst-case `33 °C, 65% RH`: `27.79 °C` (`ΔT = -5.21 °C`, `87.6% RH`, `COP = 15.9`); hot-dry peak `35 °C, 50% RH`: `26.50 °C` (`ΔT = -8.50 °C`, `81.3% RH`, `COP = 22.7`). |
| **Study 5: Evaporative Water Demand** | `40%–90% RH`, `25–35 °C`, `55–100%` fan | **`1.5 L` external reservoir + RH `ON/OFF` trigger** | `1.20×` evaporation swings **`~7×`** across `90% → 40% RH` (`9.4` to `66.0 mL/h` at `33 °C`; `43.6 mL/h` sunny, `55.4 mL/h` hot-dry peak = `1.33 L/day` + `0.15 L` heel → `1.5 L` min), proving `RH` is a reliable sensorless pump trigger. |

*Table 4.1: Summary of Parametric Optimization Simulation Results (`physics/mcycle_solver.py`, `5 mm` XPE Foil Lid, `33.0 °C`, `58.0% RH`, `7.5 kg` Full Load).*

- **Figure 4.1(a):** `docs_exports/poc_figures/Figure_4.1a_channel_count_optimization.png` — Study 1: Channel Count Parametric Optimization ($W = 6$ to $14$)
- **Figure 4.1(b):** `docs_exports/poc_figures/Figure_4.1b_fan_speed_pwm_power.png` — Study 2: Fan Speed PWM & Power Trade-Off Optimization (`40%` to `100%` PWM)
- **Figure 4.1(c):** `docs_exports/poc_figures/Figure_4.1c_plate_gap_optimization.png` — Study 3: Plate Spacing Gap Parametric Optimization (`2.5 mm` to `6.0 mm`)
- **Figure 4.1(d):** `docs_exports/poc_figures/Figure_4.1d_working_split_optimization.png` — Study 4: Working Air Split Ratio Optimization ($r = 20\%$ to $75\%$)
- **Figure 4.1(e):** `docs_exports/poc_figures/Figure_4.1e_evaporative_water_demand.png` — Study 5: Evaporative Water Demand vs. Ambient Relative Humidity, Temperature, and Fan Speed

---

### 4.1.2 Interactive AutoCAD-to-Web 3D Digital Twin & Dual Web Interfaces

To provide a demonstrable digital solution alongside the physical crate, the team's finalized AutoCAD 3D assemblies (`cad/complete box.stl`, `3.54 MB`, `74,328` faces, and `cad/fan_assembly_complete_box_3.stl`, `207 KB`, `4,242` faces — `78,570` combined source faces) were segmented into **six aligned 3D sub-assemblies** and compressed into a **`259 KB` (`264,819` bytes, `38,996` faces, `19,016` vertices)** interactive Three.js web model (`cad/prototype_cad_meshes.json` and `web_app/assets/prototype_cad_meshes.json`):

1. **Outer Shell (`shell`):** `1,410` faces (`706` vertices)
2. **Porous Under-Plate (`porous_floor`):** `22,828` faces (`10,960` vertices)
3. **10W / 10D M-Cycle Core (`mcycle_core`):** `1,352` faces (`638` vertices)
4. **8025 Fan Hood (`fan_hood`):** `1,544` faces (`748` vertices)
5. **20 Top Drip Ports (`drip_ports`):** `7,620` faces (`3,850` vertices)
6. **External Pipe & Manifold Assembly (`pipe_manifold`):** `4,242` faces (`2,114` vertices)

This compressed 3D Digital Twin is deployed across **two synchronized web interfaces** backed by live read-only Supabase Postgres RLS telemetry (`supabase/schema.sql`):
- **Streamlit Engineering & Farmer Dashboard (`dashboard.py` + `ui/vault_3d.py`, live at `https://agrocool-ver1.streamlit.app/`):** Provides (1) a **Farmer Bento Grid** view displaying clean internal-only crate temperature, humidity, and Freshness Grade A–D status, and (2) a **Management Engineering** view enabling live Prototype (`470 × 330 × 300 mm`) and Commercial (`480 L`, `1,200 × 800 × 680 mm`) thermal sizing, exploded 3D inspection, real-time heat-balance verification, and ROI analysis (**Figure 4.2**).
- **Standalone Responsive HTML/JS Web App (`web_app/index.html`, `web_app/app.js`, `web_app/physics.js`, `web_app/vault3d.html`, deployed on Cloudflare Pages at `https://agrocool-biovault.pages.dev`):** A 1:1 mobile-ready browser controller featuring `3`-second live Supabase polling and **Web Bluetooth (BLE Nordic UART Service)** relay hooks with deadband filtering (`ΔT ≥ 0.3 °C`, `ΔRH ≥ 2.0%`, `ΔGas ≥ 10 ppm`, `300 s` heartbeat, `2.5 s` minimum cooldown) for direct phone-to-crate connectivity when Wi-Fi is unavailable.

- **Figure 4.2:** `[PROVIDE SCREENSHOTS]` Deployed Web Digital Twin — (a) Management 3D AutoCAD Digital Twin & Heat Balance View (`dashboard.py` / `web_app/`), (b) Farmer Bento Grid View

---

### 4.1.3 Hardware Bench-Level Proof of Concept Tests

Prior to multi-day produce trials, four subsystem bench tests verify material bonding (`docs/M-Cycle/M-core_test.md` confirms a `0.05–0.13 mm` V-Tech contact adhesive film adds only `+0.01–0.02 °C` conduction penalty while preventing `+0.69–1.31 °C` air-gap delamination losses), hydraulic distribution uniformity, anti-siphon shutoff, and empty-box thermal pull-down (**Table 4.2** and **Figure 4.3**).

| Bench Test | Test Procedure & Hardware Used | Pass Criterion | Measured Result |
| :--- | :--- | :--- | :--- |
| **1. Capillary Climb Wicking Test** | Stand sanded V-Tech glued `300 gsm` watercolor plate vs. sanded unglued control strip `10 mm` deep in colored water; record climb at `5 min` and `15 min`. | Glued climb `≥ 80%` of unglued control; uniform wetting | `5 min`: `[AWAITING PHYSICAL TEST DATA]`<br>`15 min`: `25 mm` *(record control mm & % ratio)* |
| **2. Evaporative Heat Conduction Test** | Saturate sanded glued plate vs. unglued wet control; blow `8025` fan across wet face for `2–3 min` and measure insulated bare Al back face using prototype AHT20 sensor. | `3–5 °C` drop below ambient; within `±0.5 °C` of unglued control | `ΔT` Glued plate: `1 °C` *(0 °C diff vs. unglued control = `1 °C`; thin adhesive verified non-insulating)* |
| **3. 1-to-20 Drip Manifold & Anti-Siphon Test** | Prime `Ø 5.5 × 13 cm` bottle plenum → `10` Tees → `20` level needles from slanted `1.5 L` tank (vent open) for `15–25 s`, then turn pump `OFF` and inspect motor temperature & shutoff. | `20/20` needles drip evenly; clean shutoff; zero leaks or motor overheat | `[AWAITING PHYSICAL TEST DATA — __/20 needles & shutoff s]` |
| **4. Empty-Box Thermal Pull-Down Test** | Pre-mist `20` pads, seal `5 mm` XPE lid, run `8025` fan at `65%` PWM for `2 h`; log ambient vs. internal Temp/RH every `5–15 min` and tune chamber relief vent damper. | Steady cooling drop below ambient; stable `80–90% RH` | `[AWAITING PHYSICAL TEST DATA — T_amb, T_in, ΔT & RH%]` |

*Table 4.2: Hardware Bench-Level Verification Protocol and Measured Results.*

- **Figure 4.3:** `[AWAITING PHYSICAL BENCH TEST PHOTOS]` Hardware Bench Test Verification — (a) Colored-Water Capillary Climb Test, (b) AHT20 Cold Back-Face Conduction Setup, (c) 20-Needle Drip Uniformity Check

---

## 4.2 EDGE-AI SHELF-LIFE PIPELINE, HARDWARE CONTROL & EMPIRICAL BANANA TRIAL

### 4.2.1 Camera-Free Edge-AI Fruit Grade Determination Pipeline

To predict banana freshness inside a dark, packed crate without cameras or cloud latency, the ESP32 Dev Module fuses four chamber signals in `firmware/ml_export/agrocool_ml_module.h`: internal temperature and humidity from an **AHT20** sensor (I²C `3.3 V`, `GPIO 21` SDA / `GPIO 22` SCL), headspace spoilage/ethylene VOC gas from an **MQ-135** sensor (Analog ADC, `GPIO 34` via `5 V → 1 kΩ + 2 kΩ` voltage divider), and cumulative thermal exposure persisted every `15 minutes` in on-chip Internal NVS flash (`Preferences.h`, namespace `agrocool_ml`):

$$\text{Thermal\_Hours}(t) = \sum_{i=1}^{N} T_i \cdot \Delta t_i \quad [\text{°C}\cdot\text{h}]$$

A lightweight 5-parameter raw-space unscaled Ridge Regression model (trained via `StandardScaler + Ridge(α = 1.0)` in `ml/train_model.py` and paired with $Q_{10} = 2.1$ Arrhenius decay scaling) executes in **`< 0.1 ms` offline** (`< 1 KB` footprint):

$$\widehat{\text{Remaining\_Hours}} = \max\!\Big(0,\; 110.448645 - 3.170107\,\text{Temp} + 0.633933\,\text{RH} - 0.016773\,\text{Gas} - 0.034138\,\text{Thermal\_Hours}\Big)$$

Predicted remaining shelf life is mapped into four freshness grades: **Grade A (`≥ 48 h`, Fresh — Green)**, **Grade B (`24–47.9 h`, Sell Soon — Yellow)**, **Grade C (`8–23.9 h`, Urgent — Orange)**, and **Grade D (`< 8 h`, Spoiling — Red)**.

Prior to real banana data collection, the pipeline was verified on two benchmarks using leakage-free `GroupShuffleSplit` by `BatchID`:
1. **30-Batch Physics-Synthetic Baseline (`ml/train_model.py`):** `n = 2,680` hourly rows across `30` batches → **`R² = 0.9500`, `MAE = 5.17 h`** (clamped `≥ 0 h`).
2. **Exported ESP32 Baseline (`agrocool-ml-v1.1-gas-purge`, `data/sample_trial.json`):** `n = 41` rows across `6` batches → **`R² = 0.9763`, `MAE = 2.55 h` (`2.5471 h`)**, verified by an embedded on-boot **5-vector Python ↔ C++ parity self-test** (`AgroCoolML::runMlSelfTest()`, `±0.05 h` tolerance, `5/5` passing).

Because the chemical KMnO₄ scrubber was eliminated in favor of active gas-triggered airflow purging, the centrally mounted MQ-135 measures unmasked headspace ethylene directly without chemical masking bias, standardized on a single local cultivar (*Pisang Berangan*), as shown in **Figures 4.4(a)–(b)**.

- **Figure 4.4(a):** `docs_exports/poc_figures/Figure_4.4a_grade_pipeline_architecture.png` — Camera-Free Edge-AI Freshness Grading Pipeline Architecture
- **Figure 4.4(b):** `docs_exports/poc_figures/Figure_4.4b_shelf_life_trajectory_v1.1.png` — Verified ESP32 Shelf-Life Trajectory & Grade A–D Classification (`v1.1-gas-purge`, Active Gas-Purge M-Cycle vs. Ambient Control)

---

### 4.2.2 Fan Speed PWM, Active Gas-Purge Override, Humidity-Triggered Pump ON/OFF Switching & 2.4-Inch TFT Display

Actuator control is cleanly separated between the **active ESP32 edge firmware (`firmware/ml_export/model_weights.h` & `agrocool_ml_module.h`)** and **dashboard-only physics simulation helpers (`ml/controller_weights.json`)**:

1. **ESP32 Variable Fan Speed Ridge Controller (`ml/train_controller.py` → `model_weights.h`):**
   - Trained across `n = 300` tropical operating points (`20–38 °C`, `45–95% RH`, `100–750 ppm` gas; **`R² = 0.9619`, `MAE = 3.30%`**), outputting an integer `0–100%` PWM command offline:
     $$\text{fan\_duty\_pct} = \text{round}\!\Big(\text{clamp}\big(-39.0758 + 3.0138\,T + 0.1527\,\text{RH} + 0.0448\,\text{Gas},\; 0,\; 100\big)\Big)$$
   - *(Note: The Streamlit dashboard also retains a legacy Degree-2 Polynomial Ridge Eco-Fan trim `55–65% PWM` [`R² = 0.9998`, `MAE = 0.02%`, `n = 270`] and Degree-2 Auto-Drip dosing estimator [`R² = 0.9979`, `MAE = 0.64 mL/h`, `n = 594`] strictly for desktop simulation visualization—neither is exported to the ESP32 pump driver.)*

2. **Active Ethylene Gas-Purge Hysteresis Override (Replaces KMnO₄ Scrubber):**
   - When MQ-135 headspace gas reaches **`≥ 250.0 ppm`** (`GAS_PURGE_ON_PPM`), the ESP32 overrides fan PWM to **`≥ 85%` (up to `100%`)** (`GAS_PURGE_MIN_FAN_PCT = 85`) to actively flush ethylene out of the chamber until gas drops to **`≤ 180.0 ppm`** (`GAS_PURGE_OFF_PPM`, `70 ppm` anti-chatter hysteresis deadband), then returns smoothly to the Ridge cooling PWM curve.

3. **Binary Water Pump ON/OFF Hysteresis Switching (Zero `mL/min` Calibration Required):**
   - Because continuous pump speed modulation requires an external driver board and continuous mini DC pump operation risks motor/ESP32 overheating, `AgroCoolML::computePumpOn()` enforces strict priority-ordered binary `ON / OFF` rules:
     1. **Fail-safe OFF:** Invalid / `NaN` / out-of-range sensor reading → `OFF` (`false`).
     2. **Hard Mold-Prevention Cutoff:** `RH ≥ 92.0%` (`PUMP_OFF_MAX_RH_PCT`) → force `OFF`.
     3. **Pad-Drying Trigger:** `RH ≤ 78.0%` (`PUMP_DRY_ON_RH_PCT`) → `ON`.
     4. **Warm-Chamber Cooling Trigger:** `T ≥ 25.5 °C` (`PUMP_ON_TEMP_C`) **and** `RH ≤ 88.0%` (`PUMP_ON_MAX_RH_PCT`) → `ON`.
     5. **Cooled Cutoff:** `T ≤ 24.0 °C` (`PUMP_OFF_TEMP_C`, `1.5 °C` hysteresis deadband) → `OFF`.
     6. **Hysteresis Hold:** Retain `prev_pump_on` inside the deadband to eliminate relay/MOSFET chattering.

4. **Hardware Power, 2.4-Inch SPI TFT Display & Non-Blocking Telemetry:**
   - Power is supported by a `6 V 5 W` solar panel battery charger with dedicated `1S` (ESP32) and `4S` (fan & water pump) battery storage. Discrete LEDs were replaced by a customizable **2.4-inch SPI TFT color display (`240 × 320`)** showing **10 live parameters**: (1) Freshness Grade A–D (color-coded Green → Red), (2) Remaining Shelf Life (`h`), (3) Internal Temperature (`°C`), (4) Internal Humidity (`% RH`), (5) Headspace Gas (`ppm`), (6) Fan Speed (`% PWM`), (7) Water Pump Status (`ON/OFF`), (8) ESP32 Battery Level (`1S`, `%`), (9) Fan & Water Pump Battery Level (`4S`, `%`), and (10) Solar Battery Level (`%`) with live Charging Status (`CHG` when charging / `OFF` when not charging)—all battery storage readouts formatted as percentages (`%`) for quick farm-gate readability.
   - Non-blocking Wi-Fi/hotspot telemetry (`firmware/ml_export/agrocool_supabase_client.h`) posts authenticated JSON readings (`x-device-token`, `4,000 ms` HTTP timeout, `15,000 ms` reconnect cooldown) to `POST /functions/v1/ingest-reading` (`supabase/functions/ingest-reading/index.ts`) every `5 minutes` in field trials without ever stalling offline ML inference (**Figures 4.5** and **4.6**).

- **Figure 4.5:** `docs_exports/poc_figures/Figure_4.5_ml_digital_twin_workflow_v1.1.png` — End-to-End ML Digital Twin Training, Parity Verification, and ESP32 Deployment Workflow
- **Figure 4.6:** `[AWAITING ESP32 CIRCUIT SCREENSHOT & 2.4-INCH TFT PHOTO]` ESP32 Hardware Circuit Simulation & Live 2.4-Inch SPI TFT Color Display Showing 10 Parameters

---

### 4.2.3 Empirical Side-by-Side Banana Freshness Trial & Real-Data ML Calibration (25–30 December 2026)

To validate real-world biological preservation and calibrate the baseline weights to physical hardware, a single hand of green *Pisang Berangan* is split evenly between the operating AgroCool Bio-Vault and an uncooled ambient control across two rain-proof scenarios: **Scenario 1 (Indoor Storage)** — `4–5` days continuous in a non-AC room with cracked ventilation, and **Scenario 2 (Hot Shaded Transit)** — `11:00 am – 4:00 pm` in a covered corridor/balcony or shaded car at `32–36 °C`. Five-minute ESP32 Supabase logs are paired with daily morning weight, peel ripeness stage (`1` = All Green to `7` = Overripe), and water consumption records (**Table 4.3**).

Once the empirical CSV is exported from Supabase, one command (`python ml/export_to_esp32.py --source supabase` or `--data data/pisang_berangan_trial.csv`) retrains the `GroupShuffleSplit` Ridge model, updates `firmware/ml_export/model_weights.h`, and re-verifies all 5 parity test vectors (**Figures 4.7** and **4.8**).

| Trial Stage | Ambient T / RH | AgroCool T / RH (ΔT) | AgroCool Weight & Stage | Control Weight & Stage | Water (mL) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Day 0 (Start)** | `[AWAITING PHYSICAL TEST DATA]` | `[AWAITING PHYSICAL TEST DATA]` | `[AWAITING PHYSICAL TEST DATA]` | `[AWAITING PHYSICAL TEST DATA]` | `0` (Primed) |
| **Day 1 (24 h)** | `[AWAITING PHYSICAL TEST DATA]` | `[AWAITING PHYSICAL TEST DATA]` | `[AWAITING PHYSICAL TEST DATA]` | `[AWAITING PHYSICAL TEST DATA]` | `[AWAITING PHYSICAL TEST DATA]` |
| **Day 2 (48 h)** | `[AWAITING PHYSICAL TEST DATA]` | `[AWAITING PHYSICAL TEST DATA]` | `[AWAITING PHYSICAL TEST DATA]` | `[AWAITING PHYSICAL TEST DATA]` | `[AWAITING PHYSICAL TEST DATA]` |
| **Day 3 (72 h)** | `[AWAITING PHYSICAL TEST DATA]` | `[AWAITING PHYSICAL TEST DATA]` | `[AWAITING PHYSICAL TEST DATA]` | `[AWAITING PHYSICAL TEST DATA]` | `[AWAITING PHYSICAL TEST DATA]` |
| **Day 4 (96 h)** | `[AWAITING PHYSICAL TEST DATA]` | `[AWAITING PHYSICAL TEST DATA]` | `[AWAITING PHYSICAL TEST DATA]` | `[AWAITING PHYSICAL TEST DATA]` | `[AWAITING PHYSICAL TEST DATA]` |
| **Hot Peak (11am–4pm)** | `[AWAITING PHYSICAL TEST DATA]` | `[AWAITING PHYSICAL TEST DATA]` | `[AWAITING PHYSICAL TEST DATA]` | `[AWAITING PHYSICAL TEST DATA]` | `[AWAITING PHYSICAL TEST DATA]` |

*Table 4.3: Empirical Side-by-Side Banana Preservation Trial Results — AgroCool Bio-Vault vs. Uncooled Control (To Be Completed After 25–30 Dec 2026 Testing).*

- **Figure 4.7:** `[AWAITING DAY 0 / DAY 2 / DAY 4 BANANA PHOTOS]` Side-by-Side *Pisang Berangan* Progression Photos (Day 0, Day 2, Day 4) — AgroCool Bio-Vault vs. Uncooled Control Crate
- **Figure 4.8 (Pre-Trial Baseline Ready):** `docs_exports/poc_figures/Figure_4.8_baseline_ml_validation_and_parity.png` — Pre-Trial Edge-AI Ridge Validation (`R² = 0.9763, MAE = 2.55 h`) & 5-Vector Python ↔ C++ Parity Verification *(replace with logged 5-minute sensor curves & real-calibrated ML plot after 25–30 Dec trial)*.
