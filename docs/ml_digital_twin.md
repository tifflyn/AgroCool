# AgroCool Bio-Vault — ML Digital Twin & Control Architecture Guide

**Team:** NOT A FRIDGE (`GSC26-055`)  
**Related Docs:** [Prototype Parametric Optimization Report](prototype_optimization_report.md) · [Fruit Grade Determination Guide](determin_grade.md) · [M-Cycle Core Bonding Tests](M-Cycle/M-core_test.md)  
**Core Code:** [`physics/mcycle_solver.py`](../physics/mcycle_solver.py) · [`ml/train_model.py`](../ml/train_model.py) · [`ml/train_controller.py`](../ml/train_controller.py) · [`dashboard.py`](../dashboard.py) · [`ui/vault_3d.py`](../ui/vault_3d.py)

---

## 1. What Is an ML Digital Twin? (In Plain Terms)

A **Digital Twin** is a **live, physics-accurate virtual copy** of your physical AgroCool Bio-Vault crate running inside a computer or web app. Pairing that virtual copy with **Edge Machine Learning (ML)** and **rule-safe actuator switching** gives the crate an offline autopilot brain on an **ESP32**:

- **What We Control on the Real Prototype:**
  1. **Fan Speed (`PWM`, `55–65%`):** Controlled smoothly by our lightweight ML Eco-Fan controller to balance maximum daytime cooling against nighttime battery savings.
  2. **Water Pump `ON / OFF` Switching (Humidity-Triggered):** Instead of continuous variable dripping-rate control (which requires a dedicated pump speed/flow driver board that is outside our prototype hardware scope), the ESP32 strictly switches the water pump **`ON` or `OFF`**.
- **Why Strict `ON / OFF` Switching + Humidity (`RH`) Triggering Is Essential (FKE Hardware Safety):**
  - **Prevents Pump & ESP32 Burnout:** Keeping the mini DC water pump powered continuously causes the pump motor (and driver circuitry/ESP32 rail) to heat up rapidly and risk burning out. Short intermittent **`ON`** bursts followed by **`OFF`** cooldown periods protect hardware longevity.
  - **No Dedicated Water/Wetness Sensor Required:** Because the crate does not carry an internal water-level or pad-wetness sensor, **Relative Humidity (`RH`)** acts as the direct physical proxy for evaporation demand—triggering the pump **`ON`** briefly when low `RH` accelerates pad drying, and keeping the pump **`OFF`** when high `RH` (e.g., cool humid Malaysian nights) slows evaporation and risks flooding.

![How the AgroCool Bio-Vault ML Digital Twin Works — 5 Simple Steps](figures/ml_digital_twin_pipeline.png)

---

## 2. End-to-End Architecture Diagram

```mermaid
flowchart LR
    subgraph SENSORS["1. Real-World / Simulated Inputs"]
        A["Temperature (AHT20, I²C)<br/>22–38 °C"]
        B["Humidity RH (AHT20, I²C)<br/>40–90% (Pump Trigger)"]
        C["Headspace Gas (MQ-135, ADC) +<br/>NVS Flash Thermal_Hours"]
    end

    subgraph CTRL["2. Offline ESP32 Brain (ML + Safe Switching)"]
        D["Humidity-Triggered Pump Logic<br/>Low RH → Short ON Burst<br/>High RH / Cooldown → OFF"]
        E["ML Eco-Fan Trim Model<br/>R² = 0.9997 · 55–65% PWM"]
        G1["Edge-AI Shelf-Life Model<br/>Ridge + Arrhenius → Grade A–D"]
    end

    subgraph ACTUATORS["3. Physical & 3D Twin Actuators"]
        F["5V/6V Water Pump (ON / OFF)<br/>Safe intermittent switching<br/>(Prevents motor/ESP overheat)"]
        G["Bottle Plenum → 10 Tees →<br/>20 Needles & Cotton Threads"]
        H["8025 5V Axial Fan<br/>55–65% PWM (0.27–0.39 W)"]
    end

    subgraph OUT["4. Cooling & Preservation Result"]
        I["10W / 10D M-Cycle Core & External TFT Display<br/>T_chamber = 23.9–26.4 °C · RH = 85–88%<br/>TFT: Grade A–D (Grn→Red), Rem Hours, Temp, RH, Gas, Fan, Pump"]
    end

    B --> D
    A --> E
    B --> E
    C --> E
    A --> G1
    B --> G1
    C --> G1
    D --> F --> G --> I
    E --> H --> I
    G1 --> I
```

---

## 3. Step-by-Step Creation Process

### Step 1 — Build the Virtual Physics Twin (`physics/mcycle_solver.py`)
Before training ML models or tuning humidity switching thresholds, we built an accurate physics "teacher"—a real **1-D counterflow heat-and-mass-transfer solver** matching our finalized short-side AutoCAD prototype:
- **Enclosure:** `470 × 330 × 300 mm` outer crate (`404 × 263 × 271 mm` interior) with `33 mm` composite insulation (`5 mm` XPE Al-foil + `25 mm` coconut coir + `3 mm` coroplast) on 4 walls + bottom, and `3 mm` HDPE + **`5 mm` XPE Al-foil** on the lid (`UA = 0.839 W/K`).
- **M-Cycle Core:** **`10W / 10D`** (`21 × 1.0 mm` Al plates, `19` shared heat-exchange walls, `240 × 200 mm` pads, `3.0 mm` gap, `0.4 mm` wet `300 gsm` cellulose on both wet walls = `0.96 m²` wetted area, `r = 30%` working split).
- **Outputs Solved Live:** Exact chamber temperature `T_chamber`, supply air `T_supply`, internal `RH`, evaporation water demand (`mL/h`), fan pressure drop `ΔP`, and electrical power `P_fan`.

### Step 2 — Generate Training Data & Humidity Switching Rules
1. **Eco-Fan Speed Dataset (`270` physics scenarios):** Sweep ambient temperature (`22–38 °C`), humidity (`45–90% RH`), and banana load (`2.5`, `5.0`, `7.5 kg`). Label the optimal fan PWM in **`55–65%`**:
   - **Hot afternoons / full load → `65%` PWM (`3.25 V`, `0.39 W`)** for maximum cooling.
   - **Cool Malaysian nights / light load → `55–57%` PWM (`2.80 V`, `0.27 W`)** saving `~30%` fan battery while sacrificing only `~0.03 °C`.
2. **Humidity-Triggered Pump `ON / OFF` Logic (Sensorless Wetting Control):**
   - Because physics simulations show ambient/chamber **Relative Humidity (`RH`)** is the dominant driver of pad evaporation (a `7×` swing from `90% RH` down to `40% RH`) and we have **no water-level/wetness sensor** and **no variable pump speed driver board**, pump actuation is governed purely by **`RH`-triggered `ON / OFF` switching** with mandatory **`OFF` cooldown intervals** to prevent pump motor and ESP32 overheating:

| Measured Humidity Band (`RH`) | Evaporative Drying Rate | Water Pump State (`ON / OFF`) | Hardware & Cooling Purpose |
| :--- | :---: | :---: | :--- |
| **Low Humidity (`RH < 65%`, Hot/Dry Afternoon)** | High | **Intermittent `ON` bursts** *(short `ON` pulse → mandatory `OFF` cooldown)* | Re-wets the `20` cotton threads & `300 gsm` pads to match peak evaporation while keeping motor cool |
| **Moderate Humidity (`65% ≤ RH < 80%`, Morning/Evening)** | Moderate | **Infrequent short `ON` bursts** *(longer `OFF` cooldown)* | Maintains pad saturation without runoff or motor heat build-up |
| **High Humidity (`RH ≥ 80%`, Cool Humid Night)** | Very Low | **Pump stays `OFF`** *(hold `OFF` until `RH` drops below threshold)* | Prevents pump/ESP32 overheating, saves water, and eliminates overnight overflow/leakage |

### Step 3 — Train Lightweight, ESP32-Friendly ML Models
Heavy deep-learning models cannot run offline on a low-cost ESP32 microcontroller. Instead, we trained compact **Ridge Regression** models (`< 1 KB` total) that execute in **`< 0.1 ms` offline**:

| Offline ESP32 Module | Inputs | Accuracy / Behavior | Footprint | ESP32 Runtime |
| :--- | :--- | :---: | :---: | :---: |
| **Eco-Fan Speed Controller** *(Poly-2 Ridge)* | `T_amb`, `RH_amb`, `Produce kg` | **`R² = 0.9997` (`MAE 0.03% PWM`)** | `10` floats (`< 1 KB`) | **`< 0.1 ms`** |
| **Freshness Grade Predictor** *(Ridge + Arrhenius)* | `Temp`, `RH`, `Gas`, `Thermal_Hours` | Predicts `Remaining_Hours` → **Grade A–D** | `5` floats (`< 1 KB`) | **`< 0.1 ms`** |
| **Water Pump `ON / OFF` Switch** *(Humidity Trigger)* | Measured `RH` + Cooldown Timer | Binary **`ON / OFF`** switching (no driver board) | Threshold + timer | **`< 0.01 ms`** |

### Step 4 — Wire Into the Live Interactive 3D Digital Twin (`dashboard.py` + `ui/vault_3d.py`)
We connected the solver, fan speed controller, and compressed 5-part AutoCAD STL model directly into the Streamlit **Management → Prototype** and **Farmer** views:
- **Management View:** Allows live testing of ambient temperature/humidity, `8025` fan PWM (`55–65%`), working air split (`r = 30%`), and prototype vs. commercial crate sizing inside the interactive 3D Bio-Vault cutaway.
- **Farmer View:** Displays internal-only chamber temperature, humidity, and Grade A–D freshness status tailored for field users.

### Step 5 — Validate 24-Hour Malaysian Climate Behavior
Across a typical 24-hour Malaysian diurnal cycle (`25.0 °C / 88% RH` at `02:00` → `34.5 °C / 52% RH` at `14:00`):
- **Cool Night (`02:00`, `25.0 °C, 88% RH`):** Fan trims to **`57%` PWM (`2.85 V`)**; high humidity keeps the **water pump `OFF`** — zero overheating risk and zero overnight leaking.
- **Morning (`09:00`, `28.0 °C, 78% RH`):** Fan ramps to **`62%` PWM**; pump triggers brief `ON` wetting bursts separated by long `OFF` cooldown intervals.
- **Sunny Afternoon (`13:00–14:00`, `33–35 °C, 50–58% RH`):** Fan runs at optimal **`65%` PWM (`3.25 V`, `0.39 W`)**; low humidity triggers regular short `ON` bursts with mandatory `OFF` cooldowns so the `1.5 L` reservoir keeps all `20` pads saturated without overheating the pump.

---

### Phase 2 — Replacing Synthetic ("Fake") Data With Real Prototype Trials (Steps 6–9)

Steps 1–5 establish our baseline Digital Twin on **physics-generated synthetic data** so the simulation and ESP32 starter code work immediately. Once physical fabrication is complete (`19–24 Dec`), Steps 6–9 **calibrate the ML brain to our actual physical prototype and real Malaysian *Pisang Berangan* bananas**:

![Phase 2: From Physical Prototype Testing to Real-Data ESP32 Firmware — Steps 6 to 9](figures/prototype_field_testing_workflow.png)

### Step 6 — Build & Instrument the Physical Prototype
Assemble the locked `10W / 10D` short-side Bio-Vault prototype:
- **Cooling Core & Insulation:** `21 × 1.0 mm` Al plates (`240 × 200 mm`, `3.0 mm` gap, `20` wet `300 gsm` cellulose sheets bonded with thin V-Tech contact adhesive), `33 mm` composite walls + `5 mm` XPE Al-foil lid, and scrubber-free active gas-triggered fan ethylene purging.
- **External Plumbing & Pump `ON / OFF` Rig:** External slanted `1.5 L` reservoir bottle (in 2-strap aluminum Ω-cradle) → `5V/6V` pump (controlled via **`ON / OFF` switching**, never run continuously) → sealed `Ø 5.5 × 13 cm` bottle plenum (`10` staggered outlets) → `10 × 4 mm` Tees → `20` level needles & boiled cotton threads.
- **ESP32 Sensor & Logging Rig:** Logs internal `Temp`, `RH`, `Gas_ppm`, `Thermal_Hours`, fan PWM, and pump `ON/OFF` state every 15 minutes.

### Step 7 — Test the Prototype in Two Real-World Scenarios & Collect CSV Logs
Because commercial AgroCool bins serve both **stationary farm/packhouse storage** and **hot daytime lorry transport**, we test our physical prototype across **two complementary, rain-proof scenarios** (`25–30 Dec 2026`):

![Why We Test Two Scenarios: Climate Coverage for Real-Data ML Training](figures/two_scenario_test_profile.png)

| Test Scenario | Real-World Equivalent | Safe Testing Location (Rain-Proof) | Target Ambient Climate | Duration & Protocol |
| :--- | :--- | :--- | :---: | :--- |
| **Scenario 1: Storage Mode** | Shaded farm packhouse / wholesale store | **Non-AC dorm room** *(AC OFF, window cracked so humid exhaust escapes)* | `26–31 °C`<br>`65–82% RH` | **4–6 days continuous** with green *Pisang Berangan* inside AgroCool + an **uncooled control bunch** from the exact same banana hand beside it. Log sensors every 15 min + take 1 daily photo & ripeness score (`1–7`) every morning. |
| **Scenario 2: Transport / Lorry Mode** | Covered Malaysian lorry bed at midday | **Covered outdoor corridor / shaded balcony** *(11:00 am – 4:00 pm)* **or** parked car in partial shade *(windows cracked `3–5 cm`, zero rain risk!)* | `32–36 °C`<br>`50–62% RH` | **1–2 sunny afternoons (`11 am – 4 pm`)** to capture peak thermal drop (`ΔT ≈ -6 to -7 °C`) and verify humidity-triggered pump `ON/OFF` cycles under hot-dry conditions. |

### Step 8 — Merge CSV Logs & Upload Real Data to Retrain the ML Models
Once Scenario 1 and Scenario 2 trials finish, combine the ESP32 logs and daily banana ripeness labels into one unified CSV (`data/pisang_berangan_trial.csv`) with columns:
`Timestamp, BatchID, Scenario, Temp_out, RH_out, Temp, RH, Gas, Thermal_Hours, Fan_PWM, Pump_ON_OFF, Remaining_Hours`

Then replace the synthetic baseline weights with **real hardware-calibrated weights**:
1. **Freshness Grade Model (Shelf Life):** Upload the CSV in the Streamlit dashboard (**Management → Data & Weights**) or run:
   ```bash
   python ml/train_model.py --data data/pisang_berangan_trial.csv
   ```
   Uses **`GroupShuffleSplit` by `BatchID`** so accuracy (`R²`, `MAE`) is evaluated honestly on unseen banana batches, outputting the 5 real raw-sensor weights (`bias, w_temp, w_rh, w_gas, w_thermal`).
2. **Fan Speed & Humidity Threshold Tuning:** Re-verify `55–65%` fan PWM curves and fine-tune the `RH` pump `ON / OFF` switching thresholds + cooldown duration against the logged cooling curves.

### Step 9 — Flash the Calibrated Real-Data Equations Into ESP32 Firmware
Finally, paste the calibrated **5 freshness-grading weights**, **10 Eco-Fan weights**, and **Humidity `RH` pump `ON / OFF` thresholds** directly into the ESP32 Arduino/C++ firmware:
- **Zero cloud or Wi-Fi required:** Every 5–15 minutes, the ESP32 reads its sensors, computes **`Remaining_Hours` & Fruit Grade (`A–D`)** (see [determin_grade.md](determin_grade.md)), updates the **customizable `2.4-inch` SPI TFT color display** with all **7 live parameters** (**Freshness Grade A–D [Green → Red]**, **Remaining Shelf Life**, **Internal Temp**, **Humidity**, **Gas**, **Fan Speed**, and **Water Pump `ON / OFF`**), adjusts **`8025` fan speed** using the **ML Eco-Fan PWM (`55–65%`) with high-speed ethylene gas-purge override** (ramps fan up whenever MQ-135 ppm exceeds the high-gas threshold to flush ethylene out, then falls back to ML optimal cooling PWM once cleared), and switches the **water pump `ON` or `OFF`** safely based on **Humidity (`RH`)** with cooldown protection.

---

## 4. ESP32 Dev Module Hardware Pinout & Safety Notes

| Component | Interface | ESP32 Pin | Role in AgroCool Bio-Vault |
| :--- | :--- | :--- | :--- |
| **AHT20 (Temp & RH)** | `I²C 3.3V` | `GPIO 21 (SDA), 22 (SCL)` | Chamber microclimate & humidity-based pump `ON / OFF` trigger |
| **MQ-135 (Spoilage Gas)** | `Analog ADC` | `GPIO 34` (`5V → 1 kΩ + 2 kΩ` divider) | Volatile headspace VOC / ethylene gas sensing |
| **2.4-inch SPI TFT Color Display (`240×320`)** | `SPI 3.3V` | ESP32 SPI bus *(per final wiring)* | Displays all **7 live parameters**: Grade A–D (Green→Red), Remaining Hours, Internal Temp, Humidity, Gas, Fan Speed & Pump `ON / OFF` |
| **Internal NVS Flash** | `Preferences.h` | On-chip (`agrocool_ml`) | Persists cumulative `thermal_hours` every `15 min` across resets / power cycles |
| **8025 5V Fan (PWM)** | `PWM` via MOSFET | Per final `main.cpp` wiring | ML variable PWM (`55–65%` Eco-Fan optimal cooling) + **High-Speed Ethylene Gas-Purge Override** (boosts fan when MQ-135 ppm is high until below threshold, then returns to ML cooling PWM) |
| **5V/6V Water Pump** | Binary `ON / OFF` via MOSFET/Relay | Per final `main.cpp` wiring | Hysteresis switching (`computePumpOn()`): `ON` if `RH ≤ 78%` or (`T ≥ 25.5 °C` & `RH ≤ 88%`); `OFF` if `T ≤ 24.0 °C` or `RH ≥ 92%` mold cutoff (with `1N4007` flyback diode) |
| **6V 5W Solar Panel Charger** | `6V / 5W` DC | Battery charger input | Recharges the off-grid battery bank during daytime operation |

- **Thermal Isolation:** Mount the **ESP32** outside the `5 mm` XPE insulated lid so electronics heat stays out of the produce chamber.
- **Actuator Safety Rule:** Never drive the `8025` fan or `5V/6V` water pump directly from an ESP32 GPIO pin—always switch through a dedicated transistor/MOSFET/relay stage with enforced pump cooldown timers in firmware.

---

## 5. Summary of Supporting Documentation & Figures

| Study / Topic | Reference |
| :--- | :--- |
| **Phase 1: 5-Step ML Digital Twin Pipeline (Steps 1–5)** | [`figures/ml_digital_twin_pipeline.png`](figures/ml_digital_twin_pipeline.png) |
| **Phase 2: Prototype Testing → CSV → Retrain → ESP32 (Steps 6–9)** | [`figures/prototype_field_testing_workflow.png`](figures/prototype_field_testing_workflow.png) |
| **Phase 2: Storage Mode vs. Hot-Lorry Transport Climate Coverage** | [`figures/two_scenario_test_profile.png`](figures/two_scenario_test_profile.png) |
| **Fan Speed & Electrical Watt Optimization** | [`figures/fan_speed_optimization.png`](figures/fan_speed_optimization.png) |
| **Evaporation Water Demand & Reservoir Sizing** | [`figures/water_drip_optimization.png`](figures/water_drip_optimization.png) |
| **Camera-Free Freshness Grade Determination & Equations** | [Fruit Grade Determination Guide](determin_grade.md) |
| **M-Cycle Core Bonding & Bench Verification Tests** | [M-Cycle Core Test Log](M-Cycle/M-core_test.md) |
| **W/D Channel, Plate Gap & Working Split Studies** | [Prototype Parametric Optimization Report](prototype_optimization_report.md) |
