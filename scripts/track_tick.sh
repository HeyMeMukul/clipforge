#!/usr/bin/env bash
# Hourly analytics tick. Keeps one metrics snapshot per hour, per post.
# Install with:
#   (crontab -l 2>/dev/null; echo '7 * * * * $HOME/clipforge/scripts/track_tick.sh') | crontab -
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT" || exit 1
mkdir -p data
.venv/bin/clipforge track >> data/track.log 2>&1
