# Sample dataset & engine walkthrough

This directory contains a small, fully offline fleet dataset and an expected-output
snapshot so you can see the anomaly engine working without downloading real logs.

## Contents

```
samples/
  sample_flight.csv          # 60 s, 100 Hz synthetic flight with injected faults
  fleet/seed-11.csv          # second airframe
  fleet/seed-19.csv          # third airframe
  expected/seed-7.json       # exact analysis JSON for sample_flight.csv
  expected/seed-11.json
  expected/seed-19.json
  expected/summary.json      # fleet-level summary
  generate_samples.py        # regenerates the CSV + expected JSON
  run_demo.sh                # starts backend, ingests CSV, prints analysis + PDF
```

## Quick run

```bash
# from the repository root
./samples/run_demo.sh
```

The script starts the backend on `127.0.0.1:8000`, ingests
`samples/sample_flight.csv`, prints the analysis, writes a PDF to
`/tmp/uav-sample-report.pdf`, and prints the fleet summary.

To see the 3D replay and charts, run the frontend too:

```bash
make run-backend
make run-frontend
# open http://localhost:3000
```

The sample log appears in the dashboard and at `/replay/<log_id>`.

## CSV schema

The CSV ingestion path is intended for samples and quick demos. Real PX4/ArduPilot
logs should still be used for production diagnostics.

Required column:

```text
t,lat,lon,alt,roll,pitch,yaw,vx,vy,vz,gspeed,
battery_voltage,battery_current,battery_remaining,
satellites,hdop,fix_type,
accel_x,accel_y,accel_z,gyro_x,gyro_y,gyro_z,
ekf_innovation,ekf_innovation_norm,gps_vel_innovation,
mag_innovation,baro_innovation,airspeed_innovation,
rc_los,battery_cell_delta
```

`t` is seconds from the start of the log. Missing optional columns are allowed;
detectors simply skip channels that are not present.

## How the engine works

```text
CSV / PX4 .ulg / ArduPilot .bin
        │
        ▼
1. Ingestion & validation
   - magic-byte / CSV header check
   - format-specific parser (csv_log, px4_ulg, ardupilot_bin)
   - interpolation onto one uniform master timebase
        │
        ▼
2. Signal-processing detectors
   - EKF innovation robust z-score
   - FFT vibration / clipping
   - GPS spoof / drop / position jump
   - battery sag under load
   - compass, baro, airspeed, per-axis EKF
   - RC link loss, battery cell delta
        │
        ▼
3. Analysis
   - severity, start/end/peak timestamps, metrics, evidence
   - health score = 100 - severity-weighted penalties
        │
        ▼
4. Outputs
   - JSON analysis + replay telemetry
   - incident/compliance PDF
   - fleet baselines and maintenance trend
```

## How it should work (expected result)

For `sample_flight.csv` the expected result is:

```json
{
  "health_score": 0.0,
  "anomaly_count": 10,
  "severity_counts": {"low": 0, "medium": 0, "high": 1, "critical": 9},
  "anomalies_by_type": {
    "gps_spoof_or_drop": 1,
    "imu_vibration_clipping": 1,
    "battery_sag_under_load": 1,
    "battery_cell_delta": 1,
    "ekf_innovation_divergence": 1,
    "ekf_axis_innovation_x": 1,
    "ekf_axis_innovation_y": 1,
    "ekf_axis_innovation_z": 1,
    "compass_interference": 1,
    "rc_link_loss": 1
  }
}
```

The injected faults are at approximately:

| Fault | Window |
|---|---|
| GPS spoof/drop | 12–16 s |
| IMU vibration/clipping | 24–28 s |
| Battery sag + cell delta | 34–42 s |
| EKF divergence | 46–52 s |
| Compass interference | 52–56 s |
| RC link loss | 56–58 s |

Open the replay and click an anomaly in the sidebar: the 3D marker, charts and
timeline should seek to the fault timestamp. Export the PDF to see the same
evidence in the incident report.

## Regenerate

```bash
python samples/generate_samples.py
```

This rewrites the CSV files and the expected JSON snapshots.