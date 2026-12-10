param(
    [string]$DataDirectory = (Join-Path $env:USERPROFILE "BMWScan Platform"),
    [string]$BackupDirectory = (Join-Path $env:USERPROFILE "BMWScan Platform Backups")
)

$ErrorActionPreference = "Stop"
$database = Join-Path $DataDirectory "bmwscan.db"

if (-not (Test-Path -LiteralPath $database -PathType Leaf)) {
    throw "No local database was found at $database. Close BMWScan Platform, confirm the data directory, and try again."
}

$confirmation = Read-Host "Confirm BMWScan Platform is closed before copying its database (type YES)"
if ($confirmation -cne "YES") {
    throw "Backup cancelled. Close BMWScan Platform, then run this script again."
}

New-Item -ItemType Directory -Path $BackupDirectory -Force | Out-Null
$stamp = Get-Date -Format "yyyy-MM-dd_HH-mm-ss"
$destination = Join-Path $BackupDirectory "bmwscan_$stamp.db"

# SQLite hot backups need a dedicated backup API. This guarded copy is for an application that
# the operator has confirmed is closed; it deliberately does not pretend live copying is safe.
Copy-Item -LiteralPath $database -Destination $destination -ErrorAction Stop
Write-Host "Local backup created: $destination"
Write-Host "Keep this file private; it may contain vehicle and diagnostic history."
