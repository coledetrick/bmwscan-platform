# Local Data Operations

BMWScan Platform keeps session data on the local machine. The desktop application currently
uses a SQLite database named `bmwscan.db` in the local BMWScan Platform data folder.

## Backup

1. Close BMWScan Platform so no recording or database write is in progress.
2. Run the Windows backup script from the repository root:

   ```powershell
   .\scripts\Backup-LocalData.ps1
   ```

3. Copy the created backup to storage you control. A backup can include VIN fragments, ECU
   identities, fault history, mileage, timestamps, and repair notes; protect it accordingly.

The script copies the database only after confirming the application is closed. It does not
upload anything and does not delete local data.

## Restore

Restore is intentionally manual until the desktop app provides a verified restore workflow.
Close the application, preserve a copy of the current database, then replace it with a backup
only when you understand the backup's origin and date. Never overwrite the only copy of a
current diagnostic session.

## Portable sharing

Do not share the database file as a default. Prefer a purpose-built, redacted session archive;
see the [archive format](session-archive-format.md) for its privacy defaults and integrity
limits. Before sharing any diagnostic artifact, follow the [data-handling guidance](data-handling.md):
review VINs, module identities, timestamps, mileage, locations, repair notes, and raw responses.

## Corruption or failed import

Keep the original artifact unchanged. Import errors should be captured with the file name and
error message, then reproduced using a redacted copy. Do not edit raw JSON/CSV in place: make a
separate redacted fixture for troubleshooting.
