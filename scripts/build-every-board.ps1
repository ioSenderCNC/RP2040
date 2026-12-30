# Builds a new machine file for every board, and a few with more options on. For CI; about 20 seconds each.
param([int]$Part = 0, [int]$Parts = 1)

$root = Split-Path $PSScriptRoot
. (Join-Path $PSScriptRoot 'toolchain.ps1')
$tc = Get-Toolchain
$jobs = @(& $tc.Python "$PSScriptRoot/machine.py" boards | ForEach-Object { , @($_, '') })
$jobs += , @('PicoCNC', "network = wifi`nsd-card = yes`nhttp = yes`nmdns = yes")
$jobs += , @('PicoCNC w/RP2350', "bluetooth = pico`nkeypad = i2c`neeprom = 16")
$jobs += , @('BTT SKR Pico 1.0', "trinamic = 2209`nrgb-leds = command`nfans = yes")
$jobs += , @('Sienci Labs SLB-Lite', "network = ethernet`nsd-card = yes`nspindle = HUANYANG1 PWM0`nmpg = command")
$jobs += , @('RP23U5XBB', "auto-square = Y`naxes = 4`nnetwork = ethernet`nsd-card = yes`nweb-ui = 3`nmqtt = yes")

$bad = 0
for ($i = 0; $i -lt $jobs.Count; $i++) {
    if ($i % $Parts -ne $Part) { continue }
    $board, $options = $jobs[$i]
    $file = "$root/machines/ci-$i.ini"
    & $tc.Python "$PSScriptRoot/machine.py" new "ci-$i" --board $board | Out-Null
    foreach ($line in ($options -split "`n" | Where-Object { $_ })) {
        $name = ($line -split ' = ')[0]
        $text = [regex]::Replace([IO.File]::ReadAllText($file), "(?m)^#?$name = .*$", $line)
        [IO.File]::WriteAllText($file, $text)
    }
    $log = & "$root/build.ps1" -Machine "ci-$i" 2>&1 | Out-String
    $ok = $LASTEXITCODE -eq 0
    Write-Host ('{0}  {1}  {2}' -f $(if ($ok) { 'ok    ' } else { 'FAILED' }), $board, ($options -replace "`n", ', '))
    if (-not $ok) {
        $bad++
        $log -split "`n" | Where-Object { $_ -match 'error|Error|undefined|line \d' } | Select-Object -First 12 | Write-Host
    }
    Remove-Item $file, "$root/build-ci-$i" -Recurse -Force
}
Remove-Item "$root/machines/.selected" -ErrorAction SilentlyContinue
exit [Math]::Min($bad, 1)
