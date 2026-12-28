# ❄️ AgroCool Bio-vault — 40L Smart Produce Cooler & Offline Edge-AI Digital Twin

**Team Name:** NOT A FRIDGE (`GSC26-055`)  
**Challenge Area:** Global Sustainability Challenge (GSC) 2026–2027 — Climate Change Adaptation & Resilience (Food)  
**Institution:** Universiti Teknologi Malaysia (UTM)  
**Academic Advisor:** Dr. Muhammad Zulhilmi bin Ahmad  
**Live Web App (HTML · Mobile & Web Bluetooth Ready):** [https://agrocool-biovault.pages.dev](https://agrocool-biovault.pages.dev)  
**Live Streamlit Dashboard:** [https://agrocool-ver1.streamlit.app/](https://agrocool-ver1.streamlit.app/)

---

## 🎯 System Architecture Overview

Smallholder fruit and vegetable farmers in tropical Malaysia face **>32 °C** afternoon heat, high humidity, and an **86% cold-storage deficit**, causing **20–50% post-harvest produce spoilage** and distress-sale revenue losses.

**AgroCool Bio-vault** combines a solar-powered insulated evaporative cooling crate with an **offline ESP32 Edge-AI digital twin** that predicts remaining Grade-A shelf life (`Remaining_Hours`) locally without cloud dependency:

1. **Mechanical & Thermal Cooling Core (40L Prototype):**
   * **470 × 330 × 300 mm** insulated crate (**33 mm composite walls & floor**: `5 mm` XPE Al-foil + `25 mm` coconut coir + `3 mm` coroplast; **`3 mm` PP lid + `5 mm` XPE Al-foil**) with dual **6V 5W solar panels** on the lid.
   * **21-plate (`10W / 10D`) M-Cycle sub-wet-bulb evaporative cooler** (`240 × 200 mm`, `3.0 mm` gap, `81.0 mm` stack depth, `0.96 m²` wetted area) designed for tropical baselines (Johor: `33.0 °C`, `58–65% RH`, `7.5 kg` *Pisang Berangan* payload).
2. **Active Fan Ethylene Gas-Purge Control:**
   * ML-driven active ventilation using the MQ-135 gas sensor: when headspace ethylene/VOC reaches **≥ 250 ppm**, the ESP32 boosts fan PWM to **≥ 85–100%** to purge accumulated gas, then smoothly returns to optimal cooling speed once gas drops to **≤ 180 ppm** (70 ppm hysteresis deadband).
3. **Offline Edge-AI Freshness Loop (ESP32):**
   * Reads chamber temperature, relative humidity, and volatile spoilage gas every **15 minutes**, accumulates `Thermal_Hours` in internal flash (`Preferences.h`), runs a lightweight Ridge Regression formula locally, and surfaces **10 live parameters** on a customizable **2.4-inch SPI TFT color display (`240 × 320`)**: (1) color-coded Freshness Grade A–D (Green → Red), (2) Remaining Shelf Life (`h`), (3) Internal Temperature (`°C`), (4) Internal Humidity (`% RH`), (5) Headspace Gas (`ppm`), (6) Fan Speed (`% PWM`), (7) Water Pump Status (`ON/OFF`), (8) ESP32 Battery Level (`1S`, `%`), (9) Fan & Water Pump Battery Level (`4S`, `%`), and (10) Solar Battery Level (`%`) with live Charging Status (`CHG` when charging / `OFF` when not charging).

---

## 📁 Repository Layout

```text
AgroCool-main/
├── .agents/skills/        # Local agent skill references
├── data/                  # Bench-trial .csv or .json produce datasets
│   ├── sample_trial.csv   # Sample CSV dataset (replace with real trial logs)
│   └── sample_trial.json  # Sample JSON dataset (replace with real trial logs)
├── firmware/
│   ├── platformio.ini     # PlatformIO ESP32 Dev Module config & libraries
│   └── src/               # Reserved for ESP32 firmware (main.cpp)
├── ml/
│   └── train_model.py     # Leakage-free Ridge Regression trainer (.csv & .json)
├── agrocool_sim.py        # Interactive Streamlit + Plotly 3D thermal simulator
├── dashboard.py           # Farmer Monitoring & ROI Web Dashboard (Streamlit)
├── web_app/               # Standalone responsive HTML/JS web app (Cloudflare Pages + Web Bluetooth)
├── requirements.txt       # Python dependencies for local & Streamlit Cloud deploy
├── .gitignore
└── README.md
```

---

## 🔌 ESP32 Hardware Pinout & Wiring

Target board: **Espressif ESP32 Dev Module** (PlatformIO, Arduino framework, `115200` baud).

| Component | Interface | ESP32 Pin(s) | Power / Notes |
| :--- | :--- | :--- | :--- |
| **AHT20** (Temp & RH) | I²C | `GPIO 21` (SDA), `GPIO 22` (SCL) | `3.3V` — shared I²C bus |
| **2.4-inch SPI TFT Display** (`240 × 320`) | SPI | SPI bus (`CS`, `DC`, `RST`, `SCK`, `MOSI`) | Customizable color HMI showing **10 live parameters**: Grade A–D (Green → Red), remaining hours, internal temp, RH, gas, fan PWM, water pump ON/OFF, `1S` ESP32 battery (`%`), `4S` fan/pump battery (`%`), and solar battery (`%`) with `CHG`/`OFF` status |
| **MQ-135** (Spoilage Gas) | Analog (ADC) | `GPIO 34` | Powered at `5V`; route analog output through a **1 kΩ + 2 kΩ voltage divider** to stay within ESP32's `3.3V` ADC limit |
| **Flash Storage** | Internal NVS | `Preferences.h` | Persists cumulative `thermalHours` across solar/power resets (send `R` over Serial to reset between batches) |

---

## 🧠 Offline ML Pipeline (`ml/train_model.py`)

`ml/train_model.py` trains a leakage-free **Ridge Regression** model split by `BatchID` (`GroupShuffleSplit`), scales features strictly on training batches (`StandardScaler`), and unscales the learned parameters back to raw sensor units for direct copy-paste into [`firmware/src/main.cpp`](firmware/src/main.cpp).

### Required Dataset Columns
Every `.csv` or `.json` dataset must contain these 6 columns:
`BatchID`, `Temp`, `RH`, `Gas`, `Thermal_Hours`, `Remaining_Hours`

*(Legacy column names `GasPPM` and `ThermalHours` are also mapped automatically if present.)*

### Running the Training Script

```powershell
# 1. Run with built-in synthetic demo data
python ml/train_model.py

# 2. Train on the sample (or real) CSV bench-trial log
python ml/train_model.py --data data/sample_trial.csv

# 3. Train on a JSON file (flat record array OR nested ThingSpeak/Firebase export)
python ml/train_model.py --data data/sample_trial.json
```

Copy the 5 printed C++ constants (`BIAS`, `W_TEMP`, `W_RH`, `W_GAS`, `W_THERMAL`) directly into section 3 of `firmware/src/main.cpp` and flash via PlatformIO:

```powershell
cd firmware
pio run --target upload
pio device monitor
```

---

## ☁️ Live Supabase Backend (`public.readings` + ESP32 Edge Function)

`dashboard.py` connects out-of-the-box to the **AgroCool** Supabase project (`https://dqsbyampdopmislvhqwf.supabase.co`) using a strictly **read-only** publishable key enforced by Postgres Row-Level Security ([`supabase/schema.sql`](supabase/schema.sql)), and automatically falls back to `data/sample_trial.json` if offline.

### Pushing Live Readings from the ESP32
To keep database secret keys off the microcontroller, ESP32 writes go through the [`ingest-reading`](supabase/functions/ingest-reading/index.ts) Supabase Edge Function:

1. **Set a device token once** in [Supabase Dashboard → Edge Functions → Secrets](https://supabase.com/dashboard/project/dqsbyampdopmislvhqwf/functions/secrets):
   * Name: `ESP32_INGEST_TOKEN`
   * Value: any strong token string shared only with your ESP32 firmware.
2. **POST readings every 15 minutes** (whenever Wi-Fi/hotspot is available) to:
   `https://dqsbyampdopmislvhqwf.supabase.co/functions/v1/ingest-reading`

```powershell
# Quick test from PowerShell / terminal
curl -X POST "https://dqsbyampdopmislvhqwf.supabase.co/functions/v1/ingest-reading" `
  -H "Content-Type: application/json" `
  -H "x-device-token: <YOUR_ESP32_INGEST_TOKEN>" `
  -d '{\"crate_id\":\"crate-01\",\"batch_id\":\"LIVE_Crate01\",\"temp\":23.8,\"rh\":88.0,\"gas\":134.0,\"thermal_hours\":217.7}'
```

---

## 🚀 Running the Web Apps Locally & Deploying Free on Streamlit Cloud

### Prerequisites
* **Python 3.10+**

### Setup (Windows PowerShell)
```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

*(On macOS/Linux, activate with `source .venv/bin/activate`.)*

### Launch Locally
```powershell
# 1. Farmer Monitoring & ROI Dashboard (phone-friendly web app)
streamlit run dashboard.py

# 2. 3D Thermal & Airflow Engineering Simulator
streamlit run agrocool_sim.py
```

### Deploy `dashboard.py` for Free (Public Phone Link via Streamlit Community Cloud)
**Live App:** [https://agrocool-ver1.streamlit.app/](https://agrocool-ver1.streamlit.app/)

1. Push this repository (including `dashboard.py`, `ui/`, `requirements.txt`, `ml/train_model.py`, and `data/`) to GitHub.
2. Go to [share.streamlit.io](https://share.streamlit.io) and sign in with your GitHub account.
3. Click **Create app** → choose your GitHub repository and branch → set **Main file path** to `dashboard.py` → click **Deploy!**.
4. Share the public URL ([https://agrocool-ver1.streamlit.app/](https://agrocool-ver1.streamlit.app/)) or turn it into a QR code so anyone can open it on their phone without installing or running any code.

---

## 👥 Interdisciplinary Team (UTM)

| Member | Faculty | Core Role & Responsibilities |
| :--- | :--- | :--- |
| **Tong Guan Xin** | FKT *(Chemical & Energy Eng.)* | M-Cycle heat exchanger sizing, thermodynamic equations, bacterial cellulose hydrogel cultivation, KMnO₄ biochar scrubber & Chitosan–ZnO synthesis. |
| **Danesh Vijayendiran** | FKT *(Chemical & Energy Eng.)* | Crate insulation assembly, water reservoir drip rate calibration, bench-scale thermal & produce weight-loss trials. |
| **Tan Yu Jin** | FKE *(Electrical & Electronic Eng.)* | ESP32 hardware circuit design, sensor integration, solar + `1S`/`4S` battery power management, and 2.4-inch SPI TFT (10-parameter) display firmware. |
| **Tey Xin Yi** | FC *(Computing)* | Interactive 3D Thermal & Airflow Digital Twin (`Streamlit` + `Plotly`), thermodynamic simulation engine, repository & documentation. |
| **Tan Hui Shan** | FC *(Computing)* | Machine Learning shelf-life prediction pipeline (`Ridge` regression), feature scaling, and exporting unscaled C++ weights for ESP32 edge inference. |

---

## 🎮 How to Use the 3D Simulation Controls (`agrocool_sim.py`)

1. **Set Tropical Field Conditions (Sidebar Top):** Adjust **External Ambient Temp (°C)** and **External Ambient Humidity (%RH)** to simulate Malaysian morning, afternoon, or open-lorry conditions.
2. **Test M-Cycle Air Split (λ) & Fan Speeds:**
   * Switch between **`1:1` (Balanced)**, **`1:2` (Sub-WB Boost)**, and **`1:3` (Max Dew-Point Push)** to observe the trade-off between sub-wet-bulb temperature drop and 2.5L water tank consumption.
   * Adjust the **Rear M-Cycle Intake Fans** and **Inline Scrubber-Mounted Fan** sliders to see how internal air mixing eliminates hot spots near the far wall.
3. **Compare Produce Load Modes:** Toggle between **Low Load (`6 kg`)** and **Full Crate (`32 kg`)** to inspect how crop respiration heat affects internal temperature and Grade-A shelf life.
4. **Inspect the 3D Crate:** Click and drag on the 3D model to rotate it, scroll to zoom into the internal sensors (`P1–P5`), or toggle **Raise Lid** to inspect the M-Cycle core and inline KMnO₄ scrubber.
