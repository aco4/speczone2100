#!/bin/bash
# Cross-compile Warzone's libraries for arm64 Android. Safe to re-run: finished libraries are skipped.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/env.sh"
mkdir -p "$DL" "$DEPSRC" "$PREFIX/lib" "$PREFIX/include" "$SZ/stamps" "$SZ/logs"

GH=https://github.com
declare -A URL=(
  [sdl3]=$GH/libsdl-org/SDL/releases/download/release-3.4.2/SDL3-3.4.2.tar.gz
  [openssl]=$GH/openssl/openssl/releases/download/openssl-3.6.1/openssl-3.6.1.tar.gz
  [curl]=https://curl.se/download/curl-8.19.0.tar.xz
  [protobuf]=$GH/protocolbuffers/protobuf/releases/download/v21.12/protobuf-cpp-3.21.12.tar.gz
  [physfs]=$GH/icculus/physfs/archive/refs/tags/release-3.2.0.tar.gz
  [freetype]=https://download.savannah.gnu.org/releases/freetype/freetype-2.13.3.tar.xz
  [harfbuzz]=$GH/harfbuzz/harfbuzz/releases/download/13.0.1/harfbuzz-13.0.1.tar.xz
  [fribidi]=$GH/fribidi/fribidi/releases/download/v1.0.16/fribidi-1.0.16.tar.xz
  [png]=$GH/pnggroup/libpng/archive/refs/tags/v1.6.56.tar.gz
  [ogg]=https://downloads.xiph.org/releases/ogg/libogg-1.3.6.tar.xz
  [vorbis]=https://downloads.xiph.org/releases/vorbis/libvorbis-1.3.7.tar.xz
  [theora]=https://downloads.xiph.org/releases/theora/libtheora-1.2.0.tar.xz
  [opus]=https://downloads.xiph.org/releases/opus/opus-1.5.2.tar.gz
  [openal]=$GH/kcat/openal-soft/archive/refs/tags/1.25.1.tar.gz
  [sqlite]=https://sqlite.org/2025/sqlite-autoconf-3490200.tar.gz
  [sodium]=https://download.libsodium.org/libsodium/releases/libsodium-1.0.21.tar.gz
  [bzip2]=https://sourceware.org/pub/bzip2/bzip2-1.0.8.tar.gz
  [zip]=https://libzip.org/download/libzip-1.11.4.tar.xz
)
PROTOC_URL=$GH/protocolbuffers/protobuf/releases/download/v21.12/protoc-21.12-linux-x86_64.zip

fetch() { # name -> unpacks into $DEPSRC/name
  local n=$1 u=${URL[$1]} f; f="$DL/$n-$(basename "$u")"
  [ -d "$DEPSRC/$n" ] && return
  [ -f "$f" ] || curl -fL --retry 5 -sS -o "$f.part" "$u" && { [ -f "$f" ] || mv "$f.part" "$f"; }
  (cd "$DL" && sha256sum "$(basename "$f")") >> "$SZ/logs/source-sha256.txt"
  mkdir -p "$DEPSRC/$n.tmp"; tar -xf "$f" -C "$DEPSRC/$n.tmp" --strip-components=1; mv "$DEPSRC/$n.tmp" "$DEPSRC/$n"
  rm -f "$f"
}
step() { # name function
  [ -f "$SZ/stamps/$1" ] && { echo "[skip] $1"; return; }
  echo "[build] $1 $(date +%T)"; [ -n "${URL[$1]:-}" ] && fetch "$1"
  if ! ( set -e; "$2" ) > "$SZ/logs/$1.log" 2>&1; then echo "[FAIL] $1"; tail -40 "$SZ/logs/$1.log"; exit 1; fi
  touch "$SZ/stamps/$1"; rm -rf "$SZ/bld/$1"; [ "$1" = sdl3 ] || rm -rf "${DEPSRC:?}/$1"
  echo "[ok] $1 $(date +%T)"
}
cm() { # name [cmake args...]
  local n=$1; shift
  cmake -S "${CMSRC:-$DEPSRC/$n}" -B "$SZ/bld/$n" "${CMAKE_ANDROID[@]}" -DCMAKE_INSTALL_PREFIX="$PREFIX" -DBUILD_SHARED_LIBS=OFF "$@"
  cmake --build "$SZ/bld/$n" -j "$JOBS"; cmake --install "$SZ/bld/$n"
}
auto() { # name [configure args...]  (release tarballs ship a ready-made configure)
  local n=$1; shift; cd "$DEPSRC/$n"
  CC=$LLVM/$TRIPLE$API-clang CXX=$LLVM/$TRIPLE$API-clang++ AR=$LLVM/llvm-ar RANLIB=$LLVM/llvm-ranlib STRIP=$LLVM/llvm-strip \
  CFLAGS="-O2 -fPIC" CPPFLAGS="-I$PREFIX/include" LDFLAGS="-L$PREFIX/lib" PKG_CONFIG_LIBDIR=$PREFIX/lib/pkgconfig \
    ./configure --host=$TRIPLE --prefix="$PREFIX" --enable-static --disable-shared "$@"
  make -j "$JOBS"; make install
}

b_protoc() { curl -fL --retry 5 -sS -o "$DL/protoc.zip" "$PROTOC_URL"; mkdir -p "$SZ/host"; unzip -q -o "$DL/protoc.zip" -d "$SZ/host"; rm "$DL/protoc.zip"; "$SZ/host/bin/protoc" --version; }
b_sdl3() { cm sdl3 -DSDL_SHARED=ON -DSDL_STATIC=OFF -DSDL_TESTS=OFF -DSDL_EXAMPLES=OFF -DSDL_INSTALL_DOCS=OFF; }
b_openssl() { cd "$DEPSRC/openssl"; ./Configure android-arm64 -D__ANDROID_API__=$API --prefix="$PREFIX" --libdir=lib --openssldir=/system/etc/security no-shared no-tests no-apps no-docs no-legacy no-engine; make -j "$JOBS" build_libs; make install_dev; }
b_curl() { cm curl -DBUILD_CURL_EXE=OFF -DBUILD_LIBCURL_DOCS=OFF -DBUILD_MISC_DOCS=OFF -DENABLE_CURL_MANUAL=OFF -DBUILD_TESTING=OFF -DHTTP_ONLY=ON -DCURL_USE_OPENSSL=ON -DOPENSSL_ROOT_DIR="$PREFIX" -DOPENSSL_USE_STATIC_LIBS=ON -DCURL_USE_LIBPSL=OFF -DCURL_USE_LIBSSH2=OFF -DUSE_NGHTTP2=OFF -DUSE_LIBIDN2=OFF -DCURL_BROTLI=OFF -DCURL_ZSTD=OFF -DCURL_CA_BUNDLE=none -DCURL_CA_PATH=none -DBUILD_STATIC_LIBS=ON; }
b_protobuf() { CMSRC=$DEPSRC/protobuf/cmake; [ -f "$CMSRC/CMakeLists.txt" ] && [ -f "$DEPSRC/protobuf/CMakeLists.txt" ] && CMSRC=$DEPSRC/protobuf; export CMSRC; cm protobuf -Dprotobuf_BUILD_TESTS=OFF -Dprotobuf_BUILD_PROTOC_BINARIES=OFF -Dprotobuf_WITH_ZLIB=OFF; }
b_physfs() { cm physfs -DPHYSFS_BUILD_SHARED=OFF -DPHYSFS_BUILD_STATIC=ON -DPHYSFS_BUILD_TEST=OFF -DPHYSFS_BUILD_DOCS=OFF -DPHYSFS_DISABLE_INSTALL=OFF; }
b_png() { cm png -DPNG_SHARED=OFF -DPNG_STATIC=ON -DPNG_TESTS=OFF -DPNG_TOOLS=OFF; }
b_freetype() { cm freetype -DFT_DISABLE_HARFBUZZ=ON -DFT_DISABLE_BROTLI=ON -DFT_DISABLE_BZIP2=ON -DFT_REQUIRE_PNG=ON -DFT_REQUIRE_ZLIB=ON; }
b_harfbuzz() { cm harfbuzz -DHB_HAVE_FREETYPE=ON -DHB_BUILD_SUBSET=OFF -DHB_BUILD_UTILS=OFF; }
b_fribidi() { auto fribidi --disable-dependency-tracking; }
b_ogg() { cm ogg -DINSTALL_DOCS=OFF -DBUILD_TESTING=OFF; }
b_vorbis() { cm vorbis -DBUILD_TESTING=OFF -DCMAKE_POLICY_VERSION_MINIMUM=3.5; }
b_theora() { auto theora --disable-examples --disable-spec --disable-doc --disable-asm --with-ogg="$PREFIX"; }
b_opus() { cm opus -DOPUS_BUILD_PROGRAMS=OFF -DOPUS_BUILD_TESTING=OFF; }
# Shared: keeps its private copy of fmt out of the engine's link (and OpenAL Soft is LGPL).
b_openal() { cm openal -DLIBTYPE=SHARED -DALSOFT_UTILS=OFF -DALSOFT_EXAMPLES=OFF -DALSOFT_INSTALL_CONFIG=OFF -DALSOFT_INSTALL_HRTF_DATA=OFF -DALSOFT_INSTALL_AMBDEC_PRESETS=OFF -DALSOFT_REQUIRE_OPENSL=ON -DCMAKE_CXX_SCAN_FOR_MODULES=OFF; }
b_sqlite() { cd "$DEPSRC/sqlite"; $LLVM/$TRIPLE$API-clang -O2 -fPIC -DSQLITE_THREADSAFE=1 -DSQLITE_ENABLE_UNLOCK_NOTIFY -DSQLITE_ENABLE_COLUMN_METADATA -c sqlite3.c -o sqlite3.o; $LLVM/llvm-ar rcs "$PREFIX/lib/libsqlite3.a" sqlite3.o; cp sqlite3.h sqlite3ext.h "$PREFIX/include/"; }
b_sodium() { auto sodium --disable-pie; }
b_bzip2() { cd "$DEPSRC/bzip2"; for f in blocksort huffman crctable randtable compress decompress bzlib; do $LLVM/$TRIPLE$API-clang -O2 -fPIC -D_FILE_OFFSET_BITS=64 -c $f.c; done; $LLVM/llvm-ar rcs "$PREFIX/lib/libbz2.a" blocksort.o huffman.o crctable.o randtable.o compress.o decompress.o bzlib.o; cp bzlib.h "$PREFIX/include/"; }
b_zip() { cm zip -DENABLE_COMMONCRYPTO=OFF -DENABLE_GNUTLS=OFF -DENABLE_MBEDTLS=OFF -DENABLE_OPENSSL=OFF -DENABLE_LZMA=OFF -DENABLE_ZSTD=OFF -DENABLE_BZIP2=ON -DBUILD_TOOLS=OFF -DBUILD_REGRESS=OFF -DBUILD_OSSFUZZ=OFF -DBUILD_EXAMPLES=OFF -DBUILD_DOC=OFF; }

for s in protoc physfs png ogg vorbis theora opus sqlite bzip2 zip fribidi freetype harfbuzz sodium openal openssl curl protobuf sdl3; do step $s b_$s; done
echo "=== dependencies ready"; ls "$PREFIX/lib"; df -h /mnt/c | tail -1
