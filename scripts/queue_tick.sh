#!/usr/bin/env bash
# Cron-safe publish tick. Publishes at most one due item per run.
# Install with:
#   (crontab -l 2>/dev/null; echo '*/5 * * * * $HOME/clipforge/scripts/queue_tick.sh') | crontab -
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT" || exit 1
mkdir -p data
.venv/bin/clipforge queue run --limit 1 >> data/publish_queue.log 2>&1
