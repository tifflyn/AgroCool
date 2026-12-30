import numpy as np
import pandas as pd
from sklearn.model_selection import GroupShuffleSplit
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import mean_absolute_error, r2_score

# --- 1. Generate Synthetic Data (Replace with pd.read_csv() later) ---
np.random.seed(42)
rows = []

for batch_id in range(30):
    base_temp = np.random.uniform(22.0, 36.0)
    base_rh = np.random.uniform(82.0, 92.0) if base_temp < 27 else np.random.uniform(55.0, 75.0)
    total_life_hrs = max(36.0, 150.0 - (base_temp - 20.0) * 6.5 + np.random.normal(0, 5))
    
    thermal_hours = 0.0
    for hr in range(int(total_life_hrs)):
        temp = base_temp + np.random.normal(0, 0.5)
        rh = np.clip(base_rh + np.random.normal(0, 1.5), 40, 99)
        thermal_hours += temp * 1.0
        
        progress = hr / total_life_hrs
        gas_ppm = 120 + (progress ** 2) * 750 + np.random.normal(0, 15)
        rem_hours = total_life_hrs - hr
        rows.append([batch_id, temp, rh, gas_ppm, thermal_hours, rem_hours])

df = pd.DataFrame(rows, columns=["BatchID", "Temp", "RH", "GasPPM", "ThermalHours", "Remaining_Hours"])

# --- 2. Split by BatchID (Prevents Time-Series Leakage) ---
X = df[["Temp", "RH", "GasPPM", "ThermalHours"]]
y = df["Remaining_Hours"]

gss = GroupShuffleSplit(n_splits=1, test_size=0.2, random_state=42)
train_idx, test_idx = next(gss.split(X, y, groups=df["BatchID"]))

# --- 3. Scale Features & Train Ridge ---
scaler = StandardScaler()
X_train_s = scaler.fit_transform(X.iloc[train_idx])
X_test_s = scaler.transform(X.iloc[test_idx])

model = Ridge(alpha=1.0)
model.fit(X_train_s, y.iloc[train_idx])

# --- 4. Unscale Weights Back to Raw Units for ESP32 ---
raw_coefs = model.coef_ / scaler.scale_
raw_intercept = model.intercept_ - np.sum(raw_coefs * scaler.mean_)

# --- 5. Evaluate on Unseen Batches ---
preds = np.clip(raw_intercept + X.iloc[test_idx].values @ raw_coefs, 0, None)
print(f"Unseen-Batch MAE: {mean_absolute_error(y.iloc[test_idx], preds):.2f} hours")
print(f"Unseen-Batch R²:  {r2_score(y.iloc[test_idx], preds):.3f}\n")

# --- 6. Export Weights for ESP32 (Arduino C++) ---
print("--- COPY & PASTE THESE INTO YOUR ESP32 sketch.ino ---")
print(f"const float BIAS = {raw_intercept:.4f};")
print(f"const float W_TEMP = {raw_coefs[0]:.4f};")
print(f"const float W_RH = {raw_coefs[1]:.4f};")
print(f"const float W_GAS = {raw_coefs[2]:.4f};")
print(f"const float W_THERMAL = {raw_coefs[3]:.4f};")