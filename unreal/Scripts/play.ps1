# Plays the game as it is on main: Neil (Player/StrangeTimeGameMode) on Fratton/Southsea.
# WASD, mouse, Shift to sprint, E/F car, Tab switch, left mouse punch, Esc to quit.
#   .\Scripts\play.ps1 [-Map /Game/Maps/WalmerRoad] [-NoUpdate] [-Engine ...]   (or double-click Play.bat)
# It first pulls the latest main (fast-forward only, so local changes are never touched) and builds,
# so a double-click plays the newest version, not whatever was last compiled in this folder.
param([string]$Engine, [string]$Map = "/Game/Maps/FrattonSouthsea", [switch]$NoUpdate)
. "$PSScriptRoot\common.ps1"
if (-not $NoUpdate) {
    cmd /c "git -C `"$ProjectDir`" pull --ff-only --quiet 2>nul"     # cmd: PowerShell 5 turns git's stderr into an error
    if ($LASTEXITCODE -ne 0) { Write-Host "Couldn't update (not on main, or offline): playing what's here." }
    try { & "$PSScriptRoot\build.ps1" -Engine $Engine }
    catch { Read-Host "Build failed (is the Unreal Editor open? close it and try again). Enter to close"; exit 1 }
}
$UE = Get-Engine $Engine
Start-Process -FilePath "$UE\Engine\Binaries\Win64\UnrealEditor.exe" -ArgumentList @(
    "`"$Project`"", "${Map}?game=/Script/StrangeTime.StrangeTimeGameMode", "-game", "-windowed",
    "-ResX=1920", "-ResY=1080", "-nosplash", "-nop4")
