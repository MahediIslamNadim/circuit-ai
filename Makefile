.PHONY: test test-backend test-frontend test-fast test-cov test-e2e lint typecheck install

# ── Install ────────────────────────────────────────────────
install:
	cd backend && pip install -r requirements.txt && pip install pytest-cov
	cd frontend && npm ci

# ── Backend Tests ──────────────────────────────────────────
test-backend:
	cd backend && PYTHONPATH=. pytest -q --tb=short

test-backend-cov:
	cd backend && PYTHONPATH=. pytest -q --tb=short \
		--cov=app --cov-report=term-missing --cov-report=html

test-backend-fast:
	cd backend && PYTHONPATH=. pytest -q --tb=short \
		--ignore=tests/test_integration.py \
		--ignore=tests/test_pipeline_v2.py

# ── Frontend Tests ─────────────────────────────────────────
test-frontend:
	cd frontend && npx vitest run

test-frontend-cov:
	cd frontend && npx vitest run --coverage

# ── Combined ───────────────────────────────────────────────
test: test-backend test-frontend

test-fast: test-backend-fast test-frontend

test-cov: test-backend-cov test-frontend-cov

# ── E2E ────────────────────────────────────────────────────
test-e2e:
	cd frontend && npx playwright test

# ── Lint ───────────────────────────────────────────────────
lint:
	cd backend && ruff check app/ --fix
	cd frontend && npm run lint

typecheck:
	cd frontend && npm run build

# ── All ────────────────────────────────────────────────────
ci: test lint typecheck
