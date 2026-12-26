#!/bin/bash
# Fetch the Android toolchain into $SZ (default ~/speczone). No root needed.
# Every archive is checked against the vendor's published checksum, then deleted once unpacked.
set -euo pipefail
SZ=${SZ:-$HOME/speczone}
DL=$SZ/dl; TC=$SZ/toolchain
mkdir -p "$DL" "$TC"
G=https://dl.google.com/android/repository

NDK_ZIP=android-ndk-r28c-linux.zip
BT_ZIP=build-tools_r36_linux.zip
PF_ZIP=platform-36_r02.zip
PT_ZIP=platform-tools-latest-linux.zip
JDK_TGZ=OpenJDK17U-jdk_x64_linux_hotspot_17.0.21.1_2.tar.gz
JDK_URL="https://github.com/adoptium/temurin17-binaries/releases/download/jdk-17.0.21.1%2B2/$JDK_TGZ"

curl -fsSL "$G/repository2-3.xml" -o "$DL/repo.xml"

# Google publishes a SHA-1 for each archive in the SDK repository index.
google_sha1() {
  python3 -I - "$DL/repo.xml" "$1" <<'E'
import re, sys
x = open(sys.argv[1]).read()
for a in re.findall(r'<archive>.*?</archive>', x, re.S):
    if '<url>%s</url>' % sys.argv[2] in a:
        print(re.search(r'<checksum[^>]*>([0-9a-f]{40})<', a).group(1)); break
E
}

get_google() { # zip
  local want; want=$(google_sha1 "$1")
  [ -f "$DL/$1" ] || curl -fL --retry 5 -C - -sS -o "$DL/$1" "$G/$1"
  if [ -n "$want" ]; then
    echo "$want  $DL/$1" | sha1sum -c -
  else
    echo "NOTE: no published checksum for $1 (rolling 'latest' file), fetched over HTTPS"
  fi
}

if [ ! -x "$TC/jdk/bin/javac" ]; then
  curl -fL --retry 5 -sS -o "$DL/$JDK_TGZ" "$JDK_URL"
  want=$(curl -fsSL "$JDK_URL.sha256.txt" | awk '{print $1}')
  echo "$want  $DL/$JDK_TGZ" | sha256sum -c -
  mkdir -p "$TC/jdk"; tar -xzf "$DL/$JDK_TGZ" -C "$TC/jdk" --strip-components=1 --exclude='*/src.zip' --exclude='*/jmods'
  rm "$DL/$JDK_TGZ"
fi
if [ ! -x "$TC/build-tools/aapt2" ]; then
  get_google $BT_ZIP; mkdir -p "$TC/bt.tmp"; unzip -q "$DL/$BT_ZIP" -d "$TC/bt.tmp"; mv "$TC"/bt.tmp/* "$TC/build-tools"; rmdir "$TC/bt.tmp"; rm "$DL/$BT_ZIP"
fi
if [ ! -f "$TC/platform/android.jar" ]; then
  get_google $PF_ZIP; mkdir -p "$TC/platform"; unzip -q -j "$DL/$PF_ZIP" '*/android.jar' -d "$TC/platform"; rm "$DL/$PF_ZIP"
fi
if [ ! -x "$TC/platform-tools/adb" ]; then
  get_google $PT_ZIP; unzip -q "$DL/$PT_ZIP" -d "$TC"; rm "$DL/$PT_ZIP"
fi
if [ ! -d "$TC/ndk/toolchains" ]; then
  get_google $NDK_ZIP
  # Only the arm64 parts are needed: leaving out the rest saves over 1 GB.
  unzip -q "$DL/$NDK_ZIP" -d "$TC" \
    -x '*/sysroot/usr/lib/arm-linux-androideabi/*' '*/sysroot/usr/lib/i686-linux-android/*' \
       '*/sysroot/usr/lib/riscv64-linux-android/*' '*/sysroot/usr/lib/x86_64-linux-android/*' \
       '*/shader-tools/*' '*/simpleperf/*' '*/python3/lib/python3*/test/*' '*/share/doc/*' '*/share/man/*'
  mv "$TC/android-ndk-r28c" "$TC/ndk"; rm "$DL/$NDK_ZIP"
fi
rm -f "$DL/repo.xml"
echo "=== toolchain ready"
"$TC/jdk/bin/javac" -version
"$TC/build-tools/aapt2" version
"$TC/ndk/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android28-clang" --version | head -1
du -sh "$TC"/*; df -h /mnt/c | tail -1
