#!/bin/sh
# Starts ShopPilot inside the Docker image (Azure runs this). Owner: Abdul Hannan.
#
# MIGRATE_ON_START=1 (App Setting, production server): first bring the database tables up to date
# with Ali's migrations (alembic upgrade head), so a release needs no extra step. If that fails the
# server does not start, the deploy's /health check fails, and the old version keeps running.
# Without it (test server) migrations stay a manual step: docs/RUNBOOK.md case E.
set -e

if [ "$MIGRATE_ON_START" = "1" ]; then
    echo "MIGRATE_ON_START=1: updating the database tables (alembic upgrade head)"
    (cd backend && python -m alembic upgrade head)
fi

exec uvicorn server.main:app --host 0.0.0.0 --port "${PORT:-8000}" --proxy-headers --forwarded-allow-ips='*'
