#!/bin/bash
# Deja en dist/ los paquetes para Windows y Linux.
set -e
cd "$(dirname "$0")"
V=$(grep -m1 '^version' Cargo.toml | cut -d'"' -f2)
W=x86_64-pc-windows-gnu; L=x86_64-unknown-linux-musl
export RUSTFLAGS="--remap-path-prefix=$HOME=~"
for t in $W $L; do cargo zigbuild --release --target $t --bins; done
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
mkdir -p dist "$T/OmniRGB-windows" "$T/OmniRGB-linux"
cp target/$W/release/omnirgb{,d}.exe paquete/windows/*.bat README.md "$T/OmniRGB-windows/"
cp target/$L/release/omnirgb{,d} paquete/linux/* contrib/omnirgbd.service README.md "$T/OmniRGB-linux/"
python3 -c "import shutil,sys; shutil.make_archive(sys.argv[1],'zip',sys.argv[2],'OmniRGB-windows')" "$PWD/dist/OmniRGB-$V-windows" "$T"
tar czf "dist/OmniRGB-$V-linux.tar.gz" --owner=0 --group=0 -C "$T" OmniRGB-linux
ls -l dist
