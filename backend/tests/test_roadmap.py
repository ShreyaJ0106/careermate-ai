def test_personalized_roadmap_generation_and_achievements(client, auth_headers):
    gen = client.post(
        "/api/roadmap/generate",
        headers=auth_headers,
        json={
            "target_role": "Full Stack Developer",
            "weekly_hours": 10,
            "preferred_language": "en",
            "weeks": 3,
        },
    )
    assert gen.status_code == 200
    roadmap = gen.json()
    assert roadmap["weekly_hours"] == 10
    assert len(roadmap["weeks"]) == 3
    assert roadmap["stats"]["total_tasks"] == 12
    assert roadmap["stats"]["completed_tasks"] == 0

    week1_tasks = roadmap["weeks"][0]["tasks"]
    project_task = next(t for t in week1_tasks if t["task_type"] == "project")

    # Submit project URL and mark tasks completed
    upd = client.patch(
        f"/api/roadmap/tasks/{project_task['id']}",
        headers=auth_headers,
        json={"project_submission_url": "https://github.com/student/fullstack-demo"},
    )
    assert upd.status_code == 200
    updated_map = upd.json()
    assert updated_map["stats"]["completed_tasks"] == 1
    assert updated_map["stats"]["projects_submitted"] == 1

    # Complete remaining tasks in Week 1 to unlock Week Mastered badge
    for t in week1_tasks:
        if t["id"] != project_task["id"]:
            res = client.patch(
                f"/api/roadmap/tasks/{t['id']}",
                headers=auth_headers,
                json={"status": "completed"},
            )
            assert res.status_code == 200

    latest = client.get("/api/roadmap", headers=auth_headers)
    assert latest.status_code == 200
    week1_summary = latest.json()["active"]["weeks"][0]
    assert week1_summary["completion_percentage"] == 100.0
    assert week1_summary["badge"] == "Week Mastered"
