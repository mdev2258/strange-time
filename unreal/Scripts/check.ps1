# The M1 one-command check: build, make the bench level if it's missing, bench it.
#   .\Scripts\check.ps1 [-Engine C:\path\to\UE_5.8]
param([string]$Engine)
. "$PSScriptRoot\common.ps1"

& "$PSScriptRoot\build.ps1" -Engine $Engine
if (-not (Test-Path (Join-Path $ProjectDir "Content\Maps\Bench.umap"))) {
    & "$PSScriptRoot\make_level.ps1" -Engine $Engine
}
& "$PSScriptRoot\bench.ps1" -Engine $Engine
