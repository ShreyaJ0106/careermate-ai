import io
from docx import Document


def test_learning_dashboard_and_resume_upload_ats(client, auth_headers):
    # Create a job application for JD matching
    job = client.post(
        "/api/jobs",
        headers=auth_headers,
        json={
            "company_name": "CloudNine",
            "role_title": "Backend Developer",
            "job_description": "Looking for Python, FastAPI, Docker, SQL, REST APIs, and automated unit testing with pytest.",
            "status": "saved",
        },
    ).json()

    # Generate roadmap and watch a video to populate learning dashboard
    client.post("/api/roadmap/generate", headers=auth_headers, json={"target_role": "Backend Developer", "weeks": 2})
    recs = client.get("/api/skills/recommendations?language=en", headers=auth_headers).json()
    client.post(
        f"/api/skills/resources/{recs[0]['id']}/progress",
        headers=auth_headers,
        json={"status": "completed"},
    )

    dash = client.get("/api/dashboard", headers=auth_headers)
    assert dash.status_code == 200
    d = dash.json()
    assert d["metrics"]["videos_completed_count"] == 1
    assert d["active_roadmap"] is not None
    assert len(d["completed_videos"]) == 1

    # 1. Upload weak .docx resume -> low/moderate ATS score + actionable changes
    doc = Document()
    doc.add_paragraph("Student Name")
    doc.add_paragraph("Built a simple Python script.")
    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)

    up_resp = client.post(
        "/api/dashboard/resume-upload",
        headers=auth_headers,
        files={"file": ("resume.docx", buf.read(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
        data={"job_application_id": str(job["id"]), "save_to_profile": "true"},
    )
    assert up_resp.status_code == 200
    initial_ats = up_resp.json()
    assert initial_ats["uploaded_filename"] == "resume.docx"
    assert initial_ats["ats_score"] < 70.0
    assert len(initial_ats["changes_required"]) > 0
    assert len(initial_ats["missing_skills"]) > 0

    # 2. Improve resume text -> re-check ATS score increases and saves to profile
    improved_resume = (
        "Summary: Backend Developer experienced in Python, FastAPI, Docker, SQL, and REST APIs.\n"
        "Contact: student@careermate.ai | github.com/student\n"
        "Skills: Python, Backend Development, Docker & DevOps, SQL & Data Analytics, pytest, git\n"
        "Experience:\n"
        "- Built and deployed FastAPI REST APIs in Docker containers, reducing p95 latency by 35% across 1000+ requests.\n"
        "- Engineered SQL schemas and automated unit testing with pytest covering 92% of endpoints.\n"
        "Education:\n"
        "B.Tech in Computer Science, 2026"
    )
    recheck = client.post(
        "/api/dashboard/resume-ats",
        headers=auth_headers,
        json={
            "resume_text": improved_resume,
            "job_application_id": job["id"],
            "save_to_profile": True,
        },
    )
    assert recheck.status_code == 200
    improved_ats = recheck.json()
    assert improved_ats["ats_score"] > initial_ats["ats_score"]
    assert improved_ats["ats_score"] >= 75.0
    assert improved_ats["suitability"] == "Strong Match"
    assert improved_ats["saved_to_profile"] is True

    # Verify saved on profile
    prof = client.get("/api/profile", headers=auth_headers).json()
    assert "FastAPI" in prof["resume_text"]


def test_public_try_analyze_sample_and_custom(client):
    # Sample demo works without auth
    demo = client.post("/api/dashboard/try-analyze", data={"use_sample": "true"})
    assert demo.status_code == 200
    d = demo.json()
    assert 0 <= d["ats_score"] <= 100
    assert d["verdict_label"]
    assert d["verdict_banner"]
    assert d["diagnostic_narrative"]

    # Custom pasted text works without auth
    custom = client.post(
        "/api/dashboard/try-analyze",
        data={
            "resume_text": "Python FastAPI SQL Docker developer with 35% latency improvement.",
            "job_description": "Seeking Backend Developer with Python, FastAPI, Docker, and SQL.",
        },
    )
    assert custom.status_code == 200
    assert "Python" in custom.json()["matched_skills"]
