#!/bin/sh
# Starts ShopPilot inside the Docker image (Azure runs this). Owner: Abdul Hannan.
#
# MIGRATE_ON_START=1 (App Setting, set on both the test and the production server): first bring the
# database tables up to date with Ali's migrations (alembic upgrade head), so a deploy or release needs
# no extra step. If that fails the server does not start and the deploy's /health check fails.
# Going back to an older version does not undo a database update. See docs/RUNBOOK.md case E.
set -e

if [ "$MIGRATE_ON_START" = "1" ]; then
    echo "MIGRATE_ON_START=1: updating the database tables (alembic upgrade head)"
    (cd backend && python -m alembic upgrade head)
fi

exec uvicorn server.main:app --host 0.0.0.0 --port "${PORT:-8000}" --proxy-headers --forwarded-allow-ips='*'
