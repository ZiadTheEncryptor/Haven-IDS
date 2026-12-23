# Install only in a trusted owner checkout. Never write into a parent repository.
$ErrorActionPreference = 'Stop'
Push-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
try {
    if (!(Test-Path -LiteralPath 'AGENTS.local.md')) { return }
    if (!(Test-Path -LiteralPath '.git') -or !(Get-Command git -ErrorAction SilentlyContinue)) {
        Write-Warning 'Haven: use a Git clone to enable the handoff check.'
        return
    }
    $customPath = git config --get core.hooksPath
    if ($LASTEXITCODE -eq 0) {
        Write-Warning 'Haven: custom hooks path preserved. Integrate tools/check-handoff.sh manually.'
        return
    }
    if ($LASTEXITCODE -ne 1) { throw 'Cannot check Git configuration.' }
    $hook = git rev-parse --git-path hooks/pre-commit
    if ($LASTEXITCODE -ne 0) { throw 'Invalid Git checkout.' }
    $source = Join-Path $PSScriptRoot 'check-handoff.sh'
    if (Test-Path -LiteralPath $hook) {
        if ((Get-FileHash -LiteralPath $hook).Hash -ne (Get-FileHash -LiteralPath $source).Hash) {
            Write-Warning 'Haven: pre-commit already exists. Integrate tools/check-handoff.sh manually.'
        }
        return
    }
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $hook) | Out-Null
    [IO.File]::Copy($source, $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($hook), $false)
    if ($IsLinux -or $IsMacOS) { chmod +x $hook }
    Write-Host 'Haven handoff check installed.'
} finally {
    Pop-Location
}
