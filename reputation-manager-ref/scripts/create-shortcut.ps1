# Creates the "Monster" desktop shortcut plus Start-menu entry.
# Run once (or via Start.vbs); afterwards the app opens with one double-click.
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$launcher = Join-Path $root 'Start.vbs'
$electron = Join-Path $root 'node_modules\electron\dist\electron.exe'

if (-not (Test-Path $electron)) {
  Write-Host 'Electron is not installed yet. Running npm install first…' -ForegroundColor Yellow
  Push-Location $root
  npm install
  Pop-Location
}

$shell = New-Object -ComObject WScript.Shell
$targets = @(
  [Environment]::GetFolderPath('Desktop'),
  (Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs')
)

foreach ($dir in $targets) {
  $lnk = $shell.CreateShortcut((Join-Path $dir 'Monster.lnk'))
  $lnk.TargetPath = 'wscript.exe'
  $lnk.Arguments = '"' + $launcher + '"'
  $lnk.WorkingDirectory = $root
  $lnk.Description = 'Monster — local review campaign desk'
  $icon = Join-Path $root 'build\icon.ico'
  if (Test-Path $icon) { $lnk.IconLocation = $icon }
  $lnk.Save()
}

Write-Host ''
Write-Host 'Done. "Monster" is now on your desktop and in the Start menu.' -ForegroundColor Green
Write-Host 'Double-click it to open the app (no command line involved).'
Write-Host ''
if ($args[0] -ne '-auto') { Read-Host 'Press Enter to close' }
