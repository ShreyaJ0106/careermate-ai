from unittest.mock import AsyncMock, MagicMock, patch


def test_group5_github_verifier_readme_and_public_readiness_card(client, auth_headers):
    catalog = client.get("/api/skills/catalog", headers=auth_headers).json()
    py_skill = next(s for s in catalog if s["name"] == "Python")

    # Mock GitHub API repo, languages, and root contents
    async def fake_get(url, headers=None):
        resp = MagicMock()
        resp.status_code = 200
        resp.raise_for_status = MagicMock()
        if url.endswith("/languages"):
            resp.json.return_value = {"Python": 12000}
        elif url.endswith("/contents"):
            resp.json.return_value = [
                {"name": "README.md"},
                {"name": "tests"},
                {"name": ".github"},
            ]
        else:
            resp.json.return_value = {"description": "FastAPI project", "stargazers_count": 5}
        return resp

    mock_client = AsyncMock()
    mock_client.get.side_effect = fake_get
    mock_client.__aenter__.return_value = mock_client
    mock_client.__aexit__.return_value = None

    with patch("app.services.skill_hub.httpx.AsyncClient", return_value=mock_client):
        gh = client.post(
            "/api/skills/verify-github",
            headers=auth_headers,
            json={"skill_id": py_skill["id"], "repo_url": "https://github.com/octocat/python-demo"},
        )
        assert gh.status_code == 200
        assert gh.json()["verified"] is True
        assert gh.json()["proof_score"] == 100

    readme = client.post(
        "/api/skills/project-readme",
        headers=auth_headers,
        json={"title": "API Rate Limiter", "tech_stack": ["Python", "FastAPI"], "summary": "Sliding window limiter"},
    )
    assert readme.status_code == 200
    assert "# API Rate Limiter" in readme.json()["readme_markdown"]
    assert len(readme.json()["talking_points"]) == 3

    # Readiness Card privacy & public view
    upd = client.put(
        "/api/dashboard/readiness-card/settings",
        headers=auth_headers,
        json={"is_public": True, "slug": "aarav-dev", "headline": "Backend Developer", "bio": "Focused on Python & SQL"},
    )
    assert upd.status_code == 200
    assert upd.json()["share_path"] == "/u/aarav-dev"

    pub = client.get("/api/dashboard/public-readiness/aarav-dev")
    assert pub.status_code == 200
    data = pub.json()
    assert data["headline"] == "Backend Developer"
    assert "resume_text" not in data
    assert "email" not in data


def test_group6_jd_red_flags_and_offer_comparator(client, auth_headers):
    intel = client.post(
        "/api/dashboard/jd-intel",
        headers=auth_headers,
        json={
            "role_title": "Junior Backend Developer",
            "job_description": "Entry-level rockstar needed with 5+ years of experience in Python, Java, Docker, SQL, AI, Web, DSA, DevOps.",
        },
    )
    assert intel.status_code == 200
    flags = intel.json()["red_flags"]
    assert len(flags) >= 2

    o1 = client.post(
        "/api/dashboard/offers",
        headers=auth_headers,
        json={
            "company_name": "RemoteCo",
            "role_title": "Backend Engineer",
            "base_salary": 130000,
            "bonus": 10000,
            "equity_annual": 10000,
            "cost_of_living_index": 90,
            "skill_growth_score": 9,
            "remote_mode": "remote",
        },
    )
    assert o1.status_code == 200
    assert o1.json()["total_comp"] == 150000
    assert o1.json()["real_purchasing_power"] > 150000

    offers = client.get("/api/dashboard/offers", headers=auth_headers).json()["offers"]
    assert len(offers) == 1

    del_resp = client.delete(f"/api/dashboard/offers/{offers[0]['id']}", headers=auth_headers)
    assert del_resp.status_code == 200


def test_group7_flashcards_and_skill_cheat_sheets(client, auth_headers):
    catalog = client.get("/api/skills/catalog", headers=auth_headers).json()
    py_skill = next(s for s in catalog if s["name"] == "Python")

    sheet = client.get(f"/api/skills/{py_skill['id']}/cheat-sheet", headers=auth_headers)
    assert sheet.status_code == 200
    assert len(sheet.json()["core_concepts"]) >= 2

    md = client.get(f"/api/skills/{py_skill['id']}/cheat-sheet.md", headers=auth_headers)
    assert md.status_code == 200
    assert "Pre-Interview Cheat Sheet (EN): Python" in md.text

    # Submit a failed mock test so mistakes auto-populate flashcards
    mt = client.post(
        "/api/prep/mock-tests",
        headers=auth_headers,
        json={"role_title": "Backend Developer", "question_count": 4, "question_types": ["mcq"]},
    ).json()
    client.post(
        f"/api/prep/mock-tests/{mt['id']}/submit",
        headers=auth_headers,
        json={"answers": {str(q["id"]): "wrong" for q in mt["questions"]}},
    )

    deck = client.post("/api/prep/flashcards/sync-mistakes", headers=auth_headers).json()
    assert deck["due_count"] >= 1
    first_card = deck["due_cards"][0]

    reviewed = client.post(
        f"/api/prep/flashcards/{first_card['id']}/review",
        headers=auth_headers,
        json={"rating": "good"},
    )
    assert reviewed.status_code == 200
    assert reviewed.json()["interval_days"] == 1


def test_group8_grill_me_and_three_round_interview_loop(client, auth_headers):
    client.put(
        "/api/profile",
        headers=auth_headers,
        json={
            "resume_text": "Built FastAPI payment webhook service reducing p95 latency by 35% with PostgreSQL.",
            "current_skills": ["Python", "SQL & Data Analytics"],
        },
    )

    grill = client.post(
        "/api/prep/interviews",
        headers=auth_headers,
        json={"role_title": "Backend Developer", "mode": "grill_me", "max_questions": 2},
    )
    assert grill.status_code == 200
    assert grill.json()["mode"] == "grill_me"
    assert "35%" in grill.json()["current_question"]["question_text"]

    # 3-Round Interview Loop
    loop = client.post(
        "/api/prep/interview-loops",
        headers=auth_headers,
        json={"company_name": "ScaleAI", "role_title": "Backend Engineer"},
    ).json()
    assert loop["current_round"] == 1
    assert len(loop["rounds"]) == 1

    # Advance through Round 1 -> Round 2 -> Round 3 -> Completed
    for _ in range(3):
        loop = client.post(f"/api/prep/interview-loops/{loop['id']}/advance", headers=auth_headers).json()

    assert loop["status"] == "completed"
    assert len(loop["rounds"]) == 3
    assert loop["verdict"] in {"Hire", "Lean Hire", "Prep More"}
