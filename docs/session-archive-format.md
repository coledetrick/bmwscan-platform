# Session Archive Format

BMWScan Platform session archives are local JSON files with the recommended extension
`.bmwscan.json`. They make recordings portable without a cloud account.

## Envelope

```json
{
  "format": "bmwscan-platform.session-archive",
  "version": 1,
  "created_at": "ISO-8601 timestamp",
  "privacy": {
    "sensitive_data_included": false,
    "redacted_fields": ["metadata.vin"]
  },
  "integrity": {
    "algorithm": "sha256",
    "session_sha256": "hex SHA-256 of canonical session JSON"
  },
  "session": { "...": "portable RecordingSession payload" }
}
```

Canonical JSON uses UTF-8, sorted object keys, and compact separators. The checksum covers
the `session` object, so a modified sample, timestamp, note, or raw diagnostic field is
rejected during import.

The SHA-256 checksum detects accidental corruption and unsynchronized edits; it is **not** a
digital signature. Someone who can rewrite an archive can also recalculate its checksum. Do not
treat an archive as proof of origin until a future signed-export design is implemented.

## Privacy defaults

Exports redact recognised identifier/location key names by default, including VIN/FG number,
vehicle ID, licence/plate, and GPS/latitude/longitude values. The archive records each
redacted field path. Use the explicit `include_sensitive=True` export option only when a full
private archive is needed; do not publish that archive.

Other raw metadata is retained to make offline replay and troubleshooting reproducible.
Archive schema versions are checked on import rather than silently guessed.
