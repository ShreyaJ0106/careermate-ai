from unittest.mock import AsyncMock, MagicMock, patch

from app.models import NotionSyncMapping, RoadmapTask, User
from app.services.notion_sync import save_notion_connection


def test_resume_versions_pdf_cover_letter_and_url_importer(client, auth_headers):
    r1 = client.post(
        "/api/dashboard/resume-ats",
        headers=auth_headers,
        json={
            "resume_text": "Summary: Developer\nSkills: Python\nExperience: Built API script.",
            "role_title": "Backend Developer",
            "job_description": "Python, FastAPI, Docker, SQL, unit testing.",
            "save_to_profile": True,
        },
    )
    assert r1.status_code == 200

    r2 = client.post(
        "/api/dashboard/resume-ats",
        headers=auth_headers,
        json={
            "resume_text": (
                "Summary: Backend Developer\nContact: a@b.com\n"
                "Skills: Python, FastAPI, Docker, SQL, pytest\n"
                "Experience: Built FastAPI APIs in Docker reducing latency by 40%.\n"
                "Education: B.Tech CS"
            ),
            "role_title": "Backend Developer",
            "job_description": "Python, FastAPI, Docker, SQL, unit testing.",
            "save_to_profile": True,
        },
    )
    assert r2.status_code == 200

    versions = client.get("/api/dashboard/resume-versions", headers=auth_headers).json()["versions"]
    assert len(versions) == 2
    assert versions[0]["version_number"] == 2
    assert versions[0]["ats_score"] > versions[1]["ats_score"]

    pdf_resp = client.post(
        "/api/dashboard/resume-pdf",
        headers=auth_headers,
        json={"resume_text": versions[0]["resume_text"]},
    )
    assert pdf_resp.status_code == 200
    assert pdf_resp.headers["content-type"] == "application/pdf"
    assert pdf_resp.content.startswith(b"%PDF-")

    cl_resp = client.post(
        "/api/dashboard/cover-letter",
        headers=auth_headers,
        json={"company_name": "Stripe", "role_title": "Backend Developer", "job_description": "Python FastAPI SQL"},
    )
    assert cl_resp.status_code == 200
    assert "Stripe" in cl_resp.json()["cover_letter"]
    assert len(cl_resp.json()["recruiter_dm"]) > 20

    # SSRF block on local addresses
    bad_url = client.post("/api/dashboard/import-job-url", headers=auth_headers, json={"url": "http://127.0.0.1:8000"})
    assert bad_url.status_code == 400

    # Mocked external JD page import
    fake_resp = MagicMock()
    fake_resp.text = "<html><head><title>Backend Python Engineer</title></head><body><p>Build scalable FastAPI, Docker, and SQL microservices with automated pytest suites.</p></body></html>"
    fake_resp.raise_for_status = MagicMock()
    mock_client = AsyncMock()
    mock_client.get.return_value = fake_resp
    mock_client.__aenter__.return_value = mock_client
    mock_client.__aexit__.return_value = None

    with patch("app.services.dashboard_resume._is_public_hostname", return_value=True), patch(
        "app.services.dashboard_resume.httpx.AsyncClient", return_value=mock_client
    ):
        imp = client.post(
            "/api/dashboard/import-job-url",
            headers=auth_headers,
            json={"url": "https://jobs.example.com/backend"},
        )
        assert imp.status_code == 200
        assert "Python" in imp.json()["extracted_skills"]


def test_coding_runner_micro_drills_and_system_design_interview(client, auth_headers):
    # Coding test execution
    test = client.post(
        "/api/prep/mock-tests",
        headers=auth_headers,
        json={"role_title": "Software Engineer", "question_count": 4, "question_types": ["coding"]},
    ).json()
    coding_q = next(q for q in test["questions"] if q.get("rubric", {}).get("entry_point") == "two_sum")

    good_code = (
        "def two_sum(nums, target):\n"
        "    seen = {}\n"
        "    for i, n in enumerate(nums):\n"
        "        if target - n in seen:\n"
        "            return [seen[target - n], i]\n"
        "        seen[n] = i\n"
    )
    run_ok = client.post("/api/prep/coding/run", headers=auth_headers, json={"question_id": coding_q["id"], "code": good_code})
    assert run_ok.status_code == 200
    assert run_ok.json()["passed_count"] == run_ok.json()["total_count"]

    unsafe = client.post(
        "/api/prep/coding/run",
        headers=auth_headers,
        json={"question_id": coding_q["id"], "code": "import os\ndef two_sum(a, b): return []"},
    )
    assert unsafe.status_code == 200
    assert unsafe.json()["passed_count"] == 0

    # Daily micro-drill & streak
    drill = client.get("/api/prep/micro-drills", headers=auth_headers).json()
    assert len(drill["questions"]) == 3
    drill_sub = client.post(
        "/api/prep/micro-drills/submit",
        headers=auth_headers,
        json={"answers": {q["id"]: q["options"][0] for q in drill["questions"]}},
    )
    assert drill_sub.status_code == 200
    assert drill_sub.json()["streak_days"] >= 1

    # System design interview + observable speech/STAR review
    iv = client.post(
        "/api/prep/interviews",
        headers=auth_headers,
        json={"role_title": "Backend Engineer", "mode": "system_design", "max_questions": 2},
    ).json()
    assert iv["mode"] == "system_design"
    turn = client.post(
        f"/api/prep/interviews/{iv['id']}/respond",
        headers=auth_headers,
        json={
            "answer_text": "When we scaled our API, um, I implemented Redis caching and reduced latency by 35%.",
            "input_mode": "voice",
            "speech_metrics": {"duration_seconds": 6.0, "word_count": 15, "pause_count": 1},
        },
    ).json()["turns"][0]
    assert turn["speech_metrics"]["filler_word_count"] == 1
    assert turn["speech_metrics"]["star_elements"]["measurable_result"] is True


def test_roadmap_ics_export_and_two_way_notion_pull(client, auth_headers, db_session):
    rm = client.post(
        "/api/roadmap/generate",
        headers=auth_headers,
        json={"target_role": "Backend Developer", "weeks": 2},
    ).json()
    ics = client.get(f"/api/roadmap/{rm['id']}/calendar.ics", headers=auth_headers)
    assert ics.status_code == 200
    assert "BEGIN:VCALENDAR" in ics.text
    assert "BEGIN:VEVENT" in ics.text

    user = db_session.query(User).filter(User.email == "student@careermate.ai").first()
    save_notion_connection(db=db_session, user_id=user.id, access_token="tok_123", workspace_name="WS")
    first_task = db_session.query(RoadmapTask).filter(RoadmapTask.roadmap_id == rm["id"]).first()
    db_session.add(
        NotionSyncMapping(
            user_id=user.id,
            entity_type="section",
            entity_key="roadmap_and_projects",
            notion_page_id="notion-roadmap-page-1",
            content_hash="h1",
        )
    )
    db_session.commit()

    fake_get = MagicMock()
    fake_get.status_code = 200
    fake_get.json.return_value = {
        "results": [
            {
                "type": "to_do",
                "to_do": {
                    "checked": True,
                    "rich_text": [{"plain_text": f"Week 1: {first_task.title}"}],
                },
            }
        ]
    }
    mock_client = AsyncMock()
    mock_client.get.return_value = fake_get
    mock_client.__aenter__.return_value = mock_client
    mock_client.__aexit__.return_value = None

    with patch("app.services.notion_sync.httpx.AsyncClient", return_value=mock_client):
        pulled = client.post("/api/notion/pull-tasks", headers=auth_headers)
        assert pulled.status_code == 200
        assert pulled.json()["pulled_completed"] == 1

    db_session.refresh(first_task)
    assert first_task.status == "completed"
