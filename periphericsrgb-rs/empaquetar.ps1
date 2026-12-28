# Creates the Windows package in dist\ from Windows itself (empaquetar.sh does all of them from Linux).
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$v = (Select-String -Path Cargo.toml -Pattern '^version = "(.+)"').Matches[0].Groups[1].Value
# Static C runtime: the programs must open on a PC without the Visual C++ redistributable.
$env:CARGO_ENCODED_RUSTFLAGS = "-Ctarget-feature=+crt-static$([char]0x1f)--remap-path-prefix=$env:USERPROFILE=~"
cargo build --release --locked --features gui --bins
if ($LASTEXITCODE) { exit $LASTEXITCODE }
$target = if ($env:CARGO_TARGET_DIR) { $env:CARGO_TARGET_DIR } else { 'target' }
$dir = 'dist\PeriphericsRGB-windows'
if (Test-Path $dir) { Remove-Item -Recurse -Force $dir }
New-Item -ItemType Directory -Force $dir | Out-Null
'periphericsrgb.exe', 'periphericsrgbd.exe', 'periphericsrgb-gui.exe' | ForEach-Object { Copy-Item "$target\release\$_" $dir }
Copy-Item paquete\windows\*.bat, README.md, CALIBRAR.md, LICENSE $dir
Compress-Archive -Force $dir "dist\PeriphericsRGB-$v-windows.zip"
Get-Item "dist\PeriphericsRGB-$v-windows.zip"
