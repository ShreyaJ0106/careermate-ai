def test_register_login_profile_and_jobs(client, auth_headers):
    me = client.get("/api/auth/me", headers=auth_headers)
    assert me.status_code == 200
    assert me.json()["email"] == "student@careermate.ai"

    prof = client.put(
        "/api/profile",
        headers=auth_headers,
        json={
            "target_role": "Backend Developer",
            "current_skills": ["Python", "SQL & Data Analytics"],
            "resume_text": "Built REST APIs using Python and PostgreSQL.",
            "preferred_language": "hi",
            "weekly_hours": 12,
        },
    )
    assert prof.status_code == 200
    assert prof.json()["target_role"] == "Backend Developer"
    assert prof.json()["preferred_language"] == "hi"
    assert prof.json()["weekly_hours"] == 12

    job = client.post(
        "/api/jobs",
        headers=auth_headers,
        json={
            "company_name": "Acme Cloud",
            "role_title": "Backend Developer",
            "job_description": "Looking for Python, Backend Development, Docker, and SQL experience.",
            "status": "applied",
        },
    )
    assert job.status_code == 201
    job_data = job.json()
    assert job_data["company_name"] == "Acme Cloud"
    assert job_data["match_score"] > 0
    assert "Python" in job_data["required_skills"]

    updated = client.patch(
        f"/api/jobs/{job_data['id']}",
        headers=auth_headers,
        json={"status": "interviewing", "notes": "Round 1 scheduled"},
    )
    assert updated.status_code == 200
    assert updated.json()["status"] == "interviewing"


def test_strong_password_constraints_and_forgot_password_flow(client):
    # Weak passwords rejected on register
    weak_passwords = [
        "short1!",          # < 8 chars
        "lowercase123!",    # no uppercase
        "UPPERCASE123!",    # no lowercase
        "NoNumbersHere!",   # no digit
        "NoSpecial1234",    # no special char
        "Has Space123!",    # space disallowed
    ]
    for idx, bad_pw in enumerate(weak_passwords):
        res = client.post(
            "/api/auth/register",
            json={"email": f"weak{idx}@careermate.ai", "full_name": "Weak Test", "password": bad_pw},
        )
        assert res.status_code == 422

    # Register valid user
    ok = client.post(
        "/api/auth/register",
        json={"email": "resetuser@careermate.ai", "full_name": "Reset User", "password": "InitialPass123!"},
    )
    assert ok.status_code == 201

    # Unknown email returns neutral 200 without leaking a reset token
    unknown = client.post("/api/auth/forgot-password", json={"email": "nobody@careermate.ai"})
    assert unknown.status_code == 200
    assert "dev_reset_token" not in unknown.json()

    # Known email issues a local dev reset token
    forgot = client.post("/api/auth/forgot-password", json={"email": "resetuser@careermate.ai"})
    assert forgot.status_code == 200
    token = forgot.json().get("dev_reset_token")
    assert token

    # Weak new password rejected on reset
    weak_reset = client.post(
        "/api/auth/reset-password",
        json={"token": token, "new_password": "weak"},
    )
    assert weak_reset.status_code == 422

    # Valid new strong password updates the account
    reset = client.post(
        "/api/auth/reset-password",
        json={"token": token, "new_password": "UpdatedStrong99#"},
    )
    assert reset.status_code == 200

    # Reusing the same reset token fails
    reuse = client.post(
        "/api/auth/reset-password",
        json={"token": token, "new_password": "AnotherStrong99#"},
    )
    assert reuse.status_code == 400

    # Old password fails; new password succeeds
    old_login = client.post(
        "/api/auth/login",
        json={"email": "resetuser@careermate.ai", "password": "InitialPass123!"},
    )
    assert old_login.status_code == 401

    new_login = client.post(
        "/api/auth/login",
        json={"email": "resetuser@careermate.ai", "password": "UpdatedStrong99#"},
    )
    assert new_login.status_code == 200
    assert "access_token" in new_login.json()
    headers = {"Authorization": f"Bearer {new_login.json()['access_token']}"}

    # Update account full name
    patched = client.patch("/api/auth/me", headers=headers, json={"full_name": "Reset User Updated"})
    assert patched.status_code == 200
    assert patched.json()["full_name"] == "Reset User Updated"

    # Change password validation & update
    wrong_curr = client.post(
        "/api/auth/change-password",
        headers=headers,
        json={"current_password": "WrongPassword1!", "new_password": "BrandNewStrong1!"},
    )
    assert wrong_curr.status_code == 400

    same_pw = client.post(
        "/api/auth/change-password",
        headers=headers,
        json={"current_password": "UpdatedStrong99#", "new_password": "UpdatedStrong99#"},
    )
    assert same_pw.status_code == 400

    weak_new = client.post(
        "/api/auth/change-password",
        headers=headers,
        json={"current_password": "UpdatedStrong99#", "new_password": "weak"},
    )
    assert weak_new.status_code == 422

    ok_change = client.post(
        "/api/auth/change-password",
        headers=headers,
        json={"current_password": "UpdatedStrong99#", "new_password": "FinalStrong77$"},
    )
    assert ok_change.status_code == 200

    final_login = client.post(
        "/api/auth/login",
        json={"email": "resetuser@careermate.ai", "password": "FinalStrong77$"},
    )
    assert final_login.status_code == 200
