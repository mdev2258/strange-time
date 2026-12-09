# Shared by the other scripts. Finds the engine and the project.
#
# The engine comes from, in order: -Engine on the command line, the UE_ROOT environment
# variable, wherever the Epic Games Launcher says it installed 5.8, or the launcher's
# default folder.

$ErrorActionPreference = "Stop"
$Project = Resolve-Path (Join-Path $PSScriptRoot "..\StrangeTime.uproject")
$ProjectDir = Split-Path $Project

function Get-LauncherEngine {
    # The launcher keeps a list of everything it's installed, with the folder for each.
    $dat = Join-Path $env:ProgramData "Epic\UnrealEngineLauncher\LauncherInstalled.dat"
    if (-not (Test-Path $dat)) { return $null }
    try {
        $list = (Get-Content $dat -Raw | ConvertFrom-Json).InstallationList
        $ue = $list | Where-Object { $_.AppName -eq "UE_5.8" } | Select-Object -First 1
        if ($ue) { return $ue.InstallLocation }
    } catch { }
    return $null
}

function Get-Engine([string]$Engine) {
    $userRoot = [Environment]::GetEnvironmentVariable("UE_ROOT", "User")   # setx, even in an old window
    $tried = @($Engine, $env:UE_ROOT, $userRoot, (Get-LauncherEngine), "C:\Program Files\Epic Games\UE_5.8") |
        Where-Object { $_ } | Select-Object -Unique
    foreach ($p in $tried) {
        if (Test-Path (Join-Path $p "Engine\Binaries\Win64\UnrealEditor.exe")) {
            Write-Host "Unreal: $p"
            return $p
        }
    }
    throw ("Can't find Unreal Engine 5.8 (no UnrealEditor.exe in: " + ($tried -join ", ") +
           "). Is it installed? Pass -Engine 'X:\path\to\UE_5.8' or set UE_ROOT.")
}
