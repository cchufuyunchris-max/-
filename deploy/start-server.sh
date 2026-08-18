#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VENV_DIR="${DATA_JOURNAL_VENV:-$ROOT_DIR/.venv}"

if [[ ! -x "$VENV_DIR/bin/gunicorn" ]]; then
  echo "未找到 Gunicorn：$VENV_DIR/bin/gunicorn" >&2
  echo "请先执行：python3 -m venv .venv && .venv/bin/pip install -r requirements.txt" >&2
  exit 1
fi

export DATA_JOURNAL_JOBS_DIR="${DATA_JOURNAL_JOBS_DIR:-$ROOT_DIR/data-journal-tool/jobs}"
export DATA_JOURNAL_MAX_UPLOAD_MB="${DATA_JOURNAL_MAX_UPLOAD_MB:-80}"
export DATA_JOURNAL_JOB_RETENTION_HOURS="${DATA_JOURNAL_JOB_RETENTION_HOURS:-24}"

exec "$VENV_DIR/bin/gunicorn" \
  --chdir "$ROOT_DIR/data-journal-tool" \
  --bind "${DATA_JOURNAL_BIND:-127.0.0.1:8765}" \
  --workers "${DATA_JOURNAL_WORKERS:-1}" \
  --timeout "${DATA_JOURNAL_TIMEOUT:-300}" \
  --access-logfile - \
  --error-logfile - \
  wsgi:app

