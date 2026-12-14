# ShopPilot server image. GitHub Actions builds this on every push and Azure runs it.
# Owner: Abdul Hannan. You do not need Docker on your laptop; GitHub builds it.
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PORT=8000

WORKDIR /app

# Pango draws the invoice PDF text (WeasyPrint); HarfBuzz joins the Urdu letters.
# postgresql-client gives pg_dump for the nightly backup (server/ops.py); it can copy our PostgreSQL 16.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0 \
       postgresql-client \
    && rm -rf /var/lib/apt/lists/*

# Libraries first, so a code-only push does not reinstall them.
COPY requirements.txt .
RUN pip install -r requirements.txt

# Python parts of the project (.dockerignore leaves out frontend, docs, secrets).
COPY . .

# Run as a normal user, not root.
RUN useradd --create-home --uid 1000 shoppilot
USER shoppilot

# The commit id, shown at /health so everyone can see which push is live.
# RELEASE is the release tag (v0.5.0) when GitHub builds a release for the production server.
ARG GIT_SHA=dev
ARG RELEASE=
ENV GIT_SHA=${GIT_SHA} RELEASE=${RELEASE}

EXPOSE 8000
# server/start.sh: updates the database tables first if MIGRATE_ON_START=1, then starts the server.
CMD ["sh", "server/start.sh"]
