"""Per-system health verdicts.

Each check looks at the flattened live data of one or more modules plus the stored
faults and returns a verdict with its evidence. Verdicts:

    OK        measured, inside the normal band
    WATCH     measured, slightly outside, or a stored fault with no live confirmation
    FIX       measured, clearly outside, or a present fault
    NO DATA   the job answered but the field names are not mapped yet (raw values are
              still in the module section and the raw JSON), or the job did not answer

Nothing here replaces the findings rules; this is the systematic walk through every
system so that "the scan said nothing" can be told apart from "the scan did not look".
"""
import fault_kb as KB
import findings as FD
import report as RP

ORDER = {"NO DATA": 0, "OK": 1, "WATCH": 2, "FIX": 3}


def _v(fm, flat, logical):
    return FD.resolve(fm, flat, logical)[0]


def _raw_keys(flat, *needles):
    """Raw field names in a flat dict that contain all the needles (upper-case)."""
    out = []
    for k in flat:
        if k.startswith("@"):
            continue
        ku = k.upper()
        if all(n in ku for n in needles):
            out.append(k)
    return out


def _band(v, lo, hi):
    return v is not None and lo <= v <= hi


def _check(system, verdict, lines, note=""):
    return {"system": system, "verdict": verdict, "lines": lines, "note": note}


def _fault_verdict(mod):
    """Verdict contribution of a module's stored faults."""
    if mod is None or mod["status"] == "no-response":
        return "NO DATA", ["module did not answer"]
    if mod["status"] == "error":
        return "WATCH", [f"identification ok, fault read failed: {mod.get('error', '')}"]
    if not mod["faults"]:
        return "OK", ["fault memory empty"]
    sev = (mod.get("severity") or "watch")
    present = [r for r in mod["faults"] if RP.is_present(r)]
    verdict = "FIX" if sev in ("fix", "safety") or present else "WATCH"
    return verdict, [f"{mod['fault_count']} stored fault(s), worst severity {sev.upper()}"
                     + (f", {len(present)} present now" if present else "")]


def health_checks(scan, flat, faults_by_module, o2_samples=None):
    prof = scan["profile"]
    fm = prof["fields"]
    bl = KB.BASELINES.get(prof["key"], {})
    mods = {m["key"]: m for m in scan["modules"]}
    dme, dsc, ike, lcm, gm, ihka, ews = (flat.get(k, {}) for k in
                                         ("DME", "DSC", "IKE", "LCM", "GM", "IHKA", "EWS"))
    out = []

    rpm = _v(fm, dme, "rpm")
    running = rpm is not None and rpm > 400
    coolant = _v(fm, dme, "coolant")
    oil = _v(fm, dme, "oil_temp")
    # "warm" for judging the cooling system means fully heat-soaked, not just past 80 C
    warm = coolant is not None and (coolant >= 85 or (coolant >= 80 and oil is not None and oil >= 75))
    warm_idle = coolant is not None and coolant >= 80          # enough for idle / mixture / O2 judgements

    # ---- 1. Charging and supply ------------------------------------------------
    volts = {}
    for key, flatm, logical in (("DME", dme, "battery"), ("LCM", lcm, "battery"),
                                ("GM", gm, "battery"), ("IHKA", ihka, "battery")):
        v = _v(fm, flatm, logical)
        if v is None:
            for k in _raw_keys(flatm, "U_BATT") + _raw_keys(flatm, "UBATT") + _raw_keys(flatm, "KLEMME30") \
                     + _raw_keys(flatm, "U30"):
                if k.endswith("_WERT"):
                    v = FD._num(flatm[k])
                    break
        if v is not None:
            volts[key] = v
    dsc_kl15 = None
    for k in _raw_keys(dsc, "ZUENDUNG"):
        if k.endswith("_WERT"):
            dsc_kl15 = FD._num(dsc[k])
    if volts:
        lo_b, hi_b = bl.get("battery_running", (13.5, 14.6, "V", ""))[:2]
        lo_k, hi_k = bl.get("battery_key_on", (12.2, 12.9, "V", ""))[:2]
        lines = [", ".join(f"{k} {v:.2f} V" for k, v in volts.items())
                 + (f"; DSC terminal-15 {dsc_kl15:.2f} V" if dsc_kl15 is not None else "")]
        vmin, vmax = min(volts.values()), max(volts.values())
        if running:
            verdict = "OK" if lo_b <= vmin and vmax <= hi_b else ("WATCH" if vmin >= 13.0 else "FIX")
            lines.append(f"engine running: expect {lo_b}-{hi_b} V at every module")
        else:
            verdict = "OK" if lo_k <= vmin else ("WATCH" if vmin >= 11.8 else "FIX")
            lines.append(f"engine off: expect {lo_k}-{hi_k} V (resting)")
        if vmax - vmin > 1.0:
            verdict = max(verdict, "WATCH", key=ORDER.get)
            lines.append(f"spread between modules {vmax - vmin:.2f} V: a supply or ground path is dropping voltage "
                         f"(modules measure after their own fuses; up to ~0.5 V apart is normal)")
        if dsc_kl15 is not None and running and dsc_kl15 < vmin - 0.8:
            verdict = max(verdict, "WATCH", key=ORDER.get)
            lines.append("DSC ignition feed is lower than the other modules: check its terminal-15 fuse / ignition switch")
        out.append(_check("Charging and supply", verdict, lines))
    else:
        out.append(_check("Charging and supply", "NO DATA", ["no battery voltage field found"]))

    # ---- 2. Mixture (fuel trims) ------------------------------------------------
    add1, add2 = _v(fm, dme, "lambda_add_b1"), _v(fm, dme, "lambda_add_b2")
    mul1, mul2 = _v(fm, dme, "lambda_mult_b1"), _v(fm, dme, "lambda_mult_b2")
    int1, int2 = _v(fm, dme, "lambda_int_b1"), _v(fm, dme, "lambda_int_b2")
    if any(x is not None for x in (add1, add2, mul1, mul2, int1, int2)):
        la = bl.get("lambda_add", (-0.15, 0.15))[:2]
        lm = bl.get("lambda_mult", (-6, 6))[:2]
        li = bl.get("lambda_int", (0.94, 1.06))[:2]
        lines, verdict = [], "OK"
        if add1 is not None:
            lines.append(f"additive (idle) trims {add1:+.3f} / {add2 if add2 is None else add2:+.3f} ms  (normal {la[0]}..{la[1]})"
                         if add2 is not None else f"additive trim b1 {add1:+.3f} ms")
            if not (_band(add1, *la) and (add2 is None or _band(add2, *la))):
                verdict = "FIX"
                lines.append("additive outside band: unmetered air at idle (positive) or a dribbling injector / leaking purge (negative)")
        if mul1 is not None:
            lines.append(f"multiplicative (load) trims {mul1:+.2f} / {mul2 if mul2 is None else mul2:+.2f} %  (normal {lm[0]}..{lm[1]})"
                         if mul2 is not None else f"multiplicative trim b1 {mul1:+.2f} %")
            if not (_band(mul1, *lm) and (mul2 is None or _band(mul2, *lm))):
                verdict = "FIX"
                lines.append("multiplicative outside band: MAF reading wrong, fuel delivery, or exhaust leak before the sensors")
        if int1 is not None:
            lines.append(f"live integrators {int1:.3f} / {int2 if int2 is None else int2:.3f}  (normal {li[0]}..{li[1]}; exactly 1.000 = open loop)"
                         if int2 is not None else f"integrator b1 {int1:.3f}")
            if int1 == 1.0 and (int2 is None or int2 == 1.0):
                lines.append("open loop at the time of the read (cold, or sensors not yet active)")
            elif not (_band(int1, *li) and (int2 is None or _band(int2, *li))):
                verdict = max(verdict, "WATCH", key=ORDER.get)
        if add1 is not None and add2 is not None and abs(add1 - add2) > 0.1:
            verdict = max(verdict, "WATCH", key=ORDER.get)
            lines.append("banks disagree: the cause is on one bank (cyl 1-3 or 4-6), not the whole intake")
        out.append(_check("Mixture (fuel trims)", verdict, lines))
    else:
        out.append(_check("Mixture (fuel trims)", "NO DATA", ["trim fields not found"]))

    # ---- 3. Idle control -----------------------------------------------------------
    icv, adapt, integ = _v(fm, dme, "icv_duty"), _v(fm, dme, "idle_adaptation"), _v(fm, dme, "idle_integrator")
    cat_heat = _v(fm, dme, "cat_heating")
    ac = _v(fm, dme, "ac_on")
    if running and (icv is not None or rpm is not None):
        lines, verdict = [], "OK"
        lo_r, hi_r = bl.get("rpm_idle_warm", (650, 780))[:2]
        if warm_idle:
            hi_eff = hi_r + (150 if ac == 1 else 120)
            lines.append(f"idle {rpm:.0f} rpm (normal {lo_r}..{hi_r} warm; up to {hi_eff:.0f} with AC / charging demand)")
            if rpm > hi_eff or rpm < lo_r - 50:
                verdict = "WATCH"
        else:
            lines.append(f"idle {rpm:.0f} rpm at {coolant:.0f} C (cold: judged only when warm)" if coolant is not None
                         else f"idle {rpm:.0f} rpm, coolant not read (judged only when known warm)")
        if icv is not None:
            lo_i, hi_i = bl.get("icv_duty", (20, 50))[:2]
            lines.append(f"ICV duty {icv:.1f} % (normal {lo_i}..{hi_i})")
            if not _band(icv, lo_i - 5, hi_i + 10):
                verdict = max(verdict, "FIX" if icv > hi_i + 20 else "WATCH", key=ORDER.get)
                lines.append("high duty = the valve is open a lot: leak elsewhere or a sticky valve; low = something else is feeding air")
        if adapt is not None:
            lo_a, hi_a = bl.get("idle_adaptation", (-6, 6))[:2]
            lines.append(f"idle adaptation {adapt:+.2f} (normal {lo_a}..{hi_a})")
            if not _band(adapt, lo_a, hi_a):
                verdict = max(verdict, "WATCH", key=ORDER.get)
        if integ is not None:
            lines.append(f"idle integrator {integ:+.2f}")
        if cat_heat == 1:
            lines.append("STAT_KATHEIZEN_EIN=1 (reads 1 even fully warm on this car; meaning unconfirmed, ignored)")
        out.append(_check("Idle control (ICV)", verdict, lines))
    elif not running:
        out.append(_check("Idle control (ICV)", "NO DATA", ["engine not running during the scan"]))
    else:
        out.append(_check("Idle control (ICV)", "NO DATA", ["idle fields not found"]))

    # ---- 4. Misfire counters and cylinder balance ------------------------------------
    mis = {n: FD.resolve_cyl(fm, dme, "misfire_cyl", n)[0] for n in range(1, 7)}
    rough = {n: FD.resolve_cyl(fm, dme, "roughness_cyl", n)[0] for n in range(1, 7)}
    mis = {n: v for n, v in mis.items() if v is not None}
    rough = {n: v for n, v in rough.items() if v is not None}
    if mis or rough:
        lines, verdict = [], "OK"
        if mis:
            total = sum(mis.values())
            lines.append("misfire counters: " + ", ".join(f"cyl{n} {v:.0f}" for n, v in sorted(mis.items())))
            if total > 0:
                verdict = "FIX" if total >= 5 else "WATCH"
        if rough:
            hi = bl.get("roughness", (0, 0.6))[1]
            order = sorted(rough.items(), key=lambda kv: -kv[1])
            lines.append("roughness (one read): " + ", ".join(f"cyl{n} {v:.2f}" for n, v in order)
                         + f"  (normal < {hi}; a drive log averages this properly)")
            if order[0][1] > hi:
                verdict = max(verdict, "WATCH", key=ORDER.get)
            low = sorted(rough.values())[:3]
            if low and order[0][1] > 0.45 and order[0][1] > 2.5 * max(low[len(low) // 2], 0.1):
                lines.append(f"cyl{order[0][0]} stands out from the quiet half of the engine")
        if not running:
            lines.append("engine off: counters are the stored values")
        out.append(_check("Misfire / cylinder balance", verdict, lines))
    else:
        out.append(_check("Misfire / cylinder balance", "NO DATA", ["roughness job did not answer"]))

    # ---- 5. Cooling ----------------------------------------------------------------
    if coolant is not None:
        lines, verdict = [f"coolant {coolant:.1f} C" + (f", oil {oil:.1f} C" if oil is not None else "")], "OK"
        lo_c, hi_c = bl.get("coolant_warm", (85, 108))[:2]
        if running and not warm:
            lines.append("engine still warming up (oil below 75 C): thermostat judged on a fully warm run or a drive log")
        elif running and warm and not _band(coolant, lo_c, hi_c):
            verdict = "WATCH" if coolant < lo_c else "FIX"
        if running and oil is not None and warm and oil < coolant - 25:
            lines.append("oil much colder than coolant: engine has not been running long (or the oil sensor)")
        th = [k for k in _raw_keys(dme, "THERMOSTAT") if not k.startswith("@")]
        if th:
            flags = [k for k in th if str(dme.get(k)) == "1" and ("DEFEKT" in k.upper() or "FEHLER" in k.upper())]
            lines.append("map-thermostat self-check: " + ("flags set: " + ", ".join(flags) if flags else "no fault flags"))
            if flags:
                verdict = "FIX"
        out.append(_check("Cooling / thermostat", verdict, lines))
    else:
        out.append(_check("Cooling / thermostat", "NO DATA", ["coolant field not found"]))

    # ---- 6. VANOS ------------------------------------------------------------------
    vin_, vex = _v(fm, dme, "vanos_in"), _v(fm, dme, "vanos_ex")
    if vin_ is not None or vex is not None:
        lines, verdict = [], "OK"
        lines.append(f"cam positions: intake {vin_ if vin_ is None else round(vin_, 1)}, exhaust {vex if vex is None else round(vex, 1)} deg")
        texts = [str(dme[k]) for k in _raw_keys(dme, "MESS_VANOS") if k.endswith("_TEXT")]
        if texts and all("NICHT GESTARTET" in t.upper() for t in texts):
            lines.append("VANOS adjustment-time / leak tests: never run on this car (health --tests vanos-in --yes)")
        else:
            for key, label in (("VERSTELLZEIT_MESS", "adjustment-time test"), ("DICHTHEIT_MESS", "leak-tightness test")):
                ks = [k for k in _raw_keys(dme, key) if k.endswith("_WERT") or k.endswith("_TEXT")]
                if ks:
                    lines.append(f"{label}: " + ", ".join(f"{k.replace('STAT_', '').replace('_MESS_VANOS', '')}={RP._fmt_num(dme[k]) if k.endswith('_WERT') else dme[k]}" for k in ks[:8]))
        for key, label in (("FLANKENADAPTION", "cam-edge adaptation"), ("ROHWERT", "raw cam sensor")):
            ks = [k for k in _raw_keys(dme, key) if k.endswith("_WERT")]
            if ks:
                lines.append(f"{label}: " + ", ".join(f"{k.replace('STAT_VANOS_NW_', '').replace('_WERT', '')}={RP._fmt_num(dme[k])}" for k in ks[:4]))
        out.append(_check("VANOS", verdict, lines))
    else:
        out.append(_check("VANOS", "NO DATA", ["VANOS position jobs did not answer"]))

    # ---- 7. Air path: MAF, load, throttle ---------------------------------------------
    maf, load, thr = _v(fm, dme, "maf"), _v(fm, dme, "load"), _v(fm, dme, "throttle")
    if running and (maf is not None or load is not None):
        lines, verdict = [], "OK"
        if maf is not None:
            lines.append(f"air mass {maf:.1f} kg/h at {rpm:.0f} rpm (M54 warm idle ~12-20)")
            if warm_idle and rpm < 1000 and not _band(maf, 10, 26):
                verdict = "WATCH"
                lines.append("outside the idle band: MAF reading, leak after the MAF (reads low), or high idle demand")
        if load is not None:
            lines.append(f"load {load:.1f} (idle ~95-140 on this car)")
        if thr is not None:
            lines.append(f"throttle {thr:.1f} deg")
        ad = [k for k in _raw_keys(dme, "DK_ADAP") if k.endswith("_WERT") or k.endswith("_TEXT")]
        if ad:
            lines.append("throttle adaptation: " + ", ".join(f"{k.replace('STAT_', '')}={dme[k]}" for k in ad[:4]))
        out.append(_check("Air path (MAF / throttle)", verdict, lines))
    elif not running:
        out.append(_check("Air path (MAF / throttle)", "NO DATA", ["engine not running"]))
    else:
        out.append(_check("Air path (MAF / throttle)", "NO DATA", ["MAF / load fields not found"]))

    # ---- 8. Oxygen sensors and catalyst ------------------------------------------------
    o2 = o2_samples or {}
    pre = {k: v for k, v in o2.items() if "pre" in k}
    post = {k: v for k, v in o2.items() if "post" in k}
    sig = _raw_keys(dme, "LS_VKAT_SIGNAL") + _raw_keys(dme, "LS_NKAT_SIGNAL") + _raw_keys(dme, "L_SONDE")
    if pre or post or sig:
        lines, verdict = [], "OK"
        for name, s in sorted(pre.items()):
            amp = s["max"] - s["min"]
            lines.append(f"{name}: {s['min']:.3f}..{s['max']:.3f} V over {s['n']} reads (swing {amp:.3f})")
            if running and warm_idle and amp < 0.3:
                verdict = max(verdict, "WATCH", key=ORDER.get)
                lines.append("  pre-cat sensor should swing ~0.1-0.9 V several times a second when warm; little swing = lazy sensor or open loop")
        for name, s in sorted(post.items()):
            amp = s["max"] - s["min"]
            lines.append(f"{name}: {s['min']:.3f}..{s['max']:.3f} V over {s['n']} reads (swing {amp:.3f})")
            if running and warm_idle and amp > 0.3:
                verdict = max(verdict, "WATCH", key=ORDER.get)
                lines.append("  post-cat sensor should sit nearly steady (~0.6-0.8 V); swinging with the front sensor = catalyst not storing oxygen")
        if not pre and not post and sig:
            lines.append("single reads only: " + ", ".join(f"{k.replace('STAT_', '')}={dme[k]}" for k in sig[:4] if k.endswith("_WERT")))
            lines.append("(run 'health' for sampled switching)")
        heat = [k for k in _raw_keys(dme, "HEIZUNG_TV") if k.endswith("_WERT") and "_MWB" not in k]
        if heat:
            lines.append("heater duties: " + ", ".join(f"{k.replace('STAT_LS_', '').replace('_WERT', '')}={RP._fmt_num(dme[k])}" for k in heat))
        if not running or not warm_idle:
            lines.append("judged only with a warm, running engine")
            verdict = "NO DATA" if verdict == "OK" else verdict
        out.append(_check("Oxygen sensors / catalyst", verdict, lines))
    else:
        out.append(_check("Oxygen sensors / catalyst", "NO DATA", ["lambda sensor signal jobs did not answer"]))

    # ---- 9. Emissions self-checks and readiness -----------------------------------------
    # Field names from jobinfo MS430DS0 STATUS_DIGITAL_OBDII / STATUS_DIAGNOSEWERTE_KAT_LS_SEK (2026-11-05)
    mil = FD._num(dme.get("STAT_MIL", dme.get("STATUS_MIL")))
    n_mil = FD._num(dme.get("ANZAHL_MIL"))
    rdy = {k[9:]: FD._num(v) for k, v in dme.items() if k.startswith("STAT_RDY_")}
    sup = {k[9:]: FD._num(v) for k, v in dme.items() if k.startswith("STAT_UBW_")}
    km_mil = FD._num(dme.get("KM_STAND_MIL_AN"))
    cat = {k: FD._num(v) for k, v in dme.items() if k.startswith("STAT_DIAGNOSEWERTE_") and k.endswith("_WERT")}
    names = {"LSH": "O2 heaters", "LS": "O2 sensors", "SLS": "secondary air", "TES": "tank leak", "KKV": "catalyst",
             "KOMP": "components", "KVS": "fuel system", "AUS": "misfire"}
    if mil is not None or rdy or cat:
        lines, verdict = [], "OK"
        if mil is not None:
            lines.append(f"MIL (check-engine lamp) {'ON' if mil else 'off'}"
                         + (f", {n_mil:.0f} emissions fault(s) behind it" if n_mil else "")
                         + (f", {km_mil:.0f} km driven with it on" if km_mil else ""))
            if mil:
                verdict = "FIX"
        if rdy:
            done = [names.get(k, k) for k, v in rdy.items() if v == 1]
            notyet = [names.get(k, k) for k, v in rdy.items() if v == 0]
            lines.append("readiness monitors complete: " + (", ".join(done) if done else "none")
                         + ("; not yet: " + ", ".join(notyet) if notyet else ""))
            lines.append("  (RDY bit 1 = complete; consistent on 2026-11-05: the cat / O2 diagnostic values were zero while those monitors read 'not yet')")
            if notyet and verdict == "OK":
                verdict = "WATCH"
        if sup:
            lines.append("monitors supported: " + ", ".join(names.get(k, k) for k, v in sup.items() if v == 1))
        if cat:
            k1, k2 = cat.get("STAT_DIAGNOSEWERTE_KAT_BANK1_WERT"), cat.get("STAT_DIAGNOSEWERTE_KAT_BANK2_WERT")
            if k1 is not None or k2 is not None:
                lines.append(f"catalyst monitor values: bank 1 {k1}, bank 2 {k2} (lower = healthier on MS43; compare the banks, a doubled value on one side is that cat)")
                if k1 and k2 and max(k1, k2) > 2.0 * max(min(k1, k2), 1e-6):
                    verdict = max(verdict, "WATCH", key=ORDER.get)
            f1 = (cat.get("STAT_DIAGNOSEWERTE_REGELFREQUENZ_FETT_B1_WERT"), cat.get("STAT_DIAGNOSEWERTE_REGELFREQUENZ_MAGER_B1_WERT"))
            f2 = (cat.get("STAT_DIAGNOSEWERTE_REGELFREQUENZ_FETT_B2_WERT"), cat.get("STAT_DIAGNOSEWERTE_REGELFREQUENZ_MAGER_B2_WERT"))
            lines.append(f"O2 control frequency rich/lean: bank 1 {f1[0]}/{f1[1]}, bank 2 {f2[0]}/{f2[1]} (a bank much slower than the other = lazy pre-cat sensor)")
            s1, s2 = cat.get("STAT_DIAGNOSEWERTE_SEK_BANK1_WERT"), cat.get("STAT_DIAGNOSEWERTE_SEK_BANK2_WERT")
            lo, hi = cat.get("STAT_DIAGNOSEWERTE_SAF_MIN_WERT"), cat.get("STAT_DIAGNOSEWERTE_SAF_MAX_WERT")
            if s1 is not None or s2 is not None:
                lines.append(f"secondary air monitor: bank 1 {s1}, bank 2 {s2}, limits {lo}..{hi}"
                             + ("  (limits not populated until the monitor has run)" if not (lo is not None and hi is not None and hi > lo) else ""))
                if lo is not None and hi is not None and hi > lo and any(sv is not None and not (lo <= sv <= hi) for sv in (s1, s2)):
                    verdict = max(verdict, "WATCH", key=ORDER.get)
                    lines.append("  a bank outside the limits = secondary air pump / valve / hoses on that side")
        # the SYSTEMCHECK_* family: unknown field meanings, print and flag obvious failure words
        for job, rows in (mods.get("DME") or {}).get("status_data", {}).items():
            if rows == "unsupported" or "SYSTEMCHECK" not in job or "LAUFUNRUHE" in job or "THERMOSTAT" in job:
                continue
            merged = {}
            for r in rows:
                merged.update({k: v for k, v in r.items() if k != "JOB_STATUS"})
            vals = [f"{k.replace('STAT_SYSTEMCHECK_', '')}={v}" for k, v in merged.items() if not k.endswith("_EINH")][:6]
            bad = [k for k, v in merged.items() if str(v) == "1" and any(x in k.upper() for x in ("DEFEKT", "FEHLER", "NIO"))]
            if vals:
                lines.append(f"{job.replace('STATUS_SYSTEMCHECK_', 'self-check ')}: " + ", ".join(vals) + ("  <- fault flags" if bad else ""))
            if bad:
                verdict = "FIX"
        out.append(_check("Emissions / readiness / catalyst", verdict, lines))
    else:
        out.append(_check("Emissions / readiness / catalyst", "NO DATA", ["readiness and catalyst jobs not read (scan --live or health with v1.1+)"]))

    # ---- 10. Knock ----------------------------------------------------------------------
    kn = [k for k in _raw_keys(dme, "KLOPF") + _raw_keys(dme, "STAT_KR") if k.endswith("_WERT")]
    if kn:
        out.append(_check("Knock sensing", "OK" if running else "NO DATA",
                          ["raw: " + ", ".join(f"{k.replace('STAT_', '')}={dme[k]}" for k in kn[:6]),
                           "knock sensor voltages should be present and similar on both banks; knock retard near zero at idle"]))
    else:
        out.append(_check("Knock sensing", "NO DATA", ["knock jobs not read"]))

    # ---- 11. Brakes / DSC ----------------------------------------------------------------
    m = mods.get("DSC")
    fv, flines = _fault_verdict(m)
    ws = {k: FD._num(dsc[k]) for k in _raw_keys(dsc, "RAD_GESCHW") if k.endswith("_WERT")}
    if ws:
        vals = [v for v in ws.values() if v is not None]
        flines.append("wheel speeds: " + ", ".join(f"{k.replace('STAT_RAD_GESCHW_', '').replace('_WERT', '')} {v:.1f}" for k, v in ws.items()))
        if vals and max(vals) > 2 and (max(vals) - min(vals)) / max(vals) * 100 > bl.get("wheel_spread_pct", (0, 3))[1]:
            fv = max(fv, "WATCH", key=ORDER.get)
            flines.append("wheel speeds disagree while moving: tyre size, a sensor, or a reluctor ring")
    pr = [k for k in _raw_keys(dsc, "DRUCK") if k.endswith("_WERT")]
    if pr:
        flines.append("pressures: " + ", ".join(f"{k.replace('STAT_', '').replace('_WERT', '')}={RP._fmt_num(dsc[k])}" for k in pr[:4]))
    out.append(_check("Brakes / DSC", fv, flines))

    # ---- 12. Cluster / service ------------------------------------------------------------
    m = mods.get("IKE")
    fv, flines = _fault_verdict(m)
    if m and m["faults"] and all(str(r.get("F_HFK", "0")) == "0" for r in m["faults"]):
        fv, flines = "WATCH", [f"{m['fault_count']} entries, all count 0: stale; clear and watch"]
    odo = [k for k in _raw_keys(ike, "GESAMT") + _raw_keys(ike, "KM") if k.endswith("_WERT")]
    for k in odo[:1]:
        flines.append(f"odometer field {k.replace('STAT_', '')}={ike[k]}")
    sia = [k for k in _raw_keys(ike, "SIA") + _raw_keys(ike, "INSP") + _raw_keys(ike, "OELSERV") if k.endswith("_WERT") or k.endswith("_TEXT")]
    if sia:
        flines.append("service: " + ", ".join(f"{k.replace('STAT_', '')}={ike[k]}" for k in sia[:4]))
    fuel = [k for k in _raw_keys(ike, "TANK") if k.endswith("_WERT")]
    if fuel:
        flines.append("fuel sender: " + ", ".join(f"{k.replace('STAT_', '')}={ike[k]}" for k in fuel[:3]))
    out.append(_check("Instrument cluster / service", fv, flines))

    # ---- 13. Lighting --------------------------------------------------------------------
    m = mods.get("LCM")
    fv, flines = _fault_verdict(m)
    defekt = [k for k in lcm if str(lcm.get(k)) == "1" and "DEFEKT" in k.upper()]
    if lcm:
        flines.append("live lamp monitor: " + (", ".join(k.replace("STAT_", "") for k in defekt) if defekt else "no circuit flagged defective right now"))
        if defekt:
            fv = max(fv, "WATCH", key=ORDER.get)
    out.append(_check("Lighting (LCM)", fv, flines))

    # ---- 14. Body / locks / keys ---------------------------------------------------------
    m = mods.get("GM")
    fv, flines = _fault_verdict(m)
    rk = [k for k in _raw_keys(gm, "FUNK") if not k.startswith("@")]
    if rk:
        flines.append("remote-key receiver: " + ", ".join(f"{k.replace('STAT_', '')}={gm[k]}" for k in rk[:6]))
    out.append(_check("Body module / locks / keys", fv, flines))

    # ---- 15. Climate -----------------------------------------------------------------------
    m = mods.get("IHKA")
    fv, flines = _fault_verdict(m)
    if m and m["faults"] and all(str(r.get("F_ORT_NR")) == "10" for r in m["faults"]):
        fv = "WATCH"
        flines.append("only the AUC sensor (automatic recirculation) - comfort feature")
    out.append(_check("Climate (IHKA)", fv, flines))

    # ---- 16. Immobiliser ---------------------------------------------------------------------
    m = mods.get("EWS")
    fv, flines = _fault_verdict(m)
    out.append(_check("Immobiliser (EWS)", fv, flines))

    # ---- 17. Airbag --------------------------------------------------------------------------
    m = mods.get("MRS")
    fv, flines = _fault_verdict(m)
    if fv == "FIX":
        flines.append("restraint faults: SAFETY")
    out.append(_check("Airbag (MRS)", fv, flines))

    # ---- 18. Engine stored faults ------------------------------------------------------------
    m = mods.get("DME")
    fv, flines = _fault_verdict(m)
    out.append(_check("Engine stored faults", fv, flines))

    return out


def render(checks):
    lines = ["HEALTH BY SYSTEM", ""]
    worst = "NO DATA"
    for c in checks:
        worst = max(worst, c["verdict"], key=ORDER.get) if c["verdict"] != "NO DATA" else worst
        lines.append(f"  {c['verdict']:<8} {c['system']}")
        for l in c["lines"]:
            lines.append(f"           {l}")
    nd = [c["system"] for c in checks if c["verdict"] == "NO DATA"]
    lines.append("")
    lines.append(f"Systems with a measured verdict: {len(checks) - len(nd)} of {len(checks)}"
                 + (f"; not measured: {', '.join(nd)}" if nd else ""))
    lines.append("Verdicts: OK = inside the normal band; WATCH = slightly out or stored-only; FIX = clearly out or present now; "
                 "NO DATA = not measured in this run (engine off, job silent, or fields not mapped yet).")
    return lines, worst
