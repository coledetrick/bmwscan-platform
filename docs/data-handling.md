# Data Handling and Privacy

BMWScan Platform is local-first. Import, replay, recording, and report review work without an
account or network connection.

## What may be stored locally

Diagnostic artifacts can include VIN fragments, ECU/module serial or part numbers, fault
history, mileage, timestamps, location if a future GPS source is enabled, and raw vehicle
responses. Imports intentionally preserve raw values locally so reports remain explainable.

The user chooses where the local database and exported files live. Delete/export controls and
encrypted-at-rest storage are planned before any optional cloud sync is released.

## Rules for source control and bug reports

- Never commit real scan JSON, drive logs, reports, database files, adapter configuration,
  account tokens, or unredacted VINs.
- Use synthetic or redacted fixtures. Replace identifiers consistently so relationships in a
  capture remain testable without exposing a real vehicle.
- Share the smallest evidence set needed to reproduce an issue, and remove location, timestamps,
  mileage, registration data, and repair notes unless they are essential.
- Cloud sync, crash reporting, and telemetry remain disabled unless the user explicitly enables
  them. No cloud implementation may silently upload raw vehicle data.

## Export guidance

Before sending a report to a mechanic, collaborator, or issue tracker, review its VIN, module
identities, timestamps, repair notes, and location-derived data. Prefer a redacted export when
the recipient does not need that information.
