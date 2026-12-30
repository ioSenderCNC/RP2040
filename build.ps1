<#
.SYNOPSIS
    Builds the firmware. Run setup.ps1 once first.

.DESCRIPTION
      Windows:      powershell -ExecutionPolicy Bypass -File build.ps1
      macOS/Linux:  ./build.sh

    The board and the options come from one file for each machine, machines/<name>.ini. To build for
    your own machine:

      build.ps1 -Boards                              lists the boards
      build.ps1 -New mymachine -Board "PicoCNC"      writes machines/mymachine.ini: edit it
      build.ps1 -Machine mymachine                   builds it

    It remembers the machine, so after that build.ps1 alone, or Ctrl+Shift+B in VS Code, will do. The
    firmware is build/grblHAL.uf2 for the cncbuild machine and build-<name>/grblHAL.uf2 for any other.

.PARAMETER Machine
    The machine to build for. Without it, the one from last time; at first, cncbuild.

.PARAMETER New
    Writes a machine file with every option the board has, and builds nothing.

.PARAMETER Board
    The board for -New.

.PARAMETER Boards
    Lists the boards.

.PARAMETER Clean
    Delete the build folder first and build everything again.
#>
[CmdletBinding()]
param([string]$Machine, [string]$New, [string]$Board, [switch]$Boards, [switch]$Clean)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'scripts/toolchain.ps1')
$tc = Get-Toolchain
$source = $PSScriptRoot -replace '\\', '/'
$machinePy = "$source/scripts/machine.py"

$missing = @(Get-MissingTools $tc)
if ($missing) {
    Write-Host "Not set up yet. Missing: $($missing -join ', ')" -ForegroundColor Yellow
    Write-Host "Run $(if ($tc.OS -eq 'win') { 'setup.ps1' } else { './setup.sh' }) first." -ForegroundColor Yellow
    exit 1
}

if ($Boards) { & $tc.Python $machinePy boards; exit $LASTEXITCODE }
if ($New) {
    if (-not $Board) { Write-Host 'Say which board as well: -Board "name". The boards are:'; & $tc.Python $machinePy boards; exit 1 }
    & $tc.Python $machinePy new $New --board $Board
    if ($LASTEXITCODE -eq 0) { Write-Host "Then build it with  build.ps1 -Machine $New" }
    exit $LASTEXITCODE
}

$remembered = "$source/machines/.selected"
if (-not $Machine) {
    $Machine = 'cncbuild'
    if (Test-Path $remembered) { $Machine = [IO.File]::ReadAllText($remembered).Trim() }
}
# Each machine has its own folder, so changing over does not build everything again, and build/, where
# ioSender on a development PC looks for new firmware, only ever holds the cncbuild one.
$build = "$source/build-$Machine"
if ($Machine -eq 'cncbuild') { $build = "$source/build" }
Write-Host "Machine: $Machine (machines/$Machine.ini)" -ForegroundColor Cyan

# CMake does this too; doing it first gives a plain message when something in the file is wrong.
& $tc.Python $machinePy generate $Machine --out "$build/machine"
if ($LASTEXITCODE -eq 3) { $Clean = $true }
elseif ($LASTEXITCODE -ne 0) { exit 1 }
[IO.File]::WriteAllText($remembered, "$Machine`n")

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
    "-DMACHINE=$Machine"
    '-DCMAKE_BUILD_TYPE=Release'
    "-DCMAKE_MAKE_PROGRAM:FILEPATH=$($tc.Ninja -replace '\\', '/')"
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
