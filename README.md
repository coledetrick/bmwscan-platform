# BMWScan Platform

The next-generation, modular home for BMW diagnostics and vehicle logging.

`legacy/` preserves the currently working EDIABAS scanner unchanged. New work belongs in
`src/bmwscan_platform/`, where the application is separated into:

- `core`: vendor-neutral data models and backend interfaces.
- `application`: use cases such as recording and replaying a session.
- `infrastructure`: local SQLite persistence; future EDIABAS and cloud adapters.
- `desktop`: a native Windows PySide6 UI.

## Safe development without a car

The platform is designed to run from replay fixtures and simulated backends. MS45 support
starts in discovery mode: it may record what the vehicle reports, but cannot present guessed
signals or execute actuations as verified.

See the [feature roadmap](docs/roadmap.md) for planned offline, live-logging, vehicle-profile,
desktop, and optional cloud work.

See the [vehicle validation plan](docs/vehicle-validation-plan.md) for the offline milestones
and read-only evidence required before enabling connected-car capabilities.

## Run it during development

Every code change is picked up when you stop and re-run the app; editable installation
means no rebuild or reinstall is needed.

### WSL / Linux (with WSLg for the UI)

One-time setup:

```bash
sudo apt install python3-pip python3-venv
./scripts/setup-dev.sh
```

Start or refresh after any change:

```bash
./scripts/run-dev.sh
```

Run the automated checks:

```bash
make test
```

### Native Windows (required for cable and EDIABAS detection)

Keep a Windows-side checkout (recommended) and run in PowerShell:

```powershell
.\scripts\Setup-Windows.ps1   # once, and again only after dependency changes
.\scripts\Run-Windows.ps1     # whenever you want to refresh/restart
```

For day-to-day work, use Git and clone the project under a Windows path such as
`C:\Users\<you>\Documents\BMWScan Platform`. This avoids editing/running a Windows app across
the WSL filesystem boundary and makes future updates a simple `git pull` followed by
`Run-Windows.ps1`.

## Cloud direction

Cloud is an optional sync adapter, never a requirement for scanning a vehicle. A future
service receives encrypted session packages, maintains device/session metadata, and supports
opt-in backup, sharing, cross-device review, and fleet views. Raw VINs and diagnostic data
remain local by default.
