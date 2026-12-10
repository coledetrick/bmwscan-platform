# Vehicle Validation and Implementation Plan

## Principle

Build the product offline; validate vehicle behavior in narrow, read-only stages. A profile,
job, signal, unit, or rule becomes *verified* only after its captured evidence is saved as a
replay fixture and passes regression tests. Do not use clear, coding, actuation, adaptation,
or flashing commands during the discovery stages.

## Work we can complete now, without a car

### Milestone 1 — local data foundation

1. Implement importers for the current scanner's raw JSON, drive-log CSV, and text reports.
2. Add a fixture-replay diagnostic backend and deterministic simulated backends.
3. Persist vehicle, ECU, module, session, channel, sample, DTC, and repair-history records in
   the local database with schema migrations.
4. Build a session library and report viewer in the desktop application.
5. Establish unit/integration tests and test fixtures for every existing E39/MS43 capture.

### Milestone 2 — logging experience

1. Build channel catalogues, units, signal-quality states, and selectable signal sets.
2. Implement recording sessions, playback, annotations, markers, filters, charts, and export.
3. Add comparison views for two sessions, two scans, and before/after repair evidence.
4. Build dashboard layouts around replay data so UI decisions do not wait for a connected car.

### Milestone 3 — adapter integration

1. Wrap the current EDIABAS code behind the new `DiagnosticBackend` contract.
2. Add connection diagnostics: Windows/Python bitness, DLL discovery, OBD configuration, cable
   port, ECU identity, and a visible adapter/ECU capability report.
3. Enforce a read-only command allowlist in the first live adapter release.
4. Add cancellation, timeout, reconnect, and raw request/response capture behavior.

### Milestone 4 — release discipline

1. Add Windows build/packaging automation and a reproducible development environment.
2. Add database backup/restore and portable session archives.
3. Add privacy controls for VIN, location, timestamps, and exports.
4. Add a release checklist, compatibility matrix, and known-limitations screen.

## Before connecting to any car

- Use a reliable laptop power source; for long sessions, connect a stable vehicle battery
  maintainer appropriate for the vehicle.
- Confirm the cable/interface works in INPA first and use the same USB port thereafter.
- Capture the installed EDIABAS version, Python bitness, adapter type, driver version, COM port,
  and current EDIABAS/OBD configuration.
- Close competing diagnostic applications before a session.
- Treat every first pass as read-only. Do not clear faults merely to test the software.
- Preserve original outputs unchanged. Create a copy/redacted export before sharing data.

## On-car validation sequence

Run one sequence per vehicle, in this order. The commands below refer to the legacy scanner
until the new desktop adapter reaches feature parity.

### Stage A — connection and identity

1. Record vehicle/chassis, engine/ECU family, transmission type, mileage, and interface details
   in a local vehicle record.
2. Run `check` and retain the complete console output.
3. Run the desktop application's connection/ECU auto-detection and save its capability report.
4. Run `list-sgbd` and save the installed SGBD list.
5. Run `profiles`; record what is marked verified, discovery-only, or unsupported.

**Exit criterion:** the application can distinguish an adapter/configuration failure from an
engine ECU response and saves the result without modifying the vehicle.

### Stage B — module discovery

1. Run `probe --deep` once per module that is silent or ambiguous; do not assume a profile's
   candidate module file is correct.
2. Save the output and discovered SGBD names.
3. Run `jobs <SGBD>` for every responding engine, chassis, body, and safety module.
4. Run `jobinfo <SGBD> <JOB>` for identity, faults, shadow memory, and proposed live-data jobs.

**Exit criterion:** the profile contains only observed module/job capabilities for this ECU and
vehicle data set. Unknown jobs remain hidden or labelled unverified.

### Stage C — read-only scan evidence

1. With key position 2 and engine off, run `scan --quick`; retain text and raw JSON output.
2. Run the deep scan only after the quick scan completes cleanly; retain both outputs.
3. Inspect raw fields, units, fault representations, and module response times.
4. Replay those outputs through the offline platform and compare its visible results against the
legacy report.

**Exit criterion:** replay and live scan produce equivalent module inventory, DTC count, raw
fault evidence, and clear distinction between optional/silent/error modules.

### Stage D — live-value and logging evidence

1. Warm the engine normally. Park safely with ventilation, parking brake, and no moving-work
   around the vehicle.
2. Run a short stationary live scan and retain raw JSON, units, and unsupported-field list.
3. Capture a short, read-only idle recording, then a normal drive recording only when safe and
   legal to do so.
4. Log sample rate, gaps, connection interruptions, module side effects, and any warning lamps.
5. Replay the captures in the desktop UI; verify channel mapping, units, timestamps, charts, and
   exported data.

**Exit criterion:** every displayed live channel has observed fields/units and a declared
verification state; sample gaps and unsupported values are visible rather than fabricated.

## Profile-specific evidence needed

| Profile | Minimum evidence before enabling verified support |
|---|---|
| E39 / MS43 | Existing captures plus repeat connection/discovery/scan/live replay through the new adapter. |
| E46 / MS43 | ECU identity, module inventory, SGBD/job lists, quick/deep scan raw JSON, stationary live capture, and drive log. Do not reuse E39 body-module assumptions without evidence. |
| E46 / MS45 | All E46/MS43 evidence plus MS45-specific engine job/result fields, units, readiness/fault formats, and a range of operating captures. Do not map MS43 live-data semantics to MS45 by name alone. |

## Advancement gates

| Capability | Required evidence |
|---|---|
| Read-only scan | Captured identity + module/job discovery + replay test. |
| Live dashboard/logging | Observed field, unit, rate, failure behavior, and fixture-backed test. |
| Findings/alerts | Explainable rule, baseline source, false-positive review, and fixture coverage. |
| Actuation | Exact job/arguments, manufacturer-safe conditions, time limit, cancel/restore behavior, and controlled real-car validation. |
| Clear/adaptation/coding | Pre-state backup, confirmation UX, readback/verification, recovery plan, and audit trail. |
| Flashing | Separate product safety review, supported hardware, charger/voltage interlocks, package validation, and documented recovery procedure. |

## Deliverables from every connected-car session

- Environment/capability report.
- Original raw scan and readable report.
- SGBD and job-list outputs.
- Raw live capture(s) and drive logs.
- Notes on vehicle state, symptoms, adapter behavior, and observed side effects.
- A redacted replay fixture committed with a test before new behavior is marked verified.
