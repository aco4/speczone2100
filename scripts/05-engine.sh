#!/bin/bash
# Patch the 4.7.0 source and build it as libmain.so for arm64 Android.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$HERE/env.sh"
mkdir -p "$SZ/logs"

if [ "${1:-}" != --build-only ]; then
  python3 "$HERE/04-patch.py" "$WZSRC" "$HERE/../engine"
  # The complete change against 4.7.0, for the record (GPL source offer)
  mkdir -p "$HERE/../patches"
  { git -C "$WZSRC" diff --no-color
    (cd "$WZSRC" && find 3rdparty -name '*.orig' | sort | while read -r o; do diff -u --label "a/${o%.orig}" --label "b/${o%.orig}" "$o" "${o%.orig}" || true; done)
  } > "$HERE/../patches/speczone-4.7.0.patch"
  [ "${1:-}" = --patch-only ] && exit 0
  cmake -S "$WZSRC" -B "$WZBUILD" "${CMAKE_ANDROID[@]}" \
    -DCMAKE_INSTALL_PREFIX="$SZ/unused-install" \
    -DWZ_DISTRIBUTOR="Speczone 2100" \
    -DCMAKE_C_FLAGS=-g0 -DCMAKE_CXX_FLAGS=-g0 \
    -DENABLE_NLS=OFF -DENABLE_DOCS=OFF -DENABLE_DISCORD=OFF \
    -DWZ_ENABLE_BACKEND_VULKAN=OFF -DWZ_ENABLE_WARNINGS_AS_ERRORS=OFF \
    -DProtobuf_PROTOC_EXECUTABLE="$SZ/host/bin/protoc" -DProtobuf_USE_STATIC_LIBS=ON \
    -DOPENSSL_ROOT_DIR="$PREFIX" -DOPENSSL_USE_STATIC_LIBS=ON \
    2>&1 | tee "$SZ/logs/engine-configure.log" | tail -60
fi
cmake --build "$WZBUILD" -j "$JOBS" --target warzone2100 -- -k 40 2>&1 | tee "$SZ/logs/engine-build.log" | grep -E "error|Error|FAILED|warning: .*undefined|ninja:|^\[[0-9]*00/" || true
ls -la "$WZBUILD/src/libmain.so"
