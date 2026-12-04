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
- Retention/cleanup for report PDFs, job records and abandoned batch temp dirs; disk-usage endpoint.
- Metrics endpoint protected by RBAC; async PDF generation with a configurable timeout.

### Detectors
- EKF innovation divergence and per-axis EKF innovation.
- FFT vibration and IMU clipping.
- GPS spoof/drop/position jump.
- Battery sag under load and cell delta.
- Compass, baro and airspeed innovation.
- RC link loss.
- Actuator saturation / control-loop mismatch.
- PX4 topic mapping for `sensor_mag`, `sensor_baro`, `vehicle_air_data`, `airspeed_validated`, `input_rc`, `magnetometer_bias_estimate`, `estimator_status_flags`, actuator outputs and torque/thrust setpoints.
- ArduPilot topic mapping for `MAG`, `BARO`, `ARSP`, `RCIN`, `RCOU` and NKF innovation fields.
- Per-airframe `airframe_profiles` baseline store with rolling median/MAD and threshold overrides.
- Bounded-memory streaming CSV ingestion and bounded-output `.ulg`/`.bin` ingestion.
- Golden sample regression tests and a real-log benchmark runner with detector counts, runtime, peak RSS and decode skips.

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
- Full streaming parsers for multi-GB `.ulg`/`.bin` (current path is bounded-output, not fully chunked).
- Real terrain/map tile layers (the 3D view uses a local grid).

These are optional for the current air-gapped single-node scope and can be added
without changing the detector or API contracts.

## Verification

```text
backend pytest:       33 passed
frontend lint:        ESLINT_EXIT:0
frontend typecheck:   TSC_EXIT:0
frontend build:       BUILD_EXIT:0
frontend e2e:         2 passed (Playwright)
benchmark (20 logs): ~0.079–0.087 s median (≈230–255 logs/s)
real-log benchmark:  3 sample logs, 0 errors, ~0.42 s median, ~56 MB peak RSS
sample demo:          DEMO_EXIT:0
```