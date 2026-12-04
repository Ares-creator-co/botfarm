# Runs Claude Code with exactly the settings VS Code uses, and shows which model answered.
Set-Location $PSScriptRoot
$s = Get-Content "$env:APPDATA\Code\User\settings.json" -Raw | ConvertFrom-Json
foreach ($v in $s.'claudeCode.environmentVariables') { Set-Item "env:$($v.name)" $v.value }
$bin = Get-ChildItem "$env:USERPROFILE\.vscode\extensions" -Recurse -Filter claude.exe |
  Where-Object FullName -like '*anthropic.claude-code-*' | Sort-Object LastWriteTime | Select-Object -Last 1 -ExpandProperty FullName

Write-Host "Endpoint : $env:ANTHROPIC_BASE_URL" -ForegroundColor Cyan
Write-Host "Asking Claude Code in VS Code mode..." -ForegroundColor Cyan
$j = & $bin -p "In one sentence, what does this project do?" --output-format json 2>$null | Select-Object -Last 1 | ConvertFrom-Json
Write-Host ""
Write-Host "Answer   : $($j.result)"
Write-Host "Model    : $($j.modelUsage.PSObject.Properties.Name -join ', ')" -ForegroundColor Green
Write-Host "Error    : $($j.is_error)"
