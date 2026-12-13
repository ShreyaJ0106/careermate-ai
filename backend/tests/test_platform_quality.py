import httpx

from app.config import get_settings
from app.models import TelemetryEvent
from app.security import rate_limiter


def test_admin_rbac_and_overview_metrics(client, auth_headers, monkeypatch):
    # Student user gets 403 on admin routes
    assert client.get("/api/admin/overview", headers=auth_headers).status_code == 403
    assert client.get("/api/admin/users", headers=auth_headers).status_code == 403

    # Register an admin via ADMIN_EMAILS setting
    monkeypatch.setenv("ADMIN_EMAILS", "admin@careermate.ai")
    get_settings.cache_clear()
    try:
        reg = client.post(
            "/api/auth/register",
            json={
                "email": "admin@careermate.ai",
                "full_name": "Platform Admin",
                "password": "StrongAdminPassword123!",
            },
        )
        assert reg.status_code == 201
        assert reg.json()["role"] == "admin"

        login = client.post(
            "/api/auth/login",
            json={"email": "admin@careermate.ai", "password": "StrongAdminPassword123!"},
        )
        assert login.status_code == 200
        admin_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

        # Admin overview returns user counts, feature usage, and service health
        overview = client.get("/api/admin/overview", headers=admin_headers)
        assert overview.status_code == 200
        body = overview.json()
        assert body["users"]["total"] == 2
        assert body["users"]["students"] == 1
        assert body["users"]["admins"] == 1
        assert "ai_interviews_started" in body["feature_usage"]
        assert "daily_micro_drills" in body["feature_usage"]
        assert set(["http", "ai", "notion"]).issubset(body["service_health"].keys())
        assert body["growth"]["signups_24h"] == 2
        assert body["growth"]["dau"] >= 1
        assert body["security_and_abuse"]["auth_failures_401_403"] >= 1
        assert "roadmap_completion_rate_pct" in body["learning_and_quality"]
        assert "mock_test_avg_score_pct" in body["learning_and_quality"]
        assert "succeeded" in body["notion_sync_jobs"]
        assert isinstance(body["top_slow_endpoints"], list)

        # Admin can list/filter users, see per-user activity, and promote/demote another user
        users_resp = client.get("/api/admin/users", headers=admin_headers)
        assert users_resp.status_code == 200
        users = users_resp.json()["users"]
        student = next(u for u in users if u["email"] == "student@careermate.ai")
        admin_user = next(u for u in users if u["email"] == "admin@careermate.ai")
        assert set(["mock_tests", "interviews", "roadmaps", "skills_verified"]).issubset(student["activity"].keys())

        filtered_resp = client.get("/api/admin/users?q=student&role=student", headers=admin_headers)
        assert filtered_resp.status_code == 200
        assert len(filtered_resp.json()["users"]) == 1
        assert filtered_resp.json()["users"][0]["email"] == "student@careermate.ai"

        promote = client.patch(
            f"/api/admin/users/{student['id']}/role",
            headers=admin_headers,
            json={"role": "admin"},
        )
        assert promote.status_code == 200
        assert promote.json()["role"] == "admin"

        self_demote = client.patch(
            f"/api/admin/users/{admin_user['id']}/role",
            headers=admin_headers,
            json={"role": "student"},
        )
        assert self_demote.status_code == 400
    finally:
        get_settings.cache_clear()


def test_observability_request_id_health_and_telemetry(client, db_session, auth_headers):
    health = client.get("/api/health")
    assert health.status_code == 200
    assert "x-request-id" in health.headers
    data = health.json()
    assert data["status"] == "ok"
    assert "observability" in data
    assert "ai" in data["dependencies"]
    assert "notion" in data["dependencies"]

    # Trigger a client error and verify telemetry logs it
    err = client.get("/api/admin/overview", headers=auth_headers)
    assert err.status_code == 403
    events = db_session.query(TelemetryEvent).filter(TelemetryEvent.status_code == 403).all()
    assert len(events) >= 1


def test_try_analyze_abuse_protection_and_turnstile(client, monkeypatch):
    rate_limiter.reset()
    try:
        cfg = client.get("/api/dashboard/try-config")
        assert cfg.status_code == 200
        assert cfg.json()["burst_limit_per_min"] == 5
        assert cfg.json()["hourly_limit"] == 25

        # Honeypot field filled -> rejected
        honeypot = client.post(
            "/api/dashboard/try-analyze",
            data={"use_sample": "true", "website": "https://spam.example.com"},
        )
        assert honeypot.status_code == 400

        # Oversized resume payload -> rejected
        oversized = client.post(
            "/api/dashboard/try-analyze",
            data={"resume_text": "x" * 25001, "job_description": "Python FastAPI"},
        )
        assert oversized.status_code == 400

        # Enable Turnstile requirement and test missing/valid/invalid tokens
        monkeypatch.setenv("TURNSTILE_SITE_KEY", "test-site-key")
        monkeypatch.setenv("TURNSTILE_SECRET_KEY", "test-secret-key")
        monkeypatch.setenv("REQUIRE_CAPTCHA_ON_TRY", "true")
        get_settings.cache_clear()

        cfg_enabled = client.get("/api/dashboard/try-config")
        assert cfg_enabled.json()["captcha_enabled"] is True

        missing_tok = client.post("/api/dashboard/try-analyze", data={"use_sample": "true"})
        assert missing_tok.status_code == 400

        class FakeTurnstileResponse:
            def __init__(self, success: bool):
                self._success = success

            def json(self):
                return {"success": self._success}

        async def fake_post(self, url, data=None, **kwargs):
            return FakeTurnstileResponse(data.get("response") == "good-token")

        monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)

        bad_tok = client.post(
            "/api/dashboard/try-analyze",
            data={"use_sample": "true", "captcha_token": "bad-token"},
        )
        assert bad_tok.status_code == 403

        good_tok = client.post(
            "/api/dashboard/try-analyze",
            data={"use_sample": "true", "captcha_token": "good-token"},
        )
        assert good_tok.status_code == 200
    finally:
        get_settings.cache_clear()
        rate_limiter.reset()
