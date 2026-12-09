"""
findings.py  -  Turns live values, fault patterns and drive logs into
                evidence-backed findings with a confidence level.

A finding is:
    {
      "title":      "Vacuum leak likely",
      "confidence": "high" | "medium" | "low",
      "severity":   "info" | "watch" | "fix" | "safety",
      "evidence":   ["additive trim +0.118 at idle (normal -0.05..0.05)", ...],
      "next":       "Smoke-test the intake; check boots, CCV, DISA O-ring, ICV hoses",
    }

Rules only fire when the values they need are present. If a field name in
the profile's "fields" map does not match what the DME returns, the rule is
silently skipped and the report lists which fields were not found, so the
map can be fixed from the raw JSON.

Everything here is a heuristic. The report prints the evidence next to the
conclusion so a reader can disagree.
"""

import fault_kb as KB


def fault_number_safe(raw):
    try:
        return int(str(raw).strip())
    except (ValueError, TypeError):
        return None


# ---------------------------------------------------------------------------
# Field resolution
# ---------------------------------------------------------------------------
def _num(v):
    try:
        return float(str(v).replace(",", ".").split()[0])
    except (ValueError, IndexError, TypeError):
        return None


def _first_numeric(rows):
    """For a single-value status job: the first numeric *_WERT field, else first numeric field."""
    for r in rows:
        for k, v in r.items():
            if k.endswith("_WERT") and _num(v) is not None:
                return v
    for r in rows:
        for k, v in r.items():
            if k != "JOB_STATUS" and _num(v) is not None:
                return v
    return None


def flatten_status(status_dict, logical_map=None):
    """{job: [rows]} -> {FIELD: value}. Also fills {logical: value} for jobs that
    the profile tagged with a logical name (single-value jobs)."""
    flat = {}
    for rows in status_dict.values():
        for r in rows:
            for k, v in r.items():
                flat.setdefault(k, v)
    for logical, job in (logical_map or {}).items():
        rows = status_dict.get(job)
        if rows and not logical.endswith("_block") and not any(logical.startswith(x) for x in
                ("block", "digital", "lcm_", "gm_", "dsc_", "ike_", "ihka_", "ews_", "wheel_speeds",
                 "brake_pressures", "service_interval")):
            v = _first_numeric(rows)
            if v is not None:
                flat["@" + logical] = v
    return flat


def resolve(fields_map, flat, logical):
    """Find the numeric value for a logical field name. Returns (value, name)."""
    if "@" + logical in flat:
        return _num(flat["@" + logical]), "@" + logical
    for cand in fields_map.get(logical, []):
        if "{n}" in cand:
            continue
        if "*" in cand:
            core = cand.strip("*")
            for k, v in flat.items():
                if k.startswith("@"):
                    continue
                hit = (core in k) if cand.startswith("*") and cand.endswith("*") else \
                      (k.endswith(core) if cand.startswith("*") else k.startswith(core))
                if hit and _num(v) is not None:
                    return _num(v), k
            continue
        if cand in flat:
            return _num(flat[cand]), cand
    return None, None


def resolve_cyl(fields_map, flat, logical, n):
    for cand in fields_map.get(logical, []):
        if "{n}" not in cand:
            continue
        name = cand.replace("{n}", str(n))
        if name.startswith("*") and name.endswith("*"):
            sub = name.strip("*")
            for k, v in flat.items():
                if sub in k and not k.startswith("@") and _num(v) is not None:
                    return _num(v), k
            continue
        if name in flat:
            return _num(flat[name]), name
    return None, None


# ---------------------------------------------------------------------------
# Rules
# ---------------------------------------------------------------------------
def _band(baselines, key):
    return baselines.get(key, (None, None, "", ""))


def rules_engine(profile, dme_flat, dsc_flat, ike_flat, faults_by_module, lcm_flat=None,
                 gm_flat=None, ihka_flat=None):
    """Run every rule. Returns (findings, missing_fields)."""
    lcm_flat = lcm_flat or {}
    gm_flat = gm_flat or {}
    ihka_flat = ihka_flat or {}
    fm = profile["fields"]
    bl = KB.BASELINES.get(profile["key"], {})
    findings, missing = [], set()

    def get(flat, logical):
        v, name = resolve(fm, flat, logical)
        if name is None:
            missing.add(logical)
        return v

    rpm = get(dme_flat, "rpm")
    coolant = get(dme_flat, "coolant")
    icv = get(dme_flat, "icv_duty")
    idle_adapt = get(dme_flat, "idle_adaptation")
    add1 = get(dme_flat, "lambda_add_b1")
    add2 = get(dme_flat, "lambda_add_b2")
    mul1 = get(dme_flat, "lambda_mult_b1")
    mul2 = get(dme_flat, "lambda_mult_b2")
    int1 = get(dme_flat, "lambda_int_b1")
    int2 = get(dme_flat, "lambda_int_b2")
    batt = get(dme_flat, "battery")
    batt_src = "DME"
    if batt is None:
        batt = get(ike_flat, "battery"); batt_src = "cluster"
    if batt is None:
        v, name = resolve(fm, lcm_flat, "battery")
        if name:
            batt, batt_src = v, "LCM"
            missing.discard("battery")
    cat_heat = str(dme_flat.get("STAT_KATHEIZEN_EIN", "0")) == "1"
    ac_on = str(dme_flat.get("STAT_AC_EIN", "0")) == "1"

    warm = coolant is not None and coolant >= 80
    idling = rpm is not None and rpm < 1100

    def band(key):
        lo, hi, unit, _ = _band(bl, key)
        return lo, hi, unit

    def outside(v, key):
        lo, hi, _ = band(key)
        if v is None or lo is None:
            return 0.0
        width = (hi - lo) or 1.0
        if v > hi:
            return (v - hi) / width
        if v < lo:
            return (v - lo) / width
        return 0.0

    # ---- Trims: vacuum leak vs lean under load vs rich -----------------
    adds = [a for a in (add1, add2) if a is not None]
    muls = [m for m in (mul1, mul2) if m is not None]
    ints = [i for i in (int1, int2) if i is not None]
    alo, ahi, aunit = band("lambda_add")
    mlo, mhi, munit = band("lambda_mult")
    if adds and ahi is not None and warm and idling:
        worst_add = max(adds)
        over = outside(worst_add, "lambda_add")
        if over > 0:
            ev = [f"additive trim {'/'.join(f'{a:+.3f}' for a in adds)} {aunit} at warm idle "
                  f"(normal {alo:+.2f}..{ahi:+.2f})"]
            mul_ok = all(outside(m, "lambda_mult") == 0 for m in muls) if muls else None
            if muls:
                ev.append(f"multiplicative trim {'/'.join(f'{m:+.2f}' for m in muls)} {munit} "
                          + ("within normal: the extra fuel is only needed at idle, which is how a leak behaves"
                             if mul_ok else "also outside normal"))
            if icv is not None:
                ilo, ihi, _ = band("icv_duty")
                ev.append(f"ICV duty {icv:.0f} % (normal {ilo:.0f}..{ihi:.0f})")
            if idle_adapt is not None:
                ev.append(f"idle adaptation {idle_adapt:+.1f} % (negative = DME closing the ICV against extra air)")
            findings.append({
                "title": "Unmetered air at idle (vacuum leak) likely",
                "confidence": "high" if (over > 0.5 and mul_ok) else "medium", "severity": "fix",
                "evidence": ev,
                "next": "Smoke-test the intake before touching the ICV: intake boots, CCV and its hoses, "
                        "DISA O-ring, ICV hoses, oil-filler cap and dipstick seals.",
            })
    if muls and mhi is not None and max(muls) > mhi:
        findings.append({
            "title": "Lean under load (multiplicative trim high)",
            "confidence": "medium", "severity": "fix",
            "evidence": [f"multiplicative trim {'/'.join(f'{m:+.2f}' for m in muls)} {munit} (normal {mlo:+.0f}..{mhi:+.0f})"],
            "next": "Points at fuel delivery or air metering rather than a small leak: fuel filter, "
                    "fuel pressure, MAF (try unplugging the MAF and compare), exhaust leak before the O2 sensors.",
        })
    if adds and alo is not None and min(adds) < alo - (ahi - alo):
        findings.append({
            "title": "Rich at idle (DME removing fuel)",
            "confidence": "medium", "severity": "watch",
            "evidence": [f"additive trim {'/'.join(f'{a:+.3f}' for a in adds)} {aunit} (normal {alo:+.2f}..{ahi:+.2f})"],
            "next": "Leaking injector, high fuel pressure (regulator), or a lazy O2 sensor. Compare banks.",
        })
    if ints and (max(ints) > 1.10 or min(ints) < 0.90):
        findings.append({
            "title": "Lambda integrator far from 1.0",
            "confidence": "medium", "severity": "watch",
            "evidence": [f"lambda integrator {'/'.join(f'{i:.3f}' for i in ints)} (normal 0.94..1.06)"],
            "next": "The integrator is the instant correction; a large value with normal long-term trims "
                    "means something changed recently or is swinging. Re-check after a drive.",
        })
    if add1 is not None and add2 is not None and ahi is not None and abs(add1 - add2) > (ahi - alo) / 2:
        findings.append({
            "title": "Bank-to-bank trim imbalance",
            "confidence": "medium", "severity": "watch",
            "evidence": [f"bank 1 additive {add1:+.3f} vs bank 2 {add2:+.3f} {aunit}"],
            "next": "One bank differs: suspect a leak or injector on that bank (cyl 1-3 = bank 1, "
                    "4-6 = bank 2), or an O2 sensor on that bank reading off.",
        })

    # ---- Misfire counters and roughness --------------------------------
    counts, rough = [], []
    for n in range(1, profile.get("cylinders", 6) + 1):
        v, name = resolve_cyl(fm, dme_flat, "misfire_cyl", n)
        if v is not None:
            counts.append((n, v))
        v, name = resolve_cyl(fm, dme_flat, "roughness_cyl", n)
        if v is not None:
            rough.append((n, v))
    if counts:
        firing = [(n, c) for n, c in counts if c > 0]
        if firing:
            worst_cyl, worst_c = max(firing, key=lambda t: t[1])
            findings.append({
                "title": f"Misfires counted on cylinder{'s' if len(firing) > 1 else ''} "
                         + ", ".join(str(n) for n, _ in firing),
                "confidence": "high", "severity": "fix",
                "evidence": ["misfire counters " + ", ".join(f"cyl{n}={int(c)}" for n, c in counts)],
                "next": f"Swap the coil from cylinder {worst_cyl} with a neighbour, clear, drive, re-scan. "
                        "If the misfire moves with the coil, replace the coil; if it stays, plug or "
                        "injector on that cylinder, then compression.",
            })
    else:
        missing.add("misfire_cyl")
    if rough and len(rough) >= 4:
        vals = sorted(c for _, c in rough)
        median = vals[len(vals) // 2]
        rlo, rhi, _ = band("roughness")
        worst_cyl, worst_r = max(rough, key=lambda t: t[1])
        if rhi is not None and worst_r > rhi and worst_r > 3 * max(median, 0.05):
            findings.append({
                "title": f"Cylinder {worst_cyl} running rougher than the others",
                "confidence": "medium", "severity": "watch",
                "evidence": ["rough-running values " + ", ".join(f"cyl{n}={c:.2f}" for n, c in rough)
                             + f" (median {median:.2f}, flag above {rhi})"],
                "next": "Not yet a misfire, but that cylinder contributes less. Usual order: coil swap "
                        "test, plug, injector, then compression.",
            })

    # ---- Idle speed ----------------------------------------------------
    if idling and warm and rpm is not None:
        lo, hi, _ = band("rpm_idle_warm")
        if hi is not None and rpm > hi:
            why = []
            if cat_heat:
                why.append("catalyst-heating mode is active (normal for a minute or two after a start; "
                           "raises idle and retards timing)")
            if ac_on:
                why.append("A/C compressor on")
            if batt is not None and batt < 13.8:
                why.append(f"charging a low battery ({batt:.1f} V): the DME raises idle to help the alternator")
            findings.append({
                "title": f"Idle {rpm:.0f} rpm, above the normal warm band ({lo}..{hi})",
                "confidence": "medium", "severity": "info" if why else "watch",
                "evidence": [f"{rpm:.0f} rpm at {coolant:.0f} C" + (", " + "; ".join(why) if why else "")],
                "next": ("Explained by the conditions listed; re-check once they have passed." if why else
                         "Persistent high idle with no load: throttle body / ICV sticking, or a leak after "
                         "the throttle. Check the live trims and ICV duty alongside."),
            })

    # ---- Charging / battery -------------------------------------------
    if batt is not None:
        if rpm is not None and rpm > 400:
            lo, hi, _ = band("battery_running")
            if lo is not None and batt < lo:
                findings.append({
                    "title": "Charging voltage low with engine running",
                    "confidence": "high" if batt < lo - 0.3 else "medium", "severity": "fix",
                    "evidence": [f"{batt:.2f} V running, read by the {batt_src} (normal {lo}..{hi})"
                                 + ("; LCM reads ~0.6 V below the DME on this car" if batt_src == "LCM" else "")],
                    "next": "Check alternator output at the B+ post, belt tension, and the engine-to-"
                            "body ground strap. If the battery was just deeply discharged, re-check "
                            "after 20 minutes of driving before blaming the alternator.",
                })
        elif rpm is not None:
            lo, hi, _ = band("battery_key_on")
            if lo is not None and batt < lo:
                findings.append({
                    "title": "Battery resting voltage low",
                    "confidence": "medium", "severity": "watch",
                    "evidence": [f"{batt:.2f} V key on / engine off, read by the {batt_src} (normal {lo}..{hi})"],
                    "next": "Load-test the battery. Many unrelated-looking faults across modules "
                            "come from a tired battery.",
                })

    # ---- Charging: what every module sees at once ------------------------
    readings = []
    for label, flat, key in (("DME", dme_flat, "@battery"), ("LCM", lcm_flat, "STAT_U_BATT_WERT"),
                             ("GM", gm_flat, "STAT_U30L1_WERT"), ("IHKA", ihka_flat, "STAT_KLEMME30_WERT"),
                             ("DSC KL15", dsc_flat, "STAT_ZUENDUNG_WERT")):
        v = _num(flat.get(key)) if flat else None
        if v is not None and 8 < v < 16:
            readings.append((label, v))
    if rpm is not None and rpm > 400 and len(readings) >= 2:
        top = max(v for _, v in readings)
        txt = ", ".join(f"{l} {v:.2f} V" for l, v in readings)
        if top >= 13.8:
            findings.append({
                "title": f"Charging system healthy: {top:.1f} V at the best-placed module",
                "confidence": "high", "severity": "info",
                "evidence": [txt],
                "next": "No action. Modules further down the harness read lower; that is wiring drop, not a fault.",
            })
        dsc_v = dict(readings).get("DSC KL15")
        if dsc_v is not None and top - dsc_v > 1.0:
            findings.append({
                "title": "Ignition (terminal 15) feed to the DSC reads well below battery",
                "confidence": "medium", "severity": "watch",
                "evidence": [f"DSC sees {dsc_v:.2f} V on its ignition input vs {top:.2f} V elsewhere"],
                "next": "Measure terminal 15 at the DSC connector with the engine running; more than ~0.5 V "
                        "below battery points at the ignition switch contacts or the fuse/connector on "
                        "that feed. Cluster 'Klemme 15' and GM 'Klemme R' entries would agree.",
            })

    # ---- Anti-theft alarm history (GM info memory) ----------------------
    alarms = [(r.get("F_ORT_TEXT"), r.get("F_HFK")) for r in faults_by_module.get("GM", [])
              if (r.get("F_ORT_TEXT") or "").startswith("DWA-Alarm")]
    if alarms:
        total = sum(int(c) for _, c in alarms if str(c).isdigit())
        top_src = max(alarms, key=lambda t: int(t[1]) if str(t[1]).isdigit() else 0)
        if total >= 10:
            findings.append({
                "title": f"Anti-theft alarm has triggered {total} times (history)",
                "confidence": "high", "severity": "watch",
                "evidence": ["; ".join(f"{t.replace('DWA-Alarm : ', '')} x{c}" for t, c in alarms)],
                "next": f"Most frequent source: {top_src[0].replace('DWA-Alarm : ', '')}. A door-contact source "
                        "that dominates usually means that door's contact switch (inside the lock) is flaky; "
                        "an interior-sensor source usually means the ultrasonic sensor or something left moving "
                        "inside. History only; if you have had false alarms, this is where they came from.",
            })

    # ---- Thermostat (needs coolant at idle, warm engine expected) ------
    if coolant is not None and idling and rpm is not None:
        lo, hi, _ = band("coolant_warm")
        if lo is not None and coolant < lo - 10:
            findings.append({
                "title": "Engine running cooler than expected",
                "confidence": "low", "severity": "watch",
                "evidence": [f"coolant {coolant:.0f} C at idle (warm normal {lo}..{hi})"],
                "next": "Only meaningful if the engine had been running 10+ minutes. If so, the "
                        "thermostat is likely stuck open; a drive log confirms it (slow, low plateau).",
            })

    # ---- LCM: lamps flagged defective right now -------------------------
    defects = [k for k, v in lcm_flat.items() if k.endswith("_DEFEKT") and str(v) == "1"]
    if defects:
        nice = []
        for d in defects:
            n = d.replace("STAT_", "").replace("_DEFEKT", "")
            n = (n.replace("NSL", "rear fog").replace("NSW", "front fog").replace("KZL", "licence plate")
                   .replace("BL_", "brake ").replace("AL_", "low beam ").replace("FL_", "high beam ")
                   .replace("RFS", "reversing").replace("BLK", "indicator").replace("SL_", "side/tail ")
                   .replace("_LINKS", " left").replace("_RECHTS", " right").replace("_VORN", " front")
                   .replace("_HINTEN", " rear").replace("_MITTE", " centre").replace("_", " ").lower())
            nice.append(n)
        rearfog_only = all("rear fog" in n for n in nice)
        findings.append({
            "title": "Lamp circuits the LCM reports as defective right now",
            "confidence": "high", "severity": "info" if rearfog_only else "watch",
            "evidence": ["; ".join(nice)],
            "next": ("Only the rear fog lamps: on a US-market car these are not fitted, so this means "
                     "the LCM is coded for a market that has them. Harmless; fix with NCS Expert when "
                     "coding the other modules." if rearfog_only else
                     "Check those bulbs and, on the E39, the bulb-holder contacts in the tail-light carriers."),
        })

    # ---- Ignition feedback on many cylinders (MS43 pattern) ------------
    dme_faults = faults_by_module.get("DME", [])
    ign = []
    for r in dme_faults:
        t = (r.get("F_ORT_TEXT") or "")
        if t.startswith("Zuendung Zyl"):
            try:
                cyl = int(t.split(".")[-1].strip())
            except ValueError:
                cyl = None
            try:
                cnt = int(r.get("F_HFK") or 0)
            except ValueError:
                cnt = 0
            ign.append((cyl, cnt))
    zsr = any("ZSR" in (r.get("F_ORT_TEXT") or "") for r in dme_faults)
    relay = any("Hauptrelais" in (r.get("F_ORT_TEXT") or "") for r in dme_faults)
    if len(ign) >= 4:
        counts = ", ".join(f"cyl{c}={n}" for c, n in sorted(ign, key=lambda x: (x[0] or 0)))
        ev = [f"ignition-feedback fault on {len(ign)} cylinders ({counts})"]
        if zsr:
            ev.append("plus 'ZSR Fehler (>2 Zyl.)': feedback bad on several cylinders at once")
        if relay:
            ev.append("plus a main-relay switching fault in memory: the relay feeds the coils")
        findings.append({
            "title": "Ignition coils losing supply or ground together (shared-circuit fault)",
            "confidence": "high" if (zsr or relay) else "medium", "severity": "fix",
            "evidence": ev,
            "next": "Six coils rarely fail at once; check what they share. 1) DME main relay in the "
                    "E-box: swap with an identical relay or replace (cheap). 2) Coil ground strap on "
                    "the valve cover: clean and tighten. 3) Coil supply fuse and its contacts. "
                    "Then clear faults, drive, re-scan: if the counts stay at zero the shared circuit "
                    "was it; if one cylinder comes back alone, that coil.",
        })
    elif 1 <= len(ign) <= 3:
        cyls = ", ".join(f"cyl {c} ({n}x)" for c, n in ign)
        findings.append({
            "title": "Ignition coil fault on " + cyls,
            "confidence": "medium", "severity": "fix",
            "evidence": [f"ignition-feedback fault on {len(ign)} cylinder(s): {cyls}"],
            "next": "Swap the suspect coil with a neighbour, clear, drive, re-scan. If the fault moves "
                    "with the coil, replace it; if it stays, check that cylinder's connector and harness.",
        })

    # ---- Driver airbag both stages (clock spring) ----------------------
    mrs = faults_by_module.get("MRS", [])
    stages = [r for r in mrs if "Airbag Fahrer" in (r.get("F_ORT_TEXT") or "")]
    if len(stages) >= 2:
        findings.append({
            "title": "Driver airbag: both igniter stages faulted together (clock spring suspected)",
            "confidence": "medium", "severity": "safety",
            "evidence": [f"{r.get('F_ORT_TEXT')} - {'; '.join(t for t in (r.get('F_ART7_TEXT'), r.get('F_ART2_TEXT')) if t and t.strip('-'))}"
                         for r in stages],
            "next": "Two independent circuits failing in the same window share one link: the clock "
                    "spring (slip ring) behind the steering wheel and its connector. If the airbag "
                    "lamp is on now, that is where to look; if not, note it and watch the next scan. "
                    "Battery off before touching anything airbag-related.",
        })

    # ---- LCM lamp-monitoring history (rear cluster contacts) -----------
    lcm_info = [r for r in faults_by_module.get("LCM", []) if "defekt" in (r.get("F_ORT_TEXT") or "")]
    saturated = [r for r in lcm_info if str(r.get("F_HFK")) == "31"]
    if len(saturated) >= 4:
        names = ", ".join(r["F_ORT_TEXT"].replace(" defekt", "") for r in saturated)
        findings.append({
            "title": "Many rear-lamp failure counters saturated (rear light cluster contacts likely)",
            "confidence": "medium", "severity": "watch",
            "evidence": [f"{len(saturated)} lamp circuits at the 31-count ceiling: {names}"],
            "next": "On the E39 this pattern is usually the bulb-holder contacts in the tail-light "
                    "carriers corroding, not that many bulbs dying. Pull the carriers, clean/tension "
                    "the contacts, check for an aftermarket LED bulb confusing the monitor. History "
                    "only: these are not active faults.",
        })
    oil = [r for r in faults_by_module.get("LCM", []) if "Oeldruck" in (r.get("F_ORT_TEXT") or "")]
    if oil:
        findings.append({
            "title": "Engine oil-pressure warning has been shown",
            "confidence": "medium", "severity": "watch",
            "evidence": [f"check-control history: 'Oeldruck Motor' x{oil[0].get('F_HFK','?')}"],
            "next": "Find out when: at startup for a second (oil pressure switch / cold thick oil / low "
                    "level) is one thing; while driving is another and must not be ignored. Check oil "
                    "level now; the pressure switch on the filter housing is cheap if it is the sender.",
        })

    # ---- Cross-module voltage pattern ----------------------------------
    volt_modules = []
    for mk, rows in faults_by_module.items():
        for r in rows:
            t = (r.get("F_ORT_TEXT", "") + r.get("IS_ORT_TEXT", "") + " " +
                 " ".join(r.get(f"F_ART{n}_TEXT") or "" for n in range(1, 10))).lower()
            if ("spannung" in t or "voltage" in t or "power-on-reset" in t or "hauptrelais" in t
                    or "power up vom gm" in t) \
                    and not (fault_number_safe(r.get("F_ORT_NR")) == 0 and str(r.get("F_HFK")) == "0"):
                volt_modules.append(mk)
                break
    if len(set(volt_modules)) >= 2:
        findings.append({
            "title": "Supply-voltage events in several modules (battery / terminals / grounds)",
            "confidence": "high" if len(set(volt_modules)) >= 3 else "medium", "severity": "fix",
            "evidence": [f"voltage-related entries in: {', '.join(sorted(set(volt_modules)))}"],
            "next": "This pattern is almost always the battery, alternator or a main ground, not "
                    "the individual modules. Fix the supply, clear, and re-scan.",
        })

    return findings, sorted(missing)


# ---------------------------------------------------------------------------
# Drive-log analysis (CSV from `log` mode)
# ---------------------------------------------------------------------------
def analyse_log(profile, rows):
    """rows: list of dicts (one per sample) with raw field names.
    Returns findings based on trends over time."""
    fm = profile["fields"]
    bl = KB.BASELINES.get(profile["key"], {})
    findings = []
    if not rows:
        return findings

    def series(logical):
        out = []
        for r in rows:
            v, name = resolve(fm, r, logical)
            out.append(v)
        return out

    t = [_num(r.get("t_s", 0)) or 0 for r in rows]
    coolant = series("coolant")
    rpm = series("rpm")
    icv = series("icv_duty")

    # Thermostat: time to reach 80 C from a cold start
    cs = [(ti, c) for ti, c in zip(t, coolant) if c is not None]
    if cs and cs[0][1] < 50:
        reached = next((ti for ti, c in cs if c >= 80), None)
        plateau = max(c for _, c in cs)
        if (reached is None or plateau < 82) and cs[-1][0] < 480:
            findings.append({
                "title": "Log too short to judge the thermostat",
                "confidence": "low", "severity": "info",
                "evidence": [f"started {cs[0][1]:.0f} C, reached {plateau:.0f} C in {cs[-1][0]:.0f} s"],
                "next": "A cold engine needs 8-10 min of driving to reach 80 C. Log at least that long.",
            })
        elif reached is None or plateau < 82:
            findings.append({
                "title": "Engine never reached full operating temperature",
                "confidence": "high" if cs[-1][0] > 600 else "medium", "severity": "fix",
                "evidence": [f"started {cs[0][1]:.0f} C, peaked {plateau:.0f} C over {cs[-1][0]:.0f} s"],
                "next": "Thermostat stuck open. Replace (with housing on E39; they crack). "
                        "Running cold costs fuel and wears the engine.",
            })
        elif reached > 900:
            findings.append({
                "title": "Slow warm-up",
                "confidence": "medium", "severity": "watch",
                "evidence": [f"{reached:.0f} s to reach 80 C from {cs[0][1]:.0f} C"],
                "next": "Borderline thermostat, or very cold ambient. Compare with a known-good car "
                        "on a similar day.",
            })

    # Cold idle drop: the engine's own smoothness while the fast idle comes down.
    # Separates "engine runs uneven when cold" (VANOS seals, plugs, cold leak,
    # ignition) from "engine is smooth, the car transmits it" (mounts).
    speed = series("speed")
    if cs and cs[0][1] < 60 and any(r is not None and r > 950 for r in rpm[:60]):
        drop_i = None
        seen_fast = False
        for i, (r, v) in enumerate(zip(rpm, speed)):
            if r is None:
                continue
            if r > 950:
                seen_fast = True
            elif seen_fast and r < 850 and (v is None or v < 2):
                drop_i = i
                break
        if drop_i is not None:
            t_drop = t[drop_i]
            win = [i for i in range(drop_i, len(rows))
                   if t[i] <= t_drop + 60 and (speed[i] is None or speed[i] < 2)
                   and rpm[i] is not None and rpm[i] < 1100]
            warm = [i for i in range(len(rows))
                    if coolant[i] and coolant[i] > 80 and rpm[i] is not None and rpm[i] < 1100
                    and (speed[i] is None or speed[i] < 2)]

            def cyl_max(idx, logical):
                out = {}
                for n in range(1, 7):
                    vals = [resolve_cyl(fm, rows[i], logical, n)[0] for i in idx]
                    vals = [v for v in vals if v is not None]
                    if vals:
                        out[n] = (min(vals), max(vals))
                return out

            # Per-cylinder MEANS over two windows after the drop, not single peaks:
            # a one-sample spike is noise, a cylinder that averages 3x the others is a cylinder.
            def cyl_mean(idx, logical):
                out = {}
                for n in range(1, 7):
                    vals = [resolve_cyl(fm, rows[i], logical, n)[0] for i in idx]
                    vals = [v for v in vals if v is not None]
                    if vals:
                        out[n] = sum(vals) / len(vals)
                return out

            win2 = [i for i in range(drop_i, len(rows))
                    if t_drop + 60 < t[i] <= t_drop + 180 and (speed[i] is None or speed[i] < 2)
                    and rpm[i] is not None and rpm[i] < 1100]
            m1, m2 = cyl_mean(win, "roughness_cyl"), cyl_mean(win2, "roughness_cyl")
            mw = cyl_mean(warm, "roughness_cyl")
            mis_cold = cyl_max(win + win2, "misfire_cyl")
            new_misfires = {n: hi - lo for n, (lo, hi) in mis_cold.items() if hi - lo > 0}
            rough_hi = bl.get("roughness", (0, 0.6))[1]

            def outliers(m):
                # a cylinder is "rough" when it averages 2.5x the quiet half of the engine
                # and sits above 0.45 (warm idle on a healthy M54 reads 0.05-0.35)
                if len(m) < 4:
                    return {}
                low = sorted(m.values())[: len(m) // 2]
                med = low[len(low) // 2]
                return {n: v for n, v in m.items() if v > 0.45 and v > 2.5 * max(med, 0.1)}

            o1, o2 = outliers(m1), outliers(m2)
            rw = [rpm[i] for i in win]
            ev = [f"fast idle ended at {t_drop:.0f} s (coolant {coolant[drop_i] or 0:.0f} C); "
                  f"next 60 s idle {min(rw):.0f}..{max(rw):.0f} rpm"]

            def fmt(m, o):
                if not m:
                    return "no roughness data"
                rest = [v for n, v in m.items() if n not in o]
                s_ = ", ".join(f"cyl{n} {v:.2f}" for n, v in sorted(o.items(), key=lambda kv: -kv[1]))
                return (s_ + (f" (others <= {max(rest):.2f})" if rest and o else "")) if o else \
                       "all cylinders " + ", ".join(f"{v:.2f}" for _, v in sorted(m.items()))
            if m1:
                ev.append(f"mean roughness 0-60 s after the drop: {fmt(m1, o1)}")
            if m2:
                ev.append(f"mean roughness 60-180 s: {fmt(m2, o2)}")
            if mw:
                ev.append(f"warm idle means: {', '.join(f'{v:.2f}' for _, v in sorted(mw.items()))}")
            if new_misfires:
                ev.append("misfire counters rose: " + ", ".join(f"cyl{n}+{d:.0f}" for n, d in new_misfires.items()))

            # Cold leak: the live lambda integrator (closed loop) above 1.06 = DME adding fuel = lean.
            li = [series("lambda_int_b1")[i] for i in win + win2]
            li = [x for x in li if x is not None and x != 1.0]
            if li:
                ev.append(f"bank-1 lambda integrator in closed loop {min(li):.3f}..{max(li):.3f} "
                          "(>1.06 = adding fuel = lean/leak; <1 = pulling fuel)")
            cold_leak = bool(li) and sum(1 for x in li if x > bl.get("lambda_int", (0.94, 1.06))[1]) > len(li) / 2

            all_high = m1 and all(v > rough_hi for v in m1.values())
            cyls = sorted(set(o1) | set(o2) | set(new_misfires))
            if new_misfires or cyls or all_high:
                if cyls and not all_high:
                    nxt = (f"Cylinder-specific: {', '.join('cyl' + str(n) for n in cyls)} run rough while the "
                           "rest are smooth, so the cause is a per-cylinder part, not cam timing or a general "
                           "leak. Pull those plugs and read them (wet/black = rich or weak spark, oil ash = "
                           "stem seals, white = lean/injector seal). Swap the rough cylinder's coil with a "
                           "smooth one, repeat a cold-start log: moves with the coil = coil; stays = plug, "
                           "injector or that cylinder's intake seal.")
                else:
                    nxt = ("All cylinders uneven while cold, smooth warm: VANOS piston seals (classic M54), "
                           "worn plugs across the board, or a cold-only air leak if the integrator line is "
                           "above 1.06. Ignition ground/connectors if those faults are also stored.")
                findings.append({"title": "Engine runs uneven during the cold idle drop",
                                 "confidence": "high" if new_misfires else "medium", "severity": "fix",
                                 "evidence": ev, "next": nxt})
            elif cold_leak:
                findings.append({"title": "Lambda integrator high while cold: cold-only air leak",
                                 "confidence": "medium", "severity": "fix", "evidence": ev,
                                 "next": "Rubber that seals warm but not cold: CCV valve/hoses, intake boots, "
                                         "DISA o-ring. Smoke-test the intake cold."})
            elif m1:
                findings.append({"title": "Engine measured smooth through the cold idle drop",
                                 "confidence": "medium", "severity": "info", "evidence": ev,
                                 "next": "If the car still shakes here, the engine is not the source: the "
                                         "firing pulses are normal and the mounts are letting them into the "
                                         "body. Check engine mounts (collapsed/oily) and the transmission "
                                         "mount. Quick test: switch the AC on when it shakes; if a ~50 rpm "
                                         "rise makes it vanish, it is a resonance through the mounts."})

    # Idle hunting: rpm oscillation while STATIONARY, warm, throttle closed.
    # (Coasting and gear changes put rpm in the idle band while moving; a drive
    # log must not count those, and the first 20 s after a start are the flare.)
    idle_idx = [i for i in range(len(rows))
                if rpm[i] is not None and coolant[i] and coolant[i] > 80 and 500 < rpm[i] < 1100
                and (speed[i] is None or speed[i] < 2) and t[i] > 20]
    idle_rpm = [rpm[i] for i in idle_idx]
    if len(idle_rpm) > 20:
        spread = max(idle_rpm) - min(idle_rpm)
        if spread > 150:
            ev = [f"stationary warm idle rpm ranged {min(idle_rpm):.0f}..{max(idle_rpm):.0f} over {len(idle_rpm)} samples"]
            ic = [icv[i] for i in idle_idx if icv[i] is not None]
            if ic:
                ev.append(f"ICV duty ranged {min(ic):.0f}..{max(ic):.0f}%")
            findings.append({
                "title": "Idle hunting",
                "confidence": "high" if spread > 250 else "medium", "severity": "fix",
                "evidence": ev,
                "next": "Pair with the trim finding from the scan: high trims = leak; normal trims "
                        "with swinging ICV duty = sticky ICV or dirty throttle body.",
            })

    # Per-cylinder roughness ranking: evidence for the owner, not a verdict.
    def cyl_means(idx):
        out = {}
        for n in range(1, 7):
            vals = [resolve_cyl(fm, rows[i], "roughness_cyl", n)[0] for i in idx]
            vals = [v for v in vals if v is not None]
            if len(vals) >= 10:
                out[n] = sum(vals) / len(vals)
        return out
    cruise_idx = [i for i in range(len(rows))
                  if speed[i] is not None and speed[i] > 40 and rpm[i] and 1500 < rpm[i] < 3000]
    mi, mc = cyl_means(idle_idx), cyl_means(cruise_idx)
    if mi or mc:
        ev = []
        for label, m in (("stationary warm idle", mi), ("steady cruise 40+ km/h, 1500-3000 rpm", mc)):
            if m:
                order = sorted(m.items(), key=lambda kv: -kv[1])
                ev.append(f"{label}: " + ", ".join(f"cyl{n} {v:.2f}" for n, v in order))
        mis_all = {}
        for n in range(1, 7):
            vals = [resolve_cyl(fm, rows[i], "misfire_cyl", n)[0] for i in range(len(rows))]
            vals = [v for v in vals if v is not None]
            if vals and max(vals) - min(vals) > 0:
                mis_all[n] = max(vals) - min(vals)
        if mis_all:
            ev.append("misfires counted this log: " + ", ".join(f"cyl{n} +{d:.0f}" for n, d in mis_all.items()))
        findings.append({"title": "Per-cylinder roughness ranking (highest first)",
                         "confidence": "medium", "severity": "info", "evidence": ev,
                         "next": "Compare across logs. The same cylinders at the top every time, cold and "
                                 "warm, is a mechanical or fuel difference on those cylinders; a different "
                                 "order each time is noise. Values under ~0.6 with no misfire counts are "
                                 "within what the DME tolerates."})
    return findings
