import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient

from app.ingestion.synthetic import generate_synthetic_log
from app.main import app
from app.processing.engine import analyze_log
from app.store import store

client = TestClient(app)


def setup_module(_):
    store.clear()
    log = generate_synthetic_log(seed=11)
    store.add(log, analyze_log(log))


def test_health_and_capabilities():
    assert client.get("/api/health").json()["air_gapped"] is True
    capabilities = client.get("/api/capabilities").json()
    assert capabilities["offline"] is True
    assert capabilities["external_dependencies"] == []
    assert len(capabilities["detectors"]) == 10


def test_log_listing_and_analysis():
    logs = client.get("/api/logs").json()
    assert any(item["log_id"] == "synthetic-11" for item in logs)
    analysis = client.get("/api/logs/synthetic-11").json()
    assert analysis["anomaly_count"] >= 3
    assert analysis["anomalies"]


def test_series_endpoint():
    response = client.get("/api/logs/synthetic-11/series?channels=t,battery_voltage,battery_current&max_points=100")
    assert response.status_code == 200
    payload = response.json()
    assert set(payload["data"]) == {"t", "battery_voltage", "battery_current"}
    assert len(payload["data"]["t"]) <= 100


def test_series_empty_range_is_safe():
    response = client.get("/api/logs/synthetic-11/series?channels=t&start_s=999&end_s=1000")
    assert response.status_code == 200
    assert response.json()["data"]["t"] == []


def test_pdf_report():
    response = client.get("/api/logs/synthetic-11/report.pdf")
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert response.content.startswith(b"%PDF")


def test_fleet_summary():
    summary = client.get("/api/fleet/summary").json()
    assert summary["log_count"] >= 1
    assert summary["fleet_health_score"] <= 100
    assert summary["severity_counts"]["critical"] >= 1


def test_synthetic_ingest_endpoint():
    response = client.post("/api/logs/synthetic?seed=3")
    assert response.status_code == 200
    body = response.json()
    assert body["analysis"]["source"] == "synthetic"
    assert body["replay_url"].startswith("/replay/")
    assert client.get(f"/api{body['replay_url'].replace('/replay', '/logs')}").status_code in (200, 404)


def test_bad_upload_is_rejected():
    response = client.post("/api/logs/ingest", files={"file": ("bad.txt", b"nope", "text/plain")})
    assert response.status_code == 422


def test_fallback_synthetic_on_bad_upload():
    response = client.post(
        "/api/logs/ingest?fallback_synthetic=true",
        files={"file": ("broken.bin", b"not-a-real-log", "application/octet-stream")},
    )
    assert response.status_code == 200
    assert response.json()["analysis"]["source"] == "synthetic"


def test_metrics_endpoint():
    response = client.get("/metrics")
    assert response.status_code == 200
    assert "uav_http_requests_total" in response.text


def test_signoff_and_bundle():
    response = client.post("/api/logs/synthetic-11/signoff", json={"note": "propellers replaced"})
    assert response.status_code == 200
    bundle = client.get("/api/logs/synthetic-11/bundle.json").json()
    assert bundle["signoff"]["note"] == "propellers replaced"


def test_background_scan_job():
    with tempfile.TemporaryDirectory() as directory:
        created = client.post("/api/jobs/scan", json={"directory": directory, "limit": 10})
        assert created.status_code == 200
        job_id = created.json()["job_id"]
        for _ in range(20):
            job = client.get(f"/api/jobs/{job_id}").json()
            if job["status"] in ("done", "error"):
                break
            time.sleep(0.1)
        assert job["status"] == "done"
        assert job["result"]["log_count"] == 0
