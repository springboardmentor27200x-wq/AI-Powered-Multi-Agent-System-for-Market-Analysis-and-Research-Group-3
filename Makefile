SHELL := /bin/bash
BACKEND := backend
FRONTEND := frontend

.PHONY: help setup db seed dev backend frontend test lint check record clean live-postgres stop-local evaluate e2e

help:
	@echo "setup     install backend + frontend dependencies"
	@echo "db        apply Alembic migrations"
	@echo "seed      sync the active stock directories"
	@echo "dev       run backend (:8000) and frontend (:5173)"
	@echo "live-postgres  launch the live dashboard with local PostgreSQL"
	@echo "stop-local      stop the local PostgreSQL app and retain data"
	@echo "evaluate  benchmark calculation accuracy, citations and workflow recovery"
	@echo "e2e       run the offline Playwright browser workflow"
	@echo "test      run the offline backend test suite"
	@echo "lint      ruff check backend"
	@echo "check     lint + test + frontend build"
	@echo "record    record a live fixture: make record SYMBOL=AAPL EXCHANGE=NASDAQ"

live-postgres:
	bash scripts/live-postgres.sh

stop-local:
	@test ! -d .postgres-live || touch .postgres-live/stop

evaluate:
	cd $(BACKEND) && uv run python -m app.evaluate

e2e:
	cd $(FRONTEND) && npm run e2e

setup:
	cd $(BACKEND) && uv sync
	cd $(FRONTEND) && npm install

db:
	cd $(BACKEND) && uv run alembic upgrade head

seed:
	cd $(BACKEND) && uv run python -m app.cli seed

backend:
	cd $(BACKEND) && uv run uvicorn app.main:app --reload --port 8000

frontend:
	cd $(FRONTEND) && npm run dev

dev:
	@trap 'kill 0' EXIT; \
	( cd $(BACKEND) && uv run uvicorn app.main:app --reload --port 8000 ) & \
	( cd $(FRONTEND) && npm run dev ) & \
	wait

test:
	cd $(BACKEND) && uv run pytest

lint:
	cd $(BACKEND) && uv run ruff check .

check: lint test
	cd $(FRONTEND) && npm run lint
	cd $(FRONTEND) && npm run test
	cd $(FRONTEND) && npm run build

record:
	@if [ -z "$(SYMBOL)" ]; then echo "usage: make record SYMBOL=AAPL EXCHANGE=NASDAQ [PERIOD=5Y]"; exit 1; fi
	cd $(BACKEND) && uv run python -m app.cli record $(SYMBOL) \
		$(if $(EXCHANGE),--exchange $(EXCHANGE),) --period $(or $(PERIOD),5Y)

clean:
	rm -f $(BACKEND)/app.db
	rm -rf $(FRONTEND)/dist
