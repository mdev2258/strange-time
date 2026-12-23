# The look pass's shots: the same spots on Albert Road under each sky, for before and after.
#   .\Scripts\look_shots.ps1 -Tag before [-Skies "12 overcast;14 clear"] [-Spots shops,street] [-Exec "st.LookFog 0.5"]
# Takes no lock itself: hold X:\agents\unreal.lock. Writes Bench\look\<tag>-<spot>-<hour>-<weather>.png and .json.
param([string]$Tag = "test", [string]$Skies = "12 overcast;12 cloudy;14 clear", [string[]]$Spots = @("shops", "street"),
      [string]$Exec, [string]$Map = "/Game/Maps/AlbertRoad")
$views = @{ "shops" = "-12600,60360,170,0,190"; "street" = "-24000,60850,170,0,6"; "kerb" = "-23700,60960,110,-30,40"; "side" = "-250.7,62306.7,170,0,-169" }
$look = Join-Path (Split-Path $PSScriptRoot) "Bench\look"
New-Item -ItemType Directory -Force $look | Out-Null
foreach ($sky in $Skies -split ";") {
    $hour, $weather = $sky.Trim() -split " "
    foreach ($spot in $Spots) {
        $e = "st.Hour $hour, st.Weather $weather$(if ($Exec) { ", $Exec" })"
        $log = & "$PSScriptRoot\bench.ps1" -Map $Map -Seconds 4 -Warmup 14 -View $views[$spot] -Exec $e 6>&1 | Out-String
        $shot = [regex]::Match($log, "Screenshot: (.+shot\.png)").Groups[1].Value
        if (-not $shot) { Write-Host "FAILED $spot $sky`n$log"; continue }
        $name = "$Tag-$spot-$hour-$weather"
        Copy-Item $shot (Join-Path $look "$name.png")
        Copy-Item (Join-Path (Split-Path $shot) "report.json") (Join-Path $look "$name.json")
        Write-Host "$name.png"
    }
}
