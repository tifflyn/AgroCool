# ❄️ AgroCool Bio-vault — 3D Thermal & Edge-AI Digital Twin

**Team Name:** NOT A FRIDGE (`GSC26-055`)  
**Challenge Area:** Global Sustainability Challenge (GSC) 2026–2027 — Climate Change Adaptation & Resilience (Food)  
**Institution:** Universiti Teknologi Malaysia (UTM)  
**Academic Advisor:** Dr. Muhammad Zulhilmi bin Ahmad

---

## 🎯 Project Goal

Smallholder fruit and vegetable farmers in tropical Malaysia face **>32°C** afternoon heat, high humidity, and an **86% cold-storage deficit**, leading to **20–50% post-harvest produce spoilage** and **30–50% revenue losses** from same-day distress sales.

**AgroCool Bio-vault** is an off-grid, solar-assisted insulated cooling crate (`685 × 485 × 410 mm`) engineered to:
* **Pull internal storage temperatures into the 22–26°C target band** at **85–90% RH** without grid electricity or chemical refrigerants.
* **Extend Grade-A shelf life by over 72 hours** and cut farm-gate spoilage by up to **40%** using an **8-plate counterflow Maisotsenko-cycle (M-Cycle) cooling core**, **bacterial cellulose cooling pads**, a **palm-biochar KMnO₄ ethylene scrubber**, and **Chitosan–ZnO antifungal wall linings**.
* **Provide real-time on-crate freshness guidance (`Grade A–D`)** via an ESP32 sensor node running a lightweight, physics-informed Edge-AI Digital Twin.

---

## 👥 Interdisciplinary Team & Task Distribution

Our 5-member multidisciplinary team spans three faculties at UTM:

| Member | Faculty | Core Role & Responsibilities |
| :--- | :--- | :--- |
| **Tong Guan Xin** | FKT *(Chemical & Energy Eng.)* | M-Cycle heat exchanger sizing, thermodynamic equations, bacterial cellulose hydrogel cultivation, KMnO₄ biochar scrubber & Chitosan–ZnO synthesis. |
| **Danesh Vijayendiran** | FKT *(Chemical & Energy Eng.)* | Crate insulation assembly (`685 × 485 × 410 mm`), water reservoir drip rate calibration, bench-scale thermal & produce weight-loss trials. |
| **Tan Yu Jin** | FKE *(Electrical & Electronic Eng.)* | ESP32 hardware circuit design, DHT22/SGP30 sensor integration, 12W solar + battery power management, OLED & Grade A–D LED display firmware (`Wokwi` & physical prototype). |
| **Tey Xin Yi** | FC *(Computing)* | Interactive 3D Thermal & Airflow Digital Twin (`Streamlit` + `Plotly`), thermodynamic simulation engine, GitHub repository & technical documentation. |
| **Tan Hui Shan** | FC *(Computing)* | Machine Learning shelf-life prediction pipeline (`Ridge` regression + Arrhenius decay kinetics), feature scaling, and exporting unscaled weights (`BIAS`, `W_TEMP`, `W_RH`, `W_GAS`, `W_THERMAL`) for ESP32 edge inference. |

### 💻 Faculty of Computing (FC) Scope — Current & Future Roadmap

1. **Current Phase (3D Thermal & Airflow Simulation):**
   * Built a parametric 3D Digital Twin of the `685 × 485 × 410 mm` crate with real-time control levers for ambient temperature (**25–42°C**), ambient humidity (**40–95% RH**), M-Cycle air split ratio (**λ = 1:1, 1:2, or 1:3**), rear M-Cycle intake fans, inline scrubber-mounted circulation fan, water drip rate, and fruit load (`Low: 6 kg` vs. `Full: 32 kg`).
   * Visualizes internal 3D temperature stratification (translucent blue-to-red thermal cloud) and 5 virtual temperature probes to validate cooling feasibility before physical fabrication.
2. **Future Phase (Real-Trial ML Retraining & Edge Deployment):**
   * Replace synthetic training batches with real 15-minute interval bench-trial CSV logs (`Temp`, `RH`, `GasPPM`, `ThermalHours`, `Remaining_Hours`) collected from the ESP32 node.
   * Retrain and benchmark `Ridge` / `Random Forest` regressors coupled with empirical Arrhenius decay kinetics (`k = A · exp(-Ea / RT)`) across specific Malaysian crops.
   * Deploy updated inference weights onto the physical ESP32 microcontroller for offline on-crate Grade A–D shelf-life alerts.

---

## 🚀 How to Download and Run the 3D Simulation

### Prerequisites
* **Python 3.10+** installed on Windows, macOS, or Linux
* **Git** (or download the repository as a `.zip` file directly from GitHub)

### Step 1: Clone or Download the Repository
```bash
git clone [https://github.com/](https://github.com/)<your-username>/<your-repo-name>.git
cd <your-repo-name>
```
*(Alternatively, click the green **`<> Code`** button on GitHub → **`Download ZIP`**, extract the folder, and open a terminal inside it.)*

### Step 2: Create a Virtual Environment & Install Dependencies
**Windows (PowerShell):**
```powershell
python -m venv .venv
.venv\Scripts\activate
pip install streamlit plotly numpy pandas scikit-learn
```

**macOS / Linux:**
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install streamlit plotly numpy pandas scikit-learn
```

### Step 3: Launch the Interactive 3D Simulator
```bash
streamlit run agrocool_685_sim.py
```
A local web dashboard will open automatically in your browser (typically at `http://localhost:8501`).

---

## 🎮 How to Use the Simulation Controls

1. **Set Tropical Field Conditions (Sidebar Top):** Adjust **External Ambient Temp (°C)** and **External Ambient Humidity (%RH)** to simulate Malaysian morning, afternoon, or open-lorry conditions.
2. **Test M-Cycle Air Split (λ) & Fan Speeds:**
   * Switch between **`1:1` (Balanced)**, **`1:2` (Sub-WB Boost)**, and **`1:3` (Max Dew-Point Push)** to observe the trade-off between sub-wet-bulb temperature drop and 2.5L water tank consumption.
   * Adjust the **Rear M-Cycle Intake Fans** and **Inline Scrubber-Mounted Fan** sliders to see how internal air mixing eliminates hot spots near the far wall.
3. **Compare Produce Load Modes:** Toggle between **Low Load (`6 kg`)** and **Full Crate (`32 kg`)** to inspect how crop respiration heat affects internal temperature and Grade-A shelf life.
4. **Inspect the 3D Crate:** Click and drag on the 3D model to rotate it, scroll to zoom into the internal sensors (`P1–P5`), or toggle **Raise Lid** to inspect the M-Cycle core and inline KMnO₄ scrubber.
