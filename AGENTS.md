# AGENTS.md

Speczone 2100 uses the Warzone 2100 4.7.0 engine. The engine is rebuilt for Android with a
spectator-first interface. Read `README.md` for the user view. This file is the handoff for
agents.

## Language rule

Use ASD-STE100 Simplified Technical English for all English text in this project. This rule
applies to documentation, code comments, commit messages, pull requests, issues, release notes,
and UI text.

Follow these rules:

- Use active voice and simple tenses.
- Keep instruction sentences to 20 words or less.
- Keep descriptive sentences to 25 words or less.
- Do not use semicolons.
- Use one term for one item.
- Use plain verbs instead of phrasal verbs.
- Keep code, commands, paths, numbers, and error text verbatim.
- Keep all facts, conditions, and limits of certainty.

## Hard rules

- **`scripts/04-patch.py` is the source of truth** for every change to existing engine files.
  Never edit only `~/speczone/warzone2100`. The next patch run overwrites that tree.
- Do not change game simulation, network protocol, or game data. A spectator that behaves
  differently from the host desynchronises.
- Stay compatible with 4.7.0. Use netcode major `0x4000`, minor `104`, and version tag `4.7.0`.
- Gate Android behaviour with `WZ_OS_ANDROID`. The patch defines this macro in
  `lib/framework/wzglobal.h`. Desktop must keep upstream behaviour.
- `scripts/05-engine.sh` generates `patches/speczone-4.7.0.patch`. Do not hand-edit it.

## Layout

| Path | Content |
|---|---|
| `scripts/04-patch.py` | All edits to 4.7.0 files |
| `engine/` | New source files. The build copies them into the 4.7.0 tree. |
| `android/` | Android app around the engine |
| `patches/` | Resulting diff, kept for the GPL source offer |
| `~/speczone/` | Toolchain, libraries, engine tree, and build output (outside the repo) |
| `~/speczone/warzone2100` | Patched engine tree. This is a git checkout of tag `4.7.0`. |
| `~/speczone/build-android` | CMake build with output `src/libmain.so` |
| `~/speczone/logs` | `engine-configure.log`, `engine-build.log` |

## Writing patch edits

`edit(path, old, new, count=1)` replaces exact text. `old` must match `count` times. The script
stops before it writes anything if `old` does not match. `before(path, anchor, extra)` and
`after(path, anchor, extra)` insert text around an anchor. Each file starts from
`git show 4.7.0:<path>`. Later edits see earlier edits.

- **Insert around upstream code. Do not retype it** in the replacement string. A past attempt
  retyped whole functions. It corrupted `"\""` escapes and left unbalanced braces.
- Use `before`, `after`, or the helper `desktop_only(path, start, end)`. The helper wraps the
  range from `start` up to `end` in `#if !defined(WZ_OS_ANDROID)`. The range does not include
  `end`.
- For an Android variant of a function, insert an `#if ... return; #endif` block at the necessary
  line.
- Check that `#if` and `#endif` do not cross a function boundary.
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

`05-engine.sh` ends with `ls libmain.so` **even when the build fails**. A stale file may be
listed. Check for errors:

```bash
grep -E "error:|FAILED" ~/speczone/logs/engine-build.log
```

Package and sign the APK. Use the data paths below on this PC (Flatpak Warzone 4.7.0):

```bash
export GAMEDATA=/var/lib/flatpak/app/net.wz2100.wz2100/x86_64/stable/active/files/share/warzone2100
export GAMEDOC=/var/lib/flatpak/app/net.wz2100.wz2100/x86_64/stable/active/files/share/doc/warzone2100
bash scripts/06-apk.sh                   # writes Speczone-2100-4.7.0-spec1.apk
```

The first-time setup uses `01-toolchain.sh`, `02-deps.sh`, and `03-source.sh`. This setup is
already complete here.

## Releases through GitHub Actions

`.github/workflows/android.yml` builds the APK on every push to `main`. It uploads the APK as a
workflow artifact. Signing uses the same keystore as local builds. The repo secrets
`SPECZONE_KEYSTORE_BASE64` and `SPECZONE_KEYSTORE_PASS` store this keystore.

When the user says "release <tag>" (tag form `Speczone-2100-<version>-spec<N>`):

1. Merge every branch into `main`. Push `main` to `fork`.
2. Trigger the workflow from `main`:
   `gh workflow run android.yml --repo mcmspd/speczone2100 --ref main -f tag=<tag>`
3. The workflow fails if the build is not from `main`. It also fails if any remote branch is not
   merged into `main`. It compiles from `main`. It moves the tag to that commit. It replaces any
   existing release for the tag. It attaches the APK.

## Device testing

Test tablet: Samsung `SM_P610`, Mali-G72, 2000x1200 screenshots. The wireless adb port changes
each session. Port `192.168.1.27:40993` no longer responds. The mDNS name is stable:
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

Take the screenshot first. Read it in a later step, not in parallel. Game list rows change, so
read coordinates from a fresh screenshot. In the lobby: Spectators tab about (1243,216), quick
chat `+` (664,981), and chat edit box (1000,981).

Public autohost rooms are real servers with real people. Join empty ones and send little chat.
For private tests, use `bash scripts/test-host.sh start|go|log|stop` (AI match, port 2100).

## Work state (2026-12-27)

Git: branch `main`, based on `origin/main` (`aco4/speczone2100`, 9f98497, spec3). `origin` is
`aco4/speczone2100`. `fork` is `mcmspd/speczone2100`. Upstream includes PR #7 (Mali shader).
Aco4's main already has its own quick chat fix, system-bar handling, new icons, and own data
packaging (`data/`). **PR #10 is open at aco4/speczone2100**: compact lobby, hide-empty-games
default, and stats button at bottom centre (commits `e2befaf`, `3d27f38`).

Main includes the compact Android lobby, the bottom-centre button row, and spec4. Do not commit
the APK, the `.txt` log, or `scripts/__pycache__/`.

### Quick chat keyboard (fork issue #1)

`ChatBoxWidget::closeQuickChatOverlay()` auto-clicked the edit box. This action opened the
on-screen keyboard. The click now runs only if `wzSeemsLikeNonTouchPlatform()` (aco4's edit).
Checked on the device: quick chat posts with `mInputShown=false`. Tapping the chat edit box
gives `mInputShown=true`. Note: many autohosts mute free chat. A `C` in the chat box after quick
chat is normal, not a bug.

### Compact Android lobby

- Options shows only Room Name and Map. The UI does not create Match Options and Limits.
- Player rows are 13 px (38 on desktop). They show only colour and name. Empty slots say
  `Open`, `Closed`, or `Spectator`.
- The Players panel is 155 px, so Chat starts higher.
- The colour chooser keeps its upstream size (68 px).
- "Add spectator slot" follows the last spectator row. Ten rows fill the panel.

### Checks for the current build

The tablet ran `Speczone-2100-4.7.0-spec3.apk` from `android-lobby-ui` (aco4 main + compact
lobby). The test joined an autohost room.

- Passed: compact Options, `Open` player rows, Spectators tab, and taller Chat.
- Passed: quick chat posts with the keyboard hidden (`mInputShown=false`). A tap on the chat edit
  box opens the keyboard (`mInputShown=true`).
- Passed: aco4's features remain intact. The status bar stays hidden. Spectator decline works.
  The player name is `Speczone`.
- Passed: the lobby browser enables "Hide Empty Games" by default (`filterEmpty = true`, Android
  only). The other three filters keep upstream defaults.
- Passed: player stats button at bottom centre, twice the icon size, checked on device.
  The overlay form never lays out its children. A `setCalcLayout` on the button never fires.
  Compute the geometry from `screenWidth`/`screenHeight` at creation
  (`src/spectatorwidgets.cpp`, `specLayerInit`).
- Not yet checked: rows with real players in the Players tab (colour icon, long names), colour
  chooser, host-only choosers, and spectator button.

### Device testing notes

The game font defeats OCR (tesseract). Check UI changes with pixel comparison between
screenshots. Use `dumpsys input_method` for the keyboard. Use `logcat` for crashes. Some
autohosts mute free chat. This is host policy, not an app bug.

### Policy: spectate and chat only

The app never plays. Aco4's main removes the "Move to Players" button. It declines a host's slot
offer (`SendPlayerSlotTypeRequest` in the spectator-decline edit). Player seats cannot be taken,
so the compact rows need no ready button. Spectators become ready automatically
(`multiint.cpp`, "Spectators should automatically become ready"). Do not add play-only UI back.
