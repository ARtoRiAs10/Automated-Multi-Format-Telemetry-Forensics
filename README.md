# UAV Fleet Flight-Debrief & Fault Diagnostics Platform

Production-grade, **air-gapped** post-flight diagnostics for PX4 and ArduPilot fleets.
The platform ingests real flight logs, runs statistical/signal-processing anomaly detectors,
replays the flight in synchronized 3D + 2D, and exports an incident/compliance PDF — with
**zero external CDN, API, font, map or telemetry dependencies**.

```
┌──────────────────────────────┐
│ Next.js 14 + R3F + Recharts  │  :3000
│ fleet dashboard / 3D replay  │
└──────────────┬───────────────┘
               │ /api/* (Next rewrite, same origin)
┌──────────────▼───────────────┐
│ FastAPI + pyulog + pymavlink │  :8000
│ ingestion → detectors → PDF  │
└──────────────┬───────────────┘
               │
        /data (named volume: reports)
```

## Quick start (Docker, offline runtime)

```bash
docker compose up --build -d
# open http://localhost:3000
```

The compose stack has no external network dependency at runtime. The default bridge
network is internal to the compose project; only the frontend port `3000` is published.

### Air-gapped installation on a disconnected workstation

```bash
# On a connected build host
docker compose build
docker save uav-fleet-backend:1.0.0 uav-fleet-frontend:1.0.0 -o uav-fleet-images.tar

# Transfer the tar + this repository to the air-gapped host, then
docker load -i uav-fleet-images.tar
docker compose up -d
```

No `npm install`, `pip install`, CDN fetch or model download happens at runtime.

## Local development

Backend:

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Frontend (expects backend on `:8000`; override with `BACKEND_URL`):

```bash
cd frontend
npm ci
npm run dev
```

Open `http://localhost:3000`. The Next.js rewrite proxies `/api/*` to the backend, so
there is no CORS configuration and no cross-origin exposure.

## Sample dataset

A fully offline sample fleet and expected engine output are in `samples/`:

```bash
./samples/run_demo.sh          # ingest sample_flight.csv, print analysis + PDF
python samples/generate_samples.py
```

See `samples/README.md` for the CSV schema, expected anomalies and a step-by-step
engine walkthrough.

## Real multi-format ingestion

| Format | Parser | Notes |
|---|---|---|
| PX4 `.ulg` | `pyulog` | attitude, local/global position, GPS, battery, sensor_combined, EKF innovations/test ratios |
| ArduPilot `.bin` / `.dat` | `pymavlink` DataFlash | ATT, GPS/GPS2, IMU, BAT, EKF/XKF/NKF innovation fields |
| `.log` | `pymavlink` | TLOG/stream fallback |
| `.csv` | built-in sample parser | demo/quick engine walkthrough; `t` column required |
| synthetic | deterministic generator | offline CI, demos, 4 injected fault classes |

### Test against real public logs

```bash
# Download one or more public logs (nothing is uploaded)
python fetch_public_logs.py --url https://example.org/flight.ulg
python fetch_public_logs.py --from-file urls.txt --output ./logs

# Fully offline CI / demo
python fetch_public_logs.py --synthetic --output ./logs
```

Where to get public logs:

1. **PX4 Flight Review** — <https://review.px4.io/>; load a public log and use its
   Download/Export action to save the original `.ulg`.
2. **PX4 issue tracker / forums** — `.ulg` attachments on reported bugs.
3. **ArduPilot** — Mission Planner or MAVProxy can download DataFlash `.bin` logs from
   the flight controller; the ArduPilot issue tracker and forums publish `.bin` attachments.
4. **Your own fleet** — copy `.ulg` / `.bin` files from the flight-controller SD card.

Ingest through the UI (`/upload`), or scan a mounted directory:

```bash
curl -X POST http://localhost:8000/api/fleet/scan \
  -H 'Content-Type: application/json' \
  -d '{"directory":"/data/logs","limit":100}'
```

For a 20+ log fleet demo without network access:

```bash
cd backend && python -m scripts.seed_demo
```

## Signal-processing anomaly engine

All detectors are robust to missing channels and never raise into the request path.

| Detector | Method | Evidence produced |
|---|---|---|
| `ekf_innovation_divergence` | Robust median/MAD z-score over EKF innovation or normalised test ratios; contiguous-region grouping | z-score, baseline, duration, innovation series |
| `imu_vibration_clipping` | FFT band-energy ratio, sliding frame RMS z-score, rail-clipping runs | dominant frequency, band ratio, clip fraction |
| `gps_spoof_or_drop` | Satellite-count collapse, HDOP robust z-score, fix degradation, haversine position-jump vs. reported speed | min sats, max HDOP/z, ground speed, jump flag |
| `battery_sag_under_load` | Rolling voltage/current correlation, load-conditioned sag relative to low-current baseline | correlation, sag V/%, peak current, min voltage |
| `compass_interference` | Robust z-score on magnetometer innovation | z-score, baseline, duration |
| `baro_innovation_divergence` | Robust z-score on barometric innovation | z-score, baseline, duration |
| `airspeed_innovation_divergence` | Robust z-score on airspeed innovation | z-score, baseline, duration |
| `ekf_axis_innovation` | Per-axis EKF innovation robust z-score | axis, z-score, duration |
| `rc_link_loss` | RC link-quality threshold with contiguous-region grouping | min RC LOS, duration |
| `battery_cell_delta` | Cell-to-cell voltage delta threshold | max cell delta, duration |
| `actuator_saturation` | Sustained motor/servo rail pinning with high rate, RC loss or all-channel saturation | saturation fraction, peak rate, min RC, duration |

Each anomaly carries severity (`low`→`critical`), start/end/peak timestamps, human-readable
detail, metrics, downsampled evidence and recommended maintenance checks. Fleet mode
aggregates health scores, severity mix, anomaly classes and recommended actions across
20+ logs.

## 3D replay & synchronized telemetry

* React Three Fiber Catmull-Rom trajectory spline with orbit controls and a time-synchronized marker.
* Recharts telemetry (altitude, battery, EKF innovation, IMU magnitude) with anomaly bands and click-to-seek.
* Clickable anomaly sidebar seeks the 3D marker and all charts to the fault timestamp.
* Playback controls: play/pause, scrub, 0.5×–4× speed, reset; keyboard shortcuts (Space, ←/→, R).
* Copy report link (with replay timestamp) and download the full analysis as JSON or anomalies as CSV.
* Anomaly sidebar severity filters with live counts.
* Upload page can scan a trusted mounted directory through `/api/fleet/scan`.

## UI & motion

* shadcn-style UI primitives (Button, Card, Badge, Progress, Skeleton, AnimatedNumber) built locally with Tailwind.
* Framer Motion page transitions, staggered card reveals, animated health ring, hover physics and animated timeline state.
* Responsive dark glassmorphism shell with an animated ambient grid/aurora background and no external fonts or assets.
* Dashboard log search and source filtering; animated upload queue/results; reduced-motion support.
* Fleet health A–F grade and an empty-state one-click synthetic demo loader.
* Light/dark theme toggle, mobile navigation drawer, error boundaries, skip-to-content link.
* Side-by-side multi-log comparison page at `/compare`.

## Performance

Benchmark synthetic fleet analysis (20 logs × 60 s, 3 runs, host CPU):

```bash
cd backend
python -m scripts.benchmark --logs 20 --repeats 3
```

Three optimisation iterations (latest run):

| Iteration | Change | Median |
|---|---|---|
| baseline | per-frame Welch PSD | 0.495 s |
| 1 | vectorised per-frame FFT | 0.098 s |
| 2 | manual anomaly dicts (no deep copy) | 0.093 s |
| 3 | full-signal FFT + partition thresholds + max-rail clipping | 0.074 s |
| 4 | cached Hann windows + zero-copy series + cumulative moving average | 0.058 s |
| 5 | equirectangular GPS distance + manual correlation | 0.054 s |
| 6 | custom median + fast finite percentile | 0.052 s |
| 7 | custom percentile + slice downsample + max/min rail | 0.047 s |
| 8 | percentile medians in GPS/EKF/battery | 0.041 s |
| 9 | cached rfftfreq + real/imag power | 0.042 s |
| 10 | flatnonzero contiguous-region grouping | 0.045 s |

Three consecutive 5-run validations: **0.045 s, 0.041 s, 0.043 s** (median 0.041 s).

Result: the 4-detector pipeline reached ~12× faster (≈500 logs/s). With the expanded 11-detector set the current median is ~0.079–0.087 s per 20 logs (≈230–255 logs/s); all 33 tests pass.

## Persistence, auth & operations

* **SQLite persistence** (`fleet.db`) plus compressed NumPy log archives under `DATA_DIR/logs`; survives restarts.
* **API-key auth + RBAC** (`viewer`, `analyst`, `maintainer`, `admin`) via `API_KEYS`; set `AUTH_REQUIRED=true` to fail closed.
* **Background jobs** for fleet scans/batches with progress and result polling at `/api/jobs`.
* **Audit trail** for ingest, delete, scan, sign-off and job events.
* **Maintenance sign-off** (`POST /api/logs/{id}/signoff`) included in the PDF and JSON bundle.
* **Prometheus metrics** at `/metrics` (RBAC-protected); structured JSON logs; Grafana dashboard in `deploy/grafana/`.
* **Disk usage** at `/api/disk`; retention cleanup for reports, jobs and temp uploads.
* **Fleet baselines**: per-vehicle mean health/anomaly baselines, degradation flags and maintenance trend.
* **Airframe profiles**: per-vehicle rolling median/MAD health baselines and editable vibration, battery-sag, GPS HDOP/speed thresholds (`/api/fleet/profiles`).
* **Upload hardening**: magic-byte validation, size/batch limits, rate limiting, symlink/path checks; optional bounded-memory streaming ingestion (`?streaming=true`).

## Incident & compliance PDF

`GET /api/logs/{log_id}/report.pdf` (or the **Export PDF** button) generates a structured
ReportLab document containing:

* flight metadata and health score,
* executive summary and anomaly table,
* per-fault evidence plots with highlighted fault windows,
* recommended maintenance checks and a compliance checklist,
* offline provenance statement and page footers.

Reports are written to `/data/reports` inside the container (named volume `uav-data`).

## API

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/health` | liveness + air-gap flag |
| `GET` | `/api/capabilities` | formats, detectors, offline status |
| `POST` | `/api/logs/ingest` | multipart PX4/ArduPilot upload (`?fallback_synthetic=true`, `?streaming=true`) |
| `POST` | `/api/logs/synthetic` | deterministic demo log (`?seed=7`) |
| `GET` | `/api/logs` | retained log summaries |
| `GET` | `/api/logs/{id}` | full analysis + anomalies |
| `GET` | `/api/logs/{id}/series` | canonical telemetry channels (`channels`, `start_s`, `end_s`, `max_points`) |
| `GET` | `/api/logs/{id}/report.pdf` | incident/compliance PDF |
| `POST` | `/api/fleet/analyze` | multipart batch of up to 100 logs |
| `POST` | `/api/fleet/scan` | scan a trusted local directory |
| `GET` | `/api/fleet/summary` | fleet-wide aggregation |
| `GET` | `/api/fleet/profiles` | per-airframe baseline profiles |
| `POST` | `/api/fleet/profiles/recompute` | recompute profiles from retained analyses |
| `GET` | `/api/disk` | data-directory and filesystem usage |
| `GET` | `/api/docs` | OpenAPI UI |

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `DATA_DIR` | `.data` (`/data` in Docker) | report/log data root |
| `REPORT_DIR` | `.data/reports` (`/data/reports`) | PDF output |
| `MAX_UPLOAD_MB` | `256` | per-upload limit |
| `MAX_LOGS` | `100` | bounded in-memory retention |
| `REPLAY_RATE_HZ` | `50` | master timebase rate |
| `CORS_ORIGINS` | `*` | comma-separated allowed origins |
| `BACKEND_URL` | `http://localhost:8000` | frontend build-time proxy target |
| `API_KEYS` | empty | JSON object or `key:role` pairs; empty = local admin mode |
| `AUTH_REQUIRED` | `false` | fail closed when no keys are configured |
| `RATE_LIMIT` | `120` | requests per minute per client (single-worker process-local limiter) |
| `REPORT_RETENTION_DAYS` | `30` | delete report PDFs older than this |
| `JOB_RETENTION_DAYS` | `7` | delete job records/temp upload dirs older than this |
| `MAX_REPORTS` | `1000` | maximum retained report PDFs |
| `REPORT_TIMEOUT_S` | `30` | async PDF generation timeout |
| `MAX_BATCH` | `100` | maximum files per batch |

## Testing

```bash
cd backend
python -m pytest -q          # 33 tests: detectors, API, PDF, fleet, jobs, auth, metrics, CSV, retention, golden
cd ../frontend
npm run lint && npm run typecheck && npm run build
npm run test:e2e             # Playwright smoke tests (starts backend + frontend)

# Real-log / large-log benchmark (offline; point at a directory of .ulg/.bin/.csv)
python -m scripts.real_log_benchmark --logs-dir ../logs --repeats 3 --output real-log-benchmark.json
```

## Security & air-gap posture

* No CDN, web fonts, tile server, analytics or external API calls.
* `Content-Security-Policy: default-src 'self'`, `X-Frame-Options: DENY`, `nosniff`, no-referrer.
* Upload size and batch count limits; bounded retention; RBAC-protected metrics; non-root containers; `cap_drop: ALL`.
* Directory scanning is intended for a trusted, locally mounted path on the workstation.
* Detector outputs are decision support, not a certified airworthiness release.

## Kubernetes / Helm

```bash
# Helm
helm upgrade --install uav-fleet deploy/helm/uav-fleet \
  --namespace uav-fleet --create-namespace

# Raw manifests
kubectl apply -f deploy/k8s
```

CI (`.github/workflows/ci.yml`) runs backend tests, frontend typecheck/build, image builds, SBOM generation and Trivy scans.
Offline transfer and backup helpers:

```bash
./scripts/offline_install.sh
./scripts/backup.sh
./scripts/security_scan.sh
```

## Project layout

```
backend/
  app/
    ingestion/   px4_ulg.py, ardupilot_bin.py, csv_log.py, synthetic.py, base.py
    processing/  ekf.py, vibration.py, gps.py, battery.py, engine.py
    routers/     logs.py, fleet.py, reports.py, meta.py
    fleet.py, reports.py, store.py, models.py, schemas.py
  scripts/seed_demo.py, benchmark.py
  auth.py, jobs.py, metrics.py, ratelimit.py, logging.py
  tests/
deploy/
  helm/uav-fleet/    Helm chart
  k8s/               raw Kubernetes manifests
  grafana/           dashboard JSON
frontend/
  app/           dashboard, upload, replay/[id]
  components/    Trajectory3D, TelemetryChart, AnomalySidebar, ui/ primitives, ...
  lib/           typed API client
fetch_public_logs.py
samples/               CSV sample fleet + expected output + demo script
docker-compose.yml
```

## Known limitations

* SQLite log store (bounded to `MAX_LOGS`); reports, jobs and archives persist on the volume and are pruned by retention policy.
* Rate limiting is process-local; the container runs one uvicorn worker. Use a shared limiter such as Redis for multi-worker deployments.
* Streaming ingestion is bounded-memory for CSV and bounded-output for `.ulg`/`.bin`; the underlying pyulog/pymavlink parsers still read the source file.
* ArduPilot EKF innovation field names vary by firmware; the parser accepts any
  `*innov*` field in EKF/XKF/NKF messages.
* PX4 `.ulg` array fields are read via pyulog's flattened `_0/_1/...` keys.
* PDF plots are lightweight ReportLab vector charts, not interactive.