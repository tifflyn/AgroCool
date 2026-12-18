# AgroCool Bio-Vault — ML Digital Twin Creation Guide

**Team:** NOT A FRIDGE (`GSC26-055`)  
**Related Docs:** [Prototype Parametric Optimization Report](prototype_optimization_report.md) · [Fruit Grade Determination Guide](determin_grade.md) · `prototype_creation.md` *(upcoming)*  
**Core Code:** [`physics/mcycle_solver.py`](../physics/mcycle_solver.py) · [`ml/train_controller.py`](../ml/train_controller.py) · [`ml/controller_weights.json`](../ml/controller_weights.json) · [`dashboard.py`](../dashboard.py) · [`ui/vault_3d.py`](../ui/vault_3d.py)

---

## 1. What Is an ML Digital Twin? (In Plain Terms)

A **Digital Twin** is a **live, physics-accurate virtual copy** of your physical AgroCool Bio-Vault crate running inside a computer or web app. Adding **Machine Learning (ML)** turns that virtual copy into a **smart autopilot brain**:

- **Without ML (Dumb Manual Box):** You set one fixed valve drip speed (for example, `55 mL/h` for a hot `35 °C` afternoon). When cool, humid Malaysian night arrives (`25 °C, 88% RH`), evaporation drops `6×` slower — so the box **wastes water and leaks out the bottom** all night.
- **With Our ML Digital Twin:** As soon as ambient temperature or humidity changes, the trained ML brain instantly calculates the exact **5 V peristaltic pump pulse** (`mL/h`, `drops/min`, `s ON / 5 min`) and **optional Eco-Fan speed (`55–65%` PWM)** needed to keep bananas cool while preventing **both** afternoon dry-out and night-time leaking — and runs **100% offline** on a low-cost **ESP32** microcontroller!

![How the AgroCool Bio-Vault ML Digital Twin Works — 5 Simple Steps](figures/ml_digital_twin_pipeline.png)

---

## 2. End-to-End Architecture Diagram

```mermaid
flowchart LR
    subgraph SENSORS["1. Real-World / Simulated Inputs"]
        A["Ambient Temp (DHT22)<br/>22–38 °C"]
        B["Ambient RH (DHT22)<br/>40–90%"]
        C["Banana Load<br/>2.5 / 5.0 / 7.5 kg"]
    end

    subgraph ML["2. Tiny ML Brain (ESP32-Ready Ridge)"]
        D["Auto-Drip Model<br/>R² = 0.9979 · MAE 0.64 mL/h"]
        E["Eco-Fan Trim Model<br/>R² = 0.9997 · 55–65% PWM"]
    end

    subgraph ACTUATORS["3. Physical & 3D Twin Actuators"]
        F["5V Peristaltic Pump<br/>0.9–5.8 s ON / 5 min<br/>(0 mL/h siphon when OFF)"]
        G["20 Boiled Cotton Threads<br/>2.0 mm cord @ 60 & 180 mm"]
        H["8025 5V Axial Fan<br/>55–65% PWM (0.27–0.39 W)"]
    end

    subgraph OUT["4. Cooling & Preservation Result"]
        I["10W / 10D M-Cycle Core<br/>T_chamber = 23.7–26.2 °C<br/>RH = 85–89% · -48% Water"]
    end

    A --> D
    B --> D
    E --> D
    A --> E
    B --> E
    C --> E
    D --> F --> G --> I
    E --> H --> I
```

---

## 3. Step-by-Step Creation Process

### Step 1 — Build the Virtual Physics Twin (`physics/mcycle_solver.py`)
Before we can teach an ML model how to control the crate, we need an accurate "teacher." We wrote a real **1-D counterflow heat-and-mass-transfer physics solver** matching our finalized short-side AutoCAD prototype:
- **Enclosure:** `470 × 330 × 300 mm` outer crate (`404 × 263 × 271 mm` interior) with `33 mm` composite insulation (`5 mm` XPE Al-foil + `25 mm` coconut coir + `3 mm` coroplast) on 4 walls + bottom, and `3 mm` HDPE + `20 mm` XPE Al-foil on the lid (`UA = 0.694 W/K`).
- **M-Cycle Core:** **`10W / 10D`** (`21 × 1.0 mm` Al plates, `19` shared heat-exchange walls, `240 × 200 mm` pads, `3.0 mm` gap, `0.4 mm` wet cellulose on both wet walls = `0.96 m²` wetted area, `r = 30%` working split).
- **Outputs Solved Live:** Exact chamber temperature `T_chamber`, supply air `T_supply`, internal `RH`, evaporation rate `evap_ml_hr`, fan pressure drop `ΔP`, and electrical power `P_fan`.

### Step 2 — Generate the Training Dataset (`ml/train_controller.py`)
Instead of waiting weeks to hand-collect hundreds of weather combinations, we use **Physics-Guided Synthetic Data Generation**:
1. **Auto-Drip Dataset (`594` scenarios):** Sweep ambient temperature (`22–38 °C`), humidity (`40–90% RH`), and fan speed (`45–90%`). For each scenario, calculate the exact ideal dosing target = **`1.20 × evaporation rate`** (`+20%` wetting margin so lower cellulose edges never dry out, while avoiding overflow).
2. **Eco-Fan Trim Dataset (`270` scenarios):** Sweep temperature (`22–38 °C`), humidity (`45–90% RH`), and banana load (`2.5`, `5.0`, `7.5 kg`). Label the smooth optimal fan speed in **`55–65%` PWM**:
   - **Hot afternoons / full load → `65%` PWM (`3.25 V`, `0.39 W`)** for maximum cooling.
   - **Cool Malaysian nights / light load → `55–57%` PWM (`2.80 V`, `0.27 W`)** saving `~30%` fan battery while losing only `~0.03 °C`.

### Step 3 — Train Lightweight, ESP32-Friendly ML Models (`ml/controller_weights.json`)
Heavy deep-learning models cannot run offline on a `RM 15` ESP32 microcontroller. Instead, we trained two **Degree-2 Polynomial Ridge Regression** models (using `StandardScaler` + quadratic cross-terms `[T, RH, X, T², T·RH, T·X, RH², RH·X, X²]`):

| Trained ML Model | Inputs | Accuracy (`R²`) | Average Error (`MAE`) | Model Size | ESP32 Inference Speed |
| :--- | :--- | :---: | :---: | :---: | :---: |
| **Auto-Drip Pump Controller** | `T_amb`, `RH_amb`, `Fan %` | **`0.9979`** | **`0.64 mL/h`** | `10` floats (`< 1 KB`) | **`< 0.1 ms` (offline)** |
| **Eco-Fan Trim Controller** | `T_amb`, `RH_amb`, `Produce kg` | **`0.9997`** | **`0.03% PWM`** | `10` floats (`< 1 KB`) | **`< 0.1 ms` (offline)** |

> **Why Polynomial Ridge Regression?** It captures the nonlinear psychrometric curve of water evaporation with `99.8%` accuracy using just **10 arithmetic multiplications** — zero cloud dependency, zero Wi-Fi lag, and instant C++ deployment on ESP32!

### Step 4 — Wire Into the Live Interactive 3D Digital Twin (`dashboard.py` + `ui/vault_3d.py`)
We connected `predict_ml_control()` directly into the Streamlit **Management → Prototype** tab and our interactive Three.js 3D Bio-Vault:
- **Two Live Toggles:**
  1. **`ML Digital Twin Auto-Drip (5V peristaltic pump)`** — auto-updates dosing (`mL/h`), total & per-thread `drops/min` across the `20` cotton threads, and `5 V` pump pulse timing (`s ON / 5 min`) the moment you drag **Ambient Temperature** or **Humidity**.
  2. **`ML Eco-Fan Trim (55–65% PWM)`** — optionally lets the ML brain trim the `8025` fan speed smoothly between `55%` and `65%`.
- **Live 3D Visual Sync:** Inside the 3D crate (`ui/vault_3d.py`), the **`5 V` mini peristaltic pump** sits beside the top partition trough with **3 spinning pinch rollers** (rotation speed scales live with `mL/h`), a **pulsing green/amber LED**, translucent silicone tubing, covered top headers at `60 mm` & `180 mm`, and **`20` boiled cotton wicking threads** tucked `30 mm` into all `10` wet channels.
- **Manual vs. ML Demo Mode:** Turning the ML toggle **OFF** reveals a manual drip slider (`5–100 mL/h`) that triggers live **Cellulose Dry-Out** or **Night-Leaking** warnings — letting judges immediately see why ML Auto-Drip is essential!

### Step 5 — Validate the 24-Hour Synthetic Baseline Behavior
Before building the physical box, we test the synthetic ("fake" physics-generated) ML brain across a realistic 24-hour Malaysian climate wave (`25.0 °C / 88% RH` at `02:00` → `34.5 °C / 52% RH` at `14:00`) to confirm it saves water and prevents night-time leaking:

![24-Hour Malaysian Day ML Digital Twin Simulation — Auto-Drip vs Fixed Manual Valve](figures/ml_24h_diurnal_simulation.png)

| Time of Day (Typical Malaysian Cycle) | Ambient Weather | ML Fan Speed | ML Pump Dosing (`1.20×`) | Drip Across `20` Threads | `5 V` Pump Pulse (`0.8 mL/s`) | Water Saved vs. Fixed `55.3 mL/h` Valve |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Cool Night (`02:00`)** | `25.0 °C, 88% RH` | `57%` (`2.85 V`) | **`8.9 mL/h`** | `3.0 drops/min` (`0.15/thread`) | **`0.9 s / 5 min`** (`0.005 W`) | **`-84%`** *(zero leak!)* |
| **Morning (`09:00`)** | `28.0 °C, 78% RH` | `62%` (`3.10 V`) | **`18.2 mL/h`** | `6.1 drops/min` (`0.30/thread`) | **`1.9 s / 5 min`** (`0.010 W`) | **`-67%`** |
| **Sunny Afternoon (`13:00`)** | `33.0 °C, 58% RH` | `65%` (`3.25 V`) | **`43.8 mL/h`** | `14.6 drops/min` (`0.73/thread`) | **`4.6 s / 5 min`** (`0.023 W`) | **`-21%`** |
| **Hot-Dry Peak (`14:00`)** | `35.0 °C, 50% RH` | `65%` (`3.25 V`) | **`55.4 mL/h`** | `18.5 drops/min` (`0.92/thread`) | **`5.8 s / 5 min`** (`0.029 W`) | `0%` *(full wetting)* |
| **Full 24-Hour Total** | `25 → 34.5 °C` | `57–65%` | **`0.69 L / day`** | `0` dry spots · `0` leaks | **`< 0.02 W` avg** | **`-48%` daily water saved** |

---

### Phase 2 — Replacing Synthetic ("Fake") Data With Real Prototype Trials (Steps 6–9)

Steps 1–5 train our baseline Digital Twin on **physics-generated synthetic data** so the simulation and ESP32 starter code work immediately. Once physical fabrication is complete, Steps 6–9 **calibrate the ML brain to our actual physical prototype and real Malaysian *Pisang Berangan* bananas**:

![Phase 2: From Physical Prototype Testing to Real-Data ESP32 Firmware — Steps 6 to 9](figures/prototype_field_testing_workflow.png)

### Step 6 — Build & Instrument the Physical Prototype (`prototype_creation.md` — Upcoming)
Assemble the locked `10W / 10D` short-side Bio-Vault prototype (full fabrication steps will be documented in `docs/prototype_creation.md`):
- **Cooling Core & Insulation:** `21 × 1.0 mm` Al plates (`240 × 200 mm`, `3.0 mm` gap, `20` wet cellulose sheets), `33 mm` composite walls + `20 mm` XPE lid, top partition `1.5 L` trough + `5 V` peristaltic dosing pump + `20 × 2.0 mm` boiled cotton threads, and side-wall passive KMnO₄ scrubber.
- **Dual-Sensor ESP32 Logging Rig:**
  - **Outside Sensor (`DHT22 #1`):** Taped in the shade `10–15 cm` away from the crate (away from wet exhaust vents) to record real ambient `Temp_out` and `RH_out` automatically.
  - **Inside Sensors (`DHT22 #2` + Upstream Gas Sensor):** Mounted inside the produce chamber (gas sensor centered **above** the banana stack, farthest from the side-wall scrubber) to log `Temp_in`, `RH_in`, and `Gas_ppm` every 15 minutes.

### Step 7 — Test the Prototype in Two Real-World Scenarios & Collect CSV Logs
Because commercial AgroCool bins serve both **stationary farm/packhouse storage** and **hot daytime lorry transport**, we test our physical prototype across **two complementary, rain-proof scenarios** so our real training CSV spans the full Malaysian temperature (`26–36 °C`) and humidity (`50–85% RH`) range:

![Why We Test Two Scenarios: Climate Coverage for Real-Data ML Training](figures/two_scenario_test_profile.png)

| Test Scenario | Real-World Equivalent | Safe Testing Location (Rain-Proof) | Target Ambient Climate | Duration & Protocol |
| :--- | :--- | :--- | :---: | :--- |
| **Scenario 1: Storage Mode** | Shaded farm packhouse / wholesale store | **Non-AC dorm room** *(AC OFF, window cracked so humid exhaust escapes)* | `26–31 °C`<br>`65–82% RH` | **4–6 days continuous** with green *Pisang Berangan* inside AgroCool + an **uncooled control bunch** from the exact same banana hand beside it. Log sensors every 15 min + take 1 daily photo & ripeness score (`1–7`) every morning when refilling water. |
| **Scenario 2: Transport / Lorry Mode** | Covered Malaysian lorry bed at midday | **Covered outdoor corridor / shaded balcony** *(11:00 am – 4:00 pm)* **or** parked car in partial shade *(windows cracked `3–5 cm`, zero rain risk!)* | `32–36 °C`<br>`50–62% RH` | **1–2 sunny afternoons (`11 am – 4 pm`)** to capture peak thermal drop (`ΔT ≈ -6 to -7 °C`) and high-evaporation drip demand (`44–55 mL/h`) without exposing electronics to rain or direct UV. |

### Step 8 — Merge CSV Logs & Upload Real Data to Retrain the ML Models
Once Scenario 1 and Scenario 2 trials finish, we combine the ESP32 logs and daily banana ripeness labels into one unified CSV (`data/pisang_berangan_trial.csv`) with columns:
`Timestamp, BatchID, Scenario, Temp_out, RH_out, Temp, RH, Gas, Thermal_Hours, Drip_mL_hr, Remaining_Hours`

Then we replace the synthetic ("fake") baseline weights with **real hardware-calibrated weights**:
1. **Freshness Grade Model (Shelf Life):** Upload the CSV in the Streamlit dashboard (**Management → Data & Weights**) or run:
   ```bash
   python ml/train_model.py --data data/pisang_berangan_trial.csv
   ```
   Uses **`GroupShuffleSplit` by `BatchID`** so accuracy (`R²`, `MAE`) is evaluated honestly on unseen banana batches, and outputs the 5 real raw-sensor weights (`bias, w_temp, w_rh, w_gas, w_thermal`).
2. **Auto-Drip & Eco-Fan Controller:** Re-run `ml/train_controller.py` calibrated against the measured evaporation & temperature curves from Scenario 1 + Scenario 2 to update `ml/controller_weights.json`.

### Step 9 — Flash the Calibrated Real-Data Equations Into ESP32 Firmware
Finally, we paste the newly trained **5 freshness-grading weights** and **10 Auto-Drip / Eco-Fan weights** (`< 1 KB` total) directly into the ESP32 Arduino/C++ firmware:
- **Zero cloud or Wi-Fi required:** Every 15 minutes, the ESP32 reads its live sensors, calculates **`Remaining_Hours` & Fruit Grade (`A–D`)** (see [determin_grade.md](determin_grade.md)), updates the OLED & Green/Yellow/Red LEDs, and adjusts the **`5 V` peristaltic pump pulse** (`s ON / 5 min`) and **`8025` fan PWM (`55–65%`)** automatically.
- **Closed Digital-Twin Loop:** As additional batches are tested in the field, new CSV logs can be appended and retrained at any time to continuously sharpen accuracy!

---

## 4. Physical Hardware Integration & Phase 2 Self-Calibration Roadmap

```mermaid
flowchart TD
    P1["Phase 1 (Completed Now):<br/>Physics-Trained ML Twin<br/>594 solver points → R² = 0.998<br/>Runs live in Streamlit 3D App"] --> P2["Phase 2 (18-Day Prototype Build):<br/>Wire ESP32 + DHT22 + 2× LR7843 MOSFET<br/>+ 5V/6V Peristaltic Pump + 20× 2.0 mm Cotton Threads"]
    P2 --> P3["Phase 3 (Real Field Calibration):<br/>Log 48–72 h real ESP32 sensor CSVs<br/>(T_amb, RH_amb, T_supply, pad wetness)"]
    P3 --> P4["Phase 4 (Retrain & Lock Edge Firmware):<br/>Re-run train_controller.py on real field CSV<br/>→ Flash updated 10-float C++ weights onto ESP32"]
```

### Physical Wiring Summary (Battery → ESP32 → Fan & Peristaltic Pump)
- **Power Supply:** `5 V` USB power bank (`10,000 mAh`, `~42.6 h` full-system runtime) split **before** the ESP32 into 3 parallel branches (common `GND`):
  1. `ESP32` (`5V/VIN` + `GND`) — mounted **outside** the `20 mm` XPE insulated lid so electronics heat stays out of the banana chamber.
  2. `8025 5V Axial Fan` via **`LR7843` / `D4184` MOSFET #2** (ESP32 `GPIO 18` PWM @ `55–65%`).
  3. `5V–6V` Peristaltic Pump (or `12 V Type C` + `MT3608` `5V → 12V` boost) via **`LR7843` / `D4184` MOSFET #1** (ESP32 `GPIO 19` pulse) with a **`1N4007` flyback diode** across the pump motor terminals.
- **Closed-Loop Wetness Safety Check (Zero Extra Hardware):** The ESP32 compares measured `T_supply` against ambient wet-bulb `T_wb(T_amb, RH_amb)`. If wet-bulb effectiveness $\varepsilon_{\text{wb}}$ dips below `100%` (indicating cellulose is drying faster than expected), the ESP32 automatically adds a `+20%` top-up pulse!

---

## 5. Summary of All Supporting Optimization Figures

| Study / Topic | Figure |
| :--- | :--- |
| **Phase 1: 5-Step Synthetic ML Digital Twin Pipeline** | [`figures/ml_digital_twin_pipeline.png`](figures/ml_digital_twin_pipeline.png) |
| **Phase 1: 24-Hour Malaysian Day ML Auto-Drip vs. Fixed Valve** | [`figures/ml_24h_diurnal_simulation.png`](figures/ml_24h_diurnal_simulation.png) |
| **Phase 2: Prototype Testing → CSV → Retrain → ESP32 (Steps 6–9)** | [`figures/prototype_field_testing_workflow.png`](figures/prototype_field_testing_workflow.png) |
| **Phase 2: Storage Mode vs. Hot-Lorry Transport Climate Coverage** | [`figures/two_scenario_test_profile.png`](figures/two_scenario_test_profile.png) |
| **Water Dripping Rate vs. Humidity & Temperature** | [`figures/water_drip_optimization.png`](figures/water_drip_optimization.png) |
| **Fan Speed & Electrical Watt Optimization** | [`figures/fan_speed_optimization.png`](figures/fan_speed_optimization.png) |
| **Camera-Free Freshness Grade Determination & Equations** | See [Fruit Grade Determination Guide](determin_grade.md) |
| **W/D Channel, Plate Gap & Working Split Studies** | See [Prototype Parametric Optimization Report](prototype_optimization_report.md) |
