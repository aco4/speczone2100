# Speczone 2100

Watch Warzone 2100 multiplayer games live on an Android phone.

This is the Warzone 2100 **4.7.0** engine with the official 4.7.0 game data, rebuilt for Android
with a spectator-first interface. It speaks the same network protocol as the 4.7.0 desktop release,
so it can watch games hosted by anyone running 4.7.0.

## Good to know

- **Join before the match starts.** Warzone hosts stop accepting connections, spectators included,
  the moment a match begins, and remove it from the list. Pick a game that is still in its lobby
  and wait there with the players. This is how the 4.7.0 protocol works; an app cannot get around it.
- **A match cannot be rejoined.** If the connection drops, that match is over for you. The app
  keeps a match running, muted, while you briefly use other apps or turn the screen off.
- The host decides how many spectator slots there are. Games without a free one are greyed out.
- **Get in before the last player does.** A 4.7.0 host refuses everyone, spectators included, while
  all of its player seats are taken, even if spectator slots are free. Desktop spectators have the
  same problem; it is decided by the host.

## Touch controls

| On the battlefield | |
|---|---|
| Drag one finger | move the camera |
| Pinch | zoom |
| Twist two fingers | rotate |
| Drag two fingers up or down | tilt |
| Tap | select or press |
| Tap or drag on the minimap | jump there |
| Back | open or close the game menu |

Every match you watch is saved, and can be played again under **Watch a Replay**. Leave a match with
Back > Quit: if the app is closed by force instead, that replay is incomplete and won't open.

"DEBUG" next to the clock only means that no people are playing, just AI players.

In menus, drag up or down to scroll a list, and hold a finger on a button to read its tooltip.

## Building

Runs in WSL or Linux on x86-64. Everything goes into `~/speczone`; nothing needs root.
An installed Warzone 2100 4.7.0 supplies the data files.

```
scripts/01-toolchain.sh   # JDK 17, Android NDK r28c, build tools
scripts/02-deps.sh        # SDL3, OpenSSL, curl, OpenAL Soft and the other libraries
scripts/03-source.sh      # clean 4.7.0 source tree
scripts/05-engine.sh      # applies 04-patch.py, then compiles libmain.so
scripts/06-apk.sh         # packages and signs the APK
```

GitHub Actions runs the same build on every push to `main`. A release is built from `main` and
published with `gh workflow run android.yml -f tag=Speczone-2100-4.7.0-spec4`.

`scripts/test-host.sh` opens a private match between AI players on this PC, for testing.

To keep the frame rate up, the battlefield is drawn with 720 lines and scaled to the screen, and
shadows start on a lower quality. Text and menus use the full resolution.

- `engine/` new source files, copied into the 4.7.0 tree
- `data/` our own game data files (the logo), packaged next to the official ones
- `scripts/04-patch.py` edits to existing 4.7.0 files; `patches/` holds the resulting diff
- `android/` the Android app around the engine

The APK is signed with `~/speczone/speczone.keystore`. Keep that file and the `.pass` file next to
it: Android only accepts updates signed with the same key.

## Licence

Warzone 2100 is free software under the GNU GPL, version 2 or later. Speczone 2100 is released
under the GNU GPL, version 3: see `LICENSE`. The bundled game data comes from the official
release; its licences are in the APK under `assets/licenses`. If you give the APK to someone
else, give them this source as well.

Speczone 2100 is an unofficial build. Please don't report its bugs to the Warzone 2100 project.
