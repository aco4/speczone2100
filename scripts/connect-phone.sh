#!/bin/bash
# Connects a phone over Wi-Fi for installing and testing. Keep it open while testing; Enter ends the connection.
set -uo pipefail
source "$(dirname "$0")/env.sh"
ADB=$TC/platform-tools/adb
cat <<'TXT'

  On the phone (it must be on the same Wi-Fi as this PC):
    1. Settings > About phone: tap "Build number" 7 times (skip if Developer options is already on)
    2. Settings > Developer options > Wireless debugging: turn it on, then tap the words to open it
    3. Tap "Pair device with pairing code"

TXT
"$ADB" start-server >/dev/null 2>&1
until read -rp "  IP address & port shown in that pairing window: " A && [ -n "$A" ] && "$ADB" pair "$A"; do
  echo "  That did not work. The window must still be open on the phone; its port and code change every time."
done
echo
echo "  Now close the pairing window. The Wireless debugging screen shows another IP address & port."
until read -rp "  IP address & port on that screen: " B && [ -n "$B" ] && "$ADB" connect "$B" | tee /dev/stderr | grep -q "^connected\|^already"; do
  echo "  That did not work, try again."
done
echo
"$ADB" devices -l
read -rp "  Connected. Leave this open while testing, and press Enter when testing is over. " _
"$ADB" disconnect; "$ADB" kill-server
