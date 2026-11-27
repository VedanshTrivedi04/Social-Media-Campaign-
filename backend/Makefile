# Works on a developer machine and inside the test container (`docker compose run test make ...`).
COMPOSE := docker compose -f ../docker-compose.yml
IN_CONTAINER := $(wildcard /.dockerenv)
RUN := $(if $(IN_CONTAINER),,uv run)

.PHONY: up down migrate seed api worker beat test test-local lint typecheck evals fmt

up:
	$(COMPOSE) up -d --build

down:
	$(COMPOSE) down

migrate:
	$(COMPOSE) run --rm api alembic upgrade head

seed:
	$(COMPOSE) run --rm api python -m app.scripts.seed

# Run one process on the host (needs `make up` for Postgres, Redis and MinIO).
api:
	$(RUN) uvicorn app.main:create_app --factory --reload --port 8000

worker:
	$(RUN) celery -A app.workers.celery_app worker -l info -Q generation,interactive,media,default

beat:
	$(RUN) celery -A app.workers.celery_app beat -l info

# Tests need real Postgres+pgvector, Redis and WeasyPrint, so they run in the test profile.
test:
ifeq ($(IN_CONTAINER),)
	$(COMPOSE) --profile test run --rm --build test make test-local
else
	$(MAKE) test-local
endif

# Coverage gate applies to the layers named in the acceptance criteria.
COVERED := app/services/*,app/ai/validators.py,app/ai/client.py,app/repositories/*

test-local:
	pytest -q --cov=app --cov-report=
	coverage report --include='$(COVERED)' --fail-under=85
	coverage report | tail -1

lint:
	$(RUN) ruff check .
	$(RUN) ruff format --check .

typecheck:
	$(RUN) mypy

fmt:
	$(RUN) ruff check --fix .
	$(RUN) ruff format .

# Calls real models: needs API keys and LLM_MODE=live.
evals:
	$(RUN) python -m evals.run
