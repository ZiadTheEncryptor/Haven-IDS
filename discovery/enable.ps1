$ErrorActionPreference='Stop'
$exe=Join-Path $PSScriptRoot 'HavenNearby.exe'
$source=Join-Path $PSScriptRoot 'HavenNearby.cs'
$compiler=Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
& $compiler /nologo /target:winexe /r:System.Web.Extensions.dll "/out:$exe" $source
if($LASTEXITCODE){throw 'Build failed'}
$path=Join-Path ([Environment]::GetFolderPath('Startup')) 'Haven WiFi.lnk'
$link=(New-Object -ComObject WScript.Shell).CreateShortcut($path)
$link.TargetPath=$exe
$link.WorkingDirectory=$PSScriptRoot
$link.Description='Receive supported Wi-Fi service announcements for Haven'
$link.Save()
Start-Process -FilePath $exe -WindowStyle Hidden
