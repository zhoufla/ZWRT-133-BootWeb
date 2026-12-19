#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
mkdir -p .build/toolchain
set -e
curl -fsSL --retry 2 https://ziglang.org/download/0.14.1/zig-x86_64-linux-0.14.1.tar.xz -o .build/zig.tar.xz
echo '24aeeec8af16c381934a6cd7d95c807a8cb2cf7df9fa40d359aa884195c4716c  .build/zig.tar.xz' | sha256sum -c -
tar xf .build/zig.tar.xz -C .build/toolchain
