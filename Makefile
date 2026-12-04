.PHONY: help build up down logs test backend-test frontend-test seed demo clean run-backend run-frontend security backup offline helm-install k8s-deploy

help:
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-16s\033[0m %s\n", $$1, $$2}'

build: ## Build backend and frontend images
	docker compose build

up: ## Start the air-gapped stack
	docker compose up -d

down: ## Stop the stack
	docker compose down

logs: ## Tail stack logs
	docker compose logs -f

test: backend-test frontend-test ## Run all tests

backend-test: ## Run backend pytest suite
	cd backend && python -m pytest -q

run-backend: ## Run the FastAPI backend on :8000
	cd backend && python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

run-frontend: ## Run the Next.js frontend on :3000
	cd frontend && BACKEND_URL=http://localhost:8000 npm run dev

frontend-test: ## Lint, typecheck and build frontend
	cd frontend && npm run lint && npm run typecheck && npm run build

security: ## Dependency and image security scan
	./scripts/security_scan.sh

benchmark: ## Run the synthetic 20-log benchmark
	cd backend && python -m scripts.benchmark --logs 20 --repeats 3 --rss

real-log-benchmark: ## Run the real-log benchmark over ./logs
	cd backend && python -m scripts.real_log_benchmark --logs-dir ../logs --repeats 3 --output real-log-benchmark.json

backup: ## Back up the uav-data Docker volume
	./scripts/backup.sh

offline: ## Build and save images for air-gapped transfer
	./scripts/offline_install.sh

helm-install: ## Install the Helm chart
	helm upgrade --install uav-fleet deploy/helm/uav-fleet --namespace uav-fleet --create-namespace

k8s-deploy: ## Deploy raw Kubernetes manifests
	kubectl apply -f deploy/k8s

seed: ## Seed a 24-log synthetic demo fleet (backend container must be running)
	docker compose exec backend python -m scripts.seed_demo

demo: ## Generate an offline synthetic fault log
	python fetch_public_logs.py --synthetic --output ./logs

clean: ## Remove local build artifacts
	rm -rf backend/.pytest_cache backend/.data frontend/.next frontend/node_modules