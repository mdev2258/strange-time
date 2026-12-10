# The M2 gate's game frames: a screenshot at each of Scripts/gate_spots.py's spots, for a
# side-by-side with Street View. Writes Bench\gate\<n>.png and Bench\gate\spots.txt (the links).
#   .\Scripts\gate_shots.ps1 [-Map /Game/Maps/WalmerRoad]
param([string]$Map = "/Game/Maps/WalmerRoad")
$gate = Join-Path (Split-Path $PSScriptRoot) "Bench\gate"
New-Item -ItemType Directory -Force $gate | Out-Null
$spots = python (Join-Path $PSScriptRoot "gate_spots.py")
$spots | Set-Content (Join-Path $gate "spots.txt")
$n = 0
foreach ($s in $spots) {
    $n++
    $name, $view, $url = $s -split "\|"
    $log = & "$PSScriptRoot\bench.ps1" -Map $Map -Seconds 2 -Warmup 8 -View $view 6>&1 | Out-String
    $shot = [regex]::Match($log, "Screenshot: (.+shot\.png)").Groups[1].Value
    Copy-Item $shot (Join-Path $gate "$n.png")
    Write-Host "$n. $name -> $gate\$n.png"
}
