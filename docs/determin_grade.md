# AgroCool Bio-Vault — Camera-Free Fruit Grade Determination (`Edge AI + Arrhenius Decay`)

**Team:** NOT A FRIDGE (`GSC26-055`)  
**Related Docs:** [Prototype Optimization Report](prototype_optimization_report.md) · [ML Digital Twin Guide](ml_digital_twin.md)  
**Core Code:** [`ml/train_model.py`](../ml/train_model.py) · [`dashboard.py`](../dashboard.py) · [`physics/mcycle_solver.py`](../physics/mcycle_solver.py)

---

## 1. How AgroCool / ESP32 Determines Fruit Grade (Without a Camera)

Inside a dark, tightly packed insulated crate, a camera can only see the top layer of banana peels, requires lighting, and drains significant battery. Instead, AgroCool's **ESP32 Edge AI** predicts **Remaining Shelf Life (`Remaining_Hours`)** **100% offline** by fusing **four biochemical and microclimate signals** measured inside the produce chamber:

| Input Feature | Hardware Sensor / Source | Biological Meaning for Green Bananas |
| :--- | :--- | :--- |
| **`Temp` (°C)** | **AHT20** (`I²C 3.3V`, `GPIO 21 SDA / 22 SCL`) | Drives respiration & chemical ripening exponentially ($Q_{10} \approx 2.1$). |
| **`RH` (%)** | **AHT20** (`I²C 3.3V`, `GPIO 21 SDA / 22 SCL`) | Tracks moisture loss / wilting (`85–90%` preserves peel firmness) & triggers water pump `ON / OFF`. |
| **`Gas` (ppm)** | **MQ-135** (`Analog ADC`, `GPIO 34` via `5V → 1 kΩ + 2 kΩ` voltage divider) | Captures ethylene and volatile ripening esters released during the climacteric ripening surge. |
| **`Thermal_Hours` (°C·h)** | Computed on ESP32 & persisted in **Internal NVS flash** (`Preferences.h`, on-chip) | Tracks **cumulative heat age** (`∑ Temp × Δt`) across power cycles (biological memory even when current gas is low). |

Using these 4 inputs, the ESP32 evaluates a lightweight **5-parameter Ridge Regression equation** (`< 0.1 ms` inference, offline on ESP32 via [`firmware/ml_export/agrocool_ml_module.h`](../firmware/ml_export/agrocool_ml_module.h)) and renders **7 live parameters** directly onto the **customizable `2.4-inch` SPI TFT color display (`240×320`)**:
1. **Freshness Grade (`A–D`)** *(color-coded Green → Yellow → Orange → Red)*
2. **Remaining Shelf Life (`Remaining_Hours`)**
3. **Internal Temperature (`°C`)**
4. **Internal Humidity (`% RH`)**
5. **Headspace Gas (`ppm`)**
6. **Fan Speed (`% PWM`)**
7. **Water Pump Status (`ON / OFF`)**

| Freshness Grade | Predicted Remaining Shelf Life (`Remaining_Hours`) | TFT Display Color Theme / Badge | Recommended Farmer / Logistics Action |
| :---: | :---: | :---: | :--- |
| **Grade A** | **`≥ 48 hours`** | 🟢 Green Screen Badge | Peak green/firm freshness — safe for long-distance wholesale transit |
| **Grade B** | **`24 – 47.9 hours`** | 🟡 Yellow Screen Badge | Mid-shelf life — prioritize distribution / retail display soon |
| **Grade C** | **`8 – 23.9 hours`** | 🟠 Orange Screen Badge | Rapid ripening window (Urgent) — sell immediately at local market |
| **Grade D** | **`< 8 hours`** | 🔴 Red Screen Badge | High spoilage / overripe risk — sort out immediately |

![ESP32 Predicted Shelf Life & Fruit Grade Over Time — AgroCool vs. Ambient](figures/grade_determination_trajectory.png)

---

## 2. Ethylene Control Without a Chemical Scrubber: Active Gas-Triggered Fan-Purge Override

In our earlier design iteration, a passive **KMnO₄–biochar scrubber cartridge** was considered to absorb ethylene. During physical fabrication and bench evaluation, however, the chemical scrubber proved impractical to complete and maintain reliably, so it was **completely removed from the prototype** and replaced by **ESP32-controlled active airflow purging**:

1. **Direct, Unmasked Headspace Sensing (Zero Masking Bias):**
   - Without a chemical scrubber absorbing gas near one wall, the centrally mounted **MQ-135** sensor reads **true, unmasked headspace ethylene / VOC concentration** rising directly through the banana stack.
   - This eliminates chemical scrubber saturation drift and sensor-masking bias in the freshness grading model.
2. **Closed-Loop Ethylene Fan-Purge Override (Hysteresis Control):**
   - **Normal Cooling Mode (ML Optimal):** Under normal low-gas conditions, the ESP32 runs the `8025` fan at the **ML-optimized Eco-Fan PWM** (`55–65%`, minimizing chamber temperature and battery power).
   - **High-Ethylene Purge Mode:** Whenever the MQ-135 reading reaches the **high-ethylene trigger threshold (`Gas ≥ 250 ppm`, `GAS_PURGE_ON_PPM`)**, the ESP32 overrides the Eco-Fan setpoint and **boosts fan PWM to `≥ 85–100%`** (`GAS_PURGE_MIN_FAN_PCT = 85%`) to actively flush stagnant ethylene gas out through the chamber exhaust relief vent.
   - **Automatic Fallback to ML Cooling:** Once the purged headspace concentration drops to or below the **lower safe reset threshold (`Gas ≤ 180 ppm`, `GAS_PURGE_OFF_PPM`)**, the ESP32 smoothly hands fan control back to the **ML optimal cooling PWM** — using a **`70 ppm` hysteresis deadband** (`180–250 ppm`) to prevent rapid fan speed oscillation.

### Airflow & Control Architecture

```mermaid
flowchart LR
    FLOOR["Porous Under-Plate<br/>Chilled Air Rising Upward"] --> FRUIT["Packed Banana Stack<br/>(7.5 kg Full Load)"]
    FRUIT -->|"Unmasked Rising Plume"| GAS["MQ-135 Gas Sensor (Center-Top)<br/>Direct Headspace Ethylene/VOC Read"]
    GAS --> ESP["ESP32 Edge Controller<br/>Temp + RH + Gas + Thermal_Hours"]
    ESP -->|"Gas ≥ 250 ppm"| PURGE["High-Speed Fan Purge Mode<br/>Boosts Fan to ≥ 85–100% PWM"]
    ESP -->|"Gas ≤ 180 ppm (70 ppm deadband)"| MLFAN["Fallback to ML Eco-Fan PWM<br/>(55–65% Optimal Cool Air)"]
    ESP --> GRADE["Unbiased Grade A–D<br/>(2.4-inch SPI TFT Display)"]
```

---

## 3. What If Banana Size or Cultivar Is Different?

### 3.1 Current Prototype Scope (Single-Cultivar Standardization)
Because different Malaysian banana cultivars vary widely in peel thickness, size, and respiration rate (for example, small thin-skinned *Pisang Emas* ripens faster than larger *Pisang Berangan* or thick-skinned *Cavendish*), and because we have limited time within our prototype sprint, **we intentionally standardize our bench-trial data collection and ML training on ONE local cultivar: green *Pisang Berangan***.

### 3.2 Theoretical & Scalable Engineering Solutions for Mixed Sizes / Future Cultivars
When AgroCool scales beyond the prototype to multiple banana sizes, cultivars, or mixed-maturity crates, four lightweight mechanisms solve the ripening-rate variation without changing hardware:

| Challenge | Theoretical / Engineering Solution | Why It Works on a Low-Cost ESP32 |
| :--- | :--- | :--- |
| **Different Banana Cultivars / Sizes** (*Pisang Emas* vs. *Berangan* vs. *Cavendish*) | **ESP32 Cultivar Weight Presets (`< 100 bytes` each):** Train a separate 5-weight Ridge vector per cultivar and let the farmer pick the cultivar preset via 1 button / app toggle when loading the crate. | Each model is only `5` floating-point numbers (`20 bytes`) — an ESP32 can easily store `20+` crop/cultivar presets offline. |
| **Different Load Weights (`2.5` vs. `7.5 kg`) & Size Baselines** | **Baseline-Subtracted `ΔGas` & Rate-of-Rise (`ΔGas / Δt`):** Subtract the crate's first-hour baseline (`Gas₀`) so the model tracks **relative emission surge** (`ΔGas = Gas_now − Gas₀`) and **slope**, plus include `produce_kg` as an optional input feature. | Eliminates raw ppm offset differences caused by smaller fruit or half-filled boxes; detects the climacteric spike universally. |
| **Batch-to-Batch Biological Variation** | **Group-Validated Multi-Batch Training (`GroupShuffleSplit` by `BatchID`):** Already implemented in [`ml/train_model.py`](../ml/train_model.py) — validates on completely *unseen* banana batches across mixed hand sizes. | Forces Ridge regression to learn general temperature-humidity-gas aging trends instead of memorizing one bunch. |
| **Mixed Maturity Inside One Box ("One Ripe Hand")** | **Early Spike Alert + Active Gas-Triggered Fan Purge:** One early-ripening banana creates a localized ethylene spike that triggers an immediate high-speed fan purge to blow ethylene out of the crate (plus an early Grade B/C warning on the TFT display), then falls back to ML optimal cooling PWM once flushed. | Protects neighboring green hands from autocatalytic ripening without needing consumable chemical scrubbers, while alerting the farmer to sort out the ripe hand early. |

---

## 4. Full End-to-End Grade Determination Pipeline & Governing Equations

![Edge AI Freshness Grading Pipeline — 4-Stage Offline ESP32 Architecture](figures/grade_pipeline_architecture.png)

```mermaid
flowchart TD
    S1["1. Bench Trial Data Collection (Single Cultivar: Pisang Berangan)<br/>Log Temp, RH, Unmasked Gas (Scrubber-Free) + True Hours-to-Spoilage"] --> S2["2. Physics Feature Engineering<br/>Compute Arrhenius Q10 Decay & Cumulative Thermal_Hours = Σ (Temp × Δt)"]
    S2 --> S3["3. Offline ML Training on Laptop (ml/train_model.py)<br/>StandardScaler + Ridge Regression (L2 α=1.0) · GroupShuffleSplit by BatchID"]
    S3 --> S4["4. Unscale to Raw-Sensor C++ Weights<br/>Export 5 floats: bias, w_temp, w_rh, w_gas, w_thermal (< 100 bytes)"]
    S4 --> S5["5. Offline ESP32 Edge Inference (Every 5–15 min, < 0.1 ms)<br/>Read AHT20 (I²C) + MQ-135 (ADC) -> Persist Thermal_Hours in NVS Flash<br/>If Gas ≥ Purge High -> Boost Fan Speed; Else Fallback to ML Optimal Cooling PWM"]
    S5 --> S6["6. Piecewise Grade Classifier (A / B / C / D)<br/>Update 2.4-Inch SPI TFT Color Display (7 Params: Grade A–D Green→Red,<br/>Remaining Hours, Internal Temp, RH, Gas, Fan Speed & Pump ON/OFF)"]
```

### 4.1 Governing Equations *(Current Baseline Model — To Be Calibrated With Real Pisang Berangan Trial Data)*

> [!NOTE]
> **Placeholder Baseline Notice:** The numerical Ridge weights in **Equation (4)** below are fitted to our current physics-synthetic baseline dataset (`n = 2,680` hourly points across `30` simulated batches in [`ml/train_model.py`](../ml/train_model.py), test `R² = 0.9474`, `MAE = 5.34 h`). Once our real *Pisang Berangan* bench-trial CSV is collected, we will re-run `python ml/train_model.py --data data/pisang_berangan_trial.csv` to drop the exact real-world weights into the identical equation structure below.

#### Equation 1 — Arrhenius / $Q_{10}$ Biological Respiration & Decay Scaling
Tropical climacteric produce (bananas) accelerates respiration and ripening exponentially with temperature ($Q_{10} \approx 2.1$, reference $T_{\text{ref}} = 20\text{ °C}$):

$$k(T) = k_{20} \cdot Q_{10}^{\frac{T - 20}{10}} = k_{20} \cdot 2.1^{\frac{T - 20}{10}}$$

*(Equivalent to the Arrhenius law $k(T) = A \exp(-E_a / R T_K)$; cooling bananas from `33 °C` down to `26.4 °C` reduces the biological decay rate by **`~39%`**.)*

#### Equation 2 — Cumulative Thermal Dose (`Thermal_Hours`) Tracked on ESP32
At each 15-minute sensor interval ($\Delta t = 0.25\text{ h}$), the ESP32 updates the batch's cumulative heat age:

$$\text{Thermal\_Hours}(t) = \sum_{i=1}^{N} T_i \cdot \Delta t_i \quad [\text{°C}\cdot\text{h}]$$

#### Equation 3 — Gas-Triggered Fan-Purge Override With Hysteresis (`firmware/ml_export/model_weights.h`, `agrocool-ml-v1.1-gas-purge`)
Instead of a consumable KMnO₄ scrubber, the ESP32 actively flushes elevated ethylene using a two-threshold hysteresis override (`70 ppm` deadband) on top of the ML optimal cooling fan speed (`Fan_ML`):

$$\text{Fan\_PWM}(t) = \begin{cases}
\max\!\big(85\%,\;\text{Fan\_ML}(t)\big)\;\;[\text{up to } 100\%] & \text{if } \text{Gas}(t) \ge 250\text{ ppm} \\
\text{Fan\_ML}(T, \text{RH}, \text{Gas}) & \text{if } \text{Gas}(t) \le 180\text{ ppm} \\
\text{hold previous purge state} & \text{if } 180\text{ ppm} < \text{Gas}(t) < 250\text{ ppm}
\end{cases}$$

*(Implemented in `firmware/ml_export/model_weights.h` as `GAS_PURGE_ON_PPM = 250.0f`, `GAS_PURGE_OFF_PPM = 180.0f`, and `GAS_PURGE_MIN_FAN_PCT = 85`: once high-speed airflow blows ethylene out of the chamber to `≤ 180 ppm`, fan control automatically falls back to the ML Ridge cooling PWM curve for optimal cold-air delivery.)*

#### Equation 4 — Offline ESP32 Ridge Regression Shelf-Life Formula
Raw-space unscaled linear equation executed directly in ESP32 C++ (`ml/train_model.py` baseline weights — will be updated after real *Pisang Berangan* trial):

$$\widehat{\text{Remaining\_Hours}} = \max\!\Big(0,\; b + w_T \cdot \text{Temp} + w_{RH} \cdot \text{RH} + w_G \cdot \text{Gas} + w_{TH} \cdot \text{Thermal\_Hours}\Big)$$

**Current Baseline Weights (Synthetic Trial · `R² = 0.9474`, `MAE = 5.34 h`):**

$$\widehat{\text{Remaining\_Hours}} = \max\!\Big(0,\; 238.8457 - 4.6948\,\text{Temp} - 0.1264\,\text{RH} - 0.0166\,\text{Gas} - 0.031398\,\text{Thermal\_Hours}\Big)$$

*(Training objective solved on laptop via L2-regularized Ridge Regression on standardized features $z_j = (x_j - \mu_j)/\sigma_j$ with $\alpha = 1.0$: $\min_{\mathbf{w}, b} \sum_{i=1}^{n}(y_i - \hat{y}_i)^2 + \alpha\|\mathbf{w}\|_2^2$, then unscaled via $w_{\text{raw}, j} = w_j / \sigma_j$ so the ESP32 does not even need a scaler step!)*

#### Equation 5 — Piecewise Freshness Grade Classifier
The ESP32 converts $\widehat{\text{Remaining\_Hours}}$ directly into the farmer-facing fruit grade:

$$\text{Grade} = \begin{cases}
\mathbf{A}\;(\text{Green TFT Badge}) & \text{if } \widehat{\text{Remaining\_Hours}} \ge 48\text{ h} \\
\mathbf{B}\;(\text{Yellow TFT Badge}) & \text{if } 24\text{ h} \le \widehat{\text{Remaining\_Hours}} < 48\text{ h} \\
\mathbf{C}\;(\text{Orange TFT Badge}) & \text{if } 8\text{ h} \le \widehat{\text{Remaining\_Hours}} < 24\text{ h} \\
\mathbf{D}\;(\text{Red TFT Badge}) & \text{if } \widehat{\text{Remaining\_Hours}} < 8\text{ h}
\end{cases}$$

---

### 4.2 How to Swap in Real *Pisang Berangan* Trial Data Later
1. Export your real ESP32 bench-trial CSV with columns: `BatchID, Temp, RH, Gas, Thermal_Hours, Remaining_Hours`.
2. Run:
   ```bash
   python ml/export_to_esp32.py --data data/pisang_berangan_trial.csv
   ```
3. Copy the newly generated [`firmware/ml_export/model_weights.h`](../firmware/ml_export/model_weights.h) directly into your ESP32 firmware and replace the placeholder coefficients in **Equation 4** above — zero code architecture changes required!
