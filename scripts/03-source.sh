#!/bin/bash
# Assemble a clean 4.7.0 engine tree in $WZSRC. Only reads from $WZREPO; never changes it.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/env.sh"
WZREPO=${WZREPO:-$HOME/warzone2100}
TAG=4.7.0
[ -e "$WZSRC" ] && { echo "$WZSRC already exists"; exit 0; }
git clone -q --local --no-checkout "$WZREPO" "$WZSRC"
cd "$WZSRC"
git checkout -q --detach "$TAG"
# Fill in the submodules the engine needs at the exact commits 4.7.0 records.
# Game data is not needed: the official 4.7.0 data files are used as they are.
git ls-tree -r "$TAG" | awk '$1==160000{print $3,$4}' | while read -r sha path; do
  case $path in data/*|pkg/*|tools/*|3rdparty/discord-rpc) continue;; esac
  mkdir -p "$path"
  git -C "$WZREPO/$path" archive "$sha" | tar -x -C "$path"
  echo "$sha $path"
done
git checkout -q -b speczone
echo "describe: $(git describe --exact-match)"
echo "annotated tags:"; git for-each-ref --format='%(objecttype) %(refname:short)' refs/tags | awk '$1=="tag"' | grep -vE '^tag v?[0-9]' || echo "(only version tags)"
du -sh "$WZSRC" --exclude=.git
