<p align="center"><img src="docs/images/banner.svg" alt="AgroCool Bio-vault banner" width="100%"></p>

<p align="center">
  <a href="https://agrocool-biovault.pages.dev"><img src="https://img.shields.io/badge/▶_Try_the_Web_App-15803d?style=for-the-badge" alt="Web app"></a>
  <a href="https://agrocool-ver1.streamlit.app/"><img src="https://img.shields.io/badge/📊_Open_the_Dashboard-0b1f33?style=for-the-badge" alt="Dashboard"></a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/ESP32-Edge_AI-red" alt="ESP32">
  <img src="https://img.shields.io/badge/Solar-2×6V_5W-f5b301" alt="Solar">
  <img src="https://img.shields.io/badge/Internet-not_required_for_prediction-blue" alt="Offline">
  <img src="https://img.shields.io/badge/UTM-GSC_2026--2027-800000" alt="UTM">
</p>

> **A produce crate that cools with water, runs on the sun, and tells the farmer when to sell.**
> Global Sustainability Challenge 2026–2027 · Climate Change Adaptation & Resilience (Food) · Advisor: Dr. Muhammad Zulhilmi bin Ahmad

**Jump to:** [Problem](#-the-problem) · [Prototype](#-meet-the-prototype) · [Cooling](#️-how-it-cools) · [Edge AI](#-how-it-thinks) · [Dashboard](#-what-the-farmer-sees) · [Build it](#-build-and-run) · [Team](#-the-team)

---

## 🌡️ The Problem

| 🔥 Heat | ❄️ Cold-storage deficit | 🍌 Post-harvest loss |
| :---: | :---: | :---: |
| **> 32 °C** | **86%** | **20–50%** |
| tropical afternoons | reported storage gap | of produce spoiled |

```mermaid
flowchart LR
    A[🌾 Harvest] --> B[🔥 Heat and no cold storage] --> C[🍌 Fast ripening] --> D[💸 Distress sale]
    B -. AgroCool intervenes .-> E[❄️ Cool] --> F[🧠 Predict] --> G[💰 Sell on time]
```

---

## 📦 Meet the Prototype

<p align="center"><img src="docs/images/prototype-isometric.png" alt="Labelled isometric view of the AgroCool prototype" width="90%"></p>

| Spec | Value |
| :--- | :--- |
| Crate size | 470 × 330 × 300 mm (40 L prototype) |
| Design payload | 7.5 kg *Pisang Berangan* |
| Design climate | Johor, 33.0 °C, 58–65% RH |
| Cooling core | 21 plates (10 wet / 10 dry), 240 × 200 mm, 3.0 mm gap, 81.0 mm stack, 0.96 m² wetted area |
| Power | Two 6 V 5 W solar panels, 1S (controller) and 4S (fan and pump) batteries |

### 🧱 A 33 mm wall that works as a heat shield

```mermaid
flowchart LR
    O([☀️ Outside heat]) --> A[Al-foil XPE<br/>5 mm<br/>reflects] --> B[Coconut coir<br/>25 mm<br/>insulates] --> C[Coroplast<br/>3 mm<br/>lines] --> I([❄️ Produce])
    style B fill:#a16207,color:#fff
```

The **lid** uses 3 mm PP with 5 mm Al-foil XPE. Coconut coir turns an agricultural by-product into the thickest insulation layer.

---

## 💨 How It Cools

The **M-Cycle** (Maisotsenko cycle) cooler splits the air. One stream evaporates water and carries heat away, which cools a second stream **without adding moisture to it**.

```mermaid
flowchart LR
    IN[Warm supply air] --> DRY[Dry channels<br/>air is pre-cooled]
    DRY --> SPLIT{Air split λ}
    SPLIT -->|product air| BOX[🍌 Produce chamber]
    SPLIT -->|working air| WET[Wet channels<br/>water evaporates]
    WET --> OUT[Exhaust heat out]
    WET -. absorbs heat through plate .-> DRY
    TANK[(PET reservoir<br/>2.5 L)] --> PIPE[LDPE microtubes<br/>and water plenum] --> WET
```

### 📈 Why humidity matters

Wet-bulb temperature is the limit for ordinary evaporative cooling. An M-Cycle aims to go **below** it, toward the dew point.

```mermaid
xychart-beta
    title "Theoretical wet-bulb temperature at 33 °C ambient"
    x-axis "Relative humidity (%)" [40, 50, 58, 65, 70, 80, 90]
    y-axis "°C" 20 --> 34
    bar [22.9, 24.9, 26.3, 27.6, 28.4, 30.0, 31.6]
```

<sub>Calculated with the Stull (2011) approximation. These are theoretical values, not prototype measurements.</sub>

---

## 🧠 How It Thinks

Every **15 minutes** the ESP32 reads the chamber and estimates remaining Grade-A shelf life **on the device**.

```mermaid
flowchart LR
    subgraph Sense
      T[AHT20<br/>temp and RH]
      G[MQ-135<br/>gas / VOC]
      H[(Flash<br/>thermal hours)]
    end
    subgraph Decide[ESP32, offline]
      M[Ridge Regression]
    end
    subgraph Act
      S[TFT screen<br/>grade and hours]
      F[Fan control]
      P[Water pump]
    end
    T --> M
    G --> M
    H --> M
    M --> S
    G --> F
    T --> P
    M -. when Wi-Fi is available .-> C[(Supabase)] --> W[Web dashboard]
```

### 🌀 Smart gas purge

```mermaid
stateDiagram-v2
    direction LR
    Cooling: Optimal cooling speed
    Purge: Purge mode, fan 85–100%
    [*] --> Cooling
    Cooling --> Purge: gas ≥ 250 ppm
    Purge --> Cooling: gas ≤ 180 ppm
```

The 70 ppm gap (hysteresis) stops the fan from rapidly switching on and off.

### 📟 Ten live readings on a 2.4" colour screen

| Produce | Chamber | Machine | Energy |
| :--- | :--- | :--- | :--- |
| Freshness grade A–D | Temperature (°C) | Fan speed (% PWM) | ESP32 battery, 1S (%) |
| Shelf life left (h) | Humidity (% RH) | Pump ON/OFF | Fan and pump battery, 4S (%) |
| | Gas (ppm) | | Solar battery (%) with CHG/OFF |

---

## 📱 What the Farmer Sees

One screen, one decision: **sell now or hold?**

<p align="center"><img src="docs/images/dashboard-farmer.png" alt="Farmer dashboard showing Grade A and about 77 hours left" width="95%"></p>
<p align="center"><sub>Dashboard view for Crate 01, 7.5 kg banana batch.</sub></p>

```mermaid
flowchart LR
    A["🟢 A · Fresh"] --> B["🟡 B · Peak"] --> C["🟠 C · Ripe"] --> D["🔴 D · Overripe"]
```

---

## 🛠 Build and Run

<details>
<summary><b>📁 Repository layout</b></summary>

```text
AgroCool-main/
├── .agents/skills/        # Local agent skill references
├── data/                  # sample_trial.csv / .json (replace with real trial logs)
├── docs/images/           # README images
├── firmware/
│   ├── platformio.ini     # ESP32 Dev Module config and libraries
│   └── src/               # Reserved for ESP32 firmware (main.cpp)
├── ml/train_model.py      # Leakage-free Ridge Regression trainer
├── supabase/              # Database schema and Edge Function
├── ui/                    # Dashboard UI
├── web_app/               # HTML/JS web app (Cloudflare Pages + Web Bluetooth)
├── agrocool_sim.py        # 3D thermal simulator (Streamlit + Plotly)
├── dashboard.py           # Farmer monitoring and ROI dashboard
└── requirements.txt
```
</details>

<details>
<summary><b>🔌 ESP32 pinout and wiring</b></summary>

Board: **Espressif ESP32 Dev Module** (PlatformIO, Arduino, `115200` baud)

| Component | Interface | Pins | Notes |
| :--- | :--- | :--- | :--- |
| AHT20 | I²C | `GPIO 21` (SDA), `GPIO 22` (SCL) | 3.3 V |
| 2.4" TFT (240 × 320) | SPI | `CS`, `DC`, `RST`, `SCK`, `MOSI` | Farmer display |
| MQ-135 | ADC | `GPIO 34` | Powered at 5 V; output through a 1 kΩ + 2 kΩ divider to protect the 3.3 V ADC |
| Flash | NVS | `Preferences.h` | Keeps `thermalHours` across power resets; send `R` over Serial to reset |
</details>

<details>
<summary><b>🤖 Train the model and flash the ESP32</b></summary>

The model is split by `BatchID` (`GroupShuffleSplit`), scaled on training batches only, then unscaled to raw sensor units for the firmware.

Required columns: `BatchID`, `Temp`, `RH`, `Gas`, `Thermal_Hours`, `Remaining_Hours` (legacy `GasPPM` and `ThermalHours` are mapped automatically).

```powershell
python ml/train_model.py                                  # synthetic demo data
python ml/train_model.py --data data/sample_trial.csv     # CSV
python ml/train_model.py --data data/sample_trial.json    # flat or ThingSpeak/Firebase JSON
```

Copy `BIAS`, `W_TEMP`, `W_RH`, `W_GAS`, `W_THERMAL` into section 3 of [`firmware/src/main.cpp`](firmware/src/main.cpp), then:

```powershell
cd firmware
pio run --target upload
pio device monitor
```
</details>

<details>
<summary><b>☁️ Supabase backend</b></summary>

`dashboard.py` reads `public.readings` with a **read-only** publishable key enforced by Row-Level Security ([`supabase/schema.sql`](supabase/schema.sql)), and falls back to `data/sample_trial.json` when offline. The ESP32 writes through the [`ingest-reading`](supabase/functions/ingest-reading/index.ts) Edge Function, so no secret database key is stored on the device.

1. In [Edge Function Secrets](https://supabase.com/dashboard/project/dqsbyampdopmislvhqwf/functions/secrets), set `ESP32_INGEST_TOKEN` to a strong token.
2. POST a reading every 15 minutes:

```powershell
curl -X POST "https://dqsbyampdopmislvhqwf.supabase.co/functions/v1/ingest-reading" `
  -H "Content-Type: application/json" `
  -H "x-device-token: <YOUR_ESP32_INGEST_TOKEN>" `
  -d '{\"crate_id\":\"crate-01\",\"batch_id\":\"LIVE_Crate01\",\"temp\":23.8,\"rh\":88.0,\"gas\":134.0,\"thermal_hours\":217.7}'
```
</details>

<details>
<summary><b>🚀 Run locally and deploy (Python 3.10+)</b></summary>

```powershell
python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
streamlit run dashboard.py      # farmer and ROI dashboard
streamlit run agrocool_sim.py   # 3D engineering simulator
```

To deploy free: push to GitHub, open [share.streamlit.io](https://share.streamlit.io), choose **Create app**, set the main file to `dashboard.py`, then **Deploy**.
</details>

<details>
<summary><b>🎮 3D simulator controls</b></summary>

1. **Field conditions:** set ambient temperature and humidity (morning, afternoon or open lorry).
2. **Air split λ:** compare `1:1` Balanced, `1:2` Sub-WB Boost and `1:3` Max Dew-Point Push against water use from the 2.5 L tank.
3. **Fans:** adjust rear intake and inline scrubber fans to remove hot spots.
4. **Load:** compare Low Load (6 kg) with Full Crate (32 kg).
5. **Inspect:** rotate and zoom the 3D crate, view sensors `P1–P5`, or raise the lid to see the core and KMnO₄ scrubber.
</details>

---

## 👥 The Team

**NOT A FRIDGE**: three disciplines, one crate.

| Member | Faculty | Role |
| :--- | :--- | :--- |
| ⚗️ **Tong Guan Xin** | FKT, Chemical & Energy Eng. | M-Cycle sizing, thermodynamics, bacterial cellulose hydrogel, KMnO₄ biochar scrubber, Chitosan–ZnO synthesis |
| 🧪 **Danesh Vijayendiran** | FKT, Chemical & Energy Eng. | Insulation assembly, drip-rate calibration, thermal and weight-loss trials |
| ⚡ **Tan Yu Jin** | FKE, Electrical & Electronic Eng. | ESP32 circuit, sensors, solar and battery management, TFT firmware |
| 🖥️ **Tey Xin Yi** | FC, Computing | 3D Thermal & Airflow Digital Twin, simulation engine, repository and documentation |
| 🤖 **Tan Hui Shan** | FC, Computing | Shelf-life ML pipeline, feature scaling, C++ weight export |

<p align="center"><b>Universiti Teknologi Malaysia</b><br><i>Chill the harvest, grow the profit.</i></p>
