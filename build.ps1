<#
.SYNOPSIS
    Builds the firmware into build/grblHAL.uf2. Run setup.ps1 once first.

.DESCRIPTION
      Windows:      powershell -ExecutionPolicy Bypass -File build.ps1
      macOS/Linux:  pwsh ./build.ps1

    The board and the options come from CMakeLists.txt and my_machine.h.

.PARAMETER Clean
    Delete the build folder first and build everything again.
#>
[CmdletBinding()]
param([switch]$Clean)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'scripts/toolchain.ps1')
$tc = Get-Toolchain
$build = "$PSScriptRoot/build" -replace '\\', '/'
$source = $PSScriptRoot -replace '\\', '/'

$missing = @(Get-MissingTools $tc)
if ($missing) {
    Write-Host "Not set up yet. Missing: $($missing -join ', ')" -ForegroundColor Yellow
    Write-Host 'Run setup.ps1 first.' -ForegroundColor Yellow
    exit 1
}

# A build folder made with other tools, or copied from elsewhere, cannot be reused.
$cache = "$build/CMakeCache.txt"
if (Test-Path $cache) {
    $text = [IO.File]::ReadAllText($cache)
    $ok = $true
    foreach ($line in "CMAKE_HOME_DIRECTORY:INTERNAL=$source", 'CMAKE_GENERATOR:INTERNAL=Ninja', "CMAKE_MAKE_PROGRAM:FILEPATH=$($tc.Ninja -replace '\\', '/')") {
        if ($text.IndexOf($line, [StringComparison]::OrdinalIgnoreCase) -lt 0) { $ok = $false }
    }
    if (-not $ok) { Write-Host 'The build folder was made with different tools: starting fresh.'; $Clean = $true }
}
if ($Clean -and (Test-Path $build)) { Remove-Item $build -Recurse -Force }

$env:PICO_SDK_PATH = $tc.Sdk
$env:PICO_TOOLCHAIN_PATH = $tc.Compiler
$clock = [Diagnostics.Stopwatch]::StartNew()

$configure = @(
    '-S', $source, '-B', $build, '-G', 'Ninja', '-Wno-dev'
    '-DCMAKE_BUILD_TYPE=Release'
    "-DCMAKE_MAKE_PROGRAM=$($tc.Ninja -replace '\\', '/')"
    "-Dpicotool_DIR=$($tc.Picotool -replace '\\', '/')"
    "-Dpioasm_DIR=$($tc.Pioasm -replace '\\', '/')"
)
if ($tc.OS -eq 'win') { $configure += "-DPython3_EXECUTABLE=$($tc.Python -replace '\\', '/')" }

& $tc.CMake @configure
if ($LASTEXITCODE -ne 0) { Write-Host 'Could not prepare the build; the reason is above.' -ForegroundColor Red; exit 1 }
& $tc.CMake --build $build
if ($LASTEXITCODE -ne 0) { Write-Host 'The build failed; the first error above is the one to look at.' -ForegroundColor Red; exit 1 }

$uf2 = Get-Item "$build/grblHAL.uf2"
$stamp = ''
if ([IO.File]::ReadAllText("$build/build_stamp/build_stamp.h") -match 'BUILD_TIMESTAMP "([^"]*)"') { $stamp = $Matches[1] }
Write-Host ''
Write-Host ("Built in {0:0} seconds: {1} ({2:N0} KB)" -f $clock.Elapsed.TotalSeconds, $uf2.FullName, ($uf2.Length / 1KB)) -ForegroundColor Green
Write-Host "  $stamp"
Write-Host 'To install it, hold the BOOTSEL button while you plug in the board, then copy the file onto the drive that appears.'
exit 0
