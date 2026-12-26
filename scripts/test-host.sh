#!/bin/bash
# A private test match on this PC: the official Warzone 2100 4.7.0, headless, AI players only, spectators welcome.
#   test-host.sh start    open the game room (port 2100) and wait
#   test-host.sh go       make the host ready; the match starts once a spectator is in the room and ready too
#   test-host.sh log      show the host's log
#   test-host.sh stop     shut it down
# One player seat stays empty: a 4.7.0 host refuses spectators too once every human seat is taken.
# Its settings live in their own folder, and it is never announced on the public lobby.
set -euo pipefail
D=${SZ:-$HOME/speczone}/testhost
case "${1:-}" in
start)
  if [ -f "$D/pid" ] && kill -0 "$(cat "$D/pid")" 2>/dev/null; then echo "already running"; exit 1; fi
  rm -rf "$D"; mkdir -p "$D/cfg/autohost"
  # An address nobody listens on, in place of the public lobby server
  printf '[General]\nlobbyserver=127.0.0.1:9\nplayerName=Test Host\n' > "$D/cfg/config"
  cat > "$D/cfg/autohost/speczone.json" <<'JSON'
{
	"locked": { "power": true, "alliances": true, "teams": true, "difficulty": true, "ai": true, "scavengers": true, "position": true, "bases": true },
	"challenge": {
		"map": "Sk-Rush", "maxPlayers": 4, "scavengers": 0, "alliances": 2, "powerLevel": 2, "bases": 3,
		"name": "Speczone test match", "techLevel": 1, "spectatorHost": true, "openSpectatorSlots": 3
	},
	"player_0": { "team": 0, "ai": "multiplay/skirmish/nb_generic.js", "difficulty": "Hard", "name": "Alpha" },
	"player_1": { "team": 0, "ai": "multiplay/skirmish/nb_generic.js", "difficulty": "Hard", "name": "Bravo" },
	"player_2": { "team": 1, "ai": "multiplay/skirmish/nb_generic.js", "difficulty": "Hard", "name": "Charlie" },
	"player_3": { "team": 1 }
}
JSON
  mkfifo "$D/in"
  # Hold the command pipe open for as long as the host runs
  BIN=$(command -v warzone2100)
  setsid nohup bash -c "exec 9<>'$D/in'; echo \$\$ > '$D/pid'; exec '$BIN' --configdir='$D/cfg' --autohost=speczone.json --headless --nosound --autohost-not-ready --enablecmdinterface=stdin --portmapping=0 --debug=error <&9" > "$D/log" 2>&1 < /dev/null &
  for _ in $(seq 60); do sleep 1; ss -ltn | grep -q ':2100 ' && { echo "room open on port 2100"; exit 0; }; done
  echo "the room did not open"; tail -40 "$D/log"; exit 1 ;;
go) echo "set host ready 1" > "$D/in"; sleep 2; tail -5 "$D/log" ;;
status) echo "status" > "$D/in"; sleep 1; tail -3 "$D/log" | cut -c1-3000 ;;
log) tail -"${2:-40}" "$D/log" | cut -c1-400 ;;
stop)
  P=$(cat "$D/pid"); kill -0 "$P" 2>/dev/null || { echo "not running"; exit 0; }
  echo "shutdown now" > "$D/in"
  for _ in $(seq 10); do sleep 1; kill -0 "$P" 2>/dev/null || break; done
  kill "$P" 2>/dev/null || true; sleep 1; echo stopped ;;
*) sed -n 2,7p "$0" ;;
esac
