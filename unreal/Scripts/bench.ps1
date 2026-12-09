# Runs the game on a map, records frame and GPU times, takes a screenshot, quits.
#   .\Scripts\bench.ps1 [-Map /Game/Maps/Bench] [-Seconds 20] [-Res 1920x1080] [-View X,Y,Z,Pitch,Yaw] [-Exec "..."] [-Engine ...]
# -View (cm, degrees) puts the camera somewhere other than the level's PlayerStart.
# -Exec adds console commands, e.g. -Exec "r.ScreenPercentage 67".
# Writes Bench\<map>-<time>\report.json and shot.png, and prints the report.
param([string]$Engine, [string]$Map = "/Game/Maps/Bench", [int]$Seconds = 20, [int]$Warmup = 5,
      [string]$Res = "1920x1080", [string]$View, [string]$Exec)
. "$PSScriptRoot\common.ps1"
$UE = Get-Engine $Engine

$w, $h = $Res -split "x"
$name = ($Map -split "/")[-1]
$out = Join-Path $ProjectDir ("Bench\{0}-{1}" -f $name, (Get-Date -Format "yyyyMMdd-HHmmss"))
New-Item -ItemType Directory -Force $out | Out-Null

# No vsync or frame cap, so the numbers are what the PC can actually do.
$argList = @("`"$Project`"", $Map, "-game", "-windowed", "-ResX=$w", "-ResY=$h",
          "-BenchSeconds=$Seconds", "-BenchWarmup=$Warmup", "-BenchOut=`"$out`"",
          "-ExecCmds=`"r.VSync 0, t.MaxFPS 0$(if ($Exec) { ", $Exec" })`"", "-unattended", "-nosplash", "-nop4")
if ($View) { $argList += "-BenchView=$View" }
$p = Start-Process -FilePath "$UE\Engine\Binaries\Win64\UnrealEditor.exe" -ArgumentList $argList -PassThru -Wait
$report = Join-Path $out "report.json"
if (-not (Test-Path $report)) { throw "No report: the game exited ($($p.ExitCode)) before the bench finished." }
Get-Content $report
Write-Host "Screenshot: $(Join-Path $out 'shot.png')"
