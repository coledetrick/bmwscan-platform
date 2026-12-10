# Product Roadmap

This roadmap prioritizes trustworthy diagnostics over feature count. A capability is not
labelled verified until it has evidence from the relevant car, ECU, and EDIABAS data set.

## Foundation — now

- [x] Preserve the existing scanner as a compatibility reference.
- [x] Modular domain, application, infrastructure, and desktop boundaries.
- [x] Local SQLite recording-session store and automated tests.
- [x] Native desktop shell with explicit offline/read-only state.
- [x] Windows EDIABAS runtime, OBD-port, and read-only engine-identity detection.
- [x] E39/MS43 base profile plus E46/MS43 and E46/MS45 discovery profiles.

## Offline workflow and replay

- [ ] Import existing raw scan JSON, CSV drive logs, reports, and fixtures into the local database.
- [ ] Fixture-replay backend that drives the desktop UI without a vehicle connected.
- [ ] Session library with tags, notes, repair history, search, and vehicle association.
- [ ] Report viewer with fault details, raw evidence, and source/verification labels.
- [ ] Export portable session packages and human-readable PDF/CSV reports.
- [ ] Regression fixtures and snapshot tests for reports, profile detection, and data migrations.

## Live diagnostics and recording

- [ ] Migrate the EDIABAS bridge behind the new diagnostic-backend interface.
- [ ] Connection health screen: Python/DLL bitness, cable/configuration, OBD port, and ECU response.
- [ ] Capability discovery that stores actual module, job, result-field, and unit information per vehicle.
- [ ] Configurable live signal sets with sampling rate, polling budget, and dropped-sample visibility.
- [ ] Modern log workspace: live charts, gauges, event markers, multi-signal overlays, and playback.
- [ ] Compare recordings, flag threshold breaches, and correlate faults with captured signals.
- [ ] Read-only scan mode as the default; require a deliberate, visible confirmation flow for any future actuation.

## Production-grade diagnostic coverage

- [ ] Standard OBD-II services: readiness, DTCs, freeze-frame data, VIN/calibration identity, live PIDs, mode 6 results, and emissions-report export.
- [ ] BMW/EDIABAS services: complete module inventory, identification, fault/shadow memory, job metadata, coding status, and versioned SGBD capability maps.
- [ ] Protocol abstraction for K-line/KWP, CAN, UDS, DoIP, ENET, J2534 pass-through, and replay/simulation adapters.
- [ ] Adapter manager that identifies interface type, firmware, transport, bus speed, latency, and supported protocol features.
- [ ] Per-module dashboards for DTCs, live values, identification, coding state, and supported functions.
- [ ] Fault workflow: read, preserve evidence, clear only after confirmation, re-read, and produce a before/after audit trail.

## Production-grade logging and analysis

- [ ] Channel catalogue with units, scaling, validity, rate limit, source ECU, verification level, and aliases.
- [ ] Configurable dashboards: gauges, tables, strip charts, XY plots, histogram views, and per-channel alarm bands.
- [ ] High-rate data acquisition with timestamps, monotonic clock checks, polling health, bus utilization, and dropped-sample accounting.
- [ ] Recording triggers: manual marker, ignition/engine state, RPM/load threshold, DTC event, geofence, elapsed time, or signal expression.
- [ ] Derived channels and math: rolling averages, min/max, rate of change, unit conversion, smoothing, and user-defined formulas.
- [ ] Playback workspace with synchronized charts, cursors, annotations, event markers, comparison overlays, and shareable exports.
- [ ] CSV, JSON, MDF4/ASAM-compatible export evaluation, plus stable portable archive packages with checksums and schema versioning.
- [ ] Privacy-aware location logging: GPS is off by default; exports can redact route, VIN, and timestamps.

## Controlled write operations

Read-only diagnostics ship first. Every write-capable tier needs its own implementation,
hardware validation, audit trail, and recovery test before being exposed.

- [ ] **Actuation:** safe component tests with prerequisites, time limits, cancel/restore behavior, and clear operator warnings.
- [ ] **Adaptations/service functions:** capture pre-state, show exact effects, verify result, and log the complete request/response trail.
- [ ] **Coding/configuration:** compatibility validation, complete backup, diff preview, authenticated confirmation, post-write readback, and rollback where supported.
- [ ] **Programming/flashing:** separate protected workflow with stable power/charger checks, battery-voltage monitoring, hardware allowlist, signed package validation, resumability where the ECU supports it, and recovery guidance.
- [ ] No remote, unattended, or cloud-initiated coding/flashing. A person must be physically present and explicitly authorize each session.

## Reliability, safety, and trust

- [ ] Connection state machine with cancellation, retry/backoff, reconnection, and clear distinction between vehicle silence and adapter failure.
- [ ] Immutable diagnostic audit log: operator, adapter, profile, software version, action, preconditions, raw request/response, and result.
- [ ] Automatic session recovery after app, laptop, cable, or ignition interruption.
- [ ] Write-operation interlocks: profile confidence, voltage/charger status, ignition state, bus health, supported ECU version, and required backups.
- [ ] Signal-quality flags for stale, unavailable, out-of-range, estimated, and unverified values.
- [ ] Reproducible release builds, dependency locking, software-bill-of-material generation, signed installers, and update rollback.
- [ ] Crash reports and optional anonymized telemetry, with local review and consent before upload.

## Vehicle coverage and verification

- [ ] E39/MS43: turn existing field/job evidence into versioned capability records and replay tests.
- [ ] E46/MS43: collect module discovery, job lists, and raw live captures before enabling verified views.
- [ ] E46/MS45: capture a real MS45 identity, module inventory, job list, field names, units, and sample recordings.
- [ ] Separate ECU-specific signals from chassis/body-module profiles.
- [ ] Record data-set, ECU software version, and interface information with each discovery session.
- [ ] Add profile compatibility warnings instead of silently falling back to a similar ECU.

## Diagnostics intelligence

- [ ] Versioned fault knowledge base with citations, confidence, and user repair outcomes.
- [ ] Normal-range/baseline manager scoped by ECU, climate, engine state, and measurement units.
- [ ] Trend analysis for misfire balance, cooling, fuel trims, charging voltage, and sensor response.
- [ ] Repair timeline: log parts, labor notes, mileage, verification scans, and before/after comparisons.
- [ ] Explainable findings only: every alert links to its raw inputs, rules, and confidence.

## Desktop product quality

- [ ] Navigation for Dashboard, Live, Sessions, Diagnostics, Vehicles, and Settings.
- [ ] Vehicle garage: VIN handling, ECU inventory, configuration, and privacy controls.
- [ ] Background recording worker with clean shutdown/recovery after cable disconnects.
- [ ] Installer/package build for Windows, signed releases, and automated update checks.
- [ ] Accessibility, keyboard navigation, high-DPI support, and a stable dark workshop theme.

## Engineering platform and extensibility

- [ ] Plug-in SDK for adapters, vehicle profiles, signal definitions, report templates, and analysis rules.
- [ ] Versioned local database migrations, backup/restore, import validation, and forward-compatible session schemas.
- [ ] Public local API for advanced dashboards or automation, protected by explicit user enablement and authentication.
- [ ] Hardware-in-the-loop simulator and recorded-bus/fixture replay for every supported profile.
- [ ] Automated unit, integration, contract, UI, migration, performance, and fault-injection test suites.
- [ ] Continuous integration for Windows builds and signed-release artifacts.
- [ ] Documentation portal: supported hardware, setup, safety limits, diagnostic methodology, and profile verification status.

## Product and legal readiness

- [ ] Define supported adapters and obtain/document required driver, SDK, and redistribution rights.
- [ ] Confirm licensing and redistribution rights for EDIABAS-related data, OEM descriptions, and third-party protocol libraries.
- [ ] Privacy policy, terms, export/delete controls, and incident-response process before cloud accounts are offered.
- [ ] Supportable version policy for Windows, Python/runtime dependencies, adapters, ECUs, and vehicle profiles.
- [ ] Clear disclaimers and in-app boundaries: diagnostic guidance is evidence, not a substitute for safe repair practice or manufacturer procedures.

## Cloud — optional and opt-in

- [ ] Export/sync queue that works offline and never blocks local diagnostics.
- [ ] End-to-end encrypted session packages with customer-controlled consent.
- [ ] Account/device management, retention policy, export, and permanent deletion controls.
- [ ] Private sharing of selected reports or sessions with a mechanic or collaborator.
- [ ] Cross-device review and fleet-style views only after the local workflow is solid.

Cloud will not include remote coding, remote fault clearing, or remote actuation in the first
scope. Those operations have materially different safety, authentication, and audit needs.

## Definition of done for a new vehicle profile

1. Identity and installed-module discovery captured from the vehicle.
2. EDIABAS job lists and result fields saved as a fixture.
3. Units and field meaning checked against known conditions or documentation.
4. Replay tests cover expected results and failure/disconnect behavior.
5. UI labels show the verification level and unsupported capabilities clearly.
