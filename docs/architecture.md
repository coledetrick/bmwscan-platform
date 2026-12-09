# Architecture

## Boundaries

```text
PySide6 desktop / future web client
              |
        application use cases
              |
      core models + contracts
          /             \
EDIABAS adapter     SQLite repository -> optional cloud sync adapter
```

The core must not import PySide6, SQLite, EDIABAS, or cloud SDKs. This is what lets
the same session model drive a Windows desktop UI now and a future mobile/web UI later.

## Connection and ECU autodetection

On Windows the EDIABAS detector validates the local runtime (`api32.dll` / `api64.dll`),
reads the configured OBD port, then sends only `IDENT` to `D_MOTOR`, `MS430DS0`, and
`MS450DS0`. It maps an MS45 response only to the E46/MS45 discovery profile. An MS43
response remains intentionally ambiguous between E39 and E46 until body-module discovery
has enough evidence to resolve the chassis. Detection performs no fault clearing, coding,
or actuation.

## Cloud principles

- Local-first: vehicle work, recordings, and reports stay usable offline.
- Explicit opt-in: no VIN, fault, or location data leaves the laptop by default.
- Immutable session payloads: sync uploads session packages and conflict handling is simple.
- End-to-end protection: encrypt data in transit and at rest; keep account identity separate
  from vehicle data; support export and permanent deletion.
- No remote vehicle control in the first cloud scope. Remote actuation raises safety and
  authentication requirements and is intentionally out of scope.

## First cloud API shape

`POST /v1/sessions` uploads an encrypted, versioned recording package.
`GET /v1/sessions` lists metadata only.
`GET /v1/sessions/{id}` retrieves a package the owner is authorized to decrypt.

Authentication, tenancy, retention, and encryption-key ownership are product decisions to
make before implementation; the desktop app does not depend on them.
