"""
Synced Studio-Grade Daylight 3D Three.js Viewport for the 40L AgroCool Bio-vault.

Features:
- Crisp pearl-white insulated crate with deep-green structural frame rails & grounded studio shadows
- Realistic procedural tropical produce: banana hands (curved tapered fingers + crown stem),
  glossy ribbed vine tomatoes with 5-point green calyxes, curved red chilies (Cili Kulai),
  and golden-blush mangoes resting on a clean slatted food-grade false floor
- 8-plate perforated M-Cycle core (3 dry / 4 wet channels, 54 x 6.0 mm split holes)
- 12W solar lid with photovoltaic grid texture + ESP32 OLED bezel + 3 physical glowing LEDs
- Interior AHT20 Temp/RH sensor + MQ-135 volatile gas sensor
- Dynamic 1.5L rear water tank fluid level synced to water_pct
- Dynamic KMnO4-Biochar scrubber granules (purple -> brown) synced to scrubber_pct
- 420 high-contrast animated CFD airflow particles + sliding spring pill camera toolbar
"""

from __future__ import annotations

import json
import streamlit.components.v1 as components


def render_vault_3d(
    *,
    temp_now: float,
    rh_now: float,
    gas_now: float,
    pred_rem: float,
    grade: str,
    water_pct: int,
    scrubber_pct: int,
    selected_batch: str,
    ambient_temp: float = 33.0,
    vtot_ls: float = 6.0,
    work_split_pct: int = 40,
    scrubber_on: bool = True,
    camera_preset: str = "iso",
    exploded_default: bool = False,
    height: int = 515,
) -> None:
    """Render the live-synced studio 3D Bio-vault viewport inside Streamlit."""
    payload = {
        "temp_now": round(float(temp_now), 1),
        "rh_now": round(float(rh_now), 1),
        "gas_now": round(float(gas_now), 0),
        "pred_rem": round(float(pred_rem), 1),
        "grade": str(grade),
        "water_pct": int(max(5, min(100, water_pct))),
        "scrubber_pct": int(max(0, min(100, scrubber_pct))),
        "selected_batch": str(selected_batch),
        "ambient_temp": round(float(ambient_temp), 1),
        "vtot_ls": float(vtot_ls),
        "work_split_pct": int(work_split_pct),
        "scrubber_on": bool(scrubber_on),
        "camera_preset": camera_preset if camera_preset in ("iso", "mcycle", "bottom", "top") else "iso",
        "exploded_default": bool(exploded_default),
    }
    payload_json = json.dumps(payload)

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@500;600;700;800&family=JetBrains+Mono:wght@500;600;700&display=swap" rel="stylesheet" />
<script src="https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js"></script>
<script src="https://cdn.jsdelivr.net/npm/three@0.128.0/examples/js/controls/OrbitControls.js"></script>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    font-family: 'Plus Jakarta Sans', -apple-system, sans-serif;
    background: transparent;
    overflow: hidden;
    user-select: none;
  }}
  .vault-shell {{
    width: 100%;
    height: {height - 4}px;
    border-radius: 18px;
    border: 1px solid #DCE6DD;
    overflow: hidden;
    display: flex;
    flex-direction: column;
    background: #FFFFFF;
    box-shadow: 0 8px 26px rgba(27, 94, 32, 0.07);
  }}
  .toolbar {{
    background: #FFFFFF;
    border-bottom: 1px solid #E5ECE6;
    padding: 8px 12px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 8px;
    z-index: 5;
  }}
  .cam-track {{
    position: relative;
    display: inline-flex;
    align-items: center;
    gap: 2px;
    background: #F1F5F0;
    border: 1px solid #DCE6DD;
    border-radius: 10px;
    padding: 3px;
  }}
  .cam-pill {{
    position: absolute;
    top: 3px;
    left: 3px;
    height: calc(100% - 6px);
    border-radius: 7px;
    background: #1B5E20;
    box-shadow: 0 2px 8px rgba(27, 94, 32, 0.25);
    transition: transform 0.36s cubic-bezier(0.34, 1.56, 0.64, 1),
                width 0.36s cubic-bezier(0.34, 1.56, 0.64, 1);
    pointer-events: none;
    z-index: 0;
  }}
  .cam-btn {{
    position: relative;
    z-index: 1;
    border: none;
    background: transparent;
    color: #334155;
    font-family: inherit;
    font-size: 11.5px;
    font-weight: 600;
    padding: 5px 10px;
    border-radius: 7px;
    cursor: pointer;
    transition: color 0.18s;
  }}
  .cam-btn.active {{ color: #FFFFFF; }}
  .layer-group {{
    display: flex;
    align-items: center;
    gap: 6px;
    flex-wrap: wrap;
  }}
  .tog-btn {{
    border: 1px solid #DCE6DD;
    background: #F6F8F4;
    color: #334155;
    font-family: inherit;
    font-size: 11.5px;
    font-weight: 600;
    padding: 5px 10px;
    border-radius: 9px;
    cursor: pointer;
    transition: all 0.16s ease;
  }}
  .tog-btn:hover {{ border-color: #2D6A4F; color: #1B5E20; }}
  .tog-btn.on {{
    background: #ECFDF5;
    border-color: #6EE7B7;
    color: #1B5E20;
  }}
  .tog-btn.explode-on {{
    background: #FFFBEB;
    border-color: #F59E0B;
    color: #B45309;
  }}
  .viewport {{
    position: relative;
    flex: 1;
    width: 100%;
    background: radial-gradient(circle at 50% 35%, #F8FAF7 0%, #E7F0EA 65%, #DCE8E5 100%);
    cursor: grab;
    touch-action: none;
  }}
  .viewport:active {{ cursor: grabbing; }}

  /* Mobile & Tablet Responsive 3D Viewport */
  @media (max-width: 640px) {{
    .toolbar {{
      padding: 6px 8px;
      gap: 6px;
    }}
    .cam-track {{
      width: 100%;
      overflow-x: auto;
      scrollbar-width: none;
      justify-content: space-between;
    }}
    .cam-track::-webkit-scrollbar {{ display: none; }}
    .cam-btn {{
      flex: 1;
      text-align: center;
      font-size: 10.5px;
      padding: 4px 6px;
      white-space: nowrap;
    }}
    .layer-group {{
      width: 100%;
      justify-content: space-between;
      gap: 4px;
    }}
    .tog-btn {{
      flex: 1;
      text-align: center;
      font-size: 10.5px;
      padding: 4px 6px;
    }}
    .oled-hud {{
      top: 8px;
      left: 8px;
      padding: 6px 9px;
      min-width: 148px;
      border-radius: 11px;
    }}
    .oled-temp {{ font-size: 13.5px; }}
    .oled-rh {{ font-size: 10px; }}
    .oled-grade {{ font-size: 10px; padding: 1px 6px; }}
    .oled-sub {{ font-size: 9.5px; }}
    .probe-hud {{
      top: 8px;
      right: 8px;
      padding: 5px 8px;
      font-size: 9px;
      line-height: 1.4;
    }}
    .legend {{
      bottom: 6px;
      left: 8px;
      right: 8px;
    }}
    .legend-box {{
      padding: 4px 7px;
      gap: 6px;
      font-size: 9px;
    }}
    .hint {{ display: none; }}
  }}

  /* Floating Daylight OLED HUD */
  .oled-hud {{
    position: absolute;
    top: 12px;
    left: 12px;
    z-index: 10;
    pointer-events: none;
    background: rgba(255, 255, 255, 0.92);
    backdrop-filter: blur(10px);
    -webkit-backdrop-filter: blur(10px);
    border: 1px solid #DCE6DD;
    border-radius: 14px;
    padding: 9px 13px;
    box-shadow: 0 6px 18px rgba(15, 23, 42, 0.08);
    min-width: 192px;
  }}
  .oled-top {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    margin-bottom: 4px;
  }}
  .oled-tag {{
    font-family: 'JetBrains Mono', monospace;
    font-size: 9.5px;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.05em;
    color: #475569;
  }}
  .led-strip {{ display: inline-flex; gap: 5px; align-items: center; }}
  .led {{ width: 9px; height: 9px; border-radius: 50%; }}
  .oled-main {{
    display: flex;
    align-items: baseline;
    gap: 10px;
    font-family: 'JetBrains Mono', monospace;
  }}
  .oled-temp {{ font-size: 16px; font-weight: 700; color: #0284C7; }}
  .oled-rh {{ font-size: 11px; color: #475569; font-weight: 600; }}
  .oled-grade {{
    font-size: 11.5px;
    font-weight: 800;
    padding: 2px 7px;
    border-radius: 999px;
    color: #FFFFFF;
  }}
  .oled-sub {{
    font-family: 'JetBrains Mono', monospace;
    font-size: 10.5px;
    color: #334155;
    margin-top: 3px;
  }}

  /* Right-side Probe & Sensor Badge */
  .probe-hud {{
    position: absolute;
    top: 12px;
    right: 12px;
    z-index: 10;
    pointer-events: none;
    background: rgba(255, 255, 255, 0.90);
    backdrop-filter: blur(8px);
    border: 1px solid #DCE6DD;
    border-radius: 12px;
    padding: 8px 11px;
    font-family: 'JetBrains Mono', monospace;
    font-size: 10px;
    color: #334155;
    line-height: 1.55;
    box-shadow: 0 4px 14px rgba(15, 23, 42, 0.06);
  }}
  .probe-hud b {{ color: #0F172A; }}

  /* Bottom Airflow Legend */
  .legend {{
    position: absolute;
    bottom: 10px;
    left: 12px;
    right: 12px;
    z-index: 10;
    pointer-events: none;
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    gap: 8px;
  }}
  .legend-box {{
    background: rgba(255, 255, 255, 0.90);
    backdrop-filter: blur(8px);
    border: 1px solid #DCE6DD;
    border-radius: 10px;
    padding: 5px 10px;
    display: flex;
    flex-wrap: wrap;
    gap: 10px;
    font-family: 'JetBrains Mono', monospace;
    font-size: 10px;
    color: #334155;
  }}
  .leg-item {{ display: inline-flex; align-items: center; gap: 5px; }}
  .leg-dot {{ width: 8px; height: 8px; border-radius: 50%; display: inline-block; }}
  .hint {{
    font-family: 'JetBrains Mono', monospace;
    font-size: 9.5px;
    color: #475569;
    background: rgba(255,255,255,0.82);
    padding: 4px 8px;
    border-radius: 8px;
    border: 1px solid #DCE6DD;
  }}
</style>
</head>
<body>
<div class="vault-shell">
  <div class="toolbar">
    <div class="cam-track" id="camTrack">
      <div class="cam-pill" id="camPill"></div>
      <button class="cam-btn" data-cam="iso">Isometric</button>
      <button class="cam-btn" data-cam="mcycle">M-Cycle Core</button>
      <button class="cam-btn" data-cam="bottom">Bottom Split</button>
      <button class="cam-btn" data-cam="top">Top Airflow</button>
    </div>
    <div class="layer-group">
      <button id="btnExplode" class="tog-btn">❖ Exploded</button>
      <button id="btnShell" class="tog-btn on">Shell</button>
      <button id="btnProduce" class="tog-btn on">Produce</button>
      <button id="btnAirflow" class="tog-btn on">Airflow</button>
    </div>
  </div>

  <div class="viewport" id="canvasContainer">
    <div class="oled-hud">
      <div class="oled-top">
        <span class="oled-tag">ESP32 OLED · <span id="hudBatch"></span></span>
        <span class="led-strip">
          <span class="led" id="ledG"></span>
          <span class="led" id="ledY"></span>
          <span class="led" id="ledR"></span>
        </span>
      </div>
      <div class="oled-main">
        <span class="oled-temp" id="hudTemp"></span>
        <span class="oled-rh" id="hudRh"></span>
        <span class="oled-grade" id="hudGrade"></span>
      </div>
      <div class="oled-sub">Shelf Life: <strong id="hudLife"></strong> · Gas: <strong id="hudGas"></strong></div>
    </div>

    <div class="probe-hud">
      <div>T<sub>db,in</sub>: <b id="pAmb"></b> · T<sub>ch</sub>: <b id="pCh"></b></div>
      <div>Tank Fill: <b id="pTank"></b> · KMnO<sub>4</sub>: <b id="pScrub"></b></div>
      <div>Sensors: <b>AHT20</b> + <b>MQ-135</b></div>
    </div>

    <div class="legend">
      <div class="legend-box">
        <span class="leg-item"><span class="leg-dot" style="background:#EA580C;"></span>Intake (100%)</span>
        <span class="leg-item"><span class="leg-dot" style="background:#0284C7;"></span>Cooled Product (<span id="lProd">60%</span>)</span>
        <span class="leg-item"><span class="leg-dot" style="background:#0D9488;"></span>Wet Working (<span id="lWork">40%</span>)</span>
        <span class="leg-item"><span class="leg-dot" style="background:#C026D3;"></span>Exhaust</span>
        <span class="leg-item"><span class="leg-dot" style="background:#7E22CE;"></span>KMnO<sub>4</sub> Loop</span>
      </div>
      <div class="hint">Drag: Rotate · Scroll: Zoom · Right-Drag: Pan</div>
    </div>
  </div>
</div>

<script>
const CFG = {payload_json};

// Populate HUD readouts
const gradeColors = {{ A: '#1B5E20', B: '#D97706', C: '#EA580C', D: '#DC2626' }};
document.getElementById('hudBatch').textContent = CFG.selected_batch;
document.getElementById('hudTemp').textContent = CFG.temp_now.toFixed(1) + '°C';
document.getElementById('hudRh').textContent = CFG.rh_now.toFixed(0) + '% RH';
const gEl = document.getElementById('hudGrade');
gEl.textContent = 'GR ' + CFG.grade;
gEl.style.background = gradeColors[CFG.grade] || '#1B5E20';
document.getElementById('hudLife').textContent = CFG.pred_rem.toFixed(1) + 'h';
document.getElementById('hudGas').textContent = CFG.gas_now.toFixed(0) + ' ppm';

document.getElementById('ledG').style.background = CFG.grade === 'A' ? '#10B981' : '#CBD5E1';
document.getElementById('ledY').style.background = (CFG.grade === 'B' || CFG.grade === 'C') ? '#F59E0B' : '#CBD5E1';
document.getElementById('ledR').style.background = (CFG.grade === 'C' || CFG.grade === 'D') ? '#EF4444' : '#CBD5E1';

document.getElementById('pAmb').textContent = CFG.ambient_temp.toFixed(1) + '°C';
document.getElementById('pCh').textContent = CFG.temp_now.toFixed(1) + '°C';
document.getElementById('pTank').textContent = CFG.water_pct + '%';
document.getElementById('pScrub').textContent = CFG.scrubber_pct + '%';
document.getElementById('lWork').textContent = CFG.work_split_pct + '%';
document.getElementById('lProd').textContent = (100 - CFG.work_split_pct) + '%';

function moveCamPill(btn) {{
  const track = document.getElementById('camTrack');
  const pill = document.getElementById('camPill');
  if (!track || !pill || !btn) return;
  const tr = track.getBoundingClientRect();
  const br = btn.getBoundingClientRect();
  pill.style.width = br.width + 'px';
  pill.style.transform = `translateX(${{br.left - tr.left + track.scrollLeft - 3}}px)`;
}}

// Procedural Canvas Textures (Solar Panel Grid & Mango Blush)
function makeSolarTexture() {{
  const c = document.createElement('canvas');
  c.width = 256; c.height = 256;
  const ctx = c.getContext('2d');
  ctx.fillStyle = '#0f295c';
  ctx.fillRect(0, 0, 256, 256);
  ctx.strokeStyle = '#60a5fa';
  ctx.lineWidth = 2;
  for (let i = 0; i <= 8; i++) {{
    ctx.beginPath(); ctx.moveTo(i * 32, 0); ctx.lineTo(i * 32, 256); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(0, i * 32); ctx.lineTo(256, i * 32); ctx.stroke();
  }}
  ctx.strokeStyle = 'rgba(255,255,255,0.28)';
  ctx.lineWidth = 1;
  for (let i = 8; i < 256; i += 16) {{
    ctx.beginPath(); ctx.moveTo(i, 0); ctx.lineTo(i, 256); ctx.stroke();
  }}
  const tex = new THREE.CanvasTexture(c);
  tex.anisotropy = 4;
  return tex;
}}

function makeMangoTexture() {{
  const c = document.createElement('canvas');
  c.width = 128; c.height = 128;
  const ctx = c.getContext('2d');
  const g = ctx.createLinearGradient(0, 0, 0, 128);
  g.addColorStop(0.0, '#65a30d');
  g.addColorStop(0.35, '#eab308');
  g.addColorStop(0.72, '#f97316');
  g.addColorStop(1.0, '#dc2626');
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, 128, 128);
  return new THREE.CanvasTexture(c);
}}

// =========================================================================
// REALISTIC PROCEDURAL TROPICAL PRODUCE BUILDERS
// =========================================================================

// 1. Realistic Banana Hand (5 curved, tapered fingers joined at a woody crown stem)
function createBananaHand() {{
  const hand = new THREE.Group();
  const skinMat = new THREE.MeshStandardMaterial({{ color: 0xfacc15, roughness: 0.42, metalness: 0.02 }});
  const tipMat = new THREE.MeshStandardMaterial({{ color: 0x451a03, roughness: 0.9 }});
  const stemMat = new THREE.MeshStandardMaterial({{ color: 0x4d7c0f, roughness: 0.78 }});

  // Shared green-brown crown stem
  const crown = new THREE.Mesh(new THREE.CylinderGeometry(0.06, 0.085, 0.42, 10), stemMat);
  crown.rotation.z = Math.PI / 2;
  crown.position.set(0, 0.25, -0.05);
  crown.castShadow = true;
  hand.add(crown);

  for (let f = 0; f < 5; f++) {{
    const xOff = (f - 2) * 0.11;
    const fingerGroup = new THREE.Group();

    // Build tapered curved banana finger using 12 stacked rings along a Bezier curve
    const curve = new THREE.QuadraticBezierCurve3(
      new THREE.Vector3(0, 0.23, -0.04),
      new THREE.Vector3(0, 0.02, 0.24),
      new THREE.Vector3(0, -0.24, 0.06)
    );
    const segs = 12;
    const radSegs = 8;
    const geom = new THREE.TubeGeometry(curve, segs, 0.068, radSegs, false);
    const pos = geom.attributes.position;
    const v = new THREE.Vector3();
    for (let i = 0; i <= segs; i++) {{
      const u = i / segs;
      const center = curve.getPointAt(u);
      // Taper smoothly at stem (u~0) and tip (u~1), fuller in middle
      const scale = Math.sin(u * Math.PI) * 0.85 + 0.22;
      for (let j = 0; j <= radSegs; j++) {{
        const idx = i * (radSegs + 1) + j;
        v.fromBufferAttribute(pos, idx).sub(center).multiplyScalar(scale).add(center);
        pos.setXYZ(idx, v.x, v.y, v.z);
      }}
    }}
    geom.computeVertexNormals();

    const body = new THREE.Mesh(geom, skinMat);
    body.castShadow = true;
    fingerGroup.add(body);

    // Dark blossom tip at bottom end
    const tip = new THREE.Mesh(new THREE.SphereGeometry(0.022, 8, 6), tipMat);
    tip.position.set(0, -0.245, 0.06);
    fingerGroup.add(tip);

    // Green pedicel connecting to crown
    const ped = new THREE.Mesh(new THREE.CylinderGeometry(0.018, 0.026, 0.07, 6), stemMat);
    ped.position.set(0, 0.24, -0.04);
    fingerGroup.add(ped);

    fingerGroup.position.set(xOff, 0, Math.abs(f - 2) * -0.02);
    fingerGroup.rotation.y = (f - 2) * 0.08;
    hand.add(fingerGroup);
  }}
  return hand;
}}

// 2. Realistic Glossy Ribbed Vine Tomato with 5-Point Green Leafy Calyx
function createRealisticTomato(scale = 1.0) {{
  const g = new THREE.Group();
  const geom = new THREE.SphereGeometry(0.20, 22, 16);
  const pos = geom.attributes.position;
  for (let i = 0; i < pos.count; i++) {{
    let x = pos.getX(i), y = pos.getY(i), z = pos.getZ(i);
    const angle = Math.atan2(z, x);
    // Subtle 5-lobe ribbing & oblate flattening + top dimple
    const rib = 1.0 + 0.045 * Math.cos(5 * angle);
    y *= 0.82;
    if (y > 0.11) y -= 0.035 * Math.exp(-(x * x + z * z) * 45);
    pos.setXYZ(i, x * rib, y, z * rib);
  }}
  geom.computeVertexNormals();

  const tomatoMat = new THREE.MeshStandardMaterial({{
    color: 0xdc2626, roughness: 0.18, metalness: 0.05
  }});
  const body = new THREE.Mesh(geom, tomatoMat);
  body.castShadow = true;
  g.add(body);

  // 5-pointed leafy green calyx star + central stem
  const leafMat = new THREE.MeshStandardMaterial({{ color: 0x15803d, roughness: 0.65, side: THREE.DoubleSide }});
  for (let k = 0; k < 5; k++) {{
    const sepal = new THREE.Mesh(new THREE.ConeGeometry(0.028, 0.11, 4), leafMat);
    const a = (k / 5) * Math.PI * 2;
    sepal.position.set(Math.cos(a) * 0.055, 0.155, Math.sin(a) * 0.055);
    sepal.rotation.z = -Math.cos(a) * 1.15;
    sepal.rotation.x = Math.sin(a) * 1.15;
    g.add(sepal);
  }}
  const stem = new THREE.Mesh(new THREE.CylinderGeometry(0.012, 0.016, 0.09, 6), leafMat);
  stem.position.y = 0.19;
  stem.rotation.z = 0.18;
  g.add(stem);

  g.scale.setScalar(scale);
  return g;
}}

// 3. Realistic Malaysian Red Chili (Cili Kulai)
function createRedChili() {{
  const g = new THREE.Group();
  const curve = new THREE.QuadraticBezierCurve3(
    new THREE.Vector3(0, 0, 0),
    new THREE.Vector3(0.14, 0.04, 0.06),
    new THREE.Vector3(0.34, -0.04, 0.02)
  );
  const segs = 10, radSegs = 8;
  const geom = new THREE.TubeGeometry(curve, segs, 0.044, radSegs, false);
  const pos = geom.attributes.position;
  const v = new THREE.Vector3();
  for (let i = 0; i <= segs; i++) {{
    const u = i / segs;
    const center = curve.getPointAt(u);
    const scale = Math.pow(1.0 - u, 0.72) * 0.95 + 0.06;
    for (let j = 0; j <= radSegs; j++) {{
      const idx = i * (radSegs + 1) + j;
      v.fromBufferAttribute(pos, idx).sub(center).multiplyScalar(scale).add(center);
      pos.setXYZ(idx, v.x, v.y, v.z);
    }}
  }}
  geom.computeVertexNormals();
  const chiliMat = new THREE.MeshStandardMaterial({{ color: 0xb91c1c, roughness: 0.22, metalness: 0.05 }});
  const pod = new THREE.Mesh(geom, chiliMat);
  pod.castShadow = true;
  g.add(pod);

  const capMat = new THREE.MeshStandardMaterial({{ color: 0x166534, roughness: 0.6 }});
  const cap = new THREE.Mesh(new THREE.SphereGeometry(0.044, 8, 6), capMat);
  cap.scale.set(0.7, 1, 1);
  g.add(cap);
  const stem = new THREE.Mesh(new THREE.CylinderGeometry(0.008, 0.012, 0.09, 6), capMat);
  stem.rotation.z = Math.PI / 2 + 0.3;
  stem.position.set(-0.05, 0.02, 0);
  g.add(stem);
  return g;
}}

// 4. Realistic Golden-Blush Mango
function createMango(mangoTex) {{
  const g = new THREE.Group();
  const geom = new THREE.SphereGeometry(0.22, 20, 16);
  geom.scale(1.28, 0.88, 0.92);
  const mat = new THREE.MeshStandardMaterial({{ map: mangoTex, roughness: 0.28, metalness: 0.04 }});
  const body = new THREE.Mesh(geom, mat);
  body.castShadow = true;
  g.add(body);
  const stem = new THREE.Mesh(
    new THREE.CylinderGeometry(0.012, 0.016, 0.07, 6),
    new THREE.MeshStandardMaterial({{ color: 0x3f6212, roughness: 0.7 }})
  );
  stem.position.set(-0.27, 0.04, 0);
  stem.rotation.z = Math.PI / 2;
  g.add(stem);
  return g;
}}

// =========================================================================
// THREE.JS SCENE SETUP (CRISP STUDIO DAYLIGHT)
// =========================================================================
const BOX_L = 5.2, BOX_W = 3.8, BOX_H = 3.1, WALL_T = 0.20;
let scene, camera, renderer, controls;
let crateGroup, shellGroup, lidGroup, mcycleGroup, produceGroup, scrubberGroup;
let platesArray = [], particleSystem, particleData = [];
const PARTICLE_COUNT = 420;

let showShell = true, showProduce = true, showAirflow = true;
let exploded = CFG.exploded_default;
let targetExplode = exploded ? 1.0 : 0.0;
let currentExplode = targetExplode;
let camAnim = null;

function init3D() {{
  const container = document.getElementById('canvasContainer');
  const w = container.clientWidth || 720;
  const h = container.clientHeight || 445;

  scene = new THREE.Scene();

  camera = new THREE.PerspectiveCamera(39, w / h, 0.1, 100);
  camera.position.set(7.2, 5.0, 7.5);

  renderer = new THREE.WebGLRenderer({{ antialias: true, alpha: true }});
  renderer.setSize(w, h);
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.06;
  container.appendChild(renderer.domElement);

  controls = new THREE.OrbitControls(camera, renderer.domElement);
  controls.enableDamping = true;
  controls.dampingFactor = 0.06;
  controls.minDistance = 2.8;
  controls.maxDistance = 17.0;
  controls.target.set(0, 1.4, 0);

  // Studio 3-Point Lighting
  const hemi = new THREE.HemisphereLight(0xffffff, 0xdce8e0, 0.95);
  scene.add(hemi);

  const keyLight = new THREE.DirectionalLight(0xfffdf8, 1.05);
  keyLight.position.set(8, 14, 9);
  keyLight.castShadow = true;
  keyLight.shadow.mapSize.set(1024, 1024);
  keyLight.shadow.camera.near = 2;
  keyLight.shadow.camera.far = 30;
  keyLight.shadow.camera.left = -6;
  keyLight.shadow.camera.right = 6;
  keyLight.shadow.camera.top = 6;
  keyLight.shadow.camera.bottom = -6;
  keyLight.shadow.bias = -0.001;
  scene.add(keyLight);

  const rimLight = new THREE.DirectionalLight(0xe0f2fe, 0.45);
  rimLight.position.set(-8, 6, -6);
  scene.add(rimLight);

  // Grounded shadow-receiving studio floor
  const floorShadow = new THREE.Mesh(
    new THREE.PlaneGeometry(24, 24),
    new THREE.ShadowMaterial({{ opacity: 0.14 }})
  );
  floorShadow.rotation.x = -Math.PI / 2;
  floorShadow.position.y = -0.01;
  floorShadow.receiveShadow = true;
  scene.add(floorShadow);

  buildCrate();
  buildParticles();

  let activePreset = CFG.camera_preset;
  setCameraPreset(activePreset, true);
  window.addEventListener('resize', () => {{
    const cw = container.clientWidth;
    const ch = container.clientHeight;
    if (!cw || !ch) return;
    camera.aspect = cw / ch;
    camera.updateProjectionMatrix();
    renderer.setSize(cw, ch);
    const activeBtn = document.querySelector('.cam-btn.active');
    if (activeBtn) {{
      activePreset = activeBtn.dataset.cam;
      moveCamPill(activeBtn);
    }}
  }});
}}

function buildCrate() {{
  crateGroup = new THREE.Group();
  scene.add(crateGroup);

  const pearlWallMat = new THREE.MeshStandardMaterial({{
    color: 0xf8fafc, roughness: 0.45, metalness: 0.04,
    transparent: true, opacity: 0.52, side: THREE.DoubleSide
  }});
  const baseSolidMat = new THREE.MeshStandardMaterial({{
    color: 0xf1f5f9, roughness: 0.55, metalness: 0.05
  }});
  const trimGreenMat = new THREE.MeshStandardMaterial({{
    color: 0x1b5e20, roughness: 0.38, metalness: 0.12
  }});
  const baffleMat = new THREE.MeshStandardMaterial({{
    color: 0x94a3b8, roughness: 0.48, transparent: true, opacity: 0.50
  }});
  const alMat = new THREE.MeshStandardMaterial({{
    color: 0xe2e8f0, roughness: 0.24, metalness: 0.80, side: THREE.DoubleSide
  }});
  const linerMat = new THREE.MeshStandardMaterial({{
    color: 0x1e293b, roughness: 0.88, side: THREE.DoubleSide
  }});
  const fanMat = new THREE.MeshStandardMaterial({{ color: 0x1e293b, roughness: 0.45, metalness: 0.3 }});

  // 1. CRISP OUTER SHELL + DEEP-GREEN STRUCTURAL FRAME RAILS
  shellGroup = new THREE.Group();
  crateGroup.add(shellGroup);

  const base = new THREE.Mesh(new THREE.BoxGeometry(BOX_L, WALL_T, BOX_W), baseSolidMat);
  base.position.set(0, WALL_T / 2, 0);
  base.castShadow = true;
  base.receiveShadow = true;
  shellGroup.add(base);

  const backW = new THREE.Mesh(new THREE.BoxGeometry(BOX_L, BOX_H, WALL_T), pearlWallMat);
  backW.position.set(0, BOX_H / 2, -BOX_W / 2 + WALL_T / 2);
  shellGroup.add(backW);

  const leftW = new THREE.Mesh(new THREE.BoxGeometry(WALL_T, BOX_H, BOX_W), pearlWallMat);
  leftW.position.set(-BOX_L / 2 + WALL_T / 2, BOX_H / 2, 0);
  shellGroup.add(leftW);

  const rightW = new THREE.Mesh(new THREE.BoxGeometry(WALL_T, BOX_H, BOX_W), pearlWallMat);
  rightW.position.set(BOX_L / 2 - WALL_T / 2, BOX_H / 2, 0);
  shellGroup.add(rightW);

  // 4 Vertical Corner Posts + Bottom/Top Emerald Rails for sharp industrial look
  const postGeom = new THREE.BoxGeometry(0.11, BOX_H, 0.11);
  [[-1, -1], [1, -1], [-1, 1], [1, 1]].forEach(([sx, sz]) => {{
    const p = new THREE.Mesh(postGeom, trimGreenMat);
    p.position.set(sx * (BOX_L / 2 - 0.04), BOX_H / 2, sz * (BOX_W / 2 - 0.04));
    p.castShadow = true;
    shellGroup.add(p);
  }});
  [0.06, BOX_H - 0.05].forEach(ry => {{
    const rFront = new THREE.Mesh(new THREE.BoxGeometry(BOX_L + 0.02, 0.09, 0.09), trimGreenMat);
    rFront.position.set(0, ry, BOX_W / 2 - 0.04);
    const rBack = rFront.clone(); rBack.position.z = -BOX_W / 2 + 0.04;
    const rLeft = new THREE.Mesh(new THREE.BoxGeometry(0.09, 0.09, BOX_W + 0.02), trimGreenMat);
    rLeft.position.set(-BOX_L / 2 + 0.04, ry, 0);
    const rRight = rLeft.clone(); rRight.position.x = BOX_L / 2 - 0.04;
    shellGroup.add(rFront, rBack, rLeft, rRight);
  }});

  // 2. INSULATED LID + 12W SOLAR PANEL (WITH GRID TEXTURE) + ESP32 BAY
  lidGroup = new THREE.Group();
  lidGroup.position.set(0, BOX_H + 0.08, 0);
  shellGroup.add(lidGroup);

  const lidSlab = new THREE.Mesh(
    new THREE.BoxGeometry(BOX_L + 0.12, 0.15, BOX_W + 0.12),
    new THREE.MeshStandardMaterial({{ color: 0xffffff, roughness: 0.42, transparent: true, opacity: 0.86 }})
  );
  lidSlab.castShadow = true;
  lidGroup.add(lidSlab);

  const solarFrame = new THREE.Mesh(
    new THREE.BoxGeometry(2.65, 0.06, 2.25),
    new THREE.MeshStandardMaterial({{ color: 0xcbd5e1, metalness: 0.72, roughness: 0.25 }})
  );
  solarFrame.position.set(-0.95, 0.105, 0.08);
  lidGroup.add(solarFrame);

  const solarCells = new THREE.Mesh(
    new THREE.BoxGeometry(2.50, 0.025, 2.10),
    new THREE.MeshStandardMaterial({{ map: makeSolarTexture(), metalness: 0.45, roughness: 0.18 }})
  );
  solarCells.position.set(-0.95, 0.14, 0.08);
  lidGroup.add(solarCells);

  // Sealed ESP32 Electronics Bay + OLED + 3 Physical Glowing LEDs
  const elecBox = new THREE.Mesh(
    new THREE.BoxGeometry(1.48, 0.18, 1.16),
    new THREE.MeshStandardMaterial({{ color: 0x0f172a, roughness: 0.35 }})
  );
  elecBox.position.set(1.45, 0.15, 0.85);
  lidGroup.add(elecBox);

  const oled = new THREE.Mesh(
    new THREE.BoxGeometry(0.68, 0.03, 0.44),
    new THREE.MeshStandardMaterial({{ color: 0x0284c7, emissive: 0x0284c7, emissiveIntensity: 0.7 }})
  );
  oled.position.set(1.30, 0.245, 0.92);
  lidGroup.add(oled);

  const ledSpecs = [
    {{ z: 0.74, on: CFG.grade === 'A', col: 0x10b981 }},
    {{ z: 0.92, on: (CFG.grade === 'B' || CFG.grade === 'C'), col: 0xf59e0b }},
    {{ z: 1.10, on: (CFG.grade === 'C' || CFG.grade === 'D'), col: 0xef4444 }},
  ];
  ledSpecs.forEach(s => {{
    const ledMesh = new THREE.Mesh(
      new THREE.SphereGeometry(0.065, 14, 12),
      new THREE.MeshStandardMaterial({{
        color: s.on ? s.col : 0x64748b,
        emissive: s.on ? s.col : 0x000000,
        emissiveIntensity: s.on ? 1.25 : 0.0,
        roughness: 0.22
      }})
    );
    ledMesh.position.set(1.92, 0.26, s.z);
    lidGroup.add(ledMesh);
  }});

  // 3. REAR 8-PLATE PERFORATED M-CYCLE CORE + DYNAMIC 1.5L WATER TANK
  mcycleGroup = new THREE.Group();
  crateGroup.add(mcycleGroup);

  const baffle = new THREE.Mesh(
    new THREE.BoxGeometry(BOX_L - 2 * WALL_T, BOX_H - WALL_T - 0.32, 0.10),
    baffleMat
  );
  baffle.position.set(0, WALL_T + 0.32 + (BOX_H - WALL_T - 0.32) / 2, -1.02);
  mcycleGroup.add(baffle);

  const plateW = 3.2, plateH = 2.45, plateT = 0.015;
  const zStart = -1.62, zStep = 0.068;
  platesArray = [];
  for (let i = 0; i < 8; i++) {{
    const pg = new THREE.Group();
    const pz = zStart + i * zStep;
    pg.position.set(-0.25, WALL_T + 0.12 + plateH / 2, pz);
    pg.userData = {{ baseZ: pz, index: i }};

    pg.add(new THREE.Mesh(new THREE.BoxGeometry(plateW, plateH, plateT), alMat));

    const wetSign = i % 2 === 0 ? 1 : -1;
    const liner = new THREE.Mesh(new THREE.BoxGeometry(plateW - 0.06, plateH - 0.28, 0.012), linerMat);
    liner.position.set(0, 0.12, wetSign * (plateT / 2 + 0.008));
    pg.add(liner);

    if (i >= 1 && i <= 6) {{
      const hGeom = new THREE.CylinderGeometry(0.036, 0.036, plateT + 0.02, 10);
      hGeom.rotateX(Math.PI / 2);
      const hMat = new THREE.MeshBasicMaterial({{ color: 0x0d9488 }});
      for (let h = 0; h < 9; h++) {{
        const hx = -plateW / 2 + 0.24 + h * ((plateW - 0.48) / 8);
        const hole = new THREE.Mesh(hGeom, hMat);
        hole.position.set(hx, -plateH / 2 + 0.15, 0);
        pg.add(hole);
      }}
    }}
    mcycleGroup.add(pg);
    platesArray.push(pg);
  }}

  // 2x 12V Intake Fans
  [-1.05, 0.55].forEach(fx => {{
    const fg = new THREE.Group();
    fg.position.set(fx, BOX_H - 0.42, -BOX_W / 2 - 0.08);
    fg.add(new THREE.Mesh(new THREE.BoxGeometry(0.62, 0.62, 0.22), fanMat));
    const hub = new THREE.Mesh(
      new THREE.CylinderGeometry(0.24, 0.24, 0.24, 18),
      new THREE.MeshStandardMaterial({{ color: 0xea580c, emissive: 0xea580c, emissiveIntensity: 0.2 }})
    );
    hub.rotation.x = Math.PI / 2;
    fg.add(hub);
    mcycleGroup.add(fg);
  }});

  // Dynamic 1.5L Gravity Water Reservoir
  const tankH = 1.35;
  const tankShell = new THREE.Mesh(
    new THREE.BoxGeometry(0.75, tankH, 0.38),
    new THREE.MeshStandardMaterial({{ color: 0xe0f2fe, transparent: true, opacity: 0.40, roughness: 0.18 }})
  );
  tankShell.position.set(1.85, BOX_H - 0.85, -BOX_W / 2 - 0.14);
  mcycleGroup.add(tankShell);

  const fillFrac = Math.max(0.06, CFG.water_pct / 100.0);
  const waterH = (tankH - 0.08) * fillFrac;
  const waterFluid = new THREE.Mesh(
    new THREE.BoxGeometry(0.67, waterH, 0.30),
    new THREE.MeshStandardMaterial({{ color: 0x0284c7, transparent: true, opacity: 0.82, roughness: 0.12 }})
  );
  waterFluid.position.set(1.85, (BOX_H - 0.85) - (tankH / 2) + 0.04 + waterH / 2, -BOX_W / 2 - 0.14);
  mcycleGroup.add(waterFluid);

  // 4. PRODUCE CHAMBER, SLATTED FALSE FLOOR, INTERIOR SENSORS & REALISTIC TROPICAL FRUITS
  produceGroup = new THREE.Group();
  crateGroup.add(produceGroup);

  const floorY = WALL_T + 0.30;
  // Clean food-grade white slatted false floor
  const slatMat = new THREE.MeshStandardMaterial({{ color: 0xf1f5f9, roughness: 0.45 }});
  for (let s = 0; s < 7; s++) {{
    const slat = new THREE.Mesh(new THREE.BoxGeometry(BOX_L - 2 * WALL_T - 0.14, 0.055, 0.27), slatMat);
    slat.position.set(0, floorY, -0.78 + s * 0.36);
    slat.receiveShadow = true;
    produceGroup.add(slat);
  }}
  // Subtle support rails underneath slats
  [-1.9, 0, 1.9].forEach(rx => {{
    const rail = new THREE.Mesh(new THREE.BoxGeometry(0.10, 0.26, 2.45), new THREE.MeshStandardMaterial({{ color: 0xcbd5e1 }}));
    rail.position.set(rx, WALL_T + 0.13, 0.30);
    produceGroup.add(rail);
  }});

  // Interior AHT20 Temp/RH Sensor (inner left wall)
  const ahtGroup = new THREE.Group();
  ahtGroup.position.set(-BOX_L / 2 + WALL_T + 0.05, 2.15, 0.25);
  ahtGroup.add(new THREE.Mesh(new THREE.BoxGeometry(0.05, 0.28, 0.24), new THREE.MeshStandardMaterial({{ color: 0x0f766e }})));
  const ahtCap = new THREE.Mesh(new THREE.BoxGeometry(0.06, 0.11, 0.11), new THREE.MeshStandardMaterial({{ color: 0xffffff }}));
  ahtCap.position.set(0.03, 0, 0);
  ahtGroup.add(ahtCap);
  produceGroup.add(ahtGroup);

  // Interior MQ-135 Volatile Gas Sensor (upper chamber headspace)
  const mqGroup = new THREE.Group();
  mqGroup.position.set(-BOX_L / 2 + WALL_T + 0.07, 2.48, 0.72);
  mqGroup.add(new THREE.Mesh(new THREE.BoxGeometry(0.06, 0.32, 0.26), new THREE.MeshStandardMaterial({{ color: 0x1d4ed8 }})));
  const mqMeshCap = new THREE.Mesh(
    new THREE.CylinderGeometry(0.095, 0.095, 0.18, 16),
    new THREE.MeshStandardMaterial({{ color: 0xe2e8f0, metalness: 0.85, roughness: 0.22 }})
  );
  mqMeshCap.rotation.z = Math.PI / 2;
  mqMeshCap.position.set(0.11, 0, 0);
  mqGroup.add(mqMeshCap);
  produceGroup.add(mqGroup);

  // --- REALISTIC TROPICAL PRODUCE ARRANGEMENT ---
  // Left Zone: 3 Banana Hands (curving naturally)
  const b1 = createBananaHand();
  b1.position.set(-1.55, floorY + 0.30, 0.10);
  b1.rotation.set(0.25, 0.45, -0.15);
  produceGroup.add(b1);

  const b2 = createBananaHand();
  b2.position.set(-1.25, floorY + 0.30, 0.92);
  b2.rotation.set(0.18, -0.35, 0.12);
  produceGroup.add(b2);

  const b3 = createBananaHand();
  b3.position.set(-1.50, floorY + 0.58, 0.48);
  b3.rotation.set(0.35, 0.10, -0.25);
  produceGroup.add(b3);

  // Center Zone: Cluster of 9 Glossy Ribbed Vine Tomatoes (2 tidy layers)
  const tomatoCoords = [
    [-0.25, 0.20, -0.15, 1.05], [0.22, 0.20, -0.18, 0.98], [0.68, 0.20, -0.10, 1.02],
    [-0.30, 0.20,  0.38, 1.00], [0.18, 0.20,  0.36, 1.08], [0.66, 0.20,  0.42, 0.96],
    [-0.08, 0.20,  0.90, 1.04], [0.42, 0.20,  0.92, 0.98],
    [ 0.18, 0.48,  0.14, 1.02]
  ];
  tomatoCoords.forEach(([tx, ty, tz, sc], idx) => {{
    const tom = createRealisticTomato(sc);
    tom.position.set(tx, floorY + ty, tz);
    tom.rotation.set((idx % 3 - 1) * 0.16, idx * 0.7, ((idx + 1) % 3 - 1) * 0.14);
    produceGroup.add(tom);
  }});

  // Right Zone: 4 Golden-Blush Mangoes + 6 Malaysian Red Chilies (Cili Kulai)
  const mangoTex = makeMangoTexture();
  [
    [1.38, 0.22, -0.12, 0.3],
    [1.82, 0.22,  0.22, 1.1],
    [1.32, 0.22,  0.58, -0.4],
    [1.62, 0.46,  0.20, 0.8]
  ].forEach(([mx, my, mz, ry]) => {{
    const m = createMango(mangoTex);
    m.position.set(mx, floorY + my, mz);
    m.rotation.set(0.15, ry, 0.1);
    produceGroup.add(m);
  }});

  [
    [1.10, 0.10, 1.02, 0.2], [1.35, 0.10, 1.15, -0.4], [1.60, 0.10, 1.00, 0.8],
    [1.22, 0.15, 1.24, 1.2], [1.55, 0.14, 1.22, -0.9], [1.80, 0.12, 0.95, 2.1]
  ].forEach(([cx, cy, cz, ry]) => {{
    const ch = createRedChili();
    ch.position.set(cx, floorY + cy, cz);
    ch.rotation.set(0.1, ry, 0.08);
    produceGroup.add(ch);
  }});

  // 5. INTERNAL KMnO4-BIOCHAR ETHYLENE SCRUBBER CARTRIDGE + 5V FAN
  scrubberGroup = new THREE.Group();
  scrubberGroup.position.set(1.45, BOX_H - 0.58, 1.28);
  crateGroup.add(scrubberGroup);

  const microFan = new THREE.Mesh(new THREE.BoxGeometry(0.46, 0.46, 0.16), fanMat);
  microFan.position.set(-0.52, 0, 0);
  scrubberGroup.add(microFan);

  const cyl = new THREE.Mesh(
    new THREE.CylinderGeometry(0.32, 0.32, 0.68, 22, 1, true),
    new THREE.MeshStandardMaterial({{ color: 0xffffff, transparent: true, opacity: 0.44, side: THREE.DoubleSide }})
  );
  cyl.rotation.z = Math.PI / 2;
  cyl.position.set(0.12, 0, 0);
  scrubberGroup.add(cyl);

  const lifeFrac = CFG.scrubber_pct / 100.0;
  const granColor = new THREE.Color(0x5c3a21).lerp(new THREE.Color(0x9333ea), lifeFrac);
  const granules = new THREE.Mesh(
    new THREE.CylinderGeometry(0.29, 0.29, 0.56, 20),
    new THREE.MeshStandardMaterial({{ color: granColor, roughness: 0.85 }})
  );
  granules.rotation.z = Math.PI / 2;
  granules.position.set(0.12, 0, 0);
  scrubberGroup.add(granules);
}}

function buildParticles() {{
  const geom = new THREE.BufferGeometry();
  const pos = new Float32Array(PARTICLE_COUNT * 3);
  const col = new Float32Array(PARTICLE_COUNT * 3);
  particleData = [];
  for (let i = 0; i < PARTICLE_COUNT; i++) {{
    particleData.push({{
      isScrub: i >= 280,
      phase: Math.random(),
      laneX: -1.65 + Math.random() * 2.85,
      chIdx: i % 3,
      wetIdx: i % 4,
      branch: Math.random() < (CFG.work_split_pct / 100) ? 'working' : 'product'
    }});
  }}
  geom.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  geom.setAttribute('color', new THREE.BufferAttribute(col, 3));
  particleSystem = new THREE.Points(geom, new THREE.PointsMaterial({{ size: 0.115, vertexColors: true, transparent: true, opacity: 0.90 }}));
  scene.add(particleSystem);
}}

function updateParticles(dt) {{
  if (!particleSystem) return;
  particleSystem.visible = showAirflow;
  if (!showAirflow) return;
  const pAttr = particleSystem.geometry.attributes.position;
  const cAttr = particleSystem.geometry.attributes.color;
  const speed = (CFG.vtot_ls / 6.0) * 0.42;
  const workFrac = CFG.work_split_pct / 100;
  const dryZs = [-1.52, -1.38, -1.24];
  const wetZs = [-1.59, -1.45, -1.31, -1.17];

  for (let i = 0; i < PARTICLE_COUNT; i++) {{
    const p = particleData[i];
    p.phase += dt * speed * (p.isScrub ? 1.15 : 1.0);
    if (p.phase >= 1.0) {{
      p.phase -= 1.0;
      p.branch = Math.random() < workFrac ? 'working' : 'product';
    }}
    let x = 0, y = 0, z = 0, r = 0, g = 0, b = 0;
    if (p.isScrub) {{
      if (!CFG.scrubber_on) {{
        x = -1.2 + p.phase * 2.4; y = 0.8 + Math.sin(p.phase * Math.PI) * 1.5; z = 0.4 + Math.cos(i) * 0.6;
        r = 0.05; g = 0.58; b = 0.53;
      }} else {{
        const t = p.phase;
        if (t < 0.35) {{
          const u = t / 0.35;
          x = -1.5 + u * 2.4; y = 2.35 + Math.sin(u * Math.PI) * 0.14; z = 1.28 + Math.sin(i * 1.7) * 0.16;
          r = 0.05; g = 0.58; b = 0.53;
        }} else if (t < 0.65) {{
          const u = (t - 0.35) / 0.30;
          x = 0.9 + u * 0.95; y = 2.52; z = 1.28;
          r = 0.55; g = 0.13; b = 0.80;
        }} else {{
          const u = (t - 0.65) / 0.35;
          x = 1.85 - u * 3.35; y = 2.52 - u * 1.65; z = 1.28 - u * 0.85;
          r = 0.01; g = 0.52; b = 0.78;
        }}
      }}
    }} else {{
      const t = p.phase;
      const dz = dryZs[p.chIdx];
      if (t < 0.14) {{
        const u = t / 0.14;
        x = p.laneX; y = 2.68; z = -2.25 + u * (dz + 2.25);
        r = 0.92; g = 0.35; b = 0.05;
      }} else if (t < 0.48) {{
        const u = (t - 0.14) / 0.34;
        x = p.laneX; y = 2.68 - u * 2.26; z = dz;
        r = 0.92 * (1 - u) + 0.01 * u; g = 0.35 * (1 - u) + 0.52 * u; b = 0.05 * (1 - u) + 0.78 * u;
      }} else if (p.branch === 'product') {{
        const u = (t - 0.48) / 0.52;
        if (u < 0.35) {{
          const v = u / 0.35; x = p.laneX; y = 0.36; z = dz + v * (1.45 - dz);
        }} else {{
          const v = (u - 0.35) / 0.65; x = p.laneX * (1 - 0.25 * v); y = 0.36 + v * 2.48; z = 0.35 + Math.sin(i * 2.1) * 0.75 + v * 0.65;
        }}
        r = 0.01; g = 0.52; b = 0.78;
      }} else {{
        const u = (t - 0.48) / 0.52;
        const wz = wetZs[p.wetIdx];
        if (u < 0.82) {{
          const v = u / 0.82; x = p.laneX; y = 0.42 + v * 2.38; z = wz;
          r = 0.05 * (1 - v) + 0.75 * v; g = 0.58 * (1 - v) + 0.15 * v; b = 0.53 * (1 - v) + 0.83 * v;
        }} else {{
          const v = (u - 0.82) / 0.18; x = p.laneX; y = 2.82 + v * 0.25; z = wz - v * 0.65;
          r = 0.75; g = 0.15; b = 0.83;
        }}
      }}
    }}
    pAttr.setXYZ(i, x, y, z);
    cAttr.setXYZ(i, r, g, b);
  }}
  pAttr.needsUpdate = true;
  cAttr.needsUpdate = true;
}}

function getPortraitZoomMultiplier() {{
  const container = document.getElementById('canvasContainer');
  if (!container) return 1.0;
  const aspect = (container.clientWidth || 720) / Math.max(1, container.clientHeight || 445);
  // Pull camera back smoothly on narrow phone portrait viewports so the full 40L crate fits
  if (aspect < 0.75) return 1.42;
  if (aspect < 1.05) return 1.22;
  return 1.0;
}}

function setCameraPreset(preset, instant) {{
  const mult = getPortraitZoomMultiplier();
  const endPos = new THREE.Vector3(7.0 * mult, 4.9 * mult, 7.4 * mult);
  const endLook = new THREE.Vector3(0, 1.38, 0);
  if (preset === 'mcycle') {{ endPos.set(4.5 * mult, 2.3 * mult, -2.7 * mult); endLook.set(-0.2, 1.5, -1.35); }}
  else if (preset === 'bottom') {{ endPos.set(5.4 * mult, 1.1 * mult, 4.2 * mult); endLook.set(0, 0.55, -0.35); }}
  else if (preset === 'top') {{ endPos.set(0.01, 9.0 * mult, 0.4); endLook.set(0, 1.4, 0); }}

  if (instant) {{
    camera.position.copy(endPos);
    controls.target.copy(endLook);
    controls.update();
  }} else {{
    camAnim = {{ startPos: camera.position.clone(), endPos, startLook: controls.target.clone(), endLook, p: 0 }};
  }}
  document.querySelectorAll('.cam-btn').forEach(b => {{
    const active = b.dataset.cam === preset;
    b.classList.toggle('active', active);
    if (active) moveCamPill(b);
  }});
}}

document.querySelectorAll('.cam-btn').forEach(btn => {{
  btn.addEventListener('click', () => setCameraPreset(btn.dataset.cam, false));
}});

const btnExplode = document.getElementById('btnExplode');
if (exploded) btnExplode.classList.add('explode-on');
btnExplode.addEventListener('click', () => {{
  exploded = !exploded;
  targetExplode = exploded ? 1.0 : 0.0;
  btnExplode.classList.toggle('explode-on', exploded);
}});

document.getElementById('btnShell').addEventListener('click', (e) => {{
  showShell = !showShell;
  e.target.classList.toggle('on', showShell);
}});
document.getElementById('btnProduce').addEventListener('click', (e) => {{
  showProduce = !showProduce;
  e.target.classList.toggle('on', showProduce);
}});
document.getElementById('btnAirflow').addEventListener('click', (e) => {{
  showAirflow = !showAirflow;
  e.target.classList.toggle('on', showAirflow);
}});

let lastTs = 0;
function animate(ts) {{
  requestAnimationFrame(animate);
  const dt = lastTs ? Math.min(0.05, (ts - lastTs) / 1000) : 0.016;
  lastTs = ts;

  currentExplode += (targetExplode - currentExplode) * 0.09;
  if (lidGroup) lidGroup.position.y = BOX_H + 0.08 + currentExplode * 1.45;
  if (scrubberGroup) {{
    scrubberGroup.position.z = 1.28 + currentExplode * 1.1;
    scrubberGroup.position.y = BOX_H - 0.58 + currentExplode * 0.35;
  }}
  if (produceGroup) produceGroup.position.z = currentExplode * 0.6;
  platesArray.forEach((pg, idx) => {{
    pg.position.z = pg.userData.baseZ - currentExplode * (0.25 + (7 - idx) * 0.14);
  }});
  if (shellGroup) shellGroup.visible = showShell;
  if (produceGroup) produceGroup.visible = showProduce;

  if (camAnim) {{
    camAnim.p = Math.min(1, camAnim.p + dt * 2.5);
    const e = 1 - Math.pow(1 - camAnim.p, 3);
    camera.position.lerpVectors(camAnim.startPos, camAnim.endPos, e);
    controls.target.lerpVectors(camAnim.startLook, camAnim.endLook, e);
    if (camAnim.p >= 1) camAnim = null;
  }}

  updateParticles(dt);
  controls.update();
  renderer.render(scene, camera);
}}

window.addEventListener('load', () => {{
  init3D();
  setTimeout(() => {{
    const active = document.querySelector('.cam-btn.active');
    if (active) moveCamPill(active);
  }}, 60);
  requestAnimationFrame(animate);
}});
</script>
</body>
</html>
"""
    components.html(html, height=height, scrolling=False)
