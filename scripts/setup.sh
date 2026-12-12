#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

python3 -m venv .venv
.venv/bin/pip install --quiet --upgrade pip wheel
.venv/bin/pip install --quiet -e .

if [ ! -f .env ]; then
  cp .env.example .env
  echo "Created .env (optional; only needed for API mode or Instagram)."
fi

if command -v npm >/dev/null 2>&1; then
  npm install --no-audit --no-fund
else
  echo "npm not found: motion variants and reference measurement are disabled."
  echo "Install Node.js 22+ and run: npm install"
fi

.venv/bin/clipforge init
.venv/bin/clipforge doctor

echo
echo "Next:"
echo "  1. .venv/bin/clipforge agent --check   (OpenCode bridge, no API key)"
echo "  2. Save your Google OAuth desktop client as data/credentials/client_secret.json"
echo "  3. .venv/bin/python scripts/youtube_oauth.py"
echo "  4. .venv/bin/python scripts/check_accounts.py"
echo "  .env is only needed for llm.mode: api or Instagram."
