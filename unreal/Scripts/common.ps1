# Shared by the other scripts. Finds the engine and the project.
#
# The engine path comes from, in order: -Engine on the command line, the UE_ROOT
# environment variable, or the Epic launcher's default install folder.

$ErrorActionPreference = "Stop"
$Project = Resolve-Path (Join-Path $PSScriptRoot "..\StrangeTime.uproject")
$ProjectDir = Split-Path $Project

function Get-Engine([string]$Engine) {
    foreach ($p in @($Engine, $env:UE_ROOT, "C:\Program Files\Epic Games\UE_5.8")) {
        if ($p -and (Test-Path (Join-Path $p "Engine\Binaries\Win64\UnrealEditor.exe"))) { return $p }
    }
    throw "Can't find Unreal Engine 5.8. Pass -Engine 'C:\path\to\UE_5.8' or set UE_ROOT."
}
