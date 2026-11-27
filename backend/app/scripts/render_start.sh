#!/usr/bin/env bash
# Render start command: migrate, seed, then serve (see app/scripts/serve.py).
set -euo pipefail

alembic upgrade head
python -m app.scripts.seed
exec python -m app.scripts.serve
