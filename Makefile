.PHONY: install dev-backend dev-frontend test lint build docker-up

install:
	cd backend && pip install -e ".[dev]"
	cd frontend && npm ci

dev-backend:
	cd backend && MRM_ADMIN_PASSWORD=$${MRM_ADMIN_PASSWORD:-changeme123} uvicorn app.main:app_factory --factory --reload --port 8000

dev-frontend:
	cd frontend && npm run dev

test:
	cd backend && pytest -q
	cd frontend && npm test

lint:
	cd backend && ruff check . && ruff format --check .
	cd frontend && npm run typecheck

build:
	cd frontend && npm run build

docker-up:
	docker compose up -d --build
