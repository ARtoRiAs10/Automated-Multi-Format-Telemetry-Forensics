#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

python samples/generate_samples.py >/tmp/uav-sample-generator.log

cd backend
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 >/tmp/uav-sample-backend.log 2>&1 &
PID=$!
trap 'kill $PID 2>/dev/null || true' EXIT

for _ in $(seq 1 30); do
  if curl -sS --max-time 1 http://127.0.0.1:8000/api/health >/dev/null 2>&1; then break; fi
  sleep 0.5
done

echo "== Ingest sample CSV =="
curl -sS --max-time 30 -X POST http://127.0.0.1:8000/api/logs/ingest \
  -F "file=@../samples/sample_flight.csv" >/tmp/uav-sample-response.json

python - <<'PY'
import json
body = json.load(open('/tmp/uav-sample-response.json'))
a = body['analysis']
print(json.dumps({
    'log_id': a['log_id'],
    'source': a['source'],
    'duration_s': a['duration_s'],
    'health_score': a['health_score'],
    'anomaly_count': a['anomaly_count'],
    'severity_counts': a['severity_counts'],
    'anomalies_by_type': a['anomalies_by_type'],
    'replay_url': body['replay_url'],
    'report_url': body['report_url'],
}, indent=2))
PY

LOG_ID=$(python -c 'import json; print(json.load(open("/tmp/uav-sample-response.json"))["analysis"]["log_id"])')
echo
echo "log_id: $LOG_ID"
echo "report: http://127.0.0.1:8000/api/logs/$LOG_ID/report.pdf"

curl -sS --max-time 30 "http://127.0.0.1:8000/api/logs/$LOG_ID/report.pdf" -o /tmp/uav-sample-report.pdf
echo "PDF saved: /tmp/uav-sample-report.pdf"

echo
echo "== Fleet summary =="
curl -sS --max-time 10 http://127.0.0.1:8000/api/fleet/summary >/tmp/uav-sample-fleet.json
python - <<'PY'
import json
body = json.load(open('/tmp/uav-sample-fleet.json'))
print(json.dumps({k: body[k] for k in ('log_count','fleet_health_score','total_anomalies','severity_counts','maintenance_trend')}, indent=2))
PY