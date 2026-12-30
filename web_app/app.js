/**
 * AgroCool Bio-Vault — 1:1 Standalone Web App Controller
 * Faithfully mirrors dashboard.py + ui/interactions.py + Supabase live sync + Step 2 BLE hooks.
 */
(function () {
  'use strict';

  const P = window.AgroCoolPhysics;

  // =========================================================================
  // 1. CENTRALIZED CONFIGURATION (Public read-only key ONLY — NEVER paste a service_role key)
  // =========================================================================
  const CONFIG = {
    SUPABASE_URL: 'https://dqsbyampdopmislvhqwf.supabase.co',
    SUPABASE_ANON_KEY: 'sb_publishable_v1lsSlbTxowpjqAnoOT_og_n37K6nz_',
    TABLE_NAME: 'readings',
    COLUMN_MAP: {
      id: 'id',
      created_at: 'created_at',
      crate_id: 'crate_id',
      batch_id: 'batch_id',
      temp: 'temp',
      rh: 'rh',
      temp_out: 'temp_out',
      rh_out: 'rh_out',
      gas: 'gas',
      thermal_hours: 'thermal_hours',
      remaining_hours: 'remaining_hours',
      solar_charging: 'solar_charging',
      battery_pct: 'battery_pct',
      battery_v: 'battery_v',
      fan_duty_pct: 'fan_duty_pct',
      fan_on: 'fan_on',
      pump_on: 'pump_on',
    },
    HISTORY_LIMIT: 2000,
    POLL_INTERVAL_MS: 3000, // 3-second ESP32 telemetry cadence
    OFFLINE_TIMEOUT_SEC: 120,
  };

  // =========================================================================
  // 1B. WEB BLUETOOTH (BLE) RELAY & DEADBAND FILTER CONFIG (Step 2 — Option B)
  // =========================================================================
  // No BLE firmware exists in firmware/ yet; update these UUIDs & prefix to match your ESP32 sketch.
  const BLE_CONFIG = {
    DEVICE_NAME_PREFIX: 'AgroCool',
    SERVICE_UUID: '6e400001-b5a3-f393-e0a9-e50e24dcca9e',        // Nordic UART Service (NUS)
    CHARACTERISTIC_UUID: '6e400003-b5a3-f393-e0a9-e50e24dcca9e', // NUS TX Notify characteristic
    RX_CHARACTERISTIC_UUID: '6e400002-b5a3-f393-e0a9-e50e24dcca9e', // NUS RX Write characteristic (Web -> ESP32 commands)
    DEFAULT_CRATE_ID: 'crate-01',
    DEFAULT_BATCH_ID: 'B01_Cooled',
  };

  const BLE_FILTER_CONFIG = {
    TEMP_DELTA_C: 0.3,
    RH_DELTA_PCT: 2.0,
    GAS_DELTA_PPM: 10.0,
    HEARTBEAT_SEC: 300,     // 5 minutes heartbeat even if readings are steady
    MIN_COOLDOWN_MS: 2500,  // Compatible with 3-second ESP32 cadence (bypassed for first packet, actuator toggle, or Grade change)
  };

  // =========================================================================
  // 2. CENTRALIZED APP STATE (with Step 2 BLE Relay hooks)
  // =========================================================================
  const appState = {
    // Live Sync & Step 2 BLE State
    syncedReading: null,
    history: [],
    uploadedFiles: [],
    uploadedRows: [],
    uploadedFileName: '',
    isPreviewData: true,
    supabaseOnline: false,
    supabaseError: '',
    lastCheckedAt: new Date(),
    lastSeenRowId: null,
    isBleActive: false,
    bleStatus: 'disconnected', // 'disconnected' | 'connecting' | 'connected'
    bleDeviceName: '',
    rawBleReading: null,
    esp32Ack: null,
    esp32AckAtMs: 0,
    esp32FanMode: 'auto',      // 'auto' | 'manual'
    esp32PumpMode: 'auto',     // 'auto' | 'manual'
    _isDraggingSlider: false,
    lastSent: null,
    lastSentAtMs: 0,
    bleSyncStatus: 'holding',  // 'synced' | 'holding' | 'uploading' | 'error'
    bleSyncMessage: '',
    blePendingRetry: false,
    recentUploadedIds: new Set(),
    recentUploadedFingerprints: [],
    expandedPanels: {},
    lastDataFingerprint: '',

    // Navigation
    viewMode: 'farmer',          // 'farmer' | 'management'
    activeNav: 'overview',       // 'overview' | 'trends' | 'roi' | 'hardware'
    mgmtUnitMode: 'prototype',   // 'prototype' | 'commercial'
    mgmtSubtab: 'thermal',       // 'thermal' | 'ai' | 'balance'

    // Farmer Mode State
    farmerPageMode: 'Real Data', // 'Real Data' | 'Demo Data'
    farmerCrateIdx: 0,
    farmerGradeFilter: 'all',
    farmerGradePreviewOn: false,
    farmerGradePreviewRemH: 64.0,
    farmerFanOverride: {},
    farmerPumpOverride: {},
    farmerPumpLastPulseAt: {},
    farmerWaterRefilledAt: {},
    farmerScrubberReplacedAt: {},
    farmerBatteryReplacedAt: {},
    farmerCustomWeight: {},
    farmerEmptyCrates: {},
    farmerDemoEmptyCrates: {},
    farmerAddedCrates: { 'Real Data': [], 'Demo Data': [] },
    farmerSales: [],
    farmerDemoSales: [
      { crate_id: 'Crate 01', batch_id: 'B01_Demo_A', fruit: 'Banana', weight_kg: 7.5, grade_at_sale: 'A', estimated_value_rm: 34.50, amount_rm: 34.50, sold_at: '2026-12-12T10:15:00' },
      { crate_id: 'Crate 02', batch_id: 'B02_Demo_A', fruit: 'Banana', weight_kg: 7.5, grade_at_sale: 'A', estimated_value_rm: 34.50, amount_rm: 36.00, sold_at: '2026-12-16T11:30:00' },
      { crate_id: 'Crate 03', batch_id: 'B03_Demo_B', fruit: 'Banana', weight_kg: 7.5, grade_at_sale: 'B', estimated_value_rm: 31.80, amount_rm: 32.50, sold_at: '2026-12-20T09:45:00' },
      { crate_id: 'Crate 01', batch_id: 'B04_Demo_A', fruit: 'Banana', weight_kg: 7.5, grade_at_sale: 'A', estimated_value_rm: 34.50, amount_rm: 38.00, sold_at: '2026-12-23T14:20:00' },
    ],

    // Management Input Strip & Simulation State
    dataSource: 'Live (Supabase)', // 'Live (Supabase)' | 'Upload file'
    selBatch: null,
    selStep: 0,
    ambientRef: 33.0,
    ambientRh: 65.0,
    liveAutoRefresh: false,
    liveRefreshInterval: '30s',
    trendsCooledFilter: 'ALL',
    aiExplainSource: 'recorded', // 'recorded' | 'simulated'
    mgmtCtrlTab: 'dataset', // 'dataset' | 'telemetry' | 'mcycle'
    swipeIdx: { tempHumid: 0, pumpFan: 0 },
    mobile3dUnlocked: false,

    // Prototype M-Cycle Engineering Controls
    protoMlAuto: true,
    protoMlEcoFan: true,
    protoWorkSplit: 30,
    protoFanSpeed: 65,
    protoPumpOnMin: 2,

    // Commercial 480L Controls (Scaled Short-Wall M-Core: 16W/16D, 4× 12025 12V fans)
    commNFans: 4,
    commFanModel: '12025 12V Axial (120×120×25 mm)',
    commFanSpeed: 80,
    commInsulType: 'Polyurethane (PU) Foam',
    commWallInsulMm: 35,
    commLidInsulMm: 35,
    commWorkSplit: 30,
    commNWet: 16,
    commPadW: 660,
    commPadL: 480,
    commGapMm: 3.0,
    commUnderplateH: 45,
    commScrubber: true,

    // ROI & Climate State
    customCropPresets: {},
    roiPreset: 'Banana',
    roiCapex: 640.56,
    roiPNormal: 5.00,
    roiBatchKg: 7.5,
    roiBatchesMo: 8,
    roiSpoilAmb: 30,
    roiSpoilCool: 8,
    roiDistressBonus: 1.00,
    roiKmno4Cost: 0.0,
    roiKmno4Life: 3,
    roiCelluloseCost: 20.71,
    roiCelluloseLifeMo: 6,
    roiCoirCost: 23.92,
    roiCoirLifeMo: 18,
    roiBatteryCost: 45.00,
    roiBatteryLifeMo: 6,
    roiSyncBoxes: true,
    roiNumBoxes: 1,
  };

  // =========================================================================
  // 3. SVG ICONS & MICRO-HELPERS
  // =========================================================================
  const SVG = {
    thermometer: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#0284C7" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="M14 14.76V3.5a2.5 2.5 0 0 0-5 0v11.26a4.5 4.5 0 1 0 5 0z"/></svg>',
    wind: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#0284C7" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="M9.59 4.59A2 2 0 1 1 11 8H2m10.59 11.41A2 2 0 1 0 14 16H2m15.73-8.27A2.5 2.5 0 1 1 19.5 12H2"/></svg>',
    leaf: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#15803D" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="M11 20A7 7 0 0 1 9.8 6.1C15.5 5 17 4.48 19 2c1 2 2 4.18 2 8 0 5.5-4.78 10-10 10z"/><path d="M2 21c0-3 1.85-5.36 5.08-6C9.5 14.52 12 13 13 12"/></svg>',
    droplet: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#0F766E" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="M12 2.69l5.66 5.66a8 8 0 1 1-11.31 0z"/></svg>',
    cpu: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#0284C7" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><rect x="4" y="4" width="16" height="16" rx="2"/><rect x="9" y="9" width="6" height="6"/><line x1="9" y1="1" x2="9" y2="4"/><line x1="15" y1="1" x2="15" y2="4"/><line x1="9" y1="20" x2="9" y2="23"/><line x1="15" y1="20" x2="15" y2="23"/></svg>',
    refresh: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12a9 9 0 1 1-3-6.7L21 8"/><path d="M21 3v5h-5"/></svg>',
    edit: '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 20h9"/><path d="M16.5 3.5a2.12 2.12 0 1 1 3 3L7 19l-4 1 1-4Z"/></svg>',
    trash: '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 6h18"/><path d="M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6"/><path d="M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2"/></svg>',
    sun: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41"/></svg>',
    battery: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="7" width="16" height="10" rx="2"/><line x1="22" y1="11" x2="22" y2="13"/><path d="M11 10l-2 2h3l-2 2"/></svg>',
    fan: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M10.827 16.379a6.082 6.082 0 0 1-8.618-7.002l5.412 1.45a6.082 6.082 0 0 1 7.002-8.618l-1.45 5.412a6.082 6.082 0 0 1 8.618 7.002l-5.412-1.45a6.082 6.082 0 0 1-7.002 8.618l1.45-5.412Z"/><circle cx="12" cy="12" r="1"/></svg>',
    bluetooth: '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><polyline points="6.5 6.5 17.5 17.5 12 23 12 1 17.5 6.5 6.5 17.5"/></svg>',
  };

  function esc(str) {
    return String(str ?? '')
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }

  function showToast(msg) {
    const wrap = document.getElementById('agToastWrap');
    if (!wrap) return;
    const el = document.createElement('div');
    el.className = 'ag-toast';
    el.textContent = msg;
    wrap.appendChild(el);
    setTimeout(() => { el.style.opacity = '0'; el.style.transition = 'opacity .25s'; setTimeout(() => el.remove(), 260); }, 2800);
  }

  function fmtAgo(isoStr) {
    if (!isoStr) return 'Updated just now';
    const ms = Date.parse(isoStr);
    if (!Number.isFinite(ms)) return 'Updated just now';
    const diffMin = Math.max(0, Math.floor((Date.now() - ms) / 60000));
    if (diffMin < 1) return 'Updated just now';
    if (diffMin < 60) return `Updated ${diffMin} min ago`;
    const diffHr = Math.floor(diffMin / 60);
    if (diffHr < 48) return `Updated ${diffHr} h ago`;
    return `Updated ${Math.floor(diffHr / 24)} d ago`;
  }

  function fmtDateShort(isoStr) {
    const d = new Date(isoStr);
    if (Number.isNaN(d.getTime())) return String(isoStr || '--').slice(0, 10);
    return d.toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric' });
  }

  function renderSparklineSvg(values, idealLow, idealHigh, strokeColor) {
    const clean = (values || []).map(Number).filter(Number.isFinite).slice(-14);
    if (clean.length < 2) return '';
    const vMin = Math.min(...clean, idealLow) - 0.8;
    const vMax = Math.max(...clean, idealHigh) + 0.8;
    const span = Math.max(vMax - vMin, 1.0);
    const yOf = (v) => 24 - ((v - vMin) / span) * 20;
    const by1 = Math.max(2, Math.min(24, yOf(idealHigh)));
    const by2 = Math.max(2, Math.min(24, yOf(idealLow)));
    const bh = Math.max(2, by2 - by1);
    const pts = clean.map((v, i) => [3 + (80 * i) / (clean.length - 1), yOf(v)]);
    const poly = pts.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join(' ');
    const [lx, ly] = pts[pts.length - 1];
    return `<svg width="86" height="26" viewBox="0 0 86 26" style="display:block; flex-shrink:0;" aria-hidden="true">
      <rect x="0" y="${by1.toFixed(1)}" width="86" height="${bh.toFixed(1)}" rx="3" fill="rgba(21,128,61,0.12)"/>
      <polyline fill="none" stroke="${strokeColor}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" points="${poly}"/>
      <circle cx="${lx.toFixed(1)}" cy="${ly.toFixed(1)}" r="2.6" fill="${strokeColor}"/>
    </svg>`;
  }

  function fmtMonths(val) {
    if (val == null || !Number.isFinite(Number(val))) return 'N/A';
    const v = Number(val);
    const fixed = v.toFixed(1);
    return fixed === '1.0' ? '1.0 month' : `${fixed} months`;
  }

  function renderGradeRingSvg(grade, remHours, nxt, hrsToNext) {
    let frac = 0.5;
    if (grade === 'A') frac = Math.min(1, Math.max(0.06, (remHours - 48) / 48));
    else if (grade === 'B') frac = Math.min(1, Math.max(0.06, (remHours - 24) / 24));
    else if (grade === 'C') frac = Math.min(1, Math.max(0.06, (remHours - 8) / 16));
    else frac = Math.min(1, Math.max(0.06, remHours / 8));
    const gt = P.FARMER_GRADE_THEMES[grade] || P.FARMER_GRADE_THEMES.A;
    const r = 44, circ = 2 * Math.PI * r, off = circ * (1 - frac);
    const subLbl = nxt ? `Drops to Grade ${nxt} in ~${Math.round(hrsToNext)} h` : `End in ~${Math.round(Math.max(0, remHours))} h`;
    return `<div style="display:flex; flex-direction:column; align-items:center; flex-shrink:0;">
      <svg class="grade-ring-svg" viewBox="0 0 108 108" aria-label="Grade ${grade}">
        <circle cx="54" cy="54" r="${r}" fill="#FFFFFF" stroke="#E5ECE8" stroke-width="7"/>
        <circle cx="54" cy="54" r="${r}" fill="none" stroke="${gt.primary}" stroke-width="7" stroke-linecap="round"
                stroke-dasharray="${circ.toFixed(2)}" stroke-dashoffset="${off.toFixed(2)}" transform="rotate(-90 54 54)"/>
        <text x="54" y="42" text-anchor="middle" style="font-family:'Plus Jakarta Sans',sans-serif; font-size:10px; font-weight:800; letter-spacing:0.1em; fill:#475569;">GRADE</text>
        <text x="54" y="72" text-anchor="middle" style="font-family:'Plus Jakarta Sans',sans-serif; font-size:34px; font-weight:800; fill:${gt.text};">${grade}</text>
      </svg>
      <div class="mono" style="font-size:0.70rem; font-weight:700; color:${gt.text}; background:${gt.tint}; border:1px solid ${gt.border}; border-radius:999px; padding:2px 8px; margin-top:4px; white-space:nowrap;">${subLbl}</div>
    </div>`;
  }

  function bananaStageSvg(gradeLetter) {
    const palettes = {
      A: ['#A3C639', '#6B8E23', '#4D7C0F', ''],
      B: ['#FACC15', '#EAB308', '#78350F', ''],
      C: ['#F5B700', '#D97706', '#5C2D0C', '<circle cx="24" cy="21" r="1.4" fill="#78350F"/><circle cx="31" cy="24" r="1.6" fill="#78350F"/><circle cx="38" cy="20" r="1.3" fill="#78350F"/>'],
      D: ['#B47B2B', '#78350F', '#451A03', '<ellipse cx="22" cy="21" rx="2.6" ry="1.8" fill="#451A03"/><ellipse cx="30" cy="24" rx="3.0" ry="2.0" fill="#451A03"/><ellipse cx="38" cy="20" rx="2.4" ry="1.7" fill="#451A03"/><circle cx="34" cy="18" r="1.6" fill="#451A03"/>'],
    };
    const [m, s, tip, spots] = palettes[gradeLetter] || palettes.A;
    const gid = `banGrad${gradeLetter}`;
    return `<svg width="56" height="34" viewBox="0 0 56 34" aria-hidden="true">
      <defs><linearGradient id="${gid}" x1="0%" y1="0%" x2="100%" y2="100%"><stop offset="0%" stop-color="${m}"/><stop offset="100%" stop-color="${s}"/></linearGradient></defs>
      <path d="M9 11 C15 26, 36 30, 48 16 C43 22, 23 21, 13 9 Z" fill="url(#${gid})" stroke="${s}" stroke-width="0.9"/>
      <path d="M11 10 C18 22, 36 24, 46 15" fill="none" stroke="rgba(255,255,255,0.45)" stroke-width="1.3" stroke-linecap="round"/>
      <rect x="7" y="8" width="4.5" height="3.2" rx="1.2" transform="rotate(-24 9 9)" fill="${tip}"/>
      <circle cx="48.2" cy="15.8" r="1.4" fill="${tip}"/>${spots}
    </svg>`;
  }

  function renderBananaRipenessStrip(activeGrade) {
    const stages = [['A', 'Fresh'], ['B', 'Peak'], ['C', 'Ripe'], ['D', 'Overripe']];
    const gt = P.FARMER_GRADE_THEMES[activeGrade] || P.FARMER_GRADE_THEMES.A;
    const tiles = stages.map(([g, lbl]) => {
      const isAct = g === activeGrade;
      return `<div class="ripeness-tile ${isAct ? 'active' : 'inactive'}" ${isAct ? `style="border:2px solid ${gt.primary};"` : ''}>
        ${isAct ? `<span class="ripeness-now" style="color:${gt.text}; background:${gt.tint};">Now</span>` : '<span style="height:20px; display:inline-block;"></span>'}
        <div class="ripeness-vis">${bananaStageSvg(g)}</div>
        <div class="ripeness-grade" style="color:${isAct ? gt.text : '#334155'};">Grade ${g}</div>
        <div class="ripeness-label" style="color:${isAct ? gt.text : '#475569'};">${lbl}</div>
      </div>`;
    }).join('');
    return `<div style="padding-top:12px; border-top:1px solid #E2E8E4;">
      <div style="display:flex; align-items:center; justify-content:space-between; gap:8px;">
        <span style="font-size:13px; font-weight:700; color:#475569;">Color reference</span>
        <span class="kpi-tip" tabindex="0" data-tip="Visual reference only. Grade is predicted from temperature, humidity, and gas readings." aria-label="Info">?</span>
      </div>
      <div class="ripeness-strip">${tiles}</div>
    </div>`;
  }

  function kpiCardHtml({ label, valueHtml, badgeText = '', badgeCls = 'badge-slate', badgeHtml = '', icon, iconBg, tooltip = '', subtitleHtml = '', extraHtml = '' }) {
    const tipEl = tooltip ? `<span class="kpi-tip" tabindex="0" data-tip="${esc(tooltip)}" aria-label="Info">?</span>` : '';
    const bBlock = badgeHtml || (badgeText ? `<span class="kpi-badge ${badgeCls}" style="margin-top:6px;">${badgeText}</span>` : '');
    const subBlock = subtitleHtml ? `<div class="kpi-sub">${subtitleHtml}</div>` : '';
    return `<div class="kpi-card">
      <div class="kpi-top"><span class="kpi-label">${label}</span><span class="kpi-top-right">${tipEl}<span class="kpi-icon" style="background:${iconBg};">${icon}</span></span></div>
      <div class="kpi-value">${valueHtml}</div>
      ${bBlock}${extraHtml}${subBlock}
    </div>`;
  }

  // =========================================================================
  // 4. DATA PIPELINE, CRATES & CONTEXT BUILDERS
  // =========================================================================
  function getAllCropPresets() {
    return Object.assign({}, P.BUILTIN_CROP_PRESETS, appState.customCropPresets);
  }

  function getActiveRows() {
    if (appState.dataSource === 'Upload file') {
      return appState.uploadedRows.filter((r) => !P.LEGACY_SEEDED_BATCH_IDS.has(String(r.batch_id)));
    }
    return appState.history;
  }

  function getUniqueBatches(rows) {
    const set = new Set();
    rows.forEach((r) => { if (r.batch_id) set.add(String(r.batch_id)); });
    return P.sortBatches(Array.from(set));
  }

  function buildContextFromRows(rows, batchId, stepIdx) {
    const bRows = rows.filter((r) => String(r.batch_id) === String(batchId));
    const maxIdx = Math.max(0, bRows.length - 1);
    const idx = Math.min(Math.max(0, stepIdx), maxIdx);
    const row = bRows[idx] || { temp: 23.4, rh: 87.4, gas: 196, thermal_hours: 782, remaining_hours: 62.5, created_at: new Date().toISOString() };
    const temp = Number(row.temp);
    const rh = Number(row.rh);
    const gas = Number(row.gas);
    const thermal = Number(row.thermal_hours);
    const predRem = P.predictHours(P.ESP32_WEIGHTS, temp, rh, gas, thermal);
    const progress = String(batchId).toUpperCase().startsWith('LIVE') ? Math.min(1, thermal / 2200) : (idx / Math.max(1, maxIdx));
    return {
      batch: String(batchId),
      step: idx,
      max_step: maxIdx,
      temp, rh, gas, thermal,
      pred_rem: predRem,
      grade: P.classifyGrade(predRem),
      water_pct: Math.max(8, Math.round((1 - 0.72 * progress) * 100)),
      scrubber_pct: Math.max(12, Math.round((1 - 0.35 * progress) * 100)),
      ambient: Number(appState.ambientRef),
      solar_charging: row.solar_charging ?? null,
      battery_pct: row.battery_pct ?? null,
      battery_v: row.battery_v ?? null,
      created_at: row.created_at,
    };
  }

  function buildFarmerCrates(rows) {
    const isDemo = appState.farmerPageMode === 'Demo Data';
    let crates = [];
    let activeRows = rows.slice();

    if (isDemo) {
      const specs = [
        ['Crate 01', 'B01_Demo_A', 'Banana', 7.5, 23.4, 87.0, 145.0, 220.0, 66.0, 'A', 82, 92, 4, true, 92, 12.6],
        ['Crate 02', 'B02_Demo_B', 'Banana', 7.5, 25.8, 84.0, 265.0, 680.0, 34.0, 'B', 60, 84, 6, true, 76, 12.3],
        ['Crate 03', 'B03_Demo_C', 'Banana', 7.5, 28.4, 79.0, 440.0, 1280.0, 14.0, 'C', 36, 72, 8, false, 26, 11.4],
        ['Crate 04', 'B04_Demo_D', 'Banana', 7.5, 31.6, 71.0, 690.0, 1960.0, 4.0, 'D', 18, 58, 10, false, 12, 10.9],
      ];
      activeRows = [];
      const now = Date.now();
      specs.forEach(([cid, bid, crop, kg, t, rh, gas, th, rem, grd, wp, sp, step, solOn, batP, batV], idx) => {
        const wKey = `Demo Data::${idx}`;
        const effKg = appState.farmerCustomWeight[wKey] ?? kg;
        for (let k = 0; k < 6; k++) {
          const frac = k / 5;
          activeRows.push({
            batch_id: bid, temp: +(t - 0.6 * (1 - frac)).toFixed(2), rh: +(rh + 1.5 * (1 - frac)).toFixed(1),
            gas: +(gas * (0.7 + 0.3 * frac)).toFixed(1), thermal_hours: +(th * (0.6 + 0.4 * frac)).toFixed(1),
            remaining_hours: +(rem + 4 * (1 - frac)).toFixed(1),
            created_at: new Date(now - 15 * (5 - k) * 60000).toISOString(),
          });
        }
        crates.push({
          crate_id: cid, crop_short: crop, weight_kg: effKg, preset_key: P.BANANA_KEY, intake_mode: null, orig_idx: idx,
          ctx: {
            batch: bid, step, max_step: 10, temp: t, rh, gas, thermal: th, pred_rem: rem, grade: grd,
            water_pct: wp, scrubber_pct: sp, ambient: appState.ambientRef,
            solar_charging: solOn, battery_pct: batP, battery_v: batV, created_at: new Date(now).toISOString(),
          },
        });
      });
    } else {
      const cooledIds = getUniqueBatches(rows).filter(P.isCooledBatch);
      cooledIds.forEach((bid, idx) => {
        const bRows = rows.filter((r) => String(r.batch_id) === String(bid));
        const ctx = buildContextFromRows(rows, bid, bRows.length - 1);
        const wKey = `Real Data::${idx}`;
        crates.push({
          crate_id: `Crate ${String(idx + 1).padStart(2, '0')}`,
          crop_short: 'Banana',
          weight_kg: appState.farmerCustomWeight[wKey] ?? 7.5,
          preset_key: P.BANANA_KEY,
          intake_mode: null,
          orig_idx: idx,
          ctx,
        });
      });
    }

    // Append farmer-created crates ("+ New Batch")
    const addedList = appState.farmerAddedCrates[appState.farmerPageMode] || [];
    const now = Date.now();
    addedList.forEach((entry) => {
      const idx = crates.length;
      const cid = `Crate ${String(idx + 1).padStart(2, '0')}`;
      const isDayOld = entry.intake_mode === 'day_old';
      const t = isDayOld ? 24.8 : 23.2, rh = isDayOld ? 85.0 : 87.0, gas = isDayOld ? 215.0 : 120.0;
      const th = isDayOld ? 740.0 : 60.0, rem = isDayOld ? 56.0 : 84.0;
      for (let k = 0; k < 6; k++) {
        const frac = k / 5;
        activeRows.push({
          batch_id: entry.batch_id, temp: +(t + 0.5 * (1 - frac)).toFixed(2), rh: +(rh - 1.2 * (1 - frac)).toFixed(1),
          gas: +(gas * (0.85 + 0.15 * frac)).toFixed(1), thermal_hours: +(th * (0.8 + 0.2 * frac)).toFixed(1),
          remaining_hours: +(rem + 1.5 * (1 - frac)).toFixed(1),
          created_at: new Date(now - 10 * (5 - k) * 60000).toISOString(),
        });
      }
      const wKey = `${appState.farmerPageMode}::${idx}`;
      crates.push({
        crate_id: cid, crop_short: entry.fruit || 'Banana',
        weight_kg: appState.farmerCustomWeight[wKey] ?? entry.weight_kg,
        preset_key: P.BANANA_KEY, intake_mode: entry.intake_mode, orig_idx: idx,
        ctx: {
          batch: entry.batch_id, step: 0, max_step: 10, temp: t, rh, gas, thermal: th, pred_rem: rem,
          grade: P.classifyGrade(rem), water_pct: isDayOld ? 96 : 100, scrubber_pct: isDayOld ? 98 : 100,
          ambient: appState.ambientRef, solar_charging: null, battery_pct: null, battery_v: null,
          created_at: entry.created_at || new Date(now).toISOString(),
        },
      });
    });

    return { crates, activeRows };
  }

  // =========================================================================
  // 5. ZERO-RELOAD PERSISTENT 3D VIEWPORT MANAGER (absolute overlay — NEVER reloads iframe!)
  // =========================================================================
  let _active3dMount = null;

  function syncVault3DPosition() {
    const shell = document.querySelector('.app-shell');
    const protoFrame = document.getElementById('vault3dProtoFrame');
    const commFrame = document.getElementById('vault3dCommFrame');
    if (!shell || !protoFrame || !commFrame) return;

    if (!_active3dMount) {
      protoFrame.style.visibility = 'hidden';
      protoFrame.style.pointerEvents = 'none';
      commFrame.style.visibility = 'hidden';
      commFrame.style.pointerEvents = 'none';
      return;
    }

    const slot = document.getElementById(_active3dMount.slotId);
    if (!slot) return;
    const isMob = window.innerWidth <= 1024;
    let dynH;
    if (_active3dMount.slotId === 'mgmt3dSlot') {
      if (isMob) {
        dynH = Math.round(Math.min(420, Math.max(300, window.innerWidth * 0.84)));
      } else {
        const ctrlCard = document.getElementById('mgmtControlCard');
        if (ctrlCard) {
          const measured = Math.round(ctrlCard.getBoundingClientRect().height);
          // Subtract 2px for .mgmt-3d-shell top+bottom 1px border so outer edges align pixel-for-pixel
          dynH = measured >= 360 ? measured - 2 : 554;
        } else {
          dynH = 554;
        }
      }
    } else {
      dynH = window.innerWidth <= 640 ? Math.round(Math.min(280, Math.max(236, window.innerWidth * 0.64))) : 246;
    }
    _active3dMount.heightPx = dynH;
    slot.style.height = `${dynH}px`;
    slot.style.minHeight = '0';

    const sr = shell.getBoundingClientRect();
    const tr = slot.getBoundingClientRect();
    const activeFrame = _active3dMount.boxMode === 'commercial' ? commFrame : protoFrame;
    const otherFrame = _active3dMount.boxMode === 'commercial' ? protoFrame : commFrame;

    otherFrame.style.visibility = 'hidden';
    otherFrame.style.pointerEvents = 'none';

    activeFrame.style.left = `${tr.left - sr.left}px`;
    activeFrame.style.top = `${tr.top - sr.top}px`;
    activeFrame.style.width = `${tr.width}px`;
    activeFrame.style.height = `${_active3dMount.heightPx}px`;
    activeFrame.style.visibility = 'visible';
    const allow3dPointer = (_active3dMount.slotId === 'mgmt3dSlot' && isMob) ? appState.mobile3dUnlocked : true;
    activeFrame.style.pointerEvents = allow3dPointer ? 'auto' : 'none';
  }

  function mountVault3D(slotId, boxMode, heightPx, payload) {
    _active3dMount = { slotId, boxMode, heightPx, payload };
    const activeFrame = document.getElementById(boxMode === 'commercial' ? 'vault3dCommFrame' : 'vault3dProtoFrame');
    if (activeFrame && !activeFrame.getAttribute('src') && activeFrame.dataset.src) {
      activeFrame.setAttribute('src', activeFrame.dataset.src);
    }
    syncVault3DPosition();
    requestAnimationFrame(syncVault3DPosition);
    setTimeout(syncVault3DPosition, 120);

    const sendUpdate = () => {
      try {
        activeFrame?.contentWindow?.postMessage({ type: 'agrocool_update', payload }, '*');
      } catch (_) {}
    };
    sendUpdate();
    setTimeout(sendUpdate, 180);
    if (activeFrame && !activeFrame.dataset.loadHooked) {
      activeFrame.dataset.loadHooked = '1';
      activeFrame.addEventListener('load', () => {
        if (_active3dMount) {
          try { activeFrame.contentWindow?.postMessage({ type: 'agrocool_update', payload: _active3dMount.payload }, '*'); } catch (_) {}
        }
      });
    }
  }

  function parkAllVault3D() {
    _active3dMount = null;
    syncVault3DPosition();
  }

  // =========================================================================
  // 6. SPRING PILL NAVBAR & COMMAND PALETTE
  // =========================================================================
  function syncSpringPill(trackId, pillId, activeSel) {
    const track = document.getElementById(trackId);
    const pill = document.getElementById(pillId);
    if (!track || !pill) return;
    const act = track.querySelector(activeSel);
    if (!act) return;
    const tr = track.getBoundingClientRect();
    const ar = act.getBoundingClientRect();
    if (!ar.width) return;
    pill.style.width = `${ar.width}px`;
    pill.style.transform = `translateX(${ar.left - tr.left + track.scrollLeft - 4}px)`;
  }

  function syncNavbar() {
    const isMgmt = appState.viewMode === 'management';
    document.body.classList.toggle('mode-farmer', !isMgmt);
    document.getElementById('agSubnavRow').classList.toggle('hidden', !isMgmt);

    document.querySelectorAll('#agModeTrack .mode-item').forEach((b) => {
      b.classList.toggle('active', b.dataset.mode === appState.viewMode);
    });
    document.querySelectorAll('#agNavTrack .nav-item').forEach((b) => {
      b.classList.toggle('active', b.dataset.nav === appState.activeNav);
    });
    requestAnimationFrame(() => {
      syncSpringPill('agModeTrack', 'agModePill', '.mode-item.active');
      if (isMgmt) syncSpringPill('agNavTrack', 'agNavPill', '.nav-item.active');
    });
  }

  // =========================================================================
  // 7. PLOTLY HELPER (exact 1:1 style with ui/interactions.py style_plotly)
  // =========================================================================
  function plotChart(elId, traces, layoutOverrides = {}) {
    const el = document.getElementById(elId);
    if (!el || typeof Plotly === 'undefined') return;
    const base = {
      template: 'plotly_white',
      font: { family: 'Plus Jakarta Sans, sans-serif', color: '#334155', size: 12 },
      paper_bgcolor: '#FFFFFF',
      plot_bgcolor: '#FFFFFF',
      margin: { l: 56, r: 18, t: 48, b: 56 },
      showlegend: true,
      hoverlabel: { namelength: -1 },
      legend: { orientation: 'h', yanchor: 'bottom', y: 1.04, xanchor: 'left', x: 0, font: { size: 12 } },
      xaxis: { gridcolor: '#E2E8E4', zeroline: false, automargin: true, tickfont: { size: 11.5 }, fixedrange: true },
      yaxis: { gridcolor: '#E2E8E4', zeroline: false, automargin: true, tickfont: { size: 11.5 }, fixedrange: true },
    };
    const merged = Object.assign({}, base, layoutOverrides);
    merged.xaxis = Object.assign({}, base.xaxis, layoutOverrides.xaxis || {});
    merged.yaxis = Object.assign({}, base.yaxis, layoutOverrides.yaxis || {});
    merged.margin = Object.assign({}, base.margin, layoutOverrides.margin || {});
    merged.hoverlabel = Object.assign({}, base.hoverlabel, layoutOverrides.hoverlabel || {});
    Plotly.react(el, traces, merged, { displayModeBar: false, responsive: true, scrollZoom: false });
  }

  // =========================================================================
  // 8. FARMER MODE RENDERER (1:1 with render_farmer_overview)
  // =========================================================================
  function renderFarmerMode() {
    const root = document.getElementById('appRoot');
    const rows = getActiveRows();
    const isDemo = appState.farmerPageMode === 'Demo Data';
    const { crates, activeRows } = buildFarmerCrates(rows);
    const salesKey = isDemo ? 'farmerDemoSales' : 'farmerSales';
    const emptyKey = isDemo ? 'farmerDemoEmptyCrates' : 'farmerEmptyCrates';

    if (!crates.length) {
      parkAllVault3D();
    root.innerHTML = `<div class="preview-banner"><div><span class="preview-banner-pill">No Cooled Crates</span> <span class="preview-banner-txt">No cooled AgroCool vault batches found in the active dataset. Switch to Management Mode or click Demo.</span></div></div>`;
      return;
    }

    const nUrgent = crates.filter((c) => c.ctx.grade === 'C' || c.ctx.grade === 'D').length;
    const nSoon = crates.filter((c) => c.ctx.grade === 'B').length;
    const nFresh = crates.filter((c) => c.ctx.grade === 'A').length;

    let visible = crates;
    if (appState.farmerGradeFilter === 'urgent') visible = crates.filter((c) => c.ctx.grade === 'C' || c.ctx.grade === 'D');
    else if (appState.farmerGradeFilter === 'soon') visible = crates.filter((c) => c.ctx.grade === 'B');
    else if (appState.farmerGradeFilter === 'fresh') visible = crates.filter((c) => c.ctx.grade === 'A');
    if (!visible.length) visible = crates;

    if (!visible.some((c) => c.orig_idx === appState.farmerCrateIdx)) {
      appState.farmerCrateIdx = visible[0].orig_idx;
    }
    const sel = crates[appState.farmerCrateIdx] || crates[0];
    const activeIdx = sel.orig_idx;
    const ctx = sel.ctx;
    const crateIsEmpty = Boolean(appState[emptyKey][activeIdx]);

    const previewOn = isDemo && appState.farmerGradePreviewOn;
    const dispRem = previewOn ? Number(appState.farmerGradePreviewRemH) : Number(ctx.pred_rem);
    const grade = P.classifyGrade(dispRem);
    const gtGreen = P.FARMER_GRADE_THEMES.A;
    const gtAct = P.FARMER_GRADE_THEMES[grade] || gtGreen;

    const fanOv = appState.farmerFanOverride[activeIdx] || 'Auto';
    const pumpOv = appState.farmerPumpOverride[activeIdx] || 'Auto';
    const isManual = fanOv !== 'Auto' || pumpOv !== 'Auto';

    const cons = P.computeConsumableEstimates(ctx, appState.farmerWaterRefilledAt[activeIdx], appState.farmerScrubberReplacedAt[activeIdx]);
    const ctxLive = Object.assign({}, ctx, { water_pct: cons.water_pct, scrubber_pct: cons.scrubber_pct, pred_rem: dispRem, grade });

    const preset = getAllCropPresets()[sel.preset_key] || P.BUILTIN_CROP_PRESETS.Banana;
    const farmerRoi = P.computeRoiMetrics({
      produce_kg_per_batch: sel.weight_kg,
      batches_per_month: appState.roiBatchesMo,
      spoil_no_cool: preset.spoilage_ambient / 100,
      spoil_cool: preset.spoilage_agrocool / 100,
      p_normal: preset.price_rm_kg,
      distress_bonus: preset.distress_bonus,
      capex: appState.roiCapex,
      kmno4_cost: appState.roiKmno4Cost,
      kmno4_life_batches: appState.roiKmno4Life,
      cellulose_cost: appState.roiCelluloseCost,
      cellulose_life_months: appState.roiCelluloseLifeMo,
      coir_cost: appState.roiCoirCost,
      coir_life_months: appState.roiCoirLifeMo,
      battery_cost: appState.roiBatteryCost,
      battery_life_months: appState.roiBatteryLifeMo,
      grade,
    });

    // Top banner (Demo Data or Preview Data)
    let bannerHtml = '';
    if (isDemo) {
      bannerHtml = `<div class="preview-banner">
        <div style="display:flex; align-items:center; flex-wrap:wrap; gap:10px;">
          <span class="preview-banner-pill">Demo Data</span>
          <span class="preview-banner-txt">Interactive 4-crate showcase (Grades A–D) with sample earnings. Click Live Data for real Supabase telemetry.</span>
        </div>
      </div>`;
    } else if (appState.isPreviewData) {
      bannerHtml = `<div class="preview-banner">
        <div style="display:flex; align-items:center; flex-wrap:wrap; gap:10px;">
          <span class="preview-banner-pill">Preview Data (Not Live)</span>
          <span class="preview-banner-txt">No real trial rows found in Supabase yet. Displaying local placeholder data for UI testing — automatically switches to live data once ESP32 uploads begin.</span>
        </div>
      </div>`;
    }

    // Filter row + Demo/Live switch
    const filterDefs = [
      ['all', `All (${crates.length})`, ''],
      ['urgent', `Urgent (${nUrgent})`, 'urgent-pill'],
      ['soon', `Sell Soon (${nSoon})`, ''],
      ['fresh', `Fresh (${nFresh})`, ''],
    ];
    const filterPillsHtml = filterDefs.map(([k, lbl, cls]) =>
      `<button type="button" class="cf-pill ${cls} ${appState.farmerGradeFilter === k ? 'active' : ''}" data-action="farmer-filter" data-val="${k}">${lbl}</button>`
    ).join('');

    const demoControlsHtml = isDemo ? `
      <div class="popover-wrap auto-w">
        <button type="button" class="btn btn-pill" data-pop="popDemoRefresh">Live Refresh ▾</button>
        <div class="popover-body" id="popDemoRefresh">
          <div style="font-weight:800; font-size:0.88rem; margin-bottom:10px;">Live Refresh</div>
          <label class="toggle-row" style="margin-bottom:10px;">
            <input type="checkbox" class="toggle-input" id="fDemoAutoRef" ${appState.liveAutoRefresh ? 'checked' : ''} />
            <span class="toggle-switch"></span>
            <span>Auto-refresh</span>
          </label>
          <label class="field-label">Interval</label>
          <select class="select-field" id="fDemoInterval" ${appState.liveAutoRefresh ? '' : 'disabled'} style="margin-bottom:10px;">
            ${['3s', '15s', '30s'].map((iv) => `<option value="${iv}" ${appState.liveRefreshInterval === iv ? 'selected' : ''}>${iv}</option>`).join('')}
          </select>
          <button type="button" class="btn" style="width:100%; margin-bottom:10px;" data-action="manual-refresh">Refresh</button>
          <div style="border-top:1px solid #E2E8E4; margin:10px 0; padding-top:10px; font-weight:800; font-size:0.88rem;">Grade Preview</div>
          <label class="toggle-row" style="margin-bottom:10px;">
            <input type="checkbox" class="toggle-input" id="fGradePrevOn" ${appState.farmerGradePreviewOn ? 'checked' : ''} />
            <span class="toggle-switch"></span>
            <span>Enable Grade Preview</span>
          </label>
          <label class="field-label">Remaining shelf-life hours: <strong class="mono">${appState.farmerGradePreviewRemH.toFixed(1)} h</strong></label>
          <input type="range" class="range-slider" id="fGradePrevSlider" min="0" max="80" step="0.5" value="${appState.farmerGradePreviewRemH}" ${appState.farmerGradePreviewOn ? '' : 'disabled'} />
          <div style="display:grid; grid-template-columns:repeat(4,1fr); gap:6px; margin-top:8px;">
            <button type="button" class="btn" style="min-height:32px; padding:0;" data-action="gp-jump" data-val="64">A</button>
            <button type="button" class="btn" style="min-height:32px; padding:0;" data-action="gp-jump" data-val="34">B</button>
            <button type="button" class="btn" style="min-height:32px; padding:0;" data-action="gp-jump" data-val="14">C</button>
            <button type="button" class="btn" style="min-height:32px; padding:0;" data-action="gp-jump" data-val="4">D</button>
          </div>
        </div>
      </div>
      <button type="button" class="btn btn-pill" data-action="switch-farmer-mode" data-val="Real Data">Live Data</button>
    ` : `<button type="button" class="btn btn-pill" data-action="switch-farmer-mode" data-val="Demo Data">Demo</button>`;

    // Crate strip card
    const stripStatusTxt = isDemo ? `Demo showcase · ${crates.length} crates` : (appState.isPreviewData ? fmtAgo(ctx.created_at) : `Live · ${fmtAgo(ctx.created_at)}`);
    const stripDotCol = isDemo || !appState.isPreviewData ? '#15803D' : '#64748B';
    const stripBg = isDemo || !appState.isPreviewData ? '#F0FDF4' : '#F8FAF9';
    const stripFg = isDemo || !appState.isPreviewData ? '#166534' : '#475569';
    const stripBd = isDemo || !appState.isPreviewData ? '#BBF7D0' : '#E2E8E4';
    const crateCropLine = crateIsEmpty ? 'Crate empty' : `${sel.crop_short} · ${sel.weight_kg.toFixed(1)} kg`;
    const nextNum = crates.length + 1;
    const addedCount = (appState.farmerAddedCrates[appState.farmerPageMode] || []).length;

    // Multi-crate switcher
    const multiCrateHtml = visible.length > 1 ? `<div class="crate-strip">${visible.map((it) => {
      const g = it.ctx.grade;
      const gt = P.FARMER_GRADE_THEMES[g] || gtGreen;
      const isAct = it.orig_idx === activeIdx;
      return `<div class="crate-card" data-action="select-crate" data-val="${it.orig_idx}" style="${isAct ? `border:2px solid ${gtAct.primary}; background:${gtAct.tint};` : ''}">
        <div><div class="crate-id">${esc(it.crate_id)}</div><div class="crate-crop">${esc(it.crop_short)} · ${it.weight_kg.toFixed(1)} kg</div></div>
        <span class="crate-pill" style="background:${gt.tint}; color:${gt.text}; border:1px solid ${gt.border};">Grade ${g} · ${Math.round(it.ctx.pred_rem)}h</span>
      </div>`;
    }).join('')}</div>` : '';

    // Microclimate tiles + sparklines
    const t = ctx.temp, rh = ctx.rh;
    const [tWord, tCls] = t <= 26.5 ? ['Cool', 'badge-green'] : (t <= 29.0 ? ['Warm', 'badge-amber'] : ['Hot', 'badge-red']);
    const [rhWord, rhCls] = rh < 80 ? ['Dry', 'badge-amber'] : (rh <= 92 ? ['Optimal', 'badge-green'] : ['Humid', 'badge-red']);
    const bRows = activeRows.filter((r) => String(r.batch_id) === String(ctx.batch));
    const tempSpark = renderSparklineSvg(bRows.map((r) => r.temp), 22, 25, t <= 26.5 ? '#15803D' : (t <= 29 ? '#D97706' : '#DC2626'));
    const rhSpark = renderSparklineSvg(bRows.map((r) => r.rh), 80, 92, rh >= 80 && rh <= 92 ? '#0F766E' : '#D97706');

    // Primary Decision Hero
    const cd = P.gradeCountdown(dispRem, grade);
    const shortAction = { A: 'Sell at Grade A · Safe to hold', B: 'Dispatch soon · Local market', C: 'Sell today · Urgent', D: 'Sort out & clear' }[grade] || 'Sell at Grade A · Safe to hold';
    const ledPulse = { A: 'crate-led-green', B: 'crate-led-amber', C: 'crate-led-amber', D: 'crate-led-red' }[grade] || 'crate-led-green';
    const ctrlBadge = isManual
      ? `<span class="intake-badge" style="background:#FEF3C7; color:#92400E; border:1px solid #FDE68A;">Fan: ${esc(fanOv)} · Pump: ${esc(pumpOv)}</span>`
      : `<span class="intake-badge" style="background:${gtAct.tint}; color:${gtAct.text}; border:1px solid ${gtAct.border};">Control: Auto</span>`;
    const intakeBadge = sel.intake_mode === 'day_old'
      ? `<span class="intake-badge" style="background:#FEF3C7; color:#92400E; border:1px solid #FDE68A;">Intake: 1-Day Old (+740 °C·h)</span>`
      : (sel.intake_mode === 'fresh' ? `<span class="intake-badge" style="background:${gtAct.tint}; color:${gtAct.text}; border:1px solid ${gtAct.border};">Intake: Freshly Picked</span>` : '');

    // Maintenance & Battery 6-month cycle
    const maintStatus = P.nextAction(ctxLive);
    const maintOk = maintStatus.startsWith('All good');
    const wCol = cons.water_pct < 10 ? '#DC2626' : (cons.water_pct < 25 ? '#D97706' : gtGreen.primary);
    const sCol = cons.scrubber_pct < 10 ? '#DC2626' : (cons.scrubber_pct < 25 ? '#D97706' : gtGreen.accent);
    const battCycleDays = 180;
    const battRepAt = appState.farmerBatteryReplacedAt[activeIdx];
    const battElapsed = battRepAt ? Math.max(0, (Date.now() - Date.parse(battRepAt)) / 86400000) : (isDemo ? (ctx.step || 0) * 0.5 : 0);
    const battDaysLeft = Math.max(0, battCycleDays - battElapsed);
    const battPct = Math.round(Math.max(0, Math.min(100, (battDaysLeft / battCycleDays) * 100)));
    const bCol = battPct < 10 ? '#DC2626' : (battPct < 25 ? '#D97706' : gtGreen.primary);

    // Solar Power card
    const solChg = ctx.solar_charging;
    const solHdr = solChg === true
      ? ['Solar ON · Charging', gtGreen.tint, gtGreen.text, gtGreen.border, 'ON', gtGreen.text, 'Charging battery', gtGreen.text]
      : (solChg === false
        ? ['Solar OFF · On battery', '#FEF3C7', '#92400E', '#FDE68A', 'OFF', '#92400E', 'Not charging', '#64748B']
        : ['Standby · Sensor pending', '#F1F5F9', '#475569', '#CBD5E1', 'Waiting for sensor', '#64748B', 'Waiting for sensor', '#64748B']);

    // Est. Crate Value & Net Gain
    const netGain = farmerRoi.net_protected_gain_batch;
    const openVal = Math.max(0, farmerRoi.open_crate_rev_batch);
    const agroVal = Math.max(0, farmerRoi.est_crate_value_batch);
    const maxBar = Math.max(openVal, agroVal, 1);
    const openBarPct = Math.round((openVal / maxBar) * 100);
    const agroBarPct = Math.round((agroVal / maxBar) * 100);
    const telSrc = isDemo ? 'Demo showcase dataset' : (appState.isPreviewData ? 'Local preview dataset (awaiting ESP32 Supabase)' : (appState.dataSource === 'Upload file' ? 'Uploaded CSV/JSON trial file' : 'Live Supabase (public.readings)'));

    // Earnings
    const salesList = appState[salesKey] || [];
    const totalEarned = salesList.reduce((s, r) => s + Number(r.amount_rm || 0), 0);
    const salesRowsHtml = salesList.length ? `<div style="font-size:13px; font-weight:700; color:#334155; margin:14px 0 6px; padding-top:10px; border-top:1px solid #E2E8E4;">Sales log</div>` +
      salesList.slice().reverse().map((rec, revI) => {
        const origI = salesList.length - 1 - revI;
        return `<div class="sales-log-row">
          <div style="font-size:13px; color:#0F172A;">
            <span style="color:#475569;">${fmtDateShort(rec.sold_at)}</span> ·
            <span>${Number(rec.weight_kg).toFixed(1)} kg</span> ·
            <strong class="mono">RM ${Number(rec.amount_rm).toFixed(2)}</strong>
          </div>
          <div style="display:flex; gap:2px;">
            <button type="button" class="btn btn-icon" title="Edit amount" data-action="edit-sale" data-val="${origI}">${SVG.edit}</button>
            <button type="button" class="btn btn-icon danger" title="Delete record" data-action="del-sale" data-val="${origI}">${SVG.trash}</button>
          </div>
        </div>`;
      }).join('') : '';

    const fanPctNum = fanOv === 'Auto' ? 60 : parseInt(String(fanOv).replace('%', ''), 10) || 0;
    const espPayload = JSON.stringify({
      crate_id: sel.crate_id, batch_id: ctx.batch, mode: isManual ? 'manual' : 'ml_auto',
      fan_pct: fanOv === 'Auto' ? 'auto' : fanPctNum,
      pump_state: pumpOv.toLowerCase().replace(' ', '_'),
      solar_charging: solChg, battery_pct: ctx.battery_pct,
      updated_at: appState.farmerPumpLastPulseAt[activeIdx] || new Date().toTimeString().slice(0, 8),
    }, null, 2);

    // Park 3D iframe BEFORE replacing root.innerHTML so it is NEVER destroyed!
    parkAllVault3D();

    // Bluetooth Relay Button (Farmer Mode — persists when switching to Management Mode)
    const bleSupported = typeof navigator !== 'undefined' && Boolean(navigator.bluetooth);
    let bleBtnHtml = '';
    if (!bleSupported) {
      bleBtnHtml = `<button type="button" class="btn btn-ble" disabled title="Web Bluetooth is not available in this browser">${SVG.bluetooth}<span>Connect Bluetooth</span></button>`;
    } else if (appState.bleStatus === 'connecting') {
      bleBtnHtml = `<button type="button" class="btn btn-ble connecting" disabled>${SVG.bluetooth}<span>Connecting...</span></button>`;
    } else if (appState.bleStatus === 'connected' || appState.isBleActive) {
      const devLbl = appState.bleDeviceName ? ` (${esc(appState.bleDeviceName)})` : '';
      bleBtnHtml = `<button type="button" class="btn btn-ble connected" data-action="ble-disconnect" title="Click to disconnect BLE${devLbl}">${SVG.bluetooth}<span>BLE Connected · Disconnect</span></button>`;
    } else {
      bleBtnHtml = `<button type="button" class="btn btn-ble" data-action="ble-connect">${SVG.bluetooth}<span>Connect Bluetooth</span></button>`;
    }

    const bleUnsupportedNoteHtml = !bleSupported
      ? `<div class="ble-unsupported-note">Live cloud view active. To broadcast via BLE on iPhone, open in Bluefy.</div>`
      : '';

    const latestCloud = appState.rawBleReading || appState.syncedReading;
    const outerTempDisp = latestCloud?.temp_out != null && Number.isFinite(Number(latestCloud.temp_out)) ? Number(latestCloud.temp_out) : appState.ambientRef;
    const outerRhDisp = latestCloud?.rh_out != null && Number.isFinite(Number(latestCloud.rh_out)) ? Number(latestCloud.rh_out) : appState.ambientRh;
    const batPctDisp = latestCloud?.battery_pct != null && Number.isFinite(Number(latestCloud.battery_pct)) ? Number(latestCloud.battery_pct).toFixed(0) : battPct;
    const batVDisp = latestCloud?.battery_v != null && Number.isFinite(Number(latestCloud.battery_v)) ? ` (${Number(latestCloud.battery_v).toFixed(2)}V)` : '';
    const solarDisp = Boolean(latestCloud?.solar_charging);
    root.innerHTML = `
      ${bannerHtml}
      <div class="farmer-filter-row">
        <div class="crate-filter-pills">${filterPillsHtml}</div>
        <div style="display:flex; align-items:center; gap:8px; flex-wrap:wrap;">${bleBtnHtml}${demoControlsHtml}</div>
      </div>
      ${bleUnsupportedNoteHtml}

      <div class="farmer-crate-strip-card">
        <div>
          <div class="crate-id">${esc(sel.crate_id)} · ${esc(ctx.batch)}</div>
          <div class="crate-crop" style="font-size:1.05rem;">${esc(crateCropLine)}</div>
        </div>
        <div style="display:flex; align-items:center; gap:10px; flex-wrap:wrap;">
          <span class="crate-pill" style="display:inline-flex; align-items:center; gap:7px; background:${stripBg}; color:${stripFg}; border:1px solid ${stripBd};">
            <span class="${!isDemo && !appState.isPreviewData ? 'live-dot-pulse' : ''}" style="width:7px; height:7px; border-radius:50%; background:${stripDotCol}; display:inline-block;"></span>
            ${esc(stripStatusTxt)}
          </span>
          <div class="popover-wrap auto-w">
            <button type="button" class="btn btn-primary" data-pop="popNewBatch">+ New Batch</button>
            <div class="popover-body" id="popNewBatch">
              <div style="font-weight:800; font-size:0.9rem; margin-bottom:4px;">Add Crate ${String(nextNum).padStart(2, '0')} · New Batch</div>
              <div style="font-size:12px; color:#475569; margin-bottom:10px;">Creates a new crate box with initial simulated sensor readings.</div>
              <label class="field-label">Fruit</label>
              <input type="text" class="input-field" id="nbFruit" value="Banana" style="margin-bottom:8px;" />
              <label class="field-label">Weight (kg)</label>
              <input type="number" class="input-field" id="nbWeight" value="7.5" min="0.1" max="50" step="0.5" style="margin-bottom:10px;" />
              <label class="field-label">Produce condition at intake</label>
              <label style="display:flex; align-items:center; gap:6px; font-size:12.5px; margin-bottom:5px; cursor:pointer;">
                <input type="radio" name="nbIntake" value="fresh" checked /> Freshly Picked — starts at 0 °C·h
              </label>
              <label style="display:flex; align-items:center; gap:6px; font-size:12.5px; margin-bottom:12px; cursor:pointer;">
                <input type="radio" name="nbIntake" value="day_old" /> 1-Day Old — ~24 h ambient exposure, +740 °C·h
              </label>
              <button type="button" class="btn btn-primary" style="width:100%;" data-action="confirm-new-batch">Confirm &amp; Start Batch</button>
              ${addedCount ? `<button type="button" class="btn" style="width:100%; margin-top:6px;" data-action="clear-added-crates">Remove Added Crates</button>` : ''}
            </div>
          </div>
        </div>
      </div>

      ${multiCrateHtml}

      <div class="farmer-hero-grid">
        <div class="farmer-snapshot-card">
          <div id="farmer3dSlot" style="width:100%; min-height:246px;"></div>
          <div class="micro-tiles">
            <div class="micro-tile">
              <div style="font-size:0.75rem; font-weight:800; text-transform:uppercase; letter-spacing:.05em; color:#334155;">Inner Temp</div>
              <div class="micro-tile-val">${t.toFixed(1)}°C</div>
              <div style="display:flex; align-items:center; justify-content:space-between; gap:6px;">
                <span class="kpi-badge ${tCls}">${tWord}</span>${tempSpark}
              </div>
              <div class="mono" style="font-size:11px; color:#64748B; margin-top:4px;">Outer: ${outerTempDisp.toFixed(1)}°C</div>
            </div>
            <div class="micro-tile">
              <div style="font-size:0.75rem; font-weight:800; text-transform:uppercase; letter-spacing:.05em; color:#334155;">Inner Humidity</div>
              <div class="micro-tile-val">${rh.toFixed(0)}% <span style="font-family:'Plus Jakarta Sans',sans-serif; font-size:0.95rem; font-weight:700; color:#475569;">RH</span></div>
              <div style="display:flex; align-items:center; justify-content:space-between; gap:6px;">
                <span class="kpi-badge ${rhCls}">${rhWord}</span>${rhSpark}
              </div>
              <div class="mono" style="font-size:11px; color:#64748B; margin-top:4px;">Outer: ${outerRhDisp.toFixed(0)}% RH</div>
            </div>
          </div>
          <div class="mono" style="display:flex; flex-wrap:wrap; gap:8px; justify-content:space-between; margin-top:8px; padding:7px 10px; border-radius:10px; background:#F8FAF9; border:1px solid #E2E8E4; font-size:11.5px; color:#334155;">
            <span>Gas: <strong>${Math.round(ctx.gas)} ppm</strong></span>
            <span>Thermal: <strong>${ctx.thermal.toFixed(1)} °C·h</strong></span>
            <span>Battery: <strong>${batPctDisp}%${batVDisp}</strong></span>
            <span>Solar: <strong style="color:${solarDisp ? '#15803D' : '#64748B'};">${solarDisp ? 'Charging' : 'Standby'}</strong></span>
          </div>
        </div>

        <div class="farmer-decision-card" style="border-color:${gtAct.primary};">
          <div>
            <div style="height:3px; border-radius:3px; background:${gtAct.primary}; margin-bottom:10px;"></div>
            <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
              <div class="farmer-eyebrow">Primary Decision</div>
              <div style="display:flex; align-items:center; flex-wrap:wrap; gap:6px;">
                <span class="led-pill"><span class="led-dot ${ledPulse}" style="background:${gtAct.primary};"></span>Crate light</span>
                ${previewOn ? `<span class="intake-badge" style="background:${gtAct.tint}; color:${gtAct.text}; border:1px solid ${gtAct.border};">Grade Preview Active</span>` : ''}
                ${ctrlBadge}${intakeBadge}
                ${previewOn ? `<button type="button" class="btn btn-amber-pill" data-action="exit-grade-preview">Exit Preview</button>` : (isManual ? `<button type="button" class="btn btn-amber-pill" data-action="reset-ml-auto">Reset to Auto</button>` : '')}
              </div>
            </div>
          </div>

          ${crateIsEmpty ? `
            <div style="padding:26px 4px 18px;">
              <div style="font-size:26px; font-weight:700; color:#0F172A; line-height:1.25;">Crate is empty. Start a new batch when you are ready to load.</div>
              <div style="font-size:13px; color:#475569; margin-top:10px;">Use the green + New Batch button above to begin tracking a new harvest.</div>
            </div>
          ` : `
            <div class="decision-main-row">
              <div style="min-width:0;">
                <div class="decision-headline">${shortAction}</div>
                <div style="display:flex; align-items:baseline; gap:5px; margin-top:6px;">
                  <span class="mono decision-hrs-num">~${Math.round(Math.max(0, dispRem))}</span>
                  <span class="decision-hrs-unit">hrs left</span>
                </div>
              </div>
              ${renderGradeRingSvg(grade, dispRem, cd.next, cd.hours)}
            </div>
            ${renderBananaRipenessStrip(grade)}
          `}
        </div>
      </div>

      <div class="farmer-bottom-grid">
        <!-- Card 1: Control Panel (balanced 2-row actuator tiles + clean status/reset footer) -->
        <div class="farmer-bento-card">
          <div>
            <div style="display:flex; justify-content:space-between; align-items:center; gap:8px; flex-wrap:wrap;">
              <div class="farmer-eyebrow">Control Panel</div>
              <span style="font-size:12.5px; font-weight:700; padding:2px 9px; border-radius:999px; background:${isManual ? '#FEF3C7' : gtGreen.tint}; color:${isManual ? '#92400E' : gtGreen.text}; border:1px solid ${isManual ? '#FDE68A' : gtGreen.border};">${isManual ? 'Manual override active' : 'Crate is looking after itself'}</span>
            </div>

            <div class="bento-item-stack">
              <!-- Fan Row Tile -->
              <div class="bento-row-tile">
                <div class="bento-row-left">
                  <div class="bento-row-ico ${fanOv !== 'Auto' || P.computeGasPurgeActive(ctx.gas) ? 'active-amber' : 'active-green'}">${SVG.fan}</div>
                  <div>
                    <div class="bento-row-title">Fan</div>
                    <div class="bento-row-sub" id="farmerFanRowSub">${fanOv === 'Auto' ? (P.computeGasPurgeActive(ctx.gas) ? `Gas purge · ${latestCloud?.fan_duty_pct ?? P.computeFanDutyPct(t, rh, ctx.gas)}%` : `Auto · ${latestCloud?.fan_duty_pct ?? P.computeFanDutyPct(t, rh, ctx.gas)}%`) : `${esc(fanOv)} · Manual`}</div>
                  </div>
                </div>
                <div class="popover-wrap auto-w">
                  <button type="button" class="btn btn-tonal" style="min-height:34px; padding:0 12px;" data-pop="popFanCtrl">Fan Control ▾</button>
                  <div class="popover-body drop-up" id="popFanCtrl">
                    <div style="font-weight:800; font-size:0.86rem; margin-bottom:8px;">Fan Control: <span class="mono" id="fanBackupHdr">${fanOv === 'Auto' ? 'Auto' : `Manual (${esc(fanOv)})`}</span></div>
                    <div style="display:flex; gap:14px; margin-bottom:10px; font-size:13px; font-weight:600;">
                      <label style="cursor:pointer; display:inline-flex; align-items:center; gap:5px;"><input type="radio" name="fanMode" value="Auto" ${fanOv === 'Auto' ? 'checked' : ''} /> Auto</label>
                      <label style="cursor:pointer; display:inline-flex; align-items:center; gap:5px;"><input type="radio" name="fanMode" value="Manual" ${fanOv !== 'Auto' ? 'checked' : ''} /> Manual</label>
                    </div>
                    <label class="field-label">Fan speed (%): <strong class="mono" id="fanManualSliderVal">${fanPctNum}%</strong></label>
                    <input type="range" class="range-slider" id="fanManualSlider" min="0" max="100" step="1" value="${fanPctNum}" style="touch-action:pan-y; width:100%;" ${fanOv === 'Auto' ? 'disabled' : ''} />
                    <div id="fanManualStatusTxt" style="font-size:12px; color:#475569; margin-top:6px;">${fanOv === 'Auto' ? 'Managed automatically by ESP32 ML.' : `Fan locked to ${fanPctNum}%. Freshness monitoring continues.`}</div>
                  </div>
                </div>
              </div>

              <!-- Water Pump Row Tile -->
              <div class="bento-row-tile">
                <div class="bento-row-left">
                  <div class="bento-row-ico ${pumpOv === 'Auto' ? 'active-green' : 'active-amber'}">${SVG.droplet}</div>
                  <div>
                    <div class="bento-row-title">Water Pump</div>
                    <div class="bento-row-sub" id="farmerPumpRowSub">${pumpOv === 'Auto' ? `Auto · ${(latestCloud?.pump_on ?? P.computePumpOn(t, rh, false)) ? 'ON' : 'Standby'}` : (pumpOv === 'Pump ON' ? 'ON · Manual' : 'OFF · Manual')}</div>
                  </div>
                </div>
                <div class="popover-wrap auto-w">
                  <button type="button" class="btn btn-tonal" style="min-height:34px; padding:0 12px;" data-pop="popPumpCtrl">${pumpOv === 'Pump ON' && rh > 92 ? 'Pump Control ! ▾' : 'Pump Control ▾'}</button>
                  <div class="popover-body drop-up" id="popPumpCtrl">
                    <div style="font-weight:800; font-size:0.86rem; margin-bottom:8px;">Pump Control: <span class="mono" id="pumpBackupHdr">${esc(pumpOv)}</span></div>
                    <div style="display:flex; gap:10px; margin-bottom:10px; font-size:12.5px; font-weight:600; flex-wrap:wrap;">
                      ${['Auto', 'Pump ON', 'Pump OFF'].map((opt) => `<label style="cursor:pointer; display:inline-flex; align-items:center; gap:4px;"><input type="radio" name="pumpMode" value="${opt}" ${pumpOv === opt ? 'checked' : ''} /> ${opt}</label>`).join('')}
                    </div>
                    <button type="button" class="btn" style="width:100%; margin-bottom:8px;" data-action="pump-30s">Pump 30s</button>
                    <div style="font-size:12px; color:#475569;">Pump guardrail triggers automatically above 92% RH.</div>
                  </div>
                </div>
              </div>

              ${pumpOv === 'Pump ON' && rh > 92 ? `<div style="font-size:12px; font-weight:700; color:#92400E; background:#FEF3C7; border:1px solid #FDE68A; border-radius:8px; padding:6px 10px;">RH &gt;92% — prolonged pumping may cause condensation.</div>` : ''}
              <div id="bleAckLiveBadge" class="mono" style="display:${appState.esp32Ack ? 'inline-flex' : 'none'}; align-items:center; gap:6px; font-size:11.5px; font-weight:700; color:#166534; background:#DCFCE7; border:1px solid #86EFAC; border-radius:8px; padding:5px 9px;">
                ${appState.esp32Ack ? `ACK ✓ Fan ${esc(appState.esp32Ack.fan_mode)} (${appState.esp32Ack.fan_duty_pct ?? '--'}%) · Pump ${esc(appState.esp32Ack.pump_mode)} (${appState.esp32Ack.pump_on ? 'ON' : 'OFF'})` : ''}
              </div>
            </div>
          </div>
          <div class="farmer-bento-foot" style="display:flex; flex-direction:column; gap:6px;">
            <div style="display:flex; gap:6px; width:100%;">
              <button type="button" class="btn" style="flex:1; border-radius:999px; font-size:12px; background:${isManual ? '#FEF3C7' : '#F0FDF4'}; color:${isManual ? '#92400E' : '#166534'}; border-color:${isManual ? '#FCD34D' : '#86EFAC'};" data-action="reset-ml-auto">Return to Auto ML</button>
              <button type="button" class="btn" style="flex:1; border-radius:999px; font-size:12px;" data-action="reset-thermal-hours">Reset Thermal Hrs</button>
            </div>
            <div class="bento-foot-status">
              <span style="display:inline-flex; align-items:center; gap:7px;"><span style="width:7px; height:7px; border-radius:50%; background:#15803D; display:inline-block;"></span>Auto guardrail active</span>
              <span class="mono" style="font-size:11.5px; color:#64748B;">RH ≤ 92%</span>
            </div>
          </div>
        </div>

        <!-- Card 2: Maintenance (matched bento tile style) -->
        <div class="farmer-bento-card">
          <div>
            <div style="display:flex; justify-content:space-between; align-items:center; gap:6px; flex-wrap:wrap;">
              <div class="farmer-eyebrow" style="display:flex; align-items:center;">Maintenance<span class="est-pill">Est.</span></div>
              <span style="font-size:12.5px; font-weight:700; padding:2px 9px; border-radius:999px; background:${maintOk ? gtGreen.tint : '#FEF3C7'}; color:${maintOk ? gtGreen.text : '#92400E'}; border:1px solid ${maintOk ? gtGreen.border : '#FDE68A'};">${esc(maintStatus)}</span>
            </div>
            <div class="bento-item-stack">
              <div class="bento-solar-tile">
                <div style="display:flex; align-items:center; justify-content:space-between; gap:8px;">
                  <div class="bento-row-left">
                    <div class="bento-row-ico ${cons.water_pct < 25 ? 'active-amber' : 'active-green'}" style="width:30px; height:30px;">${SVG.droplet}</div>
                    <div class="bento-row-title">Water tank</div>
                  </div>
                  <span class="mono" style="font-size:12.5px; font-weight:700; color:${cons.water_pct < 10 ? '#DC2626' : (cons.water_pct < 25 ? '#92400E' : gtGreen.text)};">${cons.water_pct}% · ~${cons.water_days_left.toFixed(1)} d</span>
                </div>
                <div class="care-track" style="height:7px;">
                  <div class="care-fill" style="width:${cons.water_pct}%; background:${wCol};"></div>
                </div>
              </div>

              <div class="bento-solar-tile">
                <div style="display:flex; align-items:center; justify-content:space-between; gap:8px;">
                  <div class="bento-row-left">
                    <div class="bento-row-ico ${battPct < 25 ? 'active-amber' : 'active-green'}" style="width:30px; height:30px;">${SVG.battery}</div>
                    <div class="bento-row-title">Battery</div>
                  </div>
                  <span class="mono" style="font-size:12.5px; font-weight:700; color:${battPct < 10 ? '#DC2626' : (battPct < 25 ? '#92400E' : gtGreen.text)};">${battPct}% · ~${battDaysLeft.toFixed(0)} d</span>
                </div>
                <div class="care-track" style="height:7px;">
                  <div class="care-fill" style="width:${battPct}%; background:${bCol};"></div>
                </div>
              </div>
            </div>
          </div>
          <div class="farmer-bento-foot">
            <div class="popover-wrap">
              <button type="button" class="btn btn-tonal" data-pop="popMaint">Maintenance ▾</button>
              <div class="popover-body drop-up" id="popMaint">
                <div style="font-weight:800; font-size:0.86rem; margin-bottom:8px;">${esc(sel.crate_id)} · Maintenance Resets</div>
                <button type="button" class="btn" style="width:100%; margin-bottom:6px;" data-action="maint-reset" data-val="water">Refilled Water</button>
                <button type="button" class="btn" style="width:100%; margin-bottom:6px;" data-action="maint-reset" data-val="battery">Replaced Battery</button>
                <div style="font-size:12px; color:#475569;">Resets the data-driven estimate timer (Water &amp; battery cycle).</div>
              </div>
            </div>
          </div>
        </div>

        <!-- Card 3: Solar Power (crisp telemetry tiles + battery charge bar) -->
        <div class="farmer-bento-card">
          <div>
            <div style="display:flex; justify-content:space-between; align-items:center; gap:6px; flex-wrap:wrap;">
              <div class="farmer-eyebrow">Solar Power</div>
              <span style="font-size:12.5px; font-weight:700; padding:2px 9px; border-radius:999px; background:${solHdr[1]}; color:${solHdr[2]}; border:1px solid ${solHdr[3]};">${solHdr[0]}</span>
            </div>

            <div class="bento-item-stack">
              <div class="bento-row-tile">
                <div class="bento-row-left">
                  <div class="bento-row-ico ${solChg === true ? 'active-green' : (solChg === false ? 'active-amber' : '')}">${SVG.sun}</div>
                  <div>
                    <div class="bento-row-title">Solar panel</div>
                    <div class="bento-row-sub" style="color:${solHdr[5]};">${solHdr[4]}</div>
                  </div>
                </div>
                <span style="font-size:11.5px; font-weight:700; color:${solHdr[7]};">${solHdr[6]}</span>
              </div>

              <div class="bento-solar-tile">
                <div style="display:flex; align-items:center; justify-content:space-between; gap:8px;">
                  <div class="bento-row-left">
                    <div class="bento-row-ico ${ctx.battery_pct != null ? (ctx.battery_pct < 25 ? 'active-amber' : 'active-green') : ''}" style="width:30px; height:30px;">${SVG.battery}</div>
                    <div class="bento-row-title">Battery charge</div>
                  </div>
                  <span class="mono" style="font-size:12.5px; font-weight:700; color:${ctx.battery_pct != null ? '#0F172A' : '#64748B'};">
                    ${ctx.battery_pct != null ? `${Math.round(ctx.battery_pct)}%${ctx.battery_v != null ? ` · ${Number(ctx.battery_v).toFixed(1)} V` : ''}` : '-- % · Standby'}
                  </span>
                </div>
                <div class="care-track" style="height:7px;">
                  <div class="care-fill" style="width:${ctx.battery_pct != null ? Math.round(ctx.battery_pct) : 0}%; background:${ctx.battery_pct != null && ctx.battery_pct < 20 ? '#DC2626' : (ctx.battery_pct != null && ctx.battery_pct < 35 ? '#D97706' : gtGreen.primary)};"></div>
                </div>
              </div>
            </div>
          </div>
          <div class="farmer-bento-foot">
            <div class="popover-wrap">
              <button type="button" class="btn btn-tonal" data-pop="popEspPayload">ESP32 Payload ▾</button>
              <div class="popover-body drop-up" id="popEspPayload">
                <pre class="mono" style="font-size:11.5px; background:#F8FAFC; border:1px solid #E2E8E4; border-radius:10px; padding:10px; overflow-x:auto; margin:0 0 8px;">${esc(espPayload)}</pre>
                <div style="font-size:12px; color:#475569;">UI preview — connect Supabase device_commands for two-way remote actuation.</div>
              </div>
            </div>
          </div>
        </div>
      </div>

      <!-- Full-width EST. CRATE VALUE & NET GAIN -->
      <div class="farmer-full-card">
        <div style="display:flex; justify-content:space-between; align-items:center; gap:8px;">
          <div class="farmer-eyebrow">Est. Crate Value &amp; Net Gain</div>
          <button type="button" class="btn btn-help-circle" data-action="open-farmer-roi-modal" title="View full ROI formula">?</button>
        </div>
        ${crateIsEmpty ? `
          <div class="mono" style="font-size:2rem; font-weight:800; color:#475569; margin-top:6px;">--</div>
          <div style="font-size:13px; color:#475569; margin-top:4px;">No active batch in crate</div>
        ` : `
          <div class="roi-val-grid">
            <div>
              <div class="mono" style="font-size:2.15rem; font-weight:800; color:#0F172A; line-height:1.08;">RM ${agroVal.toFixed(2)}</div>
              <div style="display:inline-block; margin-top:8px; padding:8px 12px; border-radius:12px; max-width:100%; line-height:1.35; font-size:13px; font-weight:700; background:${netGain >= 0 ? gtGreen.tint : '#FEE2E2'}; color:${netGain >= 0 ? gtGreen.text : '#B91C1C'}; border:1px solid ${netGain >= 0 ? gtGreen.border : '#FCA5A5'};">
                ${netGain >= 0 ? '+' : '-'}RM ${Math.abs(netGain).toFixed(2)} net vs ambient (RM ${farmerRoi.gross_benefit_batch.toFixed(2)} − RM ${farmerRoi.opex_per_batch.toFixed(2)} OPEX)
              </div>
            </div>
            <div class="roi-bars-col">
              <div>
                <div style="display:flex; justify-content:space-between; font-size:13px; font-weight:700; color:#475569; margin-bottom:4px;"><span>Ambient</span><span class="mono">RM ${openVal.toFixed(2)}</span></div>
                <div class="care-track"><div class="care-fill" style="width:${openBarPct}%; background:#CBD5E1;"></div></div>
              </div>
              <div>
                <div style="display:flex; justify-content:space-between; font-size:13px; font-weight:700; color:${gtGreen.text}; margin-bottom:4px;"><span>AgroCool</span><span class="mono">RM ${agroVal.toFixed(2)}</span></div>
                <div class="care-track"><div class="care-fill" style="width:${agroBarPct}%; background:${gtGreen.primary};"></div></div>
              </div>
            </div>
          </div>
        `}
        <div style="font-size:13px; color:#64748B; margin-top:12px; padding-top:8px; border-top:1px solid #EEF2EF; line-height:1.45;">
          Data source: FAMA Malaysia price reference · ${esc(preset.fama_range)}
        </div>
      </div>

      <!-- Full-width EARNINGS Card -->
      <div class="farmer-full-card">
        <div class="farmer-eyebrow" style="margin-bottom:10px;">Earnings</div>
        <div class="earnings-grid">
          <div>
            <div style="font-size:13px; font-weight:700; text-transform:uppercase; letter-spacing:.06em; color:#475569;">Total Earned</div>
            <div class="mono" style="font-size:2.1rem; font-weight:800; color:#0F172A; line-height:1.1; margin-top:4px;">RM ${totalEarned.toLocaleString('en-MY', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</div>
            <div style="font-size:13px; color:#475569; margin:4px 0 14px;">from ${salesList.length} ${salesList.length === 1 ? 'batch' : 'batches'}</div>
            <button type="button" class="btn" style="width:100%;" data-action="open-mark-sold" ${crateIsEmpty ? 'disabled' : ''}>Mark batch as sold</button>
            ${crateIsEmpty ? `<div style="font-size:12px; color:#64748B; margin-top:4px;">No active batch</div>` : ''}
            ${salesRowsHtml}
          </div>
          <div>
            ${salesList.length
              ? `<div id="farmerEarningsChart" style="width:100%; height:225px;"></div>`
              : `<div style="height:175px; display:flex; align-items:center; justify-content:center; background:#F8FAF9; border:1px dashed #CBD5E1; border-radius:12px; color:#475569; font-size:14px; font-weight:600; text-align:center; padding:16px;">No sales yet. Your earnings will appear here.</div>`}
            ${isDemo || appState.isPreviewData ? `<div style="font-size:12px; color:#64748B; margin-top:6px;">Preview data</div>` : ''}
          </div>
        </div>
      </div>
    `;

    // Mount persistent 3D prototype viewer in compact mode (zero-reset!)
    mountVault3D('farmer3dSlot', 'prototype', 246, {
      temp_now: ctxLive.temp, rh_now: ctxLive.rh, gas_now: ctxLive.gas, pred_rem: dispRem, grade,
      water_pct: cons.water_pct, scrubber_pct: cons.scrubber_pct,
      selected_batch: `${sel.crate_id} · ${sel.crop_short}`,
      ambient_temp: appState.ambientRef, supply_temp: Math.max(18, ctxLive.temp - 1.2),
      work_split_pct: appState.protoWorkSplit, scrubber_on: false, scrubber_mode: 'fan_purge', scrubber_gas_reduction_pct: Math.round(P.computeGasPurgeActive(ctxLive.gas) ? 35 : 14),
      viewer_mode: 'farmer_compact', ui_mode: 'farmer', show_ambient: false,
    });

    // Plot Earnings chart if sales exist
    if (salesList.length) {
      const labels = salesList.map((s, i) => `#${i + 1} · ${s.batch_id}`);
      const amounts = salesList.map((s) => Number(s.amount_rm));
      let running = 0;
      const cum = amounts.map((v) => (running += v));
      plotChart('farmerEarningsChart', [
        { type: 'bar', x: labels, y: amounts, name: 'Batch sale (RM)', marker: { color: '#15803D' }, text: amounts.map((v) => `RM ${v.toFixed(2)}`), textposition: 'outside', cliponaxis: false },
        { type: 'scatter', x: labels, y: cum, name: 'Cumulative (RM)', mode: 'lines+markers', line: { color: '#0F766E', width: 2.5 }, marker: { size: 7, color: '#0F766E' } },
      ], {
        height: 220, margin: { l: 50, r: 16, t: 34, b: 36 },
        yaxis: { range: [0, Math.max(...cum, 10) * 1.25], tickprefix: 'RM ', gridcolor: '#EEF2EF' },
        xaxis: { showgrid: false },
      });
    }

    bindFarmerInteractiveInputs(sel, farmerRoi, salesKey, emptyKey);
  }

  function bindFarmerInteractiveInputs(sel, farmerRoi, salesKey, emptyKey) {
    const activeIdx = sel.orig_idx;
    document.getElementById('fDemoAutoRef')?.addEventListener('change', (e) => {
      appState.liveAutoRefresh = e.target.checked;
      renderAll();
    });
    document.getElementById('fDemoInterval')?.addEventListener('change', (e) => {
      appState.liveRefreshInterval = e.target.value;
      renderAll();
    });
    document.getElementById('fGradePrevOn')?.addEventListener('change', (e) => {
      appState.farmerGradePreviewOn = e.target.checked;
      renderAll();
    });
    document.getElementById('fGradePrevSlider')?.addEventListener('input', (e) => {
      appState.farmerGradePreviewRemH = Number(e.target.value);
      renderAll();
    });
    const fanSlider = document.getElementById('fanManualSlider');
    const sendFanDebounced = (pct, immediate = false) => {
      if (bleFanThrottleTimer) { clearTimeout(bleFanThrottleTimer); bleFanThrottleTimer = null; }
      if (immediate) {
        sendBleCommand({ fan_duty_pct: pct });
      } else {
        bleFanThrottleTimer = setTimeout(() => {
          bleFanThrottleTimer = null;
          sendBleCommand({ fan_duty_pct: pct });
        }, 140);
      }
    };

    document.querySelectorAll('input[name="fanMode"]').forEach((r) => {
      r.addEventListener('change', () => {
        const isAuto = r.value === 'Auto';
        const curPct = fanSlider ? Number(fanSlider.value) : 60;
        appState.farmerFanOverride[activeIdx] = isAuto ? 'Auto' : `${curPct}%`;
        appState.esp32FanMode = isAuto ? 'auto' : 'manual';
        appState.protoMlEcoFan = isAuto;
        if (!isAuto) appState.protoFanSpeed = curPct;

        // Update popover controls IN PLACE (never close popover or destroy slider on phone!)
        if (fanSlider) fanSlider.disabled = isAuto;
        const hdr = document.getElementById('fanBackupHdr');
        if (hdr) hdr.textContent = isAuto ? 'Auto' : `Manual (${curPct}%)`;
        const st = document.getElementById('fanManualStatusTxt');
        if (st) st.textContent = isAuto ? 'Managed automatically by ESP32 ML.' : `Fan locked to ${curPct}%. Freshness monitoring continues.`;
        const sub = document.getElementById('farmerFanRowSub');
        if (sub) sub.textContent = isAuto ? `Auto · ${appState.rawBleReading?.fan_duty_pct ?? curPct}%` : `${curPct}% · Manual`;

        sendBleCommand(isAuto ? { fan_auto: true } : { fan_duty_pct: curPct });
      });
    });

    if (fanSlider) {
      const startDrag = () => { appState._isDraggingSlider = true; };
      const endDrag = () => {
        appState._isDraggingSlider = false;
        const pct = Math.max(0, Math.min(100, Math.round(Number(fanSlider.value))));
        appState.farmerFanOverride[activeIdx] = `${pct}%`;
        appState.protoMlEcoFan = false;
        appState.protoFanSpeed = pct;
        sendFanDebounced(pct, true);
      };
      fanSlider.addEventListener('pointerdown', startDrag);
      fanSlider.addEventListener('touchstart', startDrag, { passive: true });
      fanSlider.addEventListener('pointerup', endDrag);
      fanSlider.addEventListener('touchend', endDrag);
      fanSlider.addEventListener('change', endDrag);
      fanSlider.addEventListener('input', (e) => {
        const pct = Math.max(0, Math.min(100, Math.round(Number(e.target.value))));
        appState.farmerFanOverride[activeIdx] = `${pct}%`;
        appState.protoMlEcoFan = false;
        appState.protoFanSpeed = pct;
        // Pure in-place DOM update -> 60 FPS smooth dragging on mobile!
        const valEl = document.getElementById('fanManualSliderVal');
        if (valEl) valEl.textContent = `${pct}%`;
        const hdr = document.getElementById('fanBackupHdr');
        if (hdr) hdr.textContent = `Manual (${pct}%)`;
        const st = document.getElementById('fanManualStatusTxt');
        if (st) st.textContent = `Fan locked to ${pct}%. Freshness monitoring continues.`;
        const sub = document.getElementById('farmerFanRowSub');
        if (sub) sub.textContent = `${pct}% · Manual`;
        sendFanDebounced(pct, false);
      });
    }

    document.querySelectorAll('input[name="pumpMode"]').forEach((r) => {
      r.addEventListener('change', () => {
        const modeVal = r.value;
        appState.farmerPumpOverride[activeIdx] = modeVal;
        const isAuto = modeVal === 'Auto';
        appState.esp32PumpMode = isAuto ? 'auto' : 'manual';
        appState.protoMlAuto = isAuto;
        if (!isAuto) appState.protoPumpOnMin = modeVal === 'Pump ON' ? 2 : 0;

        // Update in place (keep popover open on mobile!)
        const hdr = document.getElementById('pumpBackupHdr');
        if (hdr) hdr.textContent = modeVal;
        const sub = document.getElementById('farmerPumpRowSub');
        if (sub) sub.textContent = isAuto ? `Auto · ${(appState.rawBleReading?.pump_on ? 'ON' : 'Standby')}` : (modeVal === 'Pump ON' ? 'ON · Manual' : 'OFF · Manual');

        sendBleCommand(isAuto ? { pump_auto: true } : { pump_on: modeVal === 'Pump ON' });
      });
    });

    // Save current context for modal buttons
    appState._activeFarmerSel = sel;
    appState._activeFarmerRoi = farmerRoi;
    appState._activeSalesKey = salesKey;
    appState._activeEmptyKey = emptyKey;
  }

  // =========================================================================
  // 9. MANAGEMENT MODE RENDERERS (Overview, Trends, ROI, Edge-AI & Hardware)
  // =========================================================================
  function getMgmtContext() {
    const rows = getActiveRows();
    const batches = getUniqueBatches(rows);
    if (!appState.selBatch || !batches.includes(appState.selBatch)) {
      appState.selBatch = batches[0] || null;
      const bLen = rows.filter((r) => String(r.batch_id) === String(appState.selBatch)).length;
      appState.selStep = Math.max(0, bLen - 1);
    }
    const bRows = rows.filter((r) => String(r.batch_id) === String(appState.selBatch));
    const maxIdx = Math.max(0, bRows.length - 1);
    appState.selStep = Math.min(Math.max(0, appState.selStep), maxIdx);
    const ctx = appState.selBatch ? buildContextFromRows(rows, appState.selBatch, appState.selStep) : null;
    return { rows, batches, maxIdx, ctx };
  }

  function renderMgmtInputStrip(rows, batches, maxIdx) {
    const nCooled = batches.filter(P.isCooledBatch).length;
    const nCtrl = batches.length - nCooled;
    const timeStr = appState.lastCheckedAt.toTimeString().slice(0, 5);
    const liveLbl = appState.liveAutoRefresh ? `Live check ${appState.liveRefreshInterval} · ${timeStr}` : `Live check off · ${timeStr}`;

    let statusLeft = '';
    if (appState.dataSource === 'Live (Supabase)') {
      if (appState.isPreviewData) {
        statusLeft = `<span class="kpi-badge badge-amber">Preview data</span><span>All <strong>${batches.length}</strong> batches (${nCooled} cooled + ${nCtrl} control) · ${rows.length} readings</span>`;
      } else {
        statusLeft = `<span class="kpi-badge badge-green">Live Supabase</span><span>All <strong>${batches.length}</strong> batches (${nCooled} cooled + ${nCtrl} control) · ${rows.length} readings</span>`;
      }
    } else {
      const nFiles = appState.uploadedFiles.length;
      statusLeft = rows.length
        ? `<span class="kpi-badge badge-teal">Uploaded ${nFiles > 1 ? `files (${nFiles})` : 'file'}</span><span>${nFiles === 1 ? `${esc(appState.uploadedFiles[0].name)} · ` : ''}${batches.length} batch${batches.length === 1 ? '' : 'es'} · ${rows.length} readings</span>`
        : `<span class="kpi-badge badge-slate">No file uploaded</span><span>Click Add File below to load one or more .csv / .json trial files.</span>`;
    }

    return `<div class="mgmt-inputstrip">
      <div class="mgmt-strip-grid">
        <div>
          <label class="field-label">Dataset</label>
          <select class="select-field" id="mDatasetSel">
            <option value="Live (Supabase)" ${appState.dataSource === 'Live (Supabase)' ? 'selected' : ''}>Live (Supabase)</option>
            <option value="Upload file" ${appState.dataSource === 'Upload file' ? 'selected' : ''}>Upload file</option>
          </select>
        </div>
        <div>
          <label class="field-label">Crate / Batch</label>
          <select class="select-field" id="mBatchSel" ${batches.length ? '' : 'disabled'}>
            ${batches.length ? batches.map((b) => `<option value="${esc(b)}" ${b === appState.selBatch ? 'selected' : ''}>${esc(P.formatBatchLabel(b))}</option>`).join('') : '<option>No batches available</option>'}
          </select>
        </div>
        <div>
          <label class="field-label">Time in storage (reading #): <strong class="mono">${appState.selStep} / ${maxIdx}</strong></label>
          <input type="range" class="range-slider" id="mStepSlider" min="0" max="${Math.max(1, maxIdx)}" step="1" value="${appState.selStep}" ${maxIdx < 1 ? 'disabled' : ''} />
        </div>
        <div class="popover-wrap">
          <button type="button" class="btn btn-strip" style="width:100%;" data-pop="popSimWeather">Simulate Weather · ${appState.ambientRef.toFixed(0)}°C / ${appState.ambientRh.toFixed(0)}% ▾</button>
          <div class="popover-body" id="popSimWeather">
            <span class="kpi-badge badge-green" style="margin-bottom:6px;">M-Cycle What-If Simulation</span>
            <div style="font-size:12px; color:#475569; margin-bottom:10px; line-height:1.4;">Assumed ambient air entering the cooler — used for M-Cycle physics modeling only (does not edit live Supabase readings).</div>
            <button type="button" class="btn" style="width:100%; margin-bottom:6px;" data-action="weather-preset" data-t="33" data-rh="65">Typical Afternoon (33°C / 65%)</button>
            <button type="button" class="btn" style="width:100%; margin-bottom:6px;" data-action="weather-preset" data-t="37" data-rh="55">Peak Heatwave (37°C / 55%)</button>
            <button type="button" class="btn" style="width:100%; margin-bottom:10px;" data-action="weather-preset" data-t="27" data-rh="90">Rainy / High Humidity (27°C / 90%)</button>
            <div class="grid-2" style="gap:8px;">
              <div><label class="field-label">Outside temp (°C)</label><input type="number" class="input-field" id="mAmbTempIn" min="25" max="42" step="0.5" value="${appState.ambientRef}" /></div>
              <div><label class="field-label">Outside RH (%)</label><input type="number" class="input-field" id="mAmbRhIn" min="40" max="95" step="1" value="${appState.ambientRh}" /></div>
            </div>
          </div>
        </div>
        <div>
          <button type="button" class="btn btn-strip" style="width:100%;" data-action="reset-demo" title="Reset demo state (default batch, 33 °C ambient, Overview)">↺ Reset</button>
        </div>
      </div>

      <div class="mgmt-status-line">
        <div style="display:flex; align-items:center; gap:8px; flex-wrap:wrap; font-size:12.5px; color:#475569;">${statusLeft}</div>
        ${appState.dataSource === 'Live (Supabase)' ? `
          <div style="display:flex; align-items:center; gap:6px;">
            <div class="popover-wrap auto-w">
              <button type="button" class="btn btn-strip mgmt-live-chk-lbl" style="min-height:32px; height:32px; font-size:12px;" data-pop="popMgmtLiveChk">${liveLbl} ▾</button>
              <div class="popover-body" id="popMgmtLiveChk">
                <label class="toggle-row" style="margin-bottom:10px;">
                  <input type="checkbox" class="toggle-input" id="mAutoRefTog" ${appState.liveAutoRefresh ? 'checked' : ''} />
                  <span class="toggle-switch"></span><span>Auto-refresh</span>
                </label>
                <label class="field-label">Interval</label>
                <select class="select-field" id="mAutoRefIv" ${appState.liveAutoRefresh ? '' : 'disabled'}>
                  ${['3s', '15s', '30s'].map((iv) => `<option value="${iv}" ${appState.liveRefreshInterval === iv ? 'selected' : ''}>${iv}</option>`).join('')}
                </select>
              </div>
            </div>
            <button type="button" class="btn btn-icon" title="Refresh live readings now" data-action="manual-refresh">${SVG.refresh}</button>
          </div>
        ` : ''}
      </div>
      ${appState.dataSource === 'Upload file' ? `
      <div style="margin-top:8px; display:flex; align-items:center; gap:8px; flex-wrap:wrap;">
        <label for="mFileUpload" class="btn btn-primary" style="min-height:34px; padding:0 14px; font-size:12.5px; cursor:pointer; display:inline-flex; align-items:center; gap:6px;">+ Add File</label>
        <input type="file" id="mFileUpload" accept=".csv,.json" multiple style="display:none;" />
        ${appState.uploadedFiles.length ? appState.uploadedFiles.map((f, idx) => `
          <span style="display:inline-flex; align-items:center; gap:6px; padding:4px 10px; border-radius:999px; background:#F0FDF4; border:1px solid #86EFAC; color:#166534; font-size:12px; font-weight:600;">
            <span>${esc(f.name)} <span style="color:#475569; font-weight:500;">(${f.rows.length})</span></span>
            <button type="button" data-action="remove-uploaded-file" data-val="${idx}" title="Remove ${esc(f.name)}" style="border:none; background:transparent; color:#166534; font-weight:800; cursor:pointer; padding:0 2px; line-height:1; font-size:13px;">×</button>
          </span>
        `).join('') : '<span style="font-size:12px; color:#64748B;">Accepts one or more .csv / .json trial logs</span>'}
        ${appState.uploadedFiles.length > 1 ? `<button type="button" class="btn" data-action="clear-uploaded-files" style="min-height:30px; padding:0 10px; font-size:12px; color:#DC2626; border-color:#FECACA; background:#FEF2F2;">Clear all</button>` : ''}
      </div>` : ''}
    </div>`;
  }

  function renderMgmtHeadlineStrip(ctx) {
    const mlFan = P.computeFanDutyPct(appState.ambientRef, appState.ambientRh, ctx ? ctx.gas : 160);
    const fanSpd = appState.protoMlEcoFan ? mlFan : appState.protoFanSpeed;
    const cfg = P.makePrototypeConfig({
      ambient_temp_c: appState.ambientRef, ambient_rh_pct: appState.ambientRh,
      work_split_pct: appState.protoWorkSplit, fan_speed_pct: fanSpd,
      baseline_gas_ppm: ctx ? ctx.gas : 160,
    });
    const sim = P.solveMCycleSimulation(cfg);
    const imp = P.estimateVsOpenCrate(P.ESP32_WEIGHTS, ctx || { temp: 23.4, rh: 87, gas: 160, thermal: 200, ambient: appState.ambientRef }, sim, cfg, {
      roi_batch_kg: appState.roiBatchKg, roi_batches_mo: appState.roiBatchesMo,
      roi_spoil_amb: appState.roiSpoilAmb, roi_spoil_cool: appState.roiSpoilCool,
    });
    const roiM = P.computeRoiMetrics({
      produce_kg_per_batch: appState.roiBatchKg, batches_per_month: appState.roiBatchesMo,
      spoil_no_cool: appState.roiSpoilAmb / 100, spoil_cool: appState.roiSpoilCool / 100,
      p_normal: appState.roiPNormal, distress_bonus: appState.roiDistressBonus, capex: appState.roiCapex,
      kmno4_cost: appState.roiKmno4Cost, kmno4_life_batches: appState.roiKmno4Life,
      cellulose_cost: appState.roiCelluloseCost, cellulose_life_months: appState.roiCelluloseLifeMo,
      coir_cost: appState.roiCoirCost, coir_life_months: appState.roiCoirLifeMo,
      battery_cost: appState.roiBatteryCost, battery_life_months: appState.roiBatteryLifeMo,
    });
    const pbStr = fmtMonths(roiM.payback_months);
    const dataTag = appState.isPreviewData ? 'Preview · Sim' : 'Simulated';

    return `<div class="mgmt-headline-grid">
      <div class="mgmt-headline-card">
        <div class="mgmt-headline-lbl"><span>Cooler vs ambient</span><span class="kpi-badge badge-amber">${dataTag}</span></div>
        <div class="mgmt-headline-val">−${imp.cooler.toFixed(1)} °C</div>
        <div class="mgmt-headline-sub">Box ${sim.t_chamber_c.toFixed(1)} °C vs ${appState.ambientRef.toFixed(0)} °C outside</div>
      </div>
      <div class="mgmt-headline-card teal">
        <div class="mgmt-headline-lbl"><span>Extra shelf life</span><span class="kpi-badge badge-teal">${dataTag}</span></div>
        <div class="mgmt-headline-val">+${imp.gain_h.toFixed(1)} h</div>
        <div class="mgmt-headline-sub">AgroCool vs open crate</div>
      </div>
      <div class="mgmt-headline-card">
        <div class="mgmt-headline-lbl"><span>Payback period</span><span class="kpi-badge badge-amber">Assumed ROI</span></div>
        <div class="mgmt-headline-val">${pbStr}</div>
        <div class="mgmt-headline-sub">At RM ${roiM.capex.toFixed(2)} unit CAPEX</div>
      </div>
      <div class="mgmt-headline-card teal">
        <div class="mgmt-headline-lbl"><span>Net benefit / year</span><span class="kpi-badge badge-green">After OPEX</span></div>
        <div class="mgmt-headline-val">RM ${Math.round(roiM.annual_net_benefit).toLocaleString('en-MY')}/yr</div>
        <div class="mgmt-headline-sub">RM ${roiM.net_benefit_mo.toFixed(2)}/month net gain</div>
      </div>
    </div>`;
  }

  function renderPhysicsKpisHtml(sim, ctx) {
    const elapsedH = ctx.thermal / Math.max(ctx.temp, 1);
    const simRem = P.predictHours(P.ESP32_WEIGHTS, sim.t_chamber_c, sim.rh_chamber_pct, sim.eff_gas_ppm, sim.t_chamber_c * elapsedH);
    const unscrubRem = P.predictHours(P.ESP32_WEIGHTS, sim.t_chamber_c, sim.rh_chamber_pct, ctx.gas, sim.t_chamber_c * elapsedH);
    const scrubGainH = Math.max(0, simRem - unscrubRem);
    const simGrade = P.classifyGrade(simRem);
    const tCls = sim.t_chamber_c <= 26.5 ? 'badge-green' : (sim.t_chamber_c <= 29.0 ? 'badge-amber' : 'badge-red');
    const rhOk = sim.rh_chamber_pct >= 80 && sim.rh_chamber_pct <= 92;

    const dropBox = Math.max(0, sim.t_amb_c - sim.t_chamber_c);
    const boxBadge = sim.t_chamber_c <= sim.t_amb_c
      ? `↓ ${dropBox.toFixed(1)} °C cooler than ${sim.t_amb_c.toFixed(0)} °C outside`
      : `↑ ${(sim.t_chamber_c - sim.t_amb_c).toFixed(1)} °C above ${sim.t_amb_c.toFixed(0)} °C outside`;

    const dropSup = Math.max(0, sim.t_amb_c - sim.t_supply_c);
    const pastWb = sim.t_wb_c - sim.t_supply_c;
    const supBadge = pastWb > 0.05
      ? `↓ ${dropSup.toFixed(1)} °C drop · ${pastWb.toFixed(1)} °C past fan limit`
      : `↓ ${dropSup.toFixed(1)} °C drop · Normal evaporative cooling range`;

    const span = Math.max(0.5, sim.t_amb_c - sim.t_dp_c);
    const wbPct = Math.min(90, Math.max(10, ((sim.t_amb_c - sim.t_wb_c) / span) * 100));
    const supPct = Math.min(98, Math.max(2, ((sim.t_amb_c - sim.t_supply_c) / span) * 100));
    const dotCol = pastWb > 0.05 ? '#15803D' : '#0F766E';
    const coolBar = `<div class="cool-scale-wrap">
      <div class="cool-scale-bar">
        <div class="cool-scale-wb" style="left:${wbPct.toFixed(1)}%;"></div>
        <div class="cool-scale-dot" style="left:${supPct.toFixed(1)}%; background:${dotCol};"></div>
      </div>
      <div class="cool-scale-labels">
        <span>Out ${sim.t_amb_c.toFixed(0)}°</span>
        <span>Normal ${sim.t_wb_c.toFixed(1)}°</span>
        <span style="color:${dotCol};">Cooler ${sim.t_supply_c.toFixed(1)}°</span>
        <span>Limit ${sim.t_dp_c.toFixed(1)}°</span>
      </div>
    </div>`;

    const cards = [
      kpiCardHtml({
        label: 'Predicted box temp', valueHtml: `${sim.t_chamber_c.toFixed(1)} °C`,
        badgeText: boxBadge, badgeCls: tCls, icon: SVG.thermometer, iconBg: '#CCFBF1',
        tooltip: `Modeled steady-state chamber air temperature under Simulate Weather (${sim.t_amb_c.toFixed(1)} °C / ${sim.rh_amb_pct.toFixed(0)}% RH). Distinct from raw live ESP32 readings.`,
        subtitleHtml: 'Simulated air temperature around produce',
      }),
      kpiCardHtml({
        label: 'Cold air from cooler', valueHtml: `${sim.t_supply_c.toFixed(1)} °C`,
        badgeText: supBadge, badgeCls: 'badge-teal', icon: SVG.wind, iconBg: '#CCFBF1',
        tooltip: `Wet-bulb (WB ${sim.t_wb_c.toFixed(1)}°C): normal evaporative limit. Dew-point (DP ${sim.t_dp_c.toFixed(1)}°C): physical condensation limit. ε_wb = ${(sim.eps_wb * 100).toFixed(0)}%.`,
        extraHtml: coolBar,
      }),
      kpiCardHtml({
        label: 'Humidity & freshness', valueHtml: `${sim.rh_chamber_pct.toFixed(1)}% RH`,
        badgeText: `Grade ${simGrade} · ${simRem.toFixed(1)} h left`,
        badgeCls: rhOk && simGrade === 'A' ? 'badge-green' : 'badge-amber',
        icon: SVG.leaf, iconBg: '#DCFCE7',
        tooltip: `Edge-AI Ridge shelf-life prediction using simulated chamber temp (${sim.t_chamber_c.toFixed(1)}°C), RH (${sim.rh_chamber_pct.toFixed(1)}%), and active fan gas-purge ventilation (${ctx.gas.toFixed(0)}→${sim.eff_gas_ppm.toFixed(0)} ppm).`,
        subtitleHtml: P.computeGasPurgeActive(ctx.gas)
          ? `Active fan gas-purge: <strong>Purging</strong> (≥250 ppm → fan boosted)`
          : `Active fan gas-purge: <strong>Standby</strong> (optimal cooling)`,
      }),
      kpiCardHtml({
        label: 'Cooling & consumables',
        valueHtml: `${sim.q_cooling_w.toFixed(1)} W<span class="kpi-value-tag">net cooling</span>`,
        badgeHtml: `<div class="kpi-pill-row"><span class="kpi-badge badge-teal">Tank ${ctx.water_pct}% est.</span><span class="kpi-badge ${P.computeGasPurgeActive(ctx.gas) ? 'badge-amber' : 'badge-green'}">Fan purge: ${P.computeGasPurgeActive(ctx.gas) ? 'Active' : 'Standby'}</span></div>`,
        icon: SVG.droplet, iconBg: '#DCFCE7',
        tooltip: `Net sensible cooling delivered to produce chamber: ${sim.q_cooling_w.toFixed(1)} W. Tank % is a usage-rate estimate.`,
        subtitleHtml: `Core evaporation: <strong>${sim.evap_ml_hr.toFixed(1)} mL/h</strong>`,
      }),
    ];

    return { html: cards.join(''), cards, simRem, simGrade, scrubGainH };
  }

  function renderMgmtControlDatasetHtml(rows, batches, maxIdx) {
    const nCooled = batches.filter(P.isCooledBatch).length;
    const nCtrl = batches.length - nCooled;
    const timeStr = appState.lastCheckedAt.toTimeString().slice(0, 5);
    const liveLbl = appState.liveAutoRefresh ? `Live check ${appState.liveRefreshInterval} · ${timeStr}` : `Live check off · ${timeStr}`;

    let statusBadgeHtml = '';
    if (appState.dataSource === 'Live (Supabase)') {
      statusBadgeHtml = appState.isPreviewData
        ? `<span class="kpi-badge badge-amber">Preview data</span><span>All <strong>${batches.length}</strong> batches (${nCooled} cooled + ${nCtrl} control) · ${rows.length} readings</span>`
        : `<span class="kpi-badge badge-green">Live Supabase</span><span>All <strong>${batches.length}</strong> batches (${nCooled} cooled + ${nCtrl} control) · ${rows.length} readings</span>`;
    } else {
      const nFiles = appState.uploadedFiles.length;
      statusBadgeHtml = rows.length
        ? `<span class="kpi-badge badge-teal">Uploaded ${nFiles > 1 ? `files (${nFiles})` : 'file'}</span><span>${batches.length} batch${batches.length === 1 ? '' : 'es'} · ${rows.length} readings</span>`
        : `<span class="kpi-badge badge-slate">No file uploaded</span><span>Click Add File below to load one or more .csv / .json trial files.</span>`;
    }

    return `<div class="mgmt-ctrl-stack">
      <div>
        <label class="field-label">Dataset</label>
        <select class="select-field" id="mDatasetSel">
          <option value="Live (Supabase)" ${appState.dataSource === 'Live (Supabase)' ? 'selected' : ''}>Live (Supabase)</option>
          <option value="Upload file" ${appState.dataSource === 'Upload file' ? 'selected' : ''}>Upload file</option>
        </select>
      </div>
      <div>
        <label class="field-label">Crate / Batch</label>
        <select class="select-field" id="mBatchSel" ${batches.length ? '' : 'disabled'}>
          ${batches.length ? batches.map((b) => `<option value="${esc(b)}" ${b === appState.selBatch ? 'selected' : ''}>${esc(P.formatBatchLabel(b))}</option>`).join('') : '<option>No batches available</option>'}
        </select>
      </div>
      <div>
        <label class="field-label">Time in storage (reading #): <strong class="mono">${appState.selStep} / ${maxIdx}</strong></label>
        <input type="range" class="range-slider" id="mStepSlider" min="0" max="${Math.max(1, maxIdx)}" step="1" value="${appState.selStep}" ${maxIdx < 1 ? 'disabled' : ''} />
      </div>
      <div class="mgmt-ctrl-row-2">
        <div class="popover-wrap">
          <button type="button" class="btn btn-strip" style="width:100%;" data-pop="popSimWeather">Simulate Weather · ${appState.ambientRef.toFixed(0)}°C / ${appState.ambientRh.toFixed(0)}% ▾</button>
          <div class="popover-body" id="popSimWeather">
            <span class="kpi-badge badge-green" style="margin-bottom:6px;">M-Cycle What-If Simulation</span>
            <div style="font-size:12px; color:#475569; margin-bottom:10px; line-height:1.4;">Assumed ambient air entering the cooler — used for M-Cycle physics modeling only (does not edit live Supabase readings).</div>
            <button type="button" class="btn" style="width:100%; margin-bottom:6px;" data-action="weather-preset" data-t="33" data-rh="65">Typical Afternoon (33°C / 65%)</button>
            <button type="button" class="btn" style="width:100%; margin-bottom:6px;" data-action="weather-preset" data-t="37" data-rh="55">Peak Heatwave (37°C / 55%)</button>
            <button type="button" class="btn" style="width:100%; margin-bottom:10px;" data-action="weather-preset" data-t="27" data-rh="90">Rainy / High Humidity (27°C / 90%)</button>
            <div class="grid-2" style="gap:8px;">
              <div><label class="field-label">Outside temp (°C)</label><input type="number" class="input-field" id="mAmbTempIn" min="25" max="42" step="0.5" value="${appState.ambientRef}" /></div>
              <div><label class="field-label">Outside RH (%)</label><input type="number" class="input-field" id="mAmbRhIn" min="40" max="95" step="1" value="${appState.ambientRh}" /></div>
            </div>
          </div>
        </div>
        <button type="button" class="btn btn-strip" style="width:100%;" data-action="reset-demo" title="Reset demo state (default batch, 33 °C ambient, Overview)">↺ Reset</button>
      </div>
      <div class="mgmt-ctrl-divider">
        <div style="display:flex; align-items:center; gap:7px; flex-wrap:wrap; font-size:12px; color:#475569; line-height:1.4;">${statusBadgeHtml}</div>
        ${appState.dataSource === 'Live (Supabase)' ? `
          <div style="display:flex; align-items:center; gap:6px; flex-wrap:wrap; margin-top:8px;">
            <div class="popover-wrap auto-w">
              <button type="button" class="btn btn-strip mgmt-live-chk-lbl" style="min-height:32px; height:32px; font-size:12px;" data-pop="popMgmtLiveChk">${liveLbl} ▾</button>
              <div class="popover-body" id="popMgmtLiveChk">
                <label class="toggle-row" style="margin-bottom:10px;">
                  <input type="checkbox" class="toggle-input" id="mAutoRefTog" ${appState.liveAutoRefresh ? 'checked' : ''} />
                  <span class="toggle-switch"></span><span>Auto-refresh</span>
                </label>
                <label class="field-label">Interval</label>
                <select class="select-field" id="mAutoRefIv" ${appState.liveAutoRefresh ? '' : 'disabled'}>
                  ${['3s', '15s', '30s'].map((iv) => `<option value="${iv}" ${appState.liveRefreshInterval === iv ? 'selected' : ''}>${iv}</option>`).join('')}
                </select>
              </div>
            </div>
            <button type="button" class="btn btn-icon" title="Refresh live readings now" data-action="manual-refresh">${SVG.refresh}</button>
          </div>
        ` : `
          <div style="margin-top:9px; display:flex; align-items:center; gap:7px; flex-wrap:wrap;">
            <label for="mFileUpload" class="btn btn-primary" style="min-height:33px; padding:0 13px; font-size:12px; cursor:pointer; display:inline-flex; align-items:center; gap:5px;">+ Add File</label>
            <input type="file" id="mFileUpload" accept=".csv,.json" multiple style="display:none;" />
            ${appState.uploadedFiles.length > 1 ? `<button type="button" class="btn" data-action="clear-uploaded-files" style="min-height:31px; padding:0 10px; font-size:12px; color:#DC2626; border-color:#FECACA; background:#FEF2F2;">Clear all</button>` : ''}
          </div>
          ${appState.uploadedFiles.length ? `
          <div style="margin-top:8px; display:flex; flex-wrap:wrap; gap:6px;">
            ${appState.uploadedFiles.map((f, idx) => `
              <span style="display:inline-flex; align-items:center; gap:5px; padding:3px 9px; border-radius:999px; background:#F0FDF4; border:1px solid #86EFAC; color:#166534; font-size:11.5px; font-weight:600; max-width:100%;">
                <span style="overflow:hidden; text-overflow:ellipsis; white-space:nowrap;">${esc(f.name)} <span style="color:#475569; font-weight:500;">(${f.rows.length})</span></span>
                <button type="button" data-action="remove-uploaded-file" data-val="${idx}" title="Remove ${esc(f.name)}" style="border:none; background:transparent; color:#166534; font-weight:800; cursor:pointer; padding:0 2px; line-height:1; font-size:13px; flex-shrink:0;">×</button>
              </span>
            `).join('')}
          </div>` : '<div style="margin-top:6px; font-size:11.5px; color:#64748B;">Accepts one or more .csv / .json trial logs</div>'}
        `}
      </div>
    </div>`;
  }

  function renderSwipeStackHtml(stackKey, title, cardHtmlList) {
    const activeIdx = Math.min(Math.max(0, appState.swipeIdx[stackKey] || 0), cardHtmlList.length - 1);
    return `<div class="mgmt-swipe-col">
      <div class="mgmt-swipe-title">${esc(title)}</div>
      <div class="mgmt-swipe-box" data-swipe-box="${stackKey}">
        <div class="mgmt-swipe-viewport" data-swipe-stack="${stackKey}" tabindex="0" aria-label="${esc(title)} swipeable cards">
          ${cardHtmlList.map((html, idx) => `<div class="mgmt-swipe-slide" data-slide-idx="${idx}">${html}</div>`).join('')}
        </div>
        <div class="mgmt-swipe-dots" role="tablist" aria-label="${esc(title)} cards">
          ${cardHtmlList.map((_, idx) => `<button type="button" class="mgmt-swipe-dot ${idx === activeIdx ? 'active' : ''}" data-swipe-jump="${stackKey}" data-slide-idx="${idx}" aria-label="Show card ${idx + 1} of ${cardHtmlList.length}"></button>`).join('')}
        </div>
      </div>
    </div>`;
  }

  function bindSwipeStacks() {
    const viewports = Array.from(document.querySelectorAll('.mgmt-swipe-viewport[data-swipe-stack]'));
    if (!viewports.length) return;

    // 1. Measure tallest natural card across both boxes so both boxes share an identical, unclipped height
    let maxSlideH = 166;
    viewports.forEach((vp) => {
      vp.querySelectorAll('.mgmt-swipe-slide').forEach((sl) => {
        const card = sl.querySelector('.kpi-card');
        if (card) {
          const prevH = sl.style.height;
          sl.style.height = 'auto';
          const h = Math.ceil(card.getBoundingClientRect().height) + 24;
          sl.style.height = prevH;
          if (h > maxSlideH) maxSlideH = h;
        }
      });
    });
    const finalH = Math.max(168, maxSlideH);

    viewports.forEach((vp) => {
      const key = vp.dataset.swipeStack;
      const box = vp.closest('.mgmt-swipe-box');
      const slides = Array.from(vp.querySelectorAll('.mgmt-swipe-slide'));
      const dots = Array.from(box ? box.querySelectorAll('.mgmt-swipe-dot') : []);
      const count = slides.length;
      if (!count) return;

      vp.style.height = `${finalH}px`;
      slides.forEach((sl) => {
        sl.style.height = `${finalH}px`;
        sl.style.minHeight = `${finalH}px`;
      });

      const setActiveDot = (idx) => {
        const clamped = Math.min(Math.max(0, idx), count - 1);
        appState.swipeIdx[key] = clamped;
        dots.forEach((d, i) => d.classList.toggle('active', i === clamped));
      };

      // Restore current card instantly without jump animation
      const initIdx = Math.min(Math.max(0, appState.swipeIdx[key] || 0), count - 1);
      vp.dataset.slideH = String(finalH);
      vp.style.scrollBehavior = 'auto';
      vp.scrollTop = initIdx * finalH;
      vp.style.scrollBehavior = 'smooth';
      setActiveDot(initIdx);

      if (vp.dataset.swipeBound === '1') return;
      vp.dataset.swipeBound = '1';

      // Sync dot state on manual scroll / touch swipe
      let scrollTimer = null;
      vp.addEventListener('scroll', () => {
        const sh = Number(vp.dataset.slideH) || finalH;
        const idx = Math.round(vp.scrollTop / sh);
        setActiveDot(idx);
        if (scrollTimer) clearTimeout(scrollTimer);
        scrollTimer = setTimeout(() => {
          const snapped = Math.min(Math.max(0, Math.round(vp.scrollTop / sh)), count - 1);
          setActiveDot(snapped);
        }, 90);
      }, { passive: true });

      // Discrete 1-card wheel/trackpad step with seamless page pass-through at first/last card
      let wheelLockUntil = 0;
      vp.addEventListener('wheel', (e) => {
        if (Math.abs(e.deltaY) < 4) return;
        const sh = Number(vp.dataset.slideH) || finalH;
        const dir = e.deltaY > 0 ? 1 : -1;
        const cur = Math.min(Math.max(0, Math.round(vp.scrollTop / sh)), count - 1);
        if ((cur === 0 && dir < 0) || (cur === count - 1 && dir > 0)) {
          // At boundary: let outer page scroll naturally so user is never trapped!
          return;
        }
        e.preventDefault();
        const now = Date.now();
        if (now < wheelLockUntil) return;
        wheelLockUntil = now + 280;
        const next = Math.min(Math.max(0, cur + dir), count - 1);
        setActiveDot(next);
        vp.scrollTo({ top: next * sh, behavior: 'smooth' });
      }, { passive: false });

      // Clickable vertical dots
      dots.forEach((dot) => {
        dot.addEventListener('click', (e) => {
          e.stopPropagation();
          const sh = Number(vp.dataset.slideH) || finalH;
          const idx = Number(dot.dataset.slideIdx) || 0;
          setActiveDot(idx);
          vp.scrollTo({ top: idx * sh, behavior: 'smooth' });
        });
      });
    });
  }

  function ensureFloatTip() {
    let tip = document.getElementById('agFloatTip');
    if (!tip) {
      tip = document.createElement('div');
      tip.id = 'agFloatTip';
      document.body.appendChild(tip);
    }
    return tip;
  }

  function showFloatTipFor(el) {
    if (!el || !el.dataset.tip) return;
    const tip = ensureFloatTip();
    tip.textContent = el.dataset.tip;
    tip.style.left = '0px';
    tip.style.top = '0px';
    tip.classList.add('visible');
    const r = el.getBoundingClientRect();
    const tr = tip.getBoundingClientRect();
    let left = r.right - tr.width;
    if (left < 10) left = Math.max(10, Math.min(r.left, window.innerWidth - tr.width - 10));
    if (left + tr.width > window.innerWidth - 10) left = window.innerWidth - tr.width - 10;
    let top = r.top - tr.height - 8;
    if (top < 10) top = r.bottom + 8;
    if (top + tr.height > window.innerHeight - 10) top = Math.max(10, window.innerHeight - tr.height - 10);
    tip.style.left = `${Math.round(left)}px`;
    tip.style.top = `${Math.round(top)}px`;
  }

  function hideFloatTip() {
    const tip = document.getElementById('agFloatTip');
    if (tip) tip.classList.remove('visible');
  }

  function positionFixedPopover(popEl, btnEl) {
    if (!popEl || !btnEl) return;
    popEl.classList.add('popover-fixed');
    popEl.style.left = '10px';
    popEl.style.top = '10px';
    popEl.style.right = 'auto';
    popEl.style.bottom = 'auto';
    const br = btnEl.getBoundingClientRect();
    const pr = popEl.getBoundingClientRect();
    const w = Math.min(pr.width || 300, window.innerWidth - 20);
    let left = br.left;
    if (left + w > window.innerWidth - 10) left = window.innerWidth - w - 10;
    if (left < 10) left = 10;
    let top = br.bottom + 6;
    if (top + pr.height > window.innerHeight - 10) {
      top = Math.max(10, br.top - pr.height - 6);
    }
    popEl.style.width = `${Math.round(w)}px`;
    popEl.style.left = `${Math.round(left)}px`;
    popEl.style.top = `${Math.round(top)}px`;
  }

  function renderMgmtOverview() {
    const root = document.getElementById('appRoot');
    const { rows, batches, maxIdx, ctx } = getMgmtContext();
    const isProto = appState.mgmtUnitMode === 'prototype';

    parkAllVault3D();
    if (!ctx) {
      root.innerHTML = `
        <div class="mgmt-ov-top-grid">
          <div class="mgmt-ov-col">
            <div class="mgmt-ov-head">
              <div class="seg-control">
                <button type="button" class="seg-btn ${isProto ? 'active' : ''}" data-action="unit-mode" data-val="prototype">Prototype 40L (470×330×300 mm)</button>
                <button type="button" class="seg-btn ${!isProto ? 'active' : ''}" data-action="unit-mode" data-val="commercial">Commercial Bin 480L</button>
              </div>
            </div>
            <div class="preview-banner" style="margin:0;"><span class="preview-banner-txt">Upload a .csv or .json file in the Dataset tab on the right, or switch to Live (Supabase) to view telemetry.</span></div>
          </div>
          <div class="mgmt-ov-col">
            <div class="mgmt-ov-head"><h3 class="mgmt-ov-ctrl-title">Control</h3></div>
            <div class="mgmt-ctrl-card" id="mgmtControlCard">
              <div class="mgmt-ctrl-tabs" role="tablist">
                <button type="button" class="mgmt-ctrl-tab active" data-action="mgmt-ctrl-tab" data-val="dataset">Dataset</button>
                <button type="button" class="mgmt-ctrl-tab" data-action="mgmt-ctrl-tab" data-val="telemetry">Telemetry</button>
                <button type="button" class="mgmt-ctrl-tab" data-action="mgmt-ctrl-tab" data-val="mcycle">M-Cycle</button>
              </div>
              <div class="mgmt-ctrl-body">${renderMgmtControlDatasetHtml(rows, batches, maxIdx)}</div>
            </div>
          </div>
        </div>
      `;
      bindMgmtStripEvents();
      return;
    }

    let cfg, sim, sweepRows, pumpOnEff = true, effPumpMin = 2, fanMlAuto = true;
    if (isProto) {
      const mlFanDuty = P.computeFanDutyPct(appState.ambientRef, appState.ambientRh, ctx.gas);
      const fanSpd = appState.protoMlEcoFan ? mlFanDuty : appState.protoFanSpeed;
      fanMlAuto = appState.protoMlEcoFan;
      cfg = P.makePrototypeConfig({
        ambient_temp_c: appState.ambientRef, ambient_rh_pct: appState.ambientRh,
        work_split_pct: appState.protoWorkSplit, fan_speed_pct: fanSpd, baseline_gas_ppm: ctx.gas,
      });
      sim = P.solveMCycleSimulation(cfg);
      sweepRows = P.sweepAirSplit(cfg);
      pumpOnEff = appState.protoMlAuto ? P.computePumpOn(sim.t_chamber_c, sim.rh_chamber_pct, false) : (appState.protoPumpOnMin > 0);
      effPumpMin = appState.protoMlAuto ? (pumpOnEff ? 2 : 0) : appState.protoPumpOnMin;
    } else {
      const insK = (P.INSULATION_PRESETS[appState.commInsulType] || P.INSULATION_PRESETS['Polyurethane (PU) Foam']).k_eff;
      cfg = P.makeCommercialConfig({
        ambient_temp_c: appState.ambientRef, ambient_rh_pct: appState.ambientRh,
        core_orientation: 'short_wall',
        n_fans: appState.commNFans, fan_model: appState.commFanModel, fan_speed_pct: appState.commFanSpeed,
        wall_insul_mm: appState.commWallInsulMm, wall_insul_k: insK,
        lid_insul_mm: appState.commLidInsulMm, lid_insul_k: insK,
        work_split_pct: appState.commWorkSplit, n_wet_channels: appState.commNWet, n_dry_channels: appState.commNWet,
        pad_width_mm: appState.commPadW, pad_length_mm: appState.commPadL, channel_gap_mm: appState.commGapMm,
        underplate_height_mm: appState.commUnderplateH, scrubber_mode: appState.commScrubber ? 'fan_purge' : 'off',
        scrubber_on: false, baseline_gas_ppm: ctx.gas,
      });
      sim = P.solveMCycleSimulation(cfg);
      sweepRows = P.sweepAirSplit(cfg);
      pumpOnEff = P.computePumpOn(sim.t_chamber_c, sim.rh_chamber_pct, false);
      effPumpMin = pumpOnEff ? 2 : 0;
      fanMlAuto = false;
    }

    const kpis = renderPhysicsKpisHtml(sim, ctx);
    const fanVRail = isProto ? 5.0 : 12.0;
    const fanVNow = fanVRail * (cfg.fan_speed_pct / 100);
    const tankH = Math.min((cfg.reservoir_liters * 1000) / Math.max(sim.evap_ml_hr, 0.5), 999);
    const pumpReason = !appState.protoMlAuto && isProto
      ? `Manual schedule (${appState.protoPumpOnMin} min / 15-min cycle)`
      : (sim.rh_chamber_pct >= 92 ? 'Guardrail OFF: RH ≥ 92% (mold prevention)'
        : (sim.rh_chamber_pct <= 78 ? 'Triggered ON: RH ≤ 78% (dry pad/chamber)'
          : (sim.t_chamber_c >= 25.5 && sim.rh_chamber_pct <= 88 ? 'Triggered ON: Temp ≥ 25.5 °C & RH ≤ 88%'
            : (sim.t_chamber_c <= 24.0 ? 'Standby OFF: cooled to ≤ 24.0 °C' : 'Hysteresis deadband (24.0–25.5 °C)'))));

    const pumpCardsList = [
      kpiCardHtml({ label: 'Water pump state', valueHtml: pumpOnEff ? 'ON' : 'OFF', badgeText: isProto && !appState.protoMlAuto ? 'Manual ON/OFF' : 'ML Auto · Binary ON/OFF', badgeCls: pumpOnEff ? 'badge-green' : 'badge-teal', icon: SVG.droplet, iconBg: pumpOnEff ? '#DCFCE7' : '#F1F5F9', subtitleHtml: pumpReason }),
      kpiCardHtml({ label: 'Pump ON duration', valueHtml: `${effPumpMin} min / 15 min`, badgeText: `Duty ${Math.round((effPumpMin / 15) * 100)}% · ${pumpOnEff ? 'Active' : 'Standby'}`, badgeCls: pumpOnEff ? 'badge-teal' : 'badge-slate', icon: SVG.cpu, iconBg: '#CCFBF1', subtitleHtml: 'Binary ON/OFF schedule' }),
      kpiCardHtml({ label: 'Fan speed (PWM)', valueHtml: `${cfg.fan_speed_pct.toFixed(0)}%`, badgeText: `${fanVNow.toFixed(2)} V eff. · ${fanMlAuto ? (P.computeGasPurgeActive(ctx.gas) ? 'ML Gas Purge' : 'ML Ridge') : 'Manual'}`, badgeCls: fanMlAuto ? (P.computeGasPurgeActive(ctx.gas) ? 'badge-amber' : 'badge-green') : 'badge-amber', icon: SVG.wind, iconBg: '#DCFCE7', subtitleHtml: `Boosts ≥85% at ≥250 ppm gas; optimal ≤180 ppm` }),
      kpiCardHtml({ label: 'Core evaporation · Tank', valueHtml: `${sim.evap_ml_hr.toFixed(1)} mL/h`, badgeText: `~${tankH.toFixed(0)} h est. (${cfg.reservoir_liters.toFixed(1)} L tank)`, badgeCls: 'badge-teal', icon: SVG.droplet, iconBg: '#CCFBF1' }),
    ];

    // M-Cycle Engineering Controls (expanded directly inside Control > M-Cycle tab)
    const mcycleTabHtml = isProto ? `
      <div class="mgmt-ctrl-stack">
        <div style="display:flex; align-items:center; justify-content:space-between; flex-wrap:wrap; gap:6px;">
          <span style="font-size:11.5px; font-weight:800; text-transform:uppercase; letter-spacing:.06em; color:#475569;">M-CYCLE &amp; ACTUATOR MODEL</span>
          <span class="kpi-badge ${appState.protoMlAuto && appState.protoMlEcoFan ? 'badge-green' : 'badge-amber'}">${appState.protoMlAuto && appState.protoMlEcoFan ? 'ML Auto Control' : 'Manual Override'}</span>
        </div>
        <div style="display:flex; flex-direction:column; gap:8px; background:#F8FAF9; border:1px solid #E2E8E4; border-radius:10px; padding:9px 11px;">
          <label class="toggle-row" style="font-size:0.8rem;"><input type="checkbox" class="toggle-input" id="pMlAuto" ${appState.protoMlAuto ? 'checked' : ''} /><span class="toggle-switch"></span><span>ML Auto Pump (Binary ON/OFF)</span></label>
          <label class="toggle-row" style="font-size:0.8rem;"><input type="checkbox" class="toggle-input" id="pMlEco" ${appState.protoMlEcoFan ? 'checked' : ''} /><span class="toggle-switch"></span><span>ML Auto Fan Speed (0–100% PWM)</span></label>
        </div>
        <div>
          <label class="field-label">Working Air Split r (%): <strong class="mono">${appState.protoWorkSplit}%</strong></label>
          <input type="range" class="range-slider" id="pSplit" min="20" max="75" step="1" value="${appState.protoWorkSplit}" />
          <div style="font-size:11.5px; color:#64748B;">${appState.protoWorkSplit}% wet exhaust · ${100 - appState.protoWorkSplit}% cooled crate air · Range 20–75%</div>
        </div>
        <div>
          <label class="field-label">Top Fan Speed (%): <strong class="mono">${cfg.fan_speed_pct.toFixed(0)}%</strong></label>
          <input type="range" class="range-slider" id="pFan" min="20" max="100" step="5" value="${Math.round(cfg.fan_speed_pct)}" ${appState.protoMlEcoFan ? 'disabled' : ''} />
          <div style="font-size:11.5px; color:#64748B;">${appState.protoMlEcoFan ? 'ML Auto' : 'Manual'}: <strong>${cfg.fan_speed_pct.toFixed(0)}% · ${fanVNow.toFixed(2)} V</strong> eff.</div>
        </div>
        <div>
          <label class="field-label">Pump ON Duration (min / 15-min cycle): <strong class="mono">${effPumpMin} min</strong></label>
          <input type="range" class="range-slider" id="pPumpMin" min="0" max="15" step="1" value="${effPumpMin}" ${appState.protoMlAuto ? 'disabled' : ''} />
          <div style="font-size:11.5px; color:#64748B;">${appState.protoMlAuto ? 'ML Auto' : 'Manual'}: <strong>${pumpOnEff ? 'ON' : 'OFF'}</strong> · Runs <strong>${effPumpMin} min</strong> / 15 min</div>
        </div>
        <div class="mgmt-ctrl-divider">
          <div style="background:#F8FAFC; border:1px solid #E2E8E4; border-radius:10px; padding:9px 11px; font-size:0.74rem; color:#475569; line-height:1.45;">
            <strong style="color:#0F172A;">Prototype Hardware Specifications (Locked):</strong>
            10W / 10D Al Core (1.0 mm) · 3.0 mm Gap · 5 mm XPE Lid · 240×200 mm Cellulose Pad · 25 mm Plenum · Active Fan Ethylene Gas-Purge (≥250 ppm → ≥85% PWM)
          </div>
        </div>
      </div>
    ` : `
      <div class="mgmt-ctrl-stack">
        <div style="font-size:11.5px; font-weight:800; text-transform:uppercase; letter-spacing:.05em; color:#475569;">Commercial 480L Bin · Short-Wall 16W/16D</div>
        <div><label class="field-label">Number of top fans: <strong class="mono">${appState.commNFans}</strong></label><input type="range" class="range-slider" id="cNFans" min="1" max="8" step="1" value="${appState.commNFans}" /></div>
        <div><label class="field-label">Fan model</label><select class="select-field" id="cFanModel">${Object.keys(P.FAN_PRESETS).map((k) => `<option value="${esc(k)}" ${k === appState.commFanModel ? 'selected' : ''}>${esc(k)}</option>`).join('')}</select></div>
        <div><label class="field-label">Working Air Split r (%): <strong class="mono">${appState.commWorkSplit}%</strong></label><input type="range" class="range-slider" id="cSplit" min="20" max="75" step="1" value="${appState.commWorkSplit}" /></div>
        <div><label class="field-label">Insulation material</label><select class="select-field" id="cInsul">${Object.keys(P.INSULATION_PRESETS).map((k) => `<option value="${esc(k)}" ${k === appState.commInsulType ? 'selected' : ''}>${esc(k)}</option>`).join('')}</select></div>
        <div><label class="field-label">Wall &amp; floor insulation: <strong class="mono">${appState.commWallInsulMm} mm</strong></label><input type="range" class="range-slider" id="cWallMm" min="15" max="80" step="5" value="${appState.commWallInsulMm}" /></div>
        <div><label class="field-label">Fan speed: <strong class="mono">${appState.commFanSpeed}%</strong></label><input type="range" class="range-slider" id="cFanSpd" min="20" max="100" step="5" value="${appState.commFanSpeed}" /></div>
      </div>
    `;

    // Operating point banner
    const bestPt = sweepRows.reduce((a, b) => (b.t_chamber_c < a.t_chamber_c ? b : a), sweepRows[0]);
    const pastWbB = sim.t_wb_c - sim.t_supply_c;
    const wbDiffTxt = pastWbB > 0.05 ? `−${pastWbB.toFixed(1)} °C colder` : `${Math.abs(pastWbB).toFixed(1)} °C within normal range`;
    const opBannerHtml = `<div class="mgmt-op-banner">
      <div style="display:flex; align-items:center; justify-content:space-between; flex-wrap:wrap; gap:8px;">
        <span style="font-size:13px; font-weight:800; color:#166534;">${isProto ? 'Prototype' : 'Commercial 480 L'} operating point</span>
        <span style="font-size:12px; color:#475569;">Supply air ${sim.t_supply_c.toFixed(1)} °C vs wet-bulb ${sim.t_wb_c.toFixed(1)} °C</span>
      </div>
      <div class="mgmt-op-grid">
        <div class="mgmt-op-chip"><div class="mgmt-op-chip-lbl">Optimal air split</div><div class="mgmt-op-chip-val">${bestPt.r_pct}% wet exhaust / ${100 - bestPt.r_pct}% cooled air</div></div>
        <div class="mgmt-op-chip"><div class="mgmt-op-chip-lbl">Box temperature</div><div class="mgmt-op-chip-val">${bestPt.t_chamber_c.toFixed(1)} °C</div></div>
        <div class="mgmt-op-chip"><div class="mgmt-op-chip-lbl">vs Standard water cooler</div><div class="mgmt-op-chip-val" style="color:#0F766E;">${wbDiffTxt}</div></div>
      </div>
    </div>`;

    // Sub-tab content
    let subtabHtml = '';
    let aiCtx = ctx;
    let aiExp = null;
    let aiBatchRows = null;
    let aiBatchPreds = null;
    let aiTrialLabels = null;
    if (appState.mgmtSubtab === 'thermal') {
      const dropC = Math.max(0, sim.t_amb_c - sim.t_supply_c);
      subtabHtml = `
      <div style="font-size:12px; color:#64748B; margin:0 0 10px;">
        Note: Both graphs vary dynamically with ambient temperature and relative humidity (currently ${sim.t_amb_c.toFixed(1)} °C, ${sim.rh_amb_pct.toFixed(0)}% RH).
      </div>
      <div class="grid-2">
        <div class="chart-card">
          <div style="font-size:0.95rem; font-weight:800; color:#0F172A; margin-bottom:6px;">Box is coldest (${bestPt.t_chamber_c.toFixed(1)} °C) at ${bestPt.r_pct}% wet exhaust / ${100 - bestPt.r_pct}% cooled air</div>
          <div id="mgmtChartLeft" style="width:100%; height:340px;"></div>
        </div>
        <div class="chart-card">
          <div style="font-size:0.95rem; font-weight:800; color:#0F172A; margin-bottom:6px;">Outside air drops ${dropC.toFixed(1)} °C (${sim.t_amb_c.toFixed(0)} °C → ${sim.t_supply_c.toFixed(1)} °C) down the M-Cycle core</div>
          <div id="mgmtChartRight" style="width:100%; height:340px;"></div>
        </div>
      </div>`;
    } else if (appState.mgmtSubtab === 'ai') {
      const w = P.ESP32_WEIGHTS;
      const useSimAi = appState.aiExplainSource === 'simulated';
      if (useSimAi) {
        const simPred = P.predictHours(w, sim.t_chamber_c, sim.rh_chamber_pct, sim.eff_gas_ppm, ctx.thermal);
        aiCtx = {
          ...ctx,
          temp: sim.t_chamber_c,
          rh: sim.rh_chamber_pct,
          gas: sim.eff_gas_ppm,
          thermal: ctx.thermal,
          pred_rem: simPred,
          grade: P.classifyGrade(simPred),
        };
      }
      aiExp = P.explainPrediction(w, rows, aiCtx);
      const xm = aiExp.xMean;
      const [dTemp, dRh, dGas, dTherm] = aiExp.deltas.map(([, d]) => d);
      const cd = P.gradeCountdown(aiCtx.pred_rem, aiCtx.grade);
      const sgn = (v) => (v >= 0 ? '+' : '−');
      const termCol = (d) => (d >= 0 ? '#15803D' : '#DC2626');
      const fmtTerm = (coef, val, avg, valDec, delta) =>
        `<span style="color:${termCol(delta)}; font-weight:700;">${sgn(coef)} ${Math.abs(coef).toFixed(2)}(${val.toFixed(valDec)} − ${avg.toFixed(valDec)})</span>`;
      const eqGen = `Remaining Hours = max(0, ${w.bias.toFixed(2)} ${sgn(w.w_temp)} ${Math.abs(w.w_temp).toFixed(2)}·Temp ${sgn(w.w_rh)} ${Math.abs(w.w_rh).toFixed(2)}·RH ${sgn(w.w_gas)} ${Math.abs(w.w_gas).toFixed(2)}·Gas ${sgn(w.w_thermal)} ${Math.abs(w.w_thermal).toFixed(2)}·ThermalHours)`;
      const fmtRawTerm = (coef, val, valDec, delta) =>
        `<span style="color:${termCol(delta)}; font-weight:700;">${sgn(coef)} ${Math.abs(coef).toFixed(2)}(${val.toFixed(valDec)})</span>`;
      const eqRawSub = `= ${w.bias.toFixed(2)} ${fmtRawTerm(w.w_temp, aiCtx.temp, 1, dTemp)} ${fmtRawTerm(w.w_rh, aiCtx.rh, 1, dRh)} ${fmtRawTerm(w.w_gas, aiCtx.gas, 0, dGas)} ${fmtRawTerm(w.w_thermal, aiCtx.thermal, 0, dTherm)} = <strong style="color:#0F172A;">${aiCtx.pred_rem.toFixed(1)} h</strong> → <strong style="color:#0F172A;">Grade ${aiCtx.grade}</strong>`;
      const eqCentered = `Dataset Avg (${aiExp.base.toFixed(1)} h) ${fmtTerm(w.w_temp, aiCtx.temp, xm.temp, 1, dTemp)} ${fmtTerm(w.w_rh, aiCtx.rh, xm.rh, 1, dRh)} ${fmtTerm(w.w_gas, aiCtx.gas, xm.gas, 0, dGas)} ${fmtTerm(w.w_thermal, aiCtx.thermal, xm.thermal_hours, 0, dTherm)}`;
      aiBatchRows = rows.filter((r) => String(r.batch_id) === String(ctx.batch));
      aiBatchPreds = aiBatchRows.map((r) => P.predictHours(w, r.temp, r.rh, r.gas, r.thermal_hours));
      const explicitTrials = aiBatchRows.map((r) => {
        const v = r.actual_remaining_hours ?? r.trial_remaining_hours ?? r.measured_remaining_hours;
        return v != null && Number.isFinite(Number(v)) ? Number(v) : null;
      });
      if (explicitTrials.some((v) => v != null)) {
        aiTrialLabels = explicitTrials;
      } else {
        const remVals = aiBatchRows.map((r) => (r.remaining_hours != null && Number.isFinite(Number(r.remaining_hours)) ? Number(r.remaining_hours) : null));
        const pairDiffs = remVals.map((v, i) => (v != null ? Math.abs(aiBatchPreds[i] - v) : null)).filter((v) => v != null);
        const meanDiffCheck = pairDiffs.length ? pairDiffs.reduce((a, b) => a + b, 0) / pairDiffs.length : 0;
        // Distinguish real measured trial labels from ESP32 echoing its own Ridge prediction (~0.01 h diff)
        aiTrialLabels = (pairDiffs.length > 0 && meanDiffCheck >= 0.1) ? remVals : null;
      }
      const validPairs = aiTrialLabels
        ? aiBatchPreds.map((p, i) => (aiTrialLabels[i] != null ? [p, aiTrialLabels[i]] : null)).filter(Boolean)
        : [];
      const avgModAll = aiBatchPreds.length ? aiBatchPreds.reduce((a, b) => a + b, 0) / aiBatchPreds.length : aiCtx.pred_rem;
      let eqModelErr = '';
      if (validPairs.length > 0) {
        const mae = validPairs.reduce((s, [p, a]) => s + Math.abs(p - a), 0) / validPairs.length;
        const avgModP = validPairs.reduce((s, [p]) => s + p, 0) / validPairs.length;
        const avgTriP = validPairs.reduce((s, [, a]) => s + a, 0) / validPairs.length;
        eqModelErr = `<div>Avg Diff (MAE) = (1/${validPairs.length}) · Σ |Model − Trial| = <strong style="color:#0F766E;">${mae.toFixed(2)} h</strong></div><div style="color:#64748B;">(Model avg ${avgModP.toFixed(1)} h vs. Trial avg ${avgTriP.toFixed(1)} h)</div>`;
      } else {
        eqModelErr = `<div>Avg Diff (MAE) = (1/N) · Σ |Model − Trial| = <strong style="color:#64748B;">N/A</strong></div><div style="color:#64748B;">(Model avg ${avgModAll.toFixed(1)} h · Trial: N/A — updates once trial data is logged)</div>`;
      }
      const chips = [['A', '≥ 48 h'], ['B', '24–48 h'], ['C', '8–24 h'], ['D', '< 8 h']].map(([g, rng]) => {
        const cur = g === aiCtx.grade;
        const bg = cur ? (g === 'A' ? '#DCFCE7' : '#FEF3C7') : '#F8FAF9';
        const fg = cur ? (g === 'A' ? '#166534' : '#92400E') : '#475569';
        const bd = cur ? (g === 'A' ? '#86EFAC' : '#FCD34D') : '#E2E8E4';
        return `<span style="padding:2px 9px; border-radius:999px; background:${bg}; color:${fg}; border:1px solid ${bd}; font-size:12px; font-weight:${cur ? 800 : 600};">Grade ${g}: ${rng}</span>`;
      }).join('');
      const aiSourceNote = useSimAi
        ? `Uses live simulated chamber conditions (<strong>${sim.t_chamber_c.toFixed(1)} °C, ${sim.rh_chamber_pct.toFixed(1)}% RH</strong> from ${sim.t_amb_c.toFixed(1)} °C / ${sim.rh_amb_pct.toFixed(0)}% RH outside) — adjust Outside Temp/RH or M-Cycle controls above to test what-if scenarios.`
        : `Uses the selected ESP32 checkpoint reading (<strong>${ctx.temp.toFixed(1)} °C, ${ctx.rh.toFixed(1)}% RH</strong>) — adjust the Checkpoint slider above to inspect other recorded readings.`;
      subtabHtml = `
        <div style="display:flex; align-items:center; justify-content:space-between; flex-wrap:wrap; gap:10px; margin-bottom:8px;">
          <div style="display:flex; align-items:center; flex-wrap:wrap; gap:10px;">
            <div class="sec-title" style="margin:0;">Why Grade ${aiCtx.grade}?</div>
            ${cd.next ? `<span class="countdown-pill" style="margin:0;">Drops to Grade ${cd.next} in about ${cd.hours.toFixed(0)} h if conditions stay the same</span>` : '<span class="countdown-pill urgent" style="margin:0;">Already Grade D (&lt; 8 h remaining)</span>'}
          </div>
          <div class="seg-control" style="margin:0;">
            <button type="button" class="seg-btn ${!useSimAi ? 'active' : ''}" data-action="ai-source" data-val="recorded">ESP32 Recorded</button>
            <button type="button" class="seg-btn ${useSimAi ? 'active' : ''}" data-action="ai-source" data-val="simulated">Weather Simulation</button>
          </div>
        </div>
        <div style="font-size:12px; color:#64748B; margin:0 0 10px;">${aiSourceNote}</div>
        <div style="background:#FFFFFF; border:1px solid #E2E8E4; border-left:4px solid #15803D; border-radius:14px; padding:12px 16px; margin:0 0 14px;">
          <div style="font-size:12px; font-weight:800; text-transform:uppercase; letter-spacing:.05em; color:#475569; margin-bottom:6px;">Shelf-life &amp; Grade prediction formula (Ridge model)</div>
          <div class="mono" style="font-size:13px; color:#0F172A; background:#F8FAF9; border:1px solid #E2E8E4; border-radius:10px; padding:9px 12px; line-height:1.7; overflow-wrap:break-word;">
            <div>${eqGen}</div>
            <div style="margin-top:3px;">${eqRawSub}</div>
          </div>
          <div style="display:flex; align-items:center; flex-wrap:wrap; gap:8px; margin-top:9px;">
            <span style="font-size:12px; font-weight:700; color:#475569;">Grade thresholds:</span>${chips}
            <span style="font-size:12px; color:#64748B; margin-left:auto;"><span style="color:#15803D; font-weight:700;">Green</span> = adds hours vs. avg · <span style="color:#DC2626; font-weight:700;">Red</span> = subtracts hours vs. avg</span>
          </div>
          <div style="font-size:12px; color:#64748B; margin-top:6px;">Synced with ESP32 model_weights.h (computed in full float precision) · Prototype baseline (pending field calibration)</div>
        </div>
        <div class="grid-2" style="align-items:stretch;">
          <div class="chart-card" style="display:flex; flex-direction:column;">
            <div style="font-size:0.96rem; font-weight:800;">Linear SHAP attribution by sensor</div>
            <div style="font-size:12px; color:#475569; margin:2px 0 6px;">Same Ridge model rewritten around the dataset average (${aiExp.base.toFixed(1)} h) to show how many hours each sensor adds or subtracts relative to a typical reading:</div>
            <div class="mono" style="font-size:11.5px; color:#0F172A; background:#F8FAF9; border:1px solid #E2E8E4; border-radius:8px; padding:7px 10px; line-height:1.55; margin-bottom:6px; overflow-wrap:break-word;">
              <div>${eqCentered}</div>
            </div>
            <div id="mgmtShapChart" style="width:100%; height:340px; margin-top:auto;"></div>
          </div>
          <div class="chart-card" style="display:flex; flex-direction:column;">
            <div style="font-size:0.96rem; font-weight:800;">Model vs measured · ${esc(ctx.batch)}</div>
            <div style="font-size:12px; color:#475569; margin:2px 0 6px;">Source: <strong>${appState.isPreviewData ? 'Preview Data (Not Live)' : 'Live (Supabase)'}</strong> · Vertical dashed line marks active checkpoint${useSimAi ? ' · Teal dashed line marks simulated weather prediction' : ''}.</div>
            <div class="mono" style="font-size:11.5px; color:#0F172A; background:#F8FAF9; border:1px solid #E2E8E4; border-radius:8px; padding:7px 10px; line-height:1.55; margin-bottom:6px; overflow-wrap:break-word;">
              <div>${eqModelErr}</div>
            </div>
            <div id="mgmtModelChart" style="width:100%; height:340px; margin-top:auto;"></div>
          </div>
        </div>
      `;
    } else {
      const nPlates = cfg.n_wet_channels + cfg.n_dry_channels + 1;
      const hbRows = [
        ['4 Side walls (insulated)', isProto ? `${cfg.xpe_foil_mm} mm XPE + ${cfg.coir_mm} mm coir + ${cfg.coroplast_mm} mm coroplast = ${cfg.wall_insul_mm} mm` : `${cfg.wall_insul_mm} mm wall insulation (k=${cfg.wall_insul_k.toFixed(3)})`, sim.u_side_wm2k.toFixed(3), sim.ua_sides_wk.toFixed(3), sim.q_sides_w.toFixed(2), false],
        ['Bottom floor (insulated)', `${cfg.wall_insul_mm} mm composite — same stack as side walls`, sim.u_bottom_wm2k.toFixed(3), sim.ua_bottom_wk.toFixed(3), sim.q_bottom_w.toFixed(2), false],
        ['Top lid', `${cfg.lid_hdpe_mm} mm PP lid + ${cfg.lid_insul_mm} mm ${isProto ? 'XPE foil' : 'lid insulation'}`, sim.u_lid_wm2k.toFixed(3), sim.ua_lid_wk.toFixed(3), sim.q_lid_w.toFixed(2), false],
        [`Produce respiration (${cfg.produce_kg.toFixed(1)} kg)`, `Q10 = ${cfg.q10_resp.toFixed(1)} Arrhenius scaling at ${sim.t_chamber_c.toFixed(1)} °C`, '—', '—', sim.q_resp_w.toFixed(2), false],
        ['Fans & external electronics', `${cfg.n_fans} × ${cfg.fan_model} (${sim.total_fan_watts.toFixed(1)} W) · ESP32/regulator outside lid (~${cfg.electronics_watts.toFixed(2)} W internal sensors)`, '—', '—', sim.q_elec_w.toFixed(2), false],
        ['Active fan ethylene gas-purge', `ML fan boost ≥85% PWM at ≥250 ppm gas; returns to optimal cooling ≤180 ppm (−${sim.scrubber_gas_reduction_pct.toFixed(0)}% ventilation dilution)`, '—', '—', '0.00', false],
        ['TOTAL COOLING LOAD = M-CYCLE COOLING', `${nPlates}×${cfg.plate_thick_mm.toFixed(1)} mm Al (${cfg.n_wet_channels}W/${cfg.n_dry_channels}D, ${cfg.channel_gap_mm.toFixed(1)} mm gap, depth ${sim.mcycle_stack_depth_mm.toFixed(1)} mm, ${sim.total_wetted_area_m2.toFixed(2)} m² wet) · V̇=${sim.v_total_ls.toFixed(2)} L/s · ΔP=${sim.dp_system_pa.toFixed(1)} Pa`, '—', sim.ua_total_wk.toFixed(3), sim.q_total_load_w.toFixed(2), true],
      ];
      const imp = P.estimateVsOpenCrate(P.ESP32_WEIGHTS, ctx, sim, cfg, {
        roi_batch_kg: appState.roiBatchKg, roi_batches_mo: appState.roiBatchesMo,
        roi_spoil_amb: appState.roiSpoilAmb, roi_spoil_cool: appState.roiSpoilCool,
      });
      subtabHtml = `
        <div class="sec-title" style="margin-top:0;">Composite insulation &amp; thermal energy balance</div>
        <div class="data-table-wrap" style="margin-bottom:16px;">
          <table class="data-table">
            <thead><tr><th>Component</th><th>Spec</th><th style="text-align:right;">U-value (W/m²·K)</th><th style="text-align:right;">UA (W/K)</th><th style="text-align:right;">Heat load (W)</th></tr></thead>
            <tbody>${hbRows.map(([c, sp, u, ua, q, tot]) => `
              <tr style="${tot ? 'background:#F0FDF4; border-top:2px solid #86EFAC; font-weight:800;' : ''}">
                <td style="font-weight:${tot ? 800 : 600}; color:#0F172A;">${esc(c)}</td>
                <td>${esc(sp)}</td>
                <td class="mono" style="text-align:right;">${u}</td>
                <td class="mono" style="text-align:right;">${ua}</td>
                <td class="mono" style="text-align:right; font-weight:${tot ? 800 : 600}; color:#0F172A;">${q}</td>
              </tr>`).join('')}</tbody>
          </table>
        </div>
        <div class="sec-title">AgroCool vs an open crate</div>
        <div style="font-size:12.5px; color:#475569; margin-bottom:10px;">${esc(imp.basis)}</div>
        <div class="impact-grid">
          <div class="impact-tile"><div class="impact-lab">Cooler by</div><div class="impact-num">${imp.cooler.toFixed(1)} °C</div><div class="impact-sub">vs ${sim.t_amb_c.toFixed(0)} °C outside</div></div>
          <div class="impact-tile"><div class="impact-lab">Extra shelf life</div><div class="impact-num">+${imp.gain_h.toFixed(0)} h</div><div class="impact-sub">Predicted Grade-A extension</div></div>
          <div class="impact-tile"><div class="impact-lab">Food saved</div><div class="impact-num">${Math.round(imp.saved_kg_yr)} kg/yr</div><div class="impact-sub">Scaled to active ROI assumptions</div></div>
        </div>
      `;
    }

    const liveBle = appState.rawBleReading;
    const latestSync = liveBle || appState.syncedReading;
    const mgmtInnerT = Number(liveBle ? liveBle.temp : ctx.temp) || 0;
    const mgmtInnerRh = Number(liveBle ? liveBle.rh : ctx.rh) || 0;
    const mgmtOuterT = Number(latestSync?.temp_out != null ? latestSync.temp_out : appState.ambientRef) || 33;
    const mgmtOuterRh = Number(latestSync?.rh_out != null ? latestSync.rh_out : appState.ambientRh) || 65;
    const mgmtGas = Number(liveBle ? liveBle.gas : ctx.gas) || 0;
    const mgmtThermal = Number(liveBle ? liveBle.thermal_hours : ctx.thermal) || 0;
    const mgmtRem = Number(liveBle ? liveBle.remaining_hours : ctx.pred_rem) || 0;
    const mgmtGrade = P.classifyGrade(mgmtRem);
    const mgmtBatPct = Number(latestSync?.battery_pct != null ? latestSync.battery_pct : 75) || 0;
    const mgmtBatV = latestSync?.battery_v != null && Number.isFinite(Number(latestSync.battery_v)) ? Number(latestSync.battery_v) : null;
    const mgmtSolar = Boolean(latestSync?.solar_charging);
    const mgmtFanDuty = appState.protoMlEcoFan ? (latestSync?.fan_duty_pct ?? Math.round(cfg.fan_speed_pct)) : appState.protoFanSpeed;
    const mgmtPumpOn = appState.protoMlAuto ? (latestSync?.pump_on ?? pumpOnEff) : (appState.protoPumpOnMin > 0);

    const telemetryTabHtml = `
      <div class="mgmt-ctrl-stack">
        <div style="display:flex; align-items:center; justify-content:space-between; flex-wrap:wrap; gap:6px;">
          <span style="font-size:11.5px; font-weight:800; text-transform:uppercase; letter-spacing:.05em; color:#0F172A;">Live Crate Telemetry &amp; ESP32 Control</span>
          <span class="kpi-badge ${appState.isBleActive ? 'badge-green' : 'badge-teal'}">${appState.isBleActive ? `BLE Live · ${esc(appState.bleDeviceName || 'AgroCool-Crate01')}` : 'Synced View'}</span>
        </div>
        <span id="bleAckLiveBadge" class="mono" style="display:${appState.esp32Ack ? 'inline-flex' : 'none'}; font-size:11px; font-weight:700; color:#166534; background:#DCFCE7; border:1px solid #86EFAC; border-radius:999px; padding:3px 9px; width:fit-content; max-width:100%; overflow-wrap:anywhere;">
          ${appState.esp32Ack ? `ACK ✓ Fan ${esc(appState.esp32Ack.fan_mode)} (${appState.esp32Ack.fan_duty_pct ?? '--'}%) · Pump ${esc(appState.esp32Ack.pump_mode)} (${appState.esp32Ack.pump_on ? 'ON' : 'OFF'})` : ''}
        </span>
        <div style="display:flex; gap:6px; flex-wrap:wrap;">
          <button type="button" class="btn" style="min-height:31px; padding:0 10px; font-size:12px;" data-action="${appState.isBleActive ? 'ble-disconnect' : 'ble-connect'}">${appState.isBleActive ? 'Disconnect BLE' : 'Connect BLE'}</button>
          <button type="button" class="btn" style="min-height:31px; padding:0 10px; font-size:12px;" data-action="reset-thermal-hours">Reset Thermal Hrs</button>
          <button type="button" class="btn" style="min-height:31px; padding:0 10px; font-size:12px; background:#F0FDF4; color:#166534; border-color:#86EFAC;" data-action="reset-ml-auto">Return to Auto ML</button>
        </div>
        <div class="mono mgmt-ctrl-tel-grid">
          <div class="mgmt-ctrl-tel-tile"><div style="font-size:10px; color:#64748B;">INNER CHAMBER</div><strong>${mgmtInnerT.toFixed(1)}°C · ${mgmtInnerRh.toFixed(0)}% RH</strong></div>
          <div class="mgmt-ctrl-tel-tile"><div style="font-size:10px; color:#64748B;">OUTER AMBIENT</div><strong>${mgmtOuterT.toFixed(1)}°C · ${mgmtOuterRh.toFixed(0)}% RH</strong></div>
          <div class="mgmt-ctrl-tel-tile"><div style="font-size:10px; color:#64748B;">GAS · THERMAL</div><strong>${Math.round(mgmtGas)} ppm · ${mgmtThermal.toFixed(1)} °C·h</strong></div>
          <div class="mgmt-ctrl-tel-tile"><div style="font-size:10px; color:#64748B;">SHELF LIFE</div><strong>Grade ${mgmtGrade} · ${mgmtRem.toFixed(1)} h</strong></div>
          <div class="mgmt-ctrl-tel-tile span-2"><div style="font-size:10px; color:#64748B;">BATTERY · SOLAR</div><strong>${mgmtBatPct.toFixed(0)}%${mgmtBatV != null ? ` (${mgmtBatV.toFixed(2)}V)` : ''} · ${mgmtSolar ? 'Solar ON' : 'Standby'}</strong></div>
        </div>
        <div style="background:#F8FAF9; border:1px solid #E2E8E4; border-radius:10px; padding:9px 11px;">
          <div style="display:flex; justify-content:space-between; align-items:center; font-size:12px; font-weight:700; margin-bottom:4px;">
            <span>Fan Speed: <span class="mono" id="mgmtLiveFanVal">${mgmtFanDuty}%</span></span>
            <span class="kpi-badge ${appState.protoMlEcoFan ? 'badge-green' : 'badge-amber'}" id="mgmtLiveFanMode">${appState.protoMlEcoFan ? 'Auto ML' : 'Manual'}</span>
          </div>
          <input type="range" class="range-slider" id="mgmtLiveFanSlider" min="0" max="100" step="1" value="${mgmtFanDuty}" style="touch-action:pan-y; width:100%;" />
        </div>
        <div style="background:#F8FAF9; border:1px solid #E2E8E4; border-radius:10px; padding:9px 11px; display:flex; justify-content:space-between; align-items:center; gap:8px; flex-wrap:wrap;">
          <div>
            <div style="font-size:12px; font-weight:700;">Water Pump: <span class="mono" id="mgmtLivePumpVal">${mgmtPumpOn ? 'ON' : 'OFF'}</span></div>
            <div style="font-size:11px; color:#64748B;" id="mgmtLivePumpMode">${appState.protoMlAuto ? 'Auto ML' : 'Manual override'}</div>
          </div>
          <div style="display:flex; gap:5px; flex-wrap:wrap;">
            <button type="button" class="btn ${appState.protoMlAuto ? 'btn-primary' : ''}" style="min-height:30px; padding:0 9px; font-size:11.5px;" data-action="mgmt-pump-cmd" data-val="auto">Auto</button>
            <button type="button" class="btn ${!appState.protoMlAuto && mgmtPumpOn ? 'btn-primary' : ''}" style="min-height:30px; padding:0 9px; font-size:11.5px;" data-action="mgmt-pump-cmd" data-val="on">ON</button>
            <button type="button" class="btn ${!appState.protoMlAuto && !mgmtPumpOn ? 'btn-primary' : ''}" style="min-height:30px; padding:0 9px; font-size:11.5px;" data-action="mgmt-pump-cmd" data-val="off">OFF</button>
          </div>
        </div>
      </div>
    `;

    const ctrlTab = appState.mgmtCtrlTab || 'dataset';
    const ctrlBodyHtml = ctrlTab === 'telemetry'
      ? telemetryTabHtml
      : (ctrlTab === 'mcycle' ? mcycleTabHtml : renderMgmtControlDatasetHtml(rows, batches, maxIdx));

    root.innerHTML = `
      <div class="mgmt-ov-top-grid">
        <div class="mgmt-ov-col">
          <div class="mgmt-ov-head">
            <div class="seg-control">
              <button type="button" class="seg-btn ${isProto ? 'active' : ''}" data-action="unit-mode" data-val="prototype">Prototype 40L (470×330×300 mm)</button>
              <button type="button" class="seg-btn ${!isProto ? 'active' : ''}" data-action="unit-mode" data-val="commercial">Commercial Bin 480L</button>
            </div>
            ${P.isControlBatch(ctx.batch) ? `<div style="display:inline-flex; align-items:center; gap:6px; background:#F1F5F9; border:1px solid #CBD5E1; color:#334155; border-radius:999px; padding:4px 10px; font-size:0.74rem; font-weight:700;"><span>Control Batch · Simulated AgroCool</span></div>` : ''}
          </div>
          <div class="mgmt-3d-shell">
            <div id="mgmt3dSlot" style="width:100%; height:554px; min-height:0;"></div>
            <div class="mgmt-3d-mob-guard ${appState.mobile3dUnlocked ? 'unlocked' : ''}" id="mgmt3dMobGuard" aria-hidden="true"></div>
            <button type="button" class="mgmt-3d-mob-btn ${appState.mobile3dUnlocked ? 'active' : ''}" id="mgmt3dMobBtn" data-action="toggle-mob-3d">${appState.mobile3dUnlocked ? 'Done (scroll page)' : 'Tap to rotate 3D'}</button>
          </div>
        </div>

        <div class="mgmt-ov-col">
          <div class="mgmt-ov-head">
            <h3 class="mgmt-ov-ctrl-title">Control</h3>
          </div>
          <div class="mgmt-ctrl-card" id="mgmtControlCard">
            <div class="mgmt-ctrl-tabs" role="tablist" aria-label="Control panels">
              <button type="button" role="tab" aria-selected="${ctrlTab === 'dataset'}" class="mgmt-ctrl-tab ${ctrlTab === 'dataset' ? 'active' : ''}" data-action="mgmt-ctrl-tab" data-val="dataset">Dataset</button>
              <button type="button" role="tab" aria-selected="${ctrlTab === 'telemetry'}" class="mgmt-ctrl-tab ${ctrlTab === 'telemetry' ? 'active' : ''}" data-action="mgmt-ctrl-tab" data-val="telemetry">Telemetry</button>
              <button type="button" role="tab" aria-selected="${ctrlTab === 'mcycle'}" class="mgmt-ctrl-tab ${ctrlTab === 'mcycle' ? 'active' : ''}" data-action="mgmt-ctrl-tab" data-val="mcycle">M-Cycle</button>
            </div>
            <div class="mgmt-ctrl-body" id="mgmtCtrlBody">${ctrlBodyHtml}</div>
          </div>
        </div>
      </div>

      ${renderMgmtHeadlineStrip(ctx)}

      <div class="mgmt-swipe-row">
        ${renderSwipeStackHtml('tempHumid', 'Temp & Humid', kpis.cards)}
        ${renderSwipeStackHtml('pumpFan', 'Pump & Fan', pumpCardsList)}
      </div>

      ${opBannerHtml}

      <div class="subtabs-bar">
        <button type="button" class="subtab-btn ${appState.mgmtSubtab === 'thermal' ? 'active' : ''}" data-action="mgmt-subtab" data-val="thermal">Thermal &amp; Airflow</button>
        <button type="button" class="subtab-btn ${appState.mgmtSubtab === 'ai' ? 'active' : ''}" data-action="mgmt-subtab" data-val="ai">Explainable Edge-AI</button>
        <button type="button" class="subtab-btn ${appState.mgmtSubtab === 'balance' ? 'active' : ''}" data-action="mgmt-subtab" data-val="balance">Heat Balance &amp; Impact</button>
      </div>
      ${subtabHtml}
    `;

    // Mount persistent 3D viewer (zero-reset!) — tallied with live ESP32 readings when connected
    const h3d = window.innerWidth <= 1024 ? 360 : 554;
    mountVault3D('mgmt3dSlot', isProto ? 'prototype' : 'commercial', h3d, {
      temp_now: isProto && liveBle ? mgmtInnerT : sim.t_chamber_c,
      rh_now: isProto && liveBle ? mgmtInnerRh : sim.rh_chamber_pct,
      gas_now: isProto && liveBle ? mgmtGas : sim.eff_gas_ppm,
      pred_rem: isProto && liveBle ? mgmtRem : kpis.simRem,
      grade: isProto && liveBle ? mgmtGrade : kpis.simGrade,
      water_pct: ctx.water_pct, scrubber_pct: ctx.scrubber_pct,
      selected_batch: isProto ? `${ctx.batch} (7.5 kg)` : '480 L Bin (140 kg)',
      ambient_temp: mgmtOuterT, ambient_rh: mgmtOuterRh, supply_temp: sim.t_supply_c,
      vtot_ls: sim.v_total_ls, v_prod_ls: sim.v_product_ls, work_split_pct: Math.round(cfg.work_split_pct),
      scrubber_mode: sim.scrubber_mode, scrubber_gas_reduction_pct: sim.scrubber_gas_reduction_pct,
      viewer_mode: 'full', ui_mode: 'management', show_ambient: true,
    });

    // Plot active sub-tab charts
    if (appState.mgmtSubtab === 'thermal') {
      const plotSplit = (elId) => {
        const yMin = Math.min(sim.t_dp_c, ...sweepRows.map((d) => d.t_supply_c)) - 0.8;
        const yMax = Math.max(sim.t_wb_c, ...sweepRows.map((d) => d.t_chamber_c)) + 0.8;
        plotChart(elId, [
          { x: sweepRows.map((d) => d.r_pct), y: sweepRows.map((d) => d.t_chamber_c), mode: 'lines+markers', name: 'Box temp (°C)', line: { color: '#15803D', width: 3 }, marker: { size: 6 }, hovertemplate: '<b>Box temp</b><br>(%{x:.0f}%, %{y:.2f} °C)<extra></extra>' },
          { x: sweepRows.map((d) => d.r_pct), y: sweepRows.map((d) => d.t_supply_c), mode: 'lines+markers', name: 'Cooler air out (°C)', line: { color: '#0F766E', width: 2.5 }, marker: { size: 5 }, hovertemplate: '<b>Cooler air out</b><br>(%{x:.0f}%, %{y:.2f} °C)<extra></extra>' },
          { x: [bestPt.r_pct], y: [bestPt.t_chamber_c], mode: 'markers', name: `Optimal r=${bestPt.r_pct}%`, marker: { size: 12, color: '#D97706', symbol: 'star', line: { color: '#0F172A', width: 1 } }, hovertemplate: `<b>Optimal r=${bestPt.r_pct}%</b><br>(%{x:.0f}%, %{y:.2f} °C)<extra></extra>` },
        ], {
          height: 340,
          margin: { l: 58, r: 16, t: 48, b: 56 },
          xaxis: { title: { text: 'Wet exhaust split r (%)', standoff: 8 }, tickvals: [20, 30, 40, 50, 60, 70], ticktext: ['20%', '30%', '40%', '50%', '60%', '70%'] },
          yaxis: { title: { text: 'Temp (°C)', standoff: 6 }, range: [yMin, yMax] },
          shapes: [
            { type: 'line', xref: 'paper', x0: 0, x1: 1, y0: sim.t_wb_c, y1: sim.t_wb_c, line: { dash: 'dot', color: '#94A3B8', width: 1.2 } },
            { type: 'line', xref: 'paper', x0: 0, x1: 1, y0: sim.t_dp_c, y1: sim.t_dp_c, line: { dash: 'dash', color: '#0F766E', width: 1.2 } },
          ],
          annotations: [
            { xref: 'paper', x: 0.99, y: sim.t_wb_c, text: `Wet-bulb ${sim.t_wb_c.toFixed(1)} °C`, showarrow: false, xanchor: 'right', yanchor: 'bottom', yshift: 4, bgcolor: 'rgba(255,255,255,0.92)', font: { size: 12, color: '#475569' } },
            { xref: 'paper', x: 0.99, y: sim.t_dp_c, text: `Dew-point ${sim.t_dp_c.toFixed(1)} °C`, showarrow: false, xanchor: 'right', yanchor: 'top', yshift: -4, bgcolor: 'rgba(255,255,255,0.92)', font: { size: 12, color: '#0F766E' } },
          ],
        });
      };
      plotSplit('mgmtChartLeft');
      const yMin2 = Math.min(...sim.t_dry_profile, ...sim.t_wet_profile, sim.t_wb_c) - 1;
      const yMax2 = Math.max(...sim.t_dry_profile, ...sim.t_wet_profile, sim.t_amb_c) + 1.2;
      plotChart('mgmtChartRight', [
        {
          x: sim.x_mm,
          y: sim.t_dry_profile,
          mode: 'lines',
          name: `Air going down (cooled to ${sim.t_supply_c.toFixed(1)}°C)`,
          line: { color: '#0F766E', width: 3 },
          hovertemplate: `<b>Air going down (cooled to ${sim.t_supply_c.toFixed(1)}°C)</b><br>(%{x:.2f} mm, %{y:.2f} °C)<extra></extra>`,
        },
        {
          x: sim.x_mm,
          y: sim.t_wet_profile,
          mode: 'lines',
          name: 'Exhaust going up (carries heat out)',
          line: { color: '#D97706', width: 2.5 },
          hovertemplate: '<b>Exhaust going up (carries heat out)</b><br>(%{x:.2f} mm, %{y:.2f} °C)<extra></extra>',
        },
        {
          x: sim.x_mm,
          y: sim.t_surf_profile,
          mode: 'lines',
          name: 'Wet cellulose pad surface',
          line: { color: '#15803D', width: 2, dash: 'dot' },
          visible: 'legendonly',
          hovertemplate: '<b>Wet cellulose pad surface</b><br>(%{x:.2f} mm, %{y:.2f} °C)<extra></extra>',
        },
      ], {
        height: 340,
        margin: { l: 58, r: 16, t: 48, b: 56 },
        xaxis: { title: { text: 'Distance down plate (mm)', standoff: 8 } },
        yaxis: { title: { text: 'Temp (°C)', standoff: 6 }, range: [yMin2, yMax2] },
        shapes: [{ type: 'line', xref: 'paper', x0: 0, x1: 1, y0: sim.t_wb_c, y1: sim.t_wb_c, line: { dash: 'dot', color: '#94A3B8', width: 1.2 } }],
        annotations: [
          { xref: 'paper', x: 0.99, y: sim.t_wb_c, text: `WB ${sim.t_wb_c.toFixed(1)} °C`, showarrow: false, xanchor: 'right', yanchor: 'bottom', yshift: 4, bgcolor: 'rgba(255,255,255,0.92)', font: { size: 12, color: '#475569' } },
          { x: sim.x_mm[0], y: sim.t_dry_profile[0], text: `${sim.t_amb_c.toFixed(0)}°C in`, showarrow: false, xanchor: 'left', yanchor: 'bottom', yshift: 4, bgcolor: 'rgba(255,255,255,0.92)', font: { size: 12, color: '#0F766E' } },
          { x: sim.x_mm[sim.x_mm.length - 1], y: sim.t_dry_profile[sim.t_dry_profile.length - 1], text: `${sim.t_supply_c.toFixed(1)}°C out`, showarrow: false, xanchor: 'right', yanchor: 'top', yshift: -4, bgcolor: 'rgba(255,255,255,0.92)', font: { size: 12, color: '#0F766E' } },
        ],
      });
    } else if (appState.mgmtSubtab === 'ai') {
      const exp = aiExp || P.explainPrediction(P.ESP32_WEIGHTS, rows, aiCtx);
      const finalVal = Math.max(0, exp.base + exp.deltas.reduce((s, [, d]) => s + d, 0));
      plotChart('mgmtShapChart', [{
        type: 'waterfall',
        x: ['Dataset Avg', ...exp.deltas.map(([l]) => l), 'Predicted'],
        y: [exp.base, ...exp.deltas.map(([, d]) => d), finalVal],
        measure: ['absolute', ...exp.deltas.map(() => 'relative'), 'total'],
        text: [`${exp.base.toFixed(1)} h`, ...exp.deltas.map(([, d]) => `${d >= 0 ? '+' : ''}${d.toFixed(1)} h`), `${finalVal.toFixed(1)} h`],
        textposition: 'outside', cliponaxis: false,
        hovertemplate: '<b>%{x}</b><br>%{text}<extra></extra>',
        increasing: { marker: { color: '#15803D' } }, decreasing: { marker: { color: '#DC2626' } }, totals: { marker: { color: '#0F172A' } },
      }], { height: 340, showlegend: false, margin: { t: 24, b: 60, l: 52, r: 24 }, yaxis: { title: 'Predicted remaining hours (h)' } });

      const bRows = aiBatchRows || rows.filter((r) => String(r.batch_id) === String(ctx.batch));
      const xs = bRows.map((_, i) => i);
      const preds = aiBatchPreds || bRows.map((r) => P.predictHours(P.ESP32_WEIGHTS, r.temp, r.rh, r.gas, r.thermal_hours));
      const traces = [];
      if (aiTrialLabels && aiTrialLabels.some((v) => v != null)) {
        traces.push({ x: xs, y: aiTrialLabels, mode: 'lines+markers', name: 'Measured (trial label)', line: { color: '#F59E0B', width: 2.2, dash: 'dot' }, marker: { size: 5 } });
      }
      traces.push({ x: xs, y: preds, mode: 'lines+markers', name: 'Model prediction', line: { color: '#15803D', width: 2.8 }, marker: { size: 5 } });
      const modelShapes = [
        { type: 'line', x0: ctx.step, x1: ctx.step, yref: 'paper', y0: 0, y1: 1, line: { dash: 'dot', color: '#0F172A', width: 1 } },
        { type: 'line', xref: 'paper', x0: 0, x1: 1, y0: 48, y1: 48, line: { dash: 'dot', color: '#CBD5E1', width: 1 } },
        { type: 'line', xref: 'paper', x0: 0, x1: 1, y0: 24, y1: 24, line: { dash: 'dot', color: '#CBD5E1', width: 1 } },
      ];
      const modelAnnots = [
        { xref: 'paper', x: 1.01, y: 48, text: 'Grade A ≥48h', showarrow: false, xanchor: 'left', font: { size: 11, color: '#64748B' } },
        { xref: 'paper', x: 1.01, y: 24, text: 'Grade B ≥24h', showarrow: false, xanchor: 'left', font: { size: 11, color: '#64748B' } },
      ];
      if (appState.aiExplainSource === 'simulated') {
        modelShapes.push({ type: 'line', xref: 'paper', x0: 0, x1: 1, y0: aiCtx.pred_rem, y1: aiCtx.pred_rem, line: { dash: 'dash', color: '#0F766E', width: 1.6 } });
        modelAnnots.push({ xref: 'paper', x: 1.01, y: aiCtx.pred_rem, text: `Sim ${aiCtx.pred_rem.toFixed(1)}h`, showarrow: false, xanchor: 'left', font: { size: 11, color: '#0F766E' } });
      }
      plotChart('mgmtModelChart', traces, {
        height: 340, margin: { t: 46, b: 60, l: 52, r: 82 },
        xaxis: { title: 'Reading #' }, yaxis: { title: 'Remaining hours (h)' },
        shapes: modelShapes,
        annotations: modelAnnots,
      });
    }

    bindMgmtStripEvents();
    bindMgmtEngEvents();
    bindSwipeStacks();
  }

  function renderMgmtTrends() {
    parkAllVault3D();
    const root = document.getElementById('appRoot');
    const allRows = getActiveRows();
    const allBatches = getUniqueBatches(allRows);
    const cooledIds = allBatches.filter(P.isCooledBatch);
    const ctrlIds = allBatches.filter(P.isControlBatch);

    const keepSet = appState.trendsCooledFilter === 'ALL'
      ? new Set(allBatches)
      : new Set([appState.trendsCooledFilter, ...ctrlIds]);
    const rows = allRows.filter((r) => keepSet.has(String(r.batch_id)));
    const cooledRows = rows.filter((r) => P.isCooledBatch(r.batch_id));
    const ctrlRows = rows.filter((r) => P.isControlBatch(r.batch_id));
    const hasBoth = cooledRows.length > 0 && ctrlRows.length > 0;

    const avg = (arr, k) => arr.length ? arr.reduce((s, r) => s + Number(r[k] || 0), 0) / arr.length : null;
    const max = (arr, k) => arr.length ? Math.max(...arr.map((r) => Number(r[k] || 0))) : null;

    const cT = avg(cooledRows, 'temp') ?? avg(rows, 'temp') ?? 0;
    const aT = avg(ctrlRows, 'temp');
    const cRh = avg(cooledRows, 'rh') ?? avg(rows, 'rh') ?? 0;
    const aRh = avg(ctrlRows, 'rh');
    const cGas = max(cooledRows, 'gas') ?? max(rows, 'gas') ?? 0;
    const aGas = max(ctrlRows, 'gas');
    const cLife = max(cooledRows, 'remaining_hours') ?? max(rows, 'remaining_hours') ?? 0;
    const aLife = max(ctrlRows, 'remaining_hours');

    const badge = appState.isPreviewData ? '<span class="kpi-badge badge-amber">Preview data</span>' : '<span class="kpi-badge badge-green">Live trial</span>';

    // Summary table
    const visibleBatches = getUniqueBatches(rows);
    const summary = visibleBatches.map((bid) => {
      const grp = rows.filter((r) => String(r.batch_id) === bid);
      return {
        bid, count: grp.length, avgT: avg(grp, 'temp'), avgRh: avg(grp, 'rh'),
        peakGas: max(grp, 'gas'), initLife: max(grp, 'remaining_hours'),
      };
    });
    const bestT = summary.length >= 2 ? Math.min(...summary.map((s) => s.avgT)) : null;
    const bestRhDist = summary.length >= 2 ? Math.min(...summary.map((s) => Math.abs(s.avgRh - 85))) : null;
    const bestGas = summary.length >= 2 ? Math.min(...summary.map((s) => s.peakGas)) : null;
    const bestLife = summary.length >= 2 ? Math.max(...summary.map((s) => s.initLife)) : null;

    const fmtBest = (v, dec, isB) => isB ? `<strong style="color:#15803D; font-weight:800;">${v.toFixed(dec)}</strong>` : v.toFixed(dec);

    root.innerHTML = `
      <div style="display:flex; align-items:end; justify-content:space-between; flex-wrap:wrap; gap:12px; margin-bottom:14px;">
        <div style="min-width:260px; flex:0 1 360px;">
          <label class="field-label">Compare cooled crate vs Ambient Control</label>
          <select class="select-field" id="tCooledSel">
            <option value="ALL" ${appState.trendsCooledFilter === 'ALL' ? 'selected' : ''}>All cooled crates</option>
            ${cooledIds.map((b) => `<option value="${esc(b)}" ${appState.trendsCooledFilter === b ? 'selected' : ''}>${esc(b)}</option>`).join('')}
          </select>
        </div>
        <div style="font-size:12.5px; color:#475569; padding-bottom:8px;">
          Comparing against Ambient Control: <strong style="color:#0F172A;">${ctrlIds.length ? esc(ctrlIds.join(', ')) : 'None'}</strong>
        </div>
      </div>

      <div class="mgmt-kpi-grid-4">
        <div class="kpi-card"><div class="kpi-top"><span class="kpi-label">Avg temp (°C)</span>${badge}</div><div class="kpi-value">${cT.toFixed(1)} °C <span style="font-size:12.5px; font-weight:600; color:#475569;">vs ${aT != null ? `${aT.toFixed(1)}°` : '—'}</span></div><div style="margin-top:8px;"><span class="kpi-badge badge-green">${hasBoth ? `↓ ${(aT - cT).toFixed(1)} °C cooler vs ambient` : 'No ambient control'}</span></div></div>
        <div class="kpi-card"><div class="kpi-top"><span class="kpi-label">Avg humidity (%)</span>${badge}</div><div class="kpi-value">${cRh.toFixed(1)}% <span style="font-size:12.5px; font-weight:600; color:#475569;">vs ${aRh != null ? `${aRh.toFixed(0)}%` : '—'}</span></div><div style="margin-top:8px;"><span class="kpi-badge ${cRh >= 80 && cRh <= 92 ? 'badge-green' : 'badge-amber'}">${hasBoth ? `Optimal 80–92% · +${(cRh - aRh).toFixed(0)}% vs ambient` : 'Target 80–92% RH'}</span></div></div>
        <div class="kpi-card"><div class="kpi-top"><span class="kpi-label">Peak gas (ppm)</span>${badge}</div><div class="kpi-value">${cGas.toFixed(0)} <span style="font-size:12.5px; font-weight:600; color:#475569;">vs ${aGas != null ? `${aGas.toFixed(0)} ppm` : '—'}</span></div><div style="margin-top:8px;"><span class="kpi-badge badge-green">${hasBoth && aGas > 0 ? `↓ ${(((aGas - cGas) / aGas) * 100).toFixed(0)}% lower vs ambient` : 'No ambient control'}</span></div></div>
        <div class="kpi-card"><div class="kpi-top"><span class="kpi-label">Initial shelf life (h)</span>${badge}</div><div class="kpi-value">${cLife.toFixed(0)} h <span style="font-size:12.5px; font-weight:600; color:#475569;">vs ${aLife != null ? `${aLife.toFixed(0)} h` : '—'}</span></div><div style="margin-top:8px;"><span class="kpi-badge badge-teal">${hasBoth ? `+${(cLife - aLife).toFixed(0)} h longer vs ambient` : 'No ambient control'}</span></div></div>
      </div>

      <div class="grid-2" style="margin-bottom:16px;">
        <div class="chart-card"><div style="font-size:0.95rem; font-weight:800; margin-bottom:4px;">Chamber temperature: AgroCool vs Ambient control</div><div id="trendsTempChart" style="width:100%; height:360px;"></div></div>
        <div class="chart-card"><div style="font-size:0.95rem; font-weight:800; margin-bottom:4px;">Remaining Grade-A shelf-life trajectory</div><div id="trendsLifeChart" style="width:100%; height:360px;"></div></div>
      </div>

      <div class="sec-title">Batch comparison summary</div>
      <div class="data-table-wrap">
        <table class="data-table">
          <thead><tr><th>Batch</th><th style="text-align:right;">Readings</th><th style="text-align:right;">Avg temp (°C)</th><th style="text-align:right;">Avg humidity (%)</th><th style="text-align:right;">Peak gas (ppm)</th><th style="text-align:right;">Initial shelf life (h)</th></tr></thead>
          <tbody>${summary.map((s) => `
            <tr>
              <td><div style="font-weight:800; color:#0F172A;">${esc(s.bid)}</div><div style="font-size:12px; color:#475569;">${P.batchGroupLabel(s.bid)}</div></td>
              <td class="mono" style="text-align:right;">${s.count}</td>
              <td class="mono" style="text-align:right;">${fmtBest(s.avgT, 2, bestT != null && Math.abs(s.avgT - bestT) < 1e-6)}</td>
              <td class="mono" style="text-align:right;">${fmtBest(s.avgRh, 1, bestRhDist != null && Math.abs(Math.abs(s.avgRh - 85) - bestRhDist) < 1e-6)}</td>
              <td class="mono" style="text-align:right;">${fmtBest(s.peakGas, 0, bestGas != null && Math.abs(s.peakGas - bestGas) < 1e-6)}</td>
              <td class="mono" style="text-align:right;">${fmtBest(s.initLife, 1, bestLife != null && Math.abs(s.initLife - bestLife) < 1e-6)}</td>
            </tr>`).join('')}</tbody>
        </table>
      </div>
    `;

    const buildTraces = (yKey) => {
      const cooledPal = ['#15803D', '#0F766E', '#16A34A'];
      const ambPal = ['#D97706', '#B45309', '#92400E'];
      let ci = 0, ai = 0;
      return visibleBatches.map((bid) => {
        const grp = rows.filter((r) => String(r.batch_id) === bid && r[yKey] != null);
        const t0 = grp[0]?.created_at ? Date.parse(grp[0].created_at) : null;
        const xs = grp.map((r, i) => (t0 && r.created_at ? +((Date.parse(r.created_at) - t0) / 3600000).toFixed(2) : i));
        const isC = P.isCooledBatch(bid);
        const col = isC ? cooledPal[ci++ % 3] : ambPal[ai++ % 3];
        return {
          x: xs, y: grp.map((r) => Number(r[yKey])), mode: 'lines+markers', name: P.formatBatchLabel(bid),
          line: { color: col, width: isC ? 3 : 2.3, dash: isC ? 'solid' : 'dot' }, marker: { size: 6 },
        };
      });
    };

    plotChart('trendsTempChart', buildTraces('temp'), {
      height: 360, margin: { l: 50, r: 90, t: 44, b: 48 },
      xaxis: { title: 'Hours in storage (h)' }, yaxis: { title: 'Temperature (°C)' },
      shapes: [{ type: 'rect', xref: 'paper', x0: 0, x1: 1, y0: 22, y1: 26, fillcolor: 'rgba(21,128,61,0.09)', line: { width: 0 } }],
      annotations: [{ xref: 'paper', x: 1.01, y: 24, text: '<b>Target</b><br>22–26 °C', showarrow: false, xanchor: 'left', font: { size: 12, color: '#15803D' } }],
    });
    plotChart('trendsLifeChart', buildTraces('remaining_hours'), {
      height: 360, margin: { l: 50, r: 90, t: 44, b: 48 },
      xaxis: { title: 'Hours in storage (h)' }, yaxis: { title: 'Remaining hours (h)' },
      shapes: [
        { type: 'line', xref: 'paper', x0: 0, x1: 1, y0: 48, y1: 48, line: { dash: 'dot', color: '#94A3B8', width: 1.3 } },
        { type: 'line', xref: 'paper', x0: 0, x1: 1, y0: 24, y1: 24, line: { dash: 'dot', color: '#94A3B8', width: 1.3 } },
      ],
      annotations: [
        { xref: 'paper', x: 1.01, y: 48, text: '<b>Grade A</b><br>≥ 48 h', showarrow: false, xanchor: 'left', font: { size: 12.5, color: '#15803D' } },
        { xref: 'paper', x: 1.01, y: 24, text: '<b>Grade B</b><br>≥ 24 h', showarrow: false, xanchor: 'left', font: { size: 12.5, color: '#D97706' } },
      ],
    });

    document.getElementById('tCooledSel')?.addEventListener('change', (e) => {
      appState.trendsCooledFilter = e.target.value;
      renderAll();
    });
  }

  function renderMgmtRoi() {
    parkAllVault3D();
    const root = document.getElementById('appRoot');
    const allPresets = getAllCropPresets();
    if (!allPresets[appState.roiPreset]) appState.roiPreset = P.BANANA_KEY;
    const preset = allPresets[appState.roiPreset];

    const { crates: activeCrates } = buildFarmerCrates(getActiveRows());
    const nActiveCooled = Math.max(1, activeCrates.length);
    const avgActiveKg = activeCrates.length ? +(activeCrates.reduce((s, c) => s + c.weight_kg, 0) / activeCrates.length).toFixed(2) : appState.roiBatchKg;
    const nBoxes = appState.roiSyncBoxes ? nActiveCooled : appState.roiNumBoxes;
    const effBatchKg = appState.roiSyncBoxes ? avgActiveKg : appState.roiBatchKg;

    const m = P.computeRoiMetrics({
      produce_kg_per_batch: effBatchKg, batches_per_month: appState.roiBatchesMo,
      spoil_no_cool: appState.roiSpoilAmb / 100, spoil_cool: appState.roiSpoilCool / 100,
      p_normal: appState.roiPNormal, distress_bonus: appState.roiDistressBonus, capex: appState.roiCapex,
      kmno4_cost: appState.roiKmno4Cost, kmno4_life_batches: appState.roiKmno4Life,
      cellulose_cost: appState.roiCelluloseCost, cellulose_life_months: appState.roiCelluloseLifeMo,
      coir_cost: appState.roiCoirCost, coir_life_months: appState.roiCoirLifeMo,
      battery_cost: appState.roiBatteryCost, battery_life_months: appState.roiBatteryLifeMo,
      n_units: nBoxes,
    });

    const salesKey = appState.farmerPageMode === 'Demo Data' ? 'farmerDemoSales' : 'farmerSales';
    const fSales = appState[salesKey] || [];
    const totalLoggedRm = fSales.reduce((s, r) => s + Number(r.amount_rm || 0), 0);
    const totalLoggedKg = fSales.reduce((s, r) => s + Number(r.weight_kg || 0), 0);
    const useFarmer = fSales.length > 0 && totalLoggedRm > 0;
    const avgSaleBatch = useFarmer ? totalLoggedRm / fSales.length : 0;
    const effNetMo = useFarmer ? (avgSaleBatch - m.open_crate_rev_batch - m.opex_per_batch) * appState.roiBatchesMo * nBoxes : m.net_benefit_mo;
    const effAnnual = effNetMo * 12;
    const effProfit1yr = effAnnual - m.capex;
    const effRoiPct = m.capex > 0 ? (effProfit1yr / m.capex) * 100 : 0;
    const effPb = effNetMo > 0 ? m.capex / effNetMo : null;

    const co2Yr = m.saved_kg_yr * P.CO2E_FACTOR_KG_PER_KG;
    const fleetLbl = `${nBoxes} ${nBoxes === 1 ? 'box' : 'boxes'}`;
    const customKeys = Object.keys(appState.customCropPresets).filter((k) => k !== P.BANANA_KEY);

    root.innerHTML = `
      <div class="roi-layout">
        <div>
          <div style="display:flex; justify-content:space-between; align-items:center; gap:8px; margin-bottom:12px;">
            <div class="sec-title" style="margin:0;">Farm &amp; crop assumptions</div>
            <button type="button" class="btn" style="min-height:34px;" data-action="roi-reset">Reset defaults</button>
          </div>

          <div style="display:flex; align-items:center; justify-content:space-between; gap:10px; margin-bottom:6px;">
            <label class="toggle-row">
              <input type="checkbox" class="toggle-input" id="rSyncBoxes" ${appState.roiSyncBoxes ? 'checked' : ''} />
              <span class="toggle-switch"></span>
              <span>Sync active cooled boxes (${nActiveCooled} active)</span>
            </label>
            <input type="number" class="input-field" id="rNumBoxes" value="${nBoxes}" min="1" max="100" step="1" ${appState.roiSyncBoxes ? 'disabled' : ''} style="width:86px;" />
          </div>
          <div style="font-size:12px; color:#64748B; margin-bottom:12px;">Scaling total CAPEX, profit &amp; CO₂e for <strong>${nBoxes} AgroCool ${nBoxes === 1 ? 'box' : 'boxes'}</strong>${appState.roiSyncBoxes ? ` (auto-synced · avg <strong>${avgActiveKg.toFixed(1)} kg/box</strong>)` : ' (manual fleet estimate)'}</div>

          <div style="display:grid; grid-template-columns:1fr auto; gap:8px; align-items:end; margin-bottom:4px;">
            <div>
              <label class="field-label">Crop preset</label>
              <select class="select-field" id="rPresetSel">
                ${Object.keys(allPresets).map((k) => `<option value="${esc(k)}" ${k === appState.roiPreset ? 'selected' : ''}>${esc(k)}</option>`).join('')}
              </select>
            </div>
            <div class="popover-wrap auto-w">
              <button type="button" class="btn btn-strip" data-pop="popAddCrop">+ Add Crop</button>
              <div class="popover-body" id="popAddCrop">
                <div style="font-weight:800; font-size:0.88rem; margin-bottom:8px;">Add Custom Crop Preset</div>
                <label class="field-label">Crop name</label><input type="text" class="input-field" id="ccName" placeholder="e.g., Papaya (Eksotika)" style="margin-bottom:8px;" />
                <div class="grid-2" style="gap:8px; margin-bottom:8px;">
                  <div><label class="field-label">Price (RM/kg)</label><input type="number" class="input-field" id="ccPrice" value="4.50" step="0.2" /></div>
                  <div><label class="field-label">kg / batch</label><input type="number" class="input-field" id="ccKg" value="7.5" step="0.5" /></div>
                </div>
                <div class="grid-2" style="gap:8px; margin-bottom:8px;">
                  <div><label class="field-label">Ambient loss %</label><input type="number" class="input-field" id="ccS0" value="30" /></div>
                  <div><label class="field-label">AgroCool loss %</label><input type="number" class="input-field" id="ccS1" value="8" /></div>
                </div>
                <label class="field-label">Distress discount (RM/kg)</label><input type="number" class="input-field" id="ccDisc" value="1.00" step="0.1" style="margin-bottom:8px;" />
                <label class="field-label">Price note (optional)</label><input type="text" class="input-field" id="ccNote" placeholder="FAMA farm-gate..." style="margin-bottom:10px;" />
                <button type="button" class="btn btn-primary" style="width:100%;" data-action="save-custom-crop">Save Crop</button>
                ${customKeys.length ? `<div style="border-top:1px solid #E2E8E4; margin-top:10px; padding-top:8px; display:flex; gap:6px;"><select class="select-field" id="ccDelSel">${customKeys.map((k) => `<option value="${esc(k)}">${esc(k)}</option>`).join('')}</select><button type="button" class="btn" data-action="del-custom-crop">Delete</button></div>` : ''}
              </div>
            </div>
          </div>
          <div style="font-size:12px; color:#64748B; margin-bottom:12px;">Price source — <strong>FAMA</strong>: ${esc(preset.fama_range)}</div>

          <div class="grid-2" style="gap:10px; margin-bottom:12px;">
            <div><label class="field-label">CAPEX (RM)</label><input type="number" class="input-field" id="rCapex" value="${appState.roiCapex}" step="25" /><div style="font-size:11.5px; color:#64748B; margin-top:3px;">Source: <strong>team estimate</strong> (net BOM)</div></div>
            <div><label class="field-label">Market price (RM/kg)</label><input type="number" class="input-field" id="rPrice" value="${appState.roiPNormal}" step="0.2" /><div style="font-size:11.5px; color:#64748B; margin-top:3px;">Source: <strong>FAMA</strong> (Malaysia)</div></div>
          </div>

          <div style="margin-bottom:12px;">
            <label class="field-label">Batches per month (per box): <strong class="mono">${appState.roiBatchesMo}</strong></label>
            <input type="range" class="range-slider" id="rBatchesMo" min="2" max="24" step="1" value="${appState.roiBatchesMo}" />
          </div>

          <div class="grid-2" style="gap:10px; margin-bottom:12px;">
            <div><label class="field-label">Ambient loss (%)</label><input type="number" class="input-field" id="rSpoilAmb" value="${appState.roiSpoilAmb}" min="5" max="80" /><div style="font-size:11.5px; color:#64748B; margin-top:3px;">Source: <strong>FAO</strong> (20–40% range)</div></div>
            <div><label class="field-label">AgroCool loss (%)</label><input type="number" class="input-field" id="rSpoilCool" value="${appState.roiSpoilCool}" min="0" max="50" /><div style="font-size:11.5px; color:#64748B; margin-top:3px;">Source: <strong>team estimate</strong></div></div>
          </div>

          <details class="ag-expander" data-exp-id="roi_distress" ${appState.expandedPanels.roi_distress ? 'open' : ''}>
            <summary>Pricing &amp; distress-sale · P_distress RM ${m.p_distress.toFixed(2)}/kg (team estimate)</summary>
            <div class="exp-body">
              <label class="field-label" style="margin-top:8px;">Distress discount B (RM/kg)</label>
              <input type="number" class="input-field" id="rDistress" value="${appState.roiDistressBonus}" min="0" max="10" step="0.1" />
              <div style="font-size:12px; color:#64748B; margin-top:6px;">Derived distressed baseline: <strong>P_distress = RM ${m.p_distress.toFixed(2)}/kg</strong> (P_normal − B).</div>
            </div>
          </details>

          <details class="ag-expander" data-exp-id="roi_opex" ${appState.expandedPanels.roi_opex ? 'open' : ''}>
            <summary>Maintenance / OPEX · RM ${m.opex_mo.toFixed(2)}/month (team estimate)</summary>
            <div class="exp-body">
              <div class="grid-2" style="gap:8px; margin-top:8px;">
                <div><label class="field-label">Cellulose pad (RM)</label><input type="number" class="input-field" id="rCellCost" value="${appState.roiCelluloseCost}" step="0.5" /></div>
                <div><label class="field-label">Cellulose life (months)</label><input type="number" class="input-field" id="rCellLife" value="${appState.roiCelluloseLifeMo}" min="1" /></div>
                <div><label class="field-label">Coconut coir (RM)</label><input type="number" class="input-field" id="rCoirCost" value="${appState.roiCoirCost}" step="0.5" /></div>
                <div><label class="field-label">Coir life (months)</label><input type="number" class="input-field" id="rCoirLife" value="${appState.roiCoirLifeMo}" min="1" /></div>
                <div><label class="field-label">Battery replacement (RM)</label><input type="number" class="input-field" id="rBatCost" value="${appState.roiBatteryCost}" step="5" /></div>
                <div><label class="field-label">Battery life (months)</label><input type="number" class="input-field" id="rBatLife" value="${appState.roiBatteryLifeMo}" min="6" step="6" /></div>
              </div>
              <div style="font-size:12px; color:#64748B; margin-top:8px;">Electricity: <strong>RM 0</strong> (off-grid solar lid) · Ethylene control: <strong>RM 0</strong> (ML active fan gas-purge) · Water: <strong>negligible</strong> (&lt; RM 0.10/month).</div>
            </div>
          </details>
        </div>

        <div class="roi-right-sticky">
          <div class="roi-hero-payback">
            <div style="display:flex; align-items:center; justify-content:space-between; gap:8px; flex-wrap:wrap;">
              <span class="roi-sec-lbl">Payback period</span>
              <span class="kpi-badge ${effPb != null && effPb <= 12 ? 'badge-green' : 'badge-amber'}">${useFarmer ? 'From Farmer Earnings · Recovers within 1 yr' : (effPb != null && effPb <= 12 ? 'Recovers CAPEX within 1 year' : 'Longer than 12 months')}</span>
            </div>
            <div class="mono" style="font-size:2.35rem; font-weight:800; color:#0F172A; line-height:1.1; margin:6px 0 8px;">${fmtMonths(effPb)}</div>
            <div class="roi-sec-foot">CAPEX (RM ${m.capex.toFixed(2)}) ÷ monthly net benefit (RM ${effNetMo.toFixed(2)}/month after OPEX) · ${useFarmer ? `Based on ${fSales.length} Farmer Mode sales (RM ${totalLoggedRm.toFixed(2)} logged)` : 'Projected from assumed inputs (no Farmer Mode sales recorded yet)'}</div>
          </div>

          <div class="roi-sec-grid">
            <div class="roi-sec-card"><div style="display:flex; justify-content:space-between;"><span class="roi-sec-lbl">1-yr ROI</span><span class="kpi-badge ${effRoiPct >= 0 ? 'badge-teal' : 'badge-amber'}">Annual return</span></div><div class="roi-sec-val">${effRoiPct.toFixed(1)}%</div><div class="roi-sec-foot">1-year net profit divided by total CAPEX (RM ${m.capex.toFixed(2)}).</div></div>
            <div class="roi-sec-card"><div style="display:flex; justify-content:space-between;"><span class="roi-sec-lbl">1-yr net profit (${fleetLbl})</span><span class="kpi-badge ${effProfit1yr >= 0 ? 'badge-green' : 'badge-amber'}">${useFarmer ? `Farmer Earnings (${fSales.length} logged)` : 'Projected'}</span></div><div class="roi-sec-val">RM ${effProfit1yr.toLocaleString('en-MY', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</div><div class="roi-sec-foot">${useFarmer ? `Farmer Earnings: RM ${totalLoggedRm.toFixed(2)} (${totalLoggedKg.toFixed(1)} kg) annualized − OPEX − CAPEX.` : `12 × RM ${effNetMo.toFixed(2)}/month projected net minus RM ${m.capex.toFixed(2)} CAPEX.`}</div></div>
            <div class="roi-sec-card"><div style="display:flex; justify-content:space-between;"><span class="roi-sec-lbl">${nBoxes > 1 ? 'Total CAPEX' : 'Unit CAPEX'}</span><span class="kpi-badge badge-slate">${fleetLbl} · BOM</span></div><div class="roi-sec-val">RM ${m.capex.toFixed(2)}</div><div class="roi-sec-foot">${nBoxes > 1 ? `RM ${m.unit_capex.toFixed(2)}/box × ${nBoxes} boxes` : 'Prototype hardware build cost excluding reusable tools.'}</div></div>
            <div class="roi-sec-card"><div style="display:flex; justify-content:space-between;"><span class="roi-sec-lbl">Monthly OPEX</span><span class="kpi-badge badge-amber">RM ${m.opex_per_batch.toFixed(2)}/batch</span></div><div class="roi-sec-val">RM ${m.opex_mo.toFixed(2)}/month</div><div class="roi-sec-foot">Cellulose + coir + battery replacement (RM ${Math.round(m.opex_yr)}/yr; solar &amp; fan purge = RM 0).</div></div>
          </div>

          <div class="climate-banner">
            <div style="font-size:12px; text-transform:uppercase; letter-spacing:.06em; opacity:0.88;">Annual climate &amp; food security impact (model estimate)</div>
            <div style="font-size:1.05rem; margin-top:3px;">Prevents <strong>${Math.round(m.saved_kg_yr)} kg/year</strong> of produce spoilage &amp; avoids ~<strong>${Math.round(co2Yr)} kg CO₂e/year</strong></div>
          </div>
          <div style="font-size:12px; color:#475569; margin:0 0 12px 2px;">Estimated at ${P.CO2E_FACTOR_KG_PER_KG.toFixed(1)} kg CO₂e per kg of produce saved.</div>

          <div class="chart-card">
            <div style="font-size:0.96rem; font-weight:800; color:#0F172A; margin-bottom:4px;">12-month farmer cashflow &amp; break-even (net of OPEX)</div>
            <div id="roiCashChart" style="width:100%; height:290px;"></div>
          </div>
        </div>
      </div>

      <details class="ag-expander" data-exp-id="roi_sources" ${appState.expandedPanels.roi_sources ? 'open' : ''} style="margin-top:16px;">
        <summary>Data sources &amp; methodology (Malaysian crop presets &amp; climate impact)</summary>
        <div class="exp-body">
          <ul style="margin:10px 0 4px; padding-left:20px; font-size:13.5px; color:#334155; line-height:1.7;">
            <li><strong>Crop farm-gate price presets (<code class="mono" style="background:#F0FDF4; color:#166534; padding:1px 6px; border-radius:5px; font-size:12px;">FAMA</code>):</strong> typical farm-gate (<em>Peringkat Ladang</em>) ranges published by <strong>FAMA</strong> (Federal Agricultural Marketing Authority Malaysia) via its Agri Market Information portal (<a href="https://www.fama.gov.my" target="_blank" rel="noopener noreferrer" style="color:#0284C7;">fama.gov.my</a>). Farmers can override any preset with their own price.</li>
            <li><strong>Post-harvest loss benchmarks (<code class="mono" style="background:#F0FDF4; color:#166534; padding:1px 6px; border-radius:5px; font-size:12px;">FAO</code>, 20–40%):</strong> based on <strong>FAO</strong> SDG Indicator 12.3 and tropical fruit &amp; vegetable post-harvest loss assessments (<a href="https://www.fao.org" target="_blank" rel="noopener noreferrer" style="color:#0284C7;">fao.org</a>).</li>
            <li><strong>Carbon factor (<code class="mono" style="background:#F0FDF4; color:#166534; padding:1px 6px; border-radius:5px; font-size:12px;">${P.CO2E_FACTOR_KG_PER_KG.toFixed(1)} kg CO₂e / kg</code> saved):</strong> conservative estimate combining field-grown produce footprints and avoided landfill methane, informed by FAO <em>Food Wastage Footprint</em> studies.</li>
            <li><strong>Unit CAPEX, batch weight, cadence, distress discount &amp; OPEX (<code class="mono" style="background:#F0FDF4; color:#166534; padding:1px 6px; border-radius:5px; font-size:12px;">team estimate</code>):</strong> based on prototype purchasing receipts and trial operating assumptions.</li>
          </ul>
        </div>
      </details>
    `;

    const months = Array.from({ length: 13 }, (_, i) => i);
    const cum = months.map((mo) => -m.capex + mo * effNetMo);
    const yLo = Math.min(...cum, -100) * 1.12;
    const yHi = Math.max(...cum, 100) * 1.18;
    const shapes = [{ type: 'line', xref: 'paper', x0: 0, x1: 1, y0: 0, y1: 0, line: { dash: 'dash', color: '#94A3B8' } }];
    const anns = [{ xref: 'paper', x: 0.01, y: 0, text: 'Break-even', showarrow: false, xanchor: 'left', yanchor: 'bottom', font: { size: 12, color: '#475569' } }];
    if (effPb != null && effPb > 0 && effPb <= 12) {
      shapes.push({ type: 'line', x0: effPb, x1: effPb, yref: 'paper', y0: 0, y1: 1, line: { dash: 'dot', color: '#F59E0B', width: 1.6 } });
      anns.push({ x: effPb, yref: 'paper', y: 0.12, text: `Payback ${fmtMonths(effPb)}`, showarrow: false, xanchor: 'left', xshift: 6, bgcolor: 'rgba(255,255,255,0.92)', font: { size: 12, color: '#92400E' } });
    }
    plotChart('roiCashChart', [{
      x: months, y: cum, mode: 'lines+markers', name: 'Cumulative net profit (RM)',
      line: { color: '#15803D', width: 3 }, marker: { size: 6, color: '#15803D' },
      fill: 'tozeroy', fillcolor: 'rgba(21,128,61,0.10)',
    }], {
      height: 290, showlegend: false, margin: { t: 20, b: 48, l: 62, r: 18 },
      xaxis: { title: 'Month', range: [-0.3, 12.3], dtick: 2, autorange: false, fixedrange: true },
      yaxis: { title: 'Net profit (RM)', range: [yLo, yHi], autorange: false, fixedrange: true },
      shapes, annotations: anns,
    });

    bindRoiEvents();
  }

  function renderMgmtHardware() {
    parkAllVault3D();
    const root = document.getElementById('appRoot');
    const rows = getActiveRows();
    const batches = getUniqueBatches(rows);
    const w = P.ESP32_WEIGHTS;
    const sgn = (v) => (v >= 0 ? '+' : '−');
    const eqWrapped = `Remaining Hours = max(0, ${w.bias.toFixed(2)} ${sgn(w.w_temp)} ${Math.abs(w.w_temp).toFixed(2)}·Temp ${sgn(w.w_rh)} ${Math.abs(w.w_rh).toFixed(2)}·RH ${sgn(w.w_gas)} ${Math.abs(w.w_gas).toFixed(2)}·Gas ${sgn(w.w_thermal)} ${Math.abs(w.w_thermal).toFixed(2)}·ThermalHours)`;
    const cppCode = `// Raw-space unscaled weights synced with firmware/ml_export/model_weights.h\nstatic constexpr float SHELF_BIAS           = ${w.bias.toFixed(6)}f;\nstatic constexpr float SHELF_W_TEMP         = ${w.w_temp.toFixed(6)}f;\nstatic constexpr float SHELF_W_RH           = ${w.w_rh.toFixed(6)}f;\nstatic constexpr float SHELF_W_GAS          = ${w.w_gas.toFixed(6)}f;\nstatic constexpr float SHELF_W_THERMAL      = ${w.w_thermal.toFixed(6)}f;\n\n// Variable Fan Speed Ridge + Active Ethylene Gas-Purge Hysteresis\nstatic constexpr float FAN_BIAS             = ${w.fan_bias.toFixed(6)}f;\nstatic constexpr float FAN_W_TEMP           = ${w.fan_w_temp.toFixed(6)}f;\nstatic constexpr float FAN_W_RH             = ${w.fan_w_rh.toFixed(6)}f;\nstatic constexpr float FAN_W_GAS            = ${w.fan_w_gas.toFixed(6)}f;\nstatic constexpr float GAS_PURGE_ON_PPM     = ${w.gas_purge_on_ppm.toFixed(1)}f;\nstatic constexpr float GAS_PURGE_OFF_PPM    = ${w.gas_purge_off_ppm.toFixed(1)}f;\nstatic constexpr int   GAS_PURGE_MIN_FAN_PCT = ${w.gas_purge_min_fan_pct};`;

    const pinout = [
      ['AHT20 (temp & RH)', 'I²C 3.3V', 'GPIO 21 (SDA), 22 (SCL)', 'Chamber microclimate'],
      ['MQ-135 (spoilage gas)', 'Analog ADC', 'GPIO 34 (5V → 1 kΩ + 2 kΩ divider)', 'Volatile headspace gas'],
      ['SSD1306 OLED 128×64', 'I²C 0x3C', 'GPIO 21 (SDA), 22 (SCL)', 'Offline grade & hours'],
      ['Status LEDs G / Y / R', 'Digital out', 'GPIO 25, 26, 27 (220 Ω)', 'Grade A: G (≥48h) · B: Y · C: Y+R · D: R (<8h)'],
      ['Internal NVS flash', 'Preferences.h', 'On-chip', 'Persists cumulative thermalHours'],
    ];

    const realEval = appState.isPreviewData ? [] : rows.filter((r) => r.remaining_hours != null);

    root.innerHTML = `
      <div class="grid-2">
        <div>
          <div class="sec-title" style="margin-top:0;">ESP32 Ridge shelf-life model weights</div>
          <div style="display:flex; align-items:center; flex-wrap:wrap; gap:8px; margin:2px 0 10px;">
            <span class="kpi-badge badge-amber" style="white-space:normal; max-width:100%; border-radius:12px; padding:5px 10px; line-height:1.35; overflow-wrap:anywhere;">ESP32 Firmware Weights · Prototype baseline (pending field calibration)</span>
            <span style="font-size:12.5px; color:#475569; font-weight:600;">${rows.length} rows · ${batches.length} batches in view</span>
          </div>

          <div style="background:#FFFFFF; border:1px solid #E2E8E4; border-left:4px solid #D97706; border-radius:12px; padding:11px 14px; margin-bottom:12px; display:flex; align-items:center; justify-content:space-between; flex-wrap:wrap; gap:8px;">
            <span style="font-size:13px; font-weight:700; color:#0F172A;">Validation: Pending field trial calibration</span>
            <span class="kpi-badge badge-teal">Exact parity with model_weights.h</span>
          </div>

          <div class="chart-card" style="margin-bottom:12px;">
            <div style="font-size:12px; font-weight:800; text-transform:uppercase; letter-spacing:.06em; color:#475569; margin-bottom:6px;">Shelf-life prediction formula (Ridge model)</div>
            <div class="mono" style="font-size:13.5px; font-weight:700; color:#0F172A; background:#F8FAF9; border:1px solid #E2E8E4; border-radius:10px; padding:10px 12px; line-height:1.65; overflow-wrap:break-word;">${eqWrapped}</div>
            <div style="font-size:12px; color:#64748B; margin-top:8px;">Synced with ESP32 model_weights.h (computed in full float precision)</div>
          </div>

          <details class="ag-expander" data-exp-id="hw_cpp" ${appState.expandedPanels.hw_cpp ? 'open' : ''}>
            <summary>Developer: Copy C++ Firmware Weights (full precision · model_weights.h)</summary>
            <div class="exp-body">
              <div style="position:relative; margin-top:8px;">
                <pre class="mono" id="cppWeightsPre" style="font-size:12px; background:#0F172A; color:#E2E8F0; border-radius:10px; padding:12px; overflow-x:auto; margin:0;">${esc(cppCode)}</pre>
                <button type="button" class="btn" style="position:absolute; top:8px; right:8px; min-height:28px; font-size:11.5px; padding:0 10px;" data-action="copy-cpp">Copy</button>
              </div>
            </div>
          </details>

          <div class="sec-title">Predicted vs measured shelf life</div>
          ${realEval.length
            ? `<div class="chart-card"><div id="hwPredMeasChart" style="width:100%; height:280px;"></div></div>`
            : `<div style="background:#FFFFFF; border:1px dashed #CBD5E1; border-radius:14px; padding:26px 18px; text-align:center;">
                <div style="font-size:14px; font-weight:800; color:#334155;">Waiting for trial results</div>
                <div style="font-size:12.5px; color:#64748B; margin-top:4px;">This chart plots only real measured shelf-life values. It will populate automatically once live bench-trial batches are logged or uploaded.</div>
              </div>`}
        </div>

        <div>
          <div class="sec-title" style="margin-top:0;">Edge-to-cloud execution flow</div>
          <div class="chart-card" style="margin-bottom:14px;">
            <div class="flow-grid">
              <div class="flow-box" style="background:#F0FDF4; border:1px solid #BBF7D0;"><div style="font-size:12.5px; font-weight:800; color:#166534;">Sensors</div><div style="font-size:12px; color:#334155;">AHT20 · MQ-135</div></div>
              <div class="flow-arrow" style="font-size:16px; font-weight:800; color:#0F766E; text-align:center;">→</div>
              <div class="flow-box" style="background:#F0FDFA; border:1px solid #99F6E4;"><div style="font-size:12.5px; font-weight:800; color:#0F766E;">ESP32</div><div style="font-size:12px; color:#334155;">Ridge · 3 sec</div></div>
              <div class="flow-arrow" style="font-size:16px; font-weight:800; color:#0F766E; text-align:center;">→</div>
              <div class="flow-box" style="background:#FFFBEB; border:1px solid #FDE68A;"><div style="font-size:12.5px; font-weight:800; color:#92400E;">LEDs + Supabase</div><div style="font-size:12px; color:#334155;">Offline LED · POST</div></div>
              <div class="flow-arrow" style="font-size:16px; font-weight:800; color:#0F766E; text-align:center;">→</div>
              <div class="flow-box" style="background:#F0FDF4; border:1px solid #BBF7D0;"><div style="font-size:12.5px; font-weight:800; color:#166534;">Dashboard</div><div style="font-size:12px; color:#334155;">Farmer · Mgmt</div></div>
            </div>
          </div>

          <div class="sec-title">ESP32 Dev Module pinout</div>
          <div class="data-table-wrap">
            <table class="data-table">
              <thead><tr><th>Component</th><th>Interface</th><th>ESP32 pin</th><th>Role</th></tr></thead>
              <tbody>${pinout.map(([c, inf, pin, role]) => `
                <tr><td style="font-weight:700; color:#0F172A;">${esc(c)}</td><td>${esc(inf)}</td><td class="mono" style="font-size:12px;">${esc(pin)}</td><td>${esc(role)}</td></tr>`).join('')}</tbody>
            </table>
          </div>
        </div>
      </div>
    `;

    if (realEval.length) {
      const actuals = realEval.map((r) => Number(r.remaining_hours));
      const preds = realEval.map((r) => P.predictHours(w, r.temp, r.rh, r.gas, r.thermal_hours));
      const lim = Math.max(...actuals, ...preds, 10) * 1.08;
      plotChart('hwPredMeasChart', [
        { x: [0, lim], y: [0, lim], mode: 'lines', name: 'Ideal (y = x)', line: { color: '#94A3B8', dash: 'dash', width: 1.5 } },
        { x: actuals, y: preds, mode: 'markers', name: 'Trial readings', marker: { size: 8, color: '#15803D', opacity: 0.85 } },
      ], { height: 280, xaxis: { title: 'Measured shelf life (h)' }, yaxis: { title: 'Predicted shelf life (h)' } });
    }
  }

  // =========================================================================
  // 10. EVENT BINDERS & MODALS
  // =========================================================================
  function bindMgmtStripEvents() {
    document.getElementById('mDatasetSel')?.addEventListener('change', (e) => {
      appState.dataSource = e.target.value;
      appState.selBatch = null;
      renderAll();
    });
    document.getElementById('mBatchSel')?.addEventListener('change', (e) => {
      appState.selBatch = e.target.value;
      const bRows = getActiveRows().filter((r) => String(r.batch_id) === String(appState.selBatch));
      appState.selStep = Math.max(0, bRows.length - 1);
      renderAll();
    });
    document.getElementById('mStepSlider')?.addEventListener('input', (e) => {
      appState.selStep = Number(e.target.value);
      renderAll();
    });
    document.getElementById('mAmbTempIn')?.addEventListener('change', (e) => {
      appState.ambientRef = Math.min(42, Math.max(25, Number(e.target.value) || 33));
      renderAll();
    });
    document.getElementById('mAmbRhIn')?.addEventListener('change', (e) => {
      appState.ambientRh = Math.min(95, Math.max(40, Number(e.target.value) || 65));
      renderAll();
    });
    document.getElementById('mAutoRefTog')?.addEventListener('change', (e) => {
      appState.liveAutoRefresh = e.target.checked;
      renderAll();
    });
    document.getElementById('mAutoRefIv')?.addEventListener('change', (e) => {
      appState.liveRefreshInterval = e.target.value;
      renderAll();
    });
    document.getElementById('mFileUpload')?.addEventListener('change', async (e) => {
      const files = Array.from(e.target.files || []);
      if (!files.length) return;
      let addedCount = 0;
      let totalNewRows = 0;
      for (const file of files) {
        try {
          const text = await file.text();
          let parsed = [];
          if (file.name.toLowerCase().endsWith('.json')) {
            const raw = JSON.parse(text);
            parsed = Array.isArray(raw) ? raw : (raw.readings || raw.data || []);
          } else {
            const lines = text.trim().split(/\r?\n/);
            const hdr = lines[0].split(',').map((h) => h.trim().toLowerCase());
            for (let i = 1; i < lines.length; i++) {
              if (!lines[i].trim()) continue;
              const vals = lines[i].split(',');
              const obj = {};
              hdr.forEach((h, j) => { obj[h] = vals[j]?.trim(); });
              parsed.push(obj);
            }
          }
          const fallbackBatch = file.name.replace(/\.[^.]+$/, '') || `Uploaded_${appState.uploadedFiles.length + 1}`;
          const fallbackBaseMs = Date.now() - Math.max(0, parsed.length - 1) * 60000;
          const num = (v) => (v !== null && v !== undefined && v !== '' && Number.isFinite(Number(v)) ? Number(v) : null);
          const boolVal = (v) => {
            if (v === null || v === undefined || v === '') return null;
            if (typeof v === 'boolean') return v;
            const s = String(v).trim().toLowerCase();
            if (s === 'true' || s === '1' || s === 'yes' || s === 'on') return true;
            if (s === 'false' || s === '0' || s === 'no' || s === 'off') return false;
            return null;
          };
          const fileRows = parsed.map((r, i) => {
            const rawTs = r.created_at || r.Created_At || r.recorded_at || r.Recorded_At;
            const row = {
              id: i + 1,
              batch_id: r.batch_id || r.BatchID || r.batchid || fallbackBatch,
              crate_id: r.crate_id || r.Crate_ID || 'crate-01',
              temp: Number(r.temp ?? r.Temp),
              rh: Number(r.rh ?? r.RH),
              gas: Number(r.gas ?? r.Gas),
              thermal_hours: Number(r.thermal_hours ?? r.Thermal_Hours ?? 0),
              remaining_hours: num(r.remaining_hours ?? r.Remaining_Hours),
              temp_out: num(r.temp_out ?? r.Temp_Out),
              rh_out: num(r.rh_out ?? r.RH_Out),
              fan_duty_pct: num(r.fan_duty_pct ?? r.Fan_Duty_Pct),
              pump_on: boolVal(r.pump_on ?? r.Pump_On),
              solar_charging: boolVal(r.solar_charging ?? r.Solar_Charging),
              battery_pct: num(r.battery_pct ?? r.Battery_Pct),
              battery_v: num(r.battery_v ?? r.Battery_V),
              uptime_sec: num(r.uptime_sec),
              created_at: rawTs || new Date(fallbackBaseMs + i * 60000).toISOString(),
            };
            const act = num(r.actual_remaining_hours ?? r.trial_remaining_hours ?? r.measured_remaining_hours);
            if (act !== null) row.actual_remaining_hours = act;
            return row;
          }).filter((r) => Number.isFinite(r.temp) && Number.isFinite(r.rh));

          const existingIdx = appState.uploadedFiles.findIndex((f) => f.name === file.name);
          if (existingIdx >= 0) {
            appState.uploadedFiles[existingIdx] = { name: file.name, rows: fileRows };
          } else {
            appState.uploadedFiles.push({ name: file.name, rows: fileRows });
          }
          addedCount += 1;
          totalNewRows += fileRows.length;
        } catch (err) {
          showToast(`Could not parse ${file.name}: ${err.message}`);
        }
      }
      e.target.value = '';
      appState.uploadedRows = appState.uploadedFiles.flatMap((f) => f.rows).map((r, idx) => ({ ...r, id: idx + 1 }));
      appState.uploadedFileName = appState.uploadedFiles.map((f) => f.name).join(', ');
      if (!appState.selBatch) appState.selBatch = null;
      if (addedCount > 0) {
        showToast(`Added ${totalNewRows} readings from ${addedCount === 1 ? files[0].name : `${addedCount} files`} (${appState.uploadedRows.length} total)`);
        renderAll();
      }
    });
  }

  function bindMgmtEngEvents() {
    const bindNum = (id, key, isBool = false) => {
      const el = document.getElementById(id);
      if (!el) return;
      el.addEventListener(el.type === 'range' ? 'input' : 'change', () => {
        appState[key] = isBool ? el.checked : (el.tagName === 'SELECT' ? el.value : Number(el.value));
        renderAll();
      });
    };
    bindNum('pMlAuto', 'protoMlAuto', true);
    bindNum('pMlEco', 'protoMlEcoFan', true);
    bindNum('pSplit', 'protoWorkSplit');
    bindNum('pFan', 'protoFanSpeed');
    bindNum('pPumpMin', 'protoPumpOnMin');
    bindNum('cNFans', 'commNFans');
    bindNum('cFanModel', 'commFanModel');
    bindNum('cSplit', 'commWorkSplit');
    bindNum('cInsul', 'commInsulType');
    bindNum('cWallMm', 'commWallInsulMm');
    bindNum('cFanSpd', 'commFanSpeed');

    // Smooth Management Live Fan Speed Slider (0-100%, zero DOM rebuild mid-drag -> smooth on mobile!)
    const mSlider = document.getElementById('mgmtLiveFanSlider');
    if (mSlider) {
      const idx = appState.farmerCrateIdx || 0;
      const sendMgmtFan = (pct, immediate = false) => {
        if (bleFanThrottleTimer) { clearTimeout(bleFanThrottleTimer); bleFanThrottleTimer = null; }
        if (immediate) sendBleCommand({ fan_duty_pct: pct });
        else bleFanThrottleTimer = setTimeout(() => { bleFanThrottleTimer = null; sendBleCommand({ fan_duty_pct: pct }); }, 140);
      };
      const startD = () => { appState._isDraggingSlider = true; };
      const endD = () => {
        appState._isDraggingSlider = false;
        const pct = Math.max(0, Math.min(100, Math.round(Number(mSlider.value))));
        appState.protoMlEcoFan = false;
        appState.protoFanSpeed = pct;
        appState.farmerFanOverride[idx] = `${pct}%`;
        sendMgmtFan(pct, true);
      };
      mSlider.addEventListener('pointerdown', startD);
      mSlider.addEventListener('touchstart', startD, { passive: true });
      mSlider.addEventListener('pointerup', endD);
      mSlider.addEventListener('touchend', endD);
      mSlider.addEventListener('change', endD);
      mSlider.addEventListener('input', (e) => {
        const pct = Math.max(0, Math.min(100, Math.round(Number(e.target.value))));
        appState.protoMlEcoFan = false;
        appState.protoFanSpeed = pct;
        appState.farmerFanOverride[idx] = `${pct}%`;
        const vEl = document.getElementById('mgmtLiveFanVal');
        if (vEl) vEl.textContent = `${pct}%`;
        const mEl = document.getElementById('mgmtLiveFanMode');
        if (mEl) { mEl.textContent = 'Manual'; mEl.className = 'kpi-badge badge-amber'; }
        sendMgmtFan(pct, false);
      });
    }
  }

  function bindRoiEvents() {
    const bind = (id, key, isBool = false) => {
      const el = document.getElementById(id);
      if (!el) return;
      el.addEventListener(el.type === 'range' ? 'input' : 'change', () => {
        appState[key] = isBool ? el.checked : Number(el.value);
        renderAll();
      });
    };
    bind('rSyncBoxes', 'roiSyncBoxes', true);
    bind('rNumBoxes', 'roiNumBoxes');
    bind('rCapex', 'roiCapex');
    bind('rPrice', 'roiPNormal');
    bind('rBatchKg', 'roiBatchKg');
    bind('rBatchesMo', 'roiBatchesMo');
    bind('rSpoilAmb', 'roiSpoilAmb');
    bind('rSpoilCool', 'roiSpoilCool');
    bind('rDistress', 'roiDistressBonus');
    bind('rKmno4Cost', 'roiKmno4Cost');
    bind('rKmno4Life', 'roiKmno4Life');
    bind('rCellCost', 'roiCelluloseCost');
    bind('rCellLife', 'roiCelluloseLifeMo');
    bind('rCoirCost', 'roiCoirCost');
    bind('rCoirLife', 'roiCoirLifeMo');
    bind('rBatCost', 'roiBatteryCost');
    bind('rBatLife', 'roiBatteryLifeMo');

    document.getElementById('rPresetSel')?.addEventListener('change', (e) => {
      appState.roiPreset = e.target.value;
      const p = getAllCropPresets()[e.target.value] || P.BUILTIN_CROP_PRESETS.Banana;
      appState.roiPNormal = p.price_rm_kg;
      appState.roiBatchKg = p.batch_kg;
      appState.roiBatchesMo = p.batches_per_month;
      appState.roiSpoilAmb = p.spoilage_ambient;
      appState.roiSpoilCool = p.spoilage_agrocool;
      appState.roiDistressBonus = p.distress_bonus;
      renderAll();
    });
  }

  function openModal(html) {
    document.getElementById('agModalContent').innerHTML = html;
    document.getElementById('agModalBackdrop').classList.add('open');
  }

  function closeModal() {
    document.getElementById('agModalBackdrop').classList.remove('open');
  }

  function openFarmerRoiModal() {
    const m = appState._activeFarmerRoi;
    const sel = appState._activeFarmerSel;
    if (!m || !sel) return;
    openModal(`
      <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:10px;">
        <h3 style="margin:0; font-size:1.1rem;">Per-Batch Value &amp; Protected Gain Formula</h3>
        <button type="button" class="btn btn-icon" data-action="close-modal">✕</button>
      </div>
      <div style="font-size:12.5px; color:#475569; margin-bottom:12px;">Live breakdown for <strong>${esc(sel.crate_id)} · ${esc(sel.crop_short)}</strong> (${m.q_batch.toFixed(1)} kg, <strong>Grade ${m.grade}</strong>) — ${esc(m.grade_note)}</div>
      <div style="background:#F8FAF9; border:1px solid #E2E8E4; border-radius:12px; padding:12px; font-size:13px; line-height:1.7;">
        <div><strong>Est. Crate Value:</strong> <span class="mono">${m.agrocool_sellable_kg_batch.toFixed(2)} kg × RM ${m.p_batch_achieved.toFixed(2)} = RM ${m.est_crate_value_batch.toFixed(2)}</span></div>
        <div><strong>Ambient Baseline Revenue:</strong> <span class="mono">${m.baseline_sellable_kg_batch.toFixed(2)} kg × RM ${m.p_distress.toFixed(2)} = RM ${m.open_crate_rev_batch.toFixed(2)}</span></div>
        <div><strong>Gross Gain:</strong> <span class="mono">RM ${m.gross_benefit_batch.toFixed(2)}</span></div>
        <div><strong>OPEX / batch (4 items):</strong> <span class="mono">RM ${m.opex_mo.toFixed(2)}/month ÷ ${m.n_mo} = RM ${m.opex_per_batch.toFixed(2)}/batch</span></div>
        <div><strong>Net Protected Gain:</strong> <span class="mono" style="color:#15803D; font-weight:800;">RM ${m.net_protected_gain_batch.toFixed(2)} / batch</span></div>
      </div>
      <div style="margin-top:12px; background:#DCFCE7; color:#166534; border-radius:10px; padding:10px 12px; font-size:12.5px;">
        <strong>Zero Double-Counting Cross-Check:</strong> RM ${m.est_crate_value_batch.toFixed(2)} − RM ${m.open_crate_rev_batch.toFixed(2)} = RM ${(m.est_crate_value_batch - m.open_crate_rev_batch).toFixed(2)} (matches Gross Gain exactly).
      </div>
    `);
  }

  function openMarkSoldModal() {
    const sel = appState._activeFarmerSel;
    const m = appState._activeFarmerRoi;
    if (!sel || !m) return;
    openModal(`
      <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:10px;">
        <h3 style="margin:0; font-size:1.1rem;">Mark batch as sold</h3>
        <button type="button" class="btn btn-icon" data-action="close-modal">✕</button>
      </div>
      <div style="font-size:13.5px; font-weight:700; margin-bottom:10px;">${esc(sel.crate_id)} · ${esc(sel.crop_short)} (${sel.weight_kg.toFixed(1)} kg · Grade ${m.grade})</div>
      <label class="field-label">Weight sold (kg)</label>
      <input type="number" class="input-field" id="msKg" value="${sel.weight_kg.toFixed(1)}" min="0.1" max="${sel.weight_kg.toFixed(1)}" step="0.5" style="margin-bottom:10px;" />
      <label class="field-label">Amount received (RM)</label>
      <input type="number" class="input-field" id="msAmt" value="${m.est_crate_value_batch.toFixed(2)}" min="0.01" step="0.50" style="margin-bottom:14px;" />
      <div class="grid-2" style="gap:10px;">
        <button type="button" class="btn btn-primary" data-action="confirm-mark-sold">Confirm sale</button>
        <button type="button" class="btn" data-action="close-modal">Cancel</button>
      </div>
    `);
  }

  function openEditSaleModal(saleIdx) {
    const sales = appState[appState._activeSalesKey] || [];
    const rec = sales[saleIdx];
    if (!rec) return;
    openModal(`
      <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:10px;">
        <h3 style="margin:0; font-size:1.1rem;">Edit sale amount</h3>
        <button type="button" class="btn btn-icon" data-action="close-modal">✕</button>
      </div>
      <div style="font-size:13px; margin-bottom:10px;"><strong>${esc(rec.crate_id)} · ${esc(rec.fruit)} (${Number(rec.weight_kg).toFixed(1)} kg)</strong></div>
      <label class="field-label">Amount received (RM)</label>
      <input type="number" class="input-field" id="esAmt" value="${Number(rec.amount_rm).toFixed(2)}" min="0.01" step="0.50" style="margin-bottom:14px;" />
      <div class="grid-2" style="gap:10px;">
        <button type="button" class="btn btn-primary" data-action="confirm-edit-sale" data-val="${saleIdx}">Save</button>
        <button type="button" class="btn" data-action="close-modal">Cancel</button>
      </div>
    `);
  }

  // =========================================================================
  // 11. MASTER RENDERER + SINGLE LIVE UPDATE ENTRYPOINT (STEP 2 BLE HOOK)
  // =========================================================================
  function renderAll() {
    syncNavbar();
    if (appState.viewMode === 'farmer') {
      renderFarmerMode();
    } else if (appState.activeNav === 'trends') {
      renderMgmtTrends();
    } else if (appState.activeNav === 'roi') {
      renderMgmtRoi();
    } else if (appState.activeNav === 'hardware') {
      renderMgmtHardware();
    } else {
      renderMgmtOverview();
    }
  }

  /**
   * Single unified live-reading entrypoint used by Supabase Realtime, polling, AND Step 2 BLE Relay.
   * Updates appState and re-renders DOM/charts/3D HUD without ever resetting the 3D OrbitControls camera.
   */
  function applySyncedReading(row, { appendHistory = true } = {}) {
    if (!row || typeof row !== 'object') return;
    appState.syncedReading = row;
    if (appendHistory) {
      const exists = row.id != null && appState.history.some((r) => r.id === row.id);
      if (!exists) {
        if (appState.isPreviewData && !P.LEGACY_SEEDED_BATCH_IDS.has(String(row.batch_id))) {
          appState.isPreviewData = false;
          appState.history = [row];
        } else {
          appState.history.push(row);
          if (appState.history.length > CONFIG.HISTORY_LIMIT) appState.history.shift();
        }
      }
    }
    if (row.temp_out != null && Number.isFinite(Number(row.temp_out))) {
      appState.ambientRef = Number(row.temp_out);
    }
    if (row.rh_out != null && Number.isFinite(Number(row.rh_out))) {
      appState.ambientRh = Number(row.rh_out);
    }
    if (row.id != null) appState.lastSeenRowId = row.id;
    appState.lastCheckedAt = new Date();
    renderAll();
  }

  // =========================================================================
  // 11B. STEP 2 — WEB BLUETOOTH RELAY, DEADBAND FILTER & SUPABASE UPLOAD (OPTION B)
  // =========================================================================
  let bleDevice = null;
  let bleCharacteristic = null;
  let bleRxCharacteristic = null;
  let bleWakeLock = null;
  let bleRxBuffer = '';
  let bleUploadInFlight = false;
  let bleWriteQueue = Promise.resolve();
  let bleFanThrottleTimer = null;
  let blePump30sTimer = null;
  const bleTextDecoder = new TextDecoder('utf-8');
  const bleTextEncoder = new TextEncoder();

  function isControlInteractionBusy() {
    if (appState._isDraggingSlider) return true;
    const openCtrl = document.querySelector('#popFanCtrl.open, #popPumpCtrl.open, #popNewBatch.open');
    return Boolean(openCtrl);
  }

  function sendBleCommand(payloadObj, { notifyIfDisconnected = false } = {}) {
    const ackEl = document.getElementById('bleAckLiveBadge');
    if (!bleRxCharacteristic) {
      if (ackEl) {
        ackEl.textContent = 'Not connected to BLE — click Connect Bluetooth';
        ackEl.style.display = 'inline-flex';
      }
      if (notifyIfDisconnected) {
        showToast('Updated locally — click "Connect Bluetooth" to send to ESP32.');
      }
      return Promise.resolve(false);
    }
    const jsonStr = JSON.stringify(payloadObj) + '\n';
    const encoded = bleTextEncoder.encode(jsonStr);
    const CHUNK_SIZE = 20;
    console.log('[BLE TX]', jsonStr.trim());
    if (ackEl) {
      ackEl.textContent = `Sending ${jsonStr.trim()} ...`;
      ackEl.style.display = 'inline-flex';
    }

    // Serialize all GATT writes & chunk to <= 20 bytes for iOS Bluefy / Android / Desktop BLE MTU safety
    const task = bleWriteQueue.then(async () => {
      if (!bleRxCharacteristic) return false;
      const props = bleRxCharacteristic.properties || {};
      const canWriteNoResp = Boolean(props.writeWithoutResponse) && typeof bleRxCharacteristic.writeValueWithoutResponse === 'function';
      const canWriteWithResp = Boolean(props.write) && typeof bleRxCharacteristic.writeValueWithResponse === 'function';
      try {
        for (let offset = 0; offset < encoded.length; offset += CHUNK_SIZE) {
          const slice = encoded.slice(offset, offset + CHUNK_SIZE);
          if (canWriteNoResp) {
            try {
              await bleRxCharacteristic.writeValueWithoutResponse(slice);
            } catch (_) {
              if (canWriteWithResp) await bleRxCharacteristic.writeValueWithResponse(slice);
              else await bleRxCharacteristic.writeValue(slice);
            }
          } else if (canWriteWithResp) {
            await bleRxCharacteristic.writeValueWithResponse(slice);
          } else {
            await bleRxCharacteristic.writeValue(slice);
          }
          if (offset + CHUNK_SIZE < encoded.length) {
            await new Promise((res) => setTimeout(res, 15));
          }
        }
        return true;
      } catch (err) {
        console.warn('[BLE] Failed to send command to ESP32:', err);
        showToast(`BLE send failed: ${err?.message || 'disconnected'}`);
        return false;
      }
    });
    bleWriteQueue = task.catch(() => false);
    return task;
  }

  function handleBleAckPacket(ackObj) {
    console.log('[BLE RX ACK]', ackObj);
    appState.esp32Ack = ackObj;
    appState.esp32AckAtMs = Date.now();
    const idx = appState.farmerCrateIdx || 0;

    if (ackObj.fan_mode === 'manual' && ackObj.fan_duty_pct != null) {
      const duty = Math.max(0, Math.min(100, Math.round(Number(ackObj.fan_duty_pct))));
      appState.esp32FanMode = 'manual';
      appState.farmerFanOverride[idx] = `${duty}%`;
      appState.protoMlEcoFan = false;
      appState.protoFanSpeed = duty;
    } else if (ackObj.fan_mode === 'auto') {
      appState.esp32FanMode = 'auto';
      appState.farmerFanOverride[idx] = 'Auto';
      appState.protoMlEcoFan = true;
    }

    if (ackObj.pump_mode === 'manual' && ackObj.pump_on != null) {
      appState.esp32PumpMode = 'manual';
      appState.farmerPumpOverride[idx] = ackObj.pump_on ? 'Pump ON' : 'Pump OFF';
      appState.protoMlAuto = false;
      appState.protoPumpOnMin = ackObj.pump_on ? 2 : 0;
    } else if (ackObj.pump_mode === 'auto') {
      appState.esp32PumpMode = 'auto';
      appState.farmerPumpOverride[idx] = 'Auto';
      appState.protoMlAuto = true;
    }

    if (ackObj.thermal_hours != null && Number.isFinite(Number(ackObj.thermal_hours)) && appState.rawBleReading) {
      appState.rawBleReading.thermal_hours = +Number(ackObj.thermal_hours).toFixed(2);
    }

    const fanTxt = `${ackObj.fan_mode || 'auto'} (${ackObj.fan_duty_pct != null ? `${ackObj.fan_duty_pct}%` : '--'})`;
    const pumpTxt = `${ackObj.pump_mode || 'auto'} (${ackObj.pump_on ? 'ON' : 'OFF'})`;
    const thTxt = ackObj.thermal_hours != null ? ` · Thermal ${Number(ackObj.thermal_hours).toFixed(1)}°C·h` : '';
    showToast(`ESP32 Confirmed ✓ Fan: ${fanTxt} · Pump: ${pumpTxt}${thTxt}`);

    const ackEl = document.getElementById('bleAckLiveBadge');
    if (ackEl) {
      ackEl.textContent = `ACK ✓ Fan ${fanTxt} · Pump ${pumpTxt}`;
      ackEl.style.display = 'inline-flex';
    }
    updateBleCornerHud();
    if (!isControlInteractionBusy()) renderAll();
  }

  function updateBleCornerHud() {
    const corner = document.getElementById('ble-status-corner');
    if (!corner) return;
    if (!appState.isBleActive && appState.bleStatus !== 'connected') {
      corner.classList.remove('visible');
      corner.setAttribute('aria-hidden', 'true');
      return;
    }
    corner.classList.add('visible');
    corner.setAttribute('aria-hidden', 'false');

    const raw = appState.rawBleReading;
    let rawText = 'BLE Raw: Waiting for packet...';
    if (raw) {
      const tStr = Number.isFinite(raw.temp) ? `In ${raw.temp.toFixed(1)}°C/${raw.rh.toFixed(0)}%` : '--';
      const outStr = Number.isFinite(raw.temp_out) ? ` · Out ${raw.temp_out.toFixed(1)}°C/${Number.isFinite(raw.rh_out) ? raw.rh_out.toFixed(0) + '%' : '--'}` : '';
      const gStr = Number.isFinite(raw.gas) ? `${Math.round(raw.gas)} ppm` : '-- ppm';
      const fStr = raw.fan_duty_pct != null ? `Fan ${raw.fan_duty_pct}%` : (raw.fan_on != null ? `Fan ${raw.fan_on ? 'ON' : 'OFF'}` : 'Fan --');
      const pStr = raw.pump_on != null ? `Pump ${raw.pump_on ? 'ON' : 'OFF'}` : 'Pump --';
      rawText = `BLE: ${tStr}${outStr} · ${gStr} · ${fStr} · ${pStr}`;
    }

    let pillCls = 'holding';
    let pillTxt = 'Holding (within deadband)';
    if (appState.bleSyncStatus === 'error') {
      pillCls = 'error';
      pillTxt = appState.bleSyncMessage || 'Network offline — BLE active, retry pending';
    } else if (appState.bleSyncStatus === 'uploading') {
      pillCls = 'holding';
      pillTxt = 'Syncing to Supabase...';
    } else if (appState.bleSyncStatus === 'synced' && appState.lastSentAtMs > 0) {
      const agoSec = Math.max(0, Math.round((Date.now() - appState.lastSentAtMs) / 1000));
      pillCls = 'synced';
      pillTxt = `Synced ${agoSec}s ago`;
    } else if (appState.bleSyncStatus === 'holding' && appState.lastSentAtMs > 0) {
      const agoSec = Math.max(0, Math.round((Date.now() - appState.lastSentAtMs) / 1000));
      pillCls = 'holding';
      pillTxt = `Holding (within deadband) · Synced ${agoSec}s ago`;
    }

    corner.innerHTML = `
      <span style="display:inline-flex; align-items:center; gap:6px; font-weight:800; color:#0F766E;">
        <span class="live-dot-pulse" style="width:7px; height:7px; border-radius:50%; background:#0F766E; display:inline-block;"></span>
        BLE
      </span>
      <span class="ble-raw-mono">${esc(rawText)}</span>
      <span class="ble-sync-pill ${pillCls}">${esc(pillTxt)}</span>
    `;
  }

  // Keep "Synced X s ago" ticking smoothly every second while BLE is active
  setInterval(() => {
    if (appState.isBleActive || appState.bleStatus === 'connected') updateBleCornerHud();
  }, 1000);

  async function requestBleWakeLock() {
    try {
      if (navigator.wakeLock && typeof navigator.wakeLock.request === 'function') {
        bleWakeLock = await navigator.wakeLock.request('screen');
      }
    } catch (_) {
      bleWakeLock = null;
    }
  }

  async function releaseBleWakeLock() {
    try {
      if (bleWakeLock) {
        await bleWakeLock.release();
        bleWakeLock = null;
      }
    } catch (_) {
      bleWakeLock = null;
    }
  }

  function normalizeBlePacket(raw) {
    if (!raw || typeof raw !== 'object') return null;
    const temp = Number(raw.temp ?? raw.Temp ?? raw.temp_c);
    const rh = Number(raw.rh ?? raw.RH ?? raw.rh_pct);
    const gas = Number(raw.gas ?? raw.Gas ?? raw.gas_ppm);
    if (!Number.isFinite(temp) || !Number.isFinite(rh) || !Number.isFinite(gas)) return null;
    const tempOutRaw = raw.temp_out != null ? Number(raw.temp_out) : null;
    const tempOut = tempOutRaw != null && Number.isFinite(tempOutRaw) ? +tempOutRaw.toFixed(2) : null;
    const rhOutRaw = raw.rh_out != null ? Number(raw.rh_out) : null;
    const rhOut = rhOutRaw != null && Number.isFinite(rhOutRaw) ? +Math.min(100, Math.max(0, rhOutRaw)).toFixed(2) : null;
    const thermalHours = Number(raw.thermal_hours ?? raw.Thermal_Hours ?? appState.lastSent?.thermal_hours ?? 0);
    const computedRem = P.predictHours(P.ESP32_WEIGHTS, temp, rh, gas, Number.isFinite(thermalHours) ? thermalHours : 0);
    const remHours = raw.remaining_hours != null && Number.isFinite(Number(raw.remaining_hours))
      ? Math.max(0, Number(raw.remaining_hours))
      : +computedRem.toFixed(2);
    const grade = P.classifyGrade(remHours);
    const fanDuty = raw.fan_duty_pct != null ? Number(raw.fan_duty_pct) : (raw.fan_on != null ? (raw.fan_on ? 100 : 0) : null);
    const fanOn = raw.fan_on != null ? Boolean(raw.fan_on) : (fanDuty != null ? fanDuty > 0 : null);
    const pumpOn = raw.pump_on != null ? Boolean(raw.pump_on) : null;
    const solarCharging = raw.solar_charging != null ? Boolean(raw.solar_charging) : null;
    const batPctRaw = raw.battery_pct != null ? Number(raw.battery_pct) : null;
    const batteryPct = batPctRaw != null && Number.isFinite(batPctRaw) ? +Math.min(100, Math.max(0, batPctRaw)).toFixed(1) : null;
    const batVRaw = raw.battery_v != null ? Number(raw.battery_v) : null;
    const batteryV = batVRaw != null && Number.isFinite(batVRaw) && batVRaw >= 0 ? +batVRaw.toFixed(2) : null;
    return {
      crate_id: String(raw.crate_id || BLE_CONFIG.DEFAULT_CRATE_ID),
      batch_id: String(raw.batch_id || BLE_CONFIG.DEFAULT_BATCH_ID),
      temp: +temp.toFixed(2),
      rh: +Math.min(100, Math.max(0, rh)).toFixed(2),
      temp_out: tempOut,
      rh_out: rhOut,
      gas: +Math.max(0, gas).toFixed(1),
      thermal_hours: +(Number.isFinite(thermalHours) ? Math.max(0, thermalHours) : 0).toFixed(2),
      remaining_hours: +remHours.toFixed(2),
      predicted_grade: grade,
      fan_duty_pct: fanDuty,
      fan_on: fanOn,
      pump_on: pumpOn,
      solar_charging: solarCharging,
      battery_pct: batteryPct,
      battery_v: batteryV,
      created_at: raw.created_at || new Date().toISOString(),
    };
  }

  function evaluateBleTrigger(pkt) {
    const prev = appState.lastSent;
    const nowMs = Date.now();
    if (!prev) return { shouldUpload: true, bypassCooldown: true, reason: 'first_packet' };

    const actuatorChanged =
      (pkt.pump_on !== null && pkt.pump_on !== prev.pump_on) ||
      (pkt.fan_on !== null && pkt.fan_on !== prev.fan_on) ||
      (pkt.fan_duty_pct !== null && prev.fan_duty_pct !== null && pkt.fan_duty_pct !== prev.fan_duty_pct);
    if (actuatorChanged) return { shouldUpload: true, bypassCooldown: true, reason: 'actuator_change' };

    const prevGrade = prev.predicted_grade || P.classifyGrade(P.predictHours(P.ESP32_WEIGHTS, prev.temp, prev.rh, prev.gas, prev.thermal_hours || 0));
    if (pkt.predicted_grade !== prevGrade) return { shouldUpload: true, bypassCooldown: true, reason: 'grade_change' };

    const elapsedSec = (nowMs - appState.lastSentAtMs) / 1000;
    if (elapsedSec >= BLE_FILTER_CONFIG.HEARTBEAT_SEC) {
      return { shouldUpload: true, bypassCooldown: true, reason: 'heartbeat' };
    }

    const deadbandTripped =
      Math.abs(pkt.temp - prev.temp) >= BLE_FILTER_CONFIG.TEMP_DELTA_C ||
      Math.abs(pkt.rh - prev.rh) >= BLE_FILTER_CONFIG.RH_DELTA_PCT ||
      Math.abs(pkt.gas - prev.gas) >= BLE_FILTER_CONFIG.GAS_DELTA_PPM;

    if (deadbandTripped || appState.blePendingRetry) {
      const elapsedMs = nowMs - appState.lastSentAtMs;
      if (elapsedMs < BLE_FILTER_CONFIG.MIN_COOLDOWN_MS) {
        return { shouldUpload: false, bypassCooldown: false, reason: 'cooldown' };
      }
      return { shouldUpload: true, bypassCooldown: false, reason: appState.blePendingRetry ? 'retry' : 'deadband' };
    }

    return { shouldUpload: false, bypassCooldown: false, reason: 'within_deadband' };
  }

  function recordUploadedEcho(row) {
    if (!row) return;
    if (row.id != null) appState.recentUploadedIds.add(String(row.id));
    appState.recentUploadedFingerprints.push({
      key: `${row.batch_id}|${Number(row.temp).toFixed(2)}|${Number(row.rh).toFixed(2)}|${Number(row.gas).toFixed(1)}`,
      at: Date.now(),
    });
    if (appState.recentUploadedFingerprints.length > 30) appState.recentUploadedFingerprints.shift();
  }

  function isOwnRealtimeEcho(row) {
    if (!appState.isBleActive || !row) return false;
    if (row.id != null && appState.recentUploadedIds.has(String(row.id))) return true;
    const fp = `${row.batch_id}|${Number(row.temp).toFixed(2)}|${Number(row.rh).toFixed(2)}|${Number(row.gas).toFixed(1)}`;
    const now = Date.now();
    return appState.recentUploadedFingerprints.some((item) => item.key === fp && (now - item.at) < 15000);
  }

  async function uploadReadingToSupabase(pkt, { dryRunLocal = false } = {}) {
    // Strictly schema-valid payload matching public.readings (supabase/schema.sql)
    const dbPayload = {
      [CONFIG.COLUMN_MAP.crate_id]: pkt.crate_id,
      [CONFIG.COLUMN_MAP.batch_id]: pkt.batch_id,
      [CONFIG.COLUMN_MAP.temp]: pkt.temp,
      [CONFIG.COLUMN_MAP.rh]: pkt.rh,
      [CONFIG.COLUMN_MAP.gas]: pkt.gas,
      [CONFIG.COLUMN_MAP.thermal_hours]: pkt.thermal_hours,
      [CONFIG.COLUMN_MAP.remaining_hours]: pkt.remaining_hours,
    };
    if (pkt.temp_out !== null && pkt.temp_out !== undefined) {
      dbPayload[CONFIG.COLUMN_MAP.temp_out] = pkt.temp_out;
    }
    if (pkt.rh_out !== null && pkt.rh_out !== undefined) {
      dbPayload[CONFIG.COLUMN_MAP.rh_out] = pkt.rh_out;
    }
    if (pkt.solar_charging !== null && pkt.solar_charging !== undefined) {
      dbPayload[CONFIG.COLUMN_MAP.solar_charging] = pkt.solar_charging;
    }
    if (pkt.battery_pct !== null && pkt.battery_pct !== undefined) {
      dbPayload[CONFIG.COLUMN_MAP.battery_pct] = pkt.battery_pct;
    }
    if (pkt.battery_v !== null && pkt.battery_v !== undefined) {
      dbPayload[CONFIG.COLUMN_MAP.battery_v] = pkt.battery_v;
    }
    if (pkt.fan_duty_pct !== null && pkt.fan_duty_pct !== undefined && Number.isFinite(Number(pkt.fan_duty_pct))) {
      dbPayload[CONFIG.COLUMN_MAP.fan_duty_pct] = Math.min(100, Math.max(0, Math.round(Number(pkt.fan_duty_pct))));
    }
    if (pkt.fan_on !== null && pkt.fan_on !== undefined) {
      dbPayload[CONFIG.COLUMN_MAP.fan_on] = Boolean(pkt.fan_on);
    }
    if (pkt.pump_on !== null && pkt.pump_on !== undefined) {
      dbPayload[CONFIG.COLUMN_MAP.pump_on] = Boolean(pkt.pump_on);
    }

    if (dryRunLocal) {
      return Object.assign({ id: `local-${Date.now()}`, created_at: pkt.created_at }, dbPayload);
    }
    if (!supabaseClient) {
      throw new Error('Supabase client not initialized');
    }

    // Attempt INSERT + SELECT single; if SELECT is restricted, fall back to plain INSERT
    const res = await supabaseClient.from(CONFIG.TABLE_NAME).insert([dbPayload]).select().single();
    if (!res.error && res.data) return res.data;

    // Fallback plain insert without .select() if error is only on return representation
    if (res.error && String(res.error.code || '') === 'PGRST116') {
      const fb = await supabaseClient.from(CONFIG.TABLE_NAME).insert([dbPayload]);
      if (!fb.error) return Object.assign({ id: `ins-${Date.now()}`, created_at: new Date().toISOString() }, dbPayload);
      throw fb.error;
    }
    throw res.error || new Error('Supabase insert failed');
  }

  async function handleIncomingBlePacket(rawObj, opts = {}) {
    if (rawObj && rawObj.ack === true) {
      handleBleAckPacket(rawObj);
      return { uploaded: false, reason: 'ack', ack: rawObj };
    }
    const pkt = normalizeBlePacket(rawObj);
    if (!pkt) return { uploaded: false, reason: 'invalid_packet' };

    // Always update live BLE telemetry + outer ambient readings immediately so Farmer & Management tally!
    appState.rawBleReading = pkt;
    if (pkt.temp_out != null) appState.ambientRef = pkt.temp_out;
    if (pkt.rh_out != null) appState.ambientRh = pkt.rh_out;
    appState.syncedReading = Object.assign({}, appState.syncedReading || {}, pkt);
    if (appState.isPreviewData) {
      appState.isPreviewData = false;
      appState.history = [pkt];
    } else if (appState.history.length > 0) {
      const last = appState.history[appState.history.length - 1];
      if (String(last.batch_id) === String(pkt.batch_id)) {
        appState.history[appState.history.length - 1] = Object.assign({}, last, pkt);
      } else {
        appState.history.push(pkt);
      }
    } else {
      appState.history = [pkt];
    }

    const decision = evaluateBleTrigger(pkt);

    if (!decision.shouldUpload) {
      appState.bleSyncStatus = 'holding';
      appState.bleSyncMessage = '';
      updateBleCornerHud();
      if (!isControlInteractionBusy()) renderAll();
      return { uploaded: false, reason: decision.reason, packet: pkt };
    }

    if (bleUploadInFlight) {
      updateBleCornerHud();
      return { uploaded: false, reason: 'upload_in_flight', packet: pkt };
    }

    bleUploadInFlight = true;
    appState.bleSyncStatus = 'uploading';
    updateBleCornerHud();

    try {
      const inserted = await uploadReadingToSupabase(pkt, opts);
      const syncedRow = Object.assign({}, inserted, {
        temp_out: inserted.temp_out ?? pkt.temp_out,
        rh_out: inserted.rh_out ?? pkt.rh_out,
        fan_duty_pct: inserted.fan_duty_pct ?? pkt.fan_duty_pct,
        fan_on: inserted.fan_on ?? pkt.fan_on,
        pump_on: inserted.pump_on ?? pkt.pump_on,
        predicted_grade: pkt.predicted_grade,
        solar_charging: inserted.solar_charging ?? pkt.solar_charging,
        battery_pct: inserted.battery_pct ?? pkt.battery_pct,
        battery_v: inserted.battery_v ?? pkt.battery_v,
      });
      recordUploadedEcho(syncedRow);
      appState.lastSent = syncedRow;
      appState.lastSentAtMs = Date.now();
      appState.blePendingRetry = false;
      appState.bleSyncStatus = 'synced';
      appState.bleSyncMessage = '';
      updateBleCornerHud();

      if (!isControlInteractionBusy()) {
        applySyncedReading(syncedRow, { appendHistory: true });
      } else {
        appState.syncedReading = syncedRow;
      }
      return { uploaded: true, reason: decision.reason, row: syncedRow };
    } catch (err) {
      appState.blePendingRetry = true;
      appState.bleSyncStatus = 'error';
      const msg = String(err?.message || err || '');
      appState.bleSyncMessage = msg.toLowerCase().includes('permission') || msg.toLowerCase().includes('policy')
        ? 'Upload blocked by RLS — BLE active'
        : 'Network offline — BLE active, retry pending';
      updateBleCornerHud();
      return { uploaded: false, reason: 'upload_error', error: msg };
    } finally {
      bleUploadInFlight = false;
    }
  }

  function onBleCharacteristicValueChanged(event) {
    try {
      const chunk = bleTextDecoder.decode(event.target.value, { stream: true });
      bleRxBuffer += chunk;
      // Handle newline-delimited or complete single-chunk JSON safely
      const lines = bleRxBuffer.split(/\r?\n/);
      bleRxBuffer = lines.pop() || '';
      for (const line of lines) {
        const trimmed = line.trim();
        if (!trimmed) continue;
        try {
          const parsed = JSON.parse(trimmed);
          handleIncomingBlePacket(parsed);
        } catch (_) {
          // Ignore malformed partial line safely
        }
      }
      // Also support non-newline-terminated complete JSON packets
      const rem = bleRxBuffer.trim();
      if (rem.startsWith('{') && rem.endsWith('}')) {
        try {
          const parsed = JSON.parse(rem);
          bleRxBuffer = '';
          handleIncomingBlePacket(parsed);
        } catch (_) {
          // Wait for remaining chunks
        }
      }
      if (bleRxBuffer.length > 4096) bleRxBuffer = '';
    } catch (_) {
      // Never crash BLE notification listener
    }
  }

  function handleBleDisconnected() {
    appState.isBleActive = false;
    appState.bleStatus = 'disconnected';
    appState.bleDeviceName = '';
    bleCharacteristic = null;
    bleRxCharacteristic = null;
    bleRxBuffer = '';
    releaseBleWakeLock();
    updateBleCornerHud();
    showToast('Bluetooth disconnected — resumed cloud live view.');
    renderAll();
  }

  async function connectBluetooth() {
    if (!navigator.bluetooth) {
      showToast('Web Bluetooth is not supported in this browser. Open in Bluefy on iPhone.');
      return;
    }
    try {
      appState.bleStatus = 'connecting';
      renderAll();
      const device = await navigator.bluetooth.requestDevice({
        filters: [{ namePrefix: BLE_CONFIG.DEVICE_NAME_PREFIX }],
        optionalServices: [BLE_CONFIG.SERVICE_UUID],
      });
      bleDevice = device;
      device.addEventListener('gattserverdisconnected', handleBleDisconnected);
      const server = await device.gatt.connect();
      const service = await server.getPrimaryService(BLE_CONFIG.SERVICE_UUID);
      const char = await service.getCharacteristic(BLE_CONFIG.CHARACTERISTIC_UUID);
      bleCharacteristic = char;
      try {
        bleRxCharacteristic = await service.getCharacteristic(BLE_CONFIG.RX_CHARACTERISTIC_UUID);
      } catch (_) {
        bleRxCharacteristic = null;
      }
      await char.startNotifications();
      char.addEventListener('characteristicvaluechanged', onBleCharacteristicValueChanged);

      appState.isBleActive = true;
      appState.bleStatus = 'connected';
      appState.bleDeviceName = device.name || BLE_CONFIG.DEVICE_NAME_PREFIX;
      appState.bleSyncStatus = 'holding';
      await requestBleWakeLock();
      updateBleCornerHud();
      showToast(`Connected to ${appState.bleDeviceName} via Bluetooth.`);
      renderAll();
    } catch (err) {
      appState.bleStatus = 'disconnected';
      appState.isBleActive = false;
      if (err && err.name !== 'NotFoundError') {
        showToast(`Bluetooth error: ${err.message || err}`);
      }
      renderAll();
    }
  }

  function disconnectBluetooth() {
    try {
      if (bleCharacteristic) {
        bleCharacteristic.removeEventListener('characteristicvaluechanged', onBleCharacteristicValueChanged);
      }
      if (bleDevice && bleDevice.gatt && bleDevice.gatt.connected) {
        bleDevice.gatt.disconnect();
      } else {
        handleBleDisconnected();
      }
    } catch (_) {
      handleBleDisconnected();
    }
  }

  // Dev/Console test helper: test deadband filter, Grade-change instant upload & corner HUD without physical ESP32
  window.simulateBlePacket = async function (sampleJson, options = {}) {
    const obj = typeof sampleJson === 'string' ? JSON.parse(sampleJson) : sampleJson;
    if (!appState.isBleActive) {
      appState.isBleActive = true;
      appState.bleStatus = 'connected';
      appState.bleDeviceName = 'ESP32-Sim';
      renderAll();
    }
    return handleIncomingBlePacket(obj, options);
  };

  window.AgroCoolHooks = {
    BLE_CONFIG,
    BLE_FILTER_CONFIG,
    getState: () => appState,
    applySyncedReading,
    connectBluetooth,
    disconnectBluetooth,
    sendBleCommand,
    simulateBlePacket: window.simulateBlePacket,
  };

  // =========================================================================
  // 12. DUAL-LAYER SUPABASE READ & LIVE SYNC
  // =========================================================================
  let supabaseClient = null;
  let pollTimer = null;

  async function fetchSupabaseHistory(showToastOnNew = false) {
    if (!supabaseClient) {
      if (appState.lastDataFingerprint !== 'preview_offline') {
        appState.isPreviewData = true;
        appState.history = P.buildLocalPreviewDataset();
        appState.lastDataFingerprint = 'preview_offline';
        renderAll();
      }
      return;
    }
    try {
      const { data, error } = await supabaseClient
        .from(CONFIG.TABLE_NAME)
        .select('*')
        .order(CONFIG.COLUMN_MAP.created_at, { ascending: true })
        .limit(CONFIG.HISTORY_LIMIT);
      if (error) throw error;
      appState.supabaseOnline = true;
      appState.supabaseError = '';
      appState.lastCheckedAt = new Date();

      const REAL_TRIAL_START_ISO = '2026-12-25T00:00:00Z';
      const filtered = (data || []).filter((r) => {
        const bid = String(r[CONFIG.COLUMN_MAP.batch_id]);
        if (P.LEGACY_SEEDED_BATCH_IDS.has(bid)) return false;
        // Skip older pre-trial 2026-12-20 seeded rows for B01_Cooled so only live trial data shows
        if (bid === 'B01_Cooled' && r.created_at && String(r.created_at) < REAL_TRIAL_START_ISO) return false;
        return true;
      });
      if (filtered.length > 0) {
        const latest = filtered[filtered.length - 1];
        const fp = `live:${filtered.length}:${latest.id ?? ''}:${latest.created_at ?? ''}`;
        if (fp === appState.lastDataFingerprint) {
          // Data unchanged on 3s poll — do NOT re-render DOM (preserves open dropdowns, sliders, scroll & 3D!)
          const lbl = document.querySelector('.mgmt-live-chk-lbl');
          if (lbl) {
            const t = appState.lastCheckedAt.toTimeString().slice(0, 5);
            lbl.textContent = `${appState.liveAutoRefresh ? `Live check ${appState.liveRefreshInterval}` : 'Live check off'} · ${t} ▾`;
          }
          return;
        }
        const isNew = appState.lastSeenRowId != null && latest.id !== appState.lastSeenRowId;
        appState.lastDataFingerprint = fp;
        appState.isPreviewData = false;
        appState.history = filtered;
        applySyncedReading(latest, { appendHistory: false });
        if (showToastOnNew && isNew) showToast('New reading received from Supabase — view updated.');
      } else {
        const fp = 'preview:empty';
        if (fp === appState.lastDataFingerprint) {
          const lbl = document.querySelector('.mgmt-live-chk-lbl');
          if (lbl) {
            const t = appState.lastCheckedAt.toTimeString().slice(0, 5);
            lbl.textContent = `${appState.liveAutoRefresh ? `Live check ${appState.liveRefreshInterval}` : 'Live check off'} · ${t} ▾`;
          }
          return;
        }
        appState.lastDataFingerprint = fp;
        appState.isPreviewData = true;
        appState.history = P.buildLocalPreviewDataset();
        appState.syncedReading = appState.history[appState.history.length - 1];
        renderAll();
      }
    } catch (err) {
      appState.supabaseOnline = false;
      appState.supabaseError = err.message || String(err);
      if (!appState.history.length) {
        appState.isPreviewData = true;
        appState.history = P.buildLocalPreviewDataset();
        appState.lastDataFingerprint = 'preview:err';
        renderAll();
      }
    }
  }

  function initSupabaseSync() {
    const urlOk = CONFIG.SUPABASE_URL && !CONFIG.SUPABASE_URL.includes('YOUR_');
    const keyOk = CONFIG.SUPABASE_ANON_KEY && !CONFIG.SUPABASE_ANON_KEY.includes('YOUR_');
    if (window.supabase && urlOk && keyOk) {
      supabaseClient = window.supabase.createClient(CONFIG.SUPABASE_URL, CONFIG.SUPABASE_ANON_KEY);
      // Realtime INSERT subscription
      supabaseClient
        .channel('agrocool-readings-live')
        .on('postgres_changes', { event: 'INSERT', schema: 'public', table: CONFIG.TABLE_NAME }, (payload) => {
          const row = payload.new;
          if (row && !P.LEGACY_SEEDED_BATCH_IDS.has(String(row[CONFIG.COLUMN_MAP.batch_id]))) {
            // Echo suppression: skip Realtime echo for rows just uploaded by this BLE broadcaster
            if (isOwnRealtimeEcho(row)) return;
            applySyncedReading(row, { appendHistory: true });
            showToast('New live reading synced via Realtime.');
          }
        })
        .subscribe();
    }
    fetchSupabaseHistory(false);
    pollTimer = setInterval(() => {
      if (document.visibilityState === 'visible' && appState.dataSource === 'Live (Supabase)') {
        fetchSupabaseHistory(true);
      }
    }, CONFIG.POLL_INTERVAL_MS);
    document.addEventListener('visibilitychange', () => {
      if (document.visibilityState === 'visible' && appState.dataSource === 'Live (Supabase)') {
        fetchSupabaseHistory(false);
      }
    });
  }

  // =========================================================================
  // 13. GLOBAL CLICK DELEGATION
  // =========================================================================
  function resetDemo() {
    appState.dataSource = 'Live (Supabase)';
    appState.ambientRef = 33.0;
    appState.ambientRh = 65.0;
    appState.protoWorkSplit = 30;
    appState.protoFanSpeed = 65;
    appState.protoMlAuto = true;
    appState.protoMlEcoFan = true;
    appState.activeNav = 'overview';
    appState.mgmtUnitMode = 'prototype';
    appState.selBatch = null;
    showToast('Demo state reset to defaults.');
    renderAll();
  }

  // Persist <details class="ag-expander"> open/closed state across any live re-renders
  document.addEventListener('toggle', (e) => {
    const el = e.target;
    if (el && el.tagName === 'DETAILS' && el.dataset && el.dataset.expId) {
      appState.expandedPanels[el.dataset.expId] = el.open;
    }
  }, true);

  document.addEventListener('pointerover', (e) => {
    const tipBtn = e.target.closest('.mgmt-swipe-box .kpi-tip');
    if (tipBtn) showFloatTipFor(tipBtn);
  });
  document.addEventListener('pointerout', (e) => {
    const tipBtn = e.target.closest('.mgmt-swipe-box .kpi-tip');
    if (tipBtn && !tipBtn.contains(e.relatedTarget)) hideFloatTip();
  });
  document.addEventListener('focusin', (e) => {
    const tipBtn = e.target.closest('.mgmt-swipe-box .kpi-tip');
    if (tipBtn) showFloatTipFor(tipBtn);
  });
  document.addEventListener('focusout', (e) => {
    if (e.target.closest('.mgmt-swipe-box .kpi-tip')) hideFloatTip();
  });

  document.addEventListener('click', (e) => {
    const tipBtn = e.target.closest('.mgmt-swipe-box .kpi-tip');
    if (tipBtn) {
      e.stopPropagation();
      showFloatTipFor(tipBtn);
      return;
    }
    hideFloatTip();

    // Popover toggle
    const popBtn = e.target.closest('[data-pop]');
    if (popBtn) {
      e.stopPropagation();
      const targetId = popBtn.dataset.pop;
      const target = document.getElementById(targetId);
      const wasOpen = target?.classList.contains('open');
      document.querySelectorAll('.popover-body.open').forEach((p) => {
        p.classList.remove('open');
        p.classList.remove('popover-fixed');
      });
      if (target && !wasOpen) {
        target.classList.add('open');
        if (popBtn.closest('.mgmt-ctrl-card')) {
          positionFixedPopover(target, popBtn);
        }
      }
      return;
    }
    if (!e.target.closest('.popover-body')) {
      document.querySelectorAll('.popover-body.open').forEach((p) => {
        p.classList.remove('open');
        p.classList.remove('popover-fixed');
      });
    }

    // Mode & Nav switches
    const modeBtn = e.target.closest('.mode-item');
    if (modeBtn) {
      appState.viewMode = modeBtn.dataset.mode;
      if (appState.viewMode === 'farmer') appState.activeNav = 'overview';
      renderAll();
      return;
    }
    const navBtn = e.target.closest('.nav-item');
    if (navBtn) {
      appState.activeNav = navBtn.dataset.nav;
      renderAll();
      return;
    }
    if (e.target.closest('#agBrandBtn')) {
      appState.activeNav = 'overview';
      renderAll();
      return;
    }
    if (e.target === document.getElementById('agModalBackdrop')) { closeModal(); return; }

    // Delegated data-action buttons
    const actEl = e.target.closest('[data-action]');
    if (!actEl) return;
    const act = actEl.dataset.action;
    const val = actEl.dataset.val;

    if (act === 'farmer-filter') { appState.farmerGradeFilter = val; renderAll(); }
    else if (act === 'ble-connect') { connectBluetooth(); }
    else if (act === 'ble-disconnect') { disconnectBluetooth(); }
    else if (act === 'select-crate') { appState.farmerCrateIdx = Number(val); renderAll(); }
    else if (act === 'switch-farmer-mode') {
      appState.farmerPageMode = val;
      if (val === 'Real Data') appState.farmerGradePreviewOn = false;
      appState.farmerCrateIdx = 0;
      renderAll();
    } else if (act === 'gp-jump') {
      appState.farmerGradePreviewOn = true;
      appState.farmerGradePreviewRemH = Number(val);
      renderAll();
    } else if (act === 'exit-grade-preview') {
      appState.farmerGradePreviewOn = false;
      renderAll();
    } else if (act === 'reset-ml-auto') {
      const idx = appState.farmerCrateIdx || 0;
      appState.farmerFanOverride[idx] = 'Auto';
      appState.farmerPumpOverride[idx] = 'Auto';
      appState.esp32FanMode = 'auto';
      appState.esp32PumpMode = 'auto';
      appState.protoMlEcoFan = true;
      appState.protoMlAuto = true;
      sendBleCommand({ mode: 'auto' }).then((sent) => {
        showToast(sent ? 'Sent {"mode":"auto"} to ESP32 — waiting for ACK.' : 'Returned fan & pump to Auto ML.');
      });
      renderAll();
    } else if (act === 'reset-thermal-hours') {
      if (appState.rawBleReading) appState.rawBleReading.thermal_hours = 0;
      sendBleCommand({ reset_thermal: true }).then((sent) => {
        showToast(sent ? 'Sent {"reset_thermal":true} to ESP32 — waiting for ACK.' : 'Thermal hours reset locally (connect BLE to sync ESP32).');
      });
      renderAll();
    } else if (act === 'mgmt-pump-cmd') {
      const idx = appState.farmerCrateIdx || 0;
      if (val === 'auto') {
        appState.protoMlAuto = true;
        appState.farmerPumpOverride[idx] = 'Auto';
        appState.esp32PumpMode = 'auto';
        sendBleCommand({ pump_auto: true });
      } else {
        const turnOn = val === 'on';
        appState.protoMlAuto = false;
        appState.protoPumpOnMin = turnOn ? 2 : 0;
        appState.farmerPumpOverride[idx] = turnOn ? 'Pump ON' : 'Pump OFF';
        appState.esp32PumpMode = 'manual';
        sendBleCommand({ pump_on: turnOn });
      }
      renderAll();
    } else if (act === 'pump-30s') {
      const idx = appState.farmerCrateIdx || 0;
      const ts = new Date().toTimeString().slice(0, 8);
      appState.farmerPumpLastPulseAt[idx] = ts;
      appState.farmerPumpOverride[idx] = 'Pump ON';
      appState.protoMlAuto = false;
      appState.protoPumpOnMin = 2;
      if (blePump30sTimer) clearTimeout(blePump30sTimer);
      sendBleCommand({ pump_on: true });
      blePump30sTimer = setTimeout(() => {
        blePump30sTimer = null;
        appState.farmerPumpOverride[idx] = 'Auto';
        appState.protoMlAuto = true;
        sendBleCommand({ pump_auto: true });
        if (!isControlInteractionBusy()) renderAll();
      }, 30000);
      showToast(`30 s pump pulse triggered at ${ts} (returns to Auto in 30s)`);
      renderAll();
    } else if (act === 'maint-reset') {
      const idx = appState.farmerCrateIdx;
      const nowIso = new Date().toISOString();
      if (val === 'water') appState.farmerWaterRefilledAt[idx] = nowIso;
      else if (val === 'scrubber') appState.farmerScrubberReplacedAt[idx] = nowIso;
      else if (val === 'battery') appState.farmerBatteryReplacedAt[idx] = nowIso;
      showToast(`Maintenance timer reset (${val}).`);
      renderAll();
    } else if (act === 'confirm-new-batch') {
      const fruit = (document.getElementById('nbFruit')?.value || 'Banana').trim() || 'Banana';
      const kg = Math.max(0.1, Number(document.getElementById('nbWeight')?.value || 7.5));
      const intake = document.querySelector('input[name="nbIntake"]:checked')?.value || 'fresh';
      const initialThermalHours = intake === 'day_old' ? 740.0 : 0.0;
      const list = appState.farmerAddedCrates[appState.farmerPageMode];
      const nextN = buildFarmerCrates(getActiveRows()).crates.length + 1;
      const newBatchId = `B${String(nextN).padStart(2, '0')}_${fruit.replace(/[^a-zA-Z0-9]/g, '').slice(0, 12) || 'Batch'}`;
      list.push({ batch_id: newBatchId, fruit, weight_kg: kg, intake_mode: intake, initial_thermal_hours: initialThermalHours, created_at: new Date().toISOString() });
      appState.farmerCrateIdx = nextN - 1;
      appState.farmerGradeFilter = 'all';
      sendBleCommand({
        cmd: 'reset_batch',
        batch_id: newBatchId,
        initial_thermal_hours: initialThermalHours,
      }).then((sent) => {
        if (sent) {
          showToast(`ESP32 ThermalTracker reset to ${initialThermalHours.toFixed(0)} °C·h for ${newBatchId}`);
        }
      });
      showToast(`Added Crate ${String(nextN).padStart(2, '0')} · ${fruit} (${kg.toFixed(1)} kg, ${initialThermalHours.toFixed(0)} °C·h)`);
      renderAll();
    } else if (act === 'clear-added-crates') {
      appState.farmerAddedCrates[appState.farmerPageMode] = [];
      appState.farmerCrateIdx = 0;
      renderAll();
    } else if (act === 'open-farmer-roi-modal') { openFarmerRoiModal(); }
    else if (act === 'open-mark-sold') { openMarkSoldModal(); }
    else if (act === 'close-modal') { closeModal(); }
    else if (act === 'confirm-mark-sold') {
      const sel = appState._activeFarmerSel, m = appState._activeFarmerRoi;
      const soldKg = Math.min(sel.weight_kg, Math.max(0.1, Number(document.getElementById('msKg')?.value || sel.weight_kg)));
      const amt = Math.max(0.01, Number(document.getElementById('msAmt')?.value || m.est_crate_value_batch));
      appState[appState._activeSalesKey].push({
        crate_id: sel.crate_id, batch_id: sel.ctx.batch, fruit: sel.crop_short,
        weight_kg: +soldKg.toFixed(2), grade_at_sale: m.grade,
        estimated_value_rm: +(m.est_crate_value_batch * (soldKg / sel.weight_kg)).toFixed(2),
        amount_rm: +amt.toFixed(2), sold_at: new Date().toISOString(),
      });
      const remKg = +(sel.weight_kg - soldKg).toFixed(2);
      if (remKg > 0.05) {
        appState.farmerCustomWeight[`${appState.farmerPageMode}::${sel.orig_idx}`] = remKg;
        showToast(`Partial sale recorded: ${soldKg.toFixed(1)} kg for RM ${amt.toFixed(2)} (${remKg.toFixed(1)} kg remaining)`);
      } else {
        appState[appState._activeEmptyKey][sel.orig_idx] = true;
        sendBleCommand({
          cmd: 'mark_sold',
          batch_id: sel.ctx.batch,
        }).then((sent) => {
          if (sent) {
            showToast(`ESP32 batch ${sel.ctx.batch} marked sold (thermal tracking paused).`);
          }
        });
        showToast(`Sale recorded: ${soldKg.toFixed(1)} kg for RM ${amt.toFixed(2)}`);
      }
      closeModal();
      renderAll();
    } else if (act === 'edit-sale') { openEditSaleModal(Number(val)); }
    else if (act === 'confirm-edit-sale') {
      const idx = Number(val);
      const newAmt = Math.max(0.01, Number(document.getElementById('esAmt')?.value || 0.01));
      appState[appState._activeSalesKey][idx].amount_rm = +newAmt.toFixed(2);
      closeModal();
      showToast(`Sale updated: RM ${newAmt.toFixed(2)}`);
      renderAll();
    } else if (act === 'del-sale') {
      appState[appState._activeSalesKey].splice(Number(val), 1);
      showToast('Sale record deleted.');
      renderAll();
    } else if (act === 'manual-refresh') {
      fetchSupabaseHistory(true);
      showToast('Checked Supabase for latest readings.');
    } else if (act === 'weather-preset') {
      appState.ambientRef = Number(actEl.dataset.t);
      appState.ambientRh = Number(actEl.dataset.rh);
      renderAll();
    } else if (act === 'reset-demo') { resetDemo(); }
    else if (act === 'unit-mode') { appState.mgmtUnitMode = val; renderAll(); }
    else if (act === 'mgmt-subtab') { appState.mgmtSubtab = val; renderAll(); }
    else if (act === 'mgmt-ctrl-tab') { appState.mgmtCtrlTab = val; renderAll(); }
    else if (act === 'toggle-mob-3d') {
      appState.mobile3dUnlocked = !appState.mobile3dUnlocked;
      const guard = document.getElementById('mgmt3dMobGuard');
      const btn = document.getElementById('mgmt3dMobBtn');
      if (guard) guard.classList.toggle('unlocked', appState.mobile3dUnlocked);
      if (btn) {
        btn.classList.toggle('active', appState.mobile3dUnlocked);
        btn.textContent = appState.mobile3dUnlocked ? 'Done (scroll page)' : 'Tap to rotate 3D';
      }
      syncVault3DPosition();
    }
    else if (act === 'ai-source') { appState.aiExplainSource = val; renderAll(); }
    else if (act === 'remove-uploaded-file') {
      const idx = Number(val);
      if (idx >= 0 && idx < appState.uploadedFiles.length) {
        const removed = appState.uploadedFiles.splice(idx, 1)[0];
        appState.uploadedRows = appState.uploadedFiles.flatMap((f) => f.rows).map((r, i) => ({ ...r, id: i + 1 }));
        appState.uploadedFileName = appState.uploadedFiles.map((f) => f.name).join(', ');
        appState.selBatch = null;
        showToast(`Removed ${removed.name}`);
        renderAll();
      }
    } else if (act === 'clear-uploaded-files') {
      appState.uploadedFiles = [];
      appState.uploadedRows = [];
      appState.uploadedFileName = '';
      appState.selBatch = null;
      showToast('Cleared all uploaded files.');
      renderAll();
    }
    else if (act === 'roi-reset') {
      Object.assign(appState, {
        roiPreset: 'Banana', roiCapex: 640.56, roiPNormal: 5.00, roiBatchKg: 7.5, roiBatchesMo: 8,
        roiSpoilAmb: 30, roiSpoilCool: 8, roiDistressBonus: 1.00, roiKmno4Cost: 0.0, roiKmno4Life: 3,
        roiCelluloseCost: 20.71, roiCelluloseLifeMo: 6, roiCoirCost: 23.92, roiCoirLifeMo: 18,
        roiBatteryCost: 45.00, roiBatteryLifeMo: 6, roiSyncBoxes: true, roiNumBoxes: 1,
      });
      renderAll();
    } else if (act === 'save-custom-crop') {
      const name = (document.getElementById('ccName')?.value || '').trim();
      if (!name || name === P.BANANA_KEY) { showToast('Enter a unique custom crop name.'); return; }
      const price = Number(document.getElementById('ccPrice')?.value || 4.5);
      appState.customCropPresets[name] = {
        price_rm_kg: price, fama_range: (document.getElementById('ccNote')?.value || '').trim() || `Custom preset (RM ${price.toFixed(2)}/kg)`,
        batch_kg: Number(document.getElementById('ccKg')?.value || 7.5), batches_per_month: appState.roiBatchesMo,
        spoilage_ambient: Number(document.getElementById('ccS0')?.value || 30), spoilage_agrocool: Number(document.getElementById('ccS1')?.value || 8),
        distress_bonus: Number(document.getElementById('ccDisc')?.value || 1.0),
      };
      appState.roiPreset = name;
      appState.roiPNormal = price;
      appState.roiBatchKg = appState.customCropPresets[name].batch_kg;
      appState.roiSpoilAmb = appState.customCropPresets[name].spoilage_ambient;
      appState.roiSpoilCool = appState.customCropPresets[name].spoilage_agrocool;
      appState.roiDistressBonus = appState.customCropPresets[name].distress_bonus;
      showToast(`Saved custom crop: ${name}`);
      renderAll();
    } else if (act === 'del-custom-crop') {
      const target = document.getElementById('ccDelSel')?.value;
      if (target) {
        delete appState.customCropPresets[target];
        if (appState.roiPreset === target) appState.roiPreset = P.BANANA_KEY;
        showToast(`Deleted custom crop: ${target}`);
        renderAll();
      }
    } else if (act === 'copy-cpp') {
      const txt = document.getElementById('cppWeightsPre')?.textContent || '';
      navigator.clipboard?.writeText(txt).then(() => showToast('Copied C++ weights to clipboard!'));
    }
  });

  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
      closeModal();
      document.querySelectorAll('.popover-body.open').forEach((p) => p.classList.remove('open'));
    }
  });

  window.addEventListener('resize', () => {
    syncSpringPill('agModeTrack', 'agModePill', '.mode-item.active');
    if (appState.viewMode === 'management') syncSpringPill('agNavTrack', 'agNavPill', '.nav-item.active');
    hideFloatTip();
    document.querySelectorAll('.popover-body.popover-fixed.open').forEach((p) => {
      p.classList.remove('open');
      p.classList.remove('popover-fixed');
    });
    syncVault3DPosition();
    bindSwipeStacks();
  });
  window.addEventListener('scroll', () => {
    hideFloatTip();
    document.querySelectorAll('.popover-body.popover-fixed.open').forEach((p) => {
      p.classList.remove('open');
      p.classList.remove('popover-fixed');
    });
  }, { passive: true });

  // Boot
  initSupabaseSync();
})();
