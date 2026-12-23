$ErrorActionPreference = 'Stop'
& "$PSScriptRoot/tools/install-handoff.ps1"
if (Test-Path .env) { throw '.env already exists' }
Get-Content .env.example | ForEach-Object {
    if ($_ -match '^(ADMIN_PASSWORD|VIEWER_PASSWORD|GRAFANA_PASSWORD|METRICS_KEY|MQTT_PASSWORD)=$') {
        $bytes = New-Object byte[] 24
        [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
        $_ + [BitConverter]::ToString($bytes).Replace('-', '')
    } else { $_ }
} | Set-Content .env -Encoding ascii
