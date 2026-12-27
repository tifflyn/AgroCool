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
  <link
    href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@500;600;700;800&family=JetBrains+Mono:wght@500;600;700&display=swap"
    rel="stylesheet" media="print" onload="this.media='all'" />
  <script src="https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js"></script>
  <script src="https://cdn.jsdelivr.net/npm/three@0.128.0/examples/js/controls/OrbitControls.js"></script>
  <style>
    * {
      box-sizing: border-box;
      margin: 0;
      padding: 0;
    }

    body {
      font-family: 'Plus Jakarta Sans', -apple-system, sans-serif;
      background: transparent;
      overflow: hidden;
      user-select: none;
    }

    .vault-shell {
      width: 100%;
      height: __SHELL_H__px;
      border-radius: 18px;
      border: 1px solid #E2E8E4;
      overflow: hidden;
      display: flex;
      flex-direction: column;
      background: #FFFFFF;
      box-shadow: 0 8px 26px rgba(15, 23, 42, 0.06);
    }

    .toolbar {
      background: #FFFFFF;
      border-bottom: 1px solid #E2E8E4;
      padding: 8px 12px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      flex-wrap: wrap;
      gap: 8px;
      z-index: 5;
    }

    .cam-track {
      position: relative;
      display: inline-flex;
      align-items: center;
      gap: 2px;
      background: #F1F5F3;
      border: 1px solid #E2E8E4;
      border-radius: 11px;
      padding: 3px;
    }

    .cam-pill {
      position: absolute;
      top: 3px;
      left: 3px;
      height: calc(100% - 6px);
      border-radius: 8px;
      background: #15803D;
      box-shadow: 0 2px 0 #166534;
      transition: transform .36s cubic-bezier(0.34, 1.56, 0.64, 1), width .36s cubic-bezier(0.34, 1.56, 0.64, 1);
      pointer-events: none;
      z-index: 0;
    }

    .cam-btn {
      position: relative;
      z-index: 1;
      border: none;
      background: transparent;
      color: #334155;
      font-family: inherit;
      font-size: 12px;
      font-weight: 700;
      padding: 5px 11px;
      border-radius: 8px;
      cursor: pointer;
      transition: color .18s;
      display: inline-flex;
      gap: 5px;
      align-items: center;
    }

    .cam-btn.active {
      color: #FFFFFF;
    }

    .layer-group {
      position: relative;
      display: flex;
      align-items: center;
      gap: 6px;
      flex-wrap: nowrap;
    }

    .tog-btn {
      border: 1px solid #E2E8E4;
      background: #FFFFFF;
      color: #334155;
      font-family: inherit;
      font-size: 12px;
      font-weight: 700;
      padding: 5px 11px;
      border-radius: 9px;
      cursor: pointer;
      box-shadow: 0 1px 0 #E2E8E4;
      transition: transform .12s, box-shadow .12s, border-color .15s, background .15s;
    }

    .tog-btn:hover {
      transform: translateY(-1px);
      border-color: #15803D;
    }

    .tog-btn:active {
      transform: translateY(1px);
      box-shadow: 0 0 0 #E2E8E4;
    }

    .tog-btn.on {
      background: #DCFCE7;
      border-color: #86EFAC;
      color: #166534;
    }

    .tog-btn.insul-on {
      background: #FEF3C7;
      border-color: #FCD34D;
      color: #92400E;
    }

    .tog-btn.explode-on {
      background: #FEF3C7;
      border-color: #F59E0B;
      color: #92400E;
    }

    .tog-btn.xray-on {
      background: #E0F2FE;
      border-color: #38BDF8;
      color: #0369A1;
    }

    .layers-wrap {
      position: relative;
    }

    .layers-menu {
      position: absolute;
      top: calc(100% + 6px);
      right: 0;
      z-index: 30;
      display: none;
      min-width: 176px;
      background: #FFFFFF;
      border: 1px solid #E2E8E4;
      border-radius: 12px;
      padding: 6px;
      box-shadow: 0 10px 26px rgba(15, 23, 42, 0.12);
      flex-direction: column;
      gap: 4px;
    }

    .layers-menu.open {
      display: flex;
    }

    .layers-menu .tog-btn {
      width: 100%;
      text-align: left;
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding: 6px 10px;
      box-shadow: none;
      transform: none !important;
    }

    .layers-menu .tog-btn::after {
      content: 'OFF';
      font-size: 12px;
      font-weight: 700;
      opacity: 0.6;
    }

    .layers-menu .tog-btn.on::after,
    .layers-menu .tog-btn.insul-on::after,
    .layers-menu .tog-btn.explode-on::after {
      content: 'ON';
      opacity: 1;
    }

    .viewport {
      position: relative;
      flex: 1 1 0%;
      min-height: 0;
      width: 100%;
      overflow: hidden;
      background: radial-gradient(circle at 50% 30%, #F8FAFC 0%, #EFF4F9 60%, #E2E8E4 100%);
      cursor: grab;
      touch-action: none;
      -webkit-user-select: none;
      user-select: none;
    }

    .viewport canvas {
      position: absolute;
      inset: 0;
      display: block;
      width: 100% !important;
      height: 100% !important;
      touch-action: none;
      -webkit-touch-callout: none;
    }

    .viewport:active {
      cursor: grabbing;
    }

    .hud {
      position: absolute;
      top: 10px;
      left: 10px;
      z-index: 10;
      pointer-events: none;
      background: rgba(255, 255, 255, 0.92);
      backdrop-filter: blur(8px);
      -webkit-backdrop-filter: blur(8px);
      border: 1px solid #E2E8E4;
      border-radius: 10px;
      padding: 6px 12px;
      box-shadow: 0 2px 10px rgba(15, 23, 42, 0.06);
      display: inline-flex;
      align-items: center;
      gap: 10px;
      flex-wrap: wrap;
    }

    .hud-temp {
      font-family: 'JetBrains Mono', monospace;
      font-size: 13px;
      font-weight: 800;
      color: #0F766E;
    }

    .hud-rh {
      font-family: 'JetBrains Mono', monospace;
      font-size: 12px;
      color: #334155;
      font-weight: 700;
    }

    .hud-grade {
      font-family: 'JetBrains Mono', monospace;
      font-size: 12px;
      font-weight: 800;
      padding: 1px 8px;
      border-radius: 999px;
      color: #FFFFFF;
    }

    .hud-sep {
      color: #CBD5E1;
      font-size: 12px;
    }

    .hud-sub {
      font-family: 'JetBrains Mono', monospace;
      font-size: 12px;
      color: #334155;
      font-weight: 600;
    }

    /* Consolidated bottom bar */
    .bottom-bar {
      position: absolute;
      bottom: 10px;
      left: 12px;
      right: 12px;
      z-index: 10;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      pointer-events: none;
    }

    .legend-btn {
      pointer-events: auto;
      border: 1px solid #E2E8E4;
      background: rgba(255, 255, 255, 0.94);
      color: #334155;
      font-family: inherit;
      font-size: 12px;
      font-weight: 700;
      padding: 6px 12px;
      border-radius: 10px;
      cursor: pointer;
      box-shadow: 0 2px 6px rgba(15, 23, 42, 0.06);
    }

    .legend-panel {
      position: absolute;
      bottom: 48px;
      left: 12px;
      z-index: 11;
      display: none;
      background: rgba(255, 255, 255, 0.97);
      border: 1px solid #E2E8E4;
      border-radius: 12px;
      padding: 9px 12px;
      font-family: 'JetBrains Mono', monospace;
      font-size: 12px;
      color: #334155;
      box-shadow: 0 8px 20px rgba(15, 23, 42, 0.1);
    }

    .legend-panel.open {
      display: block;
    }

    .leg-item {
      display: flex;
      align-items: center;
      gap: 6px;
      padding: 2px 0;
    }

    .leg-dot {
      width: 8px;
      height: 8px;
      border-radius: 50%;
      display: inline-block;
    }

    .hint {
      font-family: 'JetBrains Mono', monospace;
      font-size: 12px;
      color: #475569;
      background: rgba(255, 255, 255, 0.9);
      padding: 5px 10px;
      border-radius: 9px;
      border: 1px solid #E2E8E4;
    }

    .callout {
      position: absolute;
      right: 12px;
      bottom: 52px;
      z-index: 12;
      width: min(310px, calc(100% - 24px));
      max-height: calc(100% - 108px);
      overflow-y: auto;
      display: none;
      background: #FFFFFF;
      border: 1px solid #E2E8E4;
      border-left: 4px solid #15803D;
      border-radius: 13px;
      padding: 11px 13px 12px 14px;
      box-shadow: 0 10px 26px rgba(15, 23, 42, 0.12);
    }

    .callout.open {
      display: block;
    }

    .co-title {
      font-size: 13px;
      font-weight: 800;
      color: #0F172A;
      padding-right: 18px;
    }

    .co-desc {
      font-size: 12px;
      color: #475569;
      margin-top: 3px;
      line-height: 1.4;
    }

    .co-live {
      font-family: 'JetBrains Mono', monospace;
      font-size: 12px;
      font-weight: 700;
      color: #166534;
      margin-top: 5px;
    }

    .co-x {
      position: absolute;
      top: 6px;
      right: 8px;
      border: none;
      background: transparent;
      font-size: 14px;
      color: #64748B;
      cursor: pointer;
    }

    /* Simplified Farmer Compact Mode: drag-to-rotate crate preview only */
    .compact-hint {
      position: absolute;
      bottom: 8px;
      right: 10px;
      z-index: 10;
      pointer-events: none;
      display: none;
      font-family: 'Plus Jakarta Sans', sans-serif;
      font-size: 10.5px;
      font-weight: 600;
      color: #64748B;
      background: rgba(255, 255, 255, 0.88);
      padding: 3px 9px;
      border-radius: 999px;
      border: 1px solid #E2E8E4;
    }

    .vault-shell.farmer-compact {
      border: none;
      border-radius: 10px;
      box-shadow: none;
      background: #FFFFFF;
    }

    .vault-shell.farmer-compact .toolbar,
    .vault-shell.farmer-compact .hud,
    .vault-shell.farmer-compact .bottom-bar,
    .vault-shell.farmer-compact .legend-panel,
    .vault-shell.farmer-compact .callout {
      display: none !important;
    }

    .vault-shell.farmer-compact .viewport {
      background: linear-gradient(180deg, #E3EAE6 0%, #CBD7D1 100%);
    }

    .vault-shell.farmer-compact .compact-hint {
      display: inline-block;
    }

    /* Management Clean Flat Mode: "3D vault" + 6 segmented buttons (Isometric|Core|Floor|Top|Exploded|Airflow) */
    .vault-title {
      display: none;
      font-family: 'Inter', system-ui, sans-serif;
      font-size: 13.5px;
      font-weight: 700;
      color: #111827;
      margin-right: auto;
    }

    .vault-shell.mgmt-clean {
      border: none;
      border-radius: 0;
      box-shadow: none;
      background: #FFFFFF;
    }

    .vault-shell.mgmt-clean .toolbar {
      background: #FFFFFF;
      border-bottom: none;
      padding: 0 2px 10px 2px;
      gap: 6px;
      justify-content: flex-end;
      align-items: center;
    }

    .vault-shell.mgmt-clean .vault-title {
      display: inline-block;
    }

    .vault-shell.mgmt-clean .cam-track {
      background: transparent;
      border: none;
      padding: 0;
      gap: 5px;
    }

    .vault-shell.mgmt-clean .cam-pill {
      display: none;
    }

    .vault-shell.mgmt-clean .cam-btn {
      border: 1px solid #E2E7E4;
      background: #FFFFFF;
      color: #111827;
      font-size: 11.5px;
      font-weight: 600;
      padding: 5px 10px;
      border-radius: 7px;
      box-shadow: none;
    }

    .vault-shell.mgmt-clean .cam-btn:hover {
      background: #F8FAF9;
      border-color: #B7C4BC;
    }

    .vault-shell.mgmt-clean .cam-btn.active {
      background: #146133;
      border-color: #146133;
      color: #FFFFFF;
    }

    .vault-shell.mgmt-clean .cam-ico {
      display: none;
    }

    .vault-shell.mgmt-clean .tog-btn {
      border: 1px solid #E2E7E4;
      background: #FFFFFF;
      color: #111827;
      font-size: 11.5px;
      font-weight: 600;
      padding: 5px 10px;
      border-radius: 7px;
      box-shadow: none;
      transform: none !important;
    }

    .vault-shell.mgmt-clean .tog-btn:hover {
      background: #F8FAF9;
      border-color: #B7C4BC;
    }

    .vault-shell.mgmt-clean .tog-btn.on,
    .vault-shell.mgmt-clean .tog-btn.explode-on {
      background: #F0FDF4;
      border-color: #146133;
      color: #146133;
    }

    .vault-shell.mgmt-clean #btnShell,
    .vault-shell.mgmt-clean #btnInsulation,
    .vault-shell.mgmt-clean #btnProduce,
    .vault-shell.mgmt-clean #btnResetView {
      display: none !important;
    }

    .vault-shell.mgmt-clean .hud,
    .vault-shell.mgmt-clean .bottom-bar,
    .vault-shell.mgmt-clean .legend-panel {
      display: none !important;
    }

    .vault-shell.mgmt-clean .viewport {
      background: #FFFFFF;
    }

    @media (max-width: 640px) {
      .toolbar {
        padding: 6px 8px;
        gap: 6px;
      }

      .cam-track {
        width: 100%;
        justify-content: space-between;
      }

      .cam-btn {
        flex: 1;
        justify-content: center;
        padding: 6px 4px;
        font-size: 11.5px;
      }

      .layer-group {
        width: 100%;
        display: flex;
        justify-content: space-between;
        gap: 8px;
      }

      .layers-wrap {
        flex: 1;
        display: flex;
      }

      .layers-wrap>.tog-btn {
        width: 100%;
      }

      #btnResetView {
        flex: 1;
      }

      .tog-btn {
        text-align: center;
        font-size: 12px;
        padding: 6px 10px;
      }

      .hud {
        top: 8px;
        left: 8px;
        right: 8px;
        max-width: calc(100% - 16px);
        padding: 6px 10px;
        border-radius: 11px;
        flex-wrap: wrap;
        justify-content: center;
        gap: 4px 7px;
      }

      .hud-temp {
        font-size: 12.5px;
      }

      .hud-rh {
        font-size: 11.5px;
      }

      .hud-grade {
        font-size: 11px;
        padding: 1px 7px;
      }

      .hud-sub {
        font-size: 11.5px;
      }

      .hud-sub.dim {
        display: none;
      }

      .hint {
        display: none;
      }

      .callout {
        left: 8px;
        right: 8px;
        width: auto;
        bottom: 44px;
      }
    }
  </style>
</head>

<body>
  <div class="vault-shell" id="vaultShell">
    <div class="toolbar">
      <span class="vault-title">3D vault</span>
      <div class="cam-track" id="camTrack">
        <div class="cam-pill" id="camPill"></div>
        <button class="cam-btn" data-cam="iso" title="Isometric view"><span class="tx">Iso</span></button>
        <button class="cam-btn" data-cam="front" title="Front elevation"><span class="tx">Front</span></button>
        <button class="cam-btn" data-cam="mcycle" title="Internal cooling core &amp; sensors"><span
            class="tx">Internal</span></button>
        <button class="cam-btn" data-cam="top" title="Top view"><span class="tx">Top</span></button>
      </div>
      <div class="layer-group">
        <div class="layers-wrap">
          <button id="btnLayersMenu" class="tog-btn" type="button" aria-expanded="false">Layers ▾</button>
          <div class="layers-menu" id="layersMenu">
            <button id="btnExplode" class="tog-btn" type="button">Explode</button>
            <button id="btnXray" class="tog-btn" type="button">X-Ray</button>
            <button id="btnShell" class="tog-btn on" type="button">Shell</button>
            <button id="btnInsulation" class="tog-btn insul-on" type="button">Insulation</button>
            <button id="btnProduce" class="tog-btn on" type="button">Produce</button>
            <button id="btnAirflow" class="tog-btn on" type="button">Airflow</button>
          </div>
        </div>
        <button id="btnResetView" class="tog-btn" type="button" title="Reset camera to Isometric">Reset View</button>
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
        <div style="font-weight:800;color:#0F172A;margin-bottom:3px;">Hardware Topology</div>
        <div class="leg-item"><span class="leg-dot" style="background:#06B6D4;"></span>Sensor (AHT20 Temp/RH &amp;
          MQ-135 Gas)</div>
        <div class="leg-item"><span class="leg-dot" style="background:#8B5CF6;"></span>Control (Sealed Electronics Bay
          &amp; LCD)</div>
        <div class="leg-item"><span class="leg-dot" style="background:#F97316;"></span>Actuator (Air Intake Fan &amp;
          Peristaltic Pump)</div>
        <div class="leg-item"><span class="leg-dot" style="background:#EF4444;"></span>Power / Alert (Solar Bus &amp;
          Status LED)</div>
        <div style="border-top:1px solid #E2E8E4;margin:5px 0 4px;padding-top:4px;font-weight:800;color:#0F172A;">
          Airflow Paths</div>
        <div class="leg-item"><span class="leg-dot" style="background:#EA580C;"></span>Warm intake → top plenum &amp;
          fan (100%)</div>
        <div class="leg-item"><span class="leg-dot" style="background:#0284C7;"></span>Cooled product air → bottom → up
          porous floor (<span id="lProd">60</span>%)</div>
        <div class="leg-item"><span class="leg-dot" style="background:#0D9488;"></span>Wet channel counterflow (<span
            id="lWork">40</span>%)</div>
        <div class="leg-item"><span class="leg-dot" style="background:#E11D48;"></span>Wet exhaust → rear exhaust pipe
        </div>
        <div class="leg-item"><span class="leg-dot" style="background:#7E22CE;"></span><span id="lScrub">Active fan
            ethylene gas-purge</span></div>
      </div>
      <div class="callout" id="callout">
        <button class="co-x" id="calloutX">✕</button>
        <div class="co-title" id="coTitle"></div>
        <div class="co-desc" id="coDesc"></div>
        <div class="co-live" id="coLive"></div>
      </div>
      <div class="bottom-bar">
        <button class="legend-btn" id="legendBtn">ⓘ Legend &amp; Airflow</button>
        <div class="hint">Drag: rotate · Pinch / Scroll: zoom · Click a component for details</div>
      </div>
      <div class="compact-hint">Drag to rotate</div>
    </div>
  </div>

  <script>

    const CFG = __CFG__;

    let isFarmerCompact = CFG.viewer_mode === 'farmer_compact';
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
      const g = ctx.createLinearGradient(0, 0, 256, 256);
      g.addColorStop(0, '#071326'); g.addColorStop(0.5, '#0f2547'); g.addColorStop(1, '#091830');
      ctx.fillStyle = g; ctx.fillRect(0, 0, 256, 256);
      // Subtle monocrystalline silver fingers & busbars
      ctx.strokeStyle = 'rgba(186, 214, 247, 0.22)'; ctx.lineWidth = 1;
      for (let i = 0; i <= 32; i++) {
        ctx.beginPath(); ctx.moveTo(0, i * 8); ctx.lineTo(256, i * 8); ctx.stroke();
      }
      ctx.strokeStyle = 'rgba(226, 232, 240, 0.55)'; ctx.lineWidth = 2;
      for (let i = 1; i < 6; i++) {
        ctx.beginPath(); ctx.moveTo(i * (256 / 6), 0); ctx.lineTo(i * (256 / 6), 256); ctx.stroke();
      }
      ctx.strokeStyle = 'rgba(148, 163, 184, 0.45)'; ctx.lineWidth = 2;
      for (let i = 1; i < 4; i++) {
        ctx.beginPath(); ctx.moveTo(0, i * 64); ctx.lineTo(256, i * 64); ctx.stroke();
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
      ctx.fillStyle = '#3B82F6'; ctx.fillRect(0, 0, 512, 384);
      ctx.strokeStyle = '#60A5FA'; ctx.lineWidth = 5; ctx.strokeRect(2, 2, 508, 380);
      // Perforated circular airflow holes across the Engineering Blue HDPE tray
      const cols = 16, rows = 11;
      for (let r = 0; r < rows; r++) {
        for (let col = 0; col < cols; col++) {
          const cx = 24 + col * ((512 - 48) / (cols - 1));
          const cy = 24 + r * ((384 - 48) / (rows - 1));
          ctx.beginPath();
          ctx.arc(cx, cy, 6.8, 0, Math.PI * 2);
          ctx.fillStyle = '#1D4ED8';
          ctx.fill();
          ctx.beginPath();
          ctx.arc(cx, cy, 4.8, 0, Math.PI * 2);
          ctx.fillStyle = '#0F172A';
          ctx.fill();
        }
      }
      const tex = new THREE.CanvasTexture(c); tex.anisotropy = 4; return tex;
    }
    function makeLcdTexture() {
      const c = document.createElement('canvas'); c.width = 160; c.height = 120;
      const ctx = c.getContext('2d');
      ctx.fillStyle = '#0B1220'; ctx.fillRect(0, 0, 160, 120);
      ctx.strokeStyle = '#8B5CF6'; ctx.lineWidth = 4; ctx.strokeRect(4, 4, 152, 112);
      ctx.fillStyle = '#38BDF8'; ctx.font = 'bold 26px monospace';
      ctx.fillText(CFG.temp_now.toFixed(1) + 'C', 14, 42);
      ctx.fillStyle = '#34D399'; ctx.font = 'bold 20px monospace';
      ctx.fillText(CFG.rh_now.toFixed(0) + '% RH', 14, 74);
      ctx.fillStyle = '#FDE047'; ctx.font = 'bold 16px monospace';
      ctx.fillText('GRD ' + CFG.grade + '  ' + CFG.gas_now.toFixed(0) + 'ppm', 14, 102);
      const tex = new THREE.CanvasTexture(c); tex.anisotropy = 4; return tex;
    }
    function buildStudioEnvMap(rend) {
      try {
        const pmrem = new THREE.PMREMGenerator(rend);
        pmrem.compileEquirectangularShader();
        const envScene = new THREE.Scene();
        envScene.background = new THREE.Color(0xe8eef4);
        const topPanel = new THREE.Mesh(new THREE.PlaneGeometry(18, 18), new THREE.MeshBasicMaterial({ color: 0xffffff, side: THREE.DoubleSide }));
        topPanel.position.set(0, 8, 0); topPanel.rotation.x = Math.PI / 2; envScene.add(topPanel);
        const warmPanel = new THREE.Mesh(new THREE.PlaneGeometry(12, 8), new THREE.MeshBasicMaterial({ color: 0xfff4e0, side: THREE.DoubleSide }));
        warmPanel.position.set(8, 3, 6); warmPanel.lookAt(0, 0, 0); envScene.add(warmPanel);
        const coolPanel = new THREE.Mesh(new THREE.PlaneGeometry(12, 8), new THREE.MeshBasicMaterial({ color: 0xdbeafe, side: THREE.DoubleSide }));
        coolPanel.position.set(-8, 3, -5); coolPanel.lookAt(0, 0, 0); envScene.add(coolPanel);
        const rt = pmrem.fromScene(envScene, 0.04);
        pmrem.dispose();
        return rt.texture;
      } catch (_) {
        return null;
      }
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
    // Scale Commercial 480 L bin larger in viewport (7.2 units) than Prototype (5.4 / 470 mm -> 6.55 CAD units) while preserving exact 1200:800:680 ratio
    const MM = (CFG.box_mode === 'commercial' ? 7.2 : 5.4) / CFG.outer_l_mm;
    const BOX_L = CFG.outer_l_mm * MM;
    const BOX_W = CFG.outer_w_mm * MM;
    const BOX_H = CFG.outer_h_mm * MM;
    const SHELL_T = Math.max(0.035, CFG.shell_hdpe_mm * MM);
    const INSUL_W = CFG.wall_insul_mm * MM;
    const IN_L = CFG.inner_l_mm * MM;
    const IN_W = CFG.inner_w_mm * MM;
    const IN_H = CFG.inner_h_mm * MM;
    const WALL_TOT = SHELL_T + INSUL_W;
    const FOOT_H = 0;

    // M-Cycle placement: right short wall (+X) for both Prototype and Commercial
    const IS_SHORT = true;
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
    let crateGroup, shellGroup, insulationGroup, lidGroup, lidInsulMesh, mcycleGroup, floorGroup, produceGroup, scrubberGroup, extBoxGroup, extBottleGroup, extWireGroup, sensorGroup;
    let cadCoreGroup = null, cadFanGroup = null, cadPortsGroup = null, cadPipeGroup = null;
    let cadPetPlenumGroup = null, cadExhaustGroup = null, cadVentsGroup = null, cadPumpGroup = null;
    let pumpRotorGroup = null, pumpLedMesh = null, fanRotors = [];
    let platesArray = [], particleSystem, particleData = [];
    const PARTICLE_COUNT = 460;
    const pickables = [];
    let showShell = true, showInsulation = true, showProduce = true, showAirflow = !isFarmerCompact, xrayMode = false;
    let exploded = CFG.exploded_default;
    let targetExplode = exploded ? 1.0 : 0.0;
    let currentExplode = targetExplode;
    let camAnim = null;
    let hoveredMesh = null, selectedMesh = null;

    function tag(obj, info, overwrite) {
      obj.traverse(o => {
        if (o.isMesh) {
          if (overwrite || !o.userData.info) {
            o.userData.info = info;
          }
          if (pickables.indexOf(o) === -1) pickables.push(o);
        }
      });
    }
    function isShown(o) {
      let cur = o;
      while (cur) {
        if (!cur.visible) return false;
        if (!cur.parent) return cur === scene;
        cur = cur.parent;
      }
      return false;
    }

    function init3D() {
      const container = document.getElementById('canvasContainer');
      const w = container.clientWidth || window.innerWidth || 400, h = container.clientHeight || window.innerHeight || 280;
      const isMobile = /Mobi|Android|iPhone|iPad|iPod/i.test(navigator.userAgent || '') || (window.matchMedia && window.matchMedia('(pointer: coarse)').matches && Math.min(window.screen.width || 9999, window.screen.height || 9999) <= 768);
      scene = new THREE.Scene();
      camera = new THREE.PerspectiveCamera(38, w / Math.max(1, h), 0.1, 100);
      renderer = new THREE.WebGLRenderer({ antialias: !isMobile, alpha: true, powerPreference: isMobile ? 'default' : 'high-performance' });
      renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, isMobile ? 1.5 : 2));
      renderer.setSize(w, h);
      renderer.shadowMap.enabled = !isMobile; renderer.shadowMap.type = THREE.PCFSoftShadowMap;
      renderer.toneMapping = THREE.ACESFilmicToneMapping; renderer.toneMappingExposure = 1.05;
      renderer.domElement.addEventListener('webglcontextlost', e => { e.preventDefault(); }, false);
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

      // Skip PMREMGenerator on mobile GPUs (prevents iOS/Android WebGL shader/float-texture blank canvas)
      if (!isMobile && renderer.capabilities && renderer.capabilities.isWebGL2) {
        const envTex = buildStudioEnvMap(renderer);
        if (envTex) scene.environment = envTex;
      }

      scene.add(new THREE.HemisphereLight(0xffffff, 0xe2e8f0, isMobile ? 1.08 : 0.85));
      const key = new THREE.DirectionalLight(0xfffdf8, isMobile ? 1.15 : 1.05);
      key.position.set(8, 14, 9);
      if (!isMobile) {
        key.castShadow = true; key.shadow.mapSize.set(512, 512);
        Object.assign(key.shadow.camera, { near: 2, far: 30, left: -7, right: 7, top: 7, bottom: -7 }); key.shadow.bias = -0.001;
      }
      scene.add(key);
      const rim = new THREE.DirectionalLight(0xdbeafe, 0.55); rim.position.set(-8, 6, -6); scene.add(rim);
      const fill = new THREE.DirectionalLight(0xfef3c7, 0.36); fill.position.set(-5, 4, 8); scene.add(fill);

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
      const activePointers = new Set();
      let wasMultiTouch = false;
      renderer.domElement.addEventListener('pointerdown', e => {
        activePointers.add(e.pointerId);
        if (activePointers.size > 1) {
          wasMultiTouch = true;
        } else {
          wasMultiTouch = false;
          downX = e.clientX; downY = e.clientY;
        }
      });
      renderer.domElement.addEventListener('pointercancel', e => {
        activePointers.delete(e.pointerId);
      });
      function setHighlight(mesh, hex, intensity) {
        if (!mesh || !mesh.material || !mesh.material.emissive) return;
        if (mesh.userData._origEmissive === undefined) {
          mesh.userData._origEmissive = mesh.material.emissive.getHex();
          mesh.userData._origEmissiveInt = mesh.material.emissiveIntensity || 0;
        }
        if (hex === null) {
          mesh.material.emissive.setHex(mesh.userData._origEmissive);
          mesh.material.emissiveIntensity = mesh.userData._origEmissiveInt;
        } else {
          mesh.material.emissive.setHex(hex);
          mesh.material.emissiveIntensity = intensity;
        }
      }
      renderer.domElement.addEventListener('pointermove', e => {
        if (isFarmerCompact || activePointers.size > 0) return;
        const rect = renderer.domElement.getBoundingClientRect();
        mouse.x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
        mouse.y = -((e.clientY - rect.top) / rect.height) * 2 + 1;
        raycaster.setFromCamera(mouse, camera);
        const hits = raycaster.intersectObjects(pickables.filter(isShown), false);
        const solidHit = hits.find(h => h.object && h.object.userData && h.object.userData.info && (!h.object.material || !h.object.material.transparent || h.object.material.opacity >= 0.55));
        const target = (solidHit || hits.find(h => h.object && h.object.userData && h.object.userData.info) || {}).object || null;
        if (hoveredMesh && hoveredMesh !== target && hoveredMesh !== selectedMesh) setHighlight(hoveredMesh, null, 0);
        hoveredMesh = target;
        if (hoveredMesh && hoveredMesh !== selectedMesh) setHighlight(hoveredMesh, 0x38bdf8, 0.28);
        renderer.domElement.style.cursor = hoveredMesh ? 'pointer' : 'grab';
      });
      renderer.domElement.addEventListener('pointerup', e => {
        activePointers.delete(e.pointerId);
        if (wasMultiTouch) {
          if (activePointers.size === 0) wasMultiTouch = false;
          return;
        }
        if (isFarmerCompact) return;
        const tol = e.pointerType === 'touch' ? 14 : 6;
        if (Math.hypot(e.clientX - downX, e.clientY - downY) > tol) return;
        const rect = renderer.domElement.getBoundingClientRect();
        mouse.x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
        mouse.y = -((e.clientY - rect.top) / rect.height) * 2 + 1;
        raycaster.setFromCamera(mouse, camera);
        const hits = raycaster.intersectObjects(pickables.filter(isShown), false);
        if (selectedMesh) { setHighlight(selectedMesh, null, 0); selectedMesh = null; }
        if (hits.length) {
          const solidHit = hits.find(h =>
            h.object && h.object.userData && h.object.userData.info &&
            (!h.object.material || !h.object.material.transparent || h.object.material.opacity >= 0.55)
          );
          const chosen = solidHit || hits.find(h => h.object && h.object.userData && h.object.userData.info);
          if (chosen) {
            selectedMesh = chosen.object;
            setHighlight(selectedMesh, 0x22d3ee, 0.42);
            showCallout(chosen.object.userData.info);
          } else hideCallout();
        } else {
          hideCallout();
        }
      });
      document.getElementById('calloutX').addEventListener('click', hideCallout);

      const syncContainerSize = () => {
        const cw = container.clientWidth, ch = container.clientHeight;
        if (!cw || !ch) return;
        camera.aspect = cw / ch; camera.updateProjectionMatrix();
        renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, isMobile ? 1.5 : 2));
        renderer.setSize(cw, ch);
        const ab = document.querySelector('.cam-btn.active'); if (ab) moveCamPill(ab);
      };
      window.addEventListener('resize', syncContainerSize);
      if (typeof ResizeObserver !== 'undefined') {
        new ResizeObserver(syncContainerSize).observe(container);
      }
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
      const trimMat = new THREE.MeshStandardMaterial({ color: CFG.box_mode === 'commercial' ? 0x0f766e : 0x1f7a4d, roughness: 0.38, metalness: 0.12 });
      const baffleMat = new THREE.MeshStandardMaterial({ color: 0x94a3b8, roughness: 0.45, transparent: true, opacity: 0.46 });
      const alMat = new THREE.MeshStandardMaterial({ color: 0xe2e8f0, roughness: 0.22, metalness: 0.82, side: THREE.DoubleSide });
      const padMat = new THREE.MeshStandardMaterial({ color: 0x0f766e, roughness: 0.90, side: THREE.DoubleSide });
      const fanMat = new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.42, metalness: 0.30 });
      const hoodMat = new THREE.MeshStandardMaterial({ color: 0xe0f2fe, roughness: 0.30, transparent: true, opacity: 0.55, side: THREE.DoubleSide });

      // ---------------- 1. OUTER SHELL (Prototype-matched frosted translucent PP) ----------------
      shellGroup = new THREE.Group(); crateGroup.add(shellGroup);

      const ppShellMat = new THREE.MeshPhysicalMaterial({
        color: 0xf4f8fb, roughness: 0.36, metalness: 0.02, clearcoat: 0.35, clearcoatRoughness: 0.24,
        transparent: true, opacity: 0.36, depthWrite: false, side: THREE.DoubleSide
      });
      const base = new THREE.Mesh(new THREE.BoxGeometry(BOX_L, SHELL_T, BOX_W), ppShellMat);
      base.position.set(0, FOOT_H + SHELL_T / 2, 0); base.receiveShadow = true; shellGroup.add(base);
      const backW = new THREE.Mesh(new THREE.BoxGeometry(BOX_L, BOX_H, SHELL_T), ppShellMat);
      backW.position.set(0, FOOT_H + BOX_H / 2, -BOX_W / 2 + SHELL_T / 2); shellGroup.add(backW);
      const frontW = new THREE.Mesh(new THREE.BoxGeometry(BOX_L, BOX_H, SHELL_T), ppShellMat);
      frontW.position.set(0, FOOT_H + BOX_H / 2, BOX_W / 2 - SHELL_T / 2); shellGroup.add(frontW);
      const leftW = new THREE.Mesh(new THREE.BoxGeometry(SHELL_T, BOX_H, BOX_W), ppShellMat);
      leftW.position.set(-BOX_L / 2 + SHELL_T / 2, FOOT_H + BOX_H / 2, 0); shellGroup.add(leftW);
      const rightW = new THREE.Mesh(new THREE.BoxGeometry(SHELL_T, BOX_H, BOX_W), ppShellMat);
      rightW.position.set(BOX_L / 2 - SHELL_T / 2, FOOT_H + BOX_H / 2, 0); shellGroup.add(rightW);
      const initShellEdges = new THREE.LineSegments(
        new THREE.EdgesGeometry(new THREE.BoxGeometry(BOX_L, BOX_H, BOX_W)),
        new THREE.LineBasicMaterial({ color: 0x94a3b8, transparent: true, opacity: 0.38 })
      );
      initShellEdges.position.set(0, FOOT_H + BOX_H / 2, 0);
      shellGroup.add(initShellEdges);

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
        // Outer: 5 mm Al-foil-faced XPE foam insulation (very light reflective silver)
        const xpeG = buildInsulationLayerBox(insulationGroup, BOX_L - 2 * SHELL_T, BOX_W - 2 * SHELL_T, yStartIns, hAvailIns, tXpe, 0xf1f5f9, 0.10, {
          title: 'Al-Foil-Faced XPE Foam Insulation (5 mm)',
          desc: 'Reflective aluminum-foil-faced cross-linked polyethylene foam layer blocking radiant heat gain.',
          live: 'Wall U = ' + CFG.u_side.toFixed(2) + ' W/m²K'
        });
        xpeG.traverse(o => { if (o.isMesh && o.material) { o.material.metalness = 0.72; o.material.roughness = 0.22; } });
        // Middle: 25 mm Coconut coir fibrous insulation (very soft light sand-tan)
        const coirG = buildInsulationLayerBox(insulationGroup, BOX_L - 2 * (SHELL_T + tXpe), BOX_W - 2 * (SHELL_T + tXpe), yStartIns + tXpe, hAvailIns - tXpe, tCoir, 0xf5e6cc, 0.10, {
          title: 'Coconut Coir Fiber Insulation (25 mm)',
          desc: 'Bio-based fibrous coconut coir core providing low-cost conductive thermal resistance.',
          live: 'Heat gain: ' + CFG.q_cond.toFixed(1) + ' W'
        });
        coirG.traverse(o => { if (o.isMesh && o.material) { o.material.metalness = 0.0; o.material.roughness = 0.90; } });
        // Inner: 3 mm PP corrugated board liner (very light pale slate)
        const coroG = buildInsulationLayerBox(insulationGroup, BOX_L - 2 * (SHELL_T + tXpe + tCoir), BOX_W - 2 * (SHELL_T + tXpe + tCoir), yStartIns + tXpe + tCoir, hAvailIns - tXpe - tCoir, tCoro, 0xcbd5e1, 0.08, insulInfo);
        coroG.traverse(o => { if (o.isMesh && o.material) { o.material.metalness = 0.02; o.material.roughness = 0.76; } });
      } else {
        // Commercial single-slab insulation (soft light pastel tint)
        const slabColor = CFG.wall_insul_k <= 0.025 ? 0xfef3c7 : (CFG.wall_insul_k <= 0.030 ? 0xe0f2fe : 0xf5e6cc);
        buildInsulationLayerBox(insulationGroup, BOX_L - 2 * SHELL_T, BOX_W - 2 * SHELL_T, yStartIns, hAvailIns, INSUL_W, slabColor, 0.10, insulInfo);
      }

      // ---------------- 3. FROSTED PP LID + MONOCRYSTALLINE SOLAR PANELS + HANDLES + FRONT HARDWARE ----------------
      lidGroup = new THREE.Group(); lidGroup.position.set(0, FOOT_H + BOX_H + 0.06, 0); shellGroup.add(lidGroup);
      const lidT = Math.max(0.08, CFG.lid_hdpe_mm * MM * 1.5);
      const isProtoMode = CFG.box_mode === 'prototype';
      // Translucent frosted PP box lid (MeshPhysicalMaterial)
      const lidSlab = new THREE.Mesh(
        new THREE.BoxGeometry(BOX_L + 0.10, lidT, BOX_W + 0.10),
        new THREE.MeshPhysicalMaterial({ color: 0xf4f8fb, roughness: 0.36, metalness: 0.02, clearcoat: 0.35, clearcoatRoughness: 0.25, transparent: true, opacity: 0.44, depthWrite: false })
      );
      lidSlab.castShadow = true; lidGroup.add(lidSlab);
      lidGroup.add(new THREE.LineSegments(
        new THREE.EdgesGeometry(new THREE.BoxGeometry(BOX_L + 0.10, lidT, BOX_W + 0.10)),
        new THREE.LineBasicMaterial({ color: 0x94a3b8, transparent: true, opacity: 0.45 })
      ));
      tag(lidSlab, {
        title: 'PP Box Lid (Translucent Frosted Polypropylene)',
        desc: 'Molded translucent PP top lid with underside thermal liner and dual monocrystalline solar panels.',
        live: 'Lid U = ' + CFG.u_lid.toFixed(2) + ' W/m²K'
      });

      // Molded frosted PP box handles on ±X short walls (for both Prototype & Commercial)
      const handleMat = new THREE.MeshPhysicalMaterial({ color: 0xeef4f8, roughness: 0.40, metalness: 0.02, clearcoat: 0.3, transparent: true, opacity: 0.56 });
      [-1, 1].forEach(sx => {
        const hMesh = new THREE.Mesh(new THREE.BoxGeometry(0.14, 0.22, BOX_W * 0.36), handleMat);
        hMesh.position.set(sx * (BOX_L / 2 + 0.07), FOOT_H + BOX_H - 0.28, 0);
        shellGroup.add(hMesh);
        tag(hMesh, { title: 'PP Box Handles', desc: 'Ergonomic molded polypropylene carry handles integrated on both side walls.', live: CFG.box_label });
      });

      // Lid underside Al-foil XPE insulation
      const lidInsT = Math.max(0.025, CFG.lid_insul_mm * MM);
      lidInsulMesh = new THREE.Mesh(
        new THREE.BoxGeometry(IN_L, lidInsT, IN_W),
        new THREE.MeshStandardMaterial({ color: 0xe2e8f0, roughness: 0.22, metalness: 0.82, transparent: true, opacity: 0.24, depthWrite: false })
      );
      lidInsulMesh.position.set(0, -(lidT / 2 + lidInsT / 2), 0);
      lidGroup.add(lidInsulMesh);
      tag(lidInsulMesh, {
        title: 'Al-Foil-Faced XPE Lid Insulation (' + CFG.lid_insul_mm.toFixed(0) + ' mm)',
        desc: isProtoMode
          ? 'PP lid with ' + CFG.lid_insul_mm.toFixed(0) + ' mm Al-foil-faced XPE foam insulation on underside.'
          : 'Insulated wholesale bin lid (' + CFG.lid_insul_mm.toFixed(0) + ' mm).',
        live: 'Lid U = ' + CFG.u_lid.toFixed(2) + ' W/m²K'
      });

      // --- 3A. DUAL MONOCRYSTALLINE SOLAR PANELS ON TOP OF LID (Prototype & Commercial) ---
      const solarGroup = new THREE.Group(); lidGroup.add(solarGroup);
      const panelW = BOX_L * 0.42;
      const panelD = BOX_W * 0.72;
      const solarFrameMat = new THREE.MeshStandardMaterial({ color: 0x334155, metalness: 0.65, roughness: 0.28 });
      const solarCellMat = new THREE.MeshPhysicalMaterial({ map: makeSolarTexture(), color: 0x0f2547, metalness: 0.35, roughness: 0.14, clearcoat: 0.92, clearcoatRoughness: 0.10 });
      [-BOX_L * 0.235, BOX_L * 0.235].forEach(px => {
        const pFrame = new THREE.Mesh(new THREE.BoxGeometry(panelW, 0.042, panelD), solarFrameMat);
        pFrame.position.set(px, lidT / 2 + 0.024, 0);
        pFrame.castShadow = true;
        const pCells = new THREE.Mesh(new THREE.BoxGeometry(panelW - 0.08, 0.016, panelD - 0.08), solarCellMat);
        pCells.position.set(px, lidT / 2 + 0.050, 0);
        solarGroup.add(pFrame, pCells);
      });
      tag(solarGroup, {
        title: 'Monocrystalline Solar Panels (×2)',
        desc: 'Deep blue-black monocrystalline silicon photovoltaic panels with tempered glass clearcoat mounted flush on the PP lid.',
        live: 'Fan draw: ' + CFG.fan_watts.toFixed(1) + ' W (' + CFG.n_fans + ' fan' + (CFG.n_fans > 1 ? 's' : '') + ')'
      });

      // --- 3B. CONTROL (PURPLE): FRONT-LEFT SEALED ELECTRONICS BAY ---
      // Layout inside bay: Top-Left = Power/Control PCB, Top-Right = TFT Display Screen, Middle = ESP32, Bottom = 6 Vertical 18650 Batteries
      extBoxGroup = new THREE.Group();
      const ebDepth = isProtoMode ? 0.36 : 0.46;
      const ebHeight = BOX_H * 0.72;
      const ebWidth = BOX_L * 0.29;
      const ebBaseX = -BOX_L * 0.29;
      const ebBaseY = FOOT_H + BOX_H * 0.47;
      const ebBaseZ = BOX_W / 2 + ebDepth / 2 + 0.02;
      extBoxGroup.position.set(ebBaseX, ebBaseY, ebBaseZ);
      extBoxGroup.userData = { baseX: ebBaseX, baseZ: ebBaseZ };
      crateGroup.add(extBoxGroup);

      const encBodyMat = new THREE.MeshStandardMaterial({ color: 0x6d28d9, roughness: 0.36, metalness: 0.14 });
      const encTrimMat = new THREE.MeshStandardMaterial({ color: 0xc4b5fd, roughness: 0.30, metalness: 0.40 });
      const encCoverMat = new THREE.MeshPhysicalMaterial({ color: 0x8b5cf6, transparent: true, opacity: 0.24, roughness: 0.14, clearcoat: 0.65, depthWrite: false });
      const wallT = 0.045;
      // Open-front hollow enclosure box (back + 4 frame walls + clear purple inspection cover so internal boards & 6 batteries show clearly!)
      const ebBack = new THREE.Mesh(new THREE.BoxGeometry(ebWidth, ebHeight, wallT), encBodyMat);
      ebBack.position.set(0, 0, -ebDepth / 2 + wallT / 2); ebBack.castShadow = true;
      const ebTop = new THREE.Mesh(new THREE.BoxGeometry(ebWidth, wallT, ebDepth), encBodyMat);
      ebTop.position.set(0, ebHeight / 2 - wallT / 2, 0);
      const ebBot = new THREE.Mesh(new THREE.BoxGeometry(ebWidth, wallT, ebDepth), encBodyMat);
      ebBot.position.set(0, -ebHeight / 2 + wallT / 2, 0);
      const ebLeft = new THREE.Mesh(new THREE.BoxGeometry(wallT, ebHeight, ebDepth), encBodyMat);
      ebLeft.position.set(-ebWidth / 2 + wallT / 2, 0, 0);
      const ebRight = new THREE.Mesh(new THREE.BoxGeometry(wallT, ebHeight, ebDepth), encBodyMat);
      ebRight.position.set(ebWidth / 2 - wallT / 2, 0, 0);
      const ebCover = new THREE.Mesh(new THREE.BoxGeometry(ebWidth - 0.06, ebHeight - 0.06, 0.022), encCoverMat);
      ebCover.position.set(0, 0, ebDepth / 2 - 0.011);
      extBoxGroup.add(ebBack, ebTop, ebBot, ebLeft, ebRight, ebCover);
      [[-1, -1], [-1, 1], [1, -1], [1, 1]].forEach(([sx, sy]) => {
        const scr = new THREE.Mesh(new THREE.CylinderGeometry(0.022, 0.022, 0.035, 10), encTrimMat);
        scr.rotation.x = Math.PI / 2;
        scr.position.set(sx * (ebWidth / 2 - 0.07), sy * (ebHeight / 2 - 0.07), ebDepth / 2 - 0.004);
        extBoxGroup.add(scr);
      });

      const innerZ = -ebDepth / 2 + wallT + 0.04;
      // 1) TOP-LEFT: ESP32 Microcontroller Module (with metallic RF shield + antenna + USB + status LEDs)
      const espGroup = new THREE.Group();
      const espW = ebWidth * 0.42, espH = ebHeight * 0.26;
      espGroup.position.set(-ebWidth * 0.23, ebHeight * 0.30, innerZ + 0.04);
      const espPcb = new THREE.Mesh(new THREE.BoxGeometry(espW, espH, 0.045), new THREE.MeshStandardMaterial({ color: 0x111827, roughness: 0.38, metalness: 0.15 }));
      const espRfCap = new THREE.Mesh(new THREE.BoxGeometry(espW * 0.42, espH * 0.64, 0.05), new THREE.MeshStandardMaterial({ color: 0xd1d5db, metalness: 0.88, roughness: 0.18 }));
      espRfCap.position.set(-espW * 0.16, 0.02, 0.032);
      const espAnt = new THREE.Mesh(new THREE.BoxGeometry(espW * 0.16, espH * 0.60, 0.02), new THREE.MeshStandardMaterial({ color: 0xf59e0b, metalness: 0.72, roughness: 0.25 }));
      espAnt.position.set(-espW * 0.40, 0.02, 0.028);
      const espUsb = new THREE.Mesh(new THREE.BoxGeometry(espW * 0.14, espH * 0.32, 0.055), new THREE.MeshStandardMaterial({ color: 0x94a3b8, metalness: 0.85, roughness: 0.22 }));
      espUsb.position.set(espW * 0.40, 0.02, 0.032);
      espGroup.add(espPcb, espRfCap, espAnt, espUsb);
      const isAlert = (CFG.grade === 'C' || CFG.grade === 'D' || CFG.gas_now >= 250);
      [{ dx: 0.06, on: CFG.grade === 'A', col: 0x10b981 }, { dx: 0.18, on: (CFG.grade === 'B' || CFG.grade === 'C'), col: 0xf59e0b }, { dx: 0.30, on: isAlert, col: 0xef4444 }].forEach(s => {
        const led = new THREE.Mesh(new THREE.SphereGeometry(0.024, 10, 8), new THREE.MeshStandardMaterial({ color: s.on ? s.col : 0x475569, emissive: s.on ? s.col : 0x000000, emissiveIntensity: s.on ? 1.4 : 0.0, roughness: 0.22 }));
        led.position.set(espW * s.dx, -espH * 0.24, 0.04);
        espGroup.add(led);
      });
      extBoxGroup.add(espGroup);
      tag(espGroup, {
        title: 'ESP32 Edge Controller (Control · Top-Left)',
        desc: 'Wi-Fi / BLE microcontroller running on-device spoilage grade inference, PWM fan control, and ML auto-drip pump scheduling.',
        live: 'Grade ' + CFG.grade + ' · ' + CFG.pred_rem.toFixed(1) + ' h shelf-life left'
      });

      // 2) TOP-RIGHT: TFT Display Screen (mounted prominently on front-right top)
      const tftGroup = new THREE.Group();
      const tftW = ebWidth * 0.42, tftH = ebHeight * 0.28;
      tftGroup.position.set(ebWidth * 0.22, ebHeight * 0.30, ebDepth / 2 - 0.015);
      const lcdBezel = new THREE.Mesh(new THREE.BoxGeometry(tftW, tftH, 0.055), new THREE.MeshStandardMaterial({ color: 0x1e1b4b, roughness: 0.28, metalness: 0.25 }));
      const lcdScreen = new THREE.Mesh(new THREE.PlaneGeometry(tftW * 0.86, tftH * 0.82), new THREE.MeshBasicMaterial({ map: makeLcdTexture() }));
      lcdScreen.position.z = 0.030;
      tftGroup.add(lcdBezel, lcdScreen);
      extBoxGroup.add(tftGroup);
      tag(tftGroup, {
        title: 'TFT Display Screen (Control · Top-Right)',
        desc: 'Color TFT status display mounted at top-right of the sealed bay showing real-time chamber temperature, RH, ethylene ppm, and grade.',
        live: CFG.temp_now.toFixed(1) + ' °C · ' + CFG.rh_now.toFixed(0) + '% RH · Grade ' + CFG.grade
      });

      // 3) MIDDLE: Power / Distribution PCB Board (电板)
      const pcbGroup = new THREE.Group();
      const pcbW = ebWidth * 0.72, pcbH = ebHeight * 0.23;
      pcbGroup.position.set(0, 0.02, innerZ + 0.03);
      const pcbBoard = new THREE.Mesh(new THREE.BoxGeometry(pcbW, pcbH, 0.04), new THREE.MeshStandardMaterial({ color: 0x15803d, roughness: 0.42, metalness: 0.15 }));
      const pcbInductor = new THREE.Mesh(new THREE.BoxGeometry(pcbW * 0.20, pcbH * 0.38, 0.06), new THREE.MeshStandardMaterial({ color: 0x334155, roughness: 0.45, metalness: 0.35 }));
      pcbInductor.position.set(-pcbW * 0.28, pcbH * 0.10, 0.035);
      const pcbCap = new THREE.Mesh(new THREE.CylinderGeometry(0.048, 0.048, 0.08, 12), new THREE.MeshStandardMaterial({ color: 0xf59e0b, roughness: 0.28, metalness: 0.55 }));
      pcbCap.rotation.x = Math.PI / 2;
      pcbCap.position.set(0.02, pcbH * 0.12, 0.04);
      const pcbCap2 = pcbCap.clone();
      pcbCap2.position.set(pcbW * 0.24, pcbH * 0.12, 0.04);
      const pcbTerm = new THREE.Mesh(new THREE.BoxGeometry(pcbW * 0.76, pcbH * 0.22, 0.055), new THREE.MeshStandardMaterial({ color: 0x0284c7, roughness: 0.4 }));
      pcbTerm.position.set(0, -pcbH * 0.28, 0.035);
      pcbGroup.add(pcbBoard, pcbInductor, pcbCap, pcbCap2, pcbTerm);
      extBoxGroup.add(pcbGroup);
      tag(pcbGroup, {
        title: 'Power & MPPT Distribution Board (Control · Center)',
        desc: 'Solar charge controller & 5V/12V DC-DC buck/boost power carrier PCB feeding the ESP32, intake fan(s), and peristaltic pump.',
        live: 'Fan load: ' + CFG.fan_watts.toFixed(1) + ' W · Solar MPPT active'
      });

      // 4) BOTTOM: 6 Vertical 18650 Lithium Batteries (6个竖着放的 battery)
      const batGroup = new THREE.Group();
      const batRackW = ebWidth * 0.86;
      const batH = ebHeight * 0.32;
      const batR = Math.min((batRackW / 6) * 0.42, (ebDepth - 0.12) * 0.38);
      batGroup.position.set(0, -ebHeight * 0.30, innerZ + batR + 0.01);
      const batTray = new THREE.Mesh(new THREE.BoxGeometry(batRackW + 0.06, 0.05, batR * 2.3), new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.55 }));
      batTray.position.y = -batH / 2 - 0.025;
      const batTopBar = new THREE.Mesh(new THREE.BoxGeometry(batRackW + 0.04, 0.035, batR * 1.4), new THREE.MeshStandardMaterial({ color: 0xd1d5db, metalness: 0.82, roughness: 0.24 }));
      batTopBar.position.y = batH / 2 + 0.025;
      batGroup.add(batTray, batTopBar);
      const cellMat = new THREE.MeshStandardMaterial({ color: 0x2563eb, roughness: 0.32, metalness: 0.22 });
      const capMat = new THREE.MeshStandardMaterial({ color: 0xe2e8f0, metalness: 0.90, roughness: 0.18 });
      for (let b = 0; b < 6; b++) {
        const bx = -batRackW / 2 + (b + 0.5) * (batRackW / 6);
        const cell = new THREE.Mesh(new THREE.CylinderGeometry(batR, batR, batH, 14), cellMat);
        cell.position.set(bx, 0, 0);
        const posCap = new THREE.Mesh(new THREE.CylinderGeometry(batR * 0.48, batR * 0.48, 0.025, 10), capMat);
        posCap.position.set(bx, batH / 2 + 0.008, 0);
        batGroup.add(cell, posCap);
      }
      extBoxGroup.add(batGroup);
      tag(batGroup, {
        title: '6 × 18650 Lithium Battery Pack (Power · Bottom)',
        desc: 'Six vertical 18650 Li-ion cells wired in parallel/series pack providing overnight off-grid backup when solar irradiance drops.',
        live: 'Off-grid buffer · Fan draw ' + CFG.fan_watts.toFixed(1) + ' W'
      });

      // Tag only the outer enclosure shell (won't overwrite PCB / TFT / ESP32 / Batteries!)
      tag(extBoxGroup, {
        title: 'Sealed Electronics Bay (Control · Purple)',
        desc: 'Front-left IP65 sealed enclosure containing Power PCB (top-left), TFT Display (top-right), ESP32 (center), and 6×18650 vertical battery pack (bottom).',
        live: 'Grade ' + CFG.grade + ' · ' + CFG.pred_rem.toFixed(1) + ' h remaining'
      });

      // --- 3C. FLUIDICS: FRONT-CENTER PET WATER RESERVOIR + FEED TUBE (Matched to PDF Front View) ---
      extBottleGroup = new THREE.Group();
      const botR = isProtoMode ? 0.42 : 0.56;
      const botH = BOX_H * 0.92;
      const botBaseX = isProtoMode ? 0.04 : 0.08;
      const botBaseY = FOOT_H + botH / 2 + 0.02;
      const botBaseZ = BOX_W / 2 + botR + 0.06;
      extBottleGroup.position.set(botBaseX, botBaseY, botBaseZ);
      extBottleGroup.userData = { baseX: botBaseX, baseZ: botBaseZ };
      crateGroup.add(extBottleGroup);

      const petMat = new THREE.MeshPhysicalMaterial({ color: 0xf0f9ff, roughness: 0.08, metalness: 0.02, clearcoat: 1.0, clearcoatRoughness: 0.06, transparent: true, opacity: 0.28, depthWrite: false });
      const botBody = new THREE.Mesh(new THREE.CylinderGeometry(botR, botR, botH * 0.68, 24), petMat);
      botBody.position.y = -botH * 0.15;
      const botShoulder = new THREE.Mesh(new THREE.CylinderGeometry(botR * 0.26, botR, botH * 0.24, 24), petMat);
      botShoulder.position.y = botH * 0.31;
      const botCap = new THREE.Mesh(new THREE.CylinderGeometry(botR * 0.28, botR * 0.28, 0.12, 18), new THREE.MeshStandardMaterial({ color: 0xe2e8f0, roughness: 0.32, metalness: 0.1 }));
      botCap.position.y = botH * 0.46;
      const waterFrac = Math.max(0.12, Math.min(0.95, CFG.water_pct / 100.0));
      const waterFillH = botH * 0.62 * waterFrac;
      const botWater = new THREE.Mesh(
        new THREE.CylinderGeometry(botR * 0.91, botR * 0.91, waterFillH, 22),
        new THREE.MeshPhysicalMaterial({ color: 0x38bdf8, roughness: 0.10, clearcoat: 0.8, transparent: true, opacity: 0.55 })
      );
      botWater.position.y = -botH * 0.48 + waterFillH / 2;
      extBottleGroup.add(botBody, botShoulder, botCap, botWater);

      // LDPE suction tube rising out of PET bottle cap over to Peristaltic pump (exact PDF geometry!)
      const ldpeTubeMat = new THREE.MeshPhysicalMaterial({ color: 0xe2e8f0, roughness: 0.32, metalness: 0.04, transparent: true, opacity: 0.74 });
      const suctionCurve = new THREE.CatmullRomCurve3([
        new THREE.Vector3(0, botH * 0.50, 0),
        new THREE.Vector3(0, botH * 0.62, 0),
        new THREE.Vector3(botR + 0.42, botH * 0.62, -0.06),
        new THREE.Vector3(botR + 0.42, botH * 0.10, -0.14),
      ]);
      extBottleGroup.add(new THREE.Mesh(new THREE.TubeGeometry(suctionCurve, 22, 0.032, 10, false), ldpeTubeMat));

      tag(extBottleGroup, {
        title: 'PET Water Reservoir (' + CFG.reservoir_l.toFixed(1) + ' L)',
        desc: 'High-clarity PET external water reservoir feeding the peristaltic dosing pump and M-Cycle wicking core.',
        live: 'Water level: ' + CFG.water_pct.toFixed(0) + '% · Evap ' + CFG.evap_ml_hr.toFixed(1) + ' mL/h · Runtime ' + (CFG.tank_runtime_hr > 500 ? '>500' : CFG.tank_runtime_hr.toFixed(1)) + ' h'
      });

      // --- 3D. POWER / ALERT (RED): SOLAR POWER HARNESS FROM LID TO SEALED ELECTRONICS BAY ---
      extWireGroup = new THREE.Group();
      crateGroup.add(extWireGroup);
      const lidTopY = FOOT_H + BOX_H + 0.06 + lidT / 2;
      const ebTopY = ebBaseY + ebHeight / 2;
      const powerCurve = new THREE.CatmullRomCurve3([
        new THREE.Vector3(ebBaseX - 0.18, lidTopY + 0.04, BOX_W * 0.25),
        new THREE.Vector3(ebBaseX - 0.18, lidTopY + 0.01, BOX_W / 2 + 0.10),
        new THREE.Vector3(ebBaseX - 0.18, ebTopY + 0.18, ebBaseZ),
        new THREE.Vector3(ebBaseX - 0.18, ebTopY, ebBaseZ),
      ]);
      const powerWire = new THREE.Mesh(new THREE.TubeGeometry(powerCurve, 18, 0.022, 8, false), new THREE.MeshStandardMaterial({ color: 0xef4444, emissive: 0xef4444, emissiveIntensity: isAlert ? 0.65 : 0.18, roughness: 0.38 }));
      extWireGroup.add(powerWire);
      const dataCurve = new THREE.CatmullRomCurve3([
        new THREE.Vector3(ebBaseX + 0.20, FOOT_H + BOX_H - 0.10, BOX_W / 2 + 0.01),
        new THREE.Vector3(ebBaseX + 0.20, FOOT_H + BOX_H - 0.18, BOX_W / 2 + 0.12),
        new THREE.Vector3(ebBaseX + 0.20, ebTopY + 0.14, ebBaseZ),
        new THREE.Vector3(ebBaseX + 0.20, ebTopY, ebBaseZ),
      ]);
      const dataWire = new THREE.Mesh(new THREE.TubeGeometry(dataCurve, 18, 0.018, 8, false), new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.45 }));
      extWireGroup.add(dataWire);
      tag(dataWire, {
        title: 'Sensor Bus Cable (Electronics Bay → AHT20 / MQ-135)',
        desc: 'Shielded I2C & analog signal harness routing chamber sensor readings into the ESP32 controller.',
        live: CFG.temp_now.toFixed(1) + ' °C · ' + CFG.rh_now.toFixed(0) + '% RH · ' + CFG.gas_now.toFixed(0) + ' ppm'
      });

      // Dedicated Fan PWM & Power Cable: Electronics Bay -> Top Air Intake Fan (Right Short Wall)
      const fanTargetX = isProtoMode ? (156 * MM) : (CORE_X_RIGHT - STACK_D / 2);
      const fanTargetY = isProtoMode ? (286 * MM) : (FOOT_H + BOX_H - 0.18);
      const fanTargetZ = isProtoMode ? (1 * MM) : CORE_CENTER_Z;
      const fanWireCurve = new THREE.CatmullRomCurve3([
        new THREE.Vector3(ebBaseX + 0.02, ebTopY, ebBaseZ),
        new THREE.Vector3(ebBaseX + 0.02, FOOT_H + BOX_H + 0.01, BOX_W / 2 + 0.08),
        new THREE.Vector3((ebBaseX + fanTargetX) * 0.5, FOOT_H + BOX_H + 0.02, BOX_W / 2 - 0.06),
        new THREE.Vector3(fanTargetX, fanTargetY + 0.08, BOX_W * 0.28),
        new THREE.Vector3(fanTargetX, fanTargetY, fanTargetZ),
      ]);
      const fanWire = new THREE.Mesh(
        new THREE.TubeGeometry(fanWireCurve, 26, 0.020, 8, false),
        new THREE.MeshStandardMaterial({ color: 0xf97316, roughness: 0.38, metalness: 0.12 })
      );
      extWireGroup.add(fanWire);
      tag(fanWire, {
        title: 'Fan PWM & Power Cable (Electronics Bay → Air Intake Fan)',
        desc: 'Routed PWM control & DC power wire connecting the Sealed Electronics Bay directly to the top M-Cycle air intake fan(s).',
        live: 'Fan draw: ' + CFG.fan_watts.toFixed(1) + ' W · Flow ' + CFG.vtot_ls.toFixed(2) + ' L/s'
      });
      tag(powerWire, {
        title: 'Solar Power Bus & Alert Link (Power / Alert · Red)',
        desc: 'DC power harness linking the lid-mounted monocrystalline solar panels to the Sealed Electronics Bay battery/MPPT bus.',
        live: 'Fan load: ' + CFG.fan_watts.toFixed(1) + ' W · Status: ' + (isAlert ? 'ALERT (Grade ' + CFG.grade + ')' : 'Nominal')
      });

      // For Commercial mode, also mount front-right Actuator Orange Peristaltic Pump + LDPE Microtubes + PET Water Plenum!
      if (!isProtoMode) {
        const cPumpX = botBaseX + botR + 0.42;
        const cPumpY = FOOT_H + BOX_H * 0.50;
        const cPumpZ = BOX_W / 2 + 0.22;
        cadPumpGroup = new THREE.Group();
        cadPumpGroup.position.set(cPumpX, cPumpY, cPumpZ);
        cadPumpGroup.userData = { baseX: cPumpX, baseZ: cPumpZ };
        const cpBody = new THREE.Mesh(new THREE.BoxGeometry(0.32, 0.34, 0.28), new THREE.MeshStandardMaterial({ color: 0xf97316, roughness: 0.35, metalness: 0.18 }));
        cadPumpGroup.add(cpBody);
        pumpRotorGroup = new THREE.Group();
        pumpRotorGroup.position.set(0, 0, 0.16);
        const cpHub = new THREE.Mesh(new THREE.CylinderGeometry(0.08, 0.08, 0.06, 14), new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.4 }));
        cpHub.rotation.x = Math.PI / 2;
        pumpRotorGroup.add(cpHub);
        for (let r = 0; r < 3; r++) {
          const a = (r / 3) * Math.PI * 2;
          const rol = new THREE.Mesh(new THREE.CylinderGeometry(0.03, 0.03, 0.07, 10), new THREE.MeshStandardMaterial({ color: 0xfef3c7, roughness: 0.3 }));
          rol.rotation.x = Math.PI / 2;
          rol.position.set(Math.cos(a) * 0.085, Math.sin(a) * 0.085, 0);
          pumpRotorGroup.add(rol);
        }
        cadPumpGroup.add(pumpRotorGroup);
        crateGroup.add(cadPumpGroup);
        tag(cadPumpGroup, {
          title: 'Peristaltic Dosing Pump (Actuator · Orange)',
          desc: 'Commercial-scale peristaltic metering pump delivering pulsed water from the 12 L PET reservoir into the PET water plenum & LDPE microtubes.',
          live: 'Dosing: ' + CFG.drip_rate_ml_hr.toFixed(1) + ' mL/h · Pulse: ' + CFG.pump_pulse_sec_5min.toFixed(1) + ' s / 5 min'
        });

        // Commercial Front-Right PET Water Plenum + Wide 10-Tube LDPE Microtube Array + Pump-to-Cap Tube
        cadPetPlenumGroup = new THREE.Group();
        const cPlenX = cPumpX + 0.58;
        const cPlenY = FOOT_H + BOX_H * 0.48;
        const cPlenZ = BOX_W / 2 + 0.26;
        cadPetPlenumGroup.position.set(cPlenX, cPlenY, cPlenZ);
        cadPetPlenumGroup.userData = { baseX: cPlenX, baseZ: cPlenZ };
        const cpBottle = new THREE.Mesh(new THREE.CylinderGeometry(0.22, 0.22, 0.66, 18), petMat);
        const cpCap = new THREE.Mesh(new THREE.CylinderGeometry(0.11, 0.11, 0.10, 14), new THREE.MeshStandardMaterial({ color: 0xe2e8f0, roughness: 0.32 }));
        cpCap.position.y = 0.37;
        const cpWat = new THREE.Mesh(new THREE.CylinderGeometry(0.19, 0.19, 0.42, 16), new THREE.MeshPhysicalMaterial({ color: 0x38bdf8, roughness: 0.12, transparent: true, opacity: 0.55 }));
        cpWat.position.y = -0.10;
        cadPetPlenumGroup.add(cpBottle, cpCap, cpWat);
        // Tube connecting Peristaltic Pump -> PET Water Plenum Cap
        const cPumpToCap = new THREE.CatmullRomCurve3([
          new THREE.Vector3(-0.58, 0.18, -0.04),
          new THREE.Vector3(-0.30, 0.54, -0.02),
          new THREE.Vector3(0.0, 0.54, 0.0),
          new THREE.Vector3(0.0, 0.41, 0.0),
        ]);
        cadPetPlenumGroup.add(new THREE.Mesh(new THREE.TubeGeometry(cPumpToCap, 16, 0.026, 8, false), ldpeTubeMat));
        // Existing 2 LDPE microtubes + 3 identical microtubes added to the left (total 5)
        for (let t = 0; t < 5; t++) {
          const tx = -0.35 + t * 0.10;
          const mtCurve = new THREE.CatmullRomCurve3([
            new THREE.Vector3(tx, -0.28, 0.22),
            new THREE.Vector3(tx, 0.72, 0.22),
            new THREE.Vector3(tx, 0.86, 0.08),
            new THREE.Vector3(tx, 0.86, -0.65),
          ]);
          cadPetPlenumGroup.add(new THREE.Mesh(new THREE.TubeGeometry(mtCurve, 14, 0.022, 8, false), ldpeTubeMat));
        }
        crateGroup.add(cadPetPlenumGroup);
        tag(cadPetPlenumGroup, {
          title: 'PET Water Plenum & LDPE Microtubes',
          desc: 'Equalizing PET header chamber (fed from peristaltic pump into its top cap) and translucent LDPE microtubes spanning into the M-Cycle core.',
          live: 'Evap demand: ' + CFG.evap_ml_hr.toFixed(1) + ' mL/h'
        });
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

        // Horizontal top axial fan(s) on right short-side cooling core (Actuator · Orange hubs)
        const fanSize = Math.min(CORE_W * 0.78 / Math.max(1, CFG.n_fans), Math.max(0.42, CFG.fan_width_mm * MM));
        const fanY = coreYTop + MANIFOLD_H + FAN_H / 2 + 0.02;
        for (let f = 0; f < CFG.n_fans; f++) {
          const frac = CFG.n_fans === 1 ? 0.5 : (f + 0.5) / CFG.n_fans;
          const fz = (CORE_CENTER_Z - CORE_W / 2) + frac * CORE_W;
          const fg = new THREE.Group();
          fg.position.set(coreMidX, fanY, fz);
          fg.add(new THREE.Mesh(new THREE.BoxGeometry(Math.min(fanSize, STACK_D + 0.12), FAN_H, fanSize), fanMat));
          const hub = new THREE.Mesh(
            new THREE.CylinderGeometry(fanSize * 0.34, fanSize * 0.34, FAN_H + 0.02, 18),
            new THREE.MeshStandardMaterial({ color: 0xf97316, emissive: 0xf97316, emissiveIntensity: 0.24, roughness: 0.32 })
          );
          fg.add(hub);
          fanRotors.push(hub);
          mcycleGroup.add(fg); tag(fg, fanInfo);
        }

        // 20 mm upper plenum hood pulling outside air from upper RIGHT short-wall cut-out into top of fan
        const upPlenY = fanY + FAN_H / 2 + UPPER_PLENUM_H / 2;
        const upperHood = new THREE.Mesh(new THREE.BoxGeometry(STACK_D + WALL_TOT + 0.08, UPPER_PLENUM_H, CORE_W + 0.06), hoodMat);
        upperHood.position.set(BOX_L / 2 - (STACK_D + WALL_TOT) / 2, upPlenY, CORE_CENTER_Z);
        mcycleGroup.add(upperHood);
        tag(upperHood, { title: 'Upper intake plenum (20 mm · right short wall)', desc: 'Draws ambient air from the top right short-wall cut-out straight down into the top axial fan(s).', live: CFG.show_ambient === false ? 'Internal sensor mode (no external probe)' : ('Intake: ' + CFG.ambient_temp.toFixed(1) + ' °C · ' + CFG.ambient_rh.toFixed(0) + '% RH') });

        // For Commercial mode (matched to Prototype right-side layout): rear Exhaust Air Plenum + Pipe, right-wall Supply Air Inlets, & Stainless Blunt-End Needles
        if (!isProtoMode) {
          // Bottom Product Air Outlet Plenum
          const cProdPlen = new THREE.Mesh(new THREE.BoxGeometry(STACK_D + 0.06, PLENUM_BOT * 0.72, CORE_W + 0.04), new THREE.MeshStandardMaterial({ color: 0x334155, roughness: 0.55, metalness: 0.12 }));
          cProdPlen.position.set(coreMidX, FLOOR_BASE_Y + PLENUM_BOT * 0.36, CORE_CENTER_Z);
          mcycleGroup.add(cProdPlen);

          // Rear Exhaust Air Plenum (hollow rectangular louver frame with 4 slanted plates) & Hollow Exhaust Pipe
          // Prototype proportions, aligned along X & Y directly to the M-Core's rear (-Z) exhaust air slots
          cadExhaustGroup = new THREE.Group();
          const exhFrameMat = new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.54, metalness: 0.15 });
          const exhPipeMat = new THREE.MeshStandardMaterial({ color: 0x475569, roughness: 0.44, metalness: 0.22, side: THREE.DoubleSide });
          const sxC = BOX_L / 570.0;
          const syC = BOX_H / 305.71;
          const szC = BOX_W / 371.91;
          const exhX = coreMidX;
          const exhY = coreYMid + CORE_H * 0.34;
          const exhZ = -179.7 * szC;
          const exhW = 85.0 * sxC;
          const exhH = 36.6 * syC;
          const exhD = 12.6 * szC;
          const sideT = 6.0 * sxC;
          const tbT = 3.5 * syC;
          const innerW = Math.max(0.05, exhW - 2 * sideT);
          const innerH = Math.max(0.05, exhH - 2 * tbT);

          // Hollow rectangular frame (4 perimeter bars — open interior matching Prototype louver ratio)
          const barTop = new THREE.Mesh(new THREE.BoxGeometry(exhW, tbT, exhD), exhFrameMat);
          barTop.position.set(exhX, exhY + (exhH - tbT) / 2, exhZ);
          const barBot = new THREE.Mesh(new THREE.BoxGeometry(exhW, tbT, exhD), exhFrameMat);
          barBot.position.set(exhX, exhY - (exhH - tbT) / 2, exhZ);
          const barL = new THREE.Mesh(new THREE.BoxGeometry(sideT, innerH, exhD), exhFrameMat);
          barL.position.set(exhX - (exhW - sideT) / 2, exhY, exhZ);
          const barR = new THREE.Mesh(new THREE.BoxGeometry(sideT, innerH, exhD), exhFrameMat);
          barR.position.set(exhX + (exhW - sideT) / 2, exhY, exhZ);
          cadExhaustGroup.add(barTop, barBot, barL, barR);

          // 4 slanted horizontal louver plates inside the hollow rectangular opening (45 deg, matching Prototype CAD)
          const slatD = exhD * 0.88;
          const slatT = Math.max(0.012, 1.5 * syC);
          [-9.0, -3.0, 3.0, 9.0].forEach(slatOffMm => {
            const slat = new THREE.Mesh(new THREE.BoxGeometry(innerW, slatT, slatD), exhFrameMat);
            slat.position.set(exhX, exhY + slatOffMm * syC, exhZ);
            slat.rotation.x = Math.PI / 4;
            cadExhaustGroup.add(slat);
          });

          // Hollow cylindrical exhaust pipe (exact Prototype 14:15 inner/outer radius wall-thickness ratio, open bore)
          const pipeROut = 15.0 * ((sxC + syC) / 2);
          const pipeRIn = pipeROut * (14.0 / 15.0);
          const pipeZBack = -192.0 * szC;
          const pipeZFront = -148.0 * szC;
          const pipeLen = pipeZFront - pipeZBack;
          const pipeShape = new THREE.Shape();
          pipeShape.absarc(0, 0, pipeROut, 0, Math.PI * 2, false);
          const pipeHole = new THREE.Path();
          pipeHole.absarc(0, 0, pipeRIn, 0, Math.PI * 2, true);
          pipeShape.holes.push(pipeHole);
          const cExhPipe = new THREE.Mesh(
            new THREE.ExtrudeGeometry(pipeShape, { depth: pipeLen, bevelEnabled: false, curveSegments: 32 }),
            exhPipeMat
          );
          cExhPipe.position.set(exhX, exhY, pipeZBack);
          cadExhaustGroup.add(cExhPipe);
          crateGroup.add(cadExhaustGroup);
          tag(cadExhaustGroup, { title: 'Exhaust Air Plenum & Hollow Rear Exhaust Pipe', desc: 'Hollow louvered rectangular plenum (4 slanted slats) aligned directly with the M-Core rear exhaust slots and hollow exhaust cylinder discharging warm saturated working air out the back wall.', live: 'Working split: ' + CFG.work_split_pct + '%' });

          // Right-wall Supply Air Inlet Louvers (×2) on +X wall
          cadVentsGroup = new THREE.Group();
          const ventMatC = new THREE.MeshStandardMaterial({ color: 0x475569, roughness: 0.50, metalness: 0.18 });
          [-CORE_W * 0.30, CORE_W * 0.30].forEach(vz => {
            const vm = new THREE.Mesh(new THREE.BoxGeometry(0.10, 0.30, 0.52), ventMatC);
            vm.position.set(BOX_L / 2 + 0.02, FOOT_H + BOX_H - 0.32, vz);
            cadVentsGroup.add(vm);
          });
          crateGroup.add(cadVentsGroup);
          tag(cadVentsGroup, { title: 'Supply Air Inlet Louvers (×2)', desc: 'Right-wall louvered ambient air intakes feeding the commercial top axial fan array.', live: 'Ambient intake: ' + CFG.ambient_temp.toFixed(1) + ' °C · ' + CFG.ambient_rh.toFixed(0) + '% RH' });

          // 2 × N_WET Stainless Steel Blunt-End Needles placed vertically between left pair (Fans 1–2) & right pair (Fans 3–4)
          const needleMatC = new THREE.MeshStandardMaterial({ color: 0xe2e8f0, metalness: 0.92, roughness: 0.18 });
          const collarMatC = new THREE.MeshStandardMaterial({ color: 0xdc2626, roughness: 0.42 });
          const nNeedles = Math.max(1, N_WET);
          const needleRowsZ = CFG.n_fans >= 4
            ? [
                (CORE_CENTER_Z - CORE_W / 2) + (1.0 / CFG.n_fans) * CORE_W,
                (CORE_CENTER_Z - CORE_W / 2) + ((CFG.n_fans - 1.0) / CFG.n_fans) * CORE_W,
              ]
            : [-CORE_W * 0.28, CORE_W * 0.28];
          const needlesGroupC = new THREE.Group();
          for (let nd = 0; nd < nNeedles; nd++) {
            const nx = CORE_X_RIGHT - (nd * 2 + 0.5) * stepS;
            needleRowsZ.forEach(nz => {
              const col = new THREE.Mesh(new THREE.CylinderGeometry(0.024, 0.024, 0.07, 10), collarMatC);
              col.position.set(nx, coreYTop + MANIFOLD_H + 0.08, nz);
              const pin = new THREE.Mesh(new THREE.CylinderGeometry(0.009, 0.009, 0.18, 8), needleMatC);
              pin.position.set(nx, coreYTop + MANIFOLD_H - 0.02, nz);
              needlesGroupC.add(col, pin);
            });
          }
          mcycleGroup.add(needlesGroupC);
          tag(needlesGroupC, {
            title: 'Water Delivery Blunt-End Needles (×' + (nNeedles * 2) + ' Stainless Steel)',
            desc: 'Two vertical rows of blunt-end needles positioned directly between Fan 1–2 (left pair) and Fan 3–4 (right pair) over all ' + nNeedles + ' wet channels.',
            live: 'Evap: ' + CFG.evap_ml_hr.toFixed(1) + ' mL/h · ' + (nNeedles * 2) + ' drip ports (2 per wet channel)'
          });
        }

        // Procedural fallback trough/pump/threads (only for Prototype fallback if CAD JSON fails)
        if (isProtoMode) {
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
        }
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
            new THREE.CylinderGeometry(fanSize * 0.34, fanSize * 0.34, FAN_H + 0.02, 18),
            new THREE.MeshStandardMaterial({ color: 0xf97316, emissive: 0xf97316, emissiveIntensity: 0.22, roughness: 0.32 })
          );
          fg.add(hub);
          fanRotors.push(hub);
          mcycleGroup.add(fg); tag(fg, fanInfo);
        }

        // Commercial rear Exhaust air plenum & PVC Exhaust pipe (matched to Prototype PDF!)
        cadExhaustGroup = new THREE.Group();
        const cExhBox = new THREE.Mesh(new THREE.BoxGeometry(0.46, 0.38, 0.18), new THREE.MeshStandardMaterial({ color: 0x334155, roughness: 0.52 }));
        cExhBox.position.set(CORE_CENTER_X, coreYTop - 0.22, -BOX_W / 2 + WALL_TOT - 0.04);
        const cExhPipe = new THREE.Mesh(new THREE.CylinderGeometry(0.11, 0.11, 0.30, 18), new THREE.MeshStandardMaterial({ color: 0x64748b, roughness: 0.42, metalness: 0.25 }));
        cExhPipe.rotation.x = Math.PI / 2;
        cExhPipe.position.set(CORE_CENTER_X, coreYTop - 0.22, -BOX_W / 2 - 0.10);
        cadExhaustGroup.add(cExhBox, cExhPipe);
        mcycleGroup.add(cadExhaustGroup);
        tag(cadExhaustGroup, { title: 'Exhaust Air Plenum & Rear Exhaust Pipe', desc: 'Collects warm humid working air from the wet channels and vents it cleanly out the back wall.', live: 'Working split: ' + CFG.work_split_pct + '%' });

        // Stainless blunt-end needle row along top of Commercial M-Cycle core
        const needleMatC = new THREE.MeshStandardMaterial({ color: 0xe2e8f0, metalness: 0.92, roughness: 0.18 });
        const collarMatC = new THREE.MeshStandardMaterial({ color: 0xdc2626, roughness: 0.42 });
        for (let nd = 0; nd < 10; nd++) {
          const nx = (CORE_CENTER_X - CORE_W * 0.42) + (nd / 9) * (CORE_W * 0.84);
          const col = new THREE.Mesh(new THREE.CylinderGeometry(0.028, 0.028, 0.07, 10), collarMatC);
          col.position.set(nx, coreYTop + MANIFOLD_H + 0.06, CORE_Z_BACK + STACK_D + 0.04);
          const pin = new THREE.Mesh(new THREE.CylinderGeometry(0.010, 0.010, 0.16, 8), needleMatC);
          pin.position.set(nx, coreYTop + MANIFOLD_H - 0.04, CORE_Z_BACK + STACK_D + 0.04);
          mcycleGroup.add(col, pin);
        }

        const upPlenY = fanY + FAN_H / 2 + UPPER_PLENUM_H / 2;
        const upperHood = new THREE.Mesh(new THREE.BoxGeometry(CORE_W + 0.06, UPPER_PLENUM_H, STACK_D + WALL_TOT + 0.08), hoodMat);
        upperHood.position.set(CORE_CENTER_X, upPlenY, -BOX_W / 2 + (STACK_D + WALL_TOT) / 2); mcycleGroup.add(upperHood);
        tag(upperHood, { title: 'Upper intake plenum (20 mm)', desc: 'Channels outside air horizontally from the top back-wall cut-out straight down into the top axial fan(s).', live: 'Intake: ' + CFG.ambient_temp.toFixed(1) + ' °C · ' + CFG.ambient_rh.toFixed(0) + '% RH' });

        const bottleX = Math.min(IN_L / 2 - 0.34, CORE_CENTER_X + CORE_W / 2 + 0.34);
        const bottleH = Math.min(CORE_H * 0.85, IN_H * 0.58);
        const bottleR = Math.min(0.24, STACK_D * 0.55);
        const bottleGroup = new THREE.Group();
        bottleGroup.position.set(bottleX, coreYBot + bottleH / 2, CORE_Z_BACK + STACK_D / 2);
        bottleGroup.add(new THREE.Mesh(new THREE.CylinderGeometry(bottleR, bottleR, bottleH, 18), new THREE.MeshStandardMaterial({ color: 0xe0f2fe, transparent: true, opacity: 0.42, roughness: 0.16 })));
        const waterFillH = bottleH * Math.max(0.08, CFG.water_pct / 100.0);
        const bottleWater = new THREE.Mesh(new THREE.CylinderGeometry(bottleR * 0.88, bottleR * 0.88, waterFillH, 16), new THREE.MeshStandardMaterial({ color: 0x0284c7, transparent: true, opacity: 0.78, roughness: 0.12 }));
        bottleWater.position.y = -bottleH / 2 + waterFillH / 2 + 0.02; bottleGroup.add(bottleWater);
        mcycleGroup.add(bottleGroup);
        tag(bottleGroup, {
          title: CFG.reservoir_l.toFixed(1) + ' L water reservoir',
          desc: 'Feeds the hydrophilic cellulose wicking pads across the M-Cycle stack.',
          live: 'Evap: ' + CFG.evap_ml_hr.toFixed(1) + ' mL/hr · Est. runtime: ' + (CFG.tank_runtime_hr > 500 ? '>500' : CFG.tank_runtime_hr.toFixed(1)) + ' hrs'
        });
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

      const porousMat = new THREE.MeshStandardMaterial({ map: makePorousFloorTexture(), roughness: 0.55 });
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

      // --- SENSOR (CYAN #06B6D4): AHT20 & MQ-135 MOUNTED ON DIVIDER WALL FACING PRODUCE SPACE (per complete box T view.pdf) ---
      sensorGroup = new THREE.Group();
      crateGroup.add(sensorGroup);
      const cyanPcbMat = new THREE.MeshStandardMaterial({ color: 0x06b6d4, emissive: 0x06b6d4, emissiveIntensity: 0.22, roughness: 0.35, metalness: 0.12 });
      const ahtSensor = new THREE.Group();
      const mqSensor = new THREE.Group();
      if (IS_SHORT) {
        ahtSensor.position.set(PART_X - 0.06, UNDERPLATE_Y + IN_H * 0.56, -0.14);
        mqSensor.position.set(PART_X - 0.06, UNDERPLATE_Y + IN_H * 0.56, 0.18);
      } else {
        ahtSensor.position.set(-0.28, UNDERPLATE_Y + IN_H * 0.56, CORE_Z_FRONT + 0.11);
        mqSensor.position.set(0.28, UNDERPLATE_Y + IN_H * 0.56, CORE_Z_FRONT + 0.11);
      }
      ahtSensor.add(new THREE.Mesh(new THREE.BoxGeometry(0.08, 0.20, 0.16), cyanPcbMat));
      const ahtDie = new THREE.Mesh(new THREE.BoxGeometry(0.05, 0.08, 0.08), new THREE.MeshStandardMaterial({ color: 0xf8fafc, roughness: 0.3 }));
      ahtDie.position.set(IS_SHORT ? -0.045 : 0, 0, IS_SHORT ? 0 : 0.045);
      ahtSensor.add(ahtDie);
      sensorGroup.add(ahtSensor);
      tag(ahtSensor, {
        title: 'AHT20 Temperature & Humidity Sensor (Sensor · Cyan)',
        desc: 'Mounted on the interior divider partition facing the produce storage chamber for accurate headspace T/RH sensing away from wet pads.',
        live: CFG.temp_now.toFixed(1) + ' °C · ' + CFG.rh_now.toFixed(0) + '% RH'
      });

      mqSensor.add(new THREE.Mesh(new THREE.BoxGeometry(0.08, 0.22, 0.18), cyanPcbMat));
      const mqCap = new THREE.Mesh(new THREE.CylinderGeometry(0.065, 0.065, 0.11, 16), new THREE.MeshStandardMaterial({ color: 0xd1d5db, metalness: 0.82, roughness: 0.22 }));
      if (IS_SHORT) { mqCap.rotation.z = Math.PI / 2; mqCap.position.set(-0.08, 0, 0); }
      else { mqCap.rotation.x = Math.PI / 2; mqCap.position.set(0, 0, 0.08); }
      mqSensor.add(mqCap);
      sensorGroup.add(mqSensor);
      tag(mqSensor, {
        title: 'MQ-135 Gas Detector Sensor (Sensor · Cyan)',
        desc: 'Mounted beside the AHT20 on the produce-side divider wall to detect volatile ethylene/ripening gases.',
        live: CFG.gas_now.toFixed(0) + ' ppm (Boost ≥ 250 ppm)'
      });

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
      const vpEl = document.getElementById('canvasContainer');
      const vpAspect = vpEl && vpEl.clientHeight > 0 ? (vpEl.clientWidth / vpEl.clientHeight) : 1.5;
      const portraitBoost = vpAspect < 1.0 ? Math.min(1.85, 1.08 / Math.max(0.55, vpAspect)) : 1.0;
      const fmEff = fm * portraitBoost;
      const yOffEff = vpAspect < 1.0 ? 0.0 : yOff;
      const cy = FOOT_H + BOX_H * 0.48;
      const endPos = isFarmerCompact
        ? new THREE.Vector3(-2.0 * fmEff, cy + 2.8 * fmEff, 8.6 * fmEff)
        : new THREE.Vector3(7.1 * fmEff, cy + 3.4 * fmEff + 0.25, 7.2 * fmEff);
      const endLook = new THREE.Vector3(0, cy + yOffEff, 0);
      if (preset === 'front') {
        endPos.set(0.0, cy + 0.45 * fmEff, 9.2 * fmEff);
        endLook.set(0, cy + yOffEff * 0.35, 0);
      } else if (preset === 'mcycle' || preset === 'internal') {
        if (IS_SHORT) {
          endPos.set(5.4 * fmEff, cy + 2.2 * fmEff + (isFarmerCompact ? 0 : 0.2), 4.2 * fmEff);
          endLook.set(PART_X + STACK_D * 0.25, cy + 0.15 + yOffEff * 0.65, 0);
        } else {
          endPos.set(4.6 * fmEff, cy + 1.8 * fmEff + (isFarmerCompact ? 0 : 0.2), -3.8 * fmEff);
          endLook.set(CORE_CENTER_X, cy + 0.2 + yOffEff * 0.65, CORE_Z_BACK + STACK_D / 2);
        }
      } else if (preset === 'bottom') {
        endPos.set(5.4 * fmEff, FLOOR_BASE_Y + 0.9 * fmEff + (isFarmerCompact ? 0 : 0.15), 4.4 * fmEff);
        endLook.set(0, UNDERPLATE_Y + yOffEff * 0.65, 0.2);
      } else if (preset === 'top') {
        endPos.set(0.01, FOOT_H + BOX_H + 6.4 * fmEff, 0.35);
        endLook.set(0, cy + yOffEff * 0.4, isFarmerCompact ? 0 : -0.35);
      }
      if (instant) { camera.position.copy(endPos); controls.target.copy(endLook); controls.update(); }
      else { camAnim = { startPos: camera.position.clone(), endPos, startLook: controls.target.clone(), endLook, p: 0 }; }
      const normPreset = preset === 'internal' ? 'mcycle' : preset;
      document.querySelectorAll('.cam-btn').forEach(b => { const a = b.dataset.cam === normPreset; b.classList.toggle('active', a); if (a) moveCamPill(b); });
    }
    document.querySelectorAll('.cam-btn').forEach(btn => btn.addEventListener('click', () => setCameraPreset(btn.dataset.cam, false)));

    function applyXrayMode(enabled) {
      if (!crateGroup) return;
      crateGroup.traverse(o => {
        if (!o.isMesh || !o.material) return;
        if (o.userData._xraySaved === undefined) {
          o.userData._xraySaved = {
            transparent: o.material.transparent,
            opacity: o.material.opacity,
            wireframe: o.material.wireframe,
            depthWrite: o.material.depthWrite,
          };
        }
        if (enabled) {
          o.material.transparent = true;
          o.material.opacity = Math.min(o.userData._xraySaved.opacity, 0.22);
          o.material.depthWrite = false;
        } else {
          o.material.transparent = o.userData._xraySaved.transparent;
          o.material.opacity = o.userData._xraySaved.opacity;
          o.material.wireframe = o.userData._xraySaved.wireframe;
          o.material.depthWrite = o.userData._xraySaved.depthWrite;
        }
        o.material.needsUpdate = true;
      });
    }

    const btnExplode = document.getElementById('btnExplode');
    if (exploded) btnExplode.classList.add('explode-on');
    btnExplode.addEventListener('click', () => { exploded = !exploded; targetExplode = exploded ? 1.0 : 0.0; btnExplode.classList.toggle('explode-on', exploded); });
    const btnXray = document.getElementById('btnXray');
    if (btnXray) {
      btnXray.addEventListener('click', () => {
        xrayMode = !xrayMode;
        btnXray.classList.toggle('xray-on', xrayMode);
        applyXrayMode(xrayMode);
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
        const baseLidY = (CFG.cad_meshes && CFG.box_mode === 'prototype') ? (305.71 * MM + 0.09) : (FOOT_H + BOX_H + 0.06);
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
        cadPipeGroup.position.z = currentExplode * 0.38;
      }
      if (cadPetPlenumGroup) {
        const baseZ = cadPetPlenumGroup.userData && cadPetPlenumGroup.userData.baseZ ? cadPetPlenumGroup.userData.baseZ : 0;
        cadPetPlenumGroup.position.z = baseZ + currentExplode * 0.72;
      }
      if (cadPumpGroup) {
        const baseZ = cadPumpGroup.userData && cadPumpGroup.userData.baseZ ? cadPumpGroup.userData.baseZ : 0;
        cadPumpGroup.position.z = baseZ + currentExplode * 0.64;
      }
      if (cadExhaustGroup) {
        cadExhaustGroup.position.z = -currentExplode * 0.65;
      }
      if (cadVentsGroup) {
        cadVentsGroup.position.x = currentExplode * 0.55;
      }
      if (fanRotors.length) {
        fanRotors.forEach(r => { r.rotation.y += dt * 4.5; });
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
      if (shellGroup) shellGroup.visible = showShell;
      if (insulationGroup) insulationGroup.visible = showInsulation;
      if (lidInsulMesh) lidInsulMesh.visible = showInsulation && showShell;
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

        // Commercial 480 L Bin: use the exact Prototype CAD frosted PP shell scaled to Commercial outer dimensions (1200 x 800 x 680 mm),
        // while keeping Commercial's own scaled M-Cycle core (right short wall), N fans, blue perforated floor, produce, & external modules!
        if (CFG.box_mode === 'commercial') {
          const gShellComm = await decodeCadGeo(p.shell);
          // Remove the old Prototype back-wall louver cutout triangles from the scaled Commercial shell
          // so only the newly aligned M-Core hollow exhaust plenum & pipe appear on the back wall
          const sPos = gShellComm.attributes.position;
          const sIdx = gShellComm.index;
          if (sPos && sIdx) {
            const keepIdx = [];
            const xLo = 113.0 * MM, xHi = 201.0 * MM, yLo = 248.0 * MM, yHi = 288.0 * MM, zLo = -186.5 * MM, zHi = -172.0 * MM;
            for (let i = 0; i < sIdx.count; i += 3) {
              const i0 = sIdx.getX(i), i1 = sIdx.getX(i + 1), i2 = sIdx.getX(i + 2);
              const cx = (sPos.getX(i0) + sPos.getX(i1) + sPos.getX(i2)) / 3;
              const cy = (sPos.getY(i0) + sPos.getY(i1) + sPos.getY(i2)) / 3;
              const cz = (sPos.getZ(i0) + sPos.getZ(i1) + sPos.getZ(i2)) / 3;
              if (cx > xLo && cx < xHi && cy > yLo && cy < yHi && cz > zLo && cz < zHi) continue;
              keepIdx.push(i0, i1, i2);
            }
            gShellComm.setIndex(keepIdx);
            gShellComm.computeVertexNormals();
          }
          const sx = BOX_L / (570.0 * MM);
          const sy = BOX_H / (305.71 * MM);
          const sz = BOX_W / (371.91 * MM);
          while (shellGroup.children.length) shellGroup.remove(shellGroup.children[0]);
          const commShellMat = new THREE.MeshPhysicalMaterial({
            color: 0xf4f8fb, roughness: 0.36, metalness: 0.02, clearcoat: 0.35, clearcoatRoughness: 0.24,
            transparent: true, opacity: 0.38, side: THREE.DoubleSide, depthWrite: false
          });
          const commShellMesh = new THREE.Mesh(gShellComm, commShellMat);
          commShellMesh.scale.set(sx, sy, sz);
          shellGroup.add(commShellMesh);
          const commEdges = new THREE.LineSegments(
            new THREE.EdgesGeometry(gShellComm, 24),
            new THREE.LineBasicMaterial({ color: 0x94a3b8, transparent: true, opacity: 0.38 })
          );
          commEdges.scale.set(sx, sy, sz);
          shellGroup.add(commEdges);
          tag(commShellMesh, {
            title: 'Commercial 480 L PP Box Body + Divider (1,200 × 800 × 680 mm)',
            desc: 'Scaled translucent frosted polypropylene cooler shell matching Prototype geometry with integrated internal divider (~1/3 M-Cycle bay, ~2/3 produce bay).',
            live: 'Wall U = ' + CFG.u_side.toFixed(2) + ' W/m²K · Conduction ' + CFG.q_cond.toFixed(1) + ' W'
          });
          // Re-attach lid & side handles scaled cleanly to Commercial outer shell
          const commHandleMat = new THREE.MeshPhysicalMaterial({ color: 0xeef4f8, roughness: 0.40, metalness: 0.02, clearcoat: 0.30, transparent: true, opacity: 0.56 });
          [-1, 1].forEach(sideX => {
            const hm = new THREE.Mesh(new THREE.BoxGeometry(0.16, 0.26, BOX_W * 0.34), commHandleMat);
            hm.position.set(sideX * (BOX_L / 2 + 0.08), BOX_H * 0.87, 0);
            shellGroup.add(hm);
            tag(hm, { title: 'PP Box Handles', desc: 'Molded polypropylene carry handles on both side walls.', live: '1,200 mm span' });
          });
          if (lidGroup && lidGroup.parent !== shellGroup) shellGroup.add(lidGroup);
          return;
        }

        const [gShell, gFloor, gCore, gFan, gPorts, gPipe, gPetPlen, gExhPipe, gVents, gPump] = await Promise.all([
          decodeCadGeo(p.shell),
          decodeCadGeo(p.porous_floor),
          decodeCadGeo(p.mcycle_core),
          decodeCadGeo(p.fan_hood),
          decodeCadGeo(p.drip_ports),
          p.ldpe_tubes ? decodeCadGeo(p.ldpe_tubes) : (p.pipe_manifold ? decodeCadGeo(p.pipe_manifold) : Promise.resolve(null)),
          p.pet_plenum ? decodeCadGeo(p.pet_plenum) : Promise.resolve(null),
          p.exhaust_pipe ? decodeCadGeo(p.exhaust_pipe) : Promise.resolve(null),
          p.inlet_vents ? decodeCadGeo(p.inlet_vents) : Promise.resolve(null),
          p.peristaltic_pump ? decodeCadGeo(p.peristaltic_pump) : Promise.resolve(null),
        ]);

        // Clear procedural shell, floor, and M-Cycle plates while preserving lid, insulation, bananas, sensors & front hardware!
        while (shellGroup.children.length) shellGroup.remove(shellGroup.children[0]);
        while (floorGroup.children.length) floorGroup.remove(floorGroup.children[0]);
        while (mcycleGroup.children.length) mcycleGroup.remove(mcycleGroup.children[0]);
        platesArray = [];

        // 1. Translucent Frosted PP Box Body + Partition + Vents (MeshPhysicalMaterial)
        const cadShellMat = new THREE.MeshPhysicalMaterial({
          color: 0xf4f8fb, roughness: 0.36, metalness: 0.02, clearcoat: 0.35, clearcoatRoughness: 0.24,
          transparent: true, opacity: 0.38, side: THREE.DoubleSide, depthWrite: false
        });
        const cadShellMesh = new THREE.Mesh(gShell, cadShellMat);
        shellGroup.add(cadShellMesh);
        shellGroup.add(new THREE.LineSegments(
          new THREE.EdgesGeometry(gShell, 24),
          new THREE.LineBasicMaterial({ color: 0x94a3b8, transparent: true, opacity: 0.38 })
        ));
        tag(cadShellMesh, {
          title: 'PP Box Body + Internal Partition (570 × 372 × 306 mm)',
          desc: 'Translucent frosted polypropylene prototype enclosure with internal multi-zone divider (~1/3 M-Cycle cooling core, ~2/3 produce storage).',
          live: 'Wall U = ' + CFG.u_side.toFixed(2) + ' W/m²K · Conduction ' + CFG.q_cond.toFixed(1) + ' W'
        });

        // Molded frosted PP box handles on ±X walls aligned to exact 570 mm CAD width
        const cadHandleMat = new THREE.MeshPhysicalMaterial({ color: 0xeef4f8, roughness: 0.40, metalness: 0.02, clearcoat: 0.30, transparent: true, opacity: 0.56 });
        [-1, 1].forEach(sx => {
          const hm = new THREE.Mesh(new THREE.BoxGeometry(0.14, 0.22, 1.35), cadHandleMat);
          hm.position.set(sx * (285 * MM + 0.07), 265 * MM, 0);
          shellGroup.add(hm);
          tag(hm, { title: 'PP Box Handles', desc: 'Ergonomic molded polypropylene carry handles on both side walls.', live: '570 mm span' });
        });

        // 2. Perforated HDPE Trays — Engineering Blue (#3B82F6)
        const cadFloorMat = new THREE.MeshStandardMaterial({ color: 0x3b82f6, roughness: 0.44, metalness: 0.08 });
        const cadFloorMesh = new THREE.Mesh(gFloor, cadFloorMat);
        cadFloorMesh.receiveShadow = true;
        floorGroup.add(cadFloorMesh);
        floorGroup.add(new THREE.LineSegments(
          new THREE.EdgesGeometry(gFloor, 35),
          new THREE.LineBasicMaterial({ color: 0x93c5fd, transparent: true, opacity: 0.45 })
        ));
        tag(cadFloorMesh, {
          title: 'Perforated HDPE Trays (Engineering Blue · 399 × 259 × 29 mm)',
          desc: 'Raised perforated high-density polyethylene ventilation tray elevating produce above the cold air plenum.',
          live: 'Product flow: ' + CFG.v_prod_ls.toFixed(2) + ' L/s · Supply ' + CFG.supply_temp.toFixed(1) + ' °C'
        });

        // 3. M-Cycle Cooling Core + Wet Channel Sealing Plate + Product Air Outlet Plenum
        cadCoreGroup = new THREE.Group();
        const cadCoreMat = new THREE.MeshStandardMaterial({ color: 0xdbe4ee, roughness: 0.24, metalness: 0.72 });
        const cadCoreMesh = new THREE.Mesh(gCore, cadCoreMat);
        cadCoreMesh.castShadow = true;
        cadCoreGroup.add(cadCoreMesh);
        cadCoreGroup.add(new THREE.LineSegments(
          new THREE.EdgesGeometry(gCore, 25),
          new THREE.LineBasicMaterial({ color: 0x334155, transparent: true, opacity: 0.45 })
        ));
        // Dark-slate bottom Product Air Outlet Plenum frame underneath core (exact MM scaling)
        const prodPlenMesh = new THREE.Mesh(new THREE.BoxGeometry(88 * MM, 22 * MM, 248 * MM), new THREE.MeshStandardMaterial({ color: 0x334155, roughness: 0.55, metalness: 0.12 }));
        prodPlenMesh.position.set(156 * MM, 24 * MM, 1 * MM);
        cadCoreGroup.add(prodPlenMesh);
        mcycleGroup.add(cadCoreGroup);
        tag(cadCoreMesh, {
          title: 'M-Cycle Cooling Core & Wet Channel Sealing Plate (85 × 246 × 200 mm)',
          desc: '21-plate aluminum counterflow core (10W / 10D) with ambient dry-channel intake slots, cold product air outlet slots, and wet-channel exhaust slots.',
          live: 'Supply: ' + CFG.supply_temp.toFixed(1) + ' °C · ε_wb: ' + CFG.eps_wb_pct.toFixed(1) + '% · Evap: ' + CFG.evap_ml_hr.toFixed(1) + ' mL/h'
        });

        // 4. Air Intake Plenum + Air Intake Fan (Actuator · Orange accent hub)
        cadFanGroup = new THREE.Group();
        const cadFanMat = new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.46, metalness: 0.24 });
        const cadFanMesh = new THREE.Mesh(gFan, cadFanMat);
        cadFanMesh.castShadow = true;
        cadFanGroup.add(cadFanMesh);
        cadFanGroup.add(new THREE.LineSegments(
          new THREE.EdgesGeometry(gFan, 24),
          new THREE.LineBasicMaterial({ color: 0xf97316, transparent: true, opacity: 0.65 })
        ));
        // Actuator Orange spinning fan rotor hub on top of the 8025 intake fan (exact MM coords)
        const cadRotor = new THREE.Mesh(new THREE.CylinderGeometry(24 * MM, 24 * MM, 8 * MM, 18), new THREE.MeshStandardMaterial({ color: 0xf97316, emissive: 0xf97316, emissiveIntensity: 0.28, roughness: 0.32 }));
        cadRotor.position.set(156 * MM, 286 * MM, 1 * MM);
        cadFanGroup.add(cadRotor);
        fanRotors.push(cadRotor);
        mcycleGroup.add(cadFanGroup);
        tag(cadFanMesh, {
          title: 'Air Intake Fan & Air Intake Plenum (Actuator · Orange)',
          desc: 'Horizontal 8025 5V axial fan and curved aerodynamic intake plenum sealing 100% of ambient supply air into the dry channels.',
          live: 'Flow: ' + CFG.vtot_ls.toFixed(2) + ' L/s · ΔP ' + CFG.dp_pa.toFixed(1) + ' Pa · ' + CFG.fan_watts.toFixed(2) + ' W'
        });

        // 5. Water Delivery Blunt End Needles (20 Stainless Steel Needles flanking the fan)
        cadPortsGroup = new THREE.Group();
        const needleMat = new THREE.MeshStandardMaterial({ color: 0xe2e8f0, roughness: 0.18, metalness: 0.92 });
        const cadPortsMesh = new THREE.Mesh(gPorts, needleMat);
        cadPortsGroup.add(cadPortsMesh);
        cadPortsGroup.add(new THREE.LineSegments(
          new THREE.EdgesGeometry(gPorts, 28),
          new THREE.LineBasicMaterial({ color: 0xdc2626, transparent: true, opacity: 0.62 })
        ));
        mcycleGroup.add(cadPortsGroup);
        const dpmPerThread = CFG.drops_per_min / 20.0;
        tag(cadPortsMesh, {
          title: 'Water Delivery Blunt End Needles (×20 Stainless Steel)',
          desc: 'Twin-row stainless steel blunt-end needle array aligned directly above all 10 wet channels for uniform wicking pad saturation.',
          live: CFG.drip_rate_ml_hr.toFixed(1) + ' mL/h (' + dpmPerThread.toFixed(2) + ' drops/min/needle)'
        });

        // 6. LDPE Microtubes (Exact CAD geometry + 3 exact clones of the stepped CAD tube shifted left at 8 mm needle pitch)
        cadPipeGroup = new THREE.Group();
        const cadPipeMat = new THREE.MeshPhysicalMaterial({ color: 0xe2e8f0, roughness: 0.30, metalness: 0.04, transparent: true, opacity: 0.78, side: THREE.DoubleSide });
        if (gPipe) {
          const cadPipeMesh = new THREE.Mesh(gPipe, cadPipeMat);
          cadPipeMesh.castShadow = true;
          cadPipeGroup.add(cadPipeMesh);
          cadPipeGroup.add(new THREE.LineSegments(
            new THREE.EdgesGeometry(gPipe, 26),
            new THREE.LineBasicMaterial({ color: 0x94a3b8, transparent: true, opacity: 0.45 })
          ));

          // Extract the exact left single stepped tube from gPipe (X in [174.0, 181.8] mm, excluding bottle ring)
          const posAttr = gPipe.attributes.position;
          const idxAttr = gPipe.index;
          const tubePos = [];
          const xLo = 174.0 * MM, xHi = 181.8 * MM, yCut = 250.0 * MM, zCut = 224.0 * MM;
          for (let i = 0; i < idxAttr.count; i += 3) {
            const i0 = idxAttr.getX(i), i1 = idxAttr.getX(i + 1), i2 = idxAttr.getX(i + 2);
            const cx = (posAttr.getX(i0) + posAttr.getX(i1) + posAttr.getX(i2)) / 3;
            const cy = (posAttr.getY(i0) + posAttr.getY(i1) + posAttr.getY(i2)) / 3;
            const cz = (posAttr.getZ(i0) + posAttr.getZ(i1) + posAttr.getZ(i2)) / 3;
            if (cx >= xLo && cx <= xHi && (cy >= yCut || cz >= zCut)) {
              tubePos.push(
                posAttr.getX(i0), posAttr.getY(i0), posAttr.getZ(i0),
                posAttr.getX(i1), posAttr.getY(i1), posAttr.getZ(i1),
                posAttr.getX(i2), posAttr.getY(i2), posAttr.getZ(i2)
              );
            }
          }
          if (tubePos.length > 0) {
            const gSingleTube = new THREE.BufferGeometry();
            gSingleTube.setAttribute('position', new THREE.BufferAttribute(new Float32Array(tubePos), 3));
            gSingleTube.computeVertexNormals();
            const edgeMatT = new THREE.LineBasicMaterial({ color: 0x94a3b8, transparent: true, opacity: 0.40 });
            [-8.0 * MM, -16.0 * MM, -24.0 * MM, -32.0 * MM, -40.0 * MM, -48.0 * MM, -56.0 * MM].forEach(dx => {
              const cloneMesh = new THREE.Mesh(gSingleTube, cadPipeMat);
              cloneMesh.position.x = dx;
              cloneMesh.castShadow = true;
              cadPipeGroup.add(cloneMesh);
              const cloneEdges = new THREE.LineSegments(new THREE.EdgesGeometry(gSingleTube, 26), edgeMatT);
              cloneEdges.position.x = dx;
              cadPipeGroup.add(cloneEdges);
            });
          }
        }
        mcycleGroup.add(cadPipeGroup);
        tag(cadPipeGroup, {
          title: 'LDPE Microtubes Distribution Array',
          desc: 'Flexible translucent LDPE microtubes (original CAD stepped tubes + 3 identical left-side stepped tubes aligned at 8 mm needle pitch) feeding the top blunt-end needles.',
          live: 'Dosing: ' + CFG.drip_rate_ml_hr.toFixed(1) + ' mL/h · ' + CFG.pump_pulse_sec_5min.toFixed(1) + ' s ON / 5 min'
        });

        // 7. PET Water Plenum (Clear High-Gloss PET from complete box_4.stl Shell 1) + Pump-to-Plenum Cap Tube
        if (gPetPlen) {
          cadPetPlenumGroup = new THREE.Group();
          const petPlenMat = new THREE.MeshPhysicalMaterial({ color: 0xf0f9ff, roughness: 0.08, metalness: 0.02, clearcoat: 1.0, transparent: true, opacity: 0.30, depthWrite: false, side: THREE.DoubleSide });
          const petPlenMesh = new THREE.Mesh(gPetPlen, petPlenMat);
          cadPetPlenumGroup.add(petPlenMesh);
          cadPetPlenumGroup.add(new THREE.LineSegments(
            new THREE.EdgesGeometry(gPetPlen, 24),
            new THREE.LineBasicMaterial({ color: 0x38bdf8, transparent: true, opacity: 0.48 })
          ));
          const plenWater = new THREE.Mesh(new THREE.CylinderGeometry(22 * MM, 22 * MM, 48 * MM, 16), new THREE.MeshPhysicalMaterial({ color: 0x38bdf8, roughness: 0.12, transparent: true, opacity: 0.55 }));
          plenWater.position.set(156.7 * MM, 148 * MM, 199 * MM);
          cadPetPlenumGroup.add(plenWater);
          // Connecting LDPE tube from Peristaltic Pump outlet (X=113.6, Y=204, Z=192) directly into PET Water Plenum cap (X=156.7, Y=213, Z=199)
          const pumpToPlenumCurve = new THREE.CatmullRomCurve3([
            new THREE.Vector3(106 * MM, 205 * MM, 192 * MM),
            new THREE.Vector3(118 * MM, 232 * MM, 196 * MM),
            new THREE.Vector3(156.7 * MM, 232 * MM, 199 * MM),
            new THREE.Vector3(156.7 * MM, 211 * MM, 199 * MM),
          ]);
          const pumpToPlenumTube = new THREE.Mesh(new THREE.TubeGeometry(pumpToPlenumCurve, 18, 3.0 * MM, 8, false), cadPipeMat);
          cadPetPlenumGroup.add(pumpToPlenumTube);
          tag(pumpToPlenumTube, {
            title: 'Peristaltic-to-Plenum Feed Tube (LDPE)',
            desc: 'Silicone/LDPE discharge line connecting the peristaltic pump outlet directly into the top cap of the PET water plenum.',
            live: 'Metered pulse: ' + CFG.pump_pulse_sec_5min.toFixed(1) + ' s ON / 5 min'
          });
          crateGroup.add(cadPetPlenumGroup);
          tag(cadPetPlenumGroup, {
            title: 'PET Water Plenum (Clear PET)',
            desc: 'Front-right transparent PET pressure-equalizing plenum fed through its top cap by the peristaltic pump and supplying the 10 LDPE microtubes.',
            live: 'Header pressure balanced · ' + CFG.drip_rate_ml_hr.toFixed(1) + ' mL/h'
          });
        }

        // 8. Exhaust Air Plenum & Exhaust Pipe (from complete box_4.stl Shell 2 on back -Z wall)
        if (gExhPipe) {
          cadExhaustGroup = new THREE.Group();
          const pvcMat = new THREE.MeshStandardMaterial({ color: 0x334155, roughness: 0.48, metalness: 0.18 });
          const exhPipeMesh = new THREE.Mesh(gExhPipe, pvcMat);
          cadExhaustGroup.add(exhPipeMesh);
          const exhBox = new THREE.Mesh(new THREE.BoxGeometry(56 * MM, 46 * MM, 24 * MM), new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.54, metalness: 0.15 }));
          exhBox.position.set(156 * MM, 266 * MM, -142 * MM);
          cadExhaustGroup.add(exhBox);
          crateGroup.add(cadExhaustGroup);
          tag(cadExhaustGroup, {
            title: 'Exhaust Air Plenum & Rear Exhaust Pipe',
            desc: 'Matte PVC exhaust plenum and rear outlet pipe discharging warm saturated working air from the M-Cycle wet channels.',
            live: 'Working air split: ' + CFG.work_split_pct + '%'
          });
        }

        // 9. Supply Air Inlet Louvers (from complete box_4.stl Shells 3+4 on right +X wall)
        if (gVents) {
          cadVentsGroup = new THREE.Group();
          const ventMesh = new THREE.Mesh(gVents, new THREE.MeshStandardMaterial({ color: 0x475569, roughness: 0.50, metalness: 0.18 }));
          cadVentsGroup.add(ventMesh);
          crateGroup.add(cadVentsGroup);
          tag(cadVentsGroup, {
            title: 'Supply Air Inlet Louvers (×2)',
            desc: 'Right-wall louvered ambient air intake vents feeding the top M-Cycle intake plenum.',
            live: 'Ambient intake: ' + CFG.ambient_temp.toFixed(1) + ' °C · ' + CFG.ambient_rh.toFixed(0) + '% RH'
          });
        }

        // 10. Peristaltic Pump (Actuator · Orange, exact CAD position from complete box_4.stl Shell 14)
        if (gPump) {
          cadPumpGroup = new THREE.Group();
          const pumpMat = new THREE.MeshStandardMaterial({ color: 0xf97316, roughness: 0.34, metalness: 0.20 });
          const pumpMesh = new THREE.Mesh(gPump, pumpMat);
          pumpMesh.castShadow = true;
          cadPumpGroup.add(pumpMesh);
          // Animated 3-roller peristaltic rotor on front face of CAD pump (exact MM coords!)
          pumpRotorGroup = new THREE.Group();
          pumpRotorGroup.position.set(96.1 * MM, 187.4 * MM, 204 * MM);
          const rHub = new THREE.Mesh(new THREE.CylinderGeometry(5.5 * MM, 5.5 * MM, 4.5 * MM, 12), new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.4 }));
          rHub.rotation.x = Math.PI / 2;
          pumpRotorGroup.add(rHub);
          for (let r = 0; r < 3; r++) {
            const a = (r / 3) * Math.PI * 2;
            const rol = new THREE.Mesh(new THREE.CylinderGeometry(2.5 * MM, 2.5 * MM, 5.5 * MM, 10), new THREE.MeshStandardMaterial({ color: 0xfef3c7, roughness: 0.3 }));
            rol.rotation.x = Math.PI / 2;
            rol.position.set(Math.cos(a) * 8.0 * MM, Math.sin(a) * 8.0 * MM, 0);
            pumpRotorGroup.add(rol);
          }
          cadPumpGroup.add(pumpRotorGroup);
          pumpLedMesh = new THREE.Mesh(
            new THREE.SphereGeometry(3.2 * MM, 10, 8),
            new THREE.MeshStandardMaterial({ color: CFG.ml_auto_drip ? 0x10b981 : 0xf59e0b, emissive: CFG.ml_auto_drip ? 0x10b981 : 0xf59e0b, emissiveIntensity: 0.9 })
          );
          pumpLedMesh.position.set(96.1 * MM, 208 * MM, 196 * MM);
          cadPumpGroup.add(pumpLedMesh);
          crateGroup.add(cadPumpGroup);
          tag(cadPumpGroup, {
            title: 'Peristaltic Pump (Actuator · Orange)',
            desc: 'Front-mounted 5V peristaltic dosing pump located between the PET water reservoir and PET water plenum; pinches silicone tube shut when OFF (0 mL/h night siphon).',
            live: 'Dosing: ' + CFG.drip_rate_ml_hr.toFixed(1) + ' mL/h · Pulse: ' + CFG.pump_pulse_sec_5min.toFixed(1) + ' s ON / 5 min'
          });
        }

        // Align bananas, sensors, lid & front hardware cleanly to the exact 570 × 372 × 306 mm CAD dimensions
        if (produceGroup) {
          produceGroup.position.y = 0.08;
        }
        if (sensorGroup) {
          sensorGroup.position.set(-0.22, 0.06, 0.0);
        }
        if (lidGroup) {
          lidGroup.scale.set((570.0 * MM) / BOX_L, 1.0, (371.91 * MM) / BOX_W);
          lidGroup.position.y = 305.71 * MM + 0.09;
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
    let _lastWasPortrait = null;
    function applyLiveVaultUpdate(data) {
      if (!data || typeof data !== 'object') return;
      const prevCompact = isFarmerCompact;
      Object.assign(CFG, data);
      isFarmerCompact = CFG.viewer_mode === 'farmer_compact';
      const shell = document.getElementById('vaultShell');
      if (shell) {
        shell.classList.toggle('farmer-compact', isFarmerCompact);
        shell.classList.toggle('mgmt-clean', CFG.viewer_mode === 'mgmt_clean');
      }
      if (typeof controls !== 'undefined' && controls) {
        controls.enablePan = !isFarmerCompact;
      }
      if (prevCompact !== isFarmerCompact) {
        if (isFarmerCompact) {
          hideCallout();
        } else {
          showAirflow = true;
          const airBtn = document.getElementById('btnAirflow');
          if (airBtn) airBtn.classList.add('on');
        }
      }
      const tEl = document.getElementById('hudTemp');
      if (tEl && Number.isFinite(Number(CFG.temp_now))) tEl.textContent = 'Box ' + Number(CFG.temp_now).toFixed(1) + '°C';
      const rEl = document.getElementById('hudRh');
      if (rEl && Number.isFinite(Number(CFG.rh_now))) rEl.textContent = Number(CFG.rh_now).toFixed(0) + '% RH';
      const gEl2 = document.getElementById('hudGrade');
      if (gEl2 && CFG.grade) {
        gEl2.textContent = 'Grade ' + CFG.grade;
        gEl2.style.background = gradeColors[CFG.grade] || '#15803D';
      }
      const sEl = document.getElementById('hudSupply');
      if (sEl && Number.isFinite(Number(CFG.supply_temp))) sEl.textContent = Number(CFG.supply_temp).toFixed(1) + '°C';
      const lw = document.getElementById('lWork');
      const lp = document.getElementById('lProd');
      if (lw && lp && Number.isFinite(Number(CFG.work_split_pct))) {
        lw.textContent = Math.round(Number(CFG.work_split_pct));
        lp.textContent = Math.round(100 - Number(CFG.work_split_pct));
      }
      const ls = document.getElementById('lScrub');
      if (ls) {
        ls.innerHTML = 'Active fan ethylene gas-purge (≥250 ppm boost → ≤180 ppm optimal)';
      }
      // Never reset OrbitControls camera or zoom on live telemetry updates!
      // Only re-frame automatically if the viewport orientation itself flips (portrait <-> landscape).
      function _syncCanvasSize() {
        if (typeof renderer !== 'undefined' && typeof camera !== 'undefined') {
          const vp = document.getElementById('canvasContainer');
          if (vp && vp.clientWidth > 0 && vp.clientHeight > 0) {
            const aspect = vp.clientWidth / vp.clientHeight;
            camera.aspect = aspect;
            camera.updateProjectionMatrix();
            renderer.setSize(vp.clientWidth, vp.clientHeight);
            const isPort = aspect < 1.0;
            if (_lastWasPortrait !== null && _lastWasPortrait !== isPort && typeof setCameraPreset === 'function') {
              setCameraPreset('iso', true);
            }
            _lastWasPortrait = isPort;
          }
        }
        const a = document.querySelector('.cam-btn.active');
        if (a) moveCamPill(a);
      }
      _syncCanvasSize();
      requestAnimationFrame(_syncCanvasSize);
      setTimeout(_syncCanvasSize, 120);
    }

    window.addEventListener('message', (ev) => {
      if (!ev.data || typeof ev.data !== 'object') return;
      if (ev.data.type === 'agrocool_update') {
        applyLiveVaultUpdate(ev.data.payload);
      } else if (ev.data.type === 'agrocool_camera' && typeof setCameraPreset === 'function') {
        setCameraPreset(ev.data.preset || 'iso', false);
      }
    });

    if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', bootVault);
} else {
  bootVault();
}
</script>
</body>
</html>"""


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
        "cad_meshes": _load_prototype_cad_meshes(),
    }
    html = _TEMPLATE.replace("__CFG__", json.dumps(payload)).replace("__SHELL_H__", str(height - 4))
    embed_html(html, height=height)
