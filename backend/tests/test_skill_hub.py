def test_curated_educators_and_verified_links(client, auth_headers):
    resp = client.get("/api/skills/recommendations?language=all", headers=auth_headers)
    assert resp.status_code == 200
    items = resp.json()
    educators = {item["educator_name"] for item in items}
    expected_educators = {
        "Corey Schafer",
        "Tech With Tim",
        "freeCodeCamp",
        "CodeWithHarry",
        "Kunal Kushwaha",
        "Hitesh Choudhary",
        "TechWorld with Nana",
        "Krish Naik",
        "Alex The Analyst",
        "take U forward",
    }
    assert expected_educators.issubset(educators)

    # Ensure zero invented video IDs (/watch?v=...)
    for item in items:
        url = item["youtube_url"]
        assert url.startswith("https://www.youtube.com/@") or url.startswith(
            "https://www.youtube.com/results?search_query="
        )

    hi_resp = client.get("/api/skills/recommendations?language=hi", headers=auth_headers)
    assert hi_resp.status_code == 200
    assert all(r["language"] == "hi" for r in hi_resp.json())


def test_watching_video_does_not_mark_skill_mastered(client, auth_headers):
    analysis = client.post(
        "/api/skills/analyze",
        headers=auth_headers,
        json={"target_role": "Backend Developer", "student_skills": [], "language": "en"},
    )
    assert analysis.status_code == 200
    data = analysis.json()
    assert "Python" in data["missing_skills"]

    python_row = next(s for s in data["skills"] if s["skill_name"] == "Python")
    skill_id = python_row["skill_id"]
    first_res_id = python_row["resources"][0]["id"]

    # 1. Watch video -> must NOT become verified_mastered
    watch_resp = client.post(
        f"/api/skills/resources/{first_res_id}/progress",
        headers=auth_headers,
        json={"status": "completed"},
    )
    assert watch_resp.status_code == 200
    assert watch_resp.json()["resource_status"] == "completed"
    assert watch_resp.json()["skill_status"] != "verified_mastered"

    # 2. Pass skill assessment -> still needs practical/project for verified_mastered
    quiz = client.get(f"/api/skills/{skill_id}/assessment", headers=auth_headers).json()
    answers = {}
    for q in quiz["questions"]:
        # Correct answers for Python bank
        if q["id"] == "py-1":
            answers[q["id"]] = "The default list is evaluated once at function definition and shared across calls"
        elif q["id"] == "py-2":
            answers[q["id"]] = "context manager (`with` statement)"
        else:
            answers[q["id"]] = "O(1)"

    assess_resp = client.post(
        f"/api/skills/{skill_id}/assessment",
        headers=auth_headers,
        json={"answers": answers},
    )
    assert assess_resp.status_code == 200
    assert assess_resp.json()["passed"] is True
    assert assess_resp.json()["requires_practical_for_mastery"] is True
    assert assess_resp.json()["skill_status"] != "verified_mastered"

    # 3. Submit practical / project -> now verified_mastered!
    prac_resp = client.post(
        "/api/skills/practicals",
        headers=auth_headers,
        json={
            "skill_id": skill_id,
            "exercise_type": "project",
            "title": "Async Rate Limiter",
            "project_url": "https://github.com/example/rate-limiter",
        },
    )
    assert prac_resp.status_code == 200
    assert prac_resp.json()["skill_status"] == "verified_mastered"
