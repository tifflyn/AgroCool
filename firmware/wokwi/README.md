# AgroCool Bio-Vault — Updated Wokwi ESP32 Simulation (v1.1)

This folder contains the updated, runnable Wokwi simulation matching the final AgroCool Bio-Vault electronics architecture (replacing the early OLED + 3-LED prototype).

## Included Components
- **ESP32 DevKit V4** running `agrocool-ml-v1.1-gas-purge` offline Ridge + Arrhenius inference
- **2.4-inch SPI TFT (`wokwi-ili9341`, 240×320)** displaying all **10 live parameters**
- **Internal & External Temp/RH sensors** (`dht_in` on GPIO 21, `dht_out` on GPIO 22; AHT20 on physical hardware)
- **MQ-135 Gas potentiometer** (GPIO 34) — turn above `250 ppm` to trigger **Ethylene Gas-Purge Override (`≥85%` Fan PWM)**
- **1S/4S Battery (`GPIO 35`) & Solar 6V (`GPIO 32`) potentiometers** — toggle live `CHG`/`OFF` status
- **Actuator Indicators**: Cyan LED = Fan PWM (`GPIO 25`), Green LED = Water Pump ON/OFF (`GPIO 4`, hard cutoff at `RH ≥ 92%`), Orange LED = Gas-Purge Active (`GPIO 26`)

## How to Run Live on Wokwi
1. Open https://wokwi.com/projects/new/esp32
2. Paste `sketch.ino` into the `sketch.ino` tab, `diagram.json` into the `diagram.json` tab, and `libraries.txt` into the Library Manager (`libraries.txt` tab).
3. Click **Start Simulation (▶)** — adjust the DHT22 sliders and potentiometers to watch the 10-parameter TFT, Fan PWM, Gas-Purge, and 92% RH Pump safety cutoff react in real time.
