# Builds the greybox bench level (Python/make_bench_level.py) without opening the editor UI.
#   .\Scripts\make_level.ps1 [-Force] [-Engine C:\path\to\UE_5.8]
param([string]$Engine, [switch]$Force)
. "$PSScriptRoot\common.ps1"
$UE = Get-Engine $Engine

$script = Join-Path $ProjectDir "Python\make_bench_level.py"
if ($Force) { $script = "$script --force" }
& "$UE\Engine\Binaries\Win64\UnrealEditor-Cmd.exe" "$Project" "-ExecutePythonScript=`"$script`"" `
    -unattended -nosplash -nop4 -stdout -FullStdOutLogOutput | Select-String "make_bench_level|Error" | ForEach-Object { $_.Line }
if (-not (Test-Path (Join-Path $ProjectDir "Content\Maps\Bench.umap"))) { throw "The bench level wasn't made." }
Write-Host "Bench level ready." -ForegroundColor Green
