def test_performance_dashboard_and_job_prep_plan(client, auth_headers):
    job = client.post(
        "/api/jobs",
        headers=auth_headers,
        json={
            "company_name": "DataScale",
            "role_title": "Data Analyst",
            "job_description": "SQL, Python, analytics dashboards, and testing.",
            "status": "applied",
        },
    ).json()

    plan = client.post(f"/api/prep/plan/{job['id']}", headers=auth_headers)
    assert plan.status_code == 200
    plan_data = plan.json()
    assert "DataScale" in plan_data["title"]
    task_types = {t["task_type"] for w in plan_data["weeks"] for t in w["tasks"]}
    assert "mock_test" in task_types
    assert "interview" in task_types

    # Run a mock test tied to this job application
    mt = client.post(
        "/api/prep/mock-tests",
        headers=auth_headers,
        json={"job_application_id": job["id"], "question_count": 4, "question_types": ["mcq", "aptitude"]},
    ).json()
    submit = client.post(
        f"/api/prep/mock-tests/{mt['id']}/submit",
        headers=auth_headers,
        json={"answers": {str(q["id"]): "wrong" for q in mt["questions"]}},
    )
    assert submit.status_code == 200

    dash = client.get("/api/prep/dashboard", headers=auth_headers)
    assert dash.status_code == 200
    d = dash.json()
    assert d["summary"]["total_mock_tests"] == 1
    assert len(d["weak_topics"]) > 0
    assert len(d["recommended_videos"]) > 0
    assert len(d["application_comparison"]) == 1
    assert d["application_comparison"][0]["mock_test_count"] == 1

    # Roadmap mock_test task should auto-complete and inject targeted drill for weak topic
    rm = client.get("/api/roadmap", headers=auth_headers).json()["active"]
    all_tasks = [t for w in rm["weeks"] for t in w["tasks"]]
    assert any(t["task_type"] == "mock_test" and t["status"] == "completed" for t in all_tasks)
    assert any(t["title"].startswith("Targeted Drill:") for t in all_tasks)
