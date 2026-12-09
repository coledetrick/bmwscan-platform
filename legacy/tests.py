"""Active tests: BMW's own test routines in the DME and other modules, run on command.

Every test here changes something on the car while it runs. They are listed with their
preconditions and the exact jobs they call, and run only with `--yes`. A test is marked
verified=True only after its job names, arguments and result fields were read from the
car's own description file (`jobinfo`, 2003 530i, MS430DS0 / DSC57 / IKE, 2026-11-05).

Deliberately NOT offered, although the DSC lists them as "tests": TEST_QUERBESCHLEUNIGUNG,
TEST_DREHRATE and TEST_DRUCK. Their own comments say "only after a sensor change; resets
the learned offsets to 0". They are calibration resets, not tests.
"""
import time
import findings as FD

OK = ("OKAY", "OK")


def _ok(r):
    return r is not None and len(r) > 1 and str(r[1].get("JOB_STATUS", "")).upper() in OK or \
           (r is not None and len(r) == 1)


def _status(r, edi):
    """What the ECU or EDIABAS said when a job did not come back OKAY."""
    if r is None:
        return f"EDIABAS: {edi.error()}"
    if len(r) > 1:
        return "ECU: " + str(r[1].get("JOB_STATUS", "?")) + " " + ", ".join(f"{k}={v}" for k, v in r[1].items() if k != "JOB_STATUS")
    return "no result set"


TESTS = [
    {"key": "balance", "name": "Cylinder balance by injector cut-off",
     "module": "DME", "needs": ("running", "stationary"), "verified": True,
     "why": "Blanks one injector at a time at idle and measures the rpm drop. A cylinder that "
            "contributes less drops less: direct test for a weak cylinder (injector, compression, "
            "valve). Run warm; run again cold for a cold-only roughness.",
     "calls": "STEUERN_EV_SELEKTIV_AUSBLENDEN ZYLINDER_AUSWAHL=n (cut), then =0 (restore); "
              "fallback STEUERN_EV_n ('EV n ansteuern'); verified by rpm recovering",
     "settle_s": 3.0, "sample_s": 5.0, "recover_s": 6.0},
    {"key": "vanos-in", "name": "VANOS intake: adjustment-time and leak-tightness tests",
     "module": "DME", "needs": ("running", "stationary", "warm"), "verified": True,
     "why": "BMW's own seal test on the intake VANOS: moves the cam between two targets and times "
            "it, then holds a position and measures how far it drifts. Hardened piston seals drift.",
     "calls": "STEUERN_VANOS_E_VERSTELLZEIT POS1;POS2 (120;80 deg KW) -> STATUS_VERSTELLZEIT_MESS_VANOS_E; "
              "STEUERN_VANOS_E_DICHTHEIT POS;TIME (100;10) -> STATUS_DICHTHEIT_MESS_VANOS_E"},
    {"key": "vanos-ex", "name": "VANOS exhaust: adjustment-time and leak-tightness tests",
     "module": "DME", "needs": ("running", "stationary", "warm"), "verified": False,
     "why": "Same as vanos-in for the exhaust unit.",
     "calls": "STEUERN_VANOS_A_VERSTELLZEIT / STEUERN_VANOS_A_DICHTHEIT",
     "unverified_note": "exhaust-side argument ranges not in the jobinfo dump yet: "
                        "jobinfo MS430DS0 STEUERN_VANOS_A_VERSTELLZEIT STEUERN_VANOS_A_DICHTHEIT "
                        "STATUS_VERSTELLZEIT_MESS_VANOS_A STATUS_DICHTHEIT_MESS_VANOS_A"},
    {"key": "idle", "name": "Set idle speed (mount-resonance test)",
     "module": "DME", "needs": ("running", "stationary"), "verified": True,
     "why": "Raises the idle target on command (512-1792 rpm) and holds it 20 s. If a shake felt in "
            "the seat vanishes at +100 rpm it is a resonance through the mounts, not combustion. "
            "The target stays until the next key-off.",
     "calls": "STEUERN_LL_DREHZAHL_VERSTELLEN DREHZAHL=<rpm>, then back to the baseline idle"},
    {"key": "icv", "name": "Idle control valve override", "module": "DME", "needs": ("stationary",), "verified": True,
     "why": "Drives the ICV to a set duty (5-94 %). Engine off: listen for the buzz. Engine on: rpm must follow.",
     "calls": "STEUERN_LL_STELLER TASTVERHAELTNIS=<duty> for 8 s, then 40"},
    {"key": "disa", "name": "DISA flap actuation", "module": "DME", "needs": ("stationary",), "verified": True,
     "why": "Switches the intake-manifold flap on and off; listen at the manifold for the flap and for rattle.",
     "calls": "STEUERN_DISA DISA_EIN_AUS=255 (on) 3 s, then 0 (off), twice"},
    {"key": "fan", "name": "Electric fan actuation", "module": "DME", "needs": ("stationary",), "verified": True,
     "why": "Runs the e-fan at a set duty; watch it spin, then stop.",
     "calls": "STEUERN_E_LUEFTER TASTVERHAELTNIS=<duty> for 6 s, then 0"},
    {"key": "thermostat", "name": "Map-thermostat heater actuation", "module": "DME", "needs": ("running",), "verified": True,
     "why": "Energises the thermostat heater (circuit of fault 123) at a set duty for 60 s; a working "
            "heater pulls the coolant temperature down a few degrees. Current draw can be metered at the plug.",
     "calls": "STEUERN_KF_THERMOSTAT TASTVERHAELTNIS=<duty, default 80> for 60 s, then 0"},
    {"key": "purge", "name": "Purge valve (TEV) actuation", "module": "DME", "needs": ("running", "stationary"), "verified": True,
     "why": "Opens the tank-vent purge valve at a set duty; the valve should click and idle/trims react.",
     "calls": "STEUERN_TEV TASTVERHAELTNIS=<duty> for 6 s, then 0"},
    {"key": "fuelpump", "name": "Fuel pump run", "module": "DME", "needs": ("stationary",), "verified": True,
     "why": "Runs the pump relay with the engine off; listen at the tank, read a gauge if fitted.",
     "calls": "STEUERN_EKP PUMPE_EIN_AUS=255 for 5 s, then 0"},
    {"key": "tankleak", "name": "Tank-leak (DMTL) test", "module": "DME", "needs": ("stationary",), "verified": True,
     "why": "Starts the DME's evaporative-system leak diagnosis (the readiness monitor). Needs a "
            "quarter-to-three-quarter tank, engine off, car cold and still. Takes minutes; results "
            "are read 90 s later and again at the next scan.",
     "calls": "TEST_SYSTEMCHECK_DMTL -> TEST_SYSTEMCHECK_DMTL_STATUS; then STATUS_SYSTEMCHECK_DMTL, "
              "STATUS_GROBLECKMESSUNG_DMTL, STATUS_FEINLECKMESSUNG_DMTL"},
    {"key": "dsc-wheels", "name": "DSC wheel-sensor test (car on a lift, wheels turned by hand)",
     "module": "DSC", "needs": ("stationary",), "verified": True,
     "why": "Records min/max speed per wheel over a set time while each wheel is spun by hand: "
            "finds a sensor or tone ring that drops out. Useless with the wheels on the ground.",
     "calls": "TEST_FUEHLER_ALLE A_ZEIT=20 -> VR/VL/HR/HL_MIN/_MAX"},
    {"key": "dsc-steering-cal", "name": "DSC steering-angle sensor calibration",
     "module": "DSC", "needs": ("stationary",), "verified": False,
     "why": "Writes a new zero reference for the steering-angle sensor (the fix for fault 104 if it "
            "keeps returning). Wheels dead straight on level ground.",
     "calls": "TEST_LENKWINKEL LFD_NR=<sequence number>",
     "unverified_note": "this writes to the sensor and the DSC; the LFD_NR meaning is not documented in the "
                        "description file. Do it in INPA/ISTA with the wheels straight, or ask before unlocking"},
    {"key": "cluster", "name": "Instrument cluster self-test (gauge sweep)", "module": "IKE", "needs": (), "verified": True,
     "why": "Sweeps the gauges and lights every warning lamp: a check of the gauge drivers (fault 63 history).",
     "calls": "STEUERN_SELBSTTEST"},
    {"key": "adapt-rough", "name": "Reset the misfire/roughness adaptation", "module": "DME", "needs": ("stationary",), "verified": True,
     "why": "Clears the DME's learned per-cylinder roughness baseline. Do this once after an ignition "
            "or injector repair so the misfire counters start from a clean reference, then drive.",
     "calls": "ADAPT_LAUFUNRUHE_LOESCHEN"},
]


def plan_text(tests=TESTS):
    lines = ["ACTIVE TESTS (plan)", ""]
    for t in tests:
        tag = "READY" if t["verified"] else "LOCKED"
        lines.append(f"  [{tag:<6}] {t['key']:<17} {t['name']}  (module {t['module']}; needs: {', '.join(t['needs']) or 'nothing'})")
        lines.append(f"            {t['why']}")
        lines.append(f"            calls: {t['calls']}")
        if not t["verified"]:
            lines.append(f"            locked: {t['unverified_note']}")
    lines += ["", "Run with: health --tests <key>[,<key>] --yes   (e.g. --tests balance --yes). "
                  "Options: --rpm (idle), --duty (icv/fan/thermostat/purge).",
              "Not offered: DSC TEST_QUERBESCHLEUNIGUNG / TEST_DREHRATE / TEST_DRUCK (they reset sensor calibrations)."]
    return lines


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def _rpm(edi, sgbd):
    r = edi.job(sgbd, "STATUS_MOTORDREHZAHL", "")
    if r and len(r) > 1:
        return FD._num(r[1].get("STAT_MOTORDREHZAHL_WERT"))
    return None


def _coolant(edi, sgbd):
    r = edi.job(sgbd, "STATUS_MOTORTEMPERATUR", "")
    if r and len(r) > 1:
        return FD._num(r[1].get("STAT_MOTORTEMPERATUR_WERT"))
    return None


def _speed(edi, sgbd):
    r = edi.job(sgbd, "STATUS_GESCHWINDIGKEIT", "")
    if r and len(r) > 1:
        return FD._num(FD._first_numeric(r[1:]))
    return None


FIRING_ORDER = [1, 5, 3, 6, 2, 4]        # M54: STEUERN_EV_SELEKTIV_AUSBLENDEN n = n-th cylinder in firing order
                                          # (confirmed 2026-11-05: blanking "2" raised cyl 5's roughness, "4" -> cyl 6, "5" -> cyl 2, "6" -> cyl 4)


def _sample(edi, sgbd, seconds, with_icv=False):
    """Mean rpm, per-cylinder mean roughness, min rpm, and (optionally) mean ICV duty / idle integrator."""
    t0 = time.time()
    rpms, icvs, ints, rough = [], [], [], {n: [] for n in range(1, 7)}
    while time.time() - t0 < seconds:
        v = _rpm(edi, sgbd)
        if v is not None:
            rpms.append(v)
        r = edi.job(sgbd, "STATUS_SYSTEMCHECK_LAUFUNRUHE", "")
        if r and len(r) > 1:
            for n in range(1, 7):
                x = FD._num(r[1].get(f"STAT_SYSTEMCHECK_LAUFUNRUHE_ZYL{n}_WERT"))
                if x is not None:
                    rough[n].append(x)
        if with_icv:
            r = edi.job(sgbd, "STATUS_LL_STELLER_TV", "")
            if r and len(r) > 1 and FD._num(r[1].get("STAT_LL_STELLER_TV_WERT")) is not None:
                icvs.append(FD._num(r[1].get("STAT_LL_STELLER_TV_WERT")))
            r = edi.job(sgbd, "STATUS_LL_INTEGRATOR", "")
            if r and len(r) > 1 and FD._num(r[1].get("STAT_LL_INTEGRATOR_WERT")) is not None:
                ints.append(FD._num(r[1].get("STAT_LL_INTEGRATOR_WERT")))
        time.sleep(0.2)
    mean = lambda xs: sum(xs) / len(xs) if xs else None
    return {"rpm": mean(rpms), "rpm_min": (min(rpms) if rpms else None),
            "rough": {n: mean(xs) for n, xs in rough.items()}, "icv": mean(icvs), "ll_int": mean(ints)}


def _rows(r):
    return [{k: v for k, v in row.items() if k != "JOB_STATUS"} for row in r[1:]] if r and len(r) > 1 else []


def _wait_recover(edi, sgbd, base, seconds=6.0):
    t0 = time.time()
    while time.time() - t0 < seconds:
        v = _rpm(edi, sgbd)
        if v is not None and base is not None and abs(v - base) < 40:
            return True
        time.sleep(0.3)
    return False


# ---------------------------------------------------------------------------
# runners
# ---------------------------------------------------------------------------
def run_balance(edi, sgbd, t, log, params):
    """Cylinder balance. The MS43 idle controller holds rpm when a cylinder is blanked, so the
    mean rpm barely moves; what moves is (a) the blanked cylinder's own roughness value (how much
    the engine misses it = its contribution), (b) the ICV duty / idle integrator the controller
    adds to hold the idle, (c) the momentary rpm dip. A weak cylinder shows a smaller (a) and (b)."""
    base = _sample(edi, sgbd, t["sample_s"], with_icv=True)
    if base["rpm"] is None:
        log("no rpm reading; aborted")
        return {}
    log(f"baseline {base['rpm']:.0f} rpm, ICV {base['icv'] if base['icv'] is None else round(base['icv'], 1)} %, "
        "roughness " + ", ".join(f"c{n} {v:.2f}" for n, v in base["rough"].items() if v is not None))
    results, stuck = {}, False
    try:
        for pos, cyl in enumerate(FIRING_ORDER, start=1):
            r = edi.job(sgbd, "STEUERN_EV_SELEKTIV_AUSBLENDEN", str(pos))
            if not _ok(r):
                log(f"cyl{cyl}: cut-off refused ({_status(r, edi)})")
                continue
            time.sleep(t["settle_s"])
            cut = _sample(edi, sgbd, t["sample_s"], with_icv=True)
            edi.job(sgbd, "STEUERN_EV_SELEKTIV_AUSBLENDEN", "0")
            if not _wait_recover(edi, sgbd, base["rpm"], 4.0):
                edi.job(sgbd, f"STEUERN_EV_{cyl}", "")
                if not _wait_recover(edi, sgbd, base["rpm"], 4.0):
                    stuck = True
                    log(f"cyl{cyl}: rpm did not recover after restore; stopping. Switch the ignition off and on to end the test mode.")
            own = cut["rough"].get(cyl)
            icv_rise = (cut["icv"] - base["icv"]) if (cut["icv"] is not None and base["icv"] is not None) else None
            int_rise = (cut["ll_int"] - base["ll_int"]) if (cut["ll_int"] is not None and base["ll_int"] is not None) else None
            dip = (base["rpm"] - cut["rpm_min"]) if cut["rpm_min"] is not None else None
            results[cyl] = {"arg": pos, "own_roughness": own, "icv_rise": icv_rise, "int_rise": int_rise,
                            "rpm_dip": dip, "rpm_mean": cut["rpm"],
                            "rough": {k: v for k, v in cut["rough"].items() if v is not None}}
            log(f"cyl{cyl} blanked (arg {pos}): own roughness {own if own is None else round(own, 2)}, "
                f"ICV {'+' if icv_rise is not None and icv_rise >= 0 else ''}{icv_rise if icv_rise is None else round(icv_rise, 1)} %, "
                f"rpm dip {dip if dip is None else round(dip)}")
            if stuck:
                break
            time.sleep(t["recover_s"])
    finally:
        edi.job(sgbd, "STEUERN_EV_SELEKTIV_AUSBLENDEN", "0")

    contrib = {c: v["own_roughness"] for c, v in results.items() if v["own_roughness"] is not None}
    verdict = ""
    if len(contrib) >= 4:
        order = sorted(contrib.items(), key=lambda kv: kv[1])
        med = sorted(contrib.values())[len(contrib) // 2]
        if med < 1.0:
            verdict = ("blanking produced no roughness response: the cut-off did not take effect "
                       "(DME refused it silently or conditions not met). Nothing to rank.")
        else:
            log("contribution ranking, smallest first (= weakest): " + ", ".join(f"cyl{c} {v:.2f}" for c, v in order))
            weak = [c for c, v in contrib.items() if v < 0.6 * med]
            strong = [c for c, v in contrib.items() if v > 1.4 * med]
            if weak:
                verdict = f"weak cylinder(s): {', '.join('cyl' + str(c) for c in weak)} (contribution under 60 % of the median {med:.2f})"
            else:
                verdict = f"balanced: every cylinder within 40 % of the median contribution ({med:.2f})"
            if strong:
                verdict += f"; strongest: {', '.join('cyl' + str(c) for c in strong)}"
            icvs = {c: v["icv_rise"] for c, v in results.items() if v["icv_rise"] is not None}
            if icvs:
                verdict += "; ICV the controller added to hold idle: " + ", ".join(f"cyl{c} {v:+.1f} %" for c, v in sorted(icvs.items()))
        log(verdict)
    return {"baseline": base, "per_cylinder": results, "verdict": verdict, "restore_ok": not stuck,
            "note": "arg n = n-th cylinder in firing order 1-5-3-6-2-4; own_roughness = the blanked cylinder's roughness while blanked (its contribution)"}


def run_vanos_in(edi, sgbd, t, log, params):
    out = {}
    c = _coolant(edi, sgbd)
    if c is not None and c < 75:
        log(f"coolant {c:.0f} C: the VANOS tests want a warm engine (oil viscosity); skipped")
        return {"skipped": "cold"}
    log("adjustment-time test: 120 -> 80 deg KW")
    r = edi.job(sgbd, "STEUERN_VANOS_E_VERSTELLZEIT", "120;80")
    log("  started" if _ok(r) else f"  refused: {_status(r, edi)}")
    time.sleep(6)
    res = _rows(edi.job(sgbd, "STATUS_VERSTELLZEIT_MESS_VANOS_E", ""))
    out["adjust"] = res
    for row in res:
        log("  " + ", ".join(f"{k.replace('STAT_VERSTELLZEIT_MESS_VANOS_E_', '')}={v}" for k, v in row.items()))
    log("leak-tightness test: hold 100 deg KW for 10 s")
    r = edi.job(sgbd, "STEUERN_VANOS_E_DICHTHEIT", "100;10")
    log("  started" if _ok(r) else f"  refused: {_status(r, edi)}")
    time.sleep(14)
    res = _rows(edi.job(sgbd, "STATUS_DICHTHEIT_MESS_VANOS_E", ""))
    out["leak"] = res
    for row in res:
        log("  " + ", ".join(f"{k.replace('STAT_DICHTHEIT_MESS_VANOS_E_', '')}={v}" for k, v in row.items()))
    log("  FR/SP = time to move toward advance / retard; DELTA = drift while held. The _STAT/_TEXT fields are the DME's own verdict.")
    return out


def run_idle(edi, sgbd, t, log, params):
    base = _rpm(edi, sgbd)
    if base is None:
        log("no rpm reading; aborted before changing anything")
        return {}
    target = params.get("rpm") or "900"
    back = str(int(round(base / 32.0) * 32))
    log(f"baseline {base:.0f} rpm; setting idle target {target} rpm for 20 s")
    r = edi.job(sgbd, "STEUERN_LL_DREHZAHL_VERSTELLEN", str(target))
    if not _ok(r):
        log(f"refused: {_status(r, edi)}")
        return {}
    try:
        smp = _sample(edi, sgbd, 20)
    finally:                              # Ctrl+C or an error mid-hold must not leave the raised target
        edi.job(sgbd, "STEUERN_LL_DREHZAHL_VERSTELLEN", back)
        log(f"target set back to {back} rpm (fully normal again at the next key-off)")
    rpm_hi, rough_hi = smp["rpm"], smp["rough"]
    log(("no rpm samples while held" if rpm_hi is None else f"held {rpm_hi:.0f} rpm") + "; roughness "
        + ", ".join(f"c{n} {v:.2f}" for n, v in rough_hi.items() if v is not None))
    return {"baseline": base, "held": rpm_hi, "rough_held": rough_hi}


# What to send if an actuation is interrupted before its own last step (the "off" command).
RESTORE = {"icv": ("STEUERN_LL_STELLER", "40"), "disa": ("STEUERN_DISA", "0"),
           "fan": ("STEUERN_E_LUEFTER", "0"), "thermostat": ("STEUERN_KF_THERMOSTAT", "0"),
           "purge": ("STEUERN_TEV", "0"), "fuelpump": ("STEUERN_EKP", "0")}


def run_actuation(edi, sgbd, t, log, params):
    """Generic on/off or duty actuation with a hold and a restore."""
    defaults = {"icv": "50", "fan": "60", "thermostat": "80", "purge": "30"}
    duty = params.get("duty") or defaults.get(t["key"], "50")
    spec = {
        "icv": [("STEUERN_LL_STELLER", duty, 8), ("STEUERN_LL_STELLER", "40", 0)],
        "disa": [("STEUERN_DISA", "255", 3), ("STEUERN_DISA", "0", 3), ("STEUERN_DISA", "255", 3), ("STEUERN_DISA", "0", 0)],
        "fan": [("STEUERN_E_LUEFTER", duty, 6), ("STEUERN_E_LUEFTER", "0", 0)],
        "thermostat": [("STEUERN_KF_THERMOSTAT", duty, 60), ("STEUERN_KF_THERMOSTAT", "0", 0)],
        "purge": [("STEUERN_TEV", duty, 6), ("STEUERN_TEV", "0", 0)],
        "fuelpump": [("STEUERN_EKP", "255", 5), ("STEUERN_EKP", "0", 0)],
        "cluster": [("STEUERN_SELBSTTEST", "", 0)],
        "adapt-rough": [("ADAPT_LAUFUNRUHE_LOESCHEN", "", 0)],
    }[t["key"]]
    out = []
    if t["key"] == "thermostat":
        c0 = _coolant(edi, sgbd)
        log(f"coolant before {c0}")
    done = False
    try:
        for job, arg, hold in spec:
            r = edi.job(sgbd, job, arg)
            ok = _ok(r)
            out.append({"job": job, "arg": arg, "ok": ok, "error": None if ok else edi.error()})
            log(f"{job} '{arg}': {'ok' if ok else _status(r, edi)}" + (f"; holding {hold} s" if hold else ""))
            if hold:
                time.sleep(hold)
        done = True
    finally:                              # Ctrl+C or an error mid-hold: still switch the actuator off
        if not done and t["key"] in RESTORE:
            job, arg = RESTORE[t["key"]]
            r = edi.job(sgbd, job, arg)
            log(f"interrupted: sent {job} '{arg}' to restore ({'ok' if _ok(r) else _status(r, edi)})")
    if t["key"] == "thermostat":
        c1 = _coolant(edi, sgbd)
        log(f"coolant after {c1}" + ("  (should have dropped a few degrees if the heater works)" if c0 is not None else ""))
        return {"calls": out, "coolant_before": c0, "coolant_after": c1}
    return {"calls": out}


def run_tankleak(edi, sgbd, t, log, params):
    r = edi.job(sgbd, "TEST_SYSTEMCHECK_DMTL", "")
    st = r[1].get("TEST_SYSTEMCHECK_DMTL_STATUS") if r and len(r) > 1 else None
    log(f"started: status {st}" if _ok(r) else f"refused: {_status(r, edi)}")
    log("waiting 90 s; the full diagnosis can take several minutes, so the next scan's self-check block is the real result")
    time.sleep(90)
    out = {"start_status": st}
    for job in ("STATUS_SYSTEMCHECK_DMTL", "STATUS_GROBLECKMESSUNG_DMTL", "STATUS_FEINLECKMESSUNG_DMTL"):
        rows = _rows(edi.job(sgbd, job, ""))
        out[job] = rows
        for row in rows:
            log(f"{job}: " + ", ".join(f"{k.replace('STAT_', '')}={v}" for k, v in row.items()))
    return out


def run_dsc_wheels(edi, sgbd, t, log, params):
    log("spin each wheel by hand for the next 20 s (car on a lift)")
    r = edi.job(sgbd, "TEST_FUEHLER_ALLE", "20")
    rows = _rows(r)
    for row in rows:
        log(", ".join(f"{k}={v}" for k, v in row.items() if not k.startswith("_")))
    return {"rows": rows}


RUNNERS = {"balance": run_balance, "vanos-in": run_vanos_in, "idle": run_idle, "tankleak": run_tankleak,
           "dsc-wheels": run_dsc_wheels}


def run_tests(edi, sgbd_by_module, keys, yes, params, log):
    """Run the selected verified tests. Returns {key: result}."""
    results = {}
    for t in TESTS:
        if keys and t["key"] not in keys:
            continue
        if not keys:
            continue                      # no keys = plan only; tests are chosen explicitly
        sgbd = sgbd_by_module.get(t["module"])
        if not sgbd:
            log(f"{t['key']}: module {t['module']} did not answer; skipped")
            continue
        if not t["verified"]:
            log(f"{t['key']}: locked ({t['unverified_note']})")
            continue
        if not yes:
            log(f"{t['key']}: would run now; add --yes")
            continue
        rpm = _rpm(edi, sgbd) if t["module"] == "DME" else None
        if "running" in t["needs"] and t["module"] == "DME" and (rpm is None or rpm < 400):
            log(f"{t['key']}: engine must be running; skipped")
            continue
        if t["key"] == "fuelpump" and rpm and rpm > 400:
            log("fuelpump: engine is running (the pump is already on); skipped")
            continue
        if t["module"] == "DME" and "stationary" in t["needs"]:
            spd = _speed(edi, sgbd)
            if spd is None:
                log(f"{t['key']}: road speed could not be read, so 'stationary' is unconfirmed; skipped")
                continue
            if spd >= 2:
                log(f"{t['key']}: car is moving ({spd:.0f} km/h); this test runs parked only; skipped")
                continue
        if t["module"] == "DME" and "warm" in t["needs"]:
            c = _coolant(edi, sgbd)
            if c is None or c < 75:
                log(f"{t['key']}: needs a warm engine (coolant {'not read' if c is None else f'{c:.0f} C'}, want 75+); skipped")
                continue
        log(f"=== {t['name']}")
        runner = RUNNERS.get(t["key"], run_actuation)
        try:
            results[t["key"]] = runner(edi, sgbd, t, log, params)
        except KeyboardInterrupt:       # the runner's own finally has already sent the restore
            log(f"{t['key']}: stopped by Ctrl+C; restore command sent, remaining tests not run")
            break
        except Exception as e:          # never leave a test half-done silently
            log(f"{t['key']}: error {e}")
            if t["key"] == "balance":
                edi.job(sgbd, "STEUERN_EV_SELEKTIV_AUSBLENDEN", "0")
    return results
