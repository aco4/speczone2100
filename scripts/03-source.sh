#!/bin/bash
# Assemble a clean 4.7.0 engine tree in $WZSRC. With a local checkout in $WZREPO it
# reads from there and never changes it; otherwise it fetches upstream from GitHub.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/env.sh"
WZREPO=${WZREPO:-$HOME/warzone2100}
UPSTREAM=${WZUPSTREAM:-https://github.com/Warzone2100/warzone2100.git}
TAG=4.7.0
[ -e "$WZSRC" ] && { echo "$WZSRC already exists"; exit 0; }
if git -C "$WZREPO" rev-parse --git-dir >/dev/null 2>&1; then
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
else
  echo "no local repo at $WZREPO; cloning $UPSTREAM tag $TAG"
  git clone -q --depth 1 --branch "$TAG" "$UPSTREAM" "$WZSRC"
  cd "$WZSRC"
  git ls-tree -r "$TAG" | awk '$1==160000{print $3,$4}' | while read -r sha path; do
    case $path in data/*|pkg/*|tools/*|3rdparty/discord-rpc) continue;; esac
    git submodule update --init --depth 1 -- "$path" 2>/dev/null || git submodule update --init -- "$path"
    actual=$(git -C "$path" rev-parse HEAD)
    [ "$actual" = "$sha" ] || { echo "submodule $path at $actual, expected $sha"; exit 1; }
    echo "$sha $path"
  done
fi
git checkout -q -b speczone
echo "describe: $(git describe --exact-match)"
echo "annotated tags:"; git for-each-ref --format='%(objecttype) %(refname:short)' refs/tags | awk '$1=="tag"' | grep -vE '^tag v?[0-9]' || echo "(only version tags)"
du -sh "$WZSRC" --exclude=.git
