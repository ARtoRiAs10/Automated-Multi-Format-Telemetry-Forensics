#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

echo "Building images on a connected host..."
docker compose build

echo "Saving images..."
docker save uav-fleet-backend:1.0.0 uav-fleet-frontend:1.0.0 -o uav-fleet-images.tar

echo "Transfer uav-fleet-images.tar + repository to the air-gapped host, then:"
echo "  docker load -i uav-fleet-images.tar"
echo "  docker compose up -d"