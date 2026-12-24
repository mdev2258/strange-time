# Runs the game on a map, records frame and GPU times, takes a screenshot, quits.
#   .\Scripts\bench.ps1 [-Map /Game/Maps/Bench] [-Seconds 20] [-Res 1920x1080] [-View X,Y,Z,Pitch,Yaw] [-Exec "..."] [-Engine ...]
#                       [-Path "X,Y,Z;X,Y,Z;..." -Speed <cm/s>]   (moving: see Scripts/street_path.py)
#                       [-Walker <character class> [-WalkerLook <actor class>]]   (someone walks -Path)
#                       [-Live]   (let the sky cycle run; default pins st.Hour 8 / st.Weather overcast, see below)
#                       [-UI]   (shot.png includes the widgets, e.g. -Exec "st.Minimap 1")
#                       [-Game <game mode class>]   (e.g. /Script/StrangeTime.StrangeTimeGameMode: play as Neil)
#                       [-Extra "-CarTest"]   (more game arguments, e.g. Vehicles/CarTest.h's)
#                       [-Packaged X:\agents\package]   (run Scripts/package.ps1's build instead of the editor)
# -View (cm, degrees) puts the camera somewhere other than the level's PlayerStart.
# -Exec adds console commands, e.g. -Exec "r.ScreenPercentage 67".
# The sky is pinned to 08:00, overcast (the worst case measured, Perf/m3-sun-sweep.md) unless -Live or your
# -Exec sets st.Hour / st.Weather, so every agent's numbers compare; report.json says which ("sky").
# Writes Bench\<map>-<time>\report.json and shot.png, and prints the report.
param([string]$Engine, [string]$Map = "/Game/Maps/Bench", [int]$Seconds = 20, [int]$Warmup = 5,
      [string]$Res = "1920x1080", [string]$View, [string]$Exec, [string]$Path, [double]$Speed = 1340,
      [string]$Walker, [string]$WalkerLook, [string]$Game, [switch]$UI, [switch]$Live, [string]$Extra,
      [string]$Packaged)
. "$PSScriptRoot\common.ps1"
$UE = Get-Engine $Engine

$w, $h = $Res -split "x"
$name = ($Map -split "/")[-1]
$out = Join-Path $ProjectDir ("Bench\{0}-{1}" -f $name, (Get-Date -Format "yyyyMMdd-HHmmss"))
New-Item -ItemType Directory -Force $out | Out-Null

# The game saves its quality settings on exit, so one run's -Exec would leak into the next:
# start from the project's defaults (Config/DefaultGameUserSettings.ini) every time.
$sky = @()
if (-not $Live) {
    if ($Exec -notmatch 'st\.Hour') { $Exec = "$(if ($Exec) { "$Exec, " })st.Hour 8"; $sky += "pinned st.Hour 8" }
    if ($Exec -notmatch 'st\.Weather') { $Exec = "$Exec, st.Weather overcast"; $sky += "pinned st.Weather overcast" }
}
$skyNote = if ($Live) { "live" } elseif ($sky) { $sky -join ", " } else { "set by -Exec" }
$exe = "$UE\Engine\Binaries\Win64\UnrealEditor.exe"
$saved = Join-Path $ProjectDir "Saved"
$platform = "WindowsEditor"
if ($Packaged) {
    $exe = Join-Path $Packaged "Windows\StrangeTime\Binaries\Win64\StrangeTime.exe"
    $saved = Join-Path $Packaged "Windows\StrangeTime\Saved"
    $platform = "Windows"
}
Remove-Item (Join-Path $saved "Config\$platform\GameUserSettings.ini") -ErrorAction SilentlyContinue

# No vsync or frame cap, so the numbers are what the PC can actually do.
$argList = @("$Map$(if ($Game) { "?game=$Game" })", "-game", "-windowed", "-ResX=$w", "-ResY=$h",
          "-BenchSeconds=$Seconds", "-BenchWarmup=$Warmup", "-BenchOut=`"$out`"",
          "-ExecCmds=`"r.VSync 0, t.MaxFPS 0$(if ($Exec) { ", $Exec" })`"", "-unattended", "-nosplash", "-nop4")
if (-not $Packaged) { $argList = @("`"$Project`"") + $argList }
if ($View) { $argList += "-BenchView=$View" }
if ($Path) { $argList += "-BenchPath=`"$Path`"", "-BenchSpeed=$Speed" }
if ($UI) { $argList += "-BenchUI" }   # the screenshot includes the HUD/widgets
if ($Walker) { $argList += "-BenchWalker=$Walker" }
if ($WalkerLook) { $argList += "-BenchWalkerLook=$WalkerLook" }
if ($Extra) { $argList += $Extra }
$p = Start-Process -FilePath $exe -ArgumentList $argList -PassThru -Wait
$report = Join-Path $out "report.json"
if (-not (Test-Path $report)) { throw "No report: the game exited ($($p.ExitCode)) before the bench finished." }
$t = (Get-Content $report -Raw).TrimEnd()
Set-Content $report ($t.Substring(0, $t.Length - 1).TrimEnd() + ",`n  `"sky`": `"$skyNote`"`n}`n") -NoNewline
Get-Content $report
python (Join-Path $PSScriptRoot "gpu_profile.py") (Join-Path $saved "Logs\StrangeTime.log") > (Join-Path $out "gpu.txt")
Write-Host "Per-pass GPU times: $(Join-Path $out 'gpu.txt')"
Write-Host "Screenshot: $(Join-Path $out 'shot.png')"
