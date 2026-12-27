# AGENTS.md

Speczone 2100 is the Warzone 2100 4.7.0 engine rebuilt for Android with a spectator-first
interface. Read `README.md` for the user view. This file is the handoff for agents.

## Hard rules

- **`scripts/04-patch.py` is the source of truth** for every change to existing engine files.
  Never edit only `~/speczone/warzone2100`: the next patch run overwrites it.
- Do not change game simulation, network protocol or game data. A spectator that behaves
  differently from the host desynchronises.
- Stay compatible with 4.7.0: netcode major `0x4000`, minor `104`, version tag `4.7.0`.
- Gate Android behaviour with `WZ_OS_ANDROID` (defined by the patch in
  `lib/framework/wzglobal.h`). Desktop must keep upstream behaviour.
- `patches/speczone-4.7.0.patch` is generated. Do not hand-edit it.

## Layout

| Path | Content |
|---|---|
| `scripts/04-patch.py` | All edits to 4.7.0 files |
| `engine/` | New source files, copied into the 4.7.0 tree |
| `android/` | Android app around the engine |
| `patches/` | Resulting diff, kept for the GPL source offer |
| `~/speczone/` | Toolchain, libraries, engine tree, build output (outside the repo) |
| `~/speczone/warzone2100` | Patched engine tree, a git checkout of tag `4.7.0` |
| `~/speczone/build-android` | CMake build; output `src/libmain.so` |
| `~/speczone/logs` | `engine-configure.log`, `engine-build.log` |

## Writing patch edits

`edit(path, old, new, count=1)` replaces exact text. `old` must match `count` times, or the script
stops before it writes anything. `before(path, anchor, extra)` and `after(path, anchor, extra)`
insert around an anchor. Each file starts from `git show 4.7.0:<path>`, so later edits see
earlier ones.

- **Insert around upstream code. Do not retype it** in the replacement string. A past attempt
  retyped whole functions. It corrupted `"\""` escapes and left unbalanced braces.
- Use `before`/`after`, or the helper `desktop_only(path, start, end)`. It wraps the range from
  `start` up to, not including, `end` in `#if !defined(WZ_OS_ANDROID)`.
- For an Android variant of a function, insert an `#if ... return; #endif` block at the right point.
- Check that `#if`/`#endif` do not cross a function boundary.
- Check that no edit applies twice. A duplicate edit nests silently when `old` survives in `new`.
- Check variables declared inside a guarded range that later code uses.
- Desktop check: every `-` line of the diff must be intentional.

```bash
git -C ~/speczone/warzone2100 diff 4.7.0 -- src/ | grep '^-'
```

## Build, package, install

Run from the repo root. Call scripts with `bash`.

```bash
bash scripts/05-engine.sh --patch-only   # apply patch, regenerate patches/, no compile
bash scripts/05-engine.sh                # patch, configure, compile libmain.so
bash scripts/05-engine.sh --build-only   # compile only
```

`05-engine.sh` ends with `ls libmain.so` **even when the build fails**, and a stale file may be
listed. Check for errors:

```bash
grep -E "error:|FAILED" ~/speczone/logs/engine-build.log
```

Package and sign. The data paths below are needed on this PC (Flatpak Warzone 4.7.0):

```bash
export GAMEDATA=/var/lib/flatpak/app/net.wz2100.wz2100/x86_64/stable/active/files/share/warzone2100
export GAMEDOC=/var/lib/flatpak/app/net.wz2100.wz2100/x86_64/stable/active/files/share/doc/warzone2100
bash scripts/06-apk.sh                   # writes Speczone-2100-4.7.0-spec1.apk
```

First-time setup is `01-toolchain.sh`, `02-deps.sh`, `03-source.sh`. It is already done here.

## Releases through GitHub Actions

`.github/workflows/android.yml` builds the APK on every push to `main` and uploads it as a
workflow artifact. Signing uses the same keystore as local builds, stored in repo secrets
`SPECZONE_KEYSTORE_BASE64` and `SPECZONE_KEYSTORE_PASS`.

When the user says "release <tag>" (tag form `Speczone-2100-<version>-spec<N>`):

1. Merge every branch into `main` and push `main` to `fork`.
2. Trigger the workflow from `main`:
   `gh workflow run android.yml --repo mcmspd/speczone2100 --ref main -f tag=<tag>`
3. The workflow fails unless the build is from `main` and every remote branch is merged into it.
   It compiles from `main`, moves the tag to that commit, replaces any existing release for the
   tag, and attaches the APK.

## Device testing

Test tablet: Samsung `SM_P610`, Mali-G72, 2000x1200 screenshots. The wireless adb port changes
per session (`192.168.1.27:40993` has dropped); the mDNS name is stable:
`adb -s adb-R52NA0Y9NKW-iYxFfo._adb-tls-connect._tcp`. If both fail, run
`scripts/connect-phone.sh` to pair again.

```bash
D=adb-R52NA0Y9NKW-iYxFfo._adb-tls-connect._tcp
adb -s $D install -r Speczone-2100-4.7.0-spec3.apk
adb -s $D logcat -c
adb -s $D shell am start -n app.speczone2100/.SetupActivity
mkdir -p /tmp/opencode
adb -s $D exec-out screencap -p > /tmp/opencode/s.png     # then read the image
adb -s $D shell input tap X Y
adb -s $D shell dumpsys input_method | grep -m1 mInputShown   # keyboard visible?
adb -s $D logcat -d | grep -E "FATAL|SIGSEGV|SIGABRT|Assert"
```

Take the screenshot first and read it in a later step, not in parallel. Game list rows change, so
read coordinates from a fresh screenshot. In the lobby: Spectators tab about (1243,216), quick chat
`+` (664,981), chat edit box (1000,981).

Public autohost rooms are real servers with real people. Join empty ones and send little chat.
For private tests use `bash scripts/test-host.sh start|go|log|stop` (AI match, port 2100).

## Work state (2026-12-26)

Git: branch `android-lobby-ui`, based on `origin/main` (`aco4/speczone2100`, 9f98497, spec3).
`origin` is `aco4/speczone2100`, `fork` is `mcmspd/speczone2100`. PR #7 (Mali shader) is merged
upstream. Aco4's main already has its own quick chat fix, system-bar handling, new icons and own
data packaging (`data/`). **PR #10 open at aco4/speczone2100**: compact lobby, hide-empty-games
default, stats button at bottom centre (commits `e2befaf`, `3d27f38`).

**Uncommitted on this branch:** `scripts/04-patch.py` and `patches/speczone-4.7.0.patch` — the
compact Android lobby only. The quick chat fix is aco4's implementation now (mine was dropped as
the duplicate). Ask the user before committing or pushing. Do not commit the APK, the log `.txt`
or `scripts/__pycache__/`.

### Quick chat keyboard (fork issue #1)

`ChatBoxWidget::closeQuickChatOverlay()` auto-clicked the edit box, which opened the on-screen
keyboard. The click now runs only if `wzSeemsLikeNonTouchPlatform()` (aco4's edit). Verified on
the device: quick chat posts with `mInputShown=false`; tapping the chat edit box gives
`mInputShown=true`. Note: many autohosts mute free chat, so a `C` in the chat box after using
quick chat is normal, not a bug.

### Compact Android lobby

- Options shows only Room Name and Map. Match Options and Limits are not created.
- Player rows are 13 px (38 on desktop) with colour and name only. Empty slots say
  `Open`, `Closed` or `Spectator`.
- Players panel is 155 px, so Chat starts higher.
- The colour chooser keeps its upstream size (68 px).
- "Add spectator slot" follows the last spectator row, because ten rows fill the panel.

### Verification of the current build

`Speczone-2100-4.7.0-spec3.apk` built on `android-lobby-ui` (aco4 main + compact lobby), installed
on the tablet, joined an autohost room.

- Passed: compact Options, `Open` player rows, Spectators tab, taller Chat.
- Passed: quick chat posts with keyboard hidden (`mInputShown=false`); tap on chat edit box opens
  keyboard (`mInputShown=true`).
- Passed: aco4's features intact — status bar stays hidden, spectator decline, `Speczone` player
  name.
- Passed: "Hide Empty Games" checked by default in the lobby browser filters
  (`filterEmpty = true`, Android only); other three filter defaults unchanged.
- Passed: player stats button at bottom centre, twice the icon size, verified on device.
  The overlay form never lays its children out, so a `setCalcLayout` on the button never fires;
  the geometry must be computed from `screenWidth`/`screenHeight` at creation
  (`src/spectatorwidgets.cpp`, `specLayerInit`).
- Not yet verified: rows with real players in the Players tab (colour icon, long names),
  colour chooser, host-only choosers and spectator button.

### Device testing notes

The game font defeats OCR (tesseract). Verify UI changes by pixel comparison between
screenshots, `dumpsys input_method` for the keyboard, and `logcat` for crashes. Some autohosts
mute free chat; that is host policy, not an app bug.

### Policy: spectate and chat only

The app never plays. Aco4's main removes the "Move to Players" button and declines a host's slot
offer (`SendPlayerSlotTypeRequest` in the spectator-decline edit). Player seats cannot be taken,
so the compact rows need no ready button; spectators become ready automatically
(`multiint.cpp`, "Spectators should automatically become ready"). Do not add play-only UI back.
