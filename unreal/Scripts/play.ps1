# Plays a level as Neil (Player/StrangeTimeGameMode): WASD, mouse, Shift to sprint, Esc to quit.
#   .\Scripts\play.ps1 [-Map /Game/Maps/WalmerRoad] [-Engine ...]      (or double-click Play.bat)
param([string]$Engine, [string]$Map = "/Game/Maps/WalmerRoad")
. "$PSScriptRoot\common.ps1"
$UE = Get-Engine $Engine
Start-Process -FilePath "$UE\Engine\Binaries\Win64\UnrealEditor.exe" -ArgumentList @(
    "`"$Project`"", "${Map}?game=/Script/StrangeTime.StrangeTimeGameMode", "-game", "-windowed",
    "-ResX=1920", "-ResY=1080", "-nosplash", "-nop4")
