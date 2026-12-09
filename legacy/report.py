"""
report.py  -  Formats scan results into the human-readable report, the
              scan-to-scan diff, and reads the repair log.
"""

import csv
import os
import datetime
import fault_kb as KB


def hr(ch="-", n=78):
    return ch * n


def fault_number(raw):
    if raw is None:
        return None
    s = str(raw).strip()
    for base in (10, 16):
        try:
            return int(s, base)
        except ValueError:
            pass
    return None


def worst(a, b):
    o = KB.SEVERITY_ORDER
    if a is None:
        return b
    if b is None:
        return a
    return a if o.get(a, -1) >= o.get(b, -1) else b



# ---------------------------------------------------------------------------
# English glosses for the German text BMW modules return. The German is
# always shown; the gloss is added in brackets so forum searches still work.
# ---------------------------------------------------------------------------
GLOSS = [
    ("Fehler momentan vorhanden", "currently present"),
    ("Fehler momentan nicht vorhanden", "not present right now"),
    ("sporadischer Fehler", "sporadic"),
    ("statischer Fehler", "static / persistent"),
    ("Fehler ist abgasrelevant", "emissions-relevant: can light the check-engine lamp"),
    ("Fehler ist nicht abgasrelevant", "not emissions-relevant"),
    ("Fehler entprellt", "debounced: confirmed, not a one-sample glitch"),
    ("KS Signalleitung -->UBatt", "signal line shorted to battery voltage"),
    ("KS--> Masse o. Unterbr.", "short to ground or open circuit"),
    ("KS --> Masse", "short to ground"),
    ("Unterbrechung", "open circuit"),
    ("Hauptrelais schaltet nicht / verzoegert", "main relay does not switch / switches late"),
    ("Toggle-Bit-Periode falsch", "heartbeat bit timing wrong"),
    ("ZSR Fehler (>2 Zyl.)", "ignition-feedback fault on more than 2 cylinders"),
    ("aufgetreten vor (rel. BZ)", "occurred this many engine-hours ago"),
    ("Schaltverzoegerung Hauptrelais", "main relay switching delay"),
    ("Thermostatheizung", "map-thermostat heater"),
    ("Zuendung Zyl.", "ignition, cylinder"),
    ("Leerlaufsteller", "idle actuator (ICV)"),
    ("Lambdaadaption", "fuel-trim adaptation"),
    ("Verbrennungsaussetzer", "misfire"),
    ("Nockenwellensensor", "camshaft sensor"),
    ("Kuehlmitteltemperatur", "coolant temperature"),
    ("Sitzbelegung", "seat-occupancy mat"),
    ("Vorladepumpe", "pre-charge pump"),
    ("Raddrehzahl", "wheel speed"),
    ("Fehler nicht vorhanden", "not present now"),
    ("Fehler nicht sporadisch", "not sporadic: was continuous while it lasted"),
    ("Fehler sporadisch", "sporadic"),
    ("Widerstand zu gross", "resistance too high"),
    ("Unterspannung", "undervoltage"),
    ("Kurzschluss gegen U-Batt", "short to battery voltage"),
    ("Leitungsunterbrechung", "open circuit"),
    ("ungueltiger Arbeitsbereich", "value outside valid range"),
    ("Fehler Lenkwinkel Steuergeraet", "steering-angle sensor"),
    ("Zuendkreis ZK0 / Airbag Fahrer Stufe 1", "driver airbag squib, stage 1"),
    ("Zuendkreis ZK12 / Airbag Fahrer Stufe 2", "driver airbag squib, stage 2"),
    ("Versorgungsspannung", "supply voltage"),
    ("IKE-EEPROM-Fehler", "cluster EEPROM / coding"),
    ("Klemme 15", "terminal 15 (ignition-on feed)"),
    ("Messwerktreiber", "gauge driver"),
    ("Tank-Hebelgeber", "fuel level sender"),
    ("unbekannter Fehlerort", "fault location unknown to this description file"),
    ("unbekannter Info-Ort", "info location unknown to this description file"),
    ("Dimmer-Potentiometer offen", "dash dimmer potentiometer open circuit"),
    ("Interner Fehler im Grundmodul", "body module internal fault"),
    ("AUC Sensor", "air-quality sensor for automatic recirculation"),
    ("Power-On-Reset", "module lost power and restarted"),
    ("WC-Toleranz erhoeht bei Schluessel Nummer", "rolling-code window widened for key no."),
    ("ungueltig wegen fehlerhafter Identifikation", "rejected: identification failed"),
    ("Abblendlicht", "low beam"), ("Bremslicht", "brake light"), ("Blinker", "indicator"),
    ("Nebelscheinwerfer", "front fog light"), ("Nebelschlusslicht", "rear fog light"),
    ("Rueckfahrscheinwerfer", "reversing light"), ("Kennzeichenlicht", "licence-plate light"),
    ("Waschwasserstand", "washer fluid level"), ("Kuehlwasser pruefen", "check coolant"),
    ("Oelstand Motor", "engine oil level"), ("Oeldruck Motor", "ENGINE OIL PRESSURE warning"),
    ("Motornotprogramm", "engine failsafe mode"), ("Bremsfluessigkeit pruefen", "check brake fluid"),
    ("Bremsbelaege", "brake pads"), ("Regen/Licht - Sensor", "rain/light sensor"),
    ("Spiegel BT, Potentiometer Vertikal", "passenger mirror vertical position pot"),
    ("ZV-Antrieb FT unterbrochen", "driver door lock actuator open circuit"),
    ("ZV-Antrieb BT oder Leitung STZVBT", "passenger door lock actuator or its control line"),
    ("ZV-Antrieb FT oder Leitung STZVFT", "driver door lock actuator or its control line"),
    ("FS Sitzhoehe", "driver seat height"), ("FS Kopfstuetze", "driver headrest"),
    ("FS Laengsverstellung", "driver seat fore-aft"), ("FS Sitzlehne", "driver seat backrest"),
    ("FS Sitztiefe", "driver seat cushion depth"), ("LS Neigung", "steering column tilt"),
    ("Blockierung oben", "blocked at upper stop"), ("Blockierung unten", "blocked at lower stop"),
    ("Blockierung vorne", "blocked at front stop"), ("Uebertragungsfehler", "transmission error"),
    ("Kurzschluss", "short circuit"),
    ("Spiegelmotor FT", "driver mirror motor"),
    ("Leitung Klemme R", "terminal R (accessory) feed"),
    ("Power Up vom GM III", "body module restarted (power loss)"),
    ("Power Up vom PM FT", "driver door module restarted"),
    ("DWA-Alarm", "anti-theft alarm triggered by"),
    ("Innenraumschutz", "interior sensor"), ("Tuerkontakt FTH", "rear-left door contact"),
    ("Tuerkontakt BTH", "rear-right door contact"), ("Tuerkontakt FT", "driver door contact"),
    ("Tuerkontakt BT", "passenger door contact"), ("Neigungsgeber", "tilt sensor"),
    ("Motorhaubenkontakt", "hood contact"), ("Heckklappenkontakt", "trunk contact"),
    ("Panik-Mode", "panic button"), ("Fensterheber-Motor BTH", "rear-right window motor"),
    ("ASC passiv", "ASC off"), ("ABS-Regelung passiv", "ABS not regulating"),
    ("BLS betaetigt", "brake light switch pressed"),
]

ENV_NAMES = {
    "N_32": "rpm", "TCO": "coolant", "VB": "DME supply volts", "V_IGK": "ignition volts",
    "MAF": "air mass", "VS": "speed", "TANS": "intake air temp", "Fahrzeuggeschwindigkeit": "speed",
}


def glossed(text):
    if not text or not text.strip("-"):
        return text
    for de, en in GLOSS:
        if de.lower() in text.lower():
            return f"{text} [{en}]"
    return text


def _fmt_num(v):
    try:
        f = float(str(v).replace(",", "."))
    except ValueError:
        return str(v)
    if f == int(f) and abs(f) < 1e6:
        return str(int(f))
    return f"{f:.3g}" if abs(f) < 1 else f"{f:.4g}"


def environment(row):
    """MS43-style inline environment: F_UWn_TEXT / _WERT / _EINH -> readable list."""
    out, hours_ago = [], None
    clock = {}
    for n in range(1, 10):
        t, w, e = row.get(f"F_UW{n}_TEXT"), row.get(f"F_UW{n}_WERT"), row.get(f"F_UW{n}_EINH", "")
        if not t or w is None:
            continue
        if "aufgetreten vor" in t:
            hours_ago = _fmt_num(w)
            continue
        if t in ("Beginnfehleruhr", "Endefehleruhr"):
            clock[t] = w
            continue
        label = ENV_NAMES.get(t, t)
        out.append(f"{label}={_fmt_num(w)}{(' ' + e) if e and e != '-' else ''}")
    if "Beginnfehleruhr" in clock and "Endefehleruhr" in clock:
        try:
            dur = float(clock["Endefehleruhr"]) - float(clock["Beginnfehleruhr"])
            out.append(f"lasted {dur/60:.0f} min (module clock {float(clock['Beginnfehleruhr'])/3600:.0f} h)")
        except ValueError:
            pass
    # older-style modules: F_UW_KM, F_UW_ZEIT etc. come as plain fields
    for k, v in row.items():
        if k.startswith("F_UW_") and k not in ("F_UW_ANZ", "F_UW_SATZ") and v:
            out.append(f"{k[5:].lower()}={v}")
    return out, hours_ago


def fault_types(row):
    """F_ART1..8_TEXT -> list of glossed descriptors, skipping '---'."""
    out = []
    for n in range(1, 10):
        t = row.get(f"F_ART{n}_TEXT")
        if t and t.strip("-"):
            out.append(glossed(t))
    return out


def is_empty_slot(row):
    """Some description files print unused fault slots as location 0 / count 0."""
    return fault_number(row.get("F_ORT_NR")) == 0 and str(row.get("F_HFK", "0")) in ("0", "") \
        and not any(row.get(f"F_UW{n}_TEXT") for n in range(1, 10))


def dedupe_faults(rows):
    """Collapse identical rows; returns list of (row, repeat_count)."""
    out = []
    for row in rows:
        sig = tuple(sorted((k, v) for k, v in row.items() if k != "JOB_STATUS"))
        for i, (r0, n, s0) in enumerate(out):
            if s0 == sig:
                out[i] = (r0, n + 1, s0)
                break
        else:
            out.append((row, 1, sig))
    return [(r0, n) for r0, n, _ in out]


def is_present(row):
    if row.get("F_VORHANDEN") not in (None, ""):
        try:
            return int(row["F_VORHANDEN"]) != 0
        except ValueError:
            pass
    t = (row.get("F_VORHANDEN_TEXT") or "").lower()
    if t:
        return "nicht" not in t and "not" not in t
    for n in range(1, 10):
        a = (row.get(f"F_ART{n}_TEXT") or "").lower()
        if "momentan vorhanden" in a:
            return True
        if "momentan nicht" in a:
            return False
    return None


# ---------------------------------------------------------------------------
# Repair log
# ---------------------------------------------------------------------------
REPAIR_LOG = "repair_log.csv"
REPAIR_HEADER = ["date", "km", "module", "fault_number", "repair", "outcome", "notes"]


def load_repairs(folder):
    path = os.path.join(folder, REPAIR_LOG)
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8", newline="") as f:
        rows = [r for r in csv.DictReader(f) if r.get("module")]
    return rows


def repairs_for(repairs, module_key, number=None):
    """number given -> repairs logged against that fault; number None -> module-level repairs."""
    out = []
    for r in repairs:
        if r.get("module", "").upper() != module_key or r.get("repair", "").startswith("EXAMPLE"):
            continue
        n = fault_number(r.get("fault_number"))
        if number is None and n is None:
            out.append(r)
        elif number is not None and n == number:
            out.append(r)
    return out


# ---------------------------------------------------------------------------
# Fault explanation
# ---------------------------------------------------------------------------
def explain(profile_key, module_key, number, bmw_text):
    entry = KB.lookup(profile_key, module_key, number)
    if entry:
        lines = [f"      Meaning : {entry['meaning']}"]
        if entry.get("causes"):
            lines.append("      Likely  : " + "; ".join(entry["causes"]))
        if entry.get("check"):
            lines.append(f"      Check   : {entry['check']}")
        if entry.get("ista"):
            lines.append(f"      ISTA    : {entry['ista']}")
        v = entry.get("verified", "UNVERIFIED")
        lines.append(f"      Source  : {v}")
        return entry["severity"], lines, "kb"

    low = (bmw_text or "").lower()
    for kw, note in KB.TEXT_HINTS:
        if kw in low:
            return "watch", [f"      Hint    : {note}",
                             "      (keyword hint only - no confirmed entry; research the raw code)"], "hint"
    return "watch", ["      (no explanation on file - research the raw code and BMW text)"], "none"


def fmt_fault(profile_key, module_key, row, detail_rows, repairs, repeats=1):
    num = fault_number(row.get("F_ORT_NR"))
    raw = row.get("F_ORT_NR", "?")
    text = row.get("F_ORT_TEXT", "")
    hexs = f" (0x{num:X})" if isinstance(num, int) else ""
    rep = f"  (x{repeats} identical entries)" if repeats > 1 else ""
    lines = [f"  Fault {raw}{hexs}: {glossed(text)}{rep}"]

    present = is_present(row)
    env, hours_ago = environment(row)
    for d in detail_rows:
        e2, h2 = environment(d)
        env += [x for x in e2 if x not in env]
        hours_ago = hours_ago or h2
    types = fault_types(row)

    head = []
    if present is True:
        head.append("PRESENT NOW")
    elif present is False:
        head.append("not present now")
    if row.get("F_HFK"):
        head.append(f"logged {row['F_HFK']}x")
    if hours_ago is not None:
        head.append(f"last {hours_ago} engine-hours ago")
    if row.get("F_UW_KM"):
        head.append(f"at {row['F_UW_KM']} km")
    if row.get("F_READY_TEXT"):
        head.append(f"ready: {row['F_READY_TEXT']}")
    if head:
        lines.append("      " + " | ".join(head))
    if types:
        lines.append("      Type    : " + "; ".join(types))
    if env:
        lines.append("      When    : " + ", ".join(env))

    sev, exp, kind = explain(profile_key, module_key, num, text)
    lines.append(f"      Severity: {sev.upper()}")
    lines.extend(exp)

    for r in repairs_for(repairs, module_key, num):
        lines.append(f"      History : {r.get('date','?')} @ {r.get('km','?')} km - {r.get('repair','')} "
                     f"-> {r.get('outcome','')}")
    return sev, lines, kind


def live_lines(job, rows, label=""):
    """Compact rendering of one live job: numeric values with units, flags that are
    set, and a count of what was hidden. Everything is still in the raw JSON."""
    out = []
    # pair *_WERT with *_EINH
    vals, flags, hidden = [], [], 0
    merged = {}
    for r in rows:
        merged.update({k: v for k, v in r.items() if k != "JOB_STATUS"})
    # some jobs return each value twice (STAT_X_WERT and STATUS_X_WERT); keep one
    for k in [k for k in merged if k.startswith("STATUS_") and ("STAT_" + k[7:]) in merged]:
        merged.pop(k)
    units = {k[:-5]: v for k, v in merged.items() if k.endswith("_EINH")}
    for k, v in merged.items():
        if k.endswith("_EINH"):
            continue
        if k.endswith("_WERT"):
            base = k[:-5]
            u = units.get(base, "")
            vals.append(f"{base.replace('STAT_', '')}={_fmt_num(v)}{(' ' + u) if u and u != '-' else ''}")
        elif str(v) in ("1",) and ("DEFEKT" in k or "WARNUNG" in k or "AUSGELOEST" in k or "AKTIV" in k):
            flags.append(k.replace("STAT_", ""))
        elif str(v) in ("0", "1") and ("OBDII" in job or "SYSTEMCHECK" in job or "DIAGNOSEWERTE" in job
                                       or "DMTL" in job or "FUNKSCHLUESSEL" in job):
            vals.append(f"{k.replace('STAT_', '')}={v}")      # every bit matters on a readiness / self-check job
        elif str(v) in ("0", "1", ""):
            hidden += 1
        else:
            vals.append(f"{k.replace('STAT_', '')}={v}")
    head = f"    {job}" + (f"  [{label}]" if label else "") + ":"
    if not vals and not flags and len(merged) == 1:          # single on/off or counter result: show it
        k, v = next(iter(merged.items()))
        return [head + f" {k.replace('STAT_', '')}={v}"]
    if len(vals) == 1 and not flags:
        return [head + " " + vals[0]]
    out.append(head)
    for chunk_start in range(0, len(vals), 4):
        out.append("        " + ", ".join(vals[chunk_start:chunk_start + 4]))
    if flags:
        out.append("        flags set: " + ", ".join(flags))
    if hidden:
        out.append(f"        ({hidden} on/off states not shown; see raw JSON)")
    return out


# ---------------------------------------------------------------------------
# Whole report
# ---------------------------------------------------------------------------
def build_report(scan, findings, missing_fields, repairs=(), health_lines=None, test_lines=None):
    """scan: dict produced by bmwscan.run_scan"""
    prof = scan["profile"]
    repairs = list(repairs)
    head = [
        "BMW HEALTH SCAN",
        f"Profile : {prof['name']}",
        f"Detected: DME variant '{scan.get('variant') or '?'}'"
        + ("  (profile forced with --chassis)" if scan.get("forced") else ""),
        f"VIN     : {scan.get('vin') or '(not read)'}"
        + (f"   (DME programmed {scan['programmed']})" if scan.get("programmed") else ""),
        f"Run at  : {scan['run_at']}",
        f"Mode    : {scan['mode']}",
        f"Backend : {scan['backend']}",
        "",
        hr("="), "SUMMARY", hr("="),
    ]
    overall = None
    for m in scan["modules"]:
        st = m["status"]
        if st == "faults":
            tag = f"FAULTS x{m['fault_count']} [{(m['severity'] or 'watch').upper()}]"
            overall = worst(overall, m["severity"] or "watch")
        elif st == "ok":
            tag = "OK"
        elif st == "error":
            tag = "ERROR"
        else:
            tag = "silent" + (" (optional)" if m["optional"] else "")
        head.append(f"  {tag:<24} {m['name']}")
    head.append("")
    head.append("Overall: " + ("no stored faults" if overall is None else KB.SEVERITY_LABEL[overall]))
    head.append("")

    if health_lines:
        head += [hr("=")] + [health_lines[0]] + [hr("=")] + health_lines[1:] + [""]
    if findings:
        head += [hr("="), "FINDINGS (from live values and fault patterns)", hr("=")]
        for f in sorted(findings, key=lambda x: -KB.SEVERITY_ORDER.get(x["severity"], 0)):
            head.append(f"  [{f['confidence'].upper()} confidence, {f['severity'].upper()}] {f['title']}")
            for e in f["evidence"]:
                head.append(f"      evidence: {e}")
            head.append(f"      next    : {f['next']}")
            head.append("")
    elif scan["mode"].endswith("live values"):
        head += [hr("="), "FINDINGS", hr("="),
                 "  Nothing outside the normal bands in the live values captured.", ""]
    else:
        head += [hr("="), "FINDINGS", hr("="),
                 "  No cross-fault patterns recognised. Run with --live for findings from live values.", ""]

    if [x for x in missing_fields if x]:
        head += ["Live fields not found (field map in profiles.py needs these names from the raw JSON):",
                 "  " + ", ".join(missing_fields), ""]

    if test_lines:
        head += [hr("=")] + [test_lines[0]] + [hr("=")] + test_lines[1:] + [""]

    head += ["Severity key:"] + [f"  {v}" for v in KB.SEVERITY_LABEL.values()]
    head += ["",
             "'silent' = module did not answer (not fitted, or description-file name needs adjusting).",
             "Every fault shows the RAW number and BMW text first; explanations are additive and",
             "each one states how it was verified. 'UNVERIFIED' means exactly that.",
             ""]

    body = []
    for m in scan["modules"]:
        body += [hr("="), m["name"], hr("=")]
        if m["status"] == "no-response":
            body.append("  No response." + (" Optional module; normal if not fitted."
                                            if m["optional"] else " Check the SGBD names for this module."))
            body.append("")
            continue
        body.append(f"  Description file: {m['sgbd']}")
        ident = m["ident"]
        shown = set()
        def show(label, *keys):
            for k in keys:
                if ident.get(k) and k not in shown:
                    shown.add(k)
                    body.append(f"  {label:<18} {ident[k]}")
                    return
        show("Variant", "VARIANTE", "ID_MOTOR", "ID_VARIANTE")
        if ident.get("ID_VARIANTE", "").endswith("?"):
            body.append("  NOTE: this description file is not sure it matches the module (variant '?');")
            body.append("        fault numbers it cannot name are reported as 'unbekannter Fehlerort'. Run `probe GM`.")
        show("BMW part no.", "ID_BMW_NR", "ID_SG_NR")
        show("Hardware no.", "ID_HW_NR", "ID_SG_NR_HW")
        show("Software no.", "ID_SW_NR", "ID_SW_NR_FSV")
        if ident.get("ID_DATUM_KW") and ident.get("ID_DATUM_JAHR"):
            try:
                yr = int(ident["ID_DATUM_JAHR"]); yr = 2000 + yr if yr < 50 else 1900 + yr
            except ValueError:
                yr = ident["ID_DATUM_JAHR"]
            note = "" if not isinstance(yr, int) or yr <= 2003 else "   <- newer than the car: this module was replaced"
            body.append(f"  {'Built':<18} week {ident['ID_DATUM_KW']} / {yr}{note}")
            shown.update({"ID_DATUM_KW", "ID_DATUM_JAHR"})
        else:
            show("Built", "ID_DATUM")
        show("Supplier", "ID_LIEF_TEXT", "ID_LIEFERANT", "ID_LIEF_NR")
        show("Coding index", "ID_COD_INDEX", "ID_CODIER_INDEX")
        show("Diag index", "ID_DIAG_INDEX")
        show("Bus index", "ID_BUS_INDEX")
        for r in repairs_for(repairs, m["key"]):
            body.append(f"  Repair log: {r.get('date','?')} @ {r.get('km','?')} km - {r.get('repair','')} -> {r.get('outcome','')}")
        body.append("")
        if m["status"] == "error":
            body.append(f"  Fault memory: READ FAILED ({m.get('error','')})")
            body.append("")
            continue
        if not m["faults"]:
            body.append("  Fault memory: EMPTY")
        else:
            body.append(f"  Fault memory: {len(m['faults'])} stored")
            for fl in m["fault_lines"]:
                body.extend(fl)
                body.append("")
        body.append("")
        if m.get("empty_slots"):
            body.append(f"  ({m['empty_slots']} unused fault slots reported as location 0 were ignored)")
        if m.get("info") is not None:
            if m["info"] == "unsupported":
                body.append("  Info memory: not supported on this module")
            elif not [x for x in m["info"] if x.get("F_ORT_TEXT") and not is_empty_slot(x)
                      and "unbekannter Info-Ort" not in x.get("F_ORT_TEXT", "")]:
                body.append("  Info memory: EMPTY")
            elif {(fault_number(x.get("F_ORT_NR")), x.get("F_ORT_TEXT")) for x in m["info"] if x.get("F_ORT_TEXT")} \
                    <= {(fault_number(x.get("F_ORT_NR")), x.get("F_ORT_TEXT")) for x in m["faults"]}:
                body.append("  Shadow / info memory: same entries as the fault memory above (nothing extra)")
            else:
                body.append(f"  Info memory: {len(m['info'])} entries (history / check-control, not active faults)")
                for r in m["info"]:
                    if not r.get("F_ORT_TEXT"):
                        continue
                    cnt = r.get("F_HFK", "")
                    sat = " (counter saturated)" if cnt == "31" else ""
                    types = "; ".join(t for t in fault_types(r) if "nicht vorhanden" not in t)
                    body.append(f"    {r.get('F_ORT_NR','?'):>4}  {glossed(r['F_ORT_TEXT'])}"
                                f"{('  x' + cnt + sat) if cnt else ''}{('  ' + types) if types else ''}")
            body.append("")
        if m.get("status_data"):
            body.append("  Live values:")
            unsupported = [j for j, rows in m["status_data"].items() if rows == "unsupported"]
            logical_by_job = {v: k for k, v in (m.get("status_logical") or {}).items()}
            for job, rows in m["status_data"].items():
                if rows == "unsupported":
                    continue
                label = logical_by_job.get(job, "")
                body.extend(live_lines(job, rows, label))
            if unsupported:
                body.append(f"    not supported on this module: {', '.join(unsupported)}")
            body.append("")
    return "\n".join(head + body)


# ---------------------------------------------------------------------------
# Diff between two scans (their _raw.json dicts)
# ---------------------------------------------------------------------------
def _fault_keys(raw):
    out = {}
    for mk, m in raw.get("modules", {}).items():
        for r in m.get("faults", []):
            out[(mk, fault_number(r.get("F_ORT_NR")))] = r
    return out


def build_diff(old, new):
    o, n = _fault_keys(old), _fault_keys(new)
    lines = [hr("="), "SCAN DIFF", hr("="),
             f"old: {old.get('run_at','?')}", f"new: {new.get('run_at','?')}", ""]
    # A module that did not answer this time (or whose fault read failed) was not read:
    # its old faults are unknown, not cleared.
    nmods = new.get("modules", {})
    unread = {mk for mk in old.get("modules", {})
              if mk not in nmods or nmods[mk].get("status") == "error"}
    new_f = [k for k in n if k not in o]
    gone = [k for k in o if k not in n and k[0] not in unread]
    not_read = [k for k in o if k not in n and k[0] in unread]
    same = [k for k in n if k in o]
    if new_f:
        lines.append("NEW since last scan:")
        for mk, num in new_f:
            r = n[(mk, num)]
            lines.append(f"  {mk:<6} {num}: {r.get('F_ORT_TEXT','')}")
        lines.append("")
    if gone:
        lines.append("CLEARED / no longer stored:")
        for mk, num in gone:
            r = o[(mk, num)]
            lines.append(f"  {mk:<6} {num}: {r.get('F_ORT_TEXT','')}")
        lines.append("")
    if same:
        lines.append("STILL PRESENT:")
        for mk, num in same:
            r0, r1 = o[(mk, num)], n[(mk, num)]
            c0, c1 = r0.get("F_HFK", "?"), r1.get("F_HFK", "?")
            trend = ""
            try:
                if int(c1) > int(c0):
                    trend = f"  <- count rose {c0} -> {c1}: RECURRING, treat as real"
                elif int(c1) == int(c0):
                    trend = f"  (count unchanged at {c1})"
            except ValueError:
                pass
            lines.append(f"  {mk:<6} {num}: {r1.get('F_ORT_TEXT','')}{trend}")
        lines.append("")
    if not_read:
        lines.append("NOT READ this time (module silent or fault read failed; state unknown, NOT cleared):")
        for mk, num in not_read:
            lines.append(f"  {mk:<6} {num}: {o[(mk, num)].get('F_ORT_TEXT','')}")
        lines.append("")
    if not (new_f or gone or same or not_read):
        lines.append("No stored faults in either scan.")
    # module presence changes
    om, nm = set(old.get("modules", {})), set(new.get("modules", {}))
    if om - nm:
        lines.append("Modules that answered before but not now: " + ", ".join(sorted(om - nm)))
    if nm - om:
        lines.append("Modules answering now that did not before: " + ", ".join(sorted(nm - om)))
    return "\n".join(lines)


def ensure_repair_log(folder):
    path = os.path.join(folder, REPAIR_LOG)
    if not os.path.exists(path):
        with open(path, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(REPAIR_HEADER)
    return path
