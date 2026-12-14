#!/usr/bin/env sh
# Installs /job-hunt as a global Claude Code skill that points at this folder.
# Usage (from the repo root):  sh scripts/install.sh
set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DEST="$HOME/.claude/skills/job-hunt"
mkdir -p "$DEST"
cp -R "$ROOT/.claude/skills/job-hunt/." "$DEST/"
if ! grep -q "Installed globally" "$DEST/SKILL.md"; then
  awk -v root="$ROOT" 'BEGIN{n=0} {print} /^---$/ {n++; if (n==2) print "\n> **Installed globally.** Project root: `" root "` - cd there before running any `python -m jobhunt` command.\n"}' \
    "$DEST/SKILL.md" > "$DEST/SKILL.md.tmp" && mv "$DEST/SKILL.md.tmp" "$DEST/SKILL.md"
fi
mkdir -p "$ROOT/me" "$ROOT/data" "$ROOT/output"
[ -f "$ROOT/me/profile.json" ] || cp "$ROOT/profile.example.json" "$ROOT/me/profile.json"
echo "Installed /job-hunt -> $DEST (project root: $ROOT)"
echo "Next: open Claude Code anywhere and run  /job-hunt setup"
