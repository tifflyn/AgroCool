"""
Flagship 3D Bio-vault viewport (Three.js, embedded via st.components.v1.html).

Supports both box geometries with true-to-scale parametric CAD proportions:
1. Current Prototype: 470 x 330 x 300 mm outer (404 x 263 x 271 mm interior),
   33 mm composite insulation (5 mm XPE foil + 25 mm coconut coir + 3 mm coroplast)
   on 4 side walls + bottom, 3 mm HDPE + 5 mm XPE lid, 1 x 8025 5V top axial fan,
   8-plate M-Cycle core (| W | D | W | D | W | D | W |, 4 wet + 3 dry, 1 mm Al,
   6 mm gap, 0.4 mm dual-sided cellulose wicking pads), water bottle + cotton
   wicking threads, full porous under-plate, and side-wall KMnO4 scrubber.
2. Commercial 480 L Wholesale Bin: 1,200 x 800 x 680 mm palletized bin with
   external standoff ribs, interlocking stacking feet, dynamic wall/lid insulation
   thickness, N top-mounted axial fans, and scaled M-Cycle array.

Toolbar includes top-right `Insulation` toggle for the translucent insulation stack.
"""

from __future__ import annotations

from functools import lru_cache
import json
from pathlib import Path

from ui.embed import embed_html

_CAD_JSON_PATH = Path(__file__).resolve().parent.parent / "cad" / "prototype_cad_meshes.json"


@lru_cache(maxsize=4)
def _load_prototype_cad_meshes_by_mtime(_mtime: float) -> dict | None:
    if not _CAD_JSON_PATH.exists():
        return None
    try:
        return json.loads(_CAD_JSON_PATH.read_text(encoding="utf-8"))
    except Exception:
        return None


def _load_prototype_cad_meshes() -> dict | None:
    if not _CAD_JSON_PATH.exists():
        return None
    try:
        return _load_prototype_cad_meshes_by_mtime(_CAD_JSON_PATH.stat().st_mtime)
    except Exception:
        return None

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
    width: 100%; height: __SHELL_H__px; border-radius: 18px; border: 1px solid #E2E8E4; overflow: hidden;
    display: flex; flex-direction: column; background: #FFFFFF; box-shadow: 0 8px 26px rgba(15, 23, 42, 0.06);
  }
  .toolbar {
    background: #FFFFFF; border-bottom: 1px solid #E2E8E4; padding: 8px 12px; display: flex; align-items: center;
    justify-content: space-between; flex-wrap: wrap; gap: 8px; z-index: 5;
  }
  .cam-track { position: relative; display: inline-flex; align-items: center; gap: 2px; background: #F1F5F3; border: 1px solid #E2E8E4; border-radius: 11px; padding: 3px; }
  .cam-pill {
    position: absolute; top: 3px; left: 3px; height: calc(100% - 6px); border-radius: 8px; background: #15803D;
    box-shadow: 0 2px 0 #166534; transition: transform .36s cubic-bezier(0.34,1.56,0.64,1), width .36s cubic-bezier(0.34,1.56,0.64,1);
    pointer-events: none; z-index: 0;
  }
  .cam-btn { position: relative; z-index: 1; border: none; background: transparent; color: #334155; font-family: inherit; font-size: 12px; font-weight: 700; padding: 5px 11px; border-radius: 8px; cursor: pointer; transition: color .18s; display: inline-flex; gap: 5px; align-items: center; }
  .cam-btn.active { color: #FFFFFF; }
  .layer-group { position: relative; display: flex; align-items: center; gap: 6px; flex-wrap: nowrap; }
  .tog-btn {
    border: 1px solid #E2E8E4; background: #FFFFFF; color: #334155; font-family: inherit; font-size: 12px; font-weight: 700;
    padding: 5px 11px; border-radius: 9px; cursor: pointer; box-shadow: 0 1px 0 #E2E8E4; transition: transform .12s, box-shadow .12s, border-color .15s, background .15s;
  }
  .tog-btn:hover { transform: translateY(-1px); border-color: #15803D; }
  .tog-btn:active { transform: translateY(1px); box-shadow: 0 0 0 #E2E8E4; }
  .tog-btn.on { background: #DCFCE7; border-color: #86EFAC; color: #166534; }
  .tog-btn.insul-on { background: #FEF3C7; border-color: #FCD34D; color: #92400E; }
  .tog-btn.explode-on { background: #FEF3C7; border-color: #F59E0B; color: #92400E; }

  .layers-wrap { position: relative; }
  .layers-menu {
    position: absolute; top: calc(100% + 6px); right: 0; z-index: 30; display: none; min-width: 176px;
    background: #FFFFFF; border: 1px solid #E2E8E4; border-radius: 12px; padding: 6px;
    box-shadow: 0 10px 26px rgba(15, 23, 42, 0.12); flex-direction: column; gap: 4px;
  }
  .layers-menu.open { display: flex; }
  .layers-menu .tog-btn {
    width: 100%; text-align: left; display: flex; align-items: center; justify-content: space-between;
    padding: 6px 10px; box-shadow: none; transform: none !important;
  }
  .layers-menu .tog-btn::after { content: 'OFF'; font-size: 12px; font-weight: 700; opacity: 0.6; }
  .layers-menu .tog-btn.on::after,
  .layers-menu .tog-btn.insul-on::after,
  .layers-menu .tog-btn.explode-on::after { content: 'ON'; opacity: 1; }

  .viewport { position: relative; flex: 1 1 0%; min-height: 0; width: 100%; overflow: hidden; background: radial-gradient(circle at 50% 30%, #F8FAFC 0%, #EFF4F9 60%, #E2E8E4 100%); cursor: grab; touch-action: none; -webkit-user-select: none; user-select: none; }
  .viewport canvas { position: absolute; inset: 0; display: block; width: 100% !important; height: 100% !important; touch-action: none; -webkit-touch-callout: none; }
  .viewport:active { cursor: grabbing; }

  .hud {
    position: absolute; top: 10px; left: 10px; z-index: 10; pointer-events: none; background: rgba(255,255,255,0.92);
    backdrop-filter: blur(8px); -webkit-backdrop-filter: blur(8px); border: 1px solid #E2E8E4; border-radius: 10px;
    padding: 6px 12px; box-shadow: 0 2px 10px rgba(15,23,42,0.06); display: inline-flex; align-items: center; gap: 10px; flex-wrap: wrap;
  }
  .hud-temp { font-family: 'JetBrains Mono', monospace; font-size: 13px; font-weight: 800; color: #0F766E; }
  .hud-rh { font-family: 'JetBrains Mono', monospace; font-size: 12px; color: #334155; font-weight: 700; }
  .hud-grade { font-family: 'JetBrains Mono', monospace; font-size: 12px; font-weight: 800; padding: 1px 8px; border-radius: 999px; color: #FFFFFF; }
  .hud-sep { color: #CBD5E1; font-size: 12px; }
  .hud-sub { font-family: 'JetBrains Mono', monospace; font-size: 12px; color: #334155; font-weight: 600; }

  /* Consolidated bottom bar */
  .bottom-bar {
    position: absolute; bottom: 10px; left: 12px; right: 12px; z-index: 10;
    display: flex; align-items: center; justify-content: space-between; gap: 8px; pointer-events: none;
  }
  .legend-btn {
    pointer-events: auto; border: 1px solid #E2E8E4; background: rgba(255,255,255,0.94);
    color: #334155; font-family: inherit; font-size: 12px; font-weight: 700; padding: 6px 12px; border-radius: 10px; cursor: pointer;
    box-shadow: 0 2px 6px rgba(15,23,42,0.06);
  }
  .legend-panel {
    position: absolute; bottom: 48px; left: 12px; z-index: 11; display: none; background: rgba(255,255,255,0.97); border: 1px solid #E2E8E4;
    border-radius: 12px; padding: 9px 12px; font-family: 'JetBrains Mono', monospace; font-size: 12px; color: #334155;
    box-shadow: 0 8px 20px rgba(15,23,42,0.1);
  }
  .legend-panel.open { display: block; }
  .leg-item { display: flex; align-items: center; gap: 6px; padding: 2px 0; }
  .leg-dot { width: 8px; height: 8px; border-radius: 50%; display: inline-block; }
  .hint { font-family: 'JetBrains Mono', monospace; font-size: 12px; color: #475569; background: rgba(255,255,255,0.9); padding: 5px 10px; border-radius: 9px; border: 1px solid #E2E8E4; }

  .callout {
    position: absolute; right: 12px; bottom: 52px; z-index: 12; width: min(310px, calc(100% - 24px)); max-height: calc(100% - 108px); overflow-y: auto; display: none;
    background: #FFFFFF; border: 1px solid #E2E8E4; border-left: 4px solid #15803D; border-radius: 13px;
    padding: 11px 13px 12px 14px; box-shadow: 0 10px 26px rgba(15,23,42,0.12);
  }
  .callout.open { display: block; }
  .co-title { font-size: 13px; font-weight: 800; color: #0F172A; padding-right: 18px; }
  .co-desc { font-size: 12px; color: #475569; margin-top: 3px; line-height: 1.4; }
  .co-live { font-family: 'JetBrains Mono', monospace; font-size: 12px; font-weight: 700; color: #166534; margin-top: 5px; }
  .co-x { position: absolute; top: 6px; right: 8px; border: none; background: transparent; font-size: 14px; color: #64748B; cursor: pointer; }

  /* Simplified Farmer Compact Mode: drag-to-rotate crate preview only */
  .compact-hint {
    position: absolute; bottom: 8px; right: 10px; z-index: 10; pointer-events: none; display: none;
    font-family: 'Plus Jakarta Sans', sans-serif; font-size: 10.5px; font-weight: 600; color: #64748B;
    background: rgba(255,255,255,0.88); padding: 3px 9px; border-radius: 999px; border: 1px solid #E2E8E4;
  }
  .vault-shell.farmer-compact { border: none; border-radius: 10px; box-shadow: none; background: #FFFFFF; }
  .vault-shell.farmer-compact .toolbar,
  .vault-shell.farmer-compact .hud,
  .vault-shell.farmer-compact .bottom-bar,
  .vault-shell.farmer-compact .legend-panel,
  .vault-shell.farmer-compact .callout { display: none !important; }
  .vault-shell.farmer-compact .viewport {
    background: linear-gradient(180deg, #E3EAE6 0%, #CBD7D1 100%);
  }
  .vault-shell.farmer-compact .compact-hint { display: inline-block; }

  /* Management Clean Flat Mode: "3D vault" + 6 segmented buttons (Isometric|Core|Floor|Top|Exploded|Airflow) */
  .vault-title { display: none; font-family: 'Inter', system-ui, sans-serif; font-size: 13.5px; font-weight: 700; color: #111827; margin-right: auto; }
  .vault-shell.mgmt-clean { border: none; border-radius: 0; box-shadow: none; background: #FFFFFF; }
  .vault-shell.mgmt-clean .toolbar {
    background: #FFFFFF; border-bottom: none; padding: 0 2px 10px 2px; gap: 6px;
    justify-content: flex-end; align-items: center;
  }
  .vault-shell.mgmt-clean .vault-title { display: inline-block; }
  .vault-shell.mgmt-clean .cam-track {
    background: transparent; border: none; padding: 0; gap: 5px;
  }
  .vault-shell.mgmt-clean .cam-pill { display: none; }
  .vault-shell.mgmt-clean .cam-btn {
    border: 1px solid #E2E7E4; background: #FFFFFF; color: #111827; font-size: 11.5px; font-weight: 600;
    padding: 5px 10px; border-radius: 7px; box-shadow: none;
  }
  .vault-shell.mgmt-clean .cam-btn:hover { background: #F8FAF9; border-color: #B7C4BC; }
  .vault-shell.mgmt-clean .cam-btn.active { background: #146133; border-color: #146133; color: #FFFFFF; }
  .vault-shell.mgmt-clean .cam-ico { display: none; }
  .vault-shell.mgmt-clean .tog-btn {
    border: 1px solid #E2E7E4; background: #FFFFFF; color: #111827; font-size: 11.5px; font-weight: 600;
    padding: 5px 10px; border-radius: 7px; box-shadow: none; transform: none !important;
  }
  .vault-shell.mgmt-clean .tog-btn:hover { background: #F8FAF9; border-color: #B7C4BC; }
  .vault-shell.mgmt-clean .tog-btn.on,
  .vault-shell.mgmt-clean .tog-btn.explode-on { background: #F0FDF4; border-color: #146133; color: #146133; }
  .vault-shell.mgmt-clean #btnShell,
  .vault-shell.mgmt-clean #btnInsulation,
  .vault-shell.mgmt-clean #btnProduce,
  .vault-shell.mgmt-clean #btnResetView { display: none !important; }
  .vault-shell.mgmt-clean .hud,
  .vault-shell.mgmt-clean .bottom-bar,
  .vault-shell.mgmt-clean .legend-panel { display: none !important; }
  .vault-shell.mgmt-clean .viewport { background: #FFFFFF; }

  @media (max-width: 640px) {
    .toolbar { padding: 6px 8px; gap: 6px; }
    .cam-track { width: 100%; justify-content: space-between; }
    .cam-btn { flex: 1; justify-content: center; padding: 6px 4px; }
    .cam-btn .tx { display: none; }
    .layer-group { width: 100%; justify-content: space-between; gap: 4px; }
    .tog-btn { flex: 1; text-align: center; font-size: 10px; padding: 5px 3px; }
    .hud { top: 8px; left: 8px; padding: 6px 9px; min-width: 170px; border-radius: 11px; }
    .hud-temp { font-size: 14px; } .hud-rh { font-size: 10px; } .hud-grade { font-size: 10px; padding: 1px 6px; }
    .hud-sub { font-size: 9.5px; } .hud-sub.dim { display: none; }
    .hint { display: none; }
    .callout { left: 8px; right: 8px; width: auto; bottom: 44px; }
  }
</style>
</head>
<body>
<div class="vault-shell" id="vaultShell">
  <div class="toolbar">
    <span class="vault-title">3D vault</span>
    <div class="cam-track" id="camTrack">
      <div class="cam-pill" id="camPill"></div>
      <button class="cam-btn" data-cam="iso" title="Isometric view"><span class="tx">Isometric</span></button>
      <button class="cam-btn" data-cam="mcycle" title="M-Cycle core & top fan"><span class="tx">Core</span></button>
      <button class="cam-btn" data-cam="bottom" title="Bottom plenum & porous plate"><span class="tx">Floor</span></button>
      <button class="cam-btn" data-cam="top" title="Top airflow"><span class="tx">Top</span></button>
    </div>
    <div class="layer-group">
      <button id="btnLid" class="tog-btn on" type="button" title="Toggle cooler box lid (box_with_lid.stl / box_no_lid.stl)">Lid</button>
      <div class="layers-wrap">
        <button id="btnLayersMenu" class="tog-btn" type="button" aria-expanded="false">Layers ▾</button>
        <div class="layers-menu" id="layersMenu">
          <button id="btnExplode" class="tog-btn" type="button">Exploded</button>
          <button id="btnShell" class="tog-btn on" type="button">Shell</button>
          <button id="btnInsulation" class="tog-btn insul-on" type="button">Insulation</button>
          <button id="btnProduce" class="tog-btn on" type="button">Produce</button>
          <button id="btnAirflow" class="tog-btn on" type="button">Airflow</button>
        </div>
      </div>
      <button id="btnResetView" class="tog-btn" type="button" title="Reset camera to Isometric">Reset</button>
    </div>
  </div>

  <div class="viewport" id="canvasContainer">
    <div class="hud">
      <span class="hud-temp" id="hudTemp"></span>
      <span class="hud-sep">·</span>
      <span class="hud-rh" id="hudRh"></span>
      <span class="hud-grade" id="hudGrade"></span>
      <span class="hud-sep">·</span>
      <span class="hud-sub">Supply <strong id="hudSupply"></strong></span>
    </div>

    <div class="legend-panel" id="legendPanel">
      <div class="leg-item"><span class="leg-dot" style="background:#EA580C;"></span>Warm intake → top plenum &amp; fan (100%)</div>
      <div class="leg-item"><span class="leg-dot" style="background:#0284C7;"></span>Cooled product air → bottom → up porous floor (<span id="lProd">60</span>%)</div>
      <div class="leg-item"><span class="leg-dot" style="background:#0D9488;"></span>Wet channel counterflow (<span id="lWork">40</span>%)</div>
      <div class="leg-item"><span class="leg-dot" style="background:#E11D48;"></span>Side wet exhaust (left &amp; right)</div>
      <div class="leg-item"><span class="leg-dot" style="background:#7E22CE;"></span><span id="lScrub">Active fan ethylene gas-purge</span></div>
    </div>
    <div class="callout" id="callout">
      <button class="co-x" id="calloutX">✕</button>
      <div class="co-title" id="coTitle"></div>
      <div class="co-desc" id="coDesc"></div>
      <div class="co-live" id="coLive"></div>
    </div>
    <div class="bottom-bar">
      <button class="legend-btn" id="legendBtn">ⓘ Airflow key</button>
      <div class="hint">Drag: rotate · Pinch / Scroll: zoom · Tap a part for details</div>
    </div>
    <div class="compact-hint">Drag to rotate</div>
  </div>
</div>

<script>
const CFG = __CFG__;
const isFarmerCompact = CFG.viewer_mode === 'farmer_compact';
const isMgmtClean = CFG.viewer_mode === 'mgmt_clean';
if (isFarmerCompact) {
  document.getElementById('vaultShell').classList.add('farmer-compact');
} else if (isMgmtClean) {
  document.getElementById('vaultShell').classList.add('mgmt-clean');
}

// ---------------- HUD & LAYERS DROPDOWN ----------------
const gradeColors = { A: '#15803D', B: '#D97706', C: '#EA580C', D: '#DC2626' };
document.getElementById('btnResetView').addEventListener('click', () => setCameraPreset('iso', false));

const btnLayersMenu = document.getElementById('btnLayersMenu');
const layersMenu = document.getElementById('layersMenu');
if (btnLayersMenu && layersMenu) {
  btnLayersMenu.addEventListener('click', (e) => {
    e.stopPropagation();
    const isOpen = layersMenu.classList.toggle('open');
    btnLayersMenu.setAttribute('aria-expanded', isOpen ? 'true' : 'false');
  });
  document.addEventListener('click', (e) => {
    if (!layersMenu.contains(e.target) && e.target !== btnLayersMenu) {
      layersMenu.classList.remove('open');
      btnLayersMenu.setAttribute('aria-expanded', 'false');
    }
  });
}

document.getElementById('hudTemp').textContent = 'Box ' + CFG.temp_now.toFixed(1) + '°C';
document.getElementById('hudRh').textContent = CFG.rh_now.toFixed(0) + '% RH';
const gEl = document.getElementById('hudGrade');
gEl.textContent = 'Grade ' + CFG.grade;
gEl.style.background = gradeColors[CFG.grade] || '#15803D';
document.getElementById('hudSupply').textContent = CFG.supply_temp.toFixed(1) + '°C';
document.getElementById('lWork').textContent = CFG.work_split_pct;
document.getElementById('lProd').textContent = (100 - CFG.work_split_pct);
document.getElementById('lScrub').innerHTML = 'Active fan ethylene gas-purge (≥250 ppm boost → ≤180 ppm optimal)';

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
function makePorousFloorTexture() {
  const c = document.createElement('canvas'); c.width = 512; c.height = 384;
  const ctx = c.getContext('2d');
  ctx.fillStyle = '#F5EFE3'; ctx.fillRect(0, 0, 512, 384);
  ctx.strokeStyle = '#D9D2C3'; ctx.lineWidth = 4; ctx.strokeRect(2, 2, 508, 380);
  // Perforated circular airflow holes across the entire porous under-plate
  const cols = 16, rows = 11;
  for (let r = 0; r < rows; r++) {
    for (let col = 0; col < cols; col++) {
      const cx = 24 + col * ((512 - 48) / (cols - 1));
      const cy = 24 + r * ((384 - 48) / (rows - 1));
      ctx.beginPath();
      ctx.arc(cx, cy, 6.2, 0, Math.PI * 2);
      ctx.fillStyle = '#0369A1';
      ctx.fill();
      ctx.beginPath();
      ctx.arc(cx, cy, 4.6, 0, Math.PI * 2);
      ctx.fillStyle = '#1E293B';
      ctx.fill();
    }
  }
  const tex = new THREE.CanvasTexture(c); tex.anisotropy = 4; return tex;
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
function createBananaHand(sc) {
  const hand = new THREE.Group();
  const skinMat = new THREE.MeshStandardMaterial({ color: 0xfacc15, roughness: 0.42, metalness: 0.02 });
  const tipMat = new THREE.MeshStandardMaterial({ color: 0x451a03, roughness: 0.9 });
  const stemMat = new THREE.MeshStandardMaterial({ color: 0x4d7c0f, roughness: 0.78 });
  const crown = new THREE.Mesh(new THREE.CylinderGeometry(0.06, 0.085, 0.42, 10), stemMat);
  crown.rotation.z = Math.PI / 2; crown.position.set(0, 0.25, -0.05); hand.add(crown);
  for (let f = 0; f < 5; f++) {
    const fg = new THREE.Group();
    const curve = new THREE.QuadraticBezierCurve3(new THREE.Vector3(0, 0.23, -0.04), new THREE.Vector3(0, 0.02, 0.24), new THREE.Vector3(0, -0.24, 0.06));
    const body = new THREE.Mesh(taperTube(curve, 10, 7, 0.068, u => Math.sin(u * Math.PI) * 0.85 + 0.22), skinMat);
    body.castShadow = true; fg.add(body);
    const tip = new THREE.Mesh(new THREE.SphereGeometry(0.022, 6, 5), tipMat); tip.position.set(0, -0.245, 0.06); fg.add(tip);
    fg.position.set((f - 2) * 0.11, 0, Math.abs(f - 2) * -0.02); fg.rotation.y = (f - 2) * 0.08;
    hand.add(fg);
  }
  hand.scale.setScalar(sc);
  return hand;
}
function createTomato(scale) {
  const g = new THREE.Group();
  const geom = new THREE.SphereGeometry(0.20, 18, 14); const pos = geom.attributes.position;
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
  const stem = new THREE.Mesh(new THREE.CylinderGeometry(0.012, 0.016, 0.09, 6), leafMat); stem.position.y = 0.19; stem.rotation.z = 0.18; g.add(stem);
  g.scale.setScalar(scale); return g;
}
function createMango(tex, scale) {
  const g = new THREE.Group();
  const geom = new THREE.SphereGeometry(0.22, 16, 12); geom.scale(1.28, 0.88, 0.92);
  const body = new THREE.Mesh(geom, new THREE.MeshStandardMaterial({ map: tex, roughness: 0.28, metalness: 0.04 }));
  body.castShadow = true; g.add(body);
  g.scale.setScalar(scale); return g;
}

// ---------------- Parametric Scene Scale ----------------
// Normalize longest box dimension to 5.4 Three.js units so both 470 mm and 1,200 mm boxes frame cleanly
const MM = 5.4 / CFG.outer_l_mm;
const BOX_L = CFG.outer_l_mm * MM;
const BOX_W = CFG.outer_w_mm * MM;
const BOX_H = CFG.outer_h_mm * MM;
const SHELL_T = Math.max(0.035, CFG.shell_hdpe_mm * MM);
const INSUL_W = CFG.wall_insul_mm * MM;
const IN_L = CFG.inner_l_mm * MM;
const IN_W = CFG.inner_w_mm * MM;
const IN_H = CFG.inner_h_mm * MM;
const WALL_TOT = SHELL_T + INSUL_W;
const FOOT_H = CFG.box_mode === 'commercial' ? 45 * MM : 0;

// M-Cycle placement: "short_wall" (right short side per FKT sketch) vs "long_wall" (back long wall for commercial bin)
const IS_SHORT = CFG.core_orientation === 'short_wall';
const N_WET = CFG.n_wet_channels;
const N_DRY = CFG.n_dry_channels;
const N_PLATES = N_WET + N_DRY + 1;
const GAP_S = Math.max(0.032, CFG.channel_gap_mm * MM);
const PLATE_T = Math.max(0.010, CFG.plate_thick_mm * MM);
const PLENUM_BOT = Math.max(0.22, CFG.underplate_height_mm * MM);
const UPPER_PLENUM_H = Math.max(0.18, 20 * MM);
const FAN_H = Math.max(0.22, CFG.fan_height_mm * MM);
const MANIFOLD_H = Math.max(0.18, 20 * MM);
const CORE_H = Math.max(0.9, IN_H - PLENUM_BOT - UPPER_PLENUM_H - FAN_H - MANIFOLD_H - 0.06);
const FLOOR_BASE_Y = FOOT_H + SHELL_T + INSUL_W;
const UNDERPLATE_Y = FLOOR_BASE_Y + PLENUM_BOT;

// Short-wall coordinates (cooling core on +X right short wall; cooling space on -X left side)
const CORE_W = IS_SHORT
  ? Math.min(IN_W - 0.08, Math.max(1.2, CFG.pad_width_mm * MM))
  : Math.min(IN_L * 0.72, Math.max(1.4, CFG.pad_width_mm * MM));
const STACK_D = IS_SHORT
  ? Math.min(IN_L * 0.34, Math.max(0.50, N_PLATES * PLATE_T + (N_WET + N_DRY) * GAP_S))
  : Math.min(IN_W * 0.34, Math.max(0.50, N_PLATES * PLATE_T + (N_WET + N_DRY) * GAP_S));

// Long-wall anchors
const CORE_Z_BACK = -BOX_W / 2 + WALL_TOT + 0.04;
const CORE_Z_FRONT = CORE_Z_BACK + STACK_D;
const CORE_CENTER_X = -IN_L * 0.08;

// Short-wall anchors (right side +X, Partition on -X side of cooling core)
const CORE_X_RIGHT = BOX_L / 2 - WALL_TOT - 0.04;
const CORE_X_LEFT = CORE_X_RIGHT - STACK_D;
const PART_X = CORE_X_LEFT - 0.05;
const CORE_CENTER_Z = 0.0;

let scene, camera, renderer, controls;
let crateGroup, shellGroup, insulationGroup, lidGroup, lidInsulMesh, mcycleGroup, floorGroup, produceGroup, scrubberGroup, extBoxGroup, extBottleGroup, extWireGroup;
let cadCoreGroup = null, cadFanGroup = null, cadPortsGroup = null, cadPipeGroup = null;
let cadBoxWithLidGroup = null, cadBoxNoLidGroup = null, cadDualMat = null, cadDualMode = false;
let pumpRotorGroup = null, pumpLedMesh = null;
let platesArray = [], particleSystem, particleData = [];
const PARTICLE_COUNT = 460;
const pickables = [];
let showLid = true, showShell = true, showInsulation = true, showProduce = true, showAirflow = !isFarmerCompact;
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
  camera = new THREE.PerspectiveCamera(38, w / h, 0.1, 100);
  renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  renderer.setSize(w, h);
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  renderer.toneMapping = THREE.ACESFilmicToneMapping; renderer.toneMappingExposure = 1.05;
  container.insertBefore(renderer.domElement, container.firstChild);

  controls = new THREE.OrbitControls(camera, renderer.domElement);
  controls.enableDamping = true; controls.dampingFactor = 0.06; controls.minDistance = 2.0; controls.maxDistance = 22.0;
  controls.enableZoom = true;
  controls.zoomSpeed = 1.05;
  controls.touches = {
    ONE: THREE.TOUCH.ROTATE,
    TWO: THREE.TOUCH.DOLLY_PAN
  };
  if (isFarmerCompact) {
    controls.enablePan = false;
  }
  // Prevent iOS Safari / Bluefy from hijacking two-finger pinch to zoom the outer page
  renderer.domElement.style.touchAction = 'none';
  ['gesturestart', 'gesturechange', 'gestureend'].forEach(evt => {
    renderer.domElement.addEventListener(evt, e => e.preventDefault(), { passive: false });
  });
  controls.target.set(0, FOOT_H + BOX_H * 0.48 + (isFarmerCompact ? 0 : 0.62), 0);

  scene.add(new THREE.HemisphereLight(0xffffff, 0xf1e7d3, 0.96));
  const key = new THREE.DirectionalLight(0xfffdf8, 1.04);
  key.position.set(8, 14, 9); key.castShadow = true; key.shadow.mapSize.set(512, 512);
  Object.assign(key.shadow.camera, { near: 2, far: 30, left: -7, right: 7, top: 7, bottom: -7 }); key.shadow.bias = -0.001;
  scene.add(key);
  const rim = new THREE.DirectionalLight(0xe0f2fe, 0.42); rim.position.set(-8, 6, -6); scene.add(rim);

  const floor = new THREE.Mesh(new THREE.PlaneGeometry(26, 26), new THREE.ShadowMaterial({ opacity: 0.13 }));
  floor.rotation.x = -Math.PI / 2; floor.position.y = -0.01; floor.receiveShadow = true; scene.add(floor);

  if (CFG.cad_meshes && typeof DecompressionStream !== 'undefined') {
    buildCrate();
    replaceWithExactCadMeshes(CFG.cad_meshes);
  } else {
    buildCrate();
  }
  buildParticles();
  setCameraPreset(CFG.camera_preset, true);

  const raycaster = new THREE.Raycaster(); const mouse = new THREE.Vector2();
  let downX = 0, downY = 0;
  renderer.domElement.addEventListener('pointerdown', e => { downX = e.clientX; downY = e.clientY; });
  renderer.domElement.addEventListener('pointerup', e => {
    if (isFarmerCompact) return;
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

function buildInsulationLayerBox(parent, outerL, outerW, yBot, h, thick, colorHex, opacity, info) {
  const mat = new THREE.MeshStandardMaterial({
    color: colorHex, roughness: 0.65, metalness: 0.05, transparent: true, opacity: opacity,
    depthWrite: false, side: THREE.DoubleSide
  });
  const g = new THREE.Group();
  // Bottom panel
  const bot = new THREE.Mesh(new THREE.BoxGeometry(outerL, thick, outerW), mat);
  bot.position.set(0, yBot + thick / 2, 0); g.add(bot);
  // 4 side walls (front wall extra subtle so interior stays readable)
  const frontMat = mat.clone(); frontMat.opacity = opacity * 0.55;
  const backW = new THREE.Mesh(new THREE.BoxGeometry(outerL, h - thick, thick), mat);
  backW.position.set(0, yBot + thick + (h - thick) / 2, -outerW / 2 + thick / 2); g.add(backW);
  const frontW = new THREE.Mesh(new THREE.BoxGeometry(outerL, h - thick, thick), frontMat);
  frontW.position.set(0, yBot + thick + (h - thick) / 2, outerW / 2 - thick / 2); g.add(frontW);
  const leftW = new THREE.Mesh(new THREE.BoxGeometry(thick, h - thick, outerW - 2 * thick), mat);
  leftW.position.set(-outerL / 2 + thick / 2, yBot + thick + (h - thick) / 2, 0); g.add(leftW);
  const rightW = new THREE.Mesh(new THREE.BoxGeometry(thick, h - thick, outerW - 2 * thick), mat);
  rightW.position.set(outerL / 2 - thick / 2, yBot + thick + (h - thick) / 2, 0); g.add(rightW);
  parent.add(g);
  if (info) tag(g, info);
  return g;
}

function buildCrate() {
  crateGroup = new THREE.Group(); scene.add(crateGroup);
  const pearlWallMat = new THREE.MeshStandardMaterial({ color: 0xfffdf8, roughness: 0.42, metalness: 0.04, transparent: true, opacity: 0.28, depthWrite: false, side: THREE.DoubleSide });
  const baseSolidMat = new THREE.MeshStandardMaterial({ color: 0xf5efe3, roughness: 0.55, metalness: 0.05 });
  const trimMat = new THREE.MeshStandardMaterial({ color: CFG.box_mode === 'commercial' ? 0x94a3b8 : 0x1f7a4d, roughness: 0.42, metalness: 0.08 });
  const baffleMat = new THREE.MeshStandardMaterial({ color: 0x94a3b8, roughness: 0.45, transparent: true, opacity: 0.46 });
  const alMat = new THREE.MeshStandardMaterial({ color: 0xe2e8f0, roughness: 0.22, metalness: 0.82, side: THREE.DoubleSide });
  const padMat = new THREE.MeshStandardMaterial({ color: 0x0f766e, roughness: 0.90, side: THREE.DoubleSide });
  const fanMat = new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.42, metalness: 0.30 });
  const hoodMat = new THREE.MeshStandardMaterial({ color: 0xe0f2fe, roughness: 0.30, transparent: true, opacity: 0.55, side: THREE.DoubleSide });

  // ---------------- 1. OUTER SHELL ----------------
  shellGroup = new THREE.Group(); crateGroup.add(shellGroup);

  // Commercial Euro-pallet stacking feet & external standoff ribs
  if (CFG.box_mode === 'commercial') {
    const footMat = new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.6 });
    [-BOX_L * 0.42, 0, BOX_L * 0.42].forEach(fx => {
      [-BOX_W * 0.40, BOX_W * 0.40].forEach(fz => {
        const foot = new THREE.Mesh(new THREE.BoxGeometry(0.45, FOOT_H, 0.36), footMat);
        foot.position.set(fx, FOOT_H / 2, fz); foot.castShadow = true; shellGroup.add(foot);
      });
    });
    // Subtle frosted AutoCAD-style vertical standoff ribs + side carrying handles
    const ribMat = new THREE.MeshStandardMaterial({ color: 0xcbd5e1, roughness: 0.48, metalness: 0.06 });
    for (let r = -2; r <= 2; r++) {
      const rx = r * (BOX_L * 0.2);
      const ribF = new THREE.Mesh(new THREE.BoxGeometry(0.055, BOX_H * 0.90, 0.04), ribMat);
      ribF.position.set(rx, FOOT_H + BOX_H / 2, BOX_W / 2 + 0.02); shellGroup.add(ribF);
      const ribB = ribF.clone(); ribB.position.z = -BOX_W / 2 - 0.02; shellGroup.add(ribB);
    }
    const handleMat = new THREE.MeshStandardMaterial({ color: 0xe2e8f0, roughness: 0.40, metalness: 0.10 });
    [-1, 1].forEach(sx => {
      const hBar = new THREE.Mesh(new THREE.BoxGeometry(0.14, 0.22, BOX_W * 0.34), handleMat);
      hBar.position.set(sx * (BOX_L / 2 + 0.07), FOOT_H + BOX_H * 0.84, 0);
      hBar.castShadow = true;
      shellGroup.add(hBar);
    });
  }

  const base = new THREE.Mesh(new THREE.BoxGeometry(BOX_L, SHELL_T, BOX_W), baseSolidMat);
  base.position.set(0, FOOT_H + SHELL_T / 2, 0); base.castShadow = true; base.receiveShadow = true; shellGroup.add(base);
  const backW = new THREE.Mesh(new THREE.BoxGeometry(BOX_L, BOX_H, SHELL_T), pearlWallMat);
  backW.position.set(0, FOOT_H + BOX_H / 2, -BOX_W / 2 + SHELL_T / 2); shellGroup.add(backW);
  const leftW = new THREE.Mesh(new THREE.BoxGeometry(SHELL_T, BOX_H, BOX_W), pearlWallMat);
  leftW.position.set(-BOX_L / 2 + SHELL_T / 2, FOOT_H + BOX_H / 2, 0); shellGroup.add(leftW);
  const rightW = new THREE.Mesh(new THREE.BoxGeometry(SHELL_T, BOX_H, BOX_W), pearlWallMat);
  rightW.position.set(BOX_L / 2 - SHELL_T / 2, FOOT_H + BOX_H / 2, 0); shellGroup.add(rightW);

  // Corner posts & frame rails
  const postGeom = new THREE.BoxGeometry(0.09, BOX_H, 0.09);
  [[-1, -1], [1, -1], [-1, 1], [1, 1]].forEach(([sx, sz]) => {
    const p = new THREE.Mesh(postGeom, trimMat); p.position.set(sx * (BOX_L / 2 - 0.03), FOOT_H + BOX_H / 2, sz * (BOX_W / 2 - 0.03)); p.castShadow = true; shellGroup.add(p);
  });
  [FOOT_H + 0.05, FOOT_H + BOX_H - 0.04].forEach(ry => {
    const rf = new THREE.Mesh(new THREE.BoxGeometry(BOX_L + 0.02, 0.075, 0.075), trimMat); rf.position.set(0, ry, BOX_W / 2 - 0.03);
    const rb = rf.clone(); rb.position.z = -BOX_W / 2 + 0.03;
    const rl = new THREE.Mesh(new THREE.BoxGeometry(0.075, 0.075, BOX_W + 0.02), trimMat); rl.position.set(-BOX_L / 2 + 0.03, ry, 0);
    const rr = rl.clone(); rr.position.x = BOX_L / 2 - 0.03;
    shellGroup.add(rf, rb, rl, rr);
  });

  // ---------------- 2. VERY LIGHT TRANSLUCENT INSULATION LAYER (Toggleable) ----------------
  insulationGroup = new THREE.Group(); crateGroup.add(insulationGroup);
  const insulInfo = {
    title: CFG.insul_title,
    desc: CFG.insul_desc,
    live: 'Wall U = ' + CFG.u_side.toFixed(2) + ' W/m²K · Lid U = ' + CFG.u_lid.toFixed(2) + ' W/m²K · Heat gain ' + CFG.q_cond.toFixed(1) + ' W'
  };
  const yStartIns = FOOT_H + SHELL_T;
  const hAvailIns = BOX_H - SHELL_T;
  if (CFG.insulation_mode === 'prototype_composite') {
    const tXpe = 5.0 * MM;
    const tCoir = 25.0 * MM;
    const tCoro = 3.0 * MM;
    // Outer: 5 mm XPE aluminum-foil foam (very light silver-sky)
    buildInsulationLayerBox(insulationGroup, BOX_L - 2 * SHELL_T, BOX_W - 2 * SHELL_T, yStartIns, hAvailIns, tXpe, 0xbfdbfe, 0.16, insulInfo);
    // Middle: 25 mm coconut coir insulation (very light warm tan)
    buildInsulationLayerBox(insulationGroup, BOX_L - 2 * (SHELL_T + tXpe), BOX_W - 2 * (SHELL_T + tXpe), yStartIns + tXpe, hAvailIns - tXpe, tCoir, 0xf3d5b5, 0.17, insulInfo);
    // Inner: 3 mm plastic coroplast board (very light pale mint-white)
    buildInsulationLayerBox(insulationGroup, BOX_L - 2 * (SHELL_T + tXpe + tCoir), BOX_W - 2 * (SHELL_T + tXpe + tCoir), yStartIns + tXpe + tCoir, hAvailIns - tXpe - tCoir, tCoro, 0xecfdf5, 0.16, insulInfo);
  } else {
    // Commercial single-slab insulation (PU / XPS / Composite), thickness tracks slider live
    const slabColor = CFG.wall_insul_k <= 0.025 ? 0xfef3c7 : (CFG.wall_insul_k <= 0.030 ? 0xe0f2fe : 0xf3d5b5);
    buildInsulationLayerBox(insulationGroup, BOX_L - 2 * SHELL_T, BOX_W - 2 * SHELL_T, yStartIns, hAvailIns, INSUL_W, slabColor, 0.17, insulInfo);
  }

  // ---------------- 3. LID + SILVER FOIL WRAP + SOLAR + SENSORS + EXTERNAL SIDE ATTACHMENTS ----------------
  lidGroup = new THREE.Group(); lidGroup.position.set(0, FOOT_H + BOX_H + 0.06, 0); shellGroup.add(lidGroup);
  const lidT = Math.max(0.08, CFG.lid_hdpe_mm * MM * 1.5);
  const isProtoMode = CFG.box_mode === 'prototype';
  // Frosted white EPS lid body (semi-transparent ~0.52 so internal parts stay visible)
  const lidSlab = new THREE.Mesh(
    new THREE.BoxGeometry(BOX_L + 0.10, lidT, BOX_W + 0.10),
    new THREE.MeshStandardMaterial({ color: 0xf8fafc, roughness: 0.62, metalness: 0.04, transparent: true, opacity: isProtoMode ? 0.52 : 0.78 })
  );
  lidSlab.castShadow = true; lidGroup.add(lidSlab);
  // Reflective silver thermal foil wrap on top surface of prototype lid (surrounding the 2 solar panels)
  if (isProtoMode) {
    const lidFoilTop = new THREE.Mesh(
      new THREE.BoxGeometry(BOX_L + 0.04, 0.016, BOX_W + 0.04),
      new THREE.MeshStandardMaterial({ color: 0xdbe4ee, roughness: 0.24, metalness: 0.72, transparent: true, opacity: 0.58 })
    );
    lidFoilTop.position.set(0, lidT / 2 + 0.008, 0);
    lidGroup.add(lidFoilTop);
  }

  // Lid underside insulation (5 mm XPE foil on prototype, or configurable lid foam on commercial)
  const lidInsT = Math.max(0.025, CFG.lid_insul_mm * MM);
  lidInsulMesh = new THREE.Mesh(
    new THREE.BoxGeometry(IN_L, lidInsT, IN_W),
    new THREE.MeshStandardMaterial({ color: 0xbfdbfe, roughness: 0.35, metalness: 0.25, transparent: true, opacity: 0.22, depthWrite: false })
  );
  lidInsulMesh.position.set(0, -(lidT / 2 + lidInsT / 2), 0);
  lidGroup.add(lidInsulMesh);
  tag(lidInsulMesh, {
    title: 'Lid insulation (' + CFG.lid_insul_mm.toFixed(0) + ' mm)',
    desc: CFG.box_mode === 'prototype'
      ? '3 mm HDPE lid with ' + CFG.lid_insul_mm.toFixed(0) + ' mm XPE aluminum-foil insulation on underside.'
      : 'Insulated wholesale bin lid (' + CFG.lid_insul_mm.toFixed(0) + ' mm).',
    live: 'Lid U = ' + CFG.u_lid.toFixed(2) + ' W/m²K'
  });

  if (CFG.box_mode === 'prototype') {
    // --- 1. TWO SOLAR PANELS ON TOP OF LID (Prototype FKE layout) ---
    const solarGroup = new THREE.Group(); lidGroup.add(solarGroup);
    const panelW = BOX_L * 0.40;
    const panelD = BOX_W * 0.62;
    const solarFrameMat = new THREE.MeshStandardMaterial({ color: 0xcbd5e1, metalness: 0.72, roughness: 0.25 });
    const solarCellMat = new THREE.MeshStandardMaterial({ map: makeSolarTexture(), metalness: 0.42, roughness: 0.18 });
    [-BOX_L * 0.23, BOX_L * 0.23].forEach(px => {
      const pFrame = new THREE.Mesh(new THREE.BoxGeometry(panelW, 0.042, panelD), solarFrameMat);
      pFrame.position.set(px, lidT / 2 + 0.025, 0);
      pFrame.castShadow = true;
      const pCells = new THREE.Mesh(new THREE.BoxGeometry(panelW - 0.08, 0.018, panelD - 0.08), solarCellMat);
      pCells.position.set(px, lidT / 2 + 0.052, 0);
      solarGroup.add(pFrame, pCells);
    });
    tag(solarGroup, {
      title: 'Solar Panels (×2)',
      desc: 'Mounted on exterior top lid to harvest ambient sunlight and avoid shading issues.',
      live: 'Fan draw: ' + CFG.fan_watts.toFixed(1) + ' W (' + CFG.n_fans + ' fan' + (CFG.n_fans > 1 ? 's' : '') + ')'
    });

    // --- 2. TWO ENVIRONMENTAL SENSORS UNDERNEATH LID (Headspace, away from wet pad) ---
    const underLidY = -(lidT / 2 + lidInsT);
    const thSensor = new THREE.Group();
    thSensor.position.set(-BOX_L * 0.26, underLidY - 0.045, -BOX_W * 0.14);
    const thPcb = new THREE.Mesh(new THREE.BoxGeometry(0.24, 0.04, 0.18), new THREE.MeshStandardMaterial({ color: 0x0f766e, roughness: 0.42 }));
    const thDie = new THREE.Mesh(new THREE.BoxGeometry(0.08, 0.03, 0.08), new THREE.MeshStandardMaterial({ color: 0xf8fafc, roughness: 0.3 }));
    thDie.position.set(0, -0.03, 0);
    thSensor.add(thPcb, thDie);
    lidGroup.add(thSensor);
    tag(thSensor, {
      title: 'Temperature & Humidity Sensor',
      desc: 'Mounted underneath the lid in the produce headspace, clearly away from the wet cellulose cooling pad.',
      live: CFG.temp_now.toFixed(1) + ' °C · ' + CFG.rh_now.toFixed(0) + '% RH'
    });

    const gasSensor = new THREE.Group();
    gasSensor.position.set(-BOX_L * 0.11, underLidY - 0.045, BOX_W * 0.12);
    const gasPcb = new THREE.Mesh(new THREE.BoxGeometry(0.26, 0.04, 0.20), new THREE.MeshStandardMaterial({ color: 0x1d4ed8, roughness: 0.42 }));
    const gasCap = new THREE.Mesh(new THREE.CylinderGeometry(0.068, 0.068, 0.11, 16), new THREE.MeshStandardMaterial({ color: 0xd1d5db, metalness: 0.78, roughness: 0.26 }));
    gasCap.position.set(0, -0.072, 0);
    const gasMeshBand = new THREE.Mesh(new THREE.CylinderGeometry(0.071, 0.071, 0.04, 16), new THREE.MeshStandardMaterial({ color: 0x64748b, metalness: 0.65, roughness: 0.4 }));
    gasMeshBand.position.set(0, -0.095, 0);
    gasSensor.add(gasPcb, gasCap, gasMeshBand);
    lidGroup.add(gasSensor);
    tag(gasSensor, {
      title: 'Gas Sensor',
      desc: 'Mounted underneath the lid in the produce headspace to monitor volatile ripening gas without water exposure.',
      live: CFG.gas_now.toFixed(0) + ' ppm'
    });

    // --- 3. EXTERNAL BLUE SEMI-TRANSPARENT ELECTRONICS ENCLOSURE (MOUNTED ON +Z SIDE WALL) ---
    extBoxGroup = new THREE.Group();
    const ebDepth = 0.40;
    const ebHeight = 1.02;
    const ebWidth = 1.24;
    const ebBaseX = 1.56;
    const ebBaseY = FOOT_H + BOX_H * 0.52;
    const ebBaseZ = BOX_W / 2 + ebDepth / 2 + 0.02;
    extBoxGroup.position.set(ebBaseX, ebBaseY, ebBaseZ);
    extBoxGroup.rotation.y = Math.PI / 2;
    extBoxGroup.userData = { baseX: ebBaseX, baseZ: ebBaseZ };
    crateGroup.add(extBoxGroup);

    const encBodyMat = new THREE.MeshStandardMaterial({ color: 0x2563eb, roughness: 0.36, metalness: 0.10, transparent: true, opacity: 0.82 });
    const encTrimMat = new THREE.MeshStandardMaterial({ color: 0x93c5fd, roughness: 0.30, metalness: 0.35 });
    const encCoverMat = new THREE.MeshStandardMaterial({ color: 0x60a5fa, transparent: true, opacity: 0.34, roughness: 0.16, depthWrite: false });
    // Backplate + 4 side walls of sealed enclosure
    const ebBack = new THREE.Mesh(new THREE.BoxGeometry(0.05, ebHeight, ebWidth), encBodyMat);
    ebBack.position.set(ebDepth / 2 - 0.025, 0, 0);
    const ebTop = new THREE.Mesh(new THREE.BoxGeometry(ebDepth, 0.05, ebWidth), encBodyMat);
    ebTop.position.set(0, ebHeight / 2 - 0.025, 0);
    const ebBot = new THREE.Mesh(new THREE.BoxGeometry(ebDepth, 0.05, ebWidth), encBodyMat);
    ebBot.position.set(0, -ebHeight / 2 + 0.025, 0);
    const ebSideF = new THREE.Mesh(new THREE.BoxGeometry(ebDepth, ebHeight, 0.05), encBodyMat);
    ebSideF.position.set(0, 0, ebWidth / 2 - 0.025);
    const ebSideB = new THREE.Mesh(new THREE.BoxGeometry(ebDepth, ebHeight, 0.05), encBodyMat);
    ebSideB.position.set(0, 0, -ebWidth / 2 + 0.025);
    // Translucent inspection front cover (facing -X exterior)
    const ebCover = new THREE.Mesh(new THREE.BoxGeometry(0.03, ebHeight - 0.06, ebWidth - 0.06), encCoverMat);
    ebCover.position.set(-ebDepth / 2 + 0.015, 0, 0);
    extBoxGroup.add(ebBack, ebTop, ebBot, ebSideF, ebSideB, ebCover);
    // 4 corner bevel screws on exterior cover
    [[-1, -1], [-1, 1], [1, -1], [1, 1]].forEach(([sy, sz]) => {
      const scr = new THREE.Mesh(new THREE.CylinderGeometry(0.024, 0.024, 0.04, 10), encTrimMat);
      scr.rotation.z = Math.PI / 2;
      scr.position.set(-ebDepth / 2 + 0.01, sy * (ebHeight / 2 - 0.09), sz * (ebWidth / 2 - 0.09));
      extBoxGroup.add(scr);
    });

    // Internal Board 1: Dark-green Mainboard (power & control carrier PCB)
    const mainboard = new THREE.Mesh(new THREE.BoxGeometry(0.04, ebHeight * 0.72, ebWidth * 0.44), new THREE.MeshStandardMaterial({ color: 0x15803d, roughness: 0.45 }));
    mainboard.position.set(0.06, -0.02, -ebWidth * 0.21);
    const mbHeader = new THREE.Mesh(new THREE.BoxGeometry(0.06, 0.14, 0.26), new THREE.MeshStandardMaterial({ color: 0xf59e0b, roughness: 0.35, metalness: 0.3 }));
    mbHeader.position.set(0.02, 0.18, -ebWidth * 0.21);
    extBoxGroup.add(mainboard, mbHeader);

    // Internal Board 2: Compact black ESP32 module with metallic RF shield cap + status LEDs
    const espPcb = new THREE.Mesh(new THREE.BoxGeometry(0.045, ebHeight * 0.58, ebWidth * 0.30), new THREE.MeshStandardMaterial({ color: 0x111827, roughness: 0.38 }));
    espPcb.position.set(0.04, 0.0, ebWidth * 0.22);
    const espRfCap = new THREE.Mesh(new THREE.BoxGeometry(0.04, 0.24, 0.22), new THREE.MeshStandardMaterial({ color: 0xd1d5db, metalness: 0.85, roughness: 0.20 }));
    espRfCap.position.set(-0.002, 0.09, ebWidth * 0.22);
    extBoxGroup.add(espPcb, espRfCap);
    [{ dz: -0.08, on: CFG.grade === 'A', col: 0x10b981 }, { dz: 0.0, on: (CFG.grade === 'B' || CFG.grade === 'C'), col: 0xf59e0b }, { dz: 0.08, on: (CFG.grade === 'C' || CFG.grade === 'D'), col: 0xef4444 }].forEach(s => {
      const m = new THREE.Mesh(new THREE.SphereGeometry(0.026, 10, 8), new THREE.MeshStandardMaterial({ color: s.on ? s.col : 0x64748b, emissive: s.on ? s.col : 0x000000, emissiveIntensity: s.on ? 1.2 : 0.0, roughness: 0.25 }));
      m.position.set(-0.005, -0.17, ebWidth * 0.22 + s.dz);
      extBoxGroup.add(m);
    });

    // Top grommet dots on electrical box
    const gromMat = new THREE.MeshStandardMaterial({ color: 0x334155, roughness: 0.6 });
    const gSolar = new THREE.Mesh(new THREE.CylinderGeometry(0.036, 0.036, 0.06, 12), gromMat);
    gSolar.position.set(0.02, ebHeight / 2 + 0.015, -0.22);
    const gSens = new THREE.Mesh(new THREE.CylinderGeometry(0.036, 0.036, 0.06, 12), gromMat);
    gSens.position.set(0.02, ebHeight / 2 + 0.015, 0.22);
    extBoxGroup.add(gSolar, gSens);

    tag(extBoxGroup, {
      title: 'External Electrical Box (Mainboard + ESP32)',
      desc: 'Mounted outside the insulated crate to keep electronics heat and moisture separated from the produce chamber.',
      live: 'Grade ' + CFG.grade + ' · ' + CFG.pred_rem.toFixed(1) + ' h left'
    });

    // --- 3B. EXTERNAL CLEAR UPRIGHT WATER BOTTLE & TINY WHITE MICRO-PUMP (MOUNTED ON +Z SIDE WALL) ---
    extBottleGroup = new THREE.Group();
    const botR = 0.34;
    const botH = 1.52;
    const botBaseX = 0.34;
    const botBaseY = FOOT_H + botH / 2 + 0.04;
    const botBaseZ = BOX_W / 2 + botR + 0.08;
    extBottleGroup.position.set(botBaseX, botBaseY, botBaseZ);
    extBottleGroup.userData = { baseX: botBaseX, baseZ: botBaseZ };
    crateGroup.add(extBottleGroup);

    // Clear PET bottle body + tapered shoulder + blue cap + live water level
    const petMat = new THREE.MeshPhysicalMaterial({ color: 0xf0f9ff, roughness: 0.12, metalness: 0.02, transparent: true, opacity: 0.36, depthWrite: false });
    const botBody = new THREE.Mesh(new THREE.CylinderGeometry(botR, botR, botH * 0.78, 22), petMat);
    botBody.position.y = -botH * 0.10;
    const botShoulder = new THREE.Mesh(new THREE.CylinderGeometry(botR * 0.36, botR, botH * 0.18, 22), petMat);
    botShoulder.position.y = botH * 0.38;
    const botCap = new THREE.Mesh(new THREE.CylinderGeometry(botR * 0.38, botR * 0.38, 0.13, 18), new THREE.MeshStandardMaterial({ color: 0x1d4ed8, roughness: 0.38 }));
    botCap.position.y = botH * 0.50;
    const waterFrac = Math.max(0.12, Math.min(0.95, CFG.water_pct / 100.0));
    const waterFillH = botH * 0.72 * waterFrac;
    const botWater = new THREE.Mesh(
      new THREE.CylinderGeometry(botR * 0.90, botR * 0.90, waterFillH, 20),
      new THREE.MeshPhysicalMaterial({ color: 0x38bdf8, roughness: 0.12, transparent: true, opacity: 0.58 })
    );
    botWater.position.y = -botH * 0.47 + waterFillH / 2;
    extBottleGroup.add(botBody, botShoulder, botCap, botWater);

    // Tiny white micro-pump mounted cleanly beside the bottle
    const miniPump = new THREE.Group();
    miniPump.position.set(botR + 0.22, -botH * 0.22, -0.02);
    const mpBody = new THREE.Mesh(new THREE.CylinderGeometry(0.14, 0.14, 0.34, 16), new THREE.MeshStandardMaterial({ color: 0xf8fafc, roughness: 0.32, metalness: 0.08 }));
    mpBody.rotation.z = Math.PI / 2;
    const mpHead = new THREE.Mesh(new THREE.BoxGeometry(0.14, 0.24, 0.24), new THREE.MeshStandardMaterial({ color: 0xe2e8f0, roughness: 0.36 }));
    mpHead.position.x = 0.20;
    miniPump.add(mpBody, mpHead);
    extBottleGroup.add(miniPump);

    // Clean transparent feed tube: bottle cap -> tiny white micro-pump -> into internal M-Cycle plenum
    const tubeMat = new THREE.MeshPhysicalMaterial({ color: 0xe0f2fe, roughness: 0.15, transparent: true, opacity: 0.68 });
    const feedCurve1 = new THREE.CatmullRomCurve3([
      new THREE.Vector3(0, botH * 0.54, 0),
      new THREE.Vector3(botR + 0.14, botH * 0.50, 0),
      new THREE.Vector3(botR + 0.24, -botH * 0.06, -0.02),
    ]);
    extBottleGroup.add(new THREE.Mesh(new THREE.TubeGeometry(feedCurve1, 18, 0.022, 8, false), tubeMat));
    const feedCurve2 = new THREE.CatmullRomCurve3([
      new THREE.Vector3(botR + 0.36, -botH * 0.22, -0.02),
      new THREE.Vector3(botR + 0.46, botH * 0.36, -0.10),
      new THREE.Vector3(botR + 0.42, botH * 0.58, -botR - 0.16),
    ]);
    extBottleGroup.add(new THREE.Mesh(new THREE.TubeGeometry(feedCurve2, 18, 0.022, 8, false), tubeMat));

    tag(extBottleGroup, {
      title: 'External Water Bottle & Mini Pump',
      desc: 'Clear upright external reservoir feeding a compact white micro-pump that supplies the internal M-Cycle evaporative core.',
      live: 'Water level est.: ' + CFG.water_pct.toFixed(0) + '% · Core evap ' + CFG.evap_ml_hr.toFixed(1) + ' mL/h'
    });

    // --- 4. NEAT BLACK & RED EXTERIOR WIRING ROUTED TIGHTLY ALONG LID EDGE INTO BLUE ENCLOSURE ---
    extWireGroup = new THREE.Group();
    crateGroup.add(extWireGroup);
    const lidTopY = FOOT_H + BOX_H + 0.06 + lidT / 2;
    const ebTopY = ebBaseY + ebHeight / 2 + 0.03;
    const wireSolarCurve = new THREE.CatmullRomCurve3([
      new THREE.Vector3(ebBaseX - 0.22, lidTopY + 0.03, BOX_W * 0.35),
      new THREE.Vector3(ebBaseX - 0.22, lidTopY - 0.01, BOX_W / 2 + 0.09),
      new THREE.Vector3(ebBaseX - 0.22, ebTopY + 0.22, ebBaseZ - 0.02),
      new THREE.Vector3(ebBaseX - 0.22, ebTopY, ebBaseZ - 0.02)
    ]);
    extWireGroup.add(new THREE.Mesh(new THREE.TubeGeometry(wireSolarCurve, 18, 0.018, 8, false), new THREE.MeshStandardMaterial({ color: 0xdc2626, roughness: 0.42 })));
    const wireSensCurve = new THREE.CatmullRomCurve3([
      new THREE.Vector3(ebBaseX + 0.22, FOOT_H + BOX_H - 0.08, BOX_W / 2 + 0.01),
      new THREE.Vector3(ebBaseX + 0.22, FOOT_H + BOX_H - 0.16, BOX_W / 2 + 0.10),
      new THREE.Vector3(ebBaseX + 0.22, ebTopY + 0.20, ebBaseZ - 0.02),
      new THREE.Vector3(ebBaseX + 0.22, ebTopY, ebBaseZ - 0.02)
    ]);
    extWireGroup.add(new THREE.Mesh(new THREE.TubeGeometry(wireSensCurve, 18, 0.018, 8, false), new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.42 })));
    // Sealed side-wall grommet for under-lid sensor cable
    const wallGrom = new THREE.Mesh(new THREE.CylinderGeometry(0.036, 0.036, 0.06, 12), gromMat);
    wallGrom.rotation.x = Math.PI / 2;
    wallGrom.position.set(ebBaseX + 0.22, FOOT_H + BOX_H - 0.08, BOX_W / 2 + 0.01);
    extWireGroup.add(wallGrom);
  } else {
    // Commercial Wholesale Bin (480 L): keep box size + configurable hardware, styled after AutoCAD prototype
    const solarGroup = new THREE.Group(); lidGroup.add(solarGroup);
    const sFrame = new THREE.Mesh(new THREE.BoxGeometry(BOX_L * 0.46, 0.05, BOX_W * 0.54), new THREE.MeshStandardMaterial({ color: 0xcbd5e1, metalness: 0.72, roughness: 0.25 }));
    sFrame.position.set(-BOX_L * 0.14, lidT / 2 + 0.03, 0.04);
    const sCells = new THREE.Mesh(new THREE.BoxGeometry(BOX_L * 0.43, 0.02, BOX_W * 0.50), new THREE.MeshStandardMaterial({ map: makeSolarTexture(), metalness: 0.45, roughness: 0.18 }));
    sCells.position.set(-BOX_L * 0.14, lidT / 2 + 0.06, 0.04);
    solarGroup.add(sFrame, sCells);
    tag(solarGroup, { title: 'Solar + battery array', desc: 'Powers top axial intake fan(s) and external ESP32 edge node.', live: 'Fan draw: ' + CFG.fan_watts.toFixed(1) + ' W (' + CFG.n_fans + ' fan' + (CFG.n_fans > 1 ? 's' : '') + ')' });

    // AutoCAD-style External Blue Control Box + 2.4" TFT on front-right exterior wall
    extBoxGroup = new THREE.Group();
    const ebW = BOX_L * 0.19, ebH = BOX_H * 0.34, ebD = 0.28;
    const ebX = BOX_L * 0.28, ebY = FOOT_H + BOX_H * 0.52, ebZ = BOX_W / 2 + ebD / 2 + 0.04;
    extBoxGroup.position.set(ebX, ebY, ebZ);
    extBoxGroup.userData = { baseZ: ebZ };
    const blueBoxMat = new THREE.MeshStandardMaterial({ color: 0x3b82f6, roughness: 0.34, metalness: 0.12 });
    const blueBody = new THREE.Mesh(new THREE.BoxGeometry(ebW, ebH, ebD), blueBoxMat);
    blueBody.castShadow = true; extBoxGroup.add(blueBody);
    const pcbMesh = new THREE.Mesh(new THREE.BoxGeometry(ebW * 0.38, ebH * 0.68, 0.04), new THREE.MeshStandardMaterial({ color: 0x22c55e, roughness: 0.45 }));
    pcbMesh.position.set(-ebW * 0.22, 0, ebD / 2 + 0.01); extBoxGroup.add(pcbMesh);
    const tftBezel = new THREE.Mesh(new THREE.BoxGeometry(ebW * 0.38, ebH * 0.68, 0.04), new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.30 }));
    tftBezel.position.set(ebW * 0.22, 0, ebD / 2 + 0.01); extBoxGroup.add(tftBezel);
    const gradeHex = CFG.grade === 'A' ? 0x10b981 : (CFG.grade === 'B' ? 0xf59e0b : (CFG.grade === 'C' ? 0xf97316 : 0xef4444));
    const tftScreen = new THREE.Mesh(new THREE.BoxGeometry(ebW * 0.28, ebH * 0.38, 0.02), new THREE.MeshStandardMaterial({ color: gradeHex, emissive: gradeHex, emissiveIntensity: 0.45 }));
    tftScreen.position.set(ebW * 0.22, ebH * 0.08, ebD / 2 + 0.03); extBoxGroup.add(tftScreen);
    crateGroup.add(extBoxGroup);
    tag(extBoxGroup, { title: 'External ESP32 Control Box & 2.4" TFT (AutoCAD Layout)', desc: 'Front-right weatherproof blue enclosure housing ESP32 Edge-AI node and 7-parameter color TFT outside the insulated 480 L chamber.', live: 'Grade ' + CFG.grade + ' · ' + CFG.pred_rem.toFixed(1) + ' h left' });

    // AutoCAD-style External Water Reservoir + Mini Pump + Tubing (front-right exterior)
    extBottleGroup = new THREE.Group();
    const botR = 0.56, botH = BOX_H * 0.48;
    const botX = BOX_L * 0.06, botY = FOOT_H + botH / 2 + 0.04, botZ = BOX_W / 2 + botR + 0.14;
    extBottleGroup.position.set(botX, botY, botZ);
    extBottleGroup.userData = { baseZ: botZ };
    const bShell = new THREE.Mesh(new THREE.CylinderGeometry(botR, botR, botH, 24), new THREE.MeshStandardMaterial({ color: 0xe0f2fe, transparent: true, opacity: 0.40, roughness: 0.15 }));
    const bWaterH = botH * Math.max(0.10, CFG.water_pct / 100.0);
    const bWater = new THREE.Mesh(new THREE.CylinderGeometry(botR * 0.90, botR * 0.90, bWaterH, 22), new THREE.MeshStandardMaterial({ color: 0x38bdf8, transparent: true, opacity: 0.72, roughness: 0.12 }));
    bWater.position.y = -botH / 2 + bWaterH / 2 + 0.03;
    const bCap = new THREE.Mesh(new THREE.CylinderGeometry(botR * 0.34, botR * 0.34, 0.22, 18), new THREE.MeshStandardMaterial({ color: 0x2563eb, roughness: 0.35 }));
    bCap.position.y = botH / 2 + 0.11;
    const cPump = new THREE.Mesh(new THREE.BoxGeometry(0.46, 0.34, 0.34), new THREE.MeshStandardMaterial({ color: 0xf8fafc, roughness: 0.35 }));
    cPump.position.set(botR + 0.36, -botH * 0.30, 0);
    const tubeMat = new THREE.MeshStandardMaterial({ color: 0xf1f5f9, roughness: 0.30 });
    const tCurve = new THREE.CatmullRomCurve3([
      new THREE.Vector3(0, botH / 2 + 0.14, 0),
      new THREE.Vector3(botR * 0.9, botH / 2 + 0.10, 0),
      new THREE.Vector3(botR + 0.36, -botH * 0.15, 0),
    ]);
    extBottleGroup.add(bShell, bWater, bCap, cPump, new THREE.Mesh(new THREE.TubeGeometry(tCurve, 16, 0.045, 8, false), tubeMat));
    crateGroup.add(extBottleGroup);
    tag(extBottleGroup, { title: CFG.reservoir_l.toFixed(1) + ' L External Water Reservoir & Pump', desc: 'External gravity-fed reservoir and ON/OFF pump feeding the scaled M-Cycle core (AutoCAD prototype layout).', live: 'Evap: ' + CFG.evap_ml_hr.toFixed(1) + ' mL/hr · Runtime: ' + (CFG.tank_runtime_hr > 500 ? '>500' : CFG.tank_runtime_hr.toFixed(1)) + ' hrs' });

    // Red & Black power/sensor cables from external blue box up to lid
    extWireGroup = new THREE.Group();
    const lidTopY = FOOT_H + BOX_H + 0.06;
    const wRed = new THREE.CatmullRomCurve3([
      new THREE.Vector3(ebX - ebW * 0.22, ebY + ebH / 2, ebZ),
      new THREE.Vector3(ebX - ebW * 0.22, lidTopY + 0.16, ebZ),
      new THREE.Vector3(ebX - ebW * 0.22, lidTopY + 0.08, BOX_W * 0.36),
    ]);
    const wBlk = new THREE.CatmullRomCurve3([
      new THREE.Vector3(ebX + ebW * 0.22, ebY + ebH / 2, ebZ),
      new THREE.Vector3(ebX + ebW * 0.22, lidTopY + 0.14, ebZ),
      new THREE.Vector3(ebX + ebW * 0.22, lidTopY + 0.06, BOX_W * 0.36),
    ]);
    extWireGroup.add(
      new THREE.Mesh(new THREE.TubeGeometry(wRed, 14, 0.04, 8, false), new THREE.MeshStandardMaterial({ color: 0xdc2626, roughness: 0.4 })),
      new THREE.Mesh(new THREE.TubeGeometry(wBlk, 14, 0.04, 8, false), new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.4 }))
    );
    crateGroup.add(extWireGroup);
  }

  // ---------------- 4. M-CYCLE CORE + PARTITION + WATER RESERVOIR + TOP FAN ----------------
  mcycleGroup = new THREE.Group(); crateGroup.add(mcycleGroup);
  const bafH = IN_H - PLENUM_BOT - 0.04;
  const coreYBot = UNDERPLATE_Y + 0.03;
  const coreYMid = coreYBot + CORE_H / 2;
  const coreYTop = coreYBot + CORE_H;
  const stepS = STACK_D / Math.max(1, N_PLATES - 1);
  const padT = Math.max(0.007, CFG.pad_dry_thick_mm * MM * 1.4);
  const coreInfo = {
    title: N_PLATES + '-plate M-Cycle core (' + N_WET + 'W / ' + N_DRY + 'D · ' + (IS_SHORT ? 'Short Wall' : 'Long Wall') + ')',
    desc: '| W | D | W | D | ... pattern with ' + CFG.plate_thick_mm + ' mm Al plates, ' + CFG.channel_gap_mm + ' mm gap, and ' + CFG.pad_dry_thick_mm + ' mm wicking pads lining both sides of each wet channel (' + CFG.pad_width_mm.toFixed(0) + ' × ' + CFG.pad_length_mm.toFixed(0) + ' mm).',
    live: 'Supply: ' + CFG.supply_temp.toFixed(1) + ' °C · ε_wb: ' + CFG.eps_wb_pct.toFixed(1) + '% · Evap: ' + CFG.evap_ml_hr.toFixed(1) + ' mL/hr'
  };
  const fanInfo = {
    title: CFG.n_fans + ' × ' + CFG.fan_model,
    desc: 'Mounted horizontally on top of the M-Cycle plates (facing lid), pulling warm outside air from the 20 mm upper plenum and driving 100% downward through the dry channels.',
    live: 'Delivered flow: ' + CFG.vtot_ls.toFixed(1) + ' L/s · Power: ' + CFG.fan_watts.toFixed(1) + ' W'
  };
  platesArray = [];

  if (IS_SHORT) {
    // ===== FKT SKETCH LAYOUT: Cooling core on RIGHT short wall (+X), Partition, Water reservoir along top of partition =====
    const partition = new THREE.Mesh(new THREE.BoxGeometry(0.05, bafH, IN_W - 0.04), baffleMat);
    partition.position.set(PART_X, UNDERPLATE_Y + bafH / 2, 0);
    mcycleGroup.add(partition);
    tag(partition, {
      title: 'Vertical partition wall (FKT sketch layout)',
      desc: 'Separates the right short-side M-Cycle cooling core from the left produce cooling space; stops above the bottom plenum so cooled air flows leftward underneath the porous floor.',
      live: 'Bottom plenum opening: ' + CFG.underplate_height_mm.toFixed(0) + ' mm'
    });

    // Plates stacked along X from right wall inward toward partition, spanning Z (short wall width 250 mm)
    for (let i = 0; i < N_PLATES; i++) {
      const pg = new THREE.Group();
      const px = CORE_X_RIGHT - i * stepS;
      pg.position.set(px, coreYMid, CORE_CENTER_Z);
      pg.userData = { baseX: px, baseZ: CORE_CENTER_Z, index: i };
      pg.add(new THREE.Mesh(new THREE.BoxGeometry(PLATE_T, CORE_H, CORE_W), alMat));
      if (i < N_PLATES - 1 && i % 2 === 0) {
        const padNeg = new THREE.Mesh(new THREE.BoxGeometry(padT, CORE_H - 0.04, CORE_W - 0.04), padMat);
        padNeg.position.set(-(PLATE_T / 2 + padT / 2), 0, 0); pg.add(padNeg);
      }
      if (i > 0 && i % 2 === 1) {
        const padPos = new THREE.Mesh(new THREE.BoxGeometry(padT, CORE_H - 0.04, CORE_W - 0.04), padMat);
        padPos.position.set(PLATE_T / 2 + padT / 2, 0, 0); pg.add(padPos);
      }
      // Upper side exhaust vent markers on front & back ends (±Z) of wet channels
      if (i < N_PLATES - 1 && i % 2 === 0) {
        const slotMat = new THREE.MeshBasicMaterial({ color: 0xe11d48 });
        const slotF = new THREE.Mesh(new THREE.BoxGeometry(stepS * 0.6, CORE_H * 0.22, 0.03), slotMat);
        slotF.position.set(-stepS / 2, CORE_H * 0.34, CORE_W / 2 + 0.01); pg.add(slotF);
        const slotB = slotF.clone(); slotB.position.z = -(CORE_W / 2 + 0.01); pg.add(slotB);
      }
      mcycleGroup.add(pg); platesArray.push(pg); tag(pg, coreInfo);
    }

    // 20 mm sealing manifold + plastic support board on top of right-side core
    const coreMidX = CORE_X_RIGHT - STACK_D / 2;
    const manY = coreYTop + MANIFOLD_H / 2;
    const manifold = new THREE.Mesh(new THREE.BoxGeometry(STACK_D + 0.06, MANIFOLD_H, CORE_W + 0.06), hoodMat);
    manifold.position.set(coreMidX, manY, CORE_CENTER_Z); mcycleGroup.add(manifold);
    const supportBoard = new THREE.Mesh(new THREE.BoxGeometry(STACK_D + 0.10, 0.04, CORE_W + 0.10), new THREE.MeshStandardMaterial({ color: 0x334155, roughness: 0.5 }));
    supportBoard.position.set(coreMidX, coreYTop + MANIFOLD_H, CORE_CENTER_Z); mcycleGroup.add(supportBoard);
    tag(manifold, { title: 'Top manifold & support board (20 mm)', desc: 'Plastic support board with fan cut-out forces 100% of fan discharge down into the short-side M-Cycle dry channels.', live: 'System ΔP: ' + CFG.dp_pa.toFixed(1) + ' Pa' });

    // Horizontal top axial fan(s) on right short-side cooling core
    const fanSize = Math.min(CORE_W * 0.72 / Math.max(1, CFG.n_fans), Math.max(0.42, CFG.fan_width_mm * MM));
    const fanY = coreYTop + MANIFOLD_H + FAN_H / 2 + 0.02;
    for (let f = 0; f < CFG.n_fans; f++) {
      const frac = CFG.n_fans === 1 ? 0.5 : (f + 0.5) / CFG.n_fans;
      const fz = (CORE_CENTER_Z - CORE_W / 2) + frac * CORE_W;
      const fg = new THREE.Group();
      fg.position.set(coreMidX, fanY, fz);
      fg.add(new THREE.Mesh(new THREE.BoxGeometry(Math.min(fanSize, STACK_D + 0.12), FAN_H, fanSize), fanMat));
      const hub = new THREE.Mesh(
        new THREE.CylinderGeometry(fanSize * 0.34, fanSize * 0.34, FAN_H + 0.02, 18),
        new THREE.MeshStandardMaterial({ color: 0x0284c7, emissive: 0x0284c7, emissiveIntensity: 0.25 })
      );
      fg.add(hub);
      mcycleGroup.add(fg); tag(fg, fanInfo);
    }

    // 20 mm upper plenum hood pulling outside air from upper RIGHT short-wall cut-out into top of fan
    const upPlenY = fanY + FAN_H / 2 + UPPER_PLENUM_H / 2;
    const upperHood = new THREE.Mesh(new THREE.BoxGeometry(STACK_D + WALL_TOT + 0.08, UPPER_PLENUM_H, CORE_W + 0.06), hoodMat);
    upperHood.position.set(BOX_L / 2 - (STACK_D + WALL_TOT) / 2, upPlenY, CORE_CENTER_Z);
    mcycleGroup.add(upperHood);
    tag(upperHood, { title: 'Upper intake plenum (20 mm · right short wall)', desc: 'Draws ambient air from the top right short-wall cut-out straight down into the top axial fan.', live: CFG.show_ambient === false ? 'Internal sensor mode (no external probe)' : ('Intake: ' + CFG.ambient_temp.toFixed(1) + ' °C · ' + CFG.ambient_rh.toFixed(0) + '% RH') });

    // Water tank trough removed (replaced by external L-shaped pipe manifold feed)
    const resThickX = 0.36;
    const resH = 0.44;
    const resSpanZ = CORE_W * 0.84;
    const resY = FOOT_H + BOX_H - 0.14 - resH / 2;
    const resX = PART_X - 0.04 - resThickX / 2;
    const resZCenter = CORE_CENTER_Z + CORE_W * 0.07;

    // 5V Mini Peristaltic Dosing Pump mounted neatly beside rear end of top trough (isolated from fan blast!)
    const pumpGroup = new THREE.Group();
    const pumpX = resX;
    const pumpY = resY + 0.04;
    const pumpZ = resZCenter - resSpanZ / 2 - 0.22;
    pumpGroup.position.set(pumpX, pumpY, pumpZ);
    const pumpBodyMat = new THREE.MeshStandardMaterial({ color: 0x0f766e, roughness: 0.35, metalness: 0.22 });
    const pumpMotor = new THREE.Mesh(new THREE.CylinderGeometry(0.13, 0.13, 0.22, 18), pumpBodyMat);
    pumpMotor.rotation.x = Math.PI / 2;
    pumpMotor.position.z = -0.05;
    pumpGroup.add(pumpMotor);
    const pumpHeadShell = new THREE.Mesh(
      new THREE.CylinderGeometry(0.145, 0.145, 0.10, 20),
      new THREE.MeshStandardMaterial({ color: 0xe2e8f0, transparent: true, opacity: 0.55, roughness: 0.15 })
    );
    pumpHeadShell.rotation.x = Math.PI / 2;
    pumpHeadShell.position.z = 0.09;
    pumpGroup.add(pumpHeadShell);
    // Internal 3-roller peristaltic rotor (pinches silicone tube shut when OFF -> 0 mL/h night siphon!)
    pumpRotorGroup = new THREE.Group();
    pumpRotorGroup.position.z = 0.09;
    const rotorHub = new THREE.Mesh(
      new THREE.CylinderGeometry(0.045, 0.045, 0.08, 12),
      new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.4 })
    );
    rotorHub.rotation.x = Math.PI / 2;
    pumpRotorGroup.add(rotorHub);
    for (let r = 0; r < 3; r++) {
      const ang = (r / 3) * Math.PI * 2;
      const roller = new THREE.Mesh(
        new THREE.CylinderGeometry(0.032, 0.032, 0.075, 10),
        new THREE.MeshStandardMaterial({ color: 0x0284c7, roughness: 0.3 })
      );
      roller.rotation.x = Math.PI / 2;
      roller.position.set(Math.cos(ang) * 0.085, Math.sin(ang) * 0.085, 0);
      pumpRotorGroup.add(roller);
    }
    pumpGroup.add(pumpRotorGroup);
    // Pump status LED (emerald green = ML Auto-Drip active, amber = manual)
    pumpLedMesh = new THREE.Mesh(
      new THREE.SphereGeometry(0.032, 10, 8),
      new THREE.MeshStandardMaterial({
        color: CFG.ml_auto_drip ? 0x10b981 : 0xf59e0b,
        emissive: CFG.ml_auto_drip ? 0x10b981 : 0xf59e0b,
        emissiveIntensity: 0.9,
        roughness: 0.2
      })
    );
    pumpLedMesh.position.set(0, 0.155, -0.02);
    pumpGroup.add(pumpLedMesh);
    pumpGroup.userData.keepWithCad = true;
    mcycleGroup.add(pumpGroup);

    // Translucent silicone intake & discharge tubing (trough -> peristaltic pump -> covered top distributor strips)
    const tubeMat = new THREE.MeshStandardMaterial({ color: 0x7dd3fc, transparent: true, opacity: 0.72, roughness: 0.2 });
    const intakeCurve = new THREE.CatmullRomCurve3([
      new THREE.Vector3(resX, resY - resH * 0.34, resZCenter - resSpanZ * 0.35),
      new THREE.Vector3(resX, resY + resH * 0.38, resZCenter - resSpanZ * 0.46),
      new THREE.Vector3(pumpX, pumpY + 0.02, pumpZ + 0.10),
    ]);
    mcycleGroup.add(new THREE.Mesh(new THREE.TubeGeometry(intakeCurve, 16, 0.022, 8, false), tubeMat));

    const headerY = coreYTop + 0.045;
    const zRowA = CORE_CENTER_Z - CORE_W * 0.25; // 60 mm from back edge of 240 mm plate
    const zRowB = CORE_CENTER_Z + CORE_W * 0.25; // 180 mm from back edge of 240 mm plate
    const dischargeCurve = new THREE.CatmullRomCurve3([
      new THREE.Vector3(pumpX + 0.08, pumpY + 0.04, pumpZ + 0.09),
      new THREE.Vector3(PART_X + 0.02, headerY + 0.08, zRowA - 0.14),
      new THREE.Vector3(coreMidX, headerY + 0.03, zRowA),
      new THREE.Vector3(coreMidX, headerY + 0.03, zRowB),
    ]);
    const dischargeMesh = new THREE.Mesh(new THREE.TubeGeometry(dischargeCurve, 22, 0.022, 8, false), tubeMat);
    mcycleGroup.add(dischargeMesh);
    tag(pumpGroup, {
      title: '5V Mini Peristaltic Dosing Pump (' + (CFG.ml_auto_drip ? 'ML Auto-Drip ON' : 'Manual Mode') + ')',
      desc: 'ESP32-pulsed 5V peristaltic pump (~0.80 mL/s). Internal rollers pinch the silicone tube shut when OFF so night-time gravity siphon = 0 mL/h.',
      live: 'Dosing: ' + CFG.drip_rate_ml_hr.toFixed(1) + ' mL/h (' + CFG.drops_per_min.toFixed(1) + ' drops/min) · Pulse: ' + CFG.pump_pulse_sec_5min.toFixed(1) + ' s ON / 5 min'
    });
    tag(dischargeMesh, {
      title: 'Silicone drip feed line (pump → top header)',
      desc: 'Routes metered water pulses from the 5V peristaltic pump over the partition to the covered distributor headers at 60 mm & 180 mm.',
      live: 'Pulse: ' + CFG.pump_pulse_sec_5min.toFixed(1) + ' s / 5 min · <0.03 W avg'
    });

    // Two slim covered distributor header bars (at 60 mm & 180 mm across 240 mm width) + 20 Boiled Cotton Threads (2 per wet channel!)
    const threadsGroup = new THREE.Group();
    const headerBarMat = new THREE.MeshStandardMaterial({ color: 0x0ea5e9, transparent: true, opacity: 0.62, roughness: 0.35 });
    [zRowA, zRowB].forEach(zPos => {
      const hBar = new THREE.Mesh(new THREE.BoxGeometry(STACK_D + 0.04, 0.045, 0.055), headerBarMat);
      hBar.position.set(coreMidX, headerY, zPos);
      threadsGroup.add(hBar);
    });
    const threadMat = new THREE.MeshStandardMaterial({ color: 0xfef3c7, roughness: 0.92 });
    const nWetVis = Math.max(1, N_WET);
    const totalThreadsVis = nWetVis * 2;
    for (let w = 0; w < nWetVis; w++) {
      const wetX = CORE_X_RIGHT - (w * 2 + 0.5) * stepS;
      [zRowA, zRowB].forEach(zPos => {
        const curve = new THREE.QuadraticBezierCurve3(
          new THREE.Vector3(wetX - 0.02, headerY + 0.01, zPos),
          new THREE.Vector3(wetX, headerY - 0.03, zPos),
          new THREE.Vector3(wetX, coreYTop - 0.24, zPos)
        );
        threadsGroup.add(new THREE.Mesh(new THREE.TubeGeometry(curve, 10, 0.013, 6, false), threadMat));
      });
    }
    mcycleGroup.add(threadsGroup);
    const perThreadDpm = CFG.drops_per_min / Math.max(1, totalThreadsVis);
    tag(threadsGroup, {
      title: totalThreadsVis + ' Boiled Cotton Wicking Threads (2 per wet channel)',
      desc: '2–3 mm 100% unbleached cotton cords spaced at 60 mm & 180 mm along the 240 mm plate width (≤60 mm lateral spread) and tucked 30 mm between both 0.4 mm wet cellulose sheets beneath a shielded header.',
      live: perThreadDpm.toFixed(2) + ' drops/min per thread (1 drop / ' + Math.round(60 / Math.max(0.05, perThreadDpm)) + ' s) · 1.20× evap'
    });
  } else {
    // ===== COMMERCIAL LONG-WALL LAYOUT: Cooling core along back long wall (-Z) =====
    const baffle = new THREE.Mesh(new THREE.BoxGeometry(IN_L - 0.04, bafH, 0.05), baffleMat);
    baffle.position.set(0, UNDERPLATE_Y + bafH / 2, CORE_Z_FRONT + 0.06);
    mcycleGroup.add(baffle);
    tag(baffle, { title: 'Airflow barrier / divider wall', desc: 'Seals the M-Cycle bay so 100% of fan air passes downward through the plates into the bottom plenum.', live: 'Bottom plenum opening: ' + CFG.underplate_height_mm.toFixed(0) + ' mm' });

    for (let i = 0; i < N_PLATES; i++) {
      const pg = new THREE.Group();
      const pz = CORE_Z_BACK + i * stepS;
      pg.position.set(CORE_CENTER_X, coreYMid, pz);
      pg.userData = { baseX: CORE_CENTER_X, baseZ: pz, index: i };
      pg.add(new THREE.Mesh(new THREE.BoxGeometry(CORE_W, CORE_H, PLATE_T), alMat));
      if (i < N_PLATES - 1 && i % 2 === 0) {
        const padPos = new THREE.Mesh(new THREE.BoxGeometry(CORE_W - 0.04, CORE_H - 0.04, padT), padMat);
        padPos.position.set(0, 0, PLATE_T / 2 + padT / 2); pg.add(padPos);
      }
      if (i > 0 && i % 2 === 1) {
        const padNeg = new THREE.Mesh(new THREE.BoxGeometry(CORE_W - 0.04, CORE_H - 0.04, padT), padMat);
        padNeg.position.set(0, 0, -(PLATE_T / 2 + padT / 2)); pg.add(padNeg);
      }
      if (i < N_PLATES - 1 && i % 2 === 0) {
        const slotMat = new THREE.MeshBasicMaterial({ color: 0xe11d48 });
        const slotL = new THREE.Mesh(new THREE.BoxGeometry(0.03, CORE_H * 0.22, stepS * 0.6), slotMat);
        slotL.position.set(-CORE_W / 2 - 0.01, CORE_H * 0.34, stepS / 2); pg.add(slotL);
        const slotR = slotL.clone(); slotR.position.x = CORE_W / 2 + 0.01; pg.add(slotR);
      }
      mcycleGroup.add(pg); platesArray.push(pg); tag(pg, coreInfo);
    }

    const manY = coreYTop + MANIFOLD_H / 2;
    const manifold = new THREE.Mesh(new THREE.BoxGeometry(CORE_W + 0.06, MANIFOLD_H, STACK_D + 0.06), hoodMat);
    manifold.position.set(CORE_CENTER_X, manY, CORE_Z_BACK + STACK_D / 2); mcycleGroup.add(manifold);
    const supportBoard = new THREE.Mesh(new THREE.BoxGeometry(CORE_W + 0.10, 0.04, STACK_D + 0.10), new THREE.MeshStandardMaterial({ color: 0x334155, roughness: 0.5 }));
    supportBoard.position.set(CORE_CENTER_X, coreYTop + MANIFOLD_H, CORE_Z_BACK + STACK_D / 2); mcycleGroup.add(supportBoard);
    tag(manifold, { title: 'Top manifold & support board (20 mm)', desc: 'Plastic support board with fan cut-outs seals 100% of fan discharge down into the M-Cycle dry channels.', live: 'System ΔP: ' + CFG.dp_pa.toFixed(1) + ' Pa' });

    const fanSize = Math.min(CORE_W * 0.78 / Math.max(1, CFG.n_fans), Math.max(0.42, CFG.fan_width_mm * MM));
    const fanY = coreYTop + MANIFOLD_H + FAN_H / 2 + 0.02;
    for (let f = 0; f < CFG.n_fans; f++) {
      const frac = CFG.n_fans === 1 ? 0.5 : (f + 0.5) / CFG.n_fans;
      const fx = (CORE_CENTER_X - CORE_W / 2) + frac * CORE_W;
      const fg = new THREE.Group();
      fg.position.set(fx, fanY, CORE_Z_BACK + STACK_D / 2);
      fg.add(new THREE.Mesh(new THREE.BoxGeometry(fanSize, FAN_H, Math.min(fanSize, STACK_D + 0.14)), fanMat));
      const hub = new THREE.Mesh(
        new THREE.CylinderGeometry(fanSize * 0.36, fanSize * 0.36, FAN_H + 0.02, 18),
        new THREE.MeshStandardMaterial({ color: 0x0284c7, emissive: 0x0284c7, emissiveIntensity: 0.25 })
      );
      fg.add(hub);
      mcycleGroup.add(fg); tag(fg, fanInfo);
    }

    const upPlenY = fanY + FAN_H / 2 + UPPER_PLENUM_H / 2;
    const upperHood = new THREE.Mesh(new THREE.BoxGeometry(CORE_W + 0.06, UPPER_PLENUM_H, STACK_D + WALL_TOT + 0.08), hoodMat);
    upperHood.position.set(CORE_CENTER_X, upPlenY, -BOX_W / 2 + (STACK_D + WALL_TOT) / 2); mcycleGroup.add(upperHood);
    tag(upperHood, { title: 'Upper intake plenum (20 mm)', desc: 'Channels outside air horizontally from the top back-wall cut-out straight down into the top axial fan(s).', live: 'Intake: ' + CFG.ambient_temp.toFixed(1) + ' °C · ' + CFG.ambient_rh.toFixed(0) + '% RH' });

    // Water reservoir moved to external front-right bottle + pump (extBottleGroup) to match AutoCAD prototype layout
  }

  // ---------------- 5. POROUS UNDER-PLATE (ALWAYS VISIBLE) + SENSORS + PRODUCE (BANANAS ONLY) ----------------
  floorGroup = new THREE.Group(); crateGroup.add(floorGroup);
  produceGroup = new THREE.Group(); crateGroup.add(produceGroup);
  const prodXMin = -BOX_L / 2 + WALL_TOT + 0.04;
  const prodXMax = IS_SHORT ? (PART_X - 0.06) : (BOX_L / 2 - WALL_TOT - 0.04);
  const prodZBack = IS_SHORT ? (-BOX_W / 2 + WALL_TOT + 0.04) : (CORE_Z_FRONT + 0.10);
  const prodZFront = BOX_W / 2 - WALL_TOT - 0.04;
  const prodLenX = Math.max(0.8, prodXMax - prodXMin);
  const prodDepth = Math.max(0.8, prodZFront - prodZBack);
  const prodXMid = (prodXMin + prodXMax) / 2;
  const prodZMid = (prodZBack + prodZFront) / 2;

  const porousMat = CFG.box_mode === 'commercial'
    ? new THREE.MeshStandardMaterial({ map: makePorousFloorTexture(), color: 0x60a5fa, roughness: 0.38, metalness: 0.08 })
    : new THREE.MeshStandardMaterial({ map: makePorousFloorTexture(), roughness: 0.55 });
  const porousPlate = new THREE.Mesh(new THREE.BoxGeometry(prodLenX, 0.045, prodDepth), porousMat);
  porousPlate.position.set(prodXMid, UNDERPLATE_Y, prodZMid);
  porousPlate.receiveShadow = true;
  floorGroup.add(porousPlate);
  tag(porousPlate, {
    title: 'Porous under-plate (' + CFG.underplate_height_mm.toFixed(0) + ' mm bottom plenum)',
    desc: IS_SHORT
      ? 'Cooled product air exits the bottom of the right short-side cooling core, flows leftward underneath this perforated plate, and rises upward through the holes across the produce.'
      : 'Cooled product air exits the bottom of the M-Cycle plates, travels forward underneath this perforated plate, and rises upward through the holes across the produce.',
    live: 'Product air: ' + CFG.v_prod_ls.toFixed(1) + ' L/s (' + (100 - CFG.work_split_pct) + '%)'
  });

  // Support rails underneath porous plate
  [-prodLenX * 0.36, 0, prodLenX * 0.36].forEach(rx => {
    const rail = new THREE.Mesh(new THREE.BoxGeometry(0.06, PLENUM_BOT - 0.03, prodDepth * 0.92), new THREE.MeshStandardMaterial({ color: 0xd9d2c3 }));
    rail.position.set(prodXMid + rx, FLOOR_BASE_Y + (PLENUM_BOT - 0.03) / 2, prodZMid);
    floorGroup.add(rail);
  });

  // Wall-mounted sensors for Commercial bin only (Prototype sensors are mounted underneath the lid)
  if (CFG.box_mode !== 'prototype') {
    const aht = new THREE.Group(); aht.position.set(prodXMin + 0.04, UNDERPLATE_Y + IN_H * 0.48, prodZMid - prodDepth * 0.14);
    aht.add(new THREE.Mesh(new THREE.BoxGeometry(0.04, 0.22, 0.18), new THREE.MeshStandardMaterial({ color: 0x0f766e })));
    floorGroup.add(aht);
    tag(aht, { title: 'Temperature & Humidity Sensor', desc: 'Inside produce cooling space.', live: CFG.temp_now.toFixed(1) + ' °C · ' + CFG.rh_now.toFixed(0) + '% RH' });

    const mq = new THREE.Group(); mq.position.set(prodXMin + 0.04, UNDERPLATE_Y + IN_H * 0.62, prodZMid + prodDepth * 0.14);
    mq.add(new THREE.Mesh(new THREE.BoxGeometry(0.05, 0.24, 0.20), new THREE.MeshStandardMaterial({ color: 0x1d4ed8 })));
    floorGroup.add(mq);
    tag(mq, { title: 'Gas Sensor', desc: 'Headspace volatile spoilage monitor.', live: CFG.gas_now.toFixed(0) + ' ppm' });
  }

  // Produce payload visual inside the cooling space (whole banana hands)
  const loadMode = CFG.produce_load_mode || 'full';
  const isFull = loadMode === 'full';
  const isHigh = loadMode === 'high';
  const loadTitle = 'Produce payload';
  const prodScale = CFG.box_mode === 'commercial' ? 0.76 : 0.78;
  const produceInfo = {
    title: loadTitle + ' (' + CFG.produce_kg.toFixed(1) + ' kg)',
    desc: 'Whole banana hands stacked on the porous under-plate so cooled air flows upward through the produce.',
    live: 'Respiration heat: ' + CFG.q_resp.toFixed(1) + ' W'
  };
  const addProd = obj => { tag(obj, produceInfo); produceGroup.add(obj); };
  const layers = isFull ? 3 : (isHigh ? 2 : 1);
  const colsX = isFull ? 3 : (isHigh ? 2 : 2);
  const rowsZ = isFull ? 3 : (isHigh ? 2 : 1);
  const maxStackH = Math.max(0.55, IN_H - PLENUM_BOT - 0.55);
  const yStep = layers > 1 ? Math.min(0.42, maxStackH / layers) : 0.0;
  for (let ly = 0; ly < layers; ly++) {
    const yOff = UNDERPLATE_Y + 0.24 + ly * yStep;
    for (let cx = 0; cx < colsX; cx++) {
      for (let rz = 0; rz < rowsZ; rz++) {
        // Leave headroom directly underneath the top partition water reservoir on top layer
        if (IS_SHORT && isFull && ly === layers - 1 && cx === colsX - 1) continue;
        const b = createBananaHand(prodScale);
        const fx = colsX === 1 ? 0.5 : (cx + 0.5) / colsX;
        const fz = rowsZ === 1 ? 0.5 : (rz + 0.5) / rowsZ;
        b.position.set(
          prodXMin + prodLenX * (0.12 + fx * 0.76),
          yOff,
          prodZBack + prodDepth * (0.14 + fz * 0.72)
        );
        b.rotation.set(0.22 + (ly % 2) * 0.12, (cx * 0.9 + rz * 1.1 + ly * 0.6) - 0.4, -0.10 + (rz % 2) * 0.16);
        addProd(b);
      }
    }
  }

  // ---------------- 6. ETHYLENE CONTROL: ACTIVE FAN GAS-PURGE (NO KMnO4 SCRUBBER CARTRIDGE) ----------------
  scrubberGroup = null;
}

// ---------------- Airflow Particles (Matches Sketch + AutoCAD Blue/Red Arrows!) ----------------
function buildParticles() {
  const geom = new THREE.BufferGeometry();
  geom.setAttribute('position', new THREE.BufferAttribute(new Float32Array(PARTICLE_COUNT * 3), 3));
  geom.setAttribute('color', new THREE.BufferAttribute(new Float32Array(PARTICLE_COUNT * 3), 3));
  particleData = [];
  for (let i = 0; i < PARTICLE_COUNT; i++) {
    particleData.push({
      isScrub: i >= 340,
      phase: Math.random(),
      laneFrac: Math.random(),
      chIdx: i % N_DRY,
      wetIdx: i % N_WET,
      exhSide: (i % 2 === 0) ? -1 : 1,
      branch: Math.random() < (CFG.work_split_pct / 100) ? 'working' : 'product'
    });
  }
  particleSystem = new THREE.Points(geom, new THREE.PointsMaterial({ size: 0.11, vertexColors: true, transparent: true, opacity: 0.92 }));
  scene.add(particleSystem);
}

function updateParticles(dt) {
  if (!particleSystem) return;
  particleSystem.visible = showAirflow;
  if (!showAirflow) return;
  const pAttr = particleSystem.geometry.attributes.position, cAttr = particleSystem.geometry.attributes.color;
  const speed = Math.min(1.1, Math.max(0.22, (CFG.vtot_ls / (CFG.box_mode === 'commercial' ? 40.0 : 8.0)) * 0.46));
  const workFrac = CFG.work_split_pct / 100.0;
  const stepS = STACK_D / Math.max(1, N_PLATES - 1);
  const coreYBot = UNDERPLATE_Y + 0.03;
  const coreYTop = coreYBot + CORE_H;
  const upPlenY = coreYTop + MANIFOLD_H + FAN_H + UPPER_PLENUM_H * 0.5;
  const prodXMin = -BOX_L / 2 + WALL_TOT + 0.10;
  const prodXMax = IS_SHORT ? (PART_X - 0.10) : (BOX_L / 2 - WALL_TOT - 0.10);
  const prodZBack = IS_SHORT ? (-BOX_W / 2 + WALL_TOT + 0.10) : (CORE_Z_FRONT + 0.10);
  const prodZFront = BOX_W / 2 - WALL_TOT - 0.12;

  for (let i = 0; i < PARTICLE_COUNT; i++) {
    const p = particleData[i];
    p.phase += dt * speed * (p.isScrub ? 1.15 : 1.0);
    if (p.phase >= 1.0) { p.phase -= 1.0; p.branch = Math.random() < workFrac ? 'working' : 'product'; }
    let x = 0, y = 0, z = 0, r = 0, g = 0, b = 0;

    if (p.isScrub) {
      const sx = IS_SHORT ? (prodXMin + (prodXMax - prodXMin) * 0.34) : (IN_L / 2 - 0.28);
      const sy = FOOT_H + BOX_H - 0.54;
      const sz = IS_SHORT ? (prodZBack + 0.22) : ((prodZBack + prodZFront) / 2);
      const t = p.phase;
      if (CFG.scrubber_mode === 'off') {
        x = prodXMin + t * (prodXMax - prodXMin); y = UNDERPLATE_Y + 0.6 + Math.sin(t * Math.PI) * 0.6; z = (prodZBack + prodZFront) / 2;
        r = 0.05; g = 0.58; b = 0.53;
      } else if (CFG.scrubber_mode === 'passive') {
        if (t < 0.55) {
          const u = t / 0.55;
          x = sx + Math.sin(i * 1.4) * 0.35; y = UNDERPLATE_Y + 0.45 + u * (sy - UNDERPLATE_Y - 0.45);
          z = sz + (1 - u) * 0.55;
          r = 0.55; g = 0.13; b = 0.80;
        } else {
          const u = (t - 0.55) / 0.45;
          x = sx + Math.cos(i * 1.3) * 0.40; y = sy - u * 0.25;
          z = sz + u * 0.75;
          r = 0.01; g = 0.52; b = 0.78;
        }
      } else if (t < 0.45) {
        const u = t / 0.45;
        x = sx - 0.15; y = sy; z = (prodZBack + prodZFront) / 2 - 0.55 + u * 1.1;
        r = 0.55; g = 0.13; b = 0.80;
      } else {
        const u = (t - 0.45) / 0.55;
        x = sx - u * (IN_L * 0.65); y = sy - Math.sin(u * Math.PI) * 0.45; z = prodZFront - 0.35 - u * 0.55;
        r = 0.01; g = 0.52; b = 0.78;
      }
    } else if (IS_SHORT) {
      // Short-wall right-side M-Cycle airflow: top right wall -> down dry -> left under porous floor -> up through produce; wet up -> front/back exhaust
      const t = p.phase;
      const laneZ = (CORE_CENTER_Z - CORE_W * 0.45) + p.laneFrac * (CORE_W * 0.90);
      const dryX = CORE_X_RIGHT - (p.chIdx * 2 + 1.5) * stepS;
      const wetX = CORE_X_RIGHT - (p.wetIdx * 2 + 0.5) * stepS;

      if (t < 0.14) {
        const u = t / 0.14;
        x = (BOX_L / 2 + 0.35) + u * (dryX - (BOX_L / 2 + 0.35)); y = upPlenY; z = laneZ;
        r = 0.92; g = 0.35; b = 0.05;
      } else if (t < 0.24) {
        const u = (t - 0.14) / 0.10;
        x = dryX; y = upPlenY - u * (upPlenY - coreYTop); z = laneZ;
        r = 0.92; g = 0.35; b = 0.05;
      } else if (t < 0.52) {
        const u = (t - 0.24) / 0.28;
        x = dryX; y = coreYTop - u * (coreYTop - (FLOOR_BASE_Y + PLENUM_BOT * 0.45)); z = laneZ;
        r = 0.92 * (1 - u) + 0.01 * u; g = 0.35 * (1 - u) + 0.52 * u; b = 0.05 * (1 - u) + 0.78 * u;
      } else if (p.branch === 'product') {
        const u = (t - 0.52) / 0.48;
        const targetX = prodXMin + ((i * 37) % 100) / 100.0 * (prodXMax - prodXMin);
        if (u < 0.42) {
          const v = u / 0.42;
          x = dryX + v * (targetX - dryX); y = FLOOR_BASE_Y + PLENUM_BOT * 0.48; z = laneZ * (1 - 0.10 * v);
        } else {
          const v = (u - 0.42) / 0.58;
          x = targetX; y = UNDERPLATE_Y + v * (IN_H - PLENUM_BOT - 0.25); z = laneZ * 0.90 + Math.sin(i * 1.9) * 0.18 * v;
        }
        r = 0.01; g = 0.52; b = 0.78;
      } else {
        const u = (t - 0.52) / 0.48;
        if (u < 0.68) {
          const v = u / 0.68;
          x = wetX; y = coreYBot + v * (CORE_H * 0.86); z = laneZ;
          r = 0.05 * (1 - v) + 0.88 * v; g = 0.58 * (1 - v) + 0.11 * v; b = 0.53 * (1 - v) + 0.28 * v;
        } else {
          const v = (u - 0.68) / 0.32;
          const exitStartZ = CORE_CENTER_Z + p.exhSide * (CORE_W * 0.48);
          x = wetX; y = coreYBot + CORE_H * 0.86; z = exitStartZ + p.exhSide * v * 0.85;
          r = 0.88; g = 0.11; b = 0.28;
        }
      }
    } else {
      const t = p.phase;
      const laneX = (CORE_CENTER_X - CORE_W * 0.46) + p.laneFrac * (CORE_W * 0.92);
      const dryZ = CORE_Z_BACK + (p.chIdx * 2 + 1.5) * stepS;
      const wetZ = CORE_Z_BACK + (p.wetIdx * 2 + 0.5) * stepS;

      if (t < 0.14) {
        const u = t / 0.14;
        x = laneX; y = upPlenY; z = (-BOX_W / 2 - 0.35) + u * (dryZ - (-BOX_W / 2 - 0.35));
        r = 0.92; g = 0.35; b = 0.05;
      } else if (t < 0.24) {
        const u = (t - 0.14) / 0.10;
        x = laneX; y = upPlenY - u * (upPlenY - coreYTop); z = dryZ;
        r = 0.92; g = 0.35; b = 0.05;
      } else if (t < 0.52) {
        const u = (t - 0.24) / 0.28;
        x = laneX; y = coreYTop - u * (coreYTop - (FLOOR_BASE_Y + PLENUM_BOT * 0.45)); z = dryZ;
        r = 0.92 * (1 - u) + 0.01 * u; g = 0.35 * (1 - u) + 0.52 * u; b = 0.05 * (1 - u) + 0.78 * u;
      } else if (p.branch === 'product') {
        const u = (t - 0.52) / 0.48;
        const targetZ = prodZBack + ((i * 37) % 100) / 100.0 * (prodZFront - prodZBack);
        if (u < 0.42) {
          const v = u / 0.42;
          x = laneX * (1 - 0.15 * v); y = FLOOR_BASE_Y + PLENUM_BOT * 0.48; z = dryZ + v * (targetZ - dryZ);
        } else {
          const v = (u - 0.42) / 0.58;
          x = laneX * 0.85 + Math.sin(i * 1.9) * 0.18 * v;
          y = UNDERPLATE_Y + v * (IN_H - PLENUM_BOT - 0.25);
          z = targetZ;
        }
        r = 0.01; g = 0.52; b = 0.78;
      } else {
        const u = (t - 0.52) / 0.48;
        if (u < 0.68) {
          const v = u / 0.68;
          x = laneX; y = coreYBot + v * (CORE_H * 0.86); z = wetZ;
          r = 0.05 * (1 - v) + 0.88 * v; g = 0.58 * (1 - v) + 0.11 * v; b = 0.53 * (1 - v) + 0.28 * v;
        } else {
          const v = (u - 0.68) / 0.32;
          const exitStart = CORE_CENTER_X + p.exhSide * (CORE_W * 0.48);
          x = exitStart + p.exhSide * v * 0.85;
          y = coreYBot + CORE_H * 0.86;
          z = wetZ;
          r = 0.88; g = 0.11; b = 0.28;
        }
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
  const fm = isFarmerCompact ? m * 1.22 : m * 1.15;
  const yOff = isFarmerCompact ? 0 : 0.62;
  const cy = FOOT_H + BOX_H * 0.48;
  const endPos = isFarmerCompact
    ? new THREE.Vector3(-2.0 * fm, cy + 2.8 * fm, 8.6 * fm)
    : new THREE.Vector3(7.1 * fm, cy + 3.4 * fm + 0.25, 7.2 * fm);
  const endLook = new THREE.Vector3(0, cy + yOff, 0);
  if (preset === 'mcycle') {
    if (IS_SHORT) {
      endPos.set(6.2 * fm, cy + 1.4 * fm + (isFarmerCompact ? 0 : 0.2), 3.8 * fm);
      endLook.set(PART_X + STACK_D * 0.4, cy + 0.25 + yOff * 0.75, 0);
    } else {
      endPos.set(4.6 * fm, cy + 1.2 * fm + (isFarmerCompact ? 0 : 0.2), -3.4 * fm);
      endLook.set(CORE_CENTER_X, cy + 0.2 + yOff * 0.75, CORE_Z_BACK + STACK_D / 2);
    }
  } else if (preset === 'bottom') {
    endPos.set(5.4 * fm, FLOOR_BASE_Y + 0.9 * fm + (isFarmerCompact ? 0 : 0.15), 4.4 * fm);
    endLook.set(0, UNDERPLATE_Y + yOff * 0.65, 0.2);
  } else if (preset === 'top') {
    endPos.set(0.01, FOOT_H + BOX_H + 6.4 * fm, 0.35);
    endLook.set(0, cy + yOff * 0.4, isFarmerCompact ? 0 : -0.35);
  }
  if (instant) { camera.position.copy(endPos); controls.target.copy(endLook); controls.update(); }
  else { camAnim = { startPos: camera.position.clone(), endPos, startLook: controls.target.clone(), endLook, p: 0 }; }
  document.querySelectorAll('.cam-btn').forEach(b => { const a = b.dataset.cam === preset; b.classList.toggle('active', a); if (a) moveCamPill(b); });
}
document.querySelectorAll('.cam-btn').forEach(btn => btn.addEventListener('click', () => setCameraPreset(btn.dataset.cam, false)));

const btnExplode = document.getElementById('btnExplode');
if (exploded) btnExplode.classList.add('explode-on');
btnExplode.addEventListener('click', () => { exploded = !exploded; targetExplode = exploded ? 1.0 : 0.0; btnExplode.classList.toggle('explode-on', exploded); });
const btnLid = document.getElementById('btnLid');
if (btnLid) {
  btnLid.addEventListener('click', () => {
    showLid = !showLid;
    btnLid.classList.toggle('on', showLid);
    btnLid.textContent = showLid ? 'Lid' : 'No Lid';
  });
}
document.getElementById('btnShell').addEventListener('click', e => { showShell = !showShell; e.target.classList.toggle('on', showShell); });
document.getElementById('btnInsulation').addEventListener('click', e => { showInsulation = !showInsulation; e.target.classList.toggle('insul-on', showInsulation); });
document.getElementById('btnProduce').addEventListener('click', e => { showProduce = !showProduce; e.target.classList.toggle('on', showProduce); });
document.getElementById('btnAirflow').addEventListener('click', e => { showAirflow = !showAirflow; e.target.classList.toggle('on', showAirflow); });

let lastTs = 0;
function animate(ts) {
  requestAnimationFrame(animate);
  const dt = lastTs ? Math.min(0.05, (ts - lastTs) / 1000) : 0.016; lastTs = ts;
  currentExplode += (targetExplode - currentExplode) * 0.09;
  if (lidGroup) {
    const baseLidY = CFG.cad_meshes ? (3.06 + 0.04) : (FOOT_H + BOX_H + 0.06);
    lidGroup.position.y = baseLidY + currentExplode * 1.45;
  }
  if (scrubberGroup) {
    if (IS_SHORT) { scrubberGroup.position.z = (-BOX_W / 2 + WALL_TOT + 0.26) - currentExplode * 0.85; }
    else { scrubberGroup.position.x = IN_L / 2 - 0.28 + currentExplode * 0.95; }
  }
  if (floorGroup) {
    if (IS_SHORT) { floorGroup.position.x = -currentExplode * 0.65; }
    else { floorGroup.position.z = currentExplode * 0.65; }
  }
  if (produceGroup) {
    if (IS_SHORT) { produceGroup.position.x = -currentExplode * 0.65; }
    else { produceGroup.position.z = currentExplode * 0.65; }
  }
  if (cadCoreGroup) cadCoreGroup.position.x = currentExplode * 0.85;
  if (cadFanGroup) {
    cadFanGroup.position.x = currentExplode * 0.85;
    cadFanGroup.position.y = currentExplode * 1.05;
  }
  if (cadPortsGroup) {
    cadPortsGroup.position.x = currentExplode * 0.85;
    cadPortsGroup.position.y = currentExplode * 0.62;
  }
  if (cadPipeGroup) {
    cadPipeGroup.position.x = currentExplode * 0.85;
    cadPipeGroup.position.y = currentExplode * 0.82;
  }
  platesArray.forEach((pg, idx) => {
    if (IS_SHORT) { pg.position.x = pg.userData.baseX + currentExplode * (0.20 + (N_PLATES - 1 - idx) * 0.06); }
    else { pg.position.z = pg.userData.baseZ - currentExplode * (0.20 + (N_PLATES - 1 - idx) * 0.09); }
  });
  if (extBoxGroup) {
    extBoxGroup.position.z = extBoxGroup.userData.baseZ + currentExplode * 0.45;
  }
  if (extBottleGroup) {
    extBottleGroup.position.z = extBottleGroup.userData.baseZ + currentExplode * 0.52;
  }
  if (extWireGroup) {
    extWireGroup.visible = currentExplode < 0.12 && showShell;
  }
  if (cadDualMode) {
    const lidVisible = showLid && !exploded;
    if (cadBoxWithLidGroup) cadBoxWithLidGroup.visible = lidVisible;
    if (cadBoxNoLidGroup) cadBoxNoLidGroup.visible = !lidVisible;
    if (shellGroup) shellGroup.visible = true;
    if (cadDualMat) {
      const wantXray = !showShell;
      if (cadDualMat.transparent !== wantXray) {
        cadDualMat.transparent = wantXray;
        cadDualMat.opacity = wantXray ? 0.24 : 1.0;
        cadDualMat.depthWrite = !wantXray;
        cadDualMat.needsUpdate = true;
      }
    }
  } else {
    if (shellGroup) shellGroup.visible = showShell;
    if (lidGroup) lidGroup.visible = showLid;
  }
  if (insulationGroup) insulationGroup.visible = showInsulation;
  if (lidInsulMesh) lidInsulMesh.visible = !cadDualMode && showInsulation && showShell && showLid;
  if (produceGroup) produceGroup.visible = showProduce;
  if (camAnim) {
    camAnim.p = Math.min(1, camAnim.p + dt * 2.5);
    const e = 1 - Math.pow(1 - camAnim.p, 3);
    camera.position.lerpVectors(camAnim.startPos, camAnim.endPos, e); controls.target.lerpVectors(camAnim.startLook, camAnim.endLook, e);
    if (camAnim.p >= 1) camAnim = null;
  }
  if (pumpRotorGroup) {
    const spinRate = Math.max(0.35, Math.min(3.2, (CFG.drip_rate_ml_hr || 30.0) / 18.0));
    pumpRotorGroup.rotation.z -= dt * spinRate;
  }
  if (pumpLedMesh && pumpLedMesh.material) {
    pumpLedMesh.material.emissiveIntensity = 0.55 + 0.45 * Math.sin((ts || 0) * 0.005);
  }
  updateParticles(dt); controls.update(); renderer.render(scene, camera);
}
async function inflateBase64(b64) {
  const bin = atob(b64);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  const ds = new DecompressionStream('deflate');
  const writer = ds.writable.getWriter();
  writer.write(bytes);
  writer.close();
  const ab = await new Response(ds.readable).arrayBuffer();
  return new Uint8Array(ab);
}

async function decodeCadGeo(part) {
  const [vBytes, fBytes] = await Promise.all([inflateBase64(part.v_z_b64), inflateBase64(part.f_z_b64)]);
  const i16 = new Int16Array(vBytes.buffer, vBytes.byteOffset, vBytes.byteLength / 2);
  const pos = new Float32Array(i16.length);
  const k = 0.1 * MM; // Int16 stores 0.1 mm increments -> scene units (100 mm = 1 unit)
  for (let i = 0; i < i16.length; i++) pos[i] = i16[i] * k;
  const idx = part.idx_type === 'u16'
    ? new Uint16Array(fBytes.buffer, fBytes.byteOffset, fBytes.byteLength / 2)
    : new Uint32Array(fBytes.buffer, fBytes.byteOffset, fBytes.byteLength / 4);
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  geo.setIndex(new THREE.BufferAttribute(idx, 1));
  geo.computeVertexNormals();
  return geo;
}

async function replaceWithExactCadMeshes(cadData) {
  try {
    const p = cadData.parts;

    // v2 Dual-STL Integration: exact box_with_lid.stl & box_no_lid.stl
    if (p.box_with_lid && p.box_no_lid) {
      const [gWithLid, gNoLid, gFloor] = await Promise.all([
        decodeCadGeo(p.box_with_lid),
        decodeCadGeo(p.box_no_lid),
        p.porous_floor ? decodeCadGeo(p.porous_floor) : Promise.resolve(null),
      ]);

      while (shellGroup.children.length) shellGroup.remove(shellGroup.children[0]);
      while (floorGroup.children.length) floorGroup.remove(floorGroup.children[0]);
      while (mcycleGroup.children.length) mcycleGroup.remove(mcycleGroup.children[0]);
      platesArray = [];
      if (extBoxGroup) extBoxGroup.visible = false;
      if (extBottleGroup) extBottleGroup.visible = false;
      if (extWireGroup) extWireGroup.visible = false;

      // Default insulation overlay OFF so the exact AutoCAD STL reads cleanly (still toggleable in Layers)
      showInsulation = false;
      const btnIns = document.getElementById('btnInsulation');
      if (btnIns) btnIns.classList.remove('insul-on');

      cadDualMat = new THREE.MeshStandardMaterial({
        color: 0xeff4f8,
        roughness: 0.44,
        metalness: 0.08,
        side: THREE.DoubleSide,
      });
      const edgeMat = new THREE.LineBasicMaterial({ color: 0x64748b, transparent: true, opacity: 0.36 });

      // 1. box_with_lid.stl
      cadBoxWithLidGroup = new THREE.Group();
      const meshWithLid = new THREE.Mesh(gWithLid, cadDualMat);
      meshWithLid.castShadow = true;
      meshWithLid.receiveShadow = true;
      cadBoxWithLidGroup.add(meshWithLid);
      cadBoxWithLidGroup.add(new THREE.LineSegments(new THREE.EdgesGeometry(gWithLid, 24), edgeMat));
      tag(meshWithLid, {
        title: 'AgroCool Prototype Assembly — With Lid (570 × 458 × 338 mm)',
        desc: 'Exact AutoCAD STL (box_with_lid.stl) with insulated cooler body, split lid, side handles, external cylinder + piping, external heatsink/canister, and internal M-Cycle bay. Toggle "Lid" to open.',
        live: 'Box ' + CFG.temp_now.toFixed(1) + ' °C · ' + CFG.rh_now.toFixed(0) + '% RH · Supply ' + CFG.supply_temp.toFixed(1) + ' °C'
      });
      shellGroup.add(cadBoxWithLidGroup);

      // 2. box_no_lid.stl
      cadBoxNoLidGroup = new THREE.Group();
      const meshNoLid = new THREE.Mesh(gNoLid, cadDualMat);
      meshNoLid.castShadow = true;
      meshNoLid.receiveShadow = true;
      cadBoxNoLidGroup.add(meshNoLid);
      cadBoxNoLidGroup.add(new THREE.LineSegments(new THREE.EdgesGeometry(gNoLid, 24), edgeMat));
      tag(meshNoLid, {
        title: 'AgroCool Prototype Assembly — Open Interior (570 × 456 × 338 mm)',
        desc: 'Exact AutoCAD STL (box_no_lid.stl) exposing the internal M-Cycle heat exchanger, divider wall, produce cooling bay, and external fluid/cooling hardware.',
        live: 'Flow: ' + CFG.v_prod_ls.toFixed(2) + ' L/s · Supply ' + CFG.supply_temp.toFixed(1) + ' °C · Grade ' + CFG.grade
      });
      shellGroup.add(cadBoxNoLidGroup);

      // 3. Perforated blue ventilation floor grid inside the produce chamber
      if (gFloor) {
        const cadFloorMat = new THREE.MeshStandardMaterial({ color: 0x3b82f6, roughness: 0.36, metalness: 0.10 });
        const cadFloorMesh = new THREE.Mesh(gFloor, cadFloorMat);
        cadFloorMesh.receiveShadow = true;
        floorGroup.add(cadFloorMesh);
        floorGroup.add(new THREE.LineSegments(
          new THREE.EdgesGeometry(gFloor, 35),
          new THREE.LineBasicMaterial({ color: 0x93c5fd, transparent: true, opacity: 0.45 })
        ));
        tag(cadFloorMesh, {
          title: 'Blue Perforated Ventilation Floor Grid',
          desc: 'Raised perforated ventilation grid elevating bananas off the base while channeling chilled air evenly upward from the M-Cycle plenum.',
          live: 'Product flow: ' + CFG.v_prod_ls.toFixed(2) + ' L/s · Supply ' + CFG.supply_temp.toFixed(1) + ' °C'
        });
      }

      if (produceGroup) {
        produceGroup.position.y = 0.08;
      }
      if (insulationGroup) {
        insulationGroup.scale.set(4.95 / BOX_L, 2.95 / BOX_H, 3.35 / BOX_W);
      }

      cadDualMode = true;
      return;
    }

    const [gShell, gFloor, gCore, gFan, gPorts, gPipe] = await Promise.all([
      decodeCadGeo(p.shell),
      decodeCadGeo(p.porous_floor),
      decodeCadGeo(p.mcycle_core),
      decodeCadGeo(p.fan_hood),
      decodeCadGeo(p.drip_ports),
      p.pipe_manifold ? decodeCadGeo(p.pipe_manifold) : Promise.resolve(null),
    ]);

    // Clear procedural box shell, floor, and M-Cycle plates while preserving lid, insulation, bananas, pump & scrubber!
    while (shellGroup.children.length) shellGroup.remove(shellGroup.children[0]);
    while (floorGroup.children.length) floorGroup.remove(floorGroup.children[0]);
    // Keep only top partition reservoir + 5V peristaltic pump + tubing inside mcycleGroup; replace plates/manifold/fan/threads with exact AutoCAD meshes!
    const keepInMcycle = [];
    mcycleGroup.children.forEach(ch => {
      if (ch.userData && ch.userData.keepWithCad) keepInMcycle.push(ch);
    });
    while (mcycleGroup.children.length) mcycleGroup.remove(mcycleGroup.children[0]);
    platesArray = [];

    // 1. White Insulated EPS Cooler Box Shell + Air Vent Slots + Internal Partition (Frosted Semi-Transparent White)
    const cadShellMat = new THREE.MeshPhysicalMaterial({
      color: 0xf8fafc, roughness: 0.68, metalness: 0.02, transparent: true, opacity: 0.44,
      side: THREE.DoubleSide, depthWrite: false
    });
    const cadShellMesh = new THREE.Mesh(gShell, cadShellMat);
    shellGroup.add(cadShellMesh);
    const shellEdges = new THREE.LineSegments(
      new THREE.EdgesGeometry(gShell, 24),
      new THREE.LineBasicMaterial({ color: 0x94a3b8, transparent: true, opacity: 0.34 })
    );
    shellGroup.add(shellEdges);
    tag(cadShellMesh, {
      title: 'White Insulated EPS Cooler Box + Air Vents + Partition',
      desc: 'Thick-walled white insulated EPS prototype enclosure (470×330×300 mm) with intake/exhaust vent slots and internal multi-zone partition (~1/3 cooling core, ~2/3 banana storage).',
      live: 'Wall U = ' + CFG.u_side.toFixed(2) + ' W/m²K · Conduction ' + CFG.q_cond.toFixed(1) + ' W'
    });

    // 2. Perforated Blue/White Ventilation Floor Grid (Always visible even when Produce is toggled OFF!)
    const cadFloorMat = new THREE.MeshStandardMaterial({ color: 0x3b82f6, roughness: 0.36, metalness: 0.10 });
    const cadFloorMesh = new THREE.Mesh(gFloor, cadFloorMat);
    cadFloorMesh.receiveShadow = true;
    floorGroup.add(cadFloorMesh);
    floorGroup.add(new THREE.LineSegments(
      new THREE.EdgesGeometry(gFloor, 35),
      new THREE.LineBasicMaterial({ color: 0x93c5fd, transparent: true, opacity: 0.45 })
    ));
    tag(cadFloorMesh, {
      title: 'Blue Perforated Ventilation Floor Grid (399 × 259 × 29 mm)',
      desc: 'Raised blue perforated ventilation grid elevating bananas off the base while channeling chilled air evenly upward from the M-Cycle plenum.',
      live: 'Product flow: ' + CFG.v_prod_ls.toFixed(2) + ' L/s · Supply ' + CFG.supply_temp.toFixed(1) + ' °C'
    });

    // 3. M-Cycle Evaporative Cooling Core wrapped in reflective silver foil / absorbent layers (85 × 246 × 200 mm)
    cadCoreGroup = new THREE.Group();
    const cadCoreMat = new THREE.MeshStandardMaterial({ color: 0xdbe4ee, roughness: 0.24, metalness: 0.72 });
    const cadCoreMesh = new THREE.Mesh(gCore, cadCoreMat);
    cadCoreMesh.castShadow = true;
    cadCoreGroup.add(cadCoreMesh);
    cadCoreGroup.add(new THREE.LineSegments(
      new THREE.EdgesGeometry(gCore, 25),
      new THREE.LineBasicMaterial({ color: 0x0f766e, transparent: true, opacity: 0.42 })
    ));
    mcycleGroup.add(cadCoreGroup);
    tag(cadCoreMesh, {
      title: 'AutoCAD 10W / 10D M-Cycle Plate Core (85 × 246 × 200 mm)',
      desc: 'Exact 21-plate aluminum counterflow core (1.0 mm Al, 3.0 mm gap, 0.4 mm wet cellulose lining both sides of all 10 wet channels).',
      live: 'Supply: ' + CFG.supply_temp.toFixed(1) + ' °C · ε_wb: ' + CFG.eps_wb_pct.toFixed(1) + '% · Evap: ' + CFG.evap_ml_hr.toFixed(1) + ' mL/h'
    });

    // 4. Exact AutoCAD Top 8025 Fan + Curved Transition Manifold Hood (86 × 246 × 53 mm)
    cadFanGroup = new THREE.Group();
    const cadFanMat = new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.38, metalness: 0.28 });
    const cadFanMesh = new THREE.Mesh(gFan, cadFanMat);
    cadFanMesh.castShadow = true;
    cadFanGroup.add(cadFanMesh);
    cadFanGroup.add(new THREE.LineSegments(
      new THREE.EdgesGeometry(gFan, 24),
      new THREE.LineBasicMaterial({ color: 0x38bdf8, transparent: true, opacity: 0.55 })
    ));
    mcycleGroup.add(cadFanGroup);
    tag(cadFanMesh, {
      title: 'AutoCAD Top 8025 5V Fan & Curved Diffuser Manifold (86 × 246 × 53 mm)',
      desc: 'Exact CAD horizontal 8025 axial fan with blades and curved aerodynamic manifold sealing 100% of intake air into the 10 dry channels.',
      live: 'Delivered flow: ' + CFG.vtot_ls.toFixed(2) + ' L/s · ΔP ' + CFG.dp_pa.toFixed(1) + ' Pa · ' + CFG.fan_watts.toFixed(2) + ' W'
    });

    // 5. Exact AutoCAD 20 Top Water Dripping / Cotton Thread Ports (2 rows × 10 wet channels)
    cadPortsGroup = new THREE.Group();
    const cadPortsMat = new THREE.MeshStandardMaterial({ color: 0xf59e0b, roughness: 0.45, metalness: 0.15 });
    const cadPortsMesh = new THREE.Mesh(gPorts, cadPortsMat);
    cadPortsGroup.add(cadPortsMesh);
    mcycleGroup.add(cadPortsGroup);
    const dpmPerThread = CFG.drops_per_min / 20.0;
    tag(cadPortsMesh, {
      title: 'AutoCAD 20 Water Dripper / Boiled Cotton Thread Ports (2 per wet channel)',
      desc: 'Exact CAD twin-row feed ports aligned above all 10 wet channels (2.0 mm boiled cotton wicks tucked 30 mm into each wet gap).',
      live: CFG.drip_rate_ml_hr.toFixed(1) + ' mL/h (' + dpmPerThread.toFixed(2) + ' drops/min/thread · ' + CFG.pump_pulse_sec_5min.toFixed(1) + ' s ON / 5 min)'
    });

    // 6. Updated AutoCAD L-Shaped Water Pipe Manifold (63 × 309 × 179 mm) mounted alongside fan
    if (gPipe) {
      cadPipeGroup = new THREE.Group();
      const cadPipeMat = new THREE.MeshStandardMaterial({ color: 0x0284c7, roughness: 0.30, metalness: 0.25, side: THREE.DoubleSide });
      const cadPipeMesh = new THREE.Mesh(gPipe, cadPipeMat);
      cadPipeMesh.castShadow = true;
      cadPipeGroup.add(cadPipeMesh);
      cadPipeGroup.add(new THREE.LineSegments(
        new THREE.EdgesGeometry(gPipe, 26),
        new THREE.LineBasicMaterial({ color: 0x38bdf8, transparent: true, opacity: 0.52 })
      ));
      mcycleGroup.add(cadPipeGroup);
      tag(cadPipeMesh, {
        title: 'AutoCAD L-Shaped Distribution Pipe Manifold (63 × 309 × 179 mm)',
        desc: 'Multi-tube feed manifold spanning across the top of the M-Cycle core with vertical L-drop leg beside the external electrical box.',
        live: 'Dosing: ' + CFG.drip_rate_ml_hr.toFixed(1) + ' mL/h · ' + CFG.pump_pulse_sec_5min.toFixed(1) + ' s ON / 5 min'
      });
    }

    // Re-attach the animated 5V peristaltic pump (water tank trough removed)
    keepInMcycle.forEach(ch => {
      ch.position.x -= 0.16;
      mcycleGroup.add(ch);
    });

    // Align bananas, lid & external electrical box cleanly to the exact CAD dimensions (570 x 372 x 306 mm)
    if (produceGroup) {
      produceGroup.position.y = 0.08;
    }
    if (lidGroup) {
      lidGroup.scale.set(5.70 / BOX_L, 1.0, 3.72 / BOX_W);
      if (lidGroup.parent !== shellGroup) shellGroup.add(lidGroup);
    }
    const cadShiftZ = (3.72 - BOX_W) / 2;
    if (extBoxGroup) {
      extBoxGroup.userData.baseZ = extBoxGroup.userData.baseZ + cadShiftZ;
      extBoxGroup.position.z = extBoxGroup.userData.baseZ;
    }
    if (extBottleGroup) {
      extBottleGroup.userData.baseZ = extBottleGroup.userData.baseZ + cadShiftZ;
      extBottleGroup.position.z = extBottleGroup.userData.baseZ;
    }
    if (extWireGroup) {
      extWireGroup.position.z = cadShiftZ;
    }
    if (insulationGroup) {
      insulationGroup.scale.set(4.95 / BOX_L, 2.95 / BOX_H, 3.35 / BOX_W);
    }
  } catch (err) {
    console.warn('CAD mesh decode fallback to procedural:', err);
  }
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
    ambient_rh: float = 70.0,
    supply_temp: float | None = None,
    vtot_ls: float = 6.0,
    v_prod_ls: float | None = None,
    work_split_pct: int = 40,
    scrubber_on: bool = True,
    scrubber_mode: str = "passive",
    scrubber_gas_reduction_pct: float = 42.0,
    camera_preset: str = "iso",
    exploded_default: bool = False,
    height: int = 525,
    # Parametric box & physics metadata (defaults = Upgraded Prototype 470x330x300 mm)
    box_mode: str = "prototype",
    box_label: str = "PROTOTYPE 470×330×300",
    outer_l_mm: float = 470.0,
    outer_w_mm: float = 330.0,
    outer_h_mm: float = 300.0,
    inner_l_mm: float = 404.0,
    inner_w_mm: float = 263.0,
    inner_h_mm: float = 271.0,
    insulation_mode: str = "prototype_composite",
    wall_insul_mm: float = 33.0,
    wall_insul_k: float = 0.0462,
    lid_hdpe_mm: float = 3.0,
    lid_insul_mm: float = 5.0,
    shell_hdpe_mm: float = 2.5,
    insul_title: str = "33 mm Composite Insulation (4 walls + bottom)",
    insul_desc: str = "5 mm XPE aluminum-foil foam + 25 mm coconut coir + 3 mm plastic coroplast board on all sides & bottom; 3 mm HDPE + 5 mm XPE foil on lid.",
    core_orientation: str = "short_wall",
    n_wet_channels: int = 10,
    n_dry_channels: int = 10,
    pad_width_mm: float = 240.0,
    pad_length_mm: float = 200.0,
    channel_gap_mm: float = 3.0,
    plate_thick_mm: float = 1.0,
    pad_dry_thick_mm: float = 0.4,
    underplate_height_mm: float = 25.0,
    n_fans: int = 1,
    fan_model: str = "8025 5V Axial (80×80×25 mm)",
    fan_width_mm: float = 80.0,
    fan_height_mm: float = 25.0,
    fan_watts: float = 1.0,
    dp_pa: float = 10.0,
    eps_wb_pct: float = 75.0,
    evap_ml_hr: float = 25.0,
    tank_runtime_hr: float = 60.0,
    reservoir_l: float = 1.5,
    u_side: float = 1.03,
    u_lid: float = 2.53,
    q_cond: float = 5.0,
    q_resp: float = 1.5,
    produce_kg: float = 10.0,
    produce_load_mode: str = "high",
    ui_mode: str = "management",
    ml_auto_drip: bool = False,
    drip_rate_ml_hr: float | None = None,
    drops_per_min: float | None = None,
    pump_pulse_sec_5min: float | None = None,
    show_ambient: bool = True,
    viewer_mode: str = "full",
) -> None:
    """Render the live-synced, true-scale 3D Bio-vault viewport inside Streamlit."""
    sup_t = float(supply_temp) if supply_temp is not None else max(18.0, float(temp_now) - 1.2)
    vp = float(v_prod_ls) if v_prod_ls is not None else float(vtot_ls) * (1.0 - work_split_pct / 100.0)
    eff_drip = float(drip_rate_ml_hr) if drip_rate_ml_hr is not None else round(1.20 * float(evap_ml_hr), 1)
    eff_dpm = float(drops_per_min) if drops_per_min is not None else round((eff_drip / 60.0) / 0.05, 1)
    eff_pulse = float(pump_pulse_sec_5min) if pump_pulse_sec_5min is not None else round((eff_drip / 12.0) / 0.80, 1)
    payload = {
        "temp_now": round(float(temp_now), 1),
        "rh_now": round(float(rh_now), 0),
        "gas_now": round(float(gas_now), 0),
        "pred_rem": round(float(pred_rem), 1),
        "grade": str(grade),
        "water_pct": int(max(5, min(100, water_pct))),
        "scrubber_pct": int(max(0, min(100, scrubber_pct))),
        "selected_batch": str(selected_batch),
        "ambient_temp": round(float(ambient_temp), 1),
        "ambient_rh": round(float(ambient_rh), 0),
        "supply_temp": round(sup_t, 1),
        "vtot_ls": round(float(vtot_ls), 2),
        "v_prod_ls": round(vp, 2),
        "work_split_pct": int(work_split_pct),
        "scrubber_on": bool(scrubber_on),
        "scrubber_mode": str(scrubber_mode if scrubber_on else "off"),
        "scrubber_gas_reduction_pct": round(float(scrubber_gas_reduction_pct), 1),
        "camera_preset": camera_preset if camera_preset in ("iso", "mcycle", "bottom", "top") else "iso",
        "exploded_default": bool(exploded_default),
        "box_mode": box_mode,
        "box_label": box_label,
        "outer_l_mm": float(outer_l_mm),
        "outer_w_mm": float(outer_w_mm),
        "outer_h_mm": float(outer_h_mm),
        "inner_l_mm": float(inner_l_mm),
        "inner_w_mm": float(inner_w_mm),
        "inner_h_mm": float(inner_h_mm),
        "insulation_mode": insulation_mode,
        "wall_insul_mm": float(wall_insul_mm),
        "wall_insul_k": float(wall_insul_k),
        "lid_hdpe_mm": float(lid_hdpe_mm),
        "lid_insul_mm": float(lid_insul_mm),
        "shell_hdpe_mm": float(shell_hdpe_mm),
        "insul_title": insul_title,
        "insul_desc": insul_desc,
        "core_orientation": core_orientation if core_orientation in ("short_wall", "long_wall") else "short_wall",
        "n_wet_channels": int(n_wet_channels),
        "n_dry_channels": int(n_dry_channels),
        "pad_width_mm": float(pad_width_mm),
        "pad_length_mm": float(pad_length_mm),
        "channel_gap_mm": float(channel_gap_mm),
        "plate_thick_mm": float(plate_thick_mm),
        "pad_dry_thick_mm": float(pad_dry_thick_mm),
        "underplate_height_mm": float(underplate_height_mm),
        "n_fans": int(n_fans),
        "fan_model": fan_model,
        "fan_width_mm": float(fan_width_mm),
        "fan_height_mm": float(fan_height_mm),
        "fan_watts": round(float(fan_watts), 2),
        "dp_pa": round(float(dp_pa), 1),
        "eps_wb_pct": round(float(eps_wb_pct), 1),
        "evap_ml_hr": round(float(evap_ml_hr), 1),
        "tank_runtime_hr": round(float(tank_runtime_hr), 1),
        "reservoir_l": float(reservoir_l),
        "u_side": round(float(u_side), 2),
        "u_lid": round(float(u_lid), 2),
        "q_cond": round(float(q_cond), 1),
        "q_resp": round(float(q_resp), 1),
        "produce_kg": float(produce_kg),
        "produce_load_mode": produce_load_mode,
        "ui_mode": "farmer" if ui_mode == "farmer" else "management",
        "ml_auto_drip": bool(ml_auto_drip),
        "drip_rate_ml_hr": round(eff_drip, 1),
        "drops_per_min": round(eff_dpm, 1),
        "pump_pulse_sec_5min": round(eff_pulse, 1),
        "show_ambient": bool(show_ambient),
        "viewer_mode": viewer_mode if viewer_mode in ("farmer_compact", "mgmt_clean") else "full",
        "cad_meshes": _load_prototype_cad_meshes() if box_mode == "prototype" else None,
    }
    html = _TEMPLATE.replace("__CFG__", json.dumps(payload)).replace("__SHELL_H__", str(height - 4))
    embed_html(html, height=height)
