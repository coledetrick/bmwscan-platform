# Security Policy

## Reporting a vulnerability

Do not disclose security-sensitive issues in a public GitHub issue. Contact the repository
owner privately with a concise reproduction, impact, affected version, and suggested mitigation.
Examples include credential exposure, unsafe remote access, unprotected local APIs, arbitrary
code execution, unauthorized diagnostic writes, and privacy leaks in recordings or exports.

## Security posture

- Diagnostics are local-first and read-only by default.
- Cloud synchronization is opt-in; no secrets, tokens, VINs, or raw vehicle logs belong in Git.
- Future write operations require explicit local confirmation, audit logging, compatibility
  checks, and recovery planning.
- Dependencies and GitHub Actions are reviewed through CI and monthly Dependabot updates.
