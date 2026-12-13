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
        assert isinstance(body["trends_7d"], list)
        assert len(body["trends_7d"]) == 7
        assert body["trends_7d"][-1]["signups"] == 2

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


def test_measured_ats_improvement_and_signup_tracking(client, auth_headers, monkeypatch):
    jd_text = (
        "Full Stack Developer role requiring Python, FastAPI, React, SQL, Docker, and Git. "
        "Responsibilities include designing REST APIs, writing automated tests, optimizing database queries, "
        "and deploying containerized services."
    )

    # Baseline v1 resume (weak structure, missing skills & quantified impact)
    v1_resume = "Student looking for software job. Knows basic coding and HTML."
    r1 = client.post(
        "/api/dashboard/resume-ats",
        headers=auth_headers,
        json={
            "role_title": "Full Stack Developer",
            "job_description": jd_text,
            "resume_text": v1_resume,
            "save_to_profile": True,
        },
    )
    assert r1.status_code == 200
    v1_score = r1.json()["ats_score"]

    # Optimized v2 resume (structured sections, matched role skills, action verbs, quantified metrics)
    v2_resume = (
        "Summary\n"
        "Full Stack Developer experienced in Python, FastAPI, React, SQL, Docker, and Git.\n\n"
        "Skills\n"
        "Python, FastAPI, React, SQL, Docker, Git, REST APIs, Automated Testing\n\n"
        "Experience & Projects\n"
        "- Built and deployed a FastAPI + React web application with Docker, cutting API latency by 42%.\n"
        "- Designed PostgreSQL/SQL schemas and implemented 25+ automated tests, improving release reliability by 35%.\n"
        "- Engineered CI/CD workflows with Git and optimized database queries for 1,200+ daily requests.\n\n"
        "Education\n"
        "B.Tech in Computer Science (2022 - 2026)"
    )
    r2 = client.post(
        "/api/dashboard/resume-ats",
        headers=auth_headers,
        json={
            "role_title": "Full Stack Developer",
            "job_description": jd_text,
            "resume_text": v2_resume,
            "save_to_profile": True,
        },
    )
    assert r2.status_code == 200
    v2_score = r2.json()["ats_score"]
    improvement = round(v2_score - v1_score, 1)
    assert improvement > 20.0
    print(f"MEASURED_ATS: v1={v1_score}, v2={v2_score}, delta=+{improvement}")

    dash = client.get("/api/dashboard", headers=auth_headers).json()
    assert dash["metrics"]["resume_versions_count"] == 2
    assert dash["metrics"]["baseline_ats_score"] == v1_score
    assert dash["metrics"]["latest_ats_score"] == v2_score
    assert dash["metrics"]["ats_score_improvement"] == improvement

    monkeypatch.setenv("ADMIN_EMAILS", "admin2@careermate.ai")
    get_settings.cache_clear()
    try:
        client.post(
            "/api/auth/register",
            json={
                "email": "admin2@careermate.ai",
                "full_name": "Admin Two",
                "password": "StrongAdminPassword123!",
            },
        )
        tok = client.post(
            "/api/auth/login",
            json={"email": "admin2@careermate.ai", "password": "StrongAdminPassword123!"},
        ).json()["access_token"]
        overview = client.get("/api/admin/overview", headers={"Authorization": f"Bearer {tok}"}).json()
        assert overview["users"]["total"] == 2
        assert overview["learning_and_quality"]["resume_users_tracked"] == 1
        assert overview["learning_and_quality"]["avg_latest_ats_score"] == v2_score
        assert overview["learning_and_quality"]["avg_ats_score_improvement"] == improvement
        assert overview["learning_and_quality"]["best_ats_score_improvement"] == improvement
    finally:
        get_settings.cache_clear()
