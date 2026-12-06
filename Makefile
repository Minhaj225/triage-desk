SHELL := /bin/bash
.DEFAULT_GOAL := help

COMPOSE ?= docker compose
BACKEND_DIR := backend
FRONTEND_DIR := frontend
VENV := $(CURDIR)/$(BACKEND_DIR)/.venv
BIN := $(VENV)/bin
PYTHON ?= python3.12

# Host-side commands reach services through published ports. Containers get
# their own DATABASE_URL/REDIS_URL from Compose in later phases.
HOST_DATABASE_URL ?= postgresql+psycopg://triage:triage@localhost:5432/triagedesk
HOST_REDIS_URL ?= redis://localhost:6379/0

.PHONY: help install env up down migrate seed train eval test lint typecheck \
	web-build web-test e2e screenshots check dev-api dev-worker dev-web openapi loadtest chaos audit

help: ## Show available targets
	@grep -E '^[a-zA-Z0-9_-]+:.*?## ' $(MAKEFILE_LIST) \
		| awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-12s\033[0m %s\n", $$1, $$2}'

env: ## Create .env from .env.example if missing
	@test -f .env || (cp .env.example .env && echo "created .env from .env.example")

install: ## Install backend and frontend dependencies
	$(PYTHON) -m venv $(VENV)
	$(BIN)/pip install --upgrade pip
	$(BIN)/pip install -e "$(BACKEND_DIR)[dev]"
	cd $(FRONTEND_DIR) && npm install
	$(BIN)/pre-commit install

up: ## Build and start the full local stack (db, redis, api, worker, beat, web)
	$(COMPOSE) up -d --build

down: ## Stop and remove the Compose services
	$(COMPOSE) down

migrate: ## Apply Alembic migrations to the host-reachable database
	cd $(BACKEND_DIR) && DATABASE_URL="$(HOST_DATABASE_URL)" $(BIN)/alembic upgrade head

seed: ## Submit ~150 demo tickets through the running API
	cd $(BACKEND_DIR) && $(BIN)/python -m scripts.seed_demo

train: ## Train the classifier and write the committed artifact
	cd $(BACKEND_DIR) && $(BIN)/python -m ml.train

eval: ## Evaluate classifier and dedupe, writing docs/eval.md
	cd $(BACKEND_DIR) && $(BIN)/python -m ml.evaluate
	cd $(BACKEND_DIR) && $(BIN)/python -m ml.evaluate_dedupe

test: ## Run backend tests
	cd $(BACKEND_DIR) && $(BIN)/pytest

lint: ## Lint backend and frontend
	cd $(BACKEND_DIR) && $(BIN)/ruff check .
	cd $(BACKEND_DIR) && $(BIN)/ruff format --check .
	cd $(FRONTEND_DIR) && npm run lint

typecheck: ## Typecheck backend and frontend
	cd $(BACKEND_DIR) && $(BIN)/mypy app scripts ml
	cd $(FRONTEND_DIR) && npm run typecheck

web-build: ## Build the frontend
	cd $(FRONTEND_DIR) && npm run build

web-test: ## Run frontend component tests
	cd $(FRONTEND_DIR) && npm run test

e2e: ## Run the Playwright flow against the running web app
	cd $(FRONTEND_DIR) && npm run test:e2e

screenshots: ## Capture README screenshots and the demo GIF
	cd $(FRONTEND_DIR) && npm run screenshots

openapi: ## Export the OpenAPI document to docs/openapi.json
	cd $(BACKEND_DIR) && $(BIN)/python -m scripts.export_openapi

check: lint typecheck test web-test web-build ## Run the full local quality gate

dev-api: ## Run the API on the host with reload
	cd $(BACKEND_DIR) && DATABASE_URL="$(HOST_DATABASE_URL)" REDIS_URL="$(HOST_REDIS_URL)" \
		$(BIN)/uvicorn app.main:app --reload --port 8000

dev-worker: ## Run a Celery worker on the host
	cd $(BACKEND_DIR) && DATABASE_URL="$(HOST_DATABASE_URL)" REDIS_URL="$(HOST_REDIS_URL)" \
		$(BIN)/celery -A app.workers.celery_app worker --loglevel=INFO --concurrency=2

dev-web: ## Run the frontend dev server
	cd $(FRONTEND_DIR) && npm run dev

loadtest: ## Run the ingest load test; pass LOADTEST_ARGS="--count 200"
	cd $(BACKEND_DIR) && $(BIN)/python -m scripts.loadtest $(LOADTEST_ARGS)

chaos: ## Run the worker crash test; pass CHAOS_ARGS="--runs 2"
	cd $(BACKEND_DIR) && $(BIN)/python -m scripts.chaos_test $(CHAOS_ARGS)

audit: ## Audit Python and npm dependencies
	cd $(BACKEND_DIR) && $(BIN)/pip-audit
	cd $(FRONTEND_DIR) && npm audit
