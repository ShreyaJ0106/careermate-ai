def test_interview_simulator_modes_voice_metrics_and_followups(client, auth_headers):
    start = client.post(
        "/api/prep/interviews",
        headers=auth_headers,
        json={
            "company_name": "FinTech Labs",
            "role_title": "Full Stack Engineer",
            "job_description": "React, Python, REST APIs, and PostgreSQL.",
            "mode": "technical",
            "max_questions": 2,
        },
    )
    assert start.status_code == 200
    session = start.json()
    assert session["status"] == "active"
    assert session["current_question"]["turn_number"] == 1
    assert "personality" in session["measurement_disclaimer"].lower()

    # Brief answer -> triggers adaptive follow-up + observable speech metrics only
    r1 = client.post(
        f"/api/prep/interviews/{session['id']}/respond",
        headers=auth_headers,
        json={
            "answer_text": "I used Python for an API project.",
            "input_mode": "voice",
            "speech_metrics": {"duration_seconds": 4.0, "word_count": 7, "pause_count": 1},
        },
    )
    assert r1.status_code == 200
    s1 = r1.json()
    first_turn = s1["turns"][0]
    assert first_turn["speech_metrics"]["words_per_minute"] > 0
    assert "confidence" not in first_turn["scores"]
    assert "personality" not in first_turn["scores"]
    assert "technical_correctness" in first_turn["scores"]
    assert len(first_turn["sample_improved_answer"]) > 20
    assert s1["current_question"]["is_follow_up"] is True

    # Detailed follow-up answer -> advances to next question
    r2 = client.post(
        f"/api/prep/interviews/{session['id']}/respond",
        headers=auth_headers,
        json={
            "answer_text": (
                "For instance, in our FastAPI service we added Pydantic schema validation, composite SQL indexes, "
                "and automated pytest coverage. Because latency spiked during burst traffic, we benchmarked endpoints "
                "and improved reliability, reducing 5xx errors measurably."
            ),
            "input_mode": "text",
        },
    )
    assert r2.status_code == 200
    s2 = r2.json()
    assert s2["current_question"]["is_follow_up"] is False

    # Complete remaining question
    done = client.post(f"/api/prep/interviews/{session['id']}/complete", headers=auth_headers)
    assert done.status_code == 200
    assert done.json()["status"] == "completed"
    assert done.json()["overall_score"] > 0
