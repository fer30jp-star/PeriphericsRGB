#!/bin/bash
# Deja en dist/ los paquetes para Windows y Linux.
set -e
cd "$(dirname "$0")"
V=$(grep -m1 '^version' Cargo.toml | cut -d'"' -f2)
W=x86_64-pc-windows-gnu; L=x86_64-unknown-linux-musl
export RUSTFLAGS="--remap-path-prefix=$HOME=~"
for t in $W $L; do cargo zigbuild --release --target $t --bins; done
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
mkdir -p dist "$T/PeriphericsRGB-windows" "$T/PeriphericsRGB-linux"
cp target/$W/release/periphericsrgb{,d}.exe paquete/windows/*.bat README.md CALIBRAR.md LICENSE "$T/PeriphericsRGB-windows/"
cp target/$L/release/periphericsrgb{,d} paquete/linux/* contrib/periphericsrgbd.service README.md CALIBRAR.md LICENSE "$T/PeriphericsRGB-linux/"
python3 -c "import shutil,sys; shutil.make_archive(sys.argv[1],'zip',sys.argv[2],'PeriphericsRGB-windows')" "$PWD/dist/PeriphericsRGB-$V-windows" "$T"
tar czf "dist/PeriphericsRGB-$V-linux.tar.gz" --owner=0 --group=0 -C "$T" PeriphericsRGB-linux
ls -l dist
