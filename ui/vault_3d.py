"""
Flagship 3D Bio-vault viewport (Three.js, embedded via st.components.v1.html).

Product-showcase polish:
- Cream studio backdrop that matches the dashboard theme
- ONE slim HUD card (ESP32 OLED readout + LEDs + tank / scrubber / outside temp), nothing else over the crate
- Collapsible airflow key, compact toolbar (icons-only on phones)
- Tap / click any part (M-Cycle plates, KMnO4 scrubber, AHT20, MQ-135, OLED, LEDs, tank, fans,
  solar panel, produce) for a short callout with its live value
- Realistic procedural banana hands, vine tomatoes, red chilies and mangoes
- Live sync: grade/LEDs, OLED values, water tank level, scrubber granule colour
"""

from __future__ import annotations

import json

from ui.embed import embed_html

_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<link rel="preconnect" href="https://fonts.googleapis.com" />
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
<link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@500;600;700;800&family=JetBrains+Mono:wght@500;600;700&display=swap" rel="stylesheet" media="print" onload="this.media='all'" />
<script src="https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js"></script>
<script src="https://cdn.jsdelivr.net/npm/three@0.128.0/examples/js/controls/OrbitControls.js"></script>
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { font-family: 'Plus Jakarta Sans', -apple-system, sans-serif; background: transparent; overflow: hidden; user-select: none; }
  .vault-shell {
    width: 100%; height: __SHELL_H__px; border-radius: 18px; border: 1px solid #F0E6D6; overflow: hidden;
    display: flex; flex-direction: column; background: #FFFFFF; box-shadow: 0 8px 26px rgba(28, 43, 34, 0.07);
  }
  .toolbar {
    background: #FFFFFF; border-bottom: 1px solid #F3EDE0; padding: 8px 12px; display: flex; align-items: center;
    justify-content: space-between; flex-wrap: wrap; gap: 8px; z-index: 5;
  }
  .cam-track { position: relative; display: inline-flex; align-items: center; gap: 2px; background: #FBF4E8; border: 1px solid #F0E6D6; border-radius: 11px; padding: 3px; }
  .cam-pill {
    position: absolute; top: 3px; left: 3px; height: calc(100% - 6px); border-radius: 8px; background: #1F7A4D;
    box-shadow: 0 2px 0 #14573A; transition: transform .36s cubic-bezier(0.34,1.56,0.64,1), width .36s cubic-bezier(0.34,1.56,0.64,1);
    pointer-events: none; z-index: 0;
  }
  .cam-btn { position: relative; z-index: 1; border: none; background: transparent; color: #3B4A41; font-family: inherit; font-size: 11.5px; font-weight: 700; padding: 5px 10px; border-radius: 8px; cursor: pointer; transition: color .18s; display: inline-flex; gap: 5px; align-items: center; }
  .cam-btn.active { color: #FFFFFF; }
  .layer-group { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
  .tog-btn {
    border: 1px solid #F0E6D6; background: #FFFFFF; color: #3B4A41; font-family: inherit; font-size: 11.5px; font-weight: 700;
    padding: 5px 10px; border-radius: 9px; cursor: pointer; box-shadow: 0 2px 0 #F0E6D6; transition: transform .12s, box-shadow .12s, border-color .15s;
  }
  .tog-btn:hover { transform: translateY(-1px); border-color: #F59E0B; }
  .tog-btn:active { transform: translateY(1px); box-shadow: 0 0 0 #F0E6D6; }
  .tog-btn.on { background: #E8F5EC; border-color: #A7D7B8; color: #14573A; }
  .tog-btn.explode-on { background: #FFF4DB; border-color: #F59E0B; color: #9A5B00; }

  .viewport { position: relative; flex: 1; width: 100%; background: radial-gradient(circle at 50% 30%, #FFFDF8 0%, #FBF3E4 60%, #F1E7D3 100%); cursor: grab; touch-action: none; }
  .viewport:active { cursor: grabbing; }

  /* Single slim HUD */
  .hud {
    position: absolute; top: 12px; left: 12px; z-index: 10; pointer-events: none; background: rgba(255,255,255,0.93);
    backdrop-filter: blur(10px); -webkit-backdrop-filter: blur(10px); border: 1px solid #F0E6D6; border-radius: 14px;
    padding: 9px 13px; box-shadow: 0 6px 18px rgba(28,43,34,0.08); min-width: 214px;
  }
  .hud-top { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-bottom: 4px; }
  .hud-tag { font-family: 'JetBrains Mono', monospace; font-size: 9.5px; font-weight: 700; text-transform: uppercase; letter-spacing: .05em; color: #6B7A70; }
  .led-strip { display: inline-flex; gap: 5px; align-items: center; }
  .led { width: 9px; height: 9px; border-radius: 50%; }
  .hud-main { display: flex; align-items: baseline; gap: 10px; font-family: 'JetBrains Mono', monospace; }
  .hud-temp { font-size: 17px; font-weight: 700; color: #0284C7; }
  .hud-rh { font-size: 11px; color: #4B5A51; font-weight: 600; }
  .hud-grade { font-size: 11.5px; font-weight: 800; padding: 2px 8px; border-radius: 999px; color: #FFFFFF; }
  .hud-sub { font-family: 'JetBrains Mono', monospace; font-size: 10.5px; color: #3B4A41; margin-top: 3px; }
  .hud-sub.dim { color: #6B7A70; font-size: 9.5px; margin-top: 2px; }

  /* Collapsible airflow key + callout + hint */
  .legend-btn {
    position: absolute; bottom: 10px; left: 12px; z-index: 11; border: 1px solid #F0E6D6; background: rgba(255,255,255,0.94);
    color: #3B4A41; font-family: inherit; font-size: 11px; font-weight: 700; padding: 6px 11px; border-radius: 10px; cursor: pointer;
    box-shadow: 0 2px 0 #F0E6D6;
  }
  .legend-panel {
    position: absolute; bottom: 46px; left: 12px; z-index: 11; display: none; background: rgba(255,255,255,0.96); border: 1px solid #F0E6D6;
    border-radius: 12px; padding: 8px 11px; font-family: 'JetBrains Mono', monospace; font-size: 10px; color: #3B4A41;
    box-shadow: 0 8px 20px rgba(28,43,34,0.1);
  }
  .legend-panel.open { display: block; }
  .leg-item { display: flex; align-items: center; gap: 6px; padding: 2px 0; }
  .leg-dot { width: 8px; height: 8px; border-radius: 50%; display: inline-block; }
  .hint { position: absolute; bottom: 12px; right: 12px; z-index: 10; pointer-events: none; font-family: 'JetBrains Mono', monospace; font-size: 9.5px; color: #6B7A70; background: rgba(255,255,255,0.85); padding: 4px 8px; border-radius: 8px; border: 1px solid #F0E6D6; }

  .callout {
    position: absolute; right: 12px; bottom: 46px; z-index: 12; width: min(270px, calc(100% - 24px)); display: none;
    background: rgba(255,255,255,0.97); border: 1px solid #F0E6D6; border-left: 4px solid #F59E0B; border-radius: 13px;
    padding: 10px 12px 10px 13px; box-shadow: 0 10px 26px rgba(28,43,34,0.14);
  }
  .callout.open { display: block; }
  .co-title { font-size: 12.5px; font-weight: 800; color: #1C2B22; padding-right: 18px; }
  .co-desc { font-size: 11px; color: #4B5A51; margin-top: 3px; line-height: 1.4; }
  .co-live { font-family: 'JetBrains Mono', monospace; font-size: 11px; font-weight: 700; color: #14573A; margin-top: 5px; }
  .co-x { position: absolute; top: 6px; right: 8px; border: none; background: transparent; font-size: 13px; color: #6B7A70; cursor: pointer; }

  @media (max-width: 560px) {
    .toolbar { padding: 6px 8px; gap: 6px; }
    .cam-track { width: 100%; justify-content: space-between; }
    .cam-btn { flex: 1; justify-content: center; padding: 6px 4px; }
    .cam-btn .tx { display: none; }
    .layer-group { width: 100%; justify-content: space-between; gap: 4px; }
    .tog-btn { flex: 1; text-align: center; font-size: 10.5px; padding: 5px 4px; }
    .hud { top: 8px; left: 8px; padding: 6px 9px; min-width: 168px; border-radius: 11px; }
    .hud-temp { font-size: 14px; } .hud-rh { font-size: 10px; } .hud-grade { font-size: 10px; padding: 1px 6px; }
    .hud-sub { font-size: 9.5px; } .hud-sub.dim { display: none; }
    .hint { display: none; }
    .callout { left: 8px; right: 8px; width: auto; bottom: 44px; }
  }
</style>
</head>
<body>
<div class="vault-shell">
  <div class="toolbar">
    <div class="cam-track" id="camTrack">
      <div class="cam-pill" id="camPill"></div>
      <button class="cam-btn" data-cam="iso" title="Isometric view"><span>🧊</span><span class="tx">Isometric</span></button>
      <button class="cam-btn" data-cam="mcycle" title="M-Cycle core"><span>🌀</span><span class="tx">M-Cycle Core</span></button>
      <button class="cam-btn" data-cam="bottom" title="Bottom split holes"><span>🕳️</span><span class="tx">Bottom Split</span></button>
      <button class="cam-btn" data-cam="top" title="Top airflow"><span>🌬️</span><span class="tx">Top Airflow</span></button>
    </div>
    <div class="layer-group">
      <button id="btnExplode" class="tog-btn">❖ Exploded</button>
      <button id="btnShell" class="tog-btn on">Shell</button>
      <button id="btnProduce" class="tog-btn on">Produce</button>
      <button id="btnAirflow" class="tog-btn on">Airflow</button>
    </div>
  </div>

  <div class="viewport" id="canvasContainer">
    <div class="hud">
      <div class="hud-top">
        <span class="hud-tag">ESP32 OLED · <span id="hudBatch"></span></span>
        <span class="led-strip"><span class="led" id="ledG"></span><span class="led" id="ledY"></span><span class="led" id="ledR"></span></span>
      </div>
      <div class="hud-main">
        <span class="hud-temp" id="hudTemp"></span>
        <span class="hud-rh" id="hudRh"></span>
        <span class="hud-grade" id="hudGrade"></span>
      </div>
      <div class="hud-sub">Shelf life <strong id="hudLife"></strong> · Gas <strong id="hudGas"></strong></div>
      <div class="hud-sub dim">Outside <span id="pAmb"></span> · Tank <span id="pTank"></span> · KMnO<sub>4</sub> <span id="pScrub"></span></div>
    </div>

    <button class="legend-btn" id="legendBtn">ⓘ Airflow key</button>
    <div class="legend-panel" id="legendPanel">
      <div class="leg-item"><span class="leg-dot" style="background:#EA580C;"></span>Warm intake (100%)</div>
      <div class="leg-item"><span class="leg-dot" style="background:#0284C7;"></span>Cooled product air (<span id="lProd">60</span>%)</div>
      <div class="leg-item"><span class="leg-dot" style="background:#0D9488;"></span>Wet working air (<span id="lWork">40</span>%)</div>
      <div class="leg-item"><span class="leg-dot" style="background:#C026D3;"></span>Exhaust</div>
      <div class="leg-item"><span class="leg-dot" style="background:#7E22CE;"></span>KMnO<sub>4</sub> scrubber loop</div>
    </div>
    <div class="callout" id="callout">
      <button class="co-x" id="calloutX">✕</button>
      <div class="co-title" id="coTitle"></div>
      <div class="co-desc" id="coDesc"></div>
      <div class="co-live" id="coLive"></div>
    </div>
    <div class="hint">Drag: rotate · Scroll: zoom · Tap a part for details</div>
  </div>
</div>

<script>
const CFG = __CFG__;

// ---------------- HUD ----------------
const gradeColors = { A: '#1F7A4D', B: '#D97706', C: '#EA580C', D: '#E8452C' };
document.getElementById('hudBatch').textContent = CFG.selected_batch;
document.getElementById('hudTemp').textContent = CFG.temp_now.toFixed(1) + '°C';
document.getElementById('hudRh').textContent = CFG.rh_now.toFixed(0) + '% RH';
const gEl = document.getElementById('hudGrade');
gEl.textContent = 'GR ' + CFG.grade;
gEl.style.background = gradeColors[CFG.grade] || '#1F7A4D';
document.getElementById('hudLife').textContent = CFG.pred_rem.toFixed(1) + 'h';
document.getElementById('hudGas').textContent = CFG.gas_now.toFixed(0) + ' ppm';
document.getElementById('ledG').style.background = CFG.grade === 'A' ? '#10B981' : '#D9D2C3';
document.getElementById('ledY').style.background = (CFG.grade === 'B' || CFG.grade === 'C') ? '#F59E0B' : '#D9D2C3';
document.getElementById('ledR').style.background = (CFG.grade === 'C' || CFG.grade === 'D') ? '#EF4444' : '#D9D2C3';
document.getElementById('pAmb').textContent = CFG.ambient_temp.toFixed(1) + '°C';
document.getElementById('pTank').textContent = CFG.water_pct + '%';
document.getElementById('pScrub').textContent = CFG.scrubber_pct + '%';
document.getElementById('lWork').textContent = CFG.work_split_pct;
document.getElementById('lProd').textContent = (100 - CFG.work_split_pct);

document.getElementById('legendBtn').addEventListener('click', () => document.getElementById('legendPanel').classList.toggle('open'));

function moveCamPill(btn) {
  const track = document.getElementById('camTrack');
  const pill = document.getElementById('camPill');
  if (!track || !pill || !btn) return;
  const tr = track.getBoundingClientRect();
  const br = btn.getBoundingClientRect();
  pill.style.width = br.width + 'px';
  pill.style.transform = 'translateX(' + (br.left - tr.left + track.scrollLeft - 3) + 'px)';
}

// ---------------- Procedural textures ----------------
function makeSolarTexture() {
  const c = document.createElement('canvas'); c.width = 256; c.height = 256;
  const ctx = c.getContext('2d');
  ctx.fillStyle = '#0f295c'; ctx.fillRect(0, 0, 256, 256);
  ctx.strokeStyle = '#60a5fa'; ctx.lineWidth = 2;
  for (let i = 0; i <= 8; i++) {
    ctx.beginPath(); ctx.moveTo(i * 32, 0); ctx.lineTo(i * 32, 256); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(0, i * 32); ctx.lineTo(256, i * 32); ctx.stroke();
  }
  const tex = new THREE.CanvasTexture(c); tex.anisotropy = 4; return tex;
}
function makeMangoTexture() {
  const c = document.createElement('canvas'); c.width = 128; c.height = 128;
  const ctx = c.getContext('2d');
  const g = ctx.createLinearGradient(0, 0, 0, 128);
  g.addColorStop(0.0, '#65a30d'); g.addColorStop(0.35, '#eab308'); g.addColorStop(0.72, '#f97316'); g.addColorStop(1.0, '#dc2626');
  ctx.fillStyle = g; ctx.fillRect(0, 0, 128, 128);
  return new THREE.CanvasTexture(c);
}

// ---------------- Realistic produce ----------------
function taperTube(curve, segs, radSegs, radius, scaleFn) {
  const geom = new THREE.TubeGeometry(curve, segs, radius, radSegs, false);
  const pos = geom.attributes.position; const v = new THREE.Vector3();
  for (let i = 0; i <= segs; i++) {
    const u = i / segs; const center = curve.getPointAt(u); const s = scaleFn(u);
    for (let j = 0; j <= radSegs; j++) {
      const idx = i * (radSegs + 1) + j;
      v.fromBufferAttribute(pos, idx).sub(center).multiplyScalar(s).add(center);
      pos.setXYZ(idx, v.x, v.y, v.z);
    }
  }
  geom.computeVertexNormals();
  return geom;
}
function createBananaHand() {
  const hand = new THREE.Group();
  const skinMat = new THREE.MeshStandardMaterial({ color: 0xfacc15, roughness: 0.42, metalness: 0.02 });
  const tipMat = new THREE.MeshStandardMaterial({ color: 0x451a03, roughness: 0.9 });
  const stemMat = new THREE.MeshStandardMaterial({ color: 0x4d7c0f, roughness: 0.78 });
  const crown = new THREE.Mesh(new THREE.CylinderGeometry(0.06, 0.085, 0.42, 10), stemMat);
  crown.rotation.z = Math.PI / 2; crown.position.set(0, 0.25, -0.05); hand.add(crown);
  for (let f = 0; f < 5; f++) {
    const fg = new THREE.Group();
    const curve = new THREE.QuadraticBezierCurve3(new THREE.Vector3(0, 0.23, -0.04), new THREE.Vector3(0, 0.02, 0.24), new THREE.Vector3(0, -0.24, 0.06));
    const body = new THREE.Mesh(taperTube(curve, 12, 8, 0.068, u => Math.sin(u * Math.PI) * 0.85 + 0.22), skinMat);
    body.castShadow = true; fg.add(body);
    const tip = new THREE.Mesh(new THREE.SphereGeometry(0.022, 8, 6), tipMat); tip.position.set(0, -0.245, 0.06); fg.add(tip);
    const ped = new THREE.Mesh(new THREE.CylinderGeometry(0.018, 0.026, 0.07, 6), stemMat); ped.position.set(0, 0.24, -0.04); fg.add(ped);
    fg.position.set((f - 2) * 0.11, 0, Math.abs(f - 2) * -0.02); fg.rotation.y = (f - 2) * 0.08;
    hand.add(fg);
  }
  return hand;
}
function createTomato(scale) {
  const g = new THREE.Group();
  const geom = new THREE.SphereGeometry(0.20, 22, 16); const pos = geom.attributes.position;
  for (let i = 0; i < pos.count; i++) {
    let x = pos.getX(i), y = pos.getY(i), z = pos.getZ(i);
    const rib = 1.0 + 0.045 * Math.cos(5 * Math.atan2(z, x));
    y *= 0.82; if (y > 0.11) y -= 0.035 * Math.exp(-(x * x + z * z) * 45);
    pos.setXYZ(i, x * rib, y, z * rib);
  }
  geom.computeVertexNormals();
  const body = new THREE.Mesh(geom, new THREE.MeshStandardMaterial({ color: 0xdc2626, roughness: 0.18, metalness: 0.05 }));
  body.castShadow = true; g.add(body);
  const leafMat = new THREE.MeshStandardMaterial({ color: 0x15803d, roughness: 0.65, side: THREE.DoubleSide });
  for (let k = 0; k < 5; k++) {
    const sepal = new THREE.Mesh(new THREE.ConeGeometry(0.028, 0.11, 4), leafMat); const a = (k / 5) * Math.PI * 2;
    sepal.position.set(Math.cos(a) * 0.055, 0.155, Math.sin(a) * 0.055); sepal.rotation.z = -Math.cos(a) * 1.15; sepal.rotation.x = Math.sin(a) * 1.15; g.add(sepal);
  }
  const stem = new THREE.Mesh(new THREE.CylinderGeometry(0.012, 0.016, 0.09, 6), leafMat); stem.position.y = 0.19; stem.rotation.z = 0.18; g.add(stem);
  g.scale.setScalar(scale); return g;
}
function createChili() {
  const g = new THREE.Group();
  const curve = new THREE.QuadraticBezierCurve3(new THREE.Vector3(0, 0, 0), new THREE.Vector3(0.14, 0.04, 0.06), new THREE.Vector3(0.34, -0.04, 0.02));
  const pod = new THREE.Mesh(taperTube(curve, 10, 8, 0.044, u => Math.pow(1.0 - u, 0.72) * 0.95 + 0.06), new THREE.MeshStandardMaterial({ color: 0xb91c1c, roughness: 0.22, metalness: 0.05 }));
  pod.castShadow = true; g.add(pod);
  const capMat = new THREE.MeshStandardMaterial({ color: 0x166534, roughness: 0.6 });
  const cap = new THREE.Mesh(new THREE.SphereGeometry(0.044, 8, 6), capMat); cap.scale.set(0.7, 1, 1); g.add(cap);
  const stem = new THREE.Mesh(new THREE.CylinderGeometry(0.008, 0.012, 0.09, 6), capMat); stem.rotation.z = Math.PI / 2 + 0.3; stem.position.set(-0.05, 0.02, 0); g.add(stem);
  return g;
}
function createMango(tex) {
  const g = new THREE.Group();
  const geom = new THREE.SphereGeometry(0.22, 20, 16); geom.scale(1.28, 0.88, 0.92);
  const body = new THREE.Mesh(geom, new THREE.MeshStandardMaterial({ map: tex, roughness: 0.28, metalness: 0.04 }));
  body.castShadow = true; g.add(body);
  const stem = new THREE.Mesh(new THREE.CylinderGeometry(0.012, 0.016, 0.07, 6), new THREE.MeshStandardMaterial({ color: 0x3f6212, roughness: 0.7 }));
  stem.position.set(-0.27, 0.04, 0); stem.rotation.z = Math.PI / 2; g.add(stem);
  return g;
}

// ---------------- Scene ----------------
const BOX_L = 5.2, BOX_W = 3.8, BOX_H = 3.1, WALL_T = 0.20;
let scene, camera, renderer, controls;
let crateGroup, shellGroup, lidGroup, mcycleGroup, produceGroup, scrubberGroup;
let platesArray = [], particleSystem, particleData = [];
const PARTICLE_COUNT = 420;
const pickables = [];
let showShell = true, showProduce = true, showAirflow = true;
let exploded = CFG.exploded_default;
let targetExplode = exploded ? 1.0 : 0.0;
let currentExplode = targetExplode;
let camAnim = null;

function tag(obj, info) {
  obj.traverse(o => { if (o.isMesh) { o.userData.info = info; pickables.push(o); } });
}
function isShown(o) { while (o) { if (!o.visible) return false; o = o.parent; } return true; }

function init3D() {
  const container = document.getElementById('canvasContainer');
  const w = container.clientWidth || 720, h = container.clientHeight || 445;
  scene = new THREE.Scene();
  camera = new THREE.PerspectiveCamera(39, w / h, 0.1, 100);
  renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  renderer.setSize(w, h);
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  renderer.toneMapping = THREE.ACESFilmicToneMapping; renderer.toneMappingExposure = 1.06;
  container.insertBefore(renderer.domElement, container.firstChild);

  controls = new THREE.OrbitControls(camera, renderer.domElement);
  controls.enableDamping = true; controls.dampingFactor = 0.06; controls.minDistance = 2.8; controls.maxDistance = 17.0;
  controls.target.set(0, 1.4, 0);

  scene.add(new THREE.HemisphereLight(0xffffff, 0xf1e7d3, 0.95));
  const key = new THREE.DirectionalLight(0xfffdf8, 1.05);
  key.position.set(8, 14, 9); key.castShadow = true; key.shadow.mapSize.set(512, 512);
  Object.assign(key.shadow.camera, { near: 2, far: 30, left: -6, right: 6, top: 6, bottom: -6 }); key.shadow.bias = -0.001;
  scene.add(key);
  const rim = new THREE.DirectionalLight(0xe0f2fe, 0.4); rim.position.set(-8, 6, -6); scene.add(rim);

  const floor = new THREE.Mesh(new THREE.PlaneGeometry(24, 24), new THREE.ShadowMaterial({ opacity: 0.13 }));
  floor.rotation.x = -Math.PI / 2; floor.position.y = -0.01; floor.receiveShadow = true; scene.add(floor);

  buildCrate();
  buildParticles();
  setCameraPreset(CFG.camera_preset, true);

  // Click / tap callouts (ignore drags)
  const raycaster = new THREE.Raycaster(); const mouse = new THREE.Vector2();
  let downX = 0, downY = 0;
  renderer.domElement.addEventListener('pointerdown', e => { downX = e.clientX; downY = e.clientY; });
  renderer.domElement.addEventListener('pointerup', e => {
    if (Math.hypot(e.clientX - downX, e.clientY - downY) > 5) return;
    const rect = renderer.domElement.getBoundingClientRect();
    mouse.x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
    mouse.y = -((e.clientY - rect.top) / rect.height) * 2 + 1;
    raycaster.setFromCamera(mouse, camera);
    const hits = raycaster.intersectObjects(pickables.filter(isShown), false);
    if (hits.length && hits[0].object.userData.info) showCallout(hits[0].object.userData.info);
    else hideCallout();
  });
  document.getElementById('calloutX').addEventListener('click', hideCallout);

  window.addEventListener('resize', () => {
    const cw = container.clientWidth, ch = container.clientHeight;
    if (!cw || !ch) return;
    camera.aspect = cw / ch; camera.updateProjectionMatrix(); renderer.setSize(cw, ch);
    const ab = document.querySelector('.cam-btn.active'); if (ab) moveCamPill(ab);
  });
}
function showCallout(info) {
  document.getElementById('coTitle').textContent = info.title;
  document.getElementById('coDesc').textContent = info.desc;
  document.getElementById('coLive').textContent = info.live || '';
  document.getElementById('callout').classList.add('open');
}
function hideCallout() { document.getElementById('callout').classList.remove('open'); }

function buildCrate() {
  crateGroup = new THREE.Group(); scene.add(crateGroup);
  const pearlWallMat = new THREE.MeshStandardMaterial({ color: 0xfffdf8, roughness: 0.45, metalness: 0.04, transparent: true, opacity: 0.5, side: THREE.DoubleSide });
  const baseSolidMat = new THREE.MeshStandardMaterial({ color: 0xf5efe3, roughness: 0.55, metalness: 0.05 });
  const trimMat = new THREE.MeshStandardMaterial({ color: 0x1f7a4d, roughness: 0.38, metalness: 0.12 });
  const baffleMat = new THREE.MeshStandardMaterial({ color: 0x94a3b8, roughness: 0.48, transparent: true, opacity: 0.5 });
  const alMat = new THREE.MeshStandardMaterial({ color: 0xe2e8f0, roughness: 0.24, metalness: 0.8, side: THREE.DoubleSide });
  const linerMat = new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.88, side: THREE.DoubleSide });
  const fanMat = new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.45, metalness: 0.3 });

  // Shell + frame rails
  shellGroup = new THREE.Group(); crateGroup.add(shellGroup);
  const base = new THREE.Mesh(new THREE.BoxGeometry(BOX_L, WALL_T, BOX_W), baseSolidMat);
  base.position.set(0, WALL_T / 2, 0); base.castShadow = true; base.receiveShadow = true; shellGroup.add(base);
  const backW = new THREE.Mesh(new THREE.BoxGeometry(BOX_L, BOX_H, WALL_T), pearlWallMat); backW.position.set(0, BOX_H / 2, -BOX_W / 2 + WALL_T / 2); shellGroup.add(backW);
  const leftW = new THREE.Mesh(new THREE.BoxGeometry(WALL_T, BOX_H, BOX_W), pearlWallMat); leftW.position.set(-BOX_L / 2 + WALL_T / 2, BOX_H / 2, 0); shellGroup.add(leftW);
  const rightW = new THREE.Mesh(new THREE.BoxGeometry(WALL_T, BOX_H, BOX_W), pearlWallMat); rightW.position.set(BOX_L / 2 - WALL_T / 2, BOX_H / 2, 0); shellGroup.add(rightW);
  const postGeom = new THREE.BoxGeometry(0.11, BOX_H, 0.11);
  [[-1, -1], [1, -1], [-1, 1], [1, 1]].forEach(([sx, sz]) => {
    const p = new THREE.Mesh(postGeom, trimMat); p.position.set(sx * (BOX_L / 2 - 0.04), BOX_H / 2, sz * (BOX_W / 2 - 0.04)); p.castShadow = true; shellGroup.add(p);
  });
  [0.06, BOX_H - 0.05].forEach(ry => {
    const rf = new THREE.Mesh(new THREE.BoxGeometry(BOX_L + 0.02, 0.09, 0.09), trimMat); rf.position.set(0, ry, BOX_W / 2 - 0.04);
    const rb = rf.clone(); rb.position.z = -BOX_W / 2 + 0.04;
    const rl = new THREE.Mesh(new THREE.BoxGeometry(0.09, 0.09, BOX_W + 0.02), trimMat); rl.position.set(-BOX_L / 2 + 0.04, ry, 0);
    const rr = rl.clone(); rr.position.x = BOX_L / 2 - 0.04;
    shellGroup.add(rf, rb, rl, rr);
  });

  // Lid, 12 W solar panel, ESP32 bay, OLED, 3 LEDs
  lidGroup = new THREE.Group(); lidGroup.position.set(0, BOX_H + 0.08, 0); shellGroup.add(lidGroup);
  const lidSlab = new THREE.Mesh(new THREE.BoxGeometry(BOX_L + 0.12, 0.15, BOX_W + 0.12), new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.42, transparent: true, opacity: 0.86 }));
  lidSlab.castShadow = true; lidGroup.add(lidSlab);
  const solarGroup = new THREE.Group(); lidGroup.add(solarGroup);
  const sFrame = new THREE.Mesh(new THREE.BoxGeometry(2.65, 0.06, 2.25), new THREE.MeshStandardMaterial({ color: 0xcbd5e1, metalness: 0.72, roughness: 0.25 })); sFrame.position.set(-0.95, 0.105, 0.08);
  const sCells = new THREE.Mesh(new THREE.BoxGeometry(2.5, 0.025, 2.1), new THREE.MeshStandardMaterial({ map: makeSolarTexture(), metalness: 0.45, roughness: 0.18 })); sCells.position.set(-0.95, 0.14, 0.08);
  solarGroup.add(sFrame, sCells);
  tag(solarGroup, { title: '12 W solar panel', desc: 'Keeps the battery charged so the fans and ESP32 run fully off-grid.', live: 'Powers 2 intake fans + scrubber fan + ESP32' });

  const espGroup = new THREE.Group(); lidGroup.add(espGroup);
  const elec = new THREE.Mesh(new THREE.BoxGeometry(1.48, 0.18, 1.16), new THREE.MeshStandardMaterial({ color: 0x0f172a, roughness: 0.35 })); elec.position.set(1.45, 0.15, 0.85);
  const oled = new THREE.Mesh(new THREE.BoxGeometry(0.68, 0.03, 0.44), new THREE.MeshStandardMaterial({ color: 0x0284c7, emissive: 0x0284c7, emissiveIntensity: 0.7 })); oled.position.set(1.3, 0.245, 0.92);
  espGroup.add(elec, oled);
  tag(espGroup, { title: 'ESP32 + SSD1306 OLED', desc: 'Runs the offline Ridge model every 15 minutes and shows grade and hours left on the crate.', live: 'Grade ' + CFG.grade + ' · ' + CFG.pred_rem.toFixed(1) + ' h left' });

  const ledGroup = new THREE.Group(); lidGroup.add(ledGroup);
  [{ z: 0.74, on: CFG.grade === 'A', col: 0x10b981 }, { z: 0.92, on: (CFG.grade === 'B' || CFG.grade === 'C'), col: 0xf59e0b }, { z: 1.10, on: (CFG.grade === 'C' || CFG.grade === 'D'), col: 0xef4444 }].forEach(s => {
    const m = new THREE.Mesh(new THREE.SphereGeometry(0.065, 14, 12), new THREE.MeshStandardMaterial({ color: s.on ? s.col : 0x8b8577, emissive: s.on ? s.col : 0x000000, emissiveIntensity: s.on ? 1.25 : 0.0, roughness: 0.22 }));
    m.position.set(1.92, 0.26, s.z); ledGroup.add(m);
  });
  tag(ledGroup, { title: 'Status LEDs (GPIO 25 / 26 / 27)', desc: 'Green = Grade A, yellow = B or C, red = C or D. Visible from across the field.', live: 'Now showing Grade ' + CFG.grade });

  // M-Cycle core
  mcycleGroup = new THREE.Group(); crateGroup.add(mcycleGroup);
  const baffle = new THREE.Mesh(new THREE.BoxGeometry(BOX_L - 2 * WALL_T, BOX_H - WALL_T - 0.32, 0.10), baffleMat);
  baffle.position.set(0, WALL_T + 0.32 + (BOX_H - WALL_T - 0.32) / 2, -1.02); mcycleGroup.add(baffle);
  const plateW = 3.2, plateH = 2.45, plateT = 0.015, zStart = -1.62, zStep = 0.068;
  const coreInfo = { title: '8-plate M-Cycle core', desc: '3 dry + 4 wet channels with 54 x 6 mm split holes cool the air below wet-bulb with no refrigerant.', live: 'Supply cooling vs outside: ' + (CFG.ambient_temp - CFG.temp_now).toFixed(1) + ' °C' };
  platesArray = [];
  for (let i = 0; i < 8; i++) {
    const pg = new THREE.Group(); const pz = zStart + i * zStep;
    pg.position.set(-0.25, WALL_T + 0.12 + plateH / 2, pz); pg.userData = { baseZ: pz, index: i };
    pg.add(new THREE.Mesh(new THREE.BoxGeometry(plateW, plateH, plateT), alMat));
    const wetSign = i % 2 === 0 ? 1 : -1;
    const liner = new THREE.Mesh(new THREE.BoxGeometry(plateW - 0.06, plateH - 0.28, 0.012), linerMat); liner.position.set(0, 0.12, wetSign * (plateT / 2 + 0.008)); pg.add(liner);
    if (i >= 1 && i <= 6) {
      const hGeom = new THREE.CylinderGeometry(0.036, 0.036, plateT + 0.02, 10); hGeom.rotateX(Math.PI / 2);
      const hMat = new THREE.MeshBasicMaterial({ color: 0x0d9488 });
      for (let h = 0; h < 9; h++) { const hole = new THREE.Mesh(hGeom, hMat); hole.position.set(-plateW / 2 + 0.24 + h * ((plateW - 0.48) / 8), -plateH / 2 + 0.15, 0); pg.add(hole); }
    }
    mcycleGroup.add(pg); platesArray.push(pg); tag(pg, coreInfo);
  }
  const fanInfo = { title: '12 V intake fans', desc: 'Draw warm outside air through the dry channels of the M-Cycle core.', live: 'Total intake ~' + CFG.vtot_ls.toFixed(1) + ' L/s' };
  [-1.05, 0.55].forEach(fx => {
    const fg = new THREE.Group(); fg.position.set(fx, BOX_H - 0.42, -BOX_W / 2 - 0.08);
    fg.add(new THREE.Mesh(new THREE.BoxGeometry(0.62, 0.62, 0.22), fanMat));
    const hub = new THREE.Mesh(new THREE.CylinderGeometry(0.24, 0.24, 0.24, 18), new THREE.MeshStandardMaterial({ color: 0xea580c, emissive: 0xea580c, emissiveIntensity: 0.2 })); hub.rotation.x = Math.PI / 2; fg.add(hub);
    mcycleGroup.add(fg); tag(fg, fanInfo);
  });
  const tankH = 1.35; const tankGroup = new THREE.Group(); mcycleGroup.add(tankGroup);
  const tankShell = new THREE.Mesh(new THREE.BoxGeometry(0.75, tankH, 0.38), new THREE.MeshStandardMaterial({ color: 0xe0f2fe, transparent: true, opacity: 0.4, roughness: 0.18 }));
  tankShell.position.set(1.85, BOX_H - 0.85, -BOX_W / 2 - 0.14); tankGroup.add(tankShell);
  const waterH = (tankH - 0.08) * Math.max(0.06, CFG.water_pct / 100.0);
  const water = new THREE.Mesh(new THREE.BoxGeometry(0.67, waterH, 0.30), new THREE.MeshStandardMaterial({ color: 0x0284c7, transparent: true, opacity: 0.82, roughness: 0.12 }));
  water.position.set(1.85, (BOX_H - 0.85) - (tankH / 2) + 0.04 + waterH / 2, -BOX_W / 2 - 0.14); tankGroup.add(water);
  tag(tankGroup, { title: '1.5 L water reservoir', desc: 'Gravity-fed drip wets the cellulose liners; evaporation is what produces the cooling.', live: 'Water level ' + CFG.water_pct + '%' });

  // Produce chamber
  produceGroup = new THREE.Group(); crateGroup.add(produceGroup);
  const floorY = WALL_T + 0.30;
  const slatMat = new THREE.MeshStandardMaterial({ color: 0xf5efe3, roughness: 0.45 });
  for (let s = 0; s < 7; s++) { const slat = new THREE.Mesh(new THREE.BoxGeometry(BOX_L - 2 * WALL_T - 0.14, 0.055, 0.27), slatMat); slat.position.set(0, floorY, -0.78 + s * 0.36); slat.receiveShadow = true; produceGroup.add(slat); }
  [-1.9, 0, 1.9].forEach(rx => { const rail = new THREE.Mesh(new THREE.BoxGeometry(0.10, 0.26, 2.45), new THREE.MeshStandardMaterial({ color: 0xd9d2c3 })); rail.position.set(rx, WALL_T + 0.13, 0.30); produceGroup.add(rail); });

  const aht = new THREE.Group(); aht.position.set(-BOX_L / 2 + WALL_T + 0.05, 2.15, 0.25);
  aht.add(new THREE.Mesh(new THREE.BoxGeometry(0.05, 0.28, 0.24), new THREE.MeshStandardMaterial({ color: 0x0f766e })));
  const ahtCap = new THREE.Mesh(new THREE.BoxGeometry(0.06, 0.11, 0.11), new THREE.MeshStandardMaterial({ color: 0xffffff })); ahtCap.position.set(0.03, 0, 0); aht.add(ahtCap);
  produceGroup.add(aht); tag(aht, { title: 'AHT20 temperature + humidity sensor', desc: 'I2C on GPIO 21 / 22. Measures the air the produce actually sits in.', live: CFG.temp_now.toFixed(1) + ' °C · ' + CFG.rh_now.toFixed(0) + ' % RH' });
  const mq = new THREE.Group(); mq.position.set(-BOX_L / 2 + WALL_T + 0.07, 2.48, 0.72);
  mq.add(new THREE.Mesh(new THREE.BoxGeometry(0.06, 0.32, 0.26), new THREE.MeshStandardMaterial({ color: 0x1d4ed8 })));
  const mqCap = new THREE.Mesh(new THREE.CylinderGeometry(0.095, 0.095, 0.18, 16), new THREE.MeshStandardMaterial({ color: 0xe2e8f0, metalness: 0.85, roughness: 0.22 })); mqCap.rotation.z = Math.PI / 2; mqCap.position.set(0.11, 0, 0); mq.add(mqCap);
  produceGroup.add(mq); tag(mq, { title: 'MQ-135 volatile gas sensor', desc: 'Analog on GPIO 34 (1k + 2k divider). Rising gas means produce is starting to spoil.', live: CFG.gas_now.toFixed(0) + ' ppm' });

  const produceInfo = { title: 'Produce load', desc: 'Bananas, tomatoes, mangoes and chilies sit on a slatted false floor so cooled air flows around them.', live: 'Batch ' + CFG.selected_batch };
  const addProduce = obj => { tag(obj, produceInfo); produceGroup.add(obj); };
  [[-1.55, 0.30, 0.10, 0.25, 0.45, -0.15], [-1.25, 0.30, 0.92, 0.18, -0.35, 0.12], [-1.50, 0.58, 0.48, 0.35, 0.10, -0.25]].forEach(([x, y, z, rx, ry, rz]) => {
    const b = createBananaHand(); b.position.set(x, floorY + y, z); b.rotation.set(rx, ry, rz); addProduce(b);
  });
  [[-0.25, 0.20, -0.15, 1.05], [0.22, 0.20, -0.18, 0.98], [0.68, 0.20, -0.10, 1.02], [-0.30, 0.20, 0.38, 1.00], [0.18, 0.20, 0.36, 1.08], [0.66, 0.20, 0.42, 0.96], [-0.08, 0.20, 0.90, 1.04], [0.42, 0.20, 0.92, 0.98], [0.18, 0.48, 0.14, 1.02]].forEach(([tx, ty, tz, sc], idx) => {
    const t = createTomato(sc); t.position.set(tx, floorY + ty, tz); t.rotation.set((idx % 3 - 1) * 0.16, idx * 0.7, ((idx + 1) % 3 - 1) * 0.14); addProduce(t);
  });
  const mangoTex = makeMangoTexture();
  [[1.38, 0.22, -0.12, 0.3], [1.82, 0.22, 0.22, 1.1], [1.32, 0.22, 0.58, -0.4], [1.62, 0.46, 0.20, 0.8]].forEach(([mx, my, mz, ry]) => { const m = createMango(mangoTex); m.position.set(mx, floorY + my, mz); m.rotation.set(0.15, ry, 0.1); addProduce(m); });
  [[1.10, 0.10, 1.02, 0.2], [1.35, 0.10, 1.15, -0.4], [1.60, 0.10, 1.00, 0.8], [1.22, 0.15, 1.24, 1.2], [1.55, 0.14, 1.22, -0.9], [1.80, 0.12, 0.95, 2.1]].forEach(([cx, cy, cz, ry]) => { const c = createChili(); c.position.set(cx, floorY + cy, cz); c.rotation.set(0.1, ry, 0.08); addProduce(c); });

  // KMnO4-biochar scrubber
  scrubberGroup = new THREE.Group(); scrubberGroup.position.set(1.45, BOX_H - 0.58, 1.28); crateGroup.add(scrubberGroup);
  const microFan = new THREE.Mesh(new THREE.BoxGeometry(0.46, 0.46, 0.16), fanMat); microFan.position.set(-0.52, 0, 0); scrubberGroup.add(microFan);
  const cyl = new THREE.Mesh(new THREE.CylinderGeometry(0.32, 0.32, 0.68, 22, 1, true), new THREE.MeshStandardMaterial({ color: 0xffffff, transparent: true, opacity: 0.44, side: THREE.DoubleSide })); cyl.rotation.z = Math.PI / 2; cyl.position.set(0.12, 0, 0); scrubberGroup.add(cyl);
  const granColor = new THREE.Color(0x5c3a21).lerp(new THREE.Color(0x9333ea), CFG.scrubber_pct / 100.0);
  const gran = new THREE.Mesh(new THREE.CylinderGeometry(0.29, 0.29, 0.56, 20), new THREE.MeshStandardMaterial({ color: granColor, roughness: 0.85 })); gran.rotation.z = Math.PI / 2; gran.position.set(0.12, 0, 0); scrubberGroup.add(gran);
  tag(scrubberGroup, { title: '50 g KMnO4-biochar scrubber', desc: 'A 5 V fan loops chamber air through purple granules that oxidise ethylene (target < 0.1 ppm). Purple turns brown as it is used up.', live: 'Media life ' + CFG.scrubber_pct + '%' });
}

function buildParticles() {
  const geom = new THREE.BufferGeometry();
  geom.setAttribute('position', new THREE.BufferAttribute(new Float32Array(PARTICLE_COUNT * 3), 3));
  geom.setAttribute('color', new THREE.BufferAttribute(new Float32Array(PARTICLE_COUNT * 3), 3));
  particleData = [];
  for (let i = 0; i < PARTICLE_COUNT; i++) {
    particleData.push({ isScrub: i >= 280, phase: Math.random(), laneX: -1.65 + Math.random() * 2.85, chIdx: i % 3, wetIdx: i % 4, branch: Math.random() < (CFG.work_split_pct / 100) ? 'working' : 'product' });
  }
  particleSystem = new THREE.Points(geom, new THREE.PointsMaterial({ size: 0.12, vertexColors: true, transparent: true, opacity: 0.92 }));
  scene.add(particleSystem);
}
function updateParticles(dt) {
  if (!particleSystem) return;
  particleSystem.visible = showAirflow;
  if (!showAirflow) return;
  const pAttr = particleSystem.geometry.attributes.position, cAttr = particleSystem.geometry.attributes.color;
  const speed = (CFG.vtot_ls / 6.0) * 0.42, workFrac = CFG.work_split_pct / 100;
  const dryZs = [-1.52, -1.38, -1.24], wetZs = [-1.59, -1.45, -1.31, -1.17];
  for (let i = 0; i < PARTICLE_COUNT; i++) {
    const p = particleData[i];
    p.phase += dt * speed * (p.isScrub ? 1.15 : 1.0);
    if (p.phase >= 1.0) { p.phase -= 1.0; p.branch = Math.random() < workFrac ? 'working' : 'product'; }
    let x = 0, y = 0, z = 0, r = 0, g = 0, b = 0;
    if (p.isScrub) {
      if (!CFG.scrubber_on) { x = -1.2 + p.phase * 2.4; y = 0.8 + Math.sin(p.phase * Math.PI) * 1.5; z = 0.4 + Math.cos(i) * 0.6; r = 0.05; g = 0.58; b = 0.53; }
      else {
        const t = p.phase;
        if (t < 0.35) { const u = t / 0.35; x = -1.5 + u * 2.4; y = 2.35 + Math.sin(u * Math.PI) * 0.14; z = 1.28 + Math.sin(i * 1.7) * 0.16; r = 0.05; g = 0.58; b = 0.53; }
        else if (t < 0.65) { const u = (t - 0.35) / 0.30; x = 0.9 + u * 0.95; y = 2.52; z = 1.28; r = 0.55; g = 0.13; b = 0.80; }
        else { const u = (t - 0.65) / 0.35; x = 1.85 - u * 3.35; y = 2.52 - u * 1.65; z = 1.28 - u * 0.85; r = 0.01; g = 0.52; b = 0.78; }
      }
    } else {
      const t = p.phase, dz = dryZs[p.chIdx];
      if (t < 0.14) { const u = t / 0.14; x = p.laneX; y = 2.68; z = -2.25 + u * (dz + 2.25); r = 0.92; g = 0.35; b = 0.05; }
      else if (t < 0.48) { const u = (t - 0.14) / 0.34; x = p.laneX; y = 2.68 - u * 2.26; z = dz; r = 0.92 * (1 - u) + 0.01 * u; g = 0.35 * (1 - u) + 0.52 * u; b = 0.05 * (1 - u) + 0.78 * u; }
      else if (p.branch === 'product') {
        const u = (t - 0.48) / 0.52;
        if (u < 0.35) { const v = u / 0.35; x = p.laneX; y = 0.36; z = dz + v * (1.45 - dz); }
        else { const v = (u - 0.35) / 0.65; x = p.laneX * (1 - 0.25 * v); y = 0.36 + v * 2.48; z = 0.35 + Math.sin(i * 2.1) * 0.75 + v * 0.65; }
        r = 0.01; g = 0.52; b = 0.78;
      } else {
        const u = (t - 0.48) / 0.52, wz = wetZs[p.wetIdx];
        if (u < 0.82) { const v = u / 0.82; x = p.laneX; y = 0.42 + v * 2.38; z = wz; r = 0.05 * (1 - v) + 0.75 * v; g = 0.58 * (1 - v) + 0.15 * v; b = 0.53 * (1 - v) + 0.83 * v; }
        else { const v = (u - 0.82) / 0.18; x = p.laneX; y = 2.82 + v * 0.25; z = wz - v * 0.65; r = 0.75; g = 0.15; b = 0.83; }
      }
    }
    pAttr.setXYZ(i, x, y, z); cAttr.setXYZ(i, r, g, b);
  }
  pAttr.needsUpdate = true; cAttr.needsUpdate = true;
}

function getPortraitZoomMultiplier() {
  const c = document.getElementById('canvasContainer');
  const aspect = (c.clientWidth || 720) / Math.max(1, c.clientHeight || 445);
  if (aspect < 0.75) return 1.42;
  if (aspect < 1.05) return 1.22;
  return 1.0;
}
function setCameraPreset(preset, instant) {
  const m = getPortraitZoomMultiplier();
  const endPos = new THREE.Vector3(7.0 * m, 4.9 * m, 7.4 * m), endLook = new THREE.Vector3(0, 1.38, 0);
  if (preset === 'mcycle') { endPos.set(4.5 * m, 2.3 * m, -2.7 * m); endLook.set(-0.2, 1.5, -1.35); }
  else if (preset === 'bottom') { endPos.set(5.4 * m, 1.1 * m, 4.2 * m); endLook.set(0, 0.55, -0.35); }
  else if (preset === 'top') { endPos.set(0.01, 9.0 * m, 0.4); endLook.set(0, 1.4, 0); }
  if (instant) { camera.position.copy(endPos); controls.target.copy(endLook); controls.update(); }
  else { camAnim = { startPos: camera.position.clone(), endPos, startLook: controls.target.clone(), endLook, p: 0 }; }
  document.querySelectorAll('.cam-btn').forEach(b => { const a = b.dataset.cam === preset; b.classList.toggle('active', a); if (a) moveCamPill(b); });
}
document.querySelectorAll('.cam-btn').forEach(btn => btn.addEventListener('click', () => setCameraPreset(btn.dataset.cam, false)));
const btnExplode = document.getElementById('btnExplode');
if (exploded) btnExplode.classList.add('explode-on');
btnExplode.addEventListener('click', () => { exploded = !exploded; targetExplode = exploded ? 1.0 : 0.0; btnExplode.classList.toggle('explode-on', exploded); });
document.getElementById('btnShell').addEventListener('click', e => { showShell = !showShell; e.target.classList.toggle('on', showShell); });
document.getElementById('btnProduce').addEventListener('click', e => { showProduce = !showProduce; e.target.classList.toggle('on', showProduce); });
document.getElementById('btnAirflow').addEventListener('click', e => { showAirflow = !showAirflow; e.target.classList.toggle('on', showAirflow); });

let lastTs = 0;
function animate(ts) {
  requestAnimationFrame(animate);
  const dt = lastTs ? Math.min(0.05, (ts - lastTs) / 1000) : 0.016; lastTs = ts;
  currentExplode += (targetExplode - currentExplode) * 0.09;
  if (lidGroup) lidGroup.position.y = BOX_H + 0.08 + currentExplode * 1.45;
  if (scrubberGroup) { scrubberGroup.position.z = 1.28 + currentExplode * 1.1; scrubberGroup.position.y = BOX_H - 0.58 + currentExplode * 0.35; }
  if (produceGroup) produceGroup.position.z = currentExplode * 0.6;
  platesArray.forEach((pg, idx) => { pg.position.z = pg.userData.baseZ - currentExplode * (0.25 + (7 - idx) * 0.14); });
  if (shellGroup) shellGroup.visible = showShell;
  if (produceGroup) produceGroup.visible = showProduce;
  if (camAnim) {
    camAnim.p = Math.min(1, camAnim.p + dt * 2.5);
    const e = 1 - Math.pow(1 - camAnim.p, 3);
    camera.position.lerpVectors(camAnim.startPos, camAnim.endPos, e); controls.target.lerpVectors(camAnim.startLook, camAnim.endLook, e);
    if (camAnim.p >= 1) camAnim = null;
  }
  updateParticles(dt); controls.update(); renderer.render(scene, camera);
}
function bootVault() {
  if (bootVault._ran) return;
  bootVault._ran = true;
  init3D();
  requestAnimationFrame(() => { const a = document.querySelector('.cam-btn.active'); if (a) moveCamPill(a); });
  setTimeout(() => { const a = document.querySelector('.cam-btn.active'); if (a) moveCamPill(a); }, 120);
  requestAnimationFrame(animate);
}
if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', bootVault);
} else {
  bootVault();
}
</script>
</body>
</html>
"""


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
    """Render the live-synced 3D Bio-vault viewport inside Streamlit."""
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
    html = _TEMPLATE.replace("__CFG__", json.dumps(payload)).replace("__SHELL_H__", str(height - 4))
    embed_html(html, height=height)
