# Botfarm Windows installer.
# Run from an elevated PowerShell: Set-ExecutionPolicy Bypass -Scope Process -Force; .\deploy\install.ps1

$ErrorActionPreference = "Stop"

$RepoUrl   = "https://github.com/Ares-creator-co/botfarm.git"
$InstallDir = "C:\botfarm"
$LogsDir   = "$InstallDir\data\logs"
$PythonVer = "3.12"
$OllamaUrl = "https://ollama.com/download/windows"

function Test-Admin {
    $id = [Security.Principal.WindowsIdentity]::GetCurrent()
    (New-Object Security.Principal.WindowsPrincipal($id)).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}
if (-not (Test-Admin)) {
    throw "Run this script from an elevated (Administrator) PowerShell."
}

# 1. Git (required for clone/pull)
if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    winget install --id Git.Git -e --accept-source-agreements --accept-package-agreements
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [Environment]::GetEnvironmentVariable("Path", "User")
}

# 2. Python 3.12 (winget) if missing
$pyExe = $null
foreach ($c in @("py", "python")) {
    $cmd = Get-Command $c -ErrorAction SilentlyContinue
    if ($cmd) {
        $v = & $cmd.Source -c "import sys; print(sys.version_info[:2])" 2>$null
        if ($v -match "3, 12") { $pyExe = $cmd.Source; break }
    }
}
if (-not $pyExe) {
    winget install --id Python.Python.3.12 -e --accept-source-agreements --accept-package-agreements
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [Environment]::GetEnvironmentVariable("Path", "User")
    $pyExe = (Get-Command python).Source
}

# 3. Clone or update the repo
if (-not (Test-Path "$InstallDir\.git")) {
    git clone $RepoUrl $InstallDir
} else {
    Push-Location $InstallDir
    git pull --ff-only
    Pop-Location
}

# 4. venv + requirements
Push-Location $InstallDir
& $pyExe -m venv venv
.\venv\Scripts\python -m pip install --upgrade pip
.\venv\Scripts\python -m pip install -r requirements.txt
Pop-Location

# 5. Data directories
New-Item -ItemType Directory -Force -Path $LogsDir | Out-Null
foreach ($d in @("data", "data\logs")) {
    New-Item -ItemType Directory -Force -Path (Join-Path $InstallDir $d) | Out-Null
}

# 6. Ollama + gemma3:27b (16GB VRAM is fine for Q4 27B)
if (-not (Get-Command ollama -ErrorAction SilentlyContinue)) {
    $installer = "$env:TEMP\OllamaSetup.exe"
    Invoke-WebRequest -Uri $OllamaUrl -OutFile $installer
    Start-Process -FilePath $installer -ArgumentList "/silent" -Wait
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [Environment]::GetEnvironmentVariable("Path", "User")
}
ollama pull gemma3:27b

# 7. Firewall rules (inbound, private profile)
foreach ($rule in @(
    @{ Name = "botfarm-dashboard"; Port = "8000" },
    @{ Name = "botfarm-octo-local"; Port = "58888" },
    @{ Name = "botfarm-cdp"; Port = "9222-9232" }
)) {
    New-NetFirewallRule -DisplayName $rule.Name -Direction Inbound -Protocol TCP `
        -LocalPort $rule.Port -Action Allow -Profile Private | Out-Null
}

# 8. Copy wrapper scripts into place and register scheduled tasks (SYSTEM, at startup, restart on failure)
Copy-Item "$InstallDir\deploy\run-farm.cmd"  "$InstallDir\run-farm.cmd"  -Force
Copy-Item "$InstallDir\deploy\run-server.cmd" "$InstallDir\run-server.cmd" -Force

schtasks /Create /F /TN "BotfarmFarm" /TR "C:\botfarm\run-farm.cmd" /SC ONSTART /RU SYSTEM /RL HIGHEST
schtasks /Create /F /TN "BotfarmServer" /TR "C:\botfarm\run-server.cmd" /SC ONSTART /RU SYSTEM /RL HIGHEST

# Start both now so a reboot isn't needed for first run.
schtasks /Run /TN "BotfarmFarm"
schtasks /Run /TN "BotfarmServer"

Write-Host "Install complete. Dashboard: http://localhost:8000"
Write-Host "Remaining manual steps: see deploy\README-WINDOWS.md (Octo Browser sign-in, Tailscale)."
