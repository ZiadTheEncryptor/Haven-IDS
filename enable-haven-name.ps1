# Run from an elevated Windows PowerShell window on the PC running Docker.
#Requires -RunAsAdministrator
$ErrorActionPreference = 'Stop'
$hostsFile = Join-Path $env:SystemRoot 'System32\drivers\etc\hosts'
$entries = Get-Content -LiteralPath $hostsFile | ForEach-Object {
    $fields = (($_ -split '#',2)[0].Trim() -split '\s+')
    if ($fields -contains 'haven.local') { $fields[0] }
}
if ($entries -and ($entries | Where-Object { $_ -ne '127.0.0.1' })) {
    throw 'Another address already uses haven.local. No changes made.'
}
if (!$entries) {
    Add-Content -LiteralPath $hostsFile -Encoding ASCII -Value "`r`n127.0.0.1 haven.local # Haven dashboard"
}
