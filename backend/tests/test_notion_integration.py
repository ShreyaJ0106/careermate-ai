from unittest.mock import AsyncMock, MagicMock, patch

from app.models import NotionConnection, User
from app.services.notion_sync import save_notion_connection


def test_notion_oauth_security_sync_idempotency_and_failure_safety(client, auth_headers, db_session):
    # 1. OAuth start generates signed state without exposing secrets
    start = client.get("/api/notion/oauth/start", headers=auth_headers)
    assert start.status_code == 200
    assert "state=" in start.json()["authorize_url"]

    user = db_session.query(User).filter(User.email == "student@careermate.ai").first()
    save_notion_connection(
        db=db_session,
        user_id=user.id,
        access_token="secret_notion_oauth_token_123",
        workspace_id="ws-1",
        workspace_name="Aarav Notion",
        bot_id="bot-1",
    )

    # 2. Status NEVER leaks encrypted or plaintext Notion token
    status_resp = client.get("/api/notion/status", headers=auth_headers)
    assert status_resp.status_code == 200
    status_json = status_resp.json()
    assert status_json["connected"] is True
    assert "secret_notion_oauth_token_123" not in str(status_json)
    assert "encrypted_access_token" not in status_json

    dest = client.post(
        "/api/notion/destination",
        headers=auth_headers,
        json={"parent_page_id": "parent-page-001", "parent_page_title": "Career Hub"},
    )
    assert dest.status_code == 200

    # Create sample job + mock test so historical preservation & sections are exercised
    client.post(
        "/api/jobs",
        headers=auth_headers,
        json={"company_name": "Stripe", "role_title": "Backend Engineer", "status": "applied"},
    )
    mt = client.post(
        "/api/prep/mock-tests",
        headers=auth_headers,
        json={"role_title": "Backend Engineer", "question_count": 4, "question_types": ["mcq"]},
    ).json()
    client.post(
        f"/api/prep/mock-tests/{mt['id']}/submit",
        headers=auth_headers,
        json={"answers": {str(q["id"]): q["options"][0] for q in mt["questions"]}},
    )

    # 3. Mock official Notion HTTP calls -> verify sync succeeds & second sync is idempotent
    created_page_counter = {"count": 0}

    async def fake_post(url, headers=None, json=None):
        created_page_counter["count"] += 1
        resp = MagicMock()
        resp.status_code = 200
        resp.raise_for_status = MagicMock()
        resp.json.return_value = {"id": f"notion-page-{created_page_counter['count']}"}
        return resp

    async def fake_get(url, headers=None):
        resp = MagicMock()
        resp.status_code = 200
        resp.json.return_value = {"results": []}
        return resp

    mock_client = AsyncMock()
    mock_client.post.side_effect = fake_post
    mock_client.get.side_effect = fake_get
    mock_client.__aenter__.return_value = mock_client
    mock_client.__aexit__.return_value = None

    with patch("app.services.notion_sync.httpx.AsyncClient", return_value=mock_client):
        sync1 = client.post("/api/notion/sync", headers=auth_headers)
        assert sync1.status_code == 200
        assert sync1.json()["status"] == "succeeded"
        pages_after_first = created_page_counter["count"]
        assert pages_after_first == 6  # 1 root + 4 section pages + 1 historical mock test attempt

        # Second sync with unchanged data creates ZERO duplicate pages
        sync2 = client.post("/api/notion/sync", headers=auth_headers)
        assert sync2.status_code == 200
        assert created_page_counter["count"] == pages_after_first

    # 4. Simulated Notion outage: records retry metadata and preserves primary DB progress
    failing_client = AsyncMock()
    failing_client.get.side_effect = RuntimeError("Notion 503 Service Unavailable")
    failing_client.post.side_effect = RuntimeError("Notion 503 Service Unavailable")
    failing_client.__aenter__.return_value = failing_client
    failing_client.__aexit__.return_value = None

    # Force a content change (new job) so sync attempts a Notion API write
    client.post(
        "/api/jobs",
        headers=auth_headers,
        json={"company_name": "Cloudflare", "role_title": "Systems Engineer", "status": "saved"},
    )
    with patch("app.services.notion_sync.httpx.AsyncClient", return_value=failing_client):
        fail_sync = client.post("/api/notion/sync", headers=auth_headers)
        assert fail_sync.status_code == 200
        assert fail_sync.json()["status"] == "failed"
        assert fail_sync.json()["primary_db_safe"] is True
        assert fail_sync.json()["retry_count"] == 1

    # Primary DB job applications are completely intact
    assert len(client.get("/api/jobs", headers=auth_headers).json()) == 2

    # 5. Disconnect removes connection cleanly without losing CareerMate AI data
    disc = client.delete("/api/notion/disconnect", headers=auth_headers)
    assert disc.status_code == 200
    assert disc.json()["connected"] is False
    assert db_session.query(NotionConnection).count() == 0
    assert len(client.get("/api/jobs", headers=auth_headers).json()) == 2
