# AgroCool Bio-Vault — M-Cycle Core Adhesive & Bonding Verification Log

**Team:** NOT A FRIDGE (`GSC26-055`)  
**Component:** `10W / 10D` M-Cycle Heat & Mass Exchanger Core (`21 × 1.0 mm` Aluminum Plates, `200 mm (V) × 240 mm (H)`, `3.0 mm` Channel Spacing)  
**Wicking Media:** Hot-Pressed `300 gsm` Watercolor Cellulose Paper (`~0.4 mm` dry thickness, `20` wet faces)  
**Related Docs:** [Prototype Optimization Report](../prototype_optimization_report.md) · [ML Digital Twin Guide](../ml_digital_twin.md) · [Freshness Grade Determination](../determin_grade.md)  
**Physics Reference:** [`physics/mcycle_solver.py`](../../physics/mcycle_solver.py)

---

## 1. Objective

To evaluate and validate an adhesive bonding method that keeps the `0.4 mm` hot-pressed `300 gsm` watercolor cellulose sheets **flat and tightly bonded** to the `1.0 mm` aluminum heat-exchange plates under continuous wet operation, **without**:
1. Detaching or peeling when saturated with water,
2. Blocking internal capillary wicking pores inside the cellulose paper, or
3. Introducing meaningful thermal conduction resistance between the dry and wet channels.

---

## 2. Adhesive Iteration Log: Superglue → V-Tech Contact Adhesive

### Trial 1: Cyanoacrylate Superglue *(Failed — Discontinued)*
- **Initial approach:** Applied cyanoacrylate superglue to bond the `3.0 mm` channel spacers between aluminum plates and tack the top edge of the `300 gsm` cellulose sheets onto the aluminum plates (intended to keep sheets easy to peel off and replace).
- **Observed failure modes during fabrication:**
  1. **Spacers repeatedly detached / fell off:** Smooth factory aluminum (oxide + rolling oil film), brittle zero-flex cyanoacrylate joints, and low-surface-energy spacer edges caused spacers to pop loose during handling and stacking. Re-gluing over dried crusty superglue residue worsened adhesion by creating uneven air gaps.
  2. **Cooling pads separated / curled away from the aluminum plates:** Tack-only bonding allowed the `300 gsm` cellulose sheets to bow inward away from the metal plates inside the `3.0 mm` wet channel — trapping insulating air pockets and risking channel blockage across the `2.2 mm` open wet air gap.
  3. **Moisture & safety drawbacks:** Standard cyanoacrylate hydrolyzes over prolonged water exposure and reacts exothermically with pure cellulose fibers.

### Trial 2: V-Tech (Vital Technical) Contact Adhesive *(Selected — Thin-Film Tacky Bonding)*
- **Why selected:** Polychloroprene (neoprene) contact adhesive remains slightly flexible when cured, resists continuous water saturation, and follows standard university M-Cycle prototype fabrication practice (*tacky-interface bonding applied strictly to the metal face*).
- **Controlled thin-film application procedure:**
  1. **Degrease aluminum plates** thoroughly with dish soap / alcohol and dry completely.
  2. **Coat ONLY the aluminum face** (never apply liquid adhesive onto the `300 gsm` cellulose paper).
  3. **Scrape razor-thin (`~0.05–0.15 mm`)** using a flat plastic card/ruler so zero thick puddles or ridges remain.
  4. **Wait `3–5 minutes` until tacky-dry** (no wet adhesive transfers to skin) before laying down the cellulose paper — preventing solvent adhesive from soaking into the front evaporating pores.
  5. **Roll dry cellulose flat** from one edge across the plate with a smooth roller/bottle to expel all trapped air pockets.
  6. **Pre-condition the exposed watercolor paper face (sanding-only method):** Lightly scuff the dry front face of the `300 gsm` hot-pressed watercolor paper with fine sandpaper (`220–400 grit` in gentle circular strokes) and wipe off loose paper dust with a dry tissue. This breaks the factory hydrophobic surface sizing mechanically so water spreads evenly instead of beading — **no dish soap** is used, keeping the wetting surface 100% identical to the fabricated prototype core.
  7. **Ventilate for `12–24 hours`** under a fan until zero solvent odor remains before enclosing inside the vault (prevents solvent VOCs from causing false spikes on the internal MQ-135 gas sensor).

---

## 3. Theoretical Conduction Analysis (Why Thin Contact Adhesive Does Not Hurt M-Cycle Efficiency)

A common concern is whether a polymer adhesive layer ($k_{\text{glue}} \approx 0.20\text{ W/(m·K)}$) reduces heat conduction compared to bare aluminum ($k_{\text{Al}} = 205\text{ W/(m·K)}$).

In a counterflow M-Cycle core, total wall thermal resistance between the dry air stream and the wet evaporating interface is:

$$R_{\text{wall,total}} = \underbrace{\frac{1}{h_{\text{dry}}}}_{0.02982} + \underbrace{\frac{t_{\text{Al}}}{k_{\text{Al}}}}_{0.000005} + \underbrace{\frac{t_{\text{cell}}}{k_{\text{cell,wet}}}}_{0.00133} + \underbrace{\frac{t_{\text{glue}}}{k_{\text{glue}}}}_{0.00025\text{–}0.00075}\;\;\text{m}^2\text{·K/W}$$

Because **`95.7%` of the thermal bottleneck is the dry-channel air convection boundary layer** ($1/h_{\text{dry}} = 0.02982\text{ m}^2\text{·K/W}$), a thin `0.05–0.13 mm` V-Tech adhesive film is **~75× less insulating than a `0.50 mm` air pocket** caused by a separating pad.

Simulated impact on the finalized `10W / 10D` prototype (`33 °C`, `58% RH`, `65%` fan, `r = 30%`, `5 mm` XPE Al-foil lid, full load) from [`physics/mcycle_solver.py`](../../physics/mcycle_solver.py):

| Plate–Cellulose Interface Condition | Added Resistance ($\Delta R$) | Wall $R$ Increase | Supply Temp ($T_{\text{sup}}$) | Chamber Temp ($T_{\text{box}}$) | Penalty ($\Delta T_{\text{box}}$) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Ideal zero-gap contact** *(baseline)* | `0.00000 m²·K/W` | `0.0%` | `24.48 °C` | `26.42 °C` | `—` |
| **`0.05 mm` thin V-Tech contact adhesive** | `+0.00025 m²·K/W` | `+0.8%` | `24.50 °C` | **`26.43 °C`** | **`+0.01 °C`** *(negligible)* |
| **`0.13 mm` V-Tech contact adhesive** | `+0.00065 m²·K/W` | `+2.1%` | `24.51 °C` | **`26.44 °C`** | **`+0.02 °C`** *(negligible)* |
| **`0.50 mm` air gap** *(pad peeling — Trial 1)* | `+0.01923 m²·K/W` | **`+61.7%`** | `25.31 °C` | `27.10 °C` | **`+0.69 °C`** |
| **`1.00 mm` air gap** *(pad sagging — Trial 1)* | `+0.03846 m²·K/W` | **`+123.4%`** | `26.06 °C` | `27.73 °C` | **`+1.31 °C`** |

> **Engineering Conclusion:** Eliminating pad separation with a razor-thin (`0.05–0.13 mm`) V-Tech contact adhesive layer incurs only **`+0.01–0.02 °C`** theoretical conduction loss while recovering **`0.7–1.3 °C`** of real-world cooling lost to air-gap delamination.

---

## 4. Verification Bench Tests Conducted on V-Tech Bonded `300 gsm` Plates

> **Special Note for Hot-Pressed `300 gsm` Watercolor Paper:** Because factory surface sizing causes an initial water droplet to bead up on bone-dry watercolor paper, standard single-drop dry timing is unreliable. Both the **V-Tech glued test plate** and the **unglued control sheet** are identically pre-conditioned using the **light sanding-only method** (no dish soap) to match the actual fabricated prototype core before running Tests 1 and 2.

---

### Test 1 — Colored-Water Capillary Climb Test *(Wicking / Pore-Clogging Check)*

**Purpose:** Verify that the thin V-Tech contact adhesive stayed strictly at the aluminum interface and did **not** soak through to block internal capillary wicking inside the `300 gsm` watercolor paper.

**Procedure:**
1. Prepare **Sample A (V-Tech glued `300 gsm` plate, cured ≥ 30 min)** and **Control B (unglued `300 gsm` watercolor strip of the same paper)**.
2. Pre-condition both front faces identically using **light dry sanding (`220–400 grit`)** only (no soap) and dust off with a dry tissue so both samples match the actual prototype core.
3. Stand the bottom **`10 mm`** edge of both samples vertically in a shallow saucer of water tinted with food coloring / coffee so the wetting front is clearly visible.
4. Measure the vertical capillary climb height above the waterline at **`t = 5 min`** and **`t = 15 min`**, and inspect for dry patches.

**Pass Criterion:** Glued sample achieves **`≥ 80%`** of the unglued control's vertical climb height with uniform horizontal wetting (no dry blotches).

#### Test 1 Results Log
| Sample | Pre-Conditioned? | Climb @ `5 min` (mm) | Climb @ `15 min` (mm) | Ratio vs. Control (%) | Wetting Uniformity / Notes | Pass / Fail |
| :--- | :---: | :---: | :---: | :---: | :--- | :---: |
| **Control B (Unglued `300 gsm` paper)** | Yes | *(record)* | *(record)* | `100%` | Baseline capillary rate | Baseline |
| **Sample A (V-Tech thin-film glued plate)** | Yes | *(record)* | *(record)* | *(record)* | *(record uniform / blotchy)* | *(Pass/Fail)* |

---

### Test 2 — 2–3 Minute "Cold Back-Face" Evaporative Conduction Test *(Thermal Transfer Check Using Prototype AHT20)*

**Purpose:** Directly verify that evaporative cooling on the wet `300 gsm` paper face conducts cleanly through the thin V-Tech adhesive and `1.0 mm` aluminum plate to cool the dry aluminum back face.

**Procedure:**
1. Saturate the lightly sanded `300 gsm` paper on **Sample A (V-Tech glued plate)** until evenly matte-wet (no standing puddles).
2. Prepare **Control B (lightly sanded unglued saturated `300 gsm` sheet pressed completely flat by hand onto bare degreased aluminum)**.
3. Record baseline ambient room temperature ($T_{\text{room}}$) and initial dry aluminum back-face temperature ($T_0$) using the prototype's **AHT20 (`I²C`)** sensor.
4. Tape the **AHT20 sensor gently against the dry bare aluminum back face** and cover the back of the sensor with a small scrap of **`5 mm` XPE foam** (so warm room air cannot hit the sensor). Wait ~`1–2 minutes` for the AHT20 reading to stabilize.
5. Blow the **`8025` 5V axial fan** steadily across the **wet paper face** of each plate for **`2–3 minutes`** until the AHT20 temperature reading stabilizes.
6. Record the steady dry aluminum back-face temperature ($T_{\text{back}}$) from the AHT20 and compute $\Delta T_{\text{cool}} = T_{\text{room}} - T_{\text{back}}$.

**Pass Criterion:** Dry aluminum back face drops **`3–5 °C`** below ambient once stabilized, and Sample A stays within **`±0.3–0.5 °C`** of unglued Control B.

#### Test 2 Results Log
| Sample | Ambient $T_{\text{room}}$ (°C) | Initial $T_0$ (°C) | Dry Back Face via AHT20 (°C) | Cooling Drop $\Delta T_{\text{cool}}$ (°C) | Diff vs. Control (°C) | Pass / Fail |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Control B (Sanded unglued wet pad on bare Al)** | *(record)* | *(record)* | *(record)* | *(record)* | `0.0 °C` | Baseline |
| **Sample A (Sanded V-Tech thin-film glued plate)** | *(record)* | *(record)* | *(record)* | *(record)* | *(record)* | *(Pass/Fail)* |

---

### Post-Test Assembly Checklist (Before Final Vault Installation)
- [ ] **1-Hour Vertical Wet-Soak Check:** Confirm zero edge peeling, curling, or air-bubble lifting after `1 h` full saturation.
- [ ] **Spacer Bond Check:** Confirm all `3.0 mm` edge spacers remain securely seated (supplemented with external stack compression / silicone edge seal on the finished `21`-plate core).
- [ ] **12–24 h Fan Air-Out Check:** Confirm zero V-Tech solvent smell before installing the core next to the MQ-135 gas sensor and bananas.
