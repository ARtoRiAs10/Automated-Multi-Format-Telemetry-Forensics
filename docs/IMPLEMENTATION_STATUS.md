# Implementation status

## Implemented

### Core platform
- FastAPI backend with air-gapped API, security headers, request IDs and structured JSON logs.
- PX4 `.ulg`, ArduPilot `.bin/.dat/.tlog`, MAVLink `.log`, CSV sample and synthetic ingestion.
- SQLite persistence, compressed log archives, bounded retention, audit trail and maintenance sign-off.
- API-key authentication with `viewer` / `analyst` / `maintainer` / `admin` roles.
- Background job queue for scans and batches with progress polling.
- Prometheus metrics endpoint and Grafana dashboard.
- Rate limiting, upload size/batch limits, magic-byte validation and safe directory scanning.

### Detectors
- EKF innovation divergence and per-axis EKF innovation.
- FFT vibration and IMU clipping.
- GPS spoof/drop/position jump.
- Battery sag under load and cell delta.
- Compass, baro and airspeed innovation.
- RC link loss.

### Frontend
- Next.js 14 + TypeScript + Tailwind + shadcn-style UI primitives.
- Framer Motion transitions, animated health ring, staggered cards and hover effects.
- Fleet dashboard, search/sort/source filters, upload queue, directory scan UI.
- 3D replay, synchronized telemetry, anomaly filters, keyboard shortcuts, deep links.
- JSON/CSV export, report link copy and maintenance sign-off.
- Side-by-side `/compare` page, light/dark theme, mobile navigation, error boundaries.

### Deployment
- Docker Compose, Helm chart, raw Kubernetes manifests, HPA, PVC and probes.
- CI with tests, builds, SBOM and Trivy scans.
- Offline image transfer, backup and security-scan scripts.

## Deliberately not implemented
- Cloud object storage / S3-compatible blob storage.
- Multi-tenant namespaces and per-tenant quotas.
- Antivirus scanning of uploads.
- DOCX report export.
- Full i18n / translation catalog.
- OpenTelemetry collector integration (metrics and structured logs are present).
- Streaming/chunked parsers for multi-GB logs.
- Real terrain/map tile layers (the 3D view uses a local grid).

These are optional for the current air-gapped single-node scope and can be added
without changing the detector or API contracts.

## Verification

```text
backend pytest:       18 passed
frontend typecheck:   TSC_EXIT:0
frontend build:       BUILD_EXIT:0
benchmark (20 logs): ~0.074–0.095 s median
sample demo:          DEMO_EXIT:0
```