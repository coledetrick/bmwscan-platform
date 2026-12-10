# Contributing

## Safety and scope

Treat all vehicle-facing code as safety-sensitive. New work must default to read-only behavior.
Do not add fault clearing, actuation, adaptation, coding, or flashing unless its dedicated
safety gate in `docs/vehicle-validation-plan.md` has been satisfied.

Never commit real VINs, registration data, locations, credentials, raw customer logs, or
unredacted vehicle captures. Add a synthetic or redacted fixture with a test instead.

## Development workflow

1. Create a focused branch from `main`.
2. Run `./scripts/setup-dev.sh` once, then `make test` before each commit.
3. Add or update tests for behavior changes. Fixture imports and profile detection need both
   success and failure/disconnect cases.
4. Keep boundaries intact: `core` cannot depend on UI, storage, EDIABAS, or cloud SDKs.
5. Update documentation and the profile verification state when behavior changes.

## Pull-request checklist

- [ ] Read-only behavior is preserved or a reviewed safety gate covers the new write operation.
- [ ] Tests pass offline with no vehicle, cable, or network dependency.
- [ ] User-visible units, uncertainty, and verification status are accurate.
- [ ] No private vehicle, account, network, or credential data appears in the change.
- [ ] Migration, compatibility, rollback, and failure behavior were considered.
