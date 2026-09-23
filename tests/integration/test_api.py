from __future__ import annotations

from fastapi.testclient import TestClient

from urbanflow.api.app import create_app
from urbanflow.settings import Settings, load_camera_configs


def test_api_health_and_camera_listing(settings: Settings) -> None:
    app = create_app(settings, load_camera_configs(settings.camera_config), start_demo=False)
    with TestClient(app) as client:
        assert client.get("/health/live").json() == {"status": "ok"}
        ready = client.get("/health/ready")
        assert ready.status_code == 200
        assert ready.json()["camera_count"] == 1
        cameras = client.get("/api/v1/cameras")
        assert cameras.status_code == 200
        assert cameras.json()[0]["camera_id"] == "demo-intersection-01"
        assert client.get("/").json()["safety"] == "Signal outputs are advisory and simulation-only."


def test_local_dashboard_cors(settings: Settings) -> None:
    app = create_app(settings, load_camera_configs(settings.camera_config), start_demo=False)
    with TestClient(app) as client:
        for origin in (
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:3000",
            "http://127.0.0.1:3000",
        ):
            response = client.get("/api/v1/cameras", headers={"Origin": origin})
            assert response.status_code == 200
            assert response.headers["access-control-allow-origin"] == origin
            preflight = client.options(
                "/api/v1/cameras", headers={"Origin": origin, "Access-Control-Request-Method": "GET"}
            )
            assert preflight.status_code == 200
            assert preflight.headers["access-control-allow-origin"] == origin
        response = client.get("/api/v1/cameras", headers={"Origin": "https://untrusted.example"})
        assert "access-control-allow-origin" not in response.headers
