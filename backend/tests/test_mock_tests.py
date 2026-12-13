from app.services.mock_tests import validate_generated_question


def test_ai_question_validation_gate():
    assert validate_generated_question(
        {
            "question_type": "mcq",
            "prompt": "What does REST stand for in web APIs?",
            "options": [
                "Representational State Transfer",
                "Remote Execution System Transport",
                "Relational Entity Sync Table",
            ],
            "correct_answer": "Representational State Transfer",
            "explanation": "REST stands for Representational State Transfer.",
        }
    )

    # Rejects MCQ whose correct_answer is not in options
    assert not validate_generated_question(
        {
            "question_type": "mcq",
            "prompt": "What does REST stand for in web APIs?",
            "options": ["Option A", "Option B", "Option C"],
            "correct_answer": "Hallucinated Option D",
            "explanation": "Invalid",
        }
    )


def test_jd_analysis_and_mock_test_lifecycle(client, auth_headers):
    jd_resp = client.post(
        "/api/prep/jd/analyze",
        headers=auth_headers,
        json={
            "company_name": "Nova AI",
            "role_title": "Backend Python Developer",
            "job_description": "Build scalable FastAPI services in Python with SQL databases, Docker, and DSA problem solving.",
        },
    )
    assert jd_resp.status_code == 200
    jd = jd_resp.json()
    assert "Python" in jd["required_skills"]
    assert len(jd["aptitude_areas"]) > 0

    test_resp = client.post(
        "/api/prep/mock-tests",
        headers=auth_headers,
        json={
            "jd_analysis_id": jd["id"],
            "difficulty": "medium",
            "is_timed": True,
            "duration_minutes": 25,
            "question_count": 6,
            "question_types": ["mcq", "aptitude", "logical", "coding", "technical", "scenario"],
        },
    )
    assert test_resp.status_code == 200
    test_data = test_resp.json()
    assert len(test_data["questions"]) == 6
    assert "correct_answer" not in test_data["questions"][0]  # Answers hidden before submission

    answers = {}
    for q in test_data["questions"]:
        if q["options"]:
            answers[str(q["id"])] = q["options"][0]
        else:
            answers[str(q["id"])] = (
                "Use a hash map dict for O(n) lookup, persist to primary DB first, "
                "use a background queue with retry backoff, idempotency hash, and schema validation."
            )

    submit_resp = client.post(
        f"/api/prep/mock-tests/{test_data['id']}/submit",
        headers=auth_headers,
        json={"answers": answers},
    )
    assert submit_resp.status_code == 200
    graded = submit_resp.json()
    assert graded["status"] == "submitted"
    assert len(graded["topic_scores"]) > 0
    assert "explanation" in graded["questions"][0]
    assert "correct_answer" in graded["questions"][0]
