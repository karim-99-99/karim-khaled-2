#!/usr/bin/env bash
set -euo pipefail

python manage.py migrate --noinput
python manage.py seed --only-if-empty

# Starter plan is 0.5 CPU / 512MB. One sync worker was blocking the whole API
# while waiting on Neon across the Atlantic. Threads keep several requests moving.
# Recycle the worker before a slow leak can hit the 512MB cap and restart the service.
exec gunicorn config.wsgi:application \
  --bind "0.0.0.0:${PORT:-8000}" \
  --workers 1 \
  --threads 8 \
  --timeout 120 \
  --keep-alive 5 \
  --max-requests 800 \
  --max-requests-jitter 100 \
  --access-logfile - \
  --error-logfile - \
  --log-level info
