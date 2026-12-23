#!/usr/bin/env bash
# Keep EAIAG's state in this repository instead of on a server.
#   sync.sh pull-data            fetch eaiag.db and story charts from the `data` branch (if it exists)
#   sync.sh push-data "message"  commit eaiag.db and story charts to the `data` branch, keeping history as a backup
#   sync.sh push-dir DIR BRANCH  replace BRANCH with the contents of DIR (site and review previews)
# Runs inside GitHub Actions; needs `contents: write` permission.
set -euo pipefail
REMOTE="${EAIAG_GIT_REMOTE:-https://x-access-token:${GITHUB_TOKEN:-}@github.com/${GITHUB_REPOSITORY:-}.git}"
DB="${EAIAG_DB_FILE:-data/eaiag.db}"
git config --global user.name "eaiag-bot"
git config --global user.email "eaiag-bot@users.noreply.github.com"

case "$1" in
  pull-data)
    mkdir -p "$(dirname "$DB")"
    if git ls-remote --exit-code --heads "$REMOTE" data >/dev/null 2>&1; then
      tmp="$(mktemp -d)"
      git clone -q --depth 1 --branch data "$REMOTE" "$tmp"
      cp "$tmp/eaiag.db" "$DB"
      if [ -d "$tmp/charts" ]; then mkdir -p "$(dirname "$DB")/charts" && cp -R "$tmp/charts/." "$(dirname "$DB")/charts/"; fi
      echo "Restored $DB from the data branch"
    else
      echo "No data branch yet: starting a new database"
    fi
    ;;
  push-data)
    tmp="$(mktemp -d)"
    if git ls-remote --exit-code --heads "$REMOTE" data >/dev/null 2>&1; then
      git clone -q --depth 1 --branch data "$REMOTE" "$tmp"
    else
      git init -q "$tmp" && git -C "$tmp" checkout -q -b data
    fi
    cp "$DB" "$tmp/eaiag.db"
    if [ -d "$(dirname "$DB")/charts" ]; then mkdir -p "$tmp/charts" && cp -R "$(dirname "$DB")/charts/." "$tmp/charts/"; fi
    git -C "$tmp" add -A
    git -C "$tmp" diff --cached --quiet || git -C "$tmp" commit -qm "${2:-Update data}"
    git -C "$tmp" push -q "$REMOTE" HEAD:data
    ;;
  push-dir)
    dir="$2"; branch="$3"; tmp="$(mktemp -d)"
    cp -R "$dir"/. "$tmp"/
    git init -q "$tmp" && git -C "$tmp" checkout -q -b "$branch"
    git -C "$tmp" add -A
    git -C "$tmp" commit -qm "Build $(date -u +%Y-%m-%dT%H:%MZ)"
    git -C "$tmp" push -q -f "$REMOTE" "HEAD:$branch"
    ;;
  *) echo "unknown action $1" >&2; exit 2 ;;
esac
