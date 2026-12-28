#!/bin/bash
# Package the engine, the official 4.7.0 data files and the Android app into a signed APK.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$HERE/env.sh"

VERSION_NAME=${VERSION_NAME:-4.7.0-spec3}
VERSION_CODE=${VERSION_CODE:-4070003}
GAMEDATA=${GAMEDATA:-/usr/share/warzone2100}   # an installed, unmodified Warzone 2100 4.7.0
GAMEDOC=${GAMEDOC:-/usr/share/doc/warzone2100}
OUT="$HERE/../Speczone-2100-$VERSION_NAME.apk"

BT=$(ls -d "$TC"/build-tools* | tail -1); [ -x "$BT/aapt2" ] || BT=$(dirname "$(find "$TC" -name aapt2 -type f | head -1)")
ANDROID_JAR=$(find "$TC" -name android.jar | head -1)
APP="$HERE/../android"
W="$SZ/apk"; rm -rf "$W"; mkdir -p "$W/classes" "$W/lib" "$W/gen"

echo "== resources"
sed -e "s/@VERSION_CODE@/$VERSION_CODE/; s/@VERSION_NAME@/$VERSION_NAME/" "$APP/AndroidManifest.xml" > "$W/AndroidManifest.xml"
"$BT/aapt2" compile --dir "$APP/res" -o "$W/res.zip"
"$BT/aapt2" link -I "$ANDROID_JAR" --manifest "$W/AndroidManifest.xml" --java "$W/gen" --auto-add-overlay -o "$W/base.apk" "$W/res.zip"

echo "== java"
cp -r "$DEPSRC/sdl3/android-project/app/src/main/java" "$W/sdl-java"
# Java threads get about 1 MB of stack. The game's main thread expects the 8 MB it has on the desktop.
A="$W/sdl-java/org/libsdl/app/SDLActivity.java"
[ "$(grep -c 'new Thread(new SDLMain(), "SDLThread")' "$A")" = 1 ] || { echo "SDLActivity: thread creation has moved"; exit 1; }
sed -i 's/new Thread(new SDLMain(), "SDLThread")/new Thread(null, new SDLMain(), "SDLThread", 8L * 1024 * 1024)/' "$A"
find "$APP/java" "$W/gen" "$W/sdl-java" -name '*.java' > "$W/sources.txt"
"$JAVA_HOME/bin/javac" -nowarn -Xlint:none --release 11 -classpath "$ANDROID_JAR" -d "$W/classes" @"$W/sources.txt" 2>&1 | grep -v '^Note:' || true
find "$W/classes" -name '*.class' > "$W/classes.txt"
PATH="$JAVA_HOME/bin:$PATH" "$BT/d8" --release --min-api "$API" --lib "$ANDROID_JAR" --output "$W" @"$W/classes.txt"

echo "== native libraries"
LIBCXX=$(find "$NDK/toolchains/llvm/prebuilt" -path "*$TRIPLE/libc++_shared.so" | head -1)
for f in "$WZBUILD/src/libmain.so" "$PREFIX/lib/libSDL3.so" "$PREFIX/lib/libopenal.so" "$LIBCXX"; do
  "$LLVM/llvm-strip" --strip-unneeded -o "$W/lib/$(basename "$f")" "$f"
done
[ "$("$LLVM/llvm-nm" -D --defined-only "$W/lib/libmain.so" | grep -c ' SDL_main$' || true)" = 1 ] || { echo "libmain.so does not export SDL_main"; exit 1; }

echo "== package"
python3 -I - "$W" "$GAMEDATA" "$GAMEDOC" "$ABI" "$HERE/../data" <<'PY'
import hashlib, os, sys, zipfile
work, data, doc, abi, own = sys.argv[1:]
# Left out: campaign mods, three of the four soundtracks, and the high quality terrain pack.
names = ['base.wz', 'mp.wz', 'terrain_overrides/classic.wz', 'music/menu.opus']
for top in ('fonts', 'music/albums/original_soundtrack'):
    for root, _, files in os.walk(os.path.join(data, top)):
        names += [os.path.relpath(os.path.join(root, f), data) for f in files]
files = {n: os.path.join(data, n) for n in names}
# Our own files, such as the logo. The engine looks in base/ before base.wz, which stays unmodified.
for root, _, found in os.walk(own):
    for f in found:
        p = os.path.join(root, f)
        files[os.path.relpath(p, own)] = p
names = sorted(files)
listing, digest = [], hashlib.sha256()
for n in names:
    p = files[n]
    with open(p, 'rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            digest.update(block)
    listing.append(f'{os.path.getsize(p)} {n}')
version = '4.7.0-' + digest.hexdigest()[:16]
with zipfile.ZipFile(f'{work}/base.apk', 'a', strict_timestamps=False) as z:
    z.write(f'{work}/classes.dex', 'classes.dex', zipfile.ZIP_DEFLATED)
    for lib in sorted(os.listdir(f'{work}/lib')):
        z.write(f'{work}/lib/{lib}', f'lib/{abi}/{lib}', zipfile.ZIP_STORED)
    z.writestr('assets/data.list', '\n'.join([version] + listing) + '\n', zipfile.ZIP_DEFLATED)
    for n in names:
        packed = zipfile.ZIP_DEFLATED if n.startswith('fonts/') else zipfile.ZIP_STORED
        z.write(files[n], 'assets/data/' + n, packed)
    for n in ('COPYING', 'COPYING.NONGPL', 'COPYING.README', 'AUTHORS', 'copyright'):
        p = os.path.join(doc, n)
        if os.path.isfile(p):
            z.write(p, 'assets/licenses/' + n, zipfile.ZIP_DEFLATED)
print(version, len(names), 'data files')
PY
"$BT/zipalign" -f -P 16 4 "$W/base.apk" "$W/aligned.apk"; rm "$W/base.apk"

echo "== sign"
# Android only installs an update over an app signed with the same key: keep this file.
KEY="$SZ/speczone.keystore"
if [ ! -f "$KEY" ]; then
  (umask 077; head -c 24 /dev/urandom | base64 | tr -d '/+=\n' > "$SZ/speczone.keystore.pass")
  "$JAVA_HOME/bin/keytool" -genkeypair -keystore "$KEY" -storetype PKCS12 -storepass:file "$SZ/speczone.keystore.pass" \
    -alias speczone -keyalg RSA -keysize 3072 -validity 10950 -dname "CN=Speczone 2100"
  chmod 600 "$KEY"
fi
PATH="$JAVA_HOME/bin:$PATH" "$BT/apksigner" sign --ks "$KEY" --ks-pass "file:$SZ/speczone.keystore.pass" --ks-key-alias speczone \
  --v4-signing-enabled false --out "$W/signed.apk" "$W/aligned.apk"; rm "$W/aligned.apk"
PATH="$JAVA_HOME/bin:$PATH" "$BT/apksigner" verify --verbose "$W/signed.apk" | grep -E "^Verif|scheme v[23]"
"$BT/zipalign" -c -P 16 4 "$W/signed.apk" && echo "alignment ok"
"$BT/aapt2" dump badging "$W/signed.apk" | grep -E "^package|^sdk|targetSdk|application-label:|native-code|launchable"
mv "$W/signed.apk" "$OUT"
ls -la "$OUT"; sha256sum "$OUT"
