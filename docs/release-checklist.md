# Release Checklist

## Before release

- [ ] All offline tests pass on supported Python versions.
- [ ] A clean environment can install the base package and launch the documented command path.
- [ ] Database/session schema migrations and imports have forward/backward safety review.
- [ ] Replay fixtures cover supported profile behavior and common connection failures.
- [ ] Version, changelog/release notes, known limitations, and supported hardware matrix are current.
- [ ] No local databases, logs, VINs, tokens, private paths, or generated artifacts are included.
- [ ] Installer/update/rollback behavior is documented for Windows builds.

## Additional gate for vehicle-facing releases

- [ ] A supported adapter and relevant vehicle profile passed a controlled read-only validation.
- [ ] The UI accurately labels discovery-only and unverified behavior.
- [ ] Connection loss, ignition-off, unsupported job, and malformed response paths were tested.
- [ ] Any write-capable feature completed its separate safety gate and has a documented recovery plan.

## After release

- [ ] Tag the source commit and attach signed/hashed artifacts when packaging is available.
- [ ] Archive the validation evidence and issue tracker links.
- [ ] Review crash/error reports only where the user has opted in.
