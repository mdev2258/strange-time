# Compiles the editor build of the C++ module.
#   .\Scripts\build.ps1 [-Engine C:\path\to\UE_5.8]
param([string]$Engine)
. "$PSScriptRoot\common.ps1"
$UE = Get-Engine $Engine

& "$UE\Engine\Build\BatchFiles\Build.bat" StrangeTimeEditor Win64 Development "-Project=$Project" -WaitMutex
if ($LASTEXITCODE -ne 0) { throw "Build failed ($LASTEXITCODE)" }
Write-Host "Built." -ForegroundColor Green
