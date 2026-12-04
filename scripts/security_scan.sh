#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

echo "== Python dependency audit =="
python -m pip_audit -r backend/requirements.txt || true

echo "== Node dependency audit =="
(cd frontend && npm audit --omit=dev || true)

echo "== Container image scan =="
if command -v trivy >/dev/null 2>&1; then
  docker build -t uav-fleet-backend:1.0.0 backend
  docker build -t uav-fleet-frontend:1.0.0 frontend
  trivy image --exit-code 0 --severity HIGH,CRITICAL uav-fleet-backend:1.0.0
  trivy image --exit-code 0 --severity HIGH,CRITICAL uav-fleet-frontend:1.0.0
else
  echo "trivy not installed; skipping image scan"
fi