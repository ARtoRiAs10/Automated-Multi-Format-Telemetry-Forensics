#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

STAMP=$(date -u +%Y%m%dT%H%M%SZ)
OUT="uav-backup-${STAMP}.tgz"

echo "Backing up the uav-data volume to ${OUT}..."
docker run --rm \
  -v uav-fleet-debrief_uav-data:/data:ro \
  -v "$PWD":/backup \
  alpine tar czf "/backup/${OUT}" -C /data .

echo "Backup complete: ${OUT}"