# Builds an area's level from the map data: tools/ue/build_area.py makes the meshes' geometry,
# then Python/make_area_level.py turns it into Nanite meshes and /Game/Maps/<Area> (and <Area>Night).
#   .\Scripts\make_area.ps1 [-Area walmer_road] [-Engine C:\path\to\UE_5.8]
# Needs Python 3 with shapely (pip install shapely numpy).
param([string]$Engine, [string]$Area = "walmer_road")
. "$PSScriptRoot\common.ps1"
$UE = Get-Engine $Engine

python (Join-Path $ProjectDir "..\tools\ue\build_area.py") --area $Area
if ($LASTEXITCODE -ne 0) { throw "build_area.py failed" }

$started = Get-Date
# Day, then night and night in rain from the same meshes; a box area (World Partition) only by day.
$box = Select-String -Path (Join-Path $ProjectDir "Data\$Area.json") -Pattern '"box_cm"' -Quiet
$times = if ($box) { @("") } else { @("", " --night", " --night --rain") }
foreach ($time in $times) {
    $script = (Join-Path $ProjectDir "Python\make_area_level.py") + " --area $Area$time"
    & "$UE\Engine\Binaries\Win64\UnrealEditor-Cmd.exe" "$Project" "-ExecutePythonScript=`"$script`"" `
        -unattended -nosplash -nop4 -stdout -FullStdOutLogOutput | Select-String "make_area_level|Area:|Error" | ForEach-Object { $_.Line }
}
$map = -join ($Area -split "_" | ForEach-Object { $_.Substring(0, 1).ToUpper() + $_.Substring(1) })
$umap = Get-Item (Join-Path $ProjectDir "Content\Maps\$map.umap") -ErrorAction SilentlyContinue
if (-not $umap -or $umap.LastWriteTime -lt $started) { throw "The $map level wasn't made (see Saved\Logs\StrangeTime.log)." }
Write-Host "Levels ready: /Game/Maps/$map$(if (-not $box) { " and ${map}Night" })  ($([int]((Get-Date) - $started).TotalMinutes) min in the editor)" -ForegroundColor Green
