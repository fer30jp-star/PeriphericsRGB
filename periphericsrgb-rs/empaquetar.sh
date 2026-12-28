#!/bin/bash
# Deja en dist/ los paquetes para Windows y Linux.
set -e
cd "$(dirname "$0")"
V=$(grep -m1 '^version' Cargo.toml | cut -d'"' -f2)
W=x86_64-pc-windows-gnu; M=x86_64-unknown-linux-musl; G=x86_64-unknown-linux-gnu
export RUSTFLAGS="--remap-path-prefix=$HOME=~"
# The Linux window needs the system's libraries (glibc 2.31 or later, fontconfig); the
# service and the console are static. One target folder each, so they build at once.
build() { CARGO_TARGET_DIR=target/$1 cargo zigbuild --release "${@:2}"; }
build pw --features gui --bins --target $W & a=$!
build pm --bins --target $M & b=$!
build pl --features gui --bin periphericsrgb-gui --target $G.2.31 & c=$!
wait $a; wait $b; wait $c
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
mkdir -p dist "$T/PeriphericsRGB-windows" "$T/PeriphericsRGB-linux"
cp target/pw/$W/release/periphericsrgb{,d,-gui}.exe paquete/windows/*.bat README.md CALIBRAR.md LICENSE "$T/PeriphericsRGB-windows/"
cp target/pm/$M/release/periphericsrgb{,d} target/pl/$G/release/periphericsrgb-gui paquete/linux/* contrib/* README.md CALIBRAR.md LICENSE "$T/PeriphericsRGB-linux/"
python3 -c "import shutil,sys; shutil.make_archive(sys.argv[1],'zip',sys.argv[2],'PeriphericsRGB-windows')" "$PWD/dist/PeriphericsRGB-$V-windows" "$T"
tar czf "dist/PeriphericsRGB-$V-linux.tar.gz" --owner=0 --group=0 -C "$T" PeriphericsRGB-linux
ls -l dist
