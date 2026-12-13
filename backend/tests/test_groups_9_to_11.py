from app.security import rate_limiter


def test_group9_magic_bytes_and_rate_limiting(client, auth_headers):
    # Spoofed PDF header rejected
    bad_pdf = client.post(
        "/api/dashboard/resume-upload",
        headers=auth_headers,
        files={"file": ("fake.pdf", b"NOT_A_REAL_PDF_HEADER", "application/pdf")},
    )
    assert bad_pdf.status_code == 400
    assert "magic-byte" in bad_pdf.json()["detail"].lower()

    # Spoofed DOCX header rejected
    bad_docx = client.post(
        "/api/dashboard/resume-upload",
        headers=auth_headers,
        files={"file": ("fake.docx", b"NOT_A_ZIP_HEADER", "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
    )
    assert bad_docx.status_code == 400
    assert "magic-byte" in bad_docx.json()["detail"].lower()

    # Sliding-window rate limit check (5 requests/min on public_try)
    rate_limiter.reset()
    try:
        for _ in range(5):
            r = client.post("/api/dashboard/try-analyze", data={"use_sample": "true"})
            assert r.status_code == 200
        blocked = client.post("/api/dashboard/try-analyze", data={"use_sample": "true"})
        assert blocked.status_code == 429
    finally:
        rate_limiter.reset()


def test_group10_sql_js_runners_bilingual_and_copilot(client, auth_headers):
    test = client.post(
        "/api/prep/mock-tests",
        headers=auth_headers,
        json={"role_title": "Full Stack Engineer", "question_count": 8, "question_types": ["coding"]},
    ).json()

    sql_q = next((q for q in test["questions"] if q.get("rubric", {}).get("language") == "sql"), None)
    js_q = next((q for q in test["questions"] if q.get("rubric", {}).get("language") == "javascript"), None)
    assert sql_q is not None
    assert js_q is not None

    # Valid read-only SQL passes
    sql_ok = client.post(
        "/api/prep/coding/run",
        headers=auth_headers,
        json={
            "question_id": sql_q["id"],
            "code": "SELECT company, role, match_score FROM applications WHERE match_score >= 70 ORDER BY match_score DESC;",
        },
    )
    assert sql_ok.status_code == 200
    assert sql_ok.json()["passed_count"] == 1

    # Mutating SQL blocked
    sql_bad = client.post(
        "/api/prep/coding/run",
        headers=auth_headers,
        json={"question_id": sql_q["id"], "code": "DROP TABLE applications;"},
    )
    assert sql_bad.status_code == 200
    assert sql_bad.json()["passed_count"] == 0

    # Valid JS twoSum passes via Node runner
    js_ok = client.post(
        "/api/prep/coding/run",
        headers=auth_headers,
        json={
            "question_id": js_q["id"],
            "code": (
                "function twoSum(nums, target) {\n"
                "  const seen = new Map();\n"
                "  for (let i = 0; i < nums.length; i++) {\n"
                "    const need = target - nums[i];\n"
                "    if (seen.has(need)) return [seen.get(need), i];\n"
                "    seen.set(nums[i], i);\n"
                "  }\n"
                "  return [];\n"
                "}"
            ),
        },
    )
    assert js_ok.status_code == 200
    assert js_ok.json()["passed_count"] == js_ok.json()["total_count"]

    # Bilingual Hindi cheat sheet & interview
    catalog = client.get("/api/skills/catalog", headers=auth_headers).json()
    py_id = next(s["id"] for s in catalog if s["name"] == "Python")
    hi_sheet = client.get(f"/api/skills/{py_id}/cheat-sheet?language=hi", headers=auth_headers)
    assert hi_sheet.status_code == 200
    assert hi_sheet.json()["language"] == "hi"
    assert "Hinglish" in hi_sheet.json()["core_concepts"][0]

    hi_iv = client.post(
        "/api/prep/interviews",
        headers=auth_headers,
        json={"role_title": "Backend Developer", "mode": "technical", "language": "hi", "max_questions": 2},
    )
    assert hi_iv.status_code == 200
    assert "Hinglish" in hi_iv.json()["current_question"]["question_text"]

    # Contextual AI Study Copilot
    copilot = client.post(
        "/api/prep/copilot",
        headers=auth_headers,
        json={"question": "What should I practice in the next 45 minutes?"},
    )
    assert copilot.status_code == 200
    assert len(copilot.json()["action_steps"]) >= 1
    assert copilot.json()["focus_topic"]


def test_group11_weekly_digest_pdf_and_outreach_sequencer(client, auth_headers):
    digest = client.get("/api/dashboard/weekly-digest.pdf", headers=auth_headers)
    assert digest.status_code == 200
    assert digest.headers["content-type"] == "application/pdf"
    assert digest.content.startswith(b"%PDF-")

    created = client.post(
        "/api/dashboard/outreach",
        headers=auth_headers,
        json={"company_name": "Stripe", "role_title": "Backend Engineer", "contact_name": "Priya", "channel": "linkedin", "stage": "day0"},
    )
    assert created.status_code == 200
    item = created.json()
    assert "Priya" in item["template_message"]

    adv = client.patch(
        f"/api/dashboard/outreach/{item['id']}",
        headers=auth_headers,
        json={"status": "sent", "stage": "day4"},
    )
    assert adv.status_code == 200
    assert adv.json()["stage"] == "day4"
    assert "circling back" in adv.json()["template_message"]

    listed = client.get("/api/dashboard/outreach", headers=auth_headers).json()["items"]
    assert len(listed) == 1

    deleted = client.delete(f"/api/dashboard/outreach/{item['id']}", headers=auth_headers)
    assert deleted.status_code == 200
