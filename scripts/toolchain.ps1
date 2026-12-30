# What the firmware is built with: exact versions, where each comes from and where it goes.
# Read by setup.ps1 and build.ps1. Works in Windows PowerShell 5.1 and in PowerShell 7 on any system.
#
# Everything goes under ~/.pico-sdk, in the same places the Raspberry Pi Pico extension for VS Code
# uses, so the extension and these scripts share one copy. The SDK, compiler and picotool versions must
# agree with the ones at the top of CMakeLists.txt.

function Get-Toolchain {
    # Windows PowerShell 5.1 has no $IsWindows, and only runs on Windows.
    $os = 'win'
    if ($PSVersionTable.PSVersion.Major -ge 6) {
        if ($IsMacOS) { $os = 'mac' } elseif ($IsLinux) { $os = 'lin' }
    }
    $arm = $false
    if ($os -ne 'win') { $arm = (& uname -m) -match '^(arm64|aarch64)$' }

    $root  = Join-Path $HOME '.pico-sdk'
    $exe   = ''; if ($os -eq 'win') { $exe = '.exe' }
    $key   = $os; if ($os -eq 'lin' -and $arm) { $key = 'lin-arm' } elseif ($os -eq 'mac' -and $arm) { $key = 'mac-arm' }

    $armUrl   = 'https://developer.arm.com/-/media/Files/downloads/gnu/14.2.rel1/binrel/arm-gnu-toolchain-14.2.rel1-'
    $cmakeUrl = 'https://github.com/Kitware/CMake/releases/download/v3.31.5/cmake-3.31.5-'
    $ninjaUrl = 'https://github.com/ninja-build/ninja/releases/download/v1.12.1/ninja-'
    $picoUrl  = 'https://github.com/raspberrypi/pico-sdk-tools/releases/download/v2.1.1-3/'

    # name, folder, file that proves it is there, then per system: download, SHA-256
    $packages = @(
        @{ Name = 'ARM compiler 14.2'; Dir = "$root/toolchain/14_2_Rel1"; Marker = "bin/arm-none-eabi-gcc$exe"; Get = @{
            'win'     = @("${armUrl}mingw-w64-x86_64-arm-none-eabi.zip", 'f074615953f76036e9a51b87f6577fdb4ed8e77d3322a6f68214e92e7859888f')
            'mac'     = @("${armUrl}darwin-x86_64-arm-none-eabi.tar.xz", '2d9e717dd4f7751d18936ae1365d25916534105ebcb7583039eff1092b824505')
            'mac-arm' = @("${armUrl}darwin-arm64-arm-none-eabi.tar.xz",  'c7c78ffab9bebfce91d99d3c24da6bf4b81c01e16cf551eb2ff9f25b9e0a3818')
            'lin'     = @("${armUrl}x86_64-arm-none-eabi.tar.xz",        '62a63b981fe391a9cbad7ef51b17e49aeaa3e7b0d029b36ca1e9c3b2a9b78823')
            'lin-arm' = @("${armUrl}aarch64-arm-none-eabi.tar.xz",       '87330bab085dd8749d4ed0ad633674b9dc48b237b61069e3b481abd364d0a684') } }
        @{ Name = 'CMake 3.31.5'; Dir = "$root/cmake/v3.31.5"; Marker = "bin/cmake$exe"; Get = @{
            'win'     = @("${cmakeUrl}windows-x86_64.zip",     'd4d2d4b9ccd68dae975a066fcd42ea9807ef40f79ee6971923fd3788e7917585')
            'mac'     = @("${cmakeUrl}macos-universal.tar.gz", 'cc8e3d9bef7eee70db52601a5ed60d221436a8def18388effdab0e7d0866f50d')
            'mac-arm' = @("${cmakeUrl}macos-universal.tar.gz", 'cc8e3d9bef7eee70db52601a5ed60d221436a8def18388effdab0e7d0866f50d')
            'lin'     = @("${cmakeUrl}linux-x86_64.tar.gz",    '2984e70515ff60c5e4a41922b5d715a8168a696a89721e3b114e36f453244f72')
            'lin-arm' = @("${cmakeUrl}linux-aarch64.tar.gz",   'eb92af175ea91e3706ff62484088c3a3774ef3e1a8c399111785dd5f47010164') } }
        @{ Name = 'Ninja 1.12.1'; Dir = "$root/ninja/v1.12.1"; Marker = "ninja$exe"; Get = @{
            'win'     = @("${ninjaUrl}win.zip",           'f550fec705b6d6ff58f2db3c374c2277a37691678d6aba463adcbb129108467a')
            'mac'     = @("${ninjaUrl}mac.zip",           '89a287444b5b3e98f88a945afa50ce937b8ffd1dcc59c555ad9b1baf855298c9')
            'mac-arm' = @("${ninjaUrl}mac.zip",           '89a287444b5b3e98f88a945afa50ce937b8ffd1dcc59c555ad9b1baf855298c9')
            'lin'     = @("${ninjaUrl}linux.zip",         '6f98805688d19672bd699fbbfa2c2cf0fc054ac3df1f0e6a47664d963d530255')
            'lin-arm' = @("${ninjaUrl}linux-aarch64.zip", '5c25c6570b0155e95fce5918cb95f1ad9870df5768653afe128db822301a05a1') } }
        @{ Name = 'pioasm 2.1.1'; Dir = "$root/tools/2.1.1"; Marker = "pioasm/pioasm$exe"; Get = @{
            'win'     = @("${picoUrl}pico-sdk-tools-2.1.1-x64-win.zip",        'bde09df037f5610b5d5115c35fffa41b719c8a358e8659991434fc38e0faa0fd')
            'mac'     = @("${picoUrl}pico-sdk-tools-2.1.1-mac.zip",            '2b188bc1112dadb6abfcb1a952789a1512849ba9cd769d9599480fa00e2b7c51')
            'mac-arm' = @("${picoUrl}pico-sdk-tools-2.1.1-mac.zip",            '2b188bc1112dadb6abfcb1a952789a1512849ba9cd769d9599480fa00e2b7c51')
            'lin'     = @("${picoUrl}pico-sdk-tools-2.1.1-x86_64-lin.tar.gz",  'dd48910f240c2839200db178a3c5999e68452f6346c5331c870f21a8599dfcb3')
            'lin-arm' = @("${picoUrl}pico-sdk-tools-2.1.1-aarch64-lin.tar.gz", '3e3c71a2f392b941b32f5feba3b3e637af6c4dc55ddd8fe9732ef88f76168244') } }
        @{ Name = 'picotool 2.1.1'; Dir = "$root/picotool/2.1.1"; Marker = "picotool/picotool$exe"; Get = @{
            'win'     = @("${picoUrl}picotool-2.1.1-x64-win.zip",        'b76fc05656ef849e16bb19aa4bbb9eb92cbc18df7fe72782e988a3dfc33730c2')
            'mac'     = @("${picoUrl}picotool-2.1.1-mac.zip",            'b4a78d9c63a318a08c20fd07f951673e51027c9aef05d6504258d787f38f77ce')
            'mac-arm' = @("${picoUrl}picotool-2.1.1-mac.zip",            'b4a78d9c63a318a08c20fd07f951673e51027c9aef05d6504258d787f38f77ce')
            'lin'     = @("${picoUrl}picotool-2.1.1-x86_64-lin.tar.gz",  'b7fe63eef39851c9c32a0d481a999323a3fc57d338a988396823e20b3f80d036')
            'lin-arm' = @("${picoUrl}picotool-2.1.1-aarch64-lin.tar.gz", '5901b3b933585879279e584fb4ef973a036aceb590add3731bc8ba1294d68e73') } }
        # The SDK runs a small Python script. Mac and Linux have Python; Windows may only have the
        # stand-in that opens the Microsoft Store, so it always gets this one.
        @{ Name = 'Python 3.12'; Dir = "$root/python/3.12.6"; Marker = 'python.exe'; Get = @{
            'win'     = @('https://www.python.org/ftp/python/3.12.6/python-3.12.6-embed-amd64.zip', 'a86a2e28870967745d255cc597d1e4d19ae79e65e927cdc324baa0256202231c') } }
    )

    $cmake = "$root/cmake/v3.31.5/bin/cmake$exe"
    if ($os -eq 'mac') {
        $cmake = "$root/cmake/v3.31.5/CMake.app/Contents/bin/cmake"
        $packages[1].Marker = 'CMake.app/Contents/bin/cmake'
    }
    $python = "$root/python/3.12.6/python.exe"
    if ($os -ne 'win') { $python = 'python3' }

    @{
        OS         = $os
        Key        = $key
        Root       = $root
        Packages   = @($packages | Where-Object { $_.Get.ContainsKey($key) })
        SdkVersion = '2.1.1'
        SdkUrl     = 'https://github.com/raspberrypi/pico-sdk.git'
        Sdk        = "$root/sdk/2.1.1"
        Compiler   = "$root/toolchain/14_2_Rel1"
        CMake      = $cmake
        Ninja      = "$root/ninja/v1.12.1/ninja$exe"
        Pioasm     = "$root/tools/2.1.1/pioasm"
        Picotool   = "$root/picotool/2.1.1/picotool"
        Python     = $python
    }
}

# The names of whatever is not installed yet. Empty means ready to build.
function Get-MissingTools($tc) {
    foreach ($p in $tc.Packages) {
        if (-not (Test-Path "$($p.Dir)/$($p.Marker)")) { $p.Name }
    }
    if (-not (Test-Path "$($tc.Sdk)/lib/tinyusb/src/tusb.h")) { "Pico SDK $($tc.SdkVersion)" }
    if (-not (Get-Command git -ErrorAction SilentlyContinue)) { 'Git' }
    if ($tc.OS -ne 'win' -and -not (Get-Command python3 -ErrorAction SilentlyContinue)) { 'Python 3' }
}
