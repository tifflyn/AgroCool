/**
 * AgroCool Bio-Vault — Exact 1:1 JavaScript Port of:
 *   - physics/mcycle_solver.py (Psychrometrics, 1-D Counterflow M-Cycle, UA network, Chamber energy balance)
 *   - firmware/ml_export/model_weights.h + agrocool_ml_module.h (Shelf-life Ridge, Fan Ridge, Binary Pump Hysteresis)
 *   - ml/controller_weights.json (Eco-fan & drip polynomials)
 *   - dashboard.py (ROI & 4-item OPEX, consumables, grade classification, SHAP explanation, preview dataset)
 */
(function (global) {
  'use strict';

  // =========================================================================
  // 1. PHYSICAL CONSTANTS & PRESETS (physics/mcycle_solver.py)
  // =========================================================================
  const P_ATM = 101325.0;
  const CP_DA = 1006.0;
  const CP_V = 1860.0;
  const LEWIS_NUM = 0.865;
  const K_AIR = 0.0262;
  const MU_AIR = 1.85e-5;
  const PR_AIR = 0.71;

  const K_HDPE = 0.45;
  const K_XPE_FOIL = 0.036;
  const K_COCONUT_COIR = 0.047;
  const K_COROPLAST = 0.065;
  const K_PU_FOAM = 0.024;
  const K_XPS_FOAM = 0.028;
  const K_ALUMINUM = 205.0;
  const K_CELLULOSE_WET = 0.30;

  const H_EXT_BASE = 12.0;
  const H_INT_BASE = 6.0;

  const FAN_PRESETS = {
    '8025 5V Axial (80×80×25 mm)': { v_max_ls: 11.5, dp_max_pa: 22.0, watts: 1.0, width_mm: 80.0, height_mm: 25.0 },
    '8025 12V Axial (80×80×25 mm)': { v_max_ls: 18.0, dp_max_pa: 38.0, watts: 2.0, width_mm: 80.0, height_mm: 25.0 },
    '12025 12V Axial (120×120×25 mm)': { v_max_ls: 32.0, dp_max_pa: 48.0, watts: 3.0, width_mm: 120.0, height_mm: 25.0 },
    '12038 12V High-Static (120×120×38 mm)': { v_max_ls: 52.0, dp_max_pa: 115.0, watts: 6.5, width_mm: 120.0, height_mm: 38.0 },
  };

  const INSULATION_PRESETS = {
    'Composite (5mm XPE + Coir + 3mm Coroplast)': { k_eff: 0.0462, label: '5mm XPE foil + coconut coir + 3mm coroplast' },
    'Polyurethane (PU) Foam': { k_eff: K_PU_FOAM, label: 'Closed-cell PU foam (k = 0.024 W/m·K)' },
    'Extruded Polystyrene (XPS)': { k_eff: K_XPS_FOAM, label: 'Rigid XPS board (k = 0.028 W/m·K)' },
  };

  // =========================================================================
  // 2. ESP32 FIRMWARE WEIGHTS & CONTROL THRESHOLDS (model_weights.h)
  // =========================================================================
  const ESP32_WEIGHTS = {
    bias: 110.448645,
    w_temp: -3.170107,
    w_rh: 0.633933,
    w_gas: -0.016773,
    w_thermal: -0.034138,
    fan_bias: -39.075799,
    fan_w_temp: 3.013818,
    fan_w_rh: 0.152734,
    fan_w_gas: 0.044841,
    fan_min_active_pct: 0,
    fan_r2: 0.9619,
    gas_purge_on_ppm: 250.0,
    gas_purge_off_ppm: 180.0,
    gas_purge_min_fan_pct: 85,
    pump_on_temp_c: 25.5,
    pump_off_temp_c: 24.0,
    pump_on_max_rh_pct: 88.0,
    pump_dry_on_rh_pct: 78.0,
    pump_off_max_rh_pct: 92.0,
    weight_source: 'esp32_firmware',
    mae: null,
    r2: null,
    n_batches: 0,
  };

  const LEGACY_SEEDED_BATCH_IDS = new Set([
    'B02_Cooled', 'B03_Cooled', 'B04_Ambient', 'B05_Ambient', 'LIVE_Crate01',
  ]);

  const OPEN_CRATE_RH = 62.0;
  const CO2E_FACTOR_KG_PER_KG = 1.0;
  const DEFAULT_WATER_DAYS_PER_FILL = 3.5;
  const DEFAULT_SCRUBBER_DAYS_PER_PACK = 14.0;

  const BANANA_KEY = 'Banana';
  const BUILTIN_CROP_PRESETS = {
    Banana: {
      price_rm_kg: 5.00,
      fama_range: 'RM 4.00–5.50/kg (fresh farm-gate / retail)',
      batch_kg: 7.5,
      batches_per_month: 8,
      spoilage_ambient: 30,
      spoilage_agrocool: 8,
      distress_bonus: 1.00,
    },
  };

  const FARMER_GRADE_THEMES = {
    A: { primary: '#15803D', accent: '#16A34A', text: '#166534', tint: '#DCFCE7', border: '#86EFAC', card_border: '#BBF7D0', bg: '#F0FDF4', wash: 'rgba(21, 128, 61, 0.08)', led_label: 'Green LED' },
    B: { primary: '#EAB308', accent: '#CA8A04', text: '#854D0E', tint: '#FEF9C3', border: '#FDE047', card_border: '#FEF08A', bg: '#FEFCE8', wash: 'rgba(234, 179, 8, 0.10)', led_label: 'Yellow LED' },
    C: { primary: '#EA580C', accent: '#F97316', text: '#9A3412', tint: '#FFEDD5', border: '#FDBA74', card_border: '#FED7AA', bg: '#FFF7ED', wash: 'rgba(234, 88, 12, 0.09)', led_label: 'Orange LED' },
    D: { primary: '#DC2626', accent: '#EF4444', text: '#991B1B', tint: '#FEE2E2', border: '#FCA5A5', card_border: '#FECACA', bg: '#FEF2F2', wash: 'rgba(220, 38, 38, 0.09)', led_label: 'Red LED' },
  };

  // =========================================================================
  // 3. PSYCHROMETRIC FUNCTIONS
  // =========================================================================
  function satVaporPressure(tempC) {
    return 610.94 * Math.exp((17.625 * tempC) / (tempC + 243.04));
  }

  function humidityRatio(tempC, rhPct, pAtm = P_ATM) {
    const phi = Math.max(0.001, Math.min(1.0, rhPct / 100.0));
    const pv = Math.min(phi * satVaporPressure(tempC), 0.95 * pAtm);
    return (0.621945 * pv) / (pAtm - pv);
  }

  function satHumidityRatio(tempC, pAtm = P_ATM) {
    const pws = Math.min(satVaporPressure(tempC), 0.95 * pAtm);
    return (0.621945 * pws) / (pAtm - pws);
  }

  function relativeHumidityFromW(tempC, w, pAtm = P_ATM) {
    const pv = (w * pAtm) / (0.621945 + Math.max(0.0, w));
    const pws = satVaporPressure(tempC);
    return Math.max(0.0, Math.min(100.0, (100.0 * pv) / Math.max(pws, 1.0)));
  }

  function latentHeatVaporization(tempC) {
    return (2501.0 - 2.361 * tempC) * 1000.0;
  }

  function moistAirEnthalpy(tempC, w) {
    return CP_DA * tempC + w * (2501000.0 + CP_V * tempC);
  }

  function moistAirDensity(tempC, w, pAtm = P_ATM) {
    const tK = tempC + 273.15;
    return (pAtm / (287.055 * tK)) * ((1.0 + w) / (1.0 + 1.6078 * w));
  }

  function dewPointTemp(tempC, rhPct) {
    const phi = Math.max(0.01, Math.min(1.0, rhPct / 100.0));
    const b = 17.625, c = 243.04;
    const gamma = Math.log(phi) + (b * tempC) / (c + tempC);
    return (c * gamma) / (b - gamma);
  }

  function wetBulbTemp(tempC, rhPct, pAtm = P_ATM) {
    const w = humidityRatio(tempC, rhPct, pAtm);
    const hTarget = moistAirEnthalpy(tempC, w);
    let lo = dewPointTemp(tempC, rhPct) - 1.0;
    let hi = tempC;
    for (let i = 0; i < 32; i++) {
      const mid = 0.5 * (lo + hi);
      const hMid = moistAirEnthalpy(mid, satHumidityRatio(mid, pAtm));
      if (hMid < hTarget) lo = mid;
      else hi = mid;
    }
    return 0.5 * (lo + hi);
  }

  // =========================================================================
  // 4. INSULATION UA, HYDRAULICS & 1-D COUNTERFLOW M-CYCLE SOLVER
  // =========================================================================
  function computeInsulationUA(cfg) {
    const lM = 0.5 * (cfg.outer_l_mm + cfg.inner_l_mm) / 1000.0;
    const wM = 0.5 * (cfg.outer_w_mm + cfg.inner_w_mm) / 1000.0;
    const hM = 0.5 * (cfg.outer_h_mm + cfg.inner_h_mm) / 1000.0;

    const aSides = 2.0 * (lM * hM + wM * hM);
    const aBottom = lM * wM;
    const aLid = lM * wM;

    const rFilms = (1.0 / H_EXT_BASE) + (1.0 / H_INT_BASE);
    const rShell = (cfg.shell_hdpe_mm / 1000.0) / K_HDPE;

    let rSide, rBottom;
    if (cfg.insulation_mode === 'prototype_composite') {
      const rInsulWall =
        (cfg.xpe_foil_mm / 1000.0) / K_XPE_FOIL +
        (cfg.coir_mm / 1000.0) / K_COCONUT_COIR +
        (cfg.coroplast_mm / 1000.0) / K_COROPLAST;
      const rFoilBonus = cfg.xpe_foil_mm > 0 ? 0.04 : 0.0;
      rSide = rFilms + rShell + rInsulWall + rFoilBonus;
      rBottom = rSide;
    } else {
      const rInsulWall = (cfg.wall_insul_mm / 1000.0) / Math.max(cfg.wall_insul_k, 0.005);
      rSide = rFilms + rShell + rInsulWall;
      rBottom = rSide;
    }

    const rLid =
      rFilms +
      (cfg.lid_hdpe_mm / 1000.0) / K_HDPE +
      (cfg.lid_insul_mm / 1000.0) / Math.max(cfg.lid_insul_k, 0.005) +
      (cfg.lid_insul_mm >= 4.0 && cfg.lid_insul_k <= 0.040 ? 0.04 : 0.0);

    const uSide = 1.0 / rSide;
    const uBottom = 1.0 / rBottom;
    const uLid = 1.0 / rLid;
    return { uSide, uBottom, uLid, uaSides: uSide * aSides, uaBottom: uBottom * aBottom, uaLid: uLid * aLid };
  }

  function channelDp(vM3s, nCh, wM, gapM, lenM, rho, kMinor) {
    const areaTot = Math.max(1e-6, nCh * wM * gapM);
    const dh = 2.0 * gapM;
    const vel = vM3s / areaTot;
    const re = Math.max(1.0, (rho * vel * dh) / MU_AIR);
    const fDarcy = re < 2300.0 ? 96.0 / re : 0.3164 / Math.pow(re, 0.25);
    const qDyn = 0.5 * rho * vel * vel;
    const dp = (fDarcy * (lenM / dh) + kMinor) * qDyn;
    return { dp, vel, re };
  }

  function fanWidthCoverageFactor(cfg, fan) {
    if (cfg.pad_width_mm <= 300.0) return 1.0;
    const reachPerFanMm = ((fan && fan.width_mm) || 120.0) + 45.0;
    const cov = Math.min(1.0, (Math.max(1, Number(cfg.n_fans) || 1) * reachPerFanMm) / Math.max(cfg.pad_width_mm, 1.0));
    return 0.25 + 0.75 * cov;
  }

  function solveFanOperatingPoint(cfg, rho) {
    const fan = FAN_PRESETS[cfg.fan_model] || FAN_PRESETS['8025 5V Axial (80×80×25 mm)'];
    const speed = Math.max(0.05, cfg.fan_speed_pct / 100.0);
    const vMaxTotLs = fan.v_max_ls * cfg.n_fans * speed;
    const dpMaxPa = fan.dp_max_pa * speed * speed;

    const wEffM = (cfg.pad_width_mm / 1000.0) * fanWidthCoverageFactor(cfg, fan);
    const lM = cfg.pad_length_mm / 1000.0;
    const gapDryM = Math.max(0.001, cfg.channel_gap_mm / 1000.0);
    const gapWetM = Math.max(0.001, (cfg.channel_gap_mm - 2.0 * cfg.pad_dry_thick_mm) / 1000.0);
    const rFrac = Math.max(0.10, Math.min(0.85, cfg.work_split_pct / 100.0));

    function sysDpFromVls(vLs) {
      const vM3s = Math.max(1e-6, vLs / 1000.0);
      const dry = channelDp(vM3s, cfg.n_dry_channels, wEffM, gapDryM, lM, rho, 2.2);
      const wet = channelDp(vM3s * rFrac, cfg.n_wet_channels, wEffM, gapWetM, lM, rho, 2.4);
      const plenumSpanM = (cfg.core_orientation === 'short_wall' ? cfg.inner_w_mm : cfg.inner_l_mm) / 1000.0;
      const plenumArea = Math.max(1e-4, plenumSpanM * (cfg.underplate_height_mm / 1000.0));
      const vPlen = (vM3s * (1.0 - rFrac)) / plenumArea;
      const kBed = cfg.produce_load_mode === 'full' ? 2.6 : (cfg.produce_load_mode === 'high' ? 1.9 : 1.5);
      const dpProd = kBed * 0.5 * rho * vPlen * vPlen;
      return {
        dpTot: dry.dp + Math.max(wet.dp, dpProd),
        velD: dry.vel, reD: dry.re, velW: wet.vel, reW: wet.re,
      };
    }

    if (cfg.override_flow_ls != null && cfg.override_flow_ls > 0) {
      const s = sysDpFromVls(cfg.override_flow_ls);
      return { vTotalLs: cfg.override_flow_ls, dpSys: s.dpTot, velD: s.velD, reD: s.reD, velW: s.velW, reW: s.reW };
    }

    let lo = 0.05, hi = vMaxTotLs * 0.999;
    for (let i = 0; i < 30; i++) {
      const mid = 0.5 * (lo + hi);
      const dpFan = dpMaxPa * (1.0 - Math.pow(mid / Math.max(vMaxTotLs, 1e-6), 2));
      const s = sysDpFromVls(mid);
      if (dpFan > s.dpTot) lo = mid;
      else hi = mid;
    }
    const vOp = 0.5 * (lo + hi);
    const s = sysDpFromVls(vOp);
    return { vTotalLs: vOp, dpSys: s.dpTot, velD: s.velD, reD: s.reD, velW: s.velW, reW: s.reW };
  }

  function parallelPlateNusselt(re, dhM, lenM) {
    if (re < 2300.0) {
      const gz = (dhM / Math.max(lenM, 1e-4)) * re * PR_AIR;
      return 7.54 + (0.03 * gz) / (1.0 + 0.016 * Math.pow(gz, 2.0 / 3.0));
    }
    const f = Math.pow(0.79 * Math.log(re) - 1.64, -2);
    return ((f / 8.0) * (re - 1000.0) * PR_AIR) / (1.0 + 12.7 * Math.sqrt(f / 8.0) * (Math.pow(PR_AIR, 2.0 / 3.0) - 1.0));
  }

  function solveSurfaceTemp(tDry, tWet, wWet, rWall, hCw, hMRho) {
    let lo = Math.min(tDry, tWet) - 15.0;
    let hi = Math.max(tDry, tWet) + 2.0;
    const invRw = 1.0 / rWall;
    for (let i = 0; i < 24; i++) {
      const mid = 0.5 * (lo + hi);
      const lhs = (tDry - mid) * invRw;
      const rhs = hCw * (mid - tWet) + hMRho * latentHeatVaporization(mid) * (satHumidityRatio(mid) - wWet);
      if (lhs > rhs) lo = mid;
      else hi = mid;
    }
    return 0.5 * (lo + hi);
  }

  function linspace(start, end, n) {
    const out = new Array(n);
    const step = n > 1 ? (end - start) / (n - 1) : 0;
    for (let i = 0; i < n; i++) out[i] = start + step * i;
    return out;
  }

  function solveMCycleSimulation(cfg, nNodes = 36) {
    const tIn = Number(cfg.ambient_temp_c);
    const rhIn = Number(cfg.ambient_rh_pct);
    const wIn = humidityRatio(tIn, rhIn);
    const rho = moistAirDensity(tIn, wIn);
    const cpAir = CP_DA + CP_V * wIn;
    const tWb = wetBulbTemp(tIn, rhIn);
    const tDp = dewPointTemp(tIn, rhIn);

    const fanOp = solveFanOperatingPoint(cfg, rho);
    const vTotLs = fanOp.vTotalLs;
    const rFrac = Math.max(0.10, Math.min(0.85, cfg.work_split_pct / 100.0));
    const vWorkLs = vTotLs * rFrac;
    const vProdLs = vTotLs * (1.0 - rFrac);

    const mDotDry = (vTotLs / 1000.0) * rho;
    const mDotWet = (vWorkLs / 1000.0) * rho;
    const mDotProd = (vProdLs / 1000.0) * rho;

    const fanSpecForCov = FAN_PRESETS[cfg.fan_model] || FAN_PRESETS['8025 5V Axial (80×80×25 mm)'];
    const wM = cfg.pad_width_mm / 1000.0;
    const wEffM = wM * fanWidthCoverageFactor(cfg, fanSpecForCov);
    const lM = cfg.pad_length_mm / 1000.0;
    const gapDryM = Math.max(0.001, cfg.channel_gap_mm / 1000.0);
    const gapWetM = Math.max(0.001, (cfg.channel_gap_mm - 2.0 * cfg.pad_dry_thick_mm) / 1000.0);

    const dhD = 2.0 * gapDryM;
    const dhW = 2.0 * gapWetM;
    const nuD = parallelPlateNusselt(fanOp.reD, dhD, lM);
    const nuW = parallelPlateNusselt(fanOp.reW, dhW, lM);
    const hCd = (nuD * K_AIR) / dhD;
    const hCw = (nuW * K_AIR) / dhW;
    const hMRho = hCw / (cpAir * Math.pow(LEWIS_NUM, 2.0 / 3.0));

    const rWall =
      (1.0 / hCd) +
      (cfg.plate_thick_mm / 1000.0) / K_ALUMINUM +
      (cfg.pad_dry_thick_mm / 1000.0) / K_CELLULOSE_WET;

    const nSharedWalls = Math.max(
      1,
      Math.min(2 * cfg.n_dry_channels, 2 * cfg.n_wet_channels, cfg.n_wet_channels + cfg.n_dry_channels - 1)
    );
    const areaExchange = nSharedWalls * wEffM * lM;
    const totalWettedArea = 2.0 * cfg.n_wet_channels * wM * lM;
    const da = areaExchange / nNodes;

    const tDry = linspace(tIn, tWb, nNodes + 1);
    const tWet = linspace(tIn - 2.0, tWb, nNodes + 1);
    const wWet = new Array(nNodes + 1).fill(wIn);
    const tSurf = new Array(nNodes).fill(tWb);

    const ntuDCell = da / Math.max(rWall * mDotDry * cpAir, 1e-9);
    const expD = Math.exp(-Math.min(20.0, ntuDCell));
    const ntuHwCell = (da * hCw) / Math.max(mDotWet * cpAir, 1e-9);
    const expHw = Math.exp(-Math.min(20.0, ntuHwCell));
    const ntuMwCell = (da * hMRho) / Math.max(mDotWet, 1e-9);
    const expMw = Math.exp(-Math.min(20.0, ntuMwCell));

    for (let iter = 0; iter < 70; iter++) {
      const tDryPrev = tDry.slice();
      tDry[0] = tIn;
      for (let i = 0; i < nNodes; i++) {
        const twCell = 0.5 * (tWet[i] + tWet[i + 1]);
        const wwCell = 0.5 * (wWet[i] + wWet[i + 1]);
        const ts = solveSurfaceTemp(tDry[i], twCell, wwCell, rWall, hCw, hMRho);
        tSurf[i] = ts;
        const tNext = ts + (tDry[i] - ts) * expD;
        tDry[i + 1] = Math.max(tDp + 0.10, tNext);
      }

      tWet[nNodes] = tDry[nNodes];
      wWet[nNodes] = wIn;

      for (let i = nNodes - 1; i >= 0; i--) {
        const tdCell = 0.5 * (tDry[i] + tDry[i + 1]);
        const ts = solveSurfaceTemp(tdCell, tWet[i + 1], wWet[i + 1], rWall, hCw, hMRho);
        tSurf[i] = ts;
        const wsTs = satHumidityRatio(ts);
        let wNew = wsTs - (wsTs - wWet[i + 1]) * expMw;
        const tNew = ts - (ts - tWet[i + 1]) * expHw;
        const wSatNew = satHumidityRatio(tNew);
        if (wNew > wSatNew) wNew = wSatNew;
        tWet[i] = 0.60 * tNew + 0.40 * tWet[i];
        wWet[i] = 0.60 * wNew + 0.40 * wWet[i];
      }

      let maxDiff = 0;
      for (let i = 0; i <= nNodes; i++) {
        const d = Math.abs(tDry[i] - tDryPrev[i]);
        if (d > maxDiff) maxDiff = d;
      }
      if (maxDiff < 1e-3) break;
    }

    const tSupply = tDry[nNodes];
    const rhSupply = relativeHumidityFromW(tSupply, wIn);
    const tExhaust = tWet[0];
    const rhExhaust = relativeHumidityFromW(tExhaust, wWet[0]);

    const epsWb = (tIn - tSupply) / Math.max(0.1, tIn - tWb);
    const epsDp = (tIn - tSupply) / Math.max(0.1, tIn - tDp);

    const mEvapKgs = Math.max(0.0, mDotWet * Math.max(0.0, wWet[0] - wIn));
    const evapMlHr = mEvapKgs * 3600000.0;
    const tankRuntimeHr = evapMlHr > 0.5 ? (cfg.reservoir_liters * 1000.0) / evapMlHr : 999.0;

    const ua = computeInsulationUA(cfg);
    const uaTotal = ua.uaSides + ua.uaBottom + ua.uaLid;

    const fanSpec = FAN_PRESETS[cfg.fan_model] || FAN_PRESETS['8025 5V Axial (80×80×25 mm)'];
    const totalFanWatts = fanSpec.watts * cfg.n_fans * Math.pow(cfg.fan_speed_pct / 100.0, 2.2);
    const scrubMode = cfg.scrubber_on ? (cfg.scrubber_mode || 'passive') : 'off';
    const qScrubFan = scrubMode === 'active' ? (cfg.scrubber_watts || 0.0) : 0.0;
    const qElec = totalFanWatts * (1.0 - rFrac) + qScrubFan + cfg.electronics_watts;

    let tCh = tSupply + 2.0;
    let qResp = 0.0;
    for (let i = 0; i < 25; i++) {
      qResp = cfg.produce_kg * cfg.resp_w_per_kg_20c * Math.pow(cfg.q10_resp, (tCh - 20.0) / 10.0);
      const num = uaTotal * tIn + qResp + qElec + (mDotProd * cpAir) * tSupply;
      const den = uaTotal + (mDotProd * cpAir);
      const tChNew = num / Math.max(den, 1e-6);
      tCh = 0.5 * tCh + 0.5 * tChNew;
    }

    const qSides = ua.uaSides * (tIn - tCh);
    const qBottom = ua.uaBottom * (tIn - tCh);
    const qLid = ua.uaLid * (tIn - tCh);
    const qCondTotal = qSides + qBottom + qLid;
    const qTotalLoad = qCondTotal + qResp + qElec;
    const qCooling = mDotProd * cpAir * Math.max(0.0, tCh - tSupply);

    const vpdKpa = Math.max(0.05, (satVaporPressure(tCh) * (1.0 - rhSupply / 100.0)) / 1000.0);
    const mTranspKgs = (cfg.produce_kg * 0.045 * vpdKpa) / 3600000.0;
    const wCh = wIn + mTranspKgs / Math.max(mDotProd, 1e-5);
    const rhCh = Math.min(96.0, Math.max(45.0, relativeHumidityFromW(tCh, wCh)));

    const innerVolM3 = Math.max(0.005, (cfg.inner_l_mm * cfg.inner_w_mm * cfg.inner_h_mm) / 1e9);
    const chamberAch = ((vProdLs / 1000.0) * 3600.0) / innerVolM3;
    let scrubEff = 0.0;
    if (scrubMode === 'fan_purge' || scrubMode === 'passive') {
      const purgeBoost = cfg.fan_speed_pct >= 80.0 ? 0.22 : 0.0;
      scrubEff = Math.min(0.50, Math.max(0.12, 0.12 + 0.16 * (chamberAch / (chamberAch + 60.0)) + purgeBoost));
    } else if (scrubMode === 'active') {
      scrubEff = 0.68;
    }
    const effGasPpm = Math.max(40.0, cfg.baseline_gas_ppm * (1.0 - scrubEff));

    const nPlates = cfg.n_wet_channels + cfg.n_dry_channels + 1;
    const stackDepthMm = nPlates * cfg.plate_thick_mm + (cfg.n_wet_channels + cfg.n_dry_channels) * cfg.channel_gap_mm;

    const xAxis = linspace(0.0, cfg.pad_length_mm, nNodes + 1);
    const tSurfExt = tSurf.concat([tSurf[tSurf.length - 1]]);

    return {
      t_amb_c: tIn, rh_amb_pct: rhIn, t_wb_c: tWb, t_dp_c: tDp,
      t_supply_c: tSupply, rh_supply_pct: rhSupply, t_exhaust_c: tExhaust, rh_exhaust_pct: rhExhaust,
      eps_wb: epsWb, eps_dp: epsDp,
      v_total_ls: vTotLs, v_product_ls: vProdLs, v_working_ls: vWorkLs,
      vel_dry_ms: fanOp.velD, vel_wet_ms: fanOp.velW, re_dry: fanOp.reD, re_wet: fanOp.reW,
      dp_system_pa: fanOp.dpSys, h_conv_dry: hCd, h_conv_wet: hCw, r_wall_core: rWall,
      total_wetted_area_m2: totalWettedArea, mcycle_stack_depth_mm: stackDepthMm,
      evap_ml_hr: evapMlHr, tank_runtime_hr: tankRuntimeHr,
      u_side_wm2k: ua.uSide, u_bottom_wm2k: ua.uBottom, u_lid_wm2k: ua.uLid,
      ua_sides_wk: ua.uaSides, ua_bottom_wk: ua.uaBottom, ua_lid_wk: ua.uaLid, ua_total_wk: uaTotal,
      q_sides_w: qSides, q_bottom_w: qBottom, q_lid_w: qLid, q_cond_total_w: qCondTotal,
      q_resp_w: qResp, q_elec_w: qElec, q_total_load_w: qTotalLoad, q_cooling_w: qCooling,
      t_chamber_c: tCh, rh_chamber_pct: rhCh, delta_t_vs_amb_c: tCh - tIn, total_fan_watts: totalFanWatts,
      scrubber_mode: scrubMode, scrubber_gas_reduction_pct: scrubEff * 100.0, eff_gas_ppm: effGasPpm,
      chamber_ach: chamberAch,
      x_mm: xAxis, t_dry_profile: tDry, t_wet_profile: tWet, t_surf_profile: tSurfExt,
    };
  }

  function makePrototypeConfig(overrides = {}) {
    return Object.assign({
      name: 'Current Prototype (470×330×300 mm)',
      outer_l_mm: 470.0, outer_w_mm: 330.0, outer_h_mm: 300.0,
      inner_l_mm: 404.0, inner_w_mm: 263.0, inner_h_mm: 271.0,
      insulation_mode: 'prototype_composite',
      wall_insul_mm: 33.0, wall_insul_k: 0.0462,
      xpe_foil_mm: 5.0, coir_mm: 25.0, coroplast_mm: 3.0,
      lid_hdpe_mm: 3.0, lid_insul_mm: 5.0, lid_insul_k: K_XPE_FOIL,
      shell_hdpe_mm: 2.5,
      core_orientation: 'short_wall',
      n_wet_channels: 10, n_dry_channels: 10,
      pad_width_mm: 240.0, pad_length_mm: 200.0, channel_gap_mm: 3.0,
      plate_thick_mm: 1.0, pad_dry_thick_mm: 0.4, underplate_height_mm: 25.0,
      fan_model: '8025 5V Axial (80×80×25 mm)', n_fans: 1, fan_speed_pct: 65.0, work_split_pct: 30.0,
      override_flow_ls: null,
      scrubber_mode: 'fan_purge', scrubber_on: false, scrubber_watts: 0.0,
      electronics_watts: 0.05, reservoir_liters: 1.5, baseline_gas_ppm: 220.0,
      ambient_temp_c: 33.0, ambient_rh_pct: 65.0,
      produce_kg: 7.5, produce_load_mode: 'full', resp_w_per_kg_20c: 0.11, q10_resp: 2.1,
    }, overrides);
  }

  function makeCommercialConfig(overrides = {}) {
    const wallMm = Number(overrides.wall_insul_mm != null ? overrides.wall_insul_mm : 35.0);
    const lidMm = Number(overrides.lid_insul_mm != null ? overrides.lid_insul_mm : wallMm);
    const shellMm = 4.0;
    const base = Object.assign({
      name: 'Commercial Wholesale Bin (480 L · 1,200×800×680 mm)',
      outer_l_mm: 1200.0, outer_w_mm: 800.0, outer_h_mm: 680.0,
      insulation_mode: 'custom_single',
      wall_insul_mm: wallMm, wall_insul_k: K_PU_FOAM,
      lid_hdpe_mm: 4.0, lid_insul_mm: lidMm, lid_insul_k: K_PU_FOAM,
      shell_hdpe_mm: shellMm,
      xpe_foil_mm: 0, coir_mm: 0, coroplast_mm: 0,
      core_orientation: 'short_wall',
      n_wet_channels: 16, n_dry_channels: 16,
      pad_width_mm: 660.0, pad_length_mm: 480.0, channel_gap_mm: 3.0,
      plate_thick_mm: 1.0, pad_dry_thick_mm: 0.4, underplate_height_mm: 45.0,
      fan_model: '12025 12V Axial (120×120×25 mm)', n_fans: 4, fan_speed_pct: 80.0, work_split_pct: 30.0,
      override_flow_ls: null,
      scrubber_mode: 'fan_purge', scrubber_on: false, scrubber_watts: 0.0,
      electronics_watts: 0.05, reservoir_liters: 12.0, baseline_gas_ppm: 220.0,
      ambient_temp_c: 33.0, ambient_rh_pct: 65.0,
      produce_kg: 140.0, produce_load_mode: 'full', resp_w_per_kg_20c: 0.11, q10_resp: 2.1,
    }, overrides);
    const wMm = Number(base.wall_insul_mm);
    const lMm = Number(base.lid_insul_mm);
    base.inner_l_mm = Math.max(400.0, 1200.0 - 2.0 * (wMm + shellMm));
    base.inner_w_mm = Math.max(300.0, 800.0 - 2.0 * (wMm + shellMm));
    base.inner_h_mm = Math.max(300.0, 680.0 - (wMm + shellMm) - (lMm + 4.0));
    return base;
  }

  function sweepAirSplit(cfg, rValues = [20, 25, 30, 33, 36, 40, 45, 50, 55, 60, 67, 75]) {
    return rValues.map((r) => {
      const res = solveMCycleSimulation(Object.assign({}, cfg, { work_split_pct: Number(r) }), 24);
      return {
        r_pct: Number(r),
        t_supply_c: Number(res.t_supply_c.toFixed(2)),
        t_chamber_c: Number(res.t_chamber_c.toFixed(2)),
        q_cooling_w: Number(res.q_cooling_w.toFixed(2)),
        evap_ml_hr: Number(res.evap_ml_hr.toFixed(1)),
        eps_wb_pct: Number((res.eps_wb * 100.0).toFixed(1)),
        v_product_ls: Number(res.v_product_ls.toFixed(2)),
      };
    });
  }

  function sweepCommercialGrid(cfg, fanCounts = [1, 2, 3, 4, 6, 8], insulMmList = [20, 30, 35, 45, 60]) {
    const shellMm = cfg.shell_hdpe_mm;
    const zMat = insulMmList.map((tIns) =>
      fanCounts.map((nf) => {
        const c = Object.assign({}, cfg, {
          n_fans: nf,
          override_flow_ls: null,
          wall_insul_mm: tIns,
          lid_insul_mm: tIns,
          inner_l_mm: Math.max(400.0, cfg.outer_l_mm - 2.0 * (tIns + shellMm)),
          inner_w_mm: Math.max(300.0, cfg.outer_w_mm - 2.0 * (tIns + shellMm)),
          inner_h_mm: Math.max(300.0, cfg.outer_h_mm - 2.0 * (tIns + shellMm)),
        });
        return Number(solveMCycleSimulation(c, 20).t_chamber_c.toFixed(2));
      })
    );
    return { fanCounts, insulMmList, zMat };
  }

  // =========================================================================
  // 5. ML PREDICTION, GRADING, ACTUATORS & ROI MATH
  // =========================================================================
  function predictHours(w, temp, rh, gas, thermal) {
    const vals = [Number(temp), Number(rh), Number(gas), Number(thermal)];
    if (!vals.every(Number.isFinite)) return 0.0;
    const raw = w.bias + w.w_temp * vals[0] + w.w_rh * vals[1] + w.w_gas * vals[2] + w.w_thermal * vals[3];
    return raw > 0.0 ? raw : 0.0;
  }

  function classifyGrade(remHours) {
    if (remHours >= 48.0) return 'A';
    if (remHours >= 24.0) return 'B';
    if (remHours >= 8.0) return 'C';
    return 'D';
  }

  function gradeCountdown(predRem, grade) {
    const limits = { A: [48.0, 'B'], B: [24.0, 'C'], C: [8.0, 'D'] };
    if (!limits[grade]) return { next: null, hours: 0.0 };
    return { next: limits[grade][1], hours: Math.max(0.0, predRem - limits[grade][0]) };
  }

  function computeGasPurgeActive(gasPpm, prevPurgeActive = false) {
    if (!Number.isFinite(Number(gasPpm)) || gasPpm < 0) return false;
    if (gasPpm >= ESP32_WEIGHTS.gas_purge_on_ppm) return true;
    if (gasPpm <= ESP32_WEIGHTS.gas_purge_off_ppm) return false;
    return Boolean(prevPurgeActive);
  }

  function computeFanDutyPct(tempC, rhPct, gasPpm, prevPurgeActive = false) {
    const raw = ESP32_WEIGHTS.fan_bias + ESP32_WEIGHTS.fan_w_temp * tempC + ESP32_WEIGHTS.fan_w_rh * rhPct + ESP32_WEIGHTS.fan_w_gas * gasPpm;
    const clamped = Math.max(0, Math.min(100, raw));
    let duty = Math.floor(clamped + 0.5);
    if (computeGasPurgeActive(gasPpm, prevPurgeActive) && duty < ESP32_WEIGHTS.gas_purge_min_fan_pct) {
      duty = ESP32_WEIGHTS.gas_purge_min_fan_pct;
    }
    if (duty > 0 && ESP32_WEIGHTS.fan_min_active_pct > 0 && duty < ESP32_WEIGHTS.fan_min_active_pct) {
      duty = ESP32_WEIGHTS.fan_min_active_pct;
    }
    return Math.max(0, Math.min(100, duty));
  }

  function computePumpOn(tempC, rhPct, prevPumpOn = false) {
    if (rhPct >= ESP32_WEIGHTS.pump_off_max_rh_pct) return false;
    if (rhPct <= ESP32_WEIGHTS.pump_dry_on_rh_pct) return true;
    if (tempC >= ESP32_WEIGHTS.pump_on_temp_c && rhPct <= ESP32_WEIGHTS.pump_on_max_rh_pct) return true;
    if (tempC <= ESP32_WEIGHTS.pump_off_temp_c) return false;
    return Boolean(prevPumpOn);
  }

  function isControlBatch(batchId) {
    const low = String(batchId || '').toLowerCase();
    return low.includes('ambient') || low.includes('control');
  }

  function isCooledBatch(batchId) {
    return !isControlBatch(batchId);
  }

  function formatBatchLabel(batchId) {
    const bid = String(batchId || '');
    const low = bid.toLowerCase();
    if (low.includes('ambient')) return `${bid} (Ambient Control)`;
    if (low.includes('control')) return `${bid} (Control)`;
    return bid;
  }

  function batchGroupLabel(batchId) {
    const low = String(batchId || '').toLowerCase();
    if (low.includes('ambient')) return 'Ambient Control';
    if (low.includes('control')) return 'Control';
    return 'Cooled Vault';
  }

  function sortBatches(rawBatches) {
    return rawBatches.slice().sort((a, b) => {
      const sa = String(a), sb = String(b);
      const ca = isControlBatch(sa) ? 1 : 0, cb = isControlBatch(sb) ? 1 : 0;
      if (ca !== cb) return ca - cb;
      const pa = (sa.toLowerCase().startsWith('live') || sa.toLowerCase().includes('agrocool')) ? 0 : 1;
      const pb = (sb.toLowerCase().startsWith('live') || sb.toLowerCase().includes('agrocool')) ? 0 : 1;
      if (pa !== pb) return pa - pb;
      return sa.localeCompare(sb);
    });
  }

  function computeConsumableEstimates(ctx, waterRefilledAt, scrubberReplacedAt) {
    const batchElapsedDays = (ctx.thermal / Math.max(ctx.temp, 1.0)) / 24.0;
    const nowMs = Date.now();

    let wElapsed = batchElapsedDays;
    if (waterRefilledAt) {
      const parsed = Date.parse(waterRefilledAt);
      if (Number.isFinite(parsed)) wElapsed = Math.max(0.0, (nowMs - parsed) / 86400000.0);
    }
    let sElapsed = batchElapsedDays;
    if (scrubberReplacedAt) {
      const parsed = Date.parse(scrubberReplacedAt);
      if (Number.isFinite(parsed)) sElapsed = Math.max(0.0, (nowMs - parsed) / 86400000.0);
    }

    const wDaysLeft = Math.max(0.0, DEFAULT_WATER_DAYS_PER_FILL - wElapsed);
    const sDaysLeft = Math.max(0.0, DEFAULT_SCRUBBER_DAYS_PER_PACK - sElapsed);
    const wPct = Math.round(Math.min(100.0, Math.max(0.0, (wDaysLeft / DEFAULT_WATER_DAYS_PER_FILL) * 100.0)));
    const sPct = Math.round(Math.min(100.0, Math.max(0.0, (sDaysLeft / DEFAULT_SCRUBBER_DAYS_PER_PACK) * 100.0)));
    return { water_pct: wPct, water_days_left: wDaysLeft, scrubber_pct: sPct, scrubber_days_left: sDaysLeft };
  }

  function nextAction(ctx) {
    if (ctx.water_pct < 15) return 'Refill water tank now';
    if (ctx.water_pct < 30) return 'Refill water tank soon';
    if (ctx.grade === 'C' || ctx.grade === 'D') return 'Sell this batch first';
    return 'All good · Keep lid closed';
  }

  function computeRoiMetrics(opts = {}) {
    const qBatch = Math.max(0.0, Number(opts.produce_kg_per_batch ?? 7.5));
    const nMo = Math.max(1, Math.round(Number(opts.batches_per_month ?? 8)));
    const nU = Math.max(1, Math.round(Number(opts.n_units ?? 1)));
    const qMo = qBatch * nMo;

    const s0 = Math.min(1.0, Math.max(0.0, Number(opts.spoil_no_cool ?? 0.30)));
    const s1 = Math.min(1.0, Math.max(0.0, Number(opts.spoil_cool ?? 0.08)));
    const pNorm = Math.max(0.0, Number(opts.p_normal ?? 5.00));
    const bVal = Math.min(Math.max(0.0, Number(opts.distress_bonus ?? 1.00)), pNorm);
    const pDist = Math.max(0.0, pNorm - bVal);
    const cap = Math.max(0.0, Number(opts.capex ?? 640.56));

    const kCost = Math.max(0.0, Number(opts.kmno4_cost ?? 0.0));
    const kLife = Math.max(1, Math.round(Number(opts.kmno4_life_batches ?? 3)));
    const celCost = Math.max(0.0, Number(opts.cellulose_cost ?? 20.71));
    const celLifeMo = Math.max(1, Math.round(Number(opts.cellulose_life_months ?? 6)));
    const cCost = Math.max(0.0, Number(opts.coir_cost ?? 23.92));
    const cLifeMo = Math.max(1, Math.round(Number(opts.coir_life_months ?? 18)));
    const batCost = Math.max(0.0, Number(opts.battery_cost ?? 45.00));
    const batLifeMo = Math.max(1, Math.round(Number(opts.battery_life_months ?? 6)));

    const kmno4Mo = (kCost / kLife) * nMo;
    const celluloseMo = celCost / celLifeMo;
    const coirMo = cCost / cLifeMo;
    const batteryMo = batCost / batLifeMo;
    const opexMo = kmno4Mo + celluloseMo + coirMo + batteryMo;
    const opexYr = opexMo * 12.0;
    const opexPerBatch = opexMo / nMo;

    const grade = opts.grade || 'A';
    let s1Batch = s1, pBatchAchieved = pNorm, bBatchEff = bVal;
    let gradeNote = 'Fresh holdable quality — earns full normal market price (P_normal).';
    if (grade === 'C') {
      pBatchAchieved = pDist;
      bBatchEff = 0.0;
      gradeNote = 'Grade C (sell today) — freshness hold bonus B is forfeited (sells at P_distress), but spoilage reduction still protects kg.';
    } else if (grade === 'D') {
      s1Batch = Math.max(s1, s0 * 0.75);
      pBatchAchieved = pDist;
      bBatchEff = 0.0;
      gradeNote = 'Grade D (urgent spoilage risk) — freshness hold bonus forfeited and effective spoilage rises toward open-crate baseline.';
    }

    const savedKgBatch = qBatch * (s0 - s1Batch);
    const baselineSellableKgBatch = qBatch * (1.0 - s0);
    const agrocoolSellableKgBatch = qBatch * (1.0 - s1Batch);
    const openCrateRevBatch = baselineSellableKgBatch * pDist;
    const estCrateValueBatch = agrocoolSellableKgBatch * pBatchAchieved;
    const grossBenefitBatch = (savedKgBatch * pBatchAchieved) + (baselineSellableKgBatch * bBatchEff);
    const netProtectedGainBatch = grossBenefitBatch - opexPerBatch;

    const savedKgMo = qMo * (s0 - s1) * nU;
    const savedKgYr = savedKgMo * 12.0;
    const baselineSellableKgMo = qMo * (1.0 - s0) * nU;
    const agrocoolSellableKgMo = qMo * (1.0 - s1) * nU;
    const openCrateRevMo = baselineSellableKgMo * pDist;
    const agrocoolRevMo = agrocoolSellableKgMo * pNorm;
    const grossBenefitMo = (savedKgMo * pNorm) + (baselineSellableKgMo * bVal);
    const totalCapex = cap * nU;
    const totalOpexMo = opexMo * nU;
    const totalOpexYr = opexYr * nU;
    const netBenefitMo = grossBenefitMo - totalOpexMo;
    const annualNetBenefit = netBenefitMo * 12.0;
    const netProfit1yr = annualNetBenefit - totalCapex;
    const roi1yrPct = totalCapex > 0 ? (netProfit1yr / totalCapex) * 100.0 : 0.0;
    const paybackMonths = netBenefitMo > 0 ? (totalCapex / netBenefitMo) : null;

    return {
      n_units: nU, unit_capex: cap, q_batch: qBatch, n_mo: nMo, q_mo: qMo * nU,
      s0, s1, s1_batch: s1Batch, p_normal: pNorm, distress_bonus: bVal, p_distress: pDist,
      p_batch_achieved: pBatchAchieved, b_batch_eff: bBatchEff, grade, grade_note: gradeNote,
      capex: totalCapex, kmno4_cost: kCost, kmno4_life: kLife, cellulose_cost: celCost, cellulose_life_mo: celLifeMo,
      coir_cost: cCost, coir_life_mo: cLifeMo, battery_cost: batCost, battery_life_mo: batLifeMo,
      kmno4_mo: kmno4Mo * nU, cellulose_mo: celluloseMo * nU, coir_mo: coirMo * nU, battery_mo: batteryMo * nU,
      opex_per_batch: opexPerBatch, opex_mo: totalOpexMo, opex_yr: totalOpexYr,
      saved_kg_batch: savedKgBatch, baseline_sellable_kg_batch: baselineSellableKgBatch,
      agrocool_sellable_kg_batch: agrocoolSellableKgBatch, open_crate_rev_batch: openCrateRevBatch,
      est_crate_value_batch: estCrateValueBatch, gross_benefit_batch: grossBenefitBatch,
      net_protected_gain_batch: netProtectedGainBatch,
      saved_kg_mo: savedKgMo, saved_kg_yr: savedKgYr, baseline_sellable_kg_mo: baselineSellableKgMo,
      agrocool_sellable_kg_mo: agrocoolSellableKgMo, open_crate_rev_mo: openCrateRevMo,
      agrocool_rev_mo: agrocoolRevMo, gross_benefit_mo: grossBenefitMo, net_benefit_mo: netBenefitMo,
      annual_net_benefit: annualNetBenefit, net_profit_1yr: netProfit1yr, roi_1yr_pct: roi1yrPct,
      payback_months: paybackMonths,
    };
  }

  function estimateVsOpenCrate(weights, ctx, sim, cfg, roiParams) {
    const ambT = sim ? sim.t_amb_c : ctx.ambient;
    const cooledT = sim ? sim.t_chamber_c : ctx.temp;
    const cooledRh = sim ? sim.rh_chamber_pct : ctx.rh;
    const cooledGas = sim ? sim.eff_gas_ppm : ctx.gas;

    const elapsedH = ctx.thermal / Math.max(ctx.temp, 1.0);
    const cooledHours = predictHours(weights, cooledT, cooledRh, cooledGas, cooledT * elapsedH);
    const openHours = predictHours(weights, ambT, OPEN_CRATE_RH, ctx.gas, ambT * elapsedH);
    const gainH = Math.max(0.0, cooledHours - openHours);
    const cooler = Math.max(0.0, ambT - cooledT);

    const batchKg = cfg ? cfg.produce_kg : (roiParams?.roi_batch_kg ?? 7.5);
    const batchesMo = roiParams?.roi_batches_mo ?? 8;
    const spoilAmb = (roiParams?.roi_spoil_amb ?? 30) / 100.0;
    const spoilCool = (roiParams?.roi_spoil_cool ?? 8) / 100.0;
    const coolingFactor = Math.min(1.25, Math.max(0.0, cooler / 5.5));
    const savedKgYr = Math.max(0.0, batchKg * batchesMo * 12.0 * Math.max(0.0, spoilAmb - spoilCool) * coolingFactor);
    const basis = `Simulated AgroCool (${cooledT.toFixed(1)} °C) vs ${ambT.toFixed(1)} °C outside (open-crate baseline)`;
    return { cooler, gain_h: gainH, saved_kg_yr: savedKgYr, basis };
  }

  function explainPrediction(weights, rows, ctx) {
    const mean = (col, fallback) => {
      const vals = rows.map((r) => Number(r[col])).filter(Number.isFinite);
      return vals.length ? vals.reduce((a, b) => a + b, 0) / vals.length : fallback;
    };
    const xMean = {
      temp: mean('temp', 25.0),
      rh: mean('rh', 85.0),
      gas: mean('gas', 200.0),
      thermal_hours: mean('thermal_hours', 250.0),
    };
    const feats = [
      ['Temperature', 'w_temp', 'temp', ctx.temp],
      ['Humidity', 'w_rh', 'rh', ctx.rh],
      ['Spoilage gas', 'w_gas', 'gas', ctx.gas],
      ['Heat exposure', 'w_thermal', 'thermal_hours', ctx.thermal],
    ];
    const base = weights.bias + feats.reduce((s, [, k, col]) => s + weights[k] * xMean[col], 0);
    const deltas = feats.map(([label, k, col, val]) => [label, weights[k] * (val - xMean[col])]);
    return { base, deltas, xMean };
  }

  function buildLocalPreviewDataset() {
    const now = Date.now();
    const cooledPts = [
      [0.0, 24.8, 85.2, 130.0, 0.0, 90.0],
      [3.0, 24.3, 85.8, 136.0, 73.5, 87.5],
      [6.0, 23.9, 86.4, 142.0, 146.0, 85.0],
      [9.0, 23.6, 86.9, 148.0, 217.0, 82.5],
      [12.0, 23.5, 87.2, 154.0, 287.5, 80.0],
      [15.0, 23.7, 87.5, 160.0, 358.5, 77.5],
      [18.0, 23.6, 87.7, 166.0, 429.5, 75.0],
      [21.0, 23.4, 87.9, 172.0, 500.0, 72.5],
      [24.0, 23.5, 88.0, 178.0, 570.5, 70.0],
      [27.0, 23.6, 87.8, 184.0, 641.0, 67.5],
      [30.0, 23.5, 87.6, 190.0, 711.5, 65.0],
      [33.0, 23.4, 87.4, 196.0, 782.0, 62.5],
    ];
    const ambientPts = [
      [0.0, 31.2, 69.5, 165.0, 0.0, 42.0],
      [3.0, 31.6, 68.8, 192.0, 94.0, 38.0],
      [6.0, 32.1, 67.9, 222.0, 190.0, 34.0],
      [9.0, 32.6, 66.8, 254.0, 287.5, 30.0],
      [12.0, 32.9, 65.9, 288.0, 386.0, 26.0],
      [15.0, 33.0, 65.2, 322.0, 485.0, 22.0],
      [18.0, 32.7, 66.0, 358.0, 583.5, 18.0],
      [21.0, 32.3, 66.8, 394.0, 681.0, 14.5],
      [24.0, 32.5, 66.2, 430.0, 778.5, 11.0],
      [27.0, 32.8, 65.6, 466.0, 876.5, 8.0],
      [30.0, 33.0, 65.1, 502.0, 975.5, 5.5],
      [33.0, 32.6, 65.8, 536.0, 1074.0, 3.5],
    ];
    const rows = [];
    let id = 1;
    cooledPts.forEach(([hrs, t, rh, gas, th, rem]) => {
      rows.push({
        id: id++,
        batch_id: 'B01_AgroCool', crate_id: 'crate-01',
        temp: t, rh, gas, thermal_hours: th, remaining_hours: rem,
        created_at: new Date(now - (33.0 - hrs) * 3600000).toISOString(),
        solar_charging: null, battery_pct: null, battery_v: null,
      });
    });
    ambientPts.forEach(([hrs, t, rh, gas, th, rem]) => {
      rows.push({
        id: id++,
        batch_id: 'B02_Ambient', crate_id: 'crate-02',
        temp: t, rh, gas, thermal_hours: th, remaining_hours: rem,
        created_at: new Date(now - (33.0 - hrs) * 3600000).toISOString(),
        solar_charging: null, battery_pct: null, battery_v: null,
      });
    });
    return rows;
  }

  global.AgroCoolPhysics = {
    FAN_PRESETS, INSULATION_PRESETS, ESP32_WEIGHTS, LEGACY_SEEDED_BATCH_IDS,
    CO2E_FACTOR_KG_PER_KG, BANANA_KEY, BUILTIN_CROP_PRESETS, FARMER_GRADE_THEMES,
    satVaporPressure, humidityRatio, satHumidityRatio, relativeHumidityFromW,
    dewPointTemp, wetBulbTemp, computeInsulationUA, solveMCycleSimulation,
    makePrototypeConfig, makeCommercialConfig, sweepAirSplit, sweepCommercialGrid,
    predictHours, classifyGrade, gradeCountdown, computeGasPurgeActive, computeFanDutyPct, computePumpOn,
    isControlBatch, isCooledBatch, formatBatchLabel, batchGroupLabel, sortBatches,
    computeConsumableEstimates, nextAction, computeRoiMetrics, estimateVsOpenCrate,
    explainPrediction, buildLocalPreviewDataset,
  };
})(window);
