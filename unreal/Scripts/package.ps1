# Packages the game (Win64, Development, so -Bench* and the story run still work) to a folder outside the repo.
#   .\Scripts\package.ps1 [-Out X:\agents\package] [-Engine C:\path\to\UE_5.8] [-Owner player]
# The cook takes whatever maps are in Content, so it only starts while -Owner holds the Unreal lock
# (X:\agents\unreal.lock), so no map is half rebuilt. -Owner "" skips that, for running it by hand.
# What gets cooked: Config\DefaultGame.ini (the four areas, and everything the C++ loads by name).
# Then: <Out>\Windows\Play.cmd, or .\Scripts\bench.ps1 -Packaged <Out> -Map ...
# It holds Fab, Megascans and MetaHuman files: it stays on this PC. Don't upload or commit it.
param([string]$Engine, [string]$Out = "X:\agents\package", [string]$Owner = "player")
. "$PSScriptRoot\common.ps1"
if ($Owner) {
    $lock = Get-Content X:\agents\unreal.lock -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($lock -notlike "$Owner *") { throw "The Unreal lock isn't $Owner's (it says: '$lock'). Take it first." }
}
$UE = Get-Engine $Engine

# C: is nearly full: everything this process and its children write goes to X:.
New-Item -ItemType Directory -Force "$Out\tmp", "$Out\logs" | Out-Null
$env:TEMP = $env:TMP = "$Out\tmp"                       # the shader compilers' working folder
$env:uebp_LogFolder = "$Out\logs"                       # UnrealAutomationTool's logs
${env:UE-LocalDataCachePath} = "X:\UnrealDDC\Local"
${env:UE-ZenDataPath} = "X:\UnrealDDC\Zen"

$log = "$Out\logs\package.log"
function Write-Log($text) { $line = "$(Get-Date -Format HH:mm:ss) $text"; Write-Host $line; Add-Content $log $line }

# Free space, logged; false once C: is under 4 GB or the output's drive under 20 GB.
function Test-Space {
    $c = (Get-PSDrive C).Free / 1GB
    $x = (Get-PSDrive (Split-Path $Out -Qualifier).TrimEnd(":")).Free / 1GB
    Write-Log ("free: C: {0:N1} GB, {1} {2:N1} GB" -f $c, (Split-Path $Out -Qualifier), $x)
    return ($c -ge 4 -and $x -ge 20)
}

if (-not (Test-Space)) { throw "Not enough disk space to start (need 4 GB on C:, 20 GB on the output drive)." }

& "$PSScriptRoot\build.ps1" -Engine $UE                  # the cooker is the editor, so it must be current

$uat = @("BuildCookRun", "-project=`"$Project`"", "-noP4", "-unattended", "-utf8output",
    "-platform=Win64", "-clientconfig=Development", "-build", "-nocompileeditor", "-cook", "-stage", "-pak", "-iostore",
    "-nodebuginfo", "-stagingdirectory=`"$Out`"")
Write-Log "UAT: $($uat -join ' ')"
$p = Start-Process "$UE\Engine\Build\BatchFiles\RunUAT.bat" -ArgumentList $uat -PassThru -NoNewWindow `
    -RedirectStandardOutput "$Out\logs\uat.log" -RedirectStandardError "$Out\logs\uat.err.log"
$null = $p.Handle                                       # or PowerShell 5 loses the exit code
while (-not $p.WaitForExit(60000)) {
    if (-not (Test-Space)) {
        taskkill /T /F /PID $p.Id | Out-Null            # only what this script started
        throw "Stopped: out of disk space. See $log"
    }
}
Test-Space | Out-Null
if ($p.ExitCode -ne 0) { throw "Packaging failed ($($p.ExitCode)). See $Out\logs\uat.log" }

# The plain exe opens Fratton/Southsea with a free camera; this plays it as Neil, as play.ps1 does.
Set-Content "$Out\Windows\Play.cmd" -Encoding ascii '@start "" "%~dp0StrangeTime.exe" /Game/Maps/FrattonSouthsea?game=/Script/StrangeTime.StrangeTimeGameMode -windowed -ResX=1920 -ResY=1080'
$size = (Get-ChildItem "$Out\Windows" -Recurse -File | Measure-Object Length -Sum).Sum / 1GB
Write-Log ("done: {0:N1} GB in $Out\Windows" -f $size)
