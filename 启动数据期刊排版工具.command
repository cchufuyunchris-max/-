#!/bin/zsh
set -e
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$SCRIPT_DIR/data-journal-tool"
open "http://127.0.0.1:${DATA_JOURNAL_PORT:-8765}"
if [[ -x "$SCRIPT_DIR/.venv/bin/python" ]]; then
  exec "$SCRIPT_DIR/.venv/bin/python" app.py
fi
exec python3 app.py
