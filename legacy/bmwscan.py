r"""
bmwscan.py  -  Deep health scan for BMW E39 / E46 cars via EDIABAS.

    python bmwscan.py check                 <- run this first at the car
    python bmwscan.py probe [MODULE]        <- find which files reach silent modules
    python bmwscan.py coding                <- VIN/coding held by each module (replaced-module check)
    python bmwscan.py clear DME|all --yes   <- erase fault memory (scan first; the diff needs a baseline)
    python bmwscan.py test-locks --yes      <- cycle central locking from the body module (listen at each door)
    python bmwscan.py actuate SGBD JOB ARGS --yes   <- run one actuation job (see jobinfo for arguments)
    python bmwscan.py jobinfo SGBD JOB / table SGBD [NAME]   <- EDIABAS self-description
    python bmwscan.py scan [--live] [--quick] [--chassis E39_MS43]
    python bmwscan.py log  [--minutes 10] [--interval 0.5]
    python bmwscan.py diff [old_raw.json new_raw.json]
    python bmwscan.py list-sgbd
    python bmwscan.py jobs D_MOTOR
    python bmwscan.py profiles

Add --mock to any command to run against canned data (no car, no EDIABAS).
Add --fixture file.json to replay a converted raw dump through the pipeline.

Files produced in reports\:
    scan_<stamp>.txt        readable report
    scan_<stamp>_raw.json   everything the modules returned (send this to tune)
    drive_<stamp>.csv       drive log samples (log mode)
    drive_<stamp>.txt       drive-log findings (log mode)
    repair_log.csv          created once; fill in repairs so reports show history

See README.md for setup, NEXT_STEPS.md for what to collect on the first run.
"""

import os
import sys
import csv
import json
import time
import datetime
import argparse
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
REPORT_DIR = os.path.join(HERE, "reports")

import ediabas as EB          # noqa: E402
import profiles as PR         # noqa: E402
import fault_kb as KB         # noqa: E402
import report as RP           # noqa: E402
import findings as FD         # noqa: E402
import health as HL           # noqa: E402
import tests as TS            # noqa: E402


def stamp():
    return datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")


# ---------------------------------------------------------------------------
# Scan
# ---------------------------------------------------------------------------
def scan_module(edi, m, profile_key, do_info, do_live, repairs):
    res = {"key": m["key"], "name": m["name"], "optional": m["optional"],
           "status": "no-response", "severity": None, "sgbd": None, "ident": {},
           "faults": [], "fault_lines": [], "fault_count": 0, "detail": {},
           "info": None, "status_data": {}, "error": "", "empty_slots": 0}

    used = ident = None
    for sgbd in m["sgbd"]:
        r = edi.job(sgbd, "IDENT")
        if r is not None and len(r) > 1:
            used, ident = sgbd, r[1]
            break
    if used is None:
        return res
    res.update(status="ok", sgbd=used, ident=ident)

    faults = edi.job(used, "FS_LESEN")
    if faults is None:
        res.update(status="error", error=edi.error())
        return res
    all_rows = [r for r in faults[1:] if r.get("F_ORT_NR")]
    empty = [r for r in all_rows if RP.is_empty_slot(r)]
    rows = [r for r in all_rows if not RP.is_empty_slot(r)]
    res["faults"] = rows
    res["empty_slots"] = len(empty)
    res["fault_count"] = len(rows)
    if rows:
        res["status"] = "faults"
        seen_detail = set()
        for row, repeats in RP.dedupe_faults(rows):
            key = str(row.get("F_ORT_NR"))
            detail = []
            if key not in seen_detail and row.get("F_UW_ANZ", "1") not in ("0",) \
                    and not any(row.get(f"F_UW{n}_TEXT") for n in range(1, 10)):
                detail = edi.job(used, "FS_LESEN_DETAIL", row.get("F_ORT_NR", "")) or []
                seen_detail.add(key)
            res["detail"][key] = detail[1:]
            sev, lines, kind = RP.fmt_fault(profile_key, m["key"], row, detail[1:], repairs, repeats)
            res["severity"] = RP.worst(res["severity"], sev)
            res["fault_lines"].append(lines)

    if do_info and m["info_job"]:
        info = edi.job(used, m["info_job"])
        if info is None:
            res["info"] = "unsupported"
        else:
            res["info"] = [r for r in info[1:] if any(v for v in r.values())]

    if do_live and m["status"]:
        res["status_logical"] = {}
        for entry in m["status"]:
            job, arg = entry[0], entry[1]
            logical = entry[2] if len(entry) > 2 else None
            r = edi.job(used, job, arg)
            rows = "unsupported" if (r is None or len(r) < 2) else r[1:]
            res["status_data"][job] = rows
            if logical and rows != "unsupported":
                res["status_logical"][logical] = job
    return res


def run_scan(edi, profile, forced, do_info, do_live, backend_name, variant):
    repairs = RP.load_repairs(REPORT_DIR)
    scan = {"profile": profile, "forced": forced, "variant": variant,
            "run_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "mode": ("quick (faults only)" if not do_info else "deep (faults + info memory)")
                    + (" + live values" if do_live else ""),
            "backend": backend_name, "modules": []}
    for m in profile["modules"]:
        print(f"Scanning {m['name']} ...", flush=True)
        scan["modules"].append(scan_module(edi, m, profile["key"], do_info, do_live, repairs))
        if m["key"] == "DME" and scan["modules"][-1]["sgbd"]:
            r = edi.job(scan["modules"][-1]["sgbd"], "AIF_LESEN", "")
            if r and len(r) > 1:
                scan["vin"] = r[1].get("AIF_FG_NR", "")
                scan["programmed"] = f"{r[1].get('AIF_DATUM','')} at {r[1].get('AIF_KM_STAND','')} km"
    return scan


def raw_dump_from(scan):
    return {
        "profile": scan["profile"]["key"], "variant": scan.get("variant"), "vin": scan.get("vin"),
        "run_at": scan["run_at"], "mode": scan["mode"], "backend": scan["backend"],
        "modules": {m["key"]: {"name": m["name"], "sgbd": m["sgbd"], "status": m["status"],
                               "ident": m["ident"], "faults": m["faults"], "detail": m["detail"],
                               "info": m["info"], "live": m["status_data"],
                               "live_logical": m.get("status_logical", {})}
                    for m in scan["modules"] if m["status"] != "no-response"},
        "silent": [m["key"] for m in scan["modules"] if m["status"] == "no-response"],
    }


def flatten_scan(scan):
    flat = {}
    for m in scan["modules"]:
        sd = {k: v for k, v in m["status_data"].items() if v != "unsupported"}
        flat[m["key"]] = FD.flatten_status(sd, m.get("status_logical", {}))
    faults_by_module = {}
    for m in scan["modules"]:
        rows, seen = [], set()
        for r in list(m["faults"]) + (m["info"] if isinstance(m["info"], list) else []):
            sig = (RP.fault_number(r.get("F_ORT_NR")), r.get("F_ORT_TEXT"))
            if sig in seen:
                continue           # shadow memory repeats the main memory; count once
            seen.add(sig)
            rows.append(r)
        faults_by_module[m["key"]] = rows
    return flat, faults_by_module


def compute_findings(scan):
    prof = scan["profile"]
    flat, faults_by_module = flatten_scan(scan)
    live_any = any(flat.values())
    findings, missing = FD.rules_engine(prof, flat.get("DME", {}), flat.get("DSC", {}),
                                        flat.get("IKE", {}), faults_by_module,
                                        lcm_flat=flat.get("LCM", {}), gm_flat=flat.get("GM", {}),
                                        ihka_flat=flat.get("IHKA", {}))
    if not live_any:
        missing = []          # no live data was asked for; don't nag about field names
    # only nag about the engine's fields when the engine actually answered live jobs
    if not flat.get("DME"):
        missing = [m for m in missing if m in ("battery",) and not flat.get("LCM")]
    return findings, missing


def _write_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def _run_stamp(fn):
    """scan_2026-11-05_12-41-29_raw.json / health_..._raw.json -> the timestamp part,
    so scans and health runs sort together by time instead of by prefix."""
    return fn.split("_", 1)[1] if "_" in fn else fn


def saved_runs(mock=False, exclude=None):
    """Saved scan/health raw files, newest first, as (filename, data). Runs made with
    --mock / --fixture are never mixed with real ones."""
    if not os.path.isdir(REPORT_DIR):
        return
    names = [p for p in os.listdir(REPORT_DIR)
             if p.startswith(("scan_", "health_")) and p.endswith("_raw.json") and p != exclude]
    for fn in sorted(names, key=_run_stamp, reverse=True):
        try:
            with open(os.path.join(REPORT_DIR, fn), encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            continue
        if (data.get("backend") == "mock") != mock:
            continue
        yield fn, data


def _append_diff(txt, raw, dump):
    fn, old = next(saved_runs(mock=dump.get("backend") == "mock", exclude=os.path.basename(raw)), (None, None))
    if fn:
        with open(txt, "a", encoding="utf-8") as f:
            f.write("\n\n" + RP.build_diff(old, dump) + "\n")
        print(f"\nCompared with previous run {fn} (diff appended to report).")


def _analysis_failed(txt, raw):
    """The capture is already on disk; say so and keep the traceback with it."""
    tb = traceback.format_exc()
    with open(txt, "w", encoding="utf-8") as f:
        f.write("ANALYSIS FAILED - the data read from the car is complete and saved in\n"
                f"{raw}\n\n{tb}")
    print(f"\nThe analysis step crashed, but everything read from the car is saved:\n  {raw}")
    print(f"Traceback written to {txt}")
    print("After the fix, re-run the analysis offline:")
    print(f"  python bmwscan.py fixture \"{raw}\"   then   python bmwscan.py --fixture <that file> scan --live")
    print(tb.strip().splitlines()[-1])


def cmd_scan(args, edi, backend_name):
    profile, forced, variant = pick_profile(args, edi)
    do_info = not args.quick
    scan = run_scan(edi, profile, forced, do_info, args.live, backend_name, variant)

    os.makedirs(REPORT_DIR, exist_ok=True)
    RP.ensure_repair_log(REPORT_DIR)
    s = stamp()
    txt = os.path.join(REPORT_DIR, f"scan_{s}.txt")
    raw = os.path.join(REPORT_DIR, f"scan_{s}_raw.json")
    dump = raw_dump_from(scan)
    _write_json(raw, dump)                      # before any analysis: a rule crash must not lose the capture

    try:
        findings, missing = compute_findings(scan)
        text = RP.build_report(scan, findings, missing, RP.load_repairs(REPORT_DIR))
    except Exception:
        _analysis_failed(txt, raw)
        return
    with open(txt, "w", encoding="utf-8") as f:
        f.write(text)

    print()
    print(text.split("\nSeverity key:")[0])     # summary + findings, not the per-module detail
    print()
    print(f"Report : {txt}")
    print(f"Raw    : {raw}   <- send this file to tune the tool")
    _append_diff(txt, raw, dump)


def pick_profile(args, edi):
    if args.chassis:
        p = PR.PROFILES.get(args.chassis.upper())
        if not p:
            sys.exit(f"Unknown chassis '{args.chassis}'. Known: {', '.join(PR.PROFILES)}")
        return p, True, None
    p, variant = PR.detect_profile(edi)
    if p is None:
        print(f"Could not match DME variant '{variant or '(no answer)'}' to a profile; "
              f"using {PR.DEFAULT_PROFILE}. Use --chassis to force one.")
        return PR.PROFILES[PR.DEFAULT_PROFILE], False, variant
    print(f"Detected {p['name']} (DME variant {variant})")
    return p, False, variant


# ---------------------------------------------------------------------------
# Health: everything scan --live does, plus sampled O2 switching, a verdict per
# system, and (optionally) the active tests.
# ---------------------------------------------------------------------------
O2_JOBS = [("STATUS_LS_VKAT_SIGNAL_1", "o2_pre_b1"), ("STATUS_LS_VKAT_SIGNAL_2", "o2_pre_b2"),
           ("STATUS_LS_NKAT_SIGNAL_1", "o2_post_b1"), ("STATUS_LS_NKAT_SIGNAL_2", "o2_post_b2")]


def sample_o2(edi, sgbd, reads=12, pause=0.25):
    out = {}
    series = {name: [] for _, name in O2_JOBS}
    for _ in range(reads):
        for job, name in O2_JOBS:
            r = edi.job(sgbd, job, "")
            if r and len(r) > 1:
                v = None
                for row in r[1:]:
                    for k, val in row.items():
                        if k.endswith("_WERT") and FD._num(val) is not None:
                            v = FD._num(val)
                            break
                    if v is not None:
                        break
                if v is not None:
                    series[name].append(float(v))
        time.sleep(pause)
    for name, vals in series.items():
        if vals:
            out[name] = {"n": len(vals), "min": min(vals), "max": max(vals), "mean": sum(vals) / len(vals)}
    return out


def cmd_health(args, edi, backend_name):
    profile, forced, variant = pick_profile(args, edi)
    scan = run_scan(edi, profile, forced, True, True, backend_name, variant)
    scan["mode"] = "health (faults + info memory + live values + O2 sampling" + (" + active tests" if args.tests is not None else "") + ")"
    os.makedirs(REPORT_DIR, exist_ok=True)
    RP.ensure_repair_log(REPORT_DIR)
    s = stamp()
    txt = os.path.join(REPORT_DIR, f"health_{s}.txt")
    raw = os.path.join(REPORT_DIR, f"health_{s}_raw.json")
    dump = raw_dump_from(scan)
    _write_json(raw, dump)                      # saved now; re-saved as O2 samples and test results arrive

    dme = next((m for m in scan["modules"] if m["key"] == "DME"), None)
    o2 = {}
    if dme and dme["sgbd"] and any(dme["status_data"].get(j) not in (None, "unsupported") for j, _ in O2_JOBS):
        print("Sampling lambda sensors (3 s) ...", flush=True)
        try:
            o2 = sample_o2(edi, dme["sgbd"])
        except Exception as e:                      # never lose a whole scan over the sampler
            print(f"  lambda sampling failed: {e}")
            o2 = {}
    scan["o2_samples"] = o2
    dump["o2_samples"] = o2
    dump["tests"] = {}
    _write_json(raw, dump)

    # Active tests run before the analysis, and their results are saved the moment they
    # finish: a test (a cold balance especially) cannot be repeated the same day.
    test_lines, test_results = [], {}
    if args.tests is not None:
        keys = [k.strip() for k in args.tests.split(",") if k.strip()] if args.tests else []
        test_lines = TS.plan_text([t for t in TS.TESTS if not keys or t["key"] in keys])
        sgbd_by_module = {m["key"]: m["sgbd"] for m in scan["modules"] if m["sgbd"]}
        log_lines = []
        try:
            test_results = TS.run_tests(edi, sgbd_by_module, keys, args.yes,
                                        {"rpm": args.rpm, "duty": args.duty, "state": args.state},
                                        lambda s_: (print("  " + s_, flush=True), log_lines.append("  " + s_)))
        finally:
            dump["tests"] = test_results
            dump["test_log"] = log_lines
            _write_json(raw, dump)
        if log_lines:
            test_lines += ["", "ACTIVE TESTS (run log)", ""] + log_lines
    scan["tests"] = test_results

    try:
        findings, missing = compute_findings(scan)
        flat, faults_by_module = flatten_scan(scan)
        checks = HL.health_checks(scan, flat, faults_by_module, o2_samples=o2)
        health_lines, worst = HL.render(checks)
        text = RP.build_report(scan, findings, missing, RP.load_repairs(REPORT_DIR),
                               health_lines=health_lines, test_lines=test_lines)
    except Exception:
        _analysis_failed(txt, raw)
        return
    with open(txt, "w", encoding="utf-8") as f:
        f.write(text)
    print()
    print(text.split("\nSeverity key:")[0])
    print()
    print(f"Report : {txt}")
    print(f"Raw    : {raw}   <- send this file to tune the tool")
    _append_diff(txt, raw, dump)


def cmd_trend(args):
    """Line up every drive log's cylinder ranking and every scan's DME fault counts."""
    dirs = [d for d in (args.dir or REPORT_DIR, "fixtures") if os.path.isdir(d)]
    prof = PR.PROFILES[args.chassis.upper()] if args.chassis else PR.PROFILES["E39_MS43"]
    fm = prof["fields"]
    print("DRIVE LOGS: mean per-cylinder roughness (cold idle 0-60 s after the drop | stationary warm idle | cruise)")
    rows_out = []
    for d in dirs:
        for fn in sorted(os.listdir(d)):
            if not (fn.startswith("drive") and fn.endswith(".csv")):
                continue
            with open(os.path.join(d, fn), encoding="utf-8-sig") as f:
                rows = list(csv.DictReader(f))
            if not rows:
                continue
            t = [FD._num(r.get("t_s")) or 0 for r in rows]
            rpm = [FD.resolve(fm, r, "rpm")[0] for r in rows]
            cool = [FD.resolve(fm, r, "coolant")[0] for r in rows]
            spd = [FD.resolve(fm, r, "speed")[0] for r in rows]

            def means(idx):
                out = {}
                for n in range(1, 7):
                    vals = [FD.resolve_cyl(fm, rows[i], "roughness_cyl", n)[0] for i in idx]
                    vals = [v for v in vals if v is not None]
                    if len(vals) >= 5:
                        out[n] = sum(vals) / len(vals)
                return out
            cold = [i for i in range(len(rows)) if cool[i] is not None and cool[i] < 60 and t[i] <= 70 and (spd[i] is None or spd[i] < 2)]
            idle = [i for i in range(len(rows)) if cool[i] and cool[i] > 80 and rpm[i] and 500 < rpm[i] < 1100 and (spd[i] is None or spd[i] < 2) and t[i] > 20]
            cruise = [i for i in range(len(rows)) if spd[i] and spd[i] > 40 and rpm[i] and 1500 < rpm[i] < 3000]
            fmt = lambda m: ", ".join(f"c{n} {v:.2f}" for n, v in sorted(m.items(), key=lambda kv: -kv[1])) if m else "-"
            print(f"  {fn:<34} start {cool[0] if cool[0] is not None else '?'} C, {len(rows)} samples")
            print(f"      cold : {fmt(means(cold))}")
            print(f"      idle : {fmt(means(idle))}")
            print(f"      cruise: {fmt(means(cruise))}")
    print()
    print("SCANS: engine fault counts (number:count)")
    for d in dirs:
        for fn in sorted(os.listdir(d)):
            if not fn.endswith("_raw.json"):
                continue
            try:
                with open(os.path.join(d, fn), encoding="utf-8") as f:
                    raw = json.load(f)
            except Exception:
                continue
            dme = (raw.get("modules") or {}).get("DME") or {}
            faults = dme.get("faults") or []
            counts = ", ".join(f"{r.get('F_ORT_NR')}:{r.get('F_HFK')}" for r in faults if r.get("F_ORT_NR") not in (None, "0", 0))
            print(f"  {fn:<44} {raw.get('run_at', '')}  {counts or 'EMPTY'}")


# ---------------------------------------------------------------------------
# Drive log
# ---------------------------------------------------------------------------
def cmd_log(args, edi, backend_name):
    profile, forced, variant = pick_profile(args, edi)
    jobs = []
    wanted = {k.strip().upper() for k in args.modules.split(",") if k.strip()}
    for m in profile["modules"]:
        if m["key"] not in wanted:
            continue
        for entry in m["log_jobs"]:
            jobs.append((m, entry[0], entry[1]))
    # resolve SGBD for each module once
    resolved = []
    for m, job, arg in jobs:
        for sgbd in m["sgbd"]:
            r = edi.job(sgbd, "IDENT")
            if r is not None and len(r) > 1:
                resolved.append((sgbd, job, arg))
                break
    if not resolved:
        sys.exit("No loggable modules answered.")

    os.makedirs(REPORT_DIR, exist_ok=True)
    s = stamp()
    csv_path = os.path.join(REPORT_DIR, f"drive_{s}.csv")
    txt_path = os.path.join(REPORT_DIR, f"drive_{s}.txt")
    total = args.minutes * 60
    print(f"Logging for {args.minutes} min every {args.interval}s -> {csv_path}")
    print(f"Polling: {', '.join(sorted(wanted))}. Ctrl+C to stop early. Drive normally; include a cold start if you can.")

    # The CSV is written as the log runs (flushed every sample, synced to disk every 20),
    # so a crash, a dropped cable or a sleeping laptop costs seconds, not the whole drive.
    rows, fieldnames = [], ["t_s"]
    out = open(csv_path, "w", encoding="utf-8", newline="")
    writer, header_n = None, 0
    t0 = time.time()
    try:
        while time.time() - t0 < total:
            sample = {"t_s": f"{time.time() - t0:.1f}"}
            for sgbd, job, arg in resolved:
                r = edi.job(sgbd, job, arg)
                if r and len(r) > 1:
                    for rr in r[1:]:
                        for k, v in rr.items():
                            if k == "JOB_STATUS" or k.endswith("_EINH"):   # units are constant; keep the CSV lean
                                continue
                            sample[k] = v
                            if k not in fieldnames:
                                fieldnames.append(k)
            rows.append(sample)
            if writer is None or len(fieldnames) != header_n:
                out.seek(0)                      # a new column appeared: rewrite with the wider header
                out.truncate()
                writer = csv.DictWriter(out, fieldnames=list(fieldnames))
                writer.writeheader()
                writer.writerows(rows)
                header_n = len(fieldnames)
            else:
                writer.writerow(sample)
            out.flush()
            if len(rows) % 20 == 0:
                os.fsync(out.fileno())
                print(f"  {len(rows)} samples, {sample.get('t_s')} s", flush=True)
            time.sleep(args.interval)
            if backend_name == "mock" and len(rows) >= 60:
                break
    except KeyboardInterrupt:
        print("Stopped.")
    except Exception as e:
        print(f"Logging stopped by an error ({e}); the {len(rows)} samples so far are saved.")
    finally:
        out.close()

    try:
        fnd = FD.analyse_log(profile, rows)
    except Exception:
        _analysis_failed(txt_path, csv_path)
        return
    rate = (len(rows) - 1) / max(float(rows[-1]["t_s"]) - float(rows[0]["t_s"]), 1e-6) if len(rows) > 1 else 0
    lines = [f"DRIVE LOG ANALYSIS  ({len(rows)} samples at {rate:.2f}/s, {profile['name']})", ""]
    if fnd:
        for f_ in fnd:
            lines.append(f"[{f_['confidence'].upper()} confidence, {f_['severity'].upper()}] {f_['title']}")
            for e in f_["evidence"]:
                lines.append(f"    evidence: {e}")
            lines.append(f"    next    : {f_['next']}")
            lines.append("")
    else:
        lines.append("Nothing outside the normal bands in this log.")
    with open(txt_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print("\n".join(lines))
    print(f"CSV : {csv_path}\nText: {txt_path}")


# ---------------------------------------------------------------------------
def cmd_diff(args):
    files = args.files
    if len(files) < 2:
        raws = [fn for fn, _ in saved_runs()][:2]          # newest first, scans and health runs together
        if len(raws) < 2:
            sys.exit("Need two scans to diff.")
        files = [os.path.join(REPORT_DIR, raws[1]), os.path.join(REPORT_DIR, raws[0])]
    with open(files[0], encoding="utf-8") as f:
        old = json.load(f)
    with open(files[1], encoding="utf-8") as f:
        new = json.load(f)
    print(RP.build_diff(old, new))


def cmd_fixture(args):
    """Convert a scan_*_raw.json into a replay fixture for --fixture."""
    with open(args.raw, encoding="utf-8") as f:
        raw = json.load(f)
    fx = {}
    sys0 = {"JOBNAME": "", "VARIANTE": raw.get("variant", "")}
    for key, m in raw.get("modules", {}).items():
        sg = m["sgbd"]
        d = fx.setdefault(sg, {})
        d["IDENT|"] = [sys0, dict(m["ident"], JOB_STATUS="OKAY")]
        d["FS_LESEN|"] = [sys0] + [dict(r, JOB_STATUS="OKAY") for r in m.get("faults", [])]
        for num, det in (m.get("detail") or {}).items():
            d[f"FS_LESEN_DETAIL|{num}"] = [sys0] + det
        if isinstance(m.get("info"), list):
            d["IS_LESEN|"] = [sys0] + m["info"]
        for job, rows in (m.get("live") or {}).items():
            if rows != "unsupported":
                d[f"{job}|JA"] = [sys0] + rows
                d[f"{job}|"] = [sys0] + rows
    # D_MOTOR must answer IDENT for profile detection even if a variant name was used
    if "D_MOTOR" not in fx:
        for sg, d in list(fx.items()):
            if "IDENT|" in d and str(d["IDENT|"][1].get("VARIANTE", "")).upper().startswith("MS4"):
                fx["D_MOTOR"] = d
                break
    out = args.out or args.raw.replace("_raw.json", "_fixture.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(fx, f, indent=2, ensure_ascii=False)
    print(f"Fixture written: {out}\nReplay with:  python bmwscan.py --fixture \"{out}\" scan --live")


def cmd_check(args):
    """Step-by-step connection check: DLL -> EDIABAS server -> config -> car."""
    import struct
    ok = lambda m: print(f"  [PASS] {m}")
    bad = lambda m: print(f"  [FAIL] {m}")
    note = lambda m: print(f"         {m}")

    print("1. Python")
    bits = struct.calcsize("P") * 8
    ok(f"{bits}-bit Python {sys.version.split()[0]}")

    print("2. EDIABAS files")
    dll = "api64.dll" if bits == 64 else "api32.dll"
    p = os.path.join(EB.EDIABAS_BIN, dll)
    if os.path.exists(p):
        ok(f"{p} present")
    else:
        bad(f"{p} missing"); return
    ini = os.path.join(EB.EDIABAS_BIN, "EDIABAS.INI")
    iface = port = None
    if os.path.exists(ini):
        for line in open(ini, encoding="latin-1", errors="replace"):
            l = line.strip()
            if l.lower().startswith("interface") and "=" in l and not l.startswith(";"):
                iface = l.split("=", 1)[1].strip()
        ok(f"EDIABAS.INI found, Interface = {iface or '(not set)'}")
        if iface and iface.upper().startswith("STD:OBD"):
            # EDIABAS reads [OBD] from C:\EDIABAS\bin\OBD.INI (older builds: C:\Windows\OBD.INI)
            hw = None
            for obd in (os.path.join(EB.EDIABAS_BIN, "OBD.INI"),
                        os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "OBD.INI")):
                if not os.path.exists(obd):
                    continue
                section = None
                for line in open(obd, encoding="latin-1", errors="replace"):
                    l = line.strip()
                    if l.startswith("[") and l.endswith("]"):
                        section = l[1:-1].upper()
                    elif section == "OBD" and "=" in l and not l.startswith(";"):
                        k, v = (x.strip() for x in l.split("=", 1))
                        if k.lower() == "port":
                            port = v
                        elif k.lower() == "hardware":
                            hw = v
                note(f"{obd}: [OBD] Port = {port or '(not set)'}, Hardware = {hw or '(not set)'}")
                break
            else:
                note("No OBD.INI found; EDIABAS will use its default COM port")
            if port:
                note(f"Device Manager must show the cable as {port.upper()} "
                     "(Ports (COM & LPT) -> USB Serial Port)")
    else:
        bad("EDIABAS.INI not found; EDIABAS has no interface configured"); return

    print("3. Load EDIABAS and start the server")
    try:
        edi = EB.Ediabas()
    except SystemExit as e:
        bad(str(e)); return
    ok(f"{edi.dll_name} loaded, apiInit succeeded (EDIABAS server is running)")
    note(f"export names: {edi.api_names.get('apiInit')}, {edi.api_names.get('apiJob')}")

    print("4. Talk to the car (key must be in position 2)")
    found = None
    tried = set()
    try:
        for pk, prof in PR.PROFILES.items():
            dme = PR.module_by_key(prof, "DME")
            for sgbd in dme["sgbd"]:
                if sgbd in tried:
                    continue
                tried.add(sgbd)
                t0 = time.time()
                r = edi.job(sgbd, "IDENT")
                dt = (time.time() - t0) * 1000
                if r and len(r) > 1:
                    found = (sgbd, r[1], dt, prof)
                    break
                note(f"{sgbd}: no answer ({edi.error().strip() or 'no error text'}, {dt:.0f} ms)")
            if found:
                break
        if found:
            sgbd, ident, dt, prof = found
            ok(f"Engine computer answered via {sgbd} in {dt:.0f} ms")
            for k in ("VARIANTE", "ID_SG_NR", "ID_SW_NR", "ID_DATUM", "ID_LIEFERANT"):
                if ident.get(k):
                    note(f"{k:<14} {ident[k]}")
            note(f"Profile that will be used: {prof['name']}")
            print("5. Second module (cross-check the K-bus)")
            dsc = PR.module_by_key(prof, "DSC")
            hit = False
            for sgbd in dsc["sgbd"]:
                t0 = time.time()
                r = edi.job(sgbd, "IDENT")
                if r and len(r) > 1:
                    ok(f"DSC answered via {sgbd} in {(time.time()-t0)*1000:.0f} ms"); hit = True; break
            if not hit:
                bad("DSC did not answer. Engine talks but DSC does not: usually fine for a scan, "
                    "but check the DSC file names if the full scan shows it silent too")
            print("\nConnection is good. Run:  python bmwscan.py scan")
        else:
            bad("No engine computer answered")
            note("Checklist, in order:")
            note("  - Key in position 2 (all dash lights on)? Engine off is fine.")
            note("  - Cable fully seated in the OBD port under the dash, and USB end in the laptop?")
            note("  - Device Manager: cable shows as a COM port (e.g. COM3)? Note the number.")
            note(f"  - OBD.INI [OBD] Port ({port or '?'}) matches that COM number? Latency timer set to 1 ms?")
            note("  - IFH-0018 in ~1 ms = the COM port could not be opened at all (wrong number, or in use).")
            note("  - IFH-0009 / timeout after a second or more = port opened, but no car answered.")
            note("  - INPA, ISTA, Tool32 all closed? They hold the port.")
            note("  - Does INPA itself connect right now? If not, it's cable/port config, not this tool.")
    finally:
        edi.close()


def cmd_probe(args, edi):
    """Try every plausible description file for each module and report who answers."""
    profile, forced, variant = pick_profile(args, edi)
    table = PR.PROBE.get(profile["key"], {})
    keys = [args.module.upper()] if args.module else list(table)
    installed = set(x.upper() for x in EB.Ediabas.list_sgbd()) if hasattr(edi, "api") else None
    results = {}
    print(f"Probing {len(keys)} module(s); each silent name costs a second or two.")
    for key in keys:
        cands = table.get(key, [])
        if installed is not None:
            cands = [c for c in cands if c.upper() in installed]
        hit = None
        scored = []
        for sgbd in cands:
            t0 = time.time()
            r = edi.job(sgbd, "IDENT")
            dt = (time.time() - t0) * 1000
            if r and len(r) > 1:
                ident = r[1]
                var = ident.get("VARIANTE") or ident.get("ID_MOTOR") or ident.get("ID_VARIANTE") or ""
                part = ident.get("ID_BMW_NR") or ident.get("ID_SG_NR") or ""
                if not args.deep:
                    hit = (sgbd, var, part, dt)
                    print(f"  {key:<6} {sgbd:<10} ANSWERED in {dt:.0f} ms  variant={var} part={part}")
                    break
                fs = edi.job(sgbd, "FS_LESEN") or []
                rows = [x for x in fs[1:] if x.get("F_ORT_NR") and not RP.is_empty_slot(x)]
                unknown = sum(1 for x in rows if "unbekannt" in (x.get("F_ORT_TEXT") or ""))
                scored.append((-len(rows), unknown, sgbd, var, part, dt))   # most faults read, then fewest unnamed
                print(f"  {key:<6} {sgbd:<10} answers; {len(rows)} faults, {unknown} unnamed  variant={var or '-'}")
        if args.deep and scored:
            scored.sort()
            nneg, unknown, sgbd, var, part, dt = scored[0]
            hit = (sgbd, var, part, dt)
            print(f"  {key:<6} best file: {sgbd} ({-nneg} faults, {unknown} unnamed)")
        if not hit:
            tried = ", ".join(cands) if cands else "(no candidates installed)"
            print(f"  {key:<6} silent      tried: {tried}")
        results[key] = hit
    print()
    found = {k: v[0] for k, v in results.items() if v}
    if found:
        print("Paste this into the chat so the profile can be pinned to your car:")
        print("  " + json.dumps(found))
    else:
        print("Nothing answered. If the engine answers but nothing else does, flip the")
        print("K+DCAN cable's pin 7/8 switch (or bridge pins 7 and 8) and probe again.")


def cmd_coding(args, edi):
    """Read the VIN / coding each module holds and compare them."""
    profile, forced, variant = pick_profile(args, edi)
    table = PR.CODING_JOBS.get(profile["key"], {})
    vins = {}
    print("Reading vehicle identity from each module (key in position 2) ...")
    for m in profile["modules"]:
        if m["key"] not in table:
            continue
        used = None
        for sgbd in m["sgbd"]:
            r = edi.job(sgbd, "IDENT")
            if r and len(r) > 1:
                used = sgbd
                break
        if not used:
            continue
        print(f"\n{m['name']}  ({used})")
        for job, arg in table[m["key"]]:
            r = edi.job(used, job, arg)
            if not r or len(r) < 2:
                print(f"  {job}: not supported")
                continue
            for row in r[1:]:
                for k, v in row.items():
                    if k == "JOB_STATUS" or not v:
                        continue
                    print(f"  {job}.{k:<28} {v}")
                    ku = k.upper()
                    if ("FG" in ku or "VIN" in ku or "FAHRGESTELL" in ku) and len(str(v).strip()) >= 7:
                        vins.setdefault(m["key"], str(v).strip())
    print()
    if vins:
        full = max(vins.values(), key=len)        # the longest fragment, usually the DME's full VIN
        print(f"Vehicle identification each module believes it belongs to (full VIN {full}):")
        bad = []
        for k, v in vins.items():
            # modules store different-length fragments: 17 chars, last 7, last 4
            ok = full.upper().endswith(v.upper()) and len(v) >= 4
            print(f"  {k:<6} {v:<18} {'matches' if ok else 'DOES NOT MATCH'}")
            if not ok:
                bad.append(k)
        if bad:
            print(f"MISMATCH in {', '.join(bad)}: coded to another car or never coded. "
                  "NCS Expert -> that module -> SG_CODIEREN with this car's ZCS fixes it.")
        else:
            print("All modules that report a VIN belong to this car.")
    else:
        print("No module returned a VIN-like value; paste this output and the job names will be adjusted.")


def cmd_clear(args, edi):
    """Clear fault memory on one module or all. Requires --yes."""
    profile, forced, variant = pick_profile(args, edi)
    targets = [m for m in profile["modules"]
               if args.module.lower() == "all" or m["key"] == args.module.upper()]
    if not targets:
        sys.exit(f"Unknown module '{args.module}'. Keys: {', '.join(m['key'] for m in profile['modules'])}")
    if not args.yes:
        print("This erases the stored fault memory (the history you have been reading) on:")
        for m in targets:
            print(f"  {m['key']:<6} {m['name']}")
        print("Make sure a scan of the current state is saved first (it is, if you ran `scan`).")
        print("Re-run with --yes to proceed.")
        return
    for m in targets:
        used = None
        for sgbd in m["sgbd"]:
            r = edi.job(sgbd, "IDENT")
            if r and len(r) > 1:
                used = sgbd
                break
        if not used:
            if not m["optional"]:
                print(f"  {m['key']:<6} silent, skipped")
            continue
        r = edi.job(used, "FS_LOESCHEN", "")
        if r is None:
            print(f"  {m['key']:<6} clear FAILED: {edi.error()}")
            continue
        chk = edi.job(used, "FS_LESEN", "") or []
        left = [x for x in chk[1:] if x.get("F_ORT_NR") and not RP.is_empty_slot(x)]
        print(f"  {m['key']:<6} cleared; {len(left)} fault(s) still stored"
              + (" (faults that are present right now re-store immediately)" if left else ""))
    print("\nDrive for a few days, then `scan`; the diff shows exactly what came back.")


def cmd_jobinfo(args, edi):
    """Describe jobs: comments, arguments and results (EDIABAS built-in _JOBCOMMENTS etc.)."""
    jobs = args.job if isinstance(args.job, list) else [args.job]
    for job in jobs:
        print(f"===== {args.sgbd} {job}")
        for meta in ("_JOBCOMMENTS", "_ARGUMENTS", "_RESULTS"):
            r = edi.job(args.sgbd, meta, job)
            print(f"{meta.strip('_')}:")
            if not r or len(r) < 2:
                print(f"  (none / {edi.error()})")
                continue
            for row in r[1:]:
                line = "  " + " | ".join(f"{k}={v}" for k, v in row.items() if k != "JOB_STATUS" and v)
                if line.strip():
                    print(line)
        print()


def cmd_table(args, edi):
    """Dump a table from a description file (EDIABAS built-in _TABLES / _TABLE)."""
    if not args.table:
        r = edi.job(args.sgbd, "_TABLES", "")
        if not r or len(r) < 2:
            sys.exit(f"Could not list tables: {edi.error()}")
        for row in r[1:]:
            for k, v in row.items():
                if k != "JOB_STATUS" and v:
                    print(v)
        return
    r = edi.job(args.sgbd, "_TABLE", args.table)
    if not r or len(r) < 2:
        sys.exit(f"Could not read table {args.table}: {edi.error()}")
    rows = [row for row in r[1:] if any(k != "JOB_STATUS" for k in row)]
    if not rows:
        print("(empty)")
        return
    cols = [k for k in rows[0] if k != "JOB_STATUS"]
    print("  ".join(f"{c:<20}" for c in cols))
    for row in rows:
        print("  ".join(f"{str(row.get(c, '')):<20}" for c in cols))


def _resolve_sgbd(edi, profile, key):
    m = PR.module_by_key(profile, key)
    for sgbd in m["sgbd"]:
        r = edi.job(sgbd, "IDENT")
        if r and len(r) > 1:
            return sgbd
    return None


def cmd_actuate(args, edi):
    """Run any STEUERN_* (actuation) job once. Requires --yes. Prints the result set."""
    if not args.job.upper().startswith("STEUERN"):
        sys.exit("actuate only runs STEUERN_* jobs (actuations). For reads use jobinfo/table/scan.")
    if not args.yes:
        print(f"Would run {args.job} on {args.sgbd} with arguments '{args.args}'. Re-run with --yes.")
        return
    r = edi.job(args.sgbd, args.job, args.args or "")
    if r is None:
        sys.exit(f"{args.job} failed: {edi.error()}")
    for row in r[1:]:
        print("  " + " | ".join(f"{k}={v}" for k, v in row.items() if v and not k.startswith("_TEL")))
    if len(r) < 2:
        print("  (no result rows; the job ran)")


def cmd_test_locks(args, edi):
    """Cycle the central locking from the body module while you listen at each door."""
    profile, forced, variant = pick_profile(args, edi)
    sgbd = _resolve_sgbd(edi, profile, "GM")
    if not sgbd:
        sys.exit("Body module did not answer.")
    if not args.yes:
        print("This pulses the body module's internal lock / unlock relays, which drive every door's")
        print("actuator over the shared central-locking lines. Doors will lock and unlock.")
        print("Sit inside with the key in position 2, windows up, nothing in the door openings.")
        print("Re-run with --yes to proceed.")
        return
    steps = [("MER", "UNLOCK"), ("MVR", "LOCK"), ("MER", "UNLOCK"), ("MVR", "LOCK"), ("MER", "UNLOCK")]
    pause = max(args.pause, 1.5)
    print("Watch or feel the latch of an OPEN rear door (the lock lever flicks) or the lock pin on the")
    print(f"door top. Each line below is one command; the car then sits for {pause:.0f} s before the next.")
    for ort, label in steps:
        r = edi.job(sgbd, "STEUERN_DIGITAL_GM3", f"{ort};1")
        status = (r[1].get("JOB_STATUS") if r and len(r) > 1 else None) or (edi.error() if r is None else "?")
        print(f"  {label:<7} ({ort}) -> {status}" + (f"   (try the rear door handles now)" if label == "LOCK" else ""),
              flush=True)
        time.sleep(1.5)
        edi.job(sgbd, "STEUERN_DIGITAL_GM3", f"{ort};0")
        time.sleep(pause)
    print()
    print("Reading: fronts click, rears silent on every cycle = rear actuators or the wiring to them")
    print("(the command is shared, so the body module and coding are cleared). One rear clicks and")
    print("the other does not = that door's actuator. All four click = the locks work when commanded,")
    print("and the problem is in the key-lock / switch path instead.")
    # leave the car unlocked; final step was UNLOCK


def cmd_jobs(args, edi):
    r = edi.job(args.sgbd, "_JOBS")
    if not r:
        sys.exit(f"Could not list jobs for {args.sgbd}: {edi.error()}")
    for row in r[1:]:
        if row.get("JOBNAME"):
            print(row["JOBNAME"])


# ---------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description="BMW E39/E46 deep health scan over EDIABAS")
    ap.add_argument("--mock", action="store_true", help="use canned data, no car needed")
    ap.add_argument("--fixture", help="replay a JSON fixture through the pipeline")
    ap.add_argument("--chassis", help="force a profile key (see 'profiles')")
    sub = ap.add_subparsers(dest="cmd")

    s = sub.add_parser("scan", help="full scan, write report")
    s.add_argument("--live", action="store_true", help="also read live values (engine running)")
    s.add_argument("--quick", action="store_true", help="fault memory only")

    h = sub.add_parser("health", help="the thorough one: scan --live + O2 sampling + verdict per system [+ active tests]")
    h.add_argument("--tests", nargs="?", const="", default=None,
                   help="list the active tests (plan), or run the named ones (comma-separated) with --yes")
    h.add_argument("--yes", action="store_true", help="actually run verified active tests")
    h.add_argument("--rpm", default="900", help="target rpm for the idle test")
    h.add_argument("--duty", default=None, help="duty %% for actuations that take one (defaults: icv 50, fan 60, thermostat 80, purge 30)")
    h.add_argument("--state", default="1", help="on/off state for actuations that take one")
    tr = sub.add_parser("trend", help="per-cylinder ranking across every drive log and fault counts across every scan")
    tr.add_argument("--dir", default=None)

    l = sub.add_parser("log", help="drive log of key live values")
    l.add_argument("--minutes", type=float, default=10)
    l.add_argument("--interval", type=float, default=0.5)
    l.add_argument("--modules", default="DME",
                   help="comma-separated module keys to poll while driving (default DME only; "
                        "polling the DSC keeps it in diagnostic mode with its lamps on, so add "
                        "DSC only for a stationary test)")

    d = sub.add_parser("diff", help="compare two scans (default: last two)")
    d.add_argument("files", nargs="*")

    sub.add_parser("list-sgbd", help="list module description files installed")
    j = sub.add_parser("jobs", help="list jobs a description file supports")
    j.add_argument("sgbd")
    ji = sub.add_parser("jobinfo", help="describe one job: comments, arguments, results")
    ji.add_argument("sgbd")
    ji.add_argument("job", nargs="+", help="one or more job names")
    tb = sub.add_parser("table", help="dump a table from a description file (omit name to list tables)")
    tb.add_argument("sgbd")
    tb.add_argument("table", nargs="?")
    ac = sub.add_parser("actuate", help="run one STEUERN_* job (an actuation); needs --yes")
    ac.add_argument("sgbd")
    ac.add_argument("job")
    ac.add_argument("args", nargs="?", default="", help="job arguments, e.g. 'MVR;1'")
    ac.add_argument("--yes", action="store_true")
    tl = sub.add_parser("test-locks", help="cycle central locking from the body module while you listen; needs --yes")
    tl.add_argument("--yes", action="store_true")
    tl.add_argument("--pause", type=float, default=4.0, help="seconds between commands (default 4; use 15 to try handles)")
    sub.add_parser("profiles", help="list chassis profiles")
    sub.add_parser("check", help="step-by-step cable / EDIABAS / car connection check")
    pb = sub.add_parser("probe", help="find which description files reach each module on this car")
    sub.add_parser("coding", help="read the VIN/coding each module holds; flags modules not coded to this car")
    cl = sub.add_parser("clear", help="clear fault memory on a module (DME, DSC, ...) or 'all'; needs --yes")
    cl.add_argument("module")
    cl.add_argument("--yes", action="store_true")
    pb.add_argument("module", nargs="?", help="one module key (DSC, IKE, ...) or omit for all")
    pb.add_argument("--deep", action="store_true",
                    help="try every answering file and pick the one that names the most faults")
    fx = sub.add_parser("fixture", help="convert a scan_*_raw.json into a replay fixture")
    fx.add_argument("raw")
    fx.add_argument("--out")

    args = ap.parse_args()
    if not args.cmd:
        ap.print_help()
        return

    if args.cmd == "profiles":
        for k, p in PR.PROFILES.items():
            print(f"{k:<10} {p['name']}\n           {p['verified']}")
        return
    if args.cmd == "diff":
        cmd_diff(args)
        return
    if args.cmd == "fixture":
        cmd_fixture(args)
        return
    if args.cmd == "check":
        cmd_check(args)
        return
    if args.cmd == "trend":
        cmd_trend(args)
        return
    if args.cmd == "list-sgbd":
        cls = EB.MockEdiabas if (args.mock or args.fixture) else EB.Ediabas
        print("\n".join(cls.list_sgbd()))
        return

    backend_name = "mock" if (args.mock or args.fixture) else "EDIABAS api32"
    if backend_name == "mock":
        # replays and canned runs get their own folder so they can never become the
        # diff baseline (or the repair log) of a real scan
        global REPORT_DIR
        REPORT_DIR = os.path.join(HERE, "reports", "mock")
    edi = EB.open_backend(args.mock, args.fixture)
    try:
        if args.cmd == "jobs":
            cmd_jobs(args, edi)
        elif args.cmd == "jobinfo":
            cmd_jobinfo(args, edi)
        elif args.cmd == "table":
            cmd_table(args, edi)
        elif args.cmd == "actuate":
            cmd_actuate(args, edi)
        elif args.cmd == "test-locks":
            cmd_test_locks(args, edi)
        elif args.cmd == "probe":
            cmd_probe(args, edi)
        elif args.cmd == "coding":
            cmd_coding(args, edi)
        elif args.cmd == "clear":
            cmd_clear(args, edi)
        elif args.cmd == "scan":
            cmd_scan(args, edi, backend_name)
        elif args.cmd == "log":
            cmd_log(args, edi, backend_name)
        elif args.cmd == "health":
            cmd_health(args, edi, backend_name)
    finally:
        edi.close()


if __name__ == "__main__":
    main()
