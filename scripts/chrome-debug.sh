#!/usr/bin/env bash
# Relaunch Chrome with the DevTools port open so the agent can read pages
# you are already logged into. Your normal profile (and logins) are kept.
set -euo pipefail

PORT="${PORT:-9222}"

if curl -sf "http://127.0.0.1:${PORT}/json/version" >/dev/null 2>&1; then
  echo "Chrome is already listening on ${PORT}."
  exit 0
fi

echo "Closing existing Chrome so the profile lock is released..."
pkill -f "chrome" 2>/dev/null || true
sleep 3

PROFILE="${CHROME_PROFILE:-$HOME/.config/google-chrome}"
echo "Starting Chrome with --remote-debugging-port=${PORT} (profile: ${PROFILE})"
nohup google-chrome \
  --remote-debugging-port="${PORT}" \
  --user-data-dir="${PROFILE}" \
  >/dev/null 2>&1 &

for _ in $(seq 1 20); do
  if curl -sf "http://127.0.0.1:${PORT}/json/version" >/dev/null 2>&1; then
    echo "Ready: http://127.0.0.1:${PORT}"
    exit 0
  fi
  sleep 1
done

echo "Chrome did not expose the debug port. Try launching it manually." >&2
exit 1
