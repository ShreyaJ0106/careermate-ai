import base64
import hashlib
import json
import logging
import secrets
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from urllib.parse import urlencode

import httpx
from sqlalchemy.orm import Session

from ..config import get_settings
from ..database import SessionLocal
from ..observability import record_telemetry_event
from ..models import (
    CuratedResource,
    InterviewSession,
    JobApplication,
    LearningRoadmap,
    MockTest,
    NotionConnection,
    NotionSyncJob,
    NotionSyncMapping,
    PracticalExerciseProgress,
    ResourceProgress,
    RoadmapTask,
    SkillAssessment,
    StudentProfile,
    StudentSkill,
    User,
)
from ..security import decrypt_secret, encrypt_secret, sign_oauth_state

logger = logging.getLogger(__name__)


def _notion_headers(access_token: str) -> Dict[str, str]:
    settings = get_settings()
    return {
        "Authorization": f"Bearer {access_token}",
        "Notion-Version": settings.notion_api_version,
        "Content-Type": "application/json",
    }


def _rich_text(content: str) -> List[Dict[str, Any]]:
    # Notion limits a single text block element to 2000 chars
    trimmed = (content or "")[:1950]
    return [{"type": "text", "text": {"content": trimmed}}]


def _heading_block(text: str, level: int = 2) -> Dict[str, Any]:
    key = f"heading_{level}"
    return {"object": "block", "type": key, key: {"rich_text": _rich_text(text)}}


def _paragraph_block(text: str) -> Dict[str, Any]:
    return {"object": "block", "type": "paragraph", "paragraph": {"rich_text": _rich_text(text)}}


def _bullet_block(text: str) -> Dict[str, Any]:
    return {"object": "block", "type": "bulleted_list_item", "bulleted_list_item": {"rich_text": _rich_text(text)}}


def _todo_block(text: str, checked: bool = False) -> Dict[str, Any]:
    return {"object": "block", "type": "to_do", "to_do": {"rich_text": _rich_text(text), "checked": checked}}


def build_oauth_authorize_url(user_id: int) -> Dict[str, str]:
    settings = get_settings()
    state = sign_oauth_state(user_id=user_id, nonce=secrets.token_urlsafe(12))
    params = {
        "client_id": settings.notion_client_id or "NOTION_CLIENT_ID_NOT_CONFIGURED",
        "response_type": "code",
        "owner": "user",
        "redirect_uri": settings.notion_redirect_uri,
        "state": state,
    }
    url = f"{settings.notion_oauth_authorize_url}?{urlencode(params)}"
    return {"authorize_url": url, "state": state, "configured": bool(settings.notion_client_id and settings.notion_client_secret)}


async def exchange_oauth_code_for_token(code: str) -> Dict[str, Any]:
    settings = get_settings()
    if not settings.notion_client_id or not settings.notion_client_secret:
        raise RuntimeError("Notion OAuth credentials (NOTION_CLIENT_ID / NOTION_CLIENT_SECRET) are not configured on backend.")

    basic_raw = f"{settings.notion_client_id}:{settings.notion_client_secret}".encode("utf-8")
    basic_b64 = base64.b64encode(basic_raw).decode("utf-8")
    headers = {
        "Authorization": f"Basic {basic_b64}",
        "Content-Type": "application/json",
        "Notion-Version": settings.notion_api_version,
    }
    payload = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": settings.notion_redirect_uri,
    }
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(settings.notion_oauth_token_url, headers=headers, json=payload)
        resp.raise_for_status()
        return resp.json()


def save_notion_connection(
    db: Session,
    user_id: int,
    access_token: str,
    workspace_id: str = "",
    workspace_name: str = "",
    bot_id: str = "",
) -> NotionConnection:
    encrypted = encrypt_secret(access_token)
    conn = db.query(NotionConnection).filter(NotionConnection.user_id == user_id).first()
    if not conn:
        conn = NotionConnection(
            user_id=user_id,
            encrypted_access_token=encrypted,
            workspace_id=workspace_id,
            workspace_name=workspace_name,
            bot_id=bot_id,
            sync_status="idle",
        )
        db.add(conn)
    else:
        conn.encrypted_access_token = encrypted
        conn.workspace_id = workspace_id
        conn.workspace_name = workspace_name
        conn.bot_id = bot_id
        conn.last_error = ""
    db.commit()
    db.refresh(conn)
    return conn


async def list_authorized_pages(db: Session, user_id: int) -> List[Dict[str, str]]:
    conn = db.query(NotionConnection).filter(NotionConnection.user_id == user_id).first()
    if not conn:
        raise ValueError("Notion is not connected")
    token = decrypt_secret(conn.encrypted_access_token)
    if not token:
        raise ValueError("Stored Notion token could not be decrypted")

    settings = get_settings()
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(
            f"{settings.notion_api_base_url}/search",
            headers=_notion_headers(token),
            json={"filter": {"value": "page", "property": "object"}, "page_size": 25},
        )
        resp.raise_for_status()
        data = resp.json()

    pages: List[Dict[str, str]] = []
    for item in data.get("results", []):
        title = "Untitled Page"
        props = item.get("properties", {})
        for prop_val in props.values():
            if prop_val.get("type") == "title" and prop_val.get("title"):
                title = "".join(t.get("plain_text", "") for t in prop_val["title"]) or "Untitled Page"
                break
        pages.append({"id": item["id"], "title": title, "url": item.get("url", "")})
    return pages


def build_career_report_payload(db: Session, user_id: int) -> Dict[str, Any]:
    """Assemble the full structured CareerMate AI report from the primary database."""
    user = db.query(User).filter(User.id == user_id).first()
    profile = db.query(StudentProfile).filter(StudentProfile.user_id == user_id).first()
    skills = db.query(StudentSkill).filter(StudentSkill.user_id == user_id).all()
    resources_done = (
        db.query(ResourceProgress, CuratedResource)
        .join(CuratedResource, ResourceProgress.resource_id == CuratedResource.id)
        .filter(ResourceProgress.user_id == user_id, ResourceProgress.status == "completed")
        .all()
    )
    practicals = db.query(PracticalExerciseProgress).filter(PracticalExerciseProgress.user_id == user_id).all()
    assessments = db.query(SkillAssessment).filter(SkillAssessment.user_id == user_id).all()
    roadmap = (
        db.query(LearningRoadmap)
        .filter(LearningRoadmap.user_id == user_id)
        .order_by(LearningRoadmap.created_at.desc())
        .first()
    )
    tasks = (
        db.query(RoadmapTask)
        .filter(RoadmapTask.roadmap_id == roadmap.id)
        .order_by(RoadmapTask.week_number.asc(), RoadmapTask.day_number.asc())
        .all()
        if roadmap
        else []
    )
    jobs = db.query(JobApplication).filter(JobApplication.user_id == user_id).order_by(JobApplication.updated_at.desc()).all()
    mock_tests = (
        db.query(MockTest)
        .filter(MockTest.user_id == user_id, MockTest.status == "submitted")
        .order_by(MockTest.submitted_at.asc())
        .all()
    )
    interviews = (
        db.query(InterviewSession)
        .filter(InterviewSession.user_id == user_id, InterviewSession.status == "completed")
        .order_by(InterviewSession.completed_at.asc())
        .all()
    )

    current_skills = list(profile.current_skills_json or []) if profile else []
    missing_skills = [s.skill.name for s in skills if s.status == "missing" and s.skill]
    weak_skills = [s.skill.name for s in skills if s.status in ("weak", "in_progress") and s.skill]
    mastered_skills = [s.skill.name for s in skills if s.status == "verified_mastered" and s.skill]

    recommendations = []
    if missing_skills:
        recommendations.append(f"Prioritize foundational learning and practicals for: {', '.join(missing_skills[:4])}.")
    if weak_skills:
        recommendations.append(f"Pass assessments and submit projects to verify: {', '.join(weak_skills[:4])}.")
    weak_interview_topics = []
    for iv in interviews:
        weak_interview_topics.extend(iv.weak_areas_json or [])
    if weak_interview_topics:
        recommendations.append(f"Schedule targeted interview drills for: {', '.join(dict.fromkeys(weak_interview_topics))}.")
    if not recommendations:
        recommendations.append("Keep iterating with job-specific mock tests and AI interviews to sharpen readiness.")

    return {
        "student_name": user.full_name if user else "Student",
        "student_email": user.email if user else "",
        "target_roles": (profile.target_roles_json or [profile.target_role]) if profile else ["Full Stack Developer"],
        "experience_level": profile.experience_level if profile else "student",
        "preferred_language": profile.preferred_language if profile else "en",
        "current_skills": sorted(set(current_skills + mastered_skills)),
        "missing_skills": missing_skills,
        "weak_skills": weak_skills,
        "mastered_skills": mastered_skills,
        "completed_resources": [
            {
                "id": rp.resource_id,
                "educator": res.educator_name,
                "title": res.title,
                "skill": res.skill_name,
                "url": res.youtube_url,
            }
            for rp, res in resources_done
        ],
        "projects_and_assessments": {
            "practicals": [
                {"id": p.id, "type": p.exercise_type, "title": p.title, "url": p.project_url}
                for p in practicals
            ],
            "assessments": [
                {"id": a.id, "skill_id": a.skill_id, "score": a.score, "passed": a.passed, "at": a.completed_at.isoformat()}
                for a in assessments
            ],
        },
        "weekly_tasks": [
            {
                "id": t.id,
                "week": t.week_number,
                "title": t.title,
                "skill": t.skill_name,
                "status": t.status,
                "project_url": t.project_submission_url,
            }
            for t in tasks
        ],
        "job_applications": [
            {
                "id": j.id,
                "company": j.company_name,
                "role": j.role_title,
                "status": j.status,
                "match_score": j.match_score,
            }
            for j in jobs
        ],
        "mock_test_attempts": [
            {
                "id": m.id,
                "title": m.title,
                "difficulty": m.difficulty,
                "percentage": m.percentage,
                "topic_scores": m.topic_scores_json or {},
                "submitted_at": m.submitted_at.isoformat() if m.submitted_at else "",
            }
            for m in mock_tests
        ],
        "interview_attempts": [
            {
                "id": iv.id,
                "mode": iv.mode,
                "company": iv.company_name,
                "role": iv.role_title,
                "score": iv.overall_score,
                "weak_areas": iv.weak_areas_json or [],
                "recommendations": iv.recommendations_json or [],
                "completed_at": iv.completed_at.isoformat() if iv.completed_at else "",
            }
            for iv in interviews
        ],
        "recommendations": recommendations,
    }


def _hash_dict(data: Any) -> str:
    return hashlib.sha256(json.dumps(data, sort_keys=True, default=str).encode("utf-8")).hexdigest()


async def _upsert_child_section_page(
    client: httpx.AsyncClient,
    db: Session,
    user_id: int,
    token: str,
    root_page_id: str,
    entity_type: str,
    entity_key: str,
    page_title: str,
    blocks: List[Dict[str, Any]],
) -> str:
    """Create or update a Notion child page idempotently without duplicating records."""
    settings = get_settings()
    headers = _notion_headers(token)
    content_hash = _hash_dict({"title": page_title, "blocks": blocks})

    mapping = (
        db.query(NotionSyncMapping)
        .filter(
            NotionSyncMapping.user_id == user_id,
            NotionSyncMapping.entity_type == entity_type,
            NotionSyncMapping.entity_key == entity_key,
        )
        .first()
    )

    if mapping and mapping.content_hash == content_hash:
        return mapping.notion_page_id

    if not mapping:
        resp = await client.post(
            f"{settings.notion_api_base_url}/pages",
            headers=headers,
            json={
                "parent": {"page_id": root_page_id},
                "properties": {"title": {"title": _rich_text(page_title)}},
                "children": blocks[:95],
            },
        )
        resp.raise_for_status()
        page_id = resp.json()["id"]
        mapping = NotionSyncMapping(
            user_id=user_id,
            entity_type=entity_type,
            entity_key=entity_key,
            notion_page_id=page_id,
            content_hash=content_hash,
        )
        db.add(mapping)
        db.flush()
        return page_id

    # Existing mapped page: clear old child blocks and append updated blocks (avoids duplicates)
    page_id = mapping.notion_page_id
    existing_children = await client.get(
        f"{settings.notion_api_base_url}/blocks/{page_id}/children?page_size=100",
        headers=headers,
    )
    if existing_children.status_code == 200:
        for child in existing_children.json().get("results", []):
            await client.delete(f"{settings.notion_api_base_url}/blocks/{child['id']}", headers=headers)

    if blocks:
        patch_resp = await client.patch(
            f"{settings.notion_api_base_url}/blocks/{page_id}/children",
            headers=headers,
            json={"children": blocks[:95]},
        )
        patch_resp.raise_for_status()

    mapping.content_hash = content_hash
    mapping.last_synced_at = datetime.now(timezone.utc)
    db.flush()
    return page_id


async def _append_historical_attempt_page(
    client: httpx.AsyncClient,
    db: Session,
    user_id: int,
    token: str,
    root_page_id: str,
    entity_type: str,
    attempt_key: str,
    page_title: str,
    blocks: List[Dict[str, Any]],
) -> Optional[str]:
    """Append historical test/interview attempt pages once per attempt ID so past timestamps are preserved."""
    mapping = (
        db.query(NotionSyncMapping)
        .filter(
            NotionSyncMapping.user_id == user_id,
            NotionSyncMapping.entity_type == entity_type,
            NotionSyncMapping.entity_key == attempt_key,
        )
        .first()
    )
    if mapping:
        # Already preserved in Notion—never overwrite historical performance
        return mapping.notion_page_id

    settings = get_settings()
    resp = await client.post(
        f"{settings.notion_api_base_url}/pages",
        headers=_notion_headers(token),
        json={
            "parent": {"page_id": root_page_id},
            "properties": {"title": {"title": _rich_text(page_title)}},
            "children": blocks[:95],
        },
    )
    resp.raise_for_status()
    page_id = resp.json()["id"]
    db.add(
        NotionSyncMapping(
            user_id=user_id,
            entity_type=entity_type,
            entity_key=attempt_key,
            notion_page_id=page_id,
            content_hash=_hash_dict(blocks),
        )
    )
    db.flush()
    return page_id


async def pull_completed_tasks_from_notion(db: Session, user_id: int) -> Dict[str, Any]:
    """Two-way sync: read checked to_do blocks in Notion and mark matching RoadmapTasks completed."""
    conn = db.query(NotionConnection).filter(NotionConnection.user_id == user_id).first()
    if not conn:
        raise ValueError("Notion account is not connected")
    token = decrypt_secret(conn.encrypted_access_token)
    if not token:
        raise ValueError("Notion token unavailable; reconnect Notion")

    mapping = (
        db.query(NotionSyncMapping)
        .filter(
            NotionSyncMapping.user_id == user_id,
            NotionSyncMapping.entity_type == "section",
            NotionSyncMapping.entity_key == "roadmap_and_projects",
        )
        .first()
    )
    if not mapping:
        return {"pulled_completed": 0, "message": "No roadmap section synced to Notion yet."}

    settings = get_settings()
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.get(
            f"{settings.notion_api_base_url}/blocks/{mapping.notion_page_id}/children?page_size=100",
            headers=_notion_headers(token),
        )
        if resp.status_code != 200:
            return {"pulled_completed": 0, "message": f"Notion returned status {resp.status_code}"}
        blocks = resp.json().get("results", [])

    checked_texts: List[str] = []
    for blk in blocks:
        if blk.get("type") == "to_do":
            todo = blk.get("to_do", {})
            if todo.get("checked") is True:
                txt = "".join(rt.get("plain_text", "") for rt in todo.get("rich_text", []))
                if txt.strip():
                    checked_texts.append(txt.strip())

    updated_count = 0
    if checked_texts:
        pending_tasks = (
            db.query(RoadmapTask)
            .filter(RoadmapTask.user_id == user_id, RoadmapTask.status == "pending")
            .all()
        )
        now = datetime.now(timezone.utc)
        for task in pending_tasks:
            if any(task.title in ct for ct in checked_texts):
                task.status = "completed"
                task.completed_at = now
                updated_count += 1
        if updated_count:
            db.commit()

    return {"pulled_completed": updated_count}


async def execute_notion_sync_job(db: Session, user_id: int, trigger_type: str = "manual") -> Dict[str, Any]:
    conn = db.query(NotionConnection).filter(NotionConnection.user_id == user_id).first()
    if not conn:
        raise ValueError("Notion account is not connected")
    if not conn.parent_page_id:
        raise ValueError("Select a destination Notion parent page before synchronizing")

    token = decrypt_secret(conn.encrypted_access_token)
    if not token:
        raise ValueError("Notion token unavailable; reconnect Notion")

    # Pull any checkboxes ticked in Notion before rebuilding report
    pulled_count = 0
    try:
        pull_res = await pull_completed_tasks_from_notion(db, user_id)
        pulled_count = pull_res.get("pulled_completed", 0)
    except Exception as pull_exc:
        logger.debug("Two-way Notion pull skipped: %s", pull_exc)

    job = NotionSyncJob(user_id=user_id, trigger_type=trigger_type, status="running")
    conn.sync_status = "syncing"
    db.add(job)
    db.commit()
    db.refresh(job)

    settings = get_settings()
    report = build_career_report_payload(db, user_id)
    sync_start = time.perf_counter()

    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            headers = _notion_headers(token)
            # 1. Ensure individual career preparation root page exists
            if not conn.root_report_page_id:
                root_resp = await client.post(
                    f"{settings.notion_api_base_url}/pages",
                    headers=headers,
                    json={
                        "parent": {"page_id": conn.parent_page_id},
                        "properties": {
                            "title": {"title": _rich_text(f"CareerMate AI Report – {report['student_name']}")}
                        },
                        "children": [
                            _heading_block("CareerMate AI – Individual Career Preparation Report", 1),
                            _paragraph_block(
                                "Synchronized from CareerMate AI (primary source of truth). "
                                "Historical mock test and interview attempts are preserved with timestamps."
                            ),
                        ],
                    },
                )
                root_resp.raise_for_status()
                conn.root_report_page_id = root_resp.json()["id"]
                db.flush()

            root_id = conn.root_report_page_id

            # 2. Profile, Target Roles & Recommendations
            profile_blocks = [
                _heading_block("Student Career Profile", 2),
                _bullet_block(f"Student: {report['student_name']} ({report['student_email']})"),
                _bullet_block(f"Experience Level: {report['experience_level']} | Language: {report['preferred_language'].upper()}"),
                _heading_block("Target Job Roles", 2),
                *[_bullet_block(r) for r in report["target_roles"]],
                _heading_block("Personalized Career Recommendations", 2),
                *[_bullet_block(rec) for rec in report["recommendations"]],
            ]
            await _upsert_child_section_page(
                client, db, user_id, token, root_id, "section", "profile_and_recommendations",
                "1. Career Profile, Target Roles & Recommendations", profile_blocks,
            )

            # 3. Current, Missing & Mastered Skills + Learning Resources
            skill_blocks = [
                _heading_block("Current & Verified Skills", 2),
                *([_bullet_block(s) for s in report["current_skills"]] or [_paragraph_block("None recorded yet.")]),
                _heading_block("Missing Skills (Priority Gaps)", 2),
                *([_bullet_block(s) for s in report["missing_skills"]] or [_paragraph_block("No missing skills identified.")]),
                _heading_block("Completed Learning Resources", 2),
                *(
                    [_bullet_block(f"[{r['skill']}] {r['educator']} – {r['title']} ({r['url']})") for r in report["completed_resources"]]
                    or [_paragraph_block("No completed videos recorded yet.")]
                ),
            ]
            await _upsert_child_section_page(
                client, db, user_id, token, root_id, "section", "skills_and_resources",
                "2. Skills Tracking & Learning Resources", skill_blocks,
            )

            # 4. Weekly Learning Tasks, Projects & Assessments
            roadmap_blocks = [
                _heading_block("Weekly Learning & Preparation Tasks", 2),
                *(
                    [
                        _todo_block(
                            f"Week {t['week']} [{t['skill']}]: {t['title']}"
                            + (f" (Project: {t['project_url']})" if t["project_url"] else ""),
                            checked=(t["status"] == "completed"),
                        )
                        for t in report["weekly_tasks"]
                    ]
                    or [_paragraph_block("No roadmap tasks generated yet.")]
                ),
                _heading_block("Project Progress & Skill Assessments", 2),
                *(
                    [_bullet_block(f"{p['type'].title()}: {p['title']} {p['url']}") for p in report["projects_and_assessments"]["practicals"]]
                    or [_paragraph_block("No practical/project submissions yet.")]
                ),
                *(
                    [
                        _bullet_block(
                            f"Assessment #{a['id']} (Skill ID {a['skill_id']}): {a['score']}% ({'PASSED' if a['passed'] else 'RETRY'}) at {a['at']}"
                        )
                        for a in report["projects_and_assessments"]["assessments"]
                    ]
                ),
            ]
            await _upsert_child_section_page(
                client, db, user_id, token, root_id, "section", "roadmap_and_projects",
                "3. Weekly Roadmap, Projects & Assessments", roadmap_blocks,
            )

            # 5. Job Application Tracker
            job_blocks = [
                _heading_block("Job Application Tracker", 2),
                *(
                    [
                        _bullet_block(
                            f"{j['company']} – {j['role']} | Status: {j['status'].upper()} | Skill Match: {j['match_score']}%"
                        )
                        for j in report["job_applications"]
                    ]
                    or [_paragraph_block("No job applications tracked yet.")]
                ),
            ]
            await _upsert_child_section_page(
                client, db, user_id, token, root_id, "section", "job_applications",
                "4. Job Application Tracker", job_blocks,
            )

            # 6. Historical Mock Test Attempts (preserve previous attempts & timestamps)
            for mt in report["mock_test_attempts"]:
                mt_blocks = [
                    _heading_block(f"Mock Test: {mt['title']}", 2),
                    _bullet_block(f"Submitted At: {mt['submitted_at']}"),
                    _bullet_block(f"Difficulty: {mt['difficulty']} | Score: {mt['percentage']}%"),
                    _heading_block("Topic-Wise Scores", 3),
                    *[
                        _bullet_block(f"{topic}: {info.get('percentage', 0)}% ({info.get('earned', 0)}/{info.get('possible', 0)})")
                        for topic, info in mt["topic_scores"].items()
                    ],
                ]
                await _append_historical_attempt_page(
                    client, db, user_id, token, root_id,
                    "mock_test_attempt", f"mock_test:{mt['id']}",
                    f"Mock Test Attempt #{mt['id']} – {mt['title']} ({mt['submitted_at'][:10]})",
                    mt_blocks,
                )

            # 7. Historical AI Interview Attempts & Feedback (preserve previous attempts & timestamps)
            for iv in report["interview_attempts"]:
                iv_blocks = [
                    _heading_block(f"AI Interview ({iv['mode'].upper()}): {iv['role']} @ {iv['company'] or 'Target Role'}", 2),
                    _bullet_block(f"Completed At: {iv['completed_at']}"),
                    _bullet_block(f"Overall Content Score: {iv['score']}/10"),
                    _bullet_block(f"Weak Areas: {', '.join(iv['weak_areas']) if iv['weak_areas'] else 'None identified'}"),
                    _heading_block("Recommendations", 3),
                    *[_bullet_block(rec) for rec in iv["recommendations"]],
                ]
                await _append_historical_attempt_page(
                    client, db, user_id, token, root_id,
                    "interview_attempt", f"interview:{iv['id']}",
                    f"Interview #{iv['id']} ({iv['mode'].upper()}) – {iv['role']} ({iv['completed_at'][:10]})",
                    iv_blocks,
                )

        now = datetime.now(timezone.utc)
        conn.last_synced_at = now
        conn.sync_status = "succeeded"
        conn.last_error = ""
        job.status = "succeeded"
        job.finished_at = now
        job.details_json = {
            "mock_tests_synced": len(report["mock_test_attempts"]),
            "interviews_synced": len(report["interview_attempts"]),
            "jobs_synced": len(report["job_applications"]),
            "tasks_pulled_from_notion": pulled_count,
        }
        db.commit()
        record_telemetry_event(
            category="notion",
            name=f"sync:{trigger_type}",
            status="ok",
            status_code=200,
            latency_ms=(time.perf_counter() - sync_start) * 1000.0,
            user_id=user_id,
        )
        return {"status": "succeeded", "last_synced_at": now.isoformat(), "job_id": job.id, "details": job.details_json}

    except Exception as exc:
        logger.error("Notion sync failed for user %s: %s", user_id, exc)
        record_telemetry_event(
            category="notion",
            name=f"sync:{trigger_type}",
            status="error",
            status_code=502,
            latency_ms=(time.perf_counter() - sync_start) * 1000.0,
            error_message=str(exc),
            user_id=user_id,
        )
        now = datetime.now(timezone.utc)
        conn.sync_status = "failed"
        conn.last_error = str(exc)
        job.status = "failed"
        job.error_message = str(exc)
        job.retry_count += 1
        backoff_minutes = 2 ** min(job.retry_count, 5)
        job.next_retry_at = now + timedelta(minutes=backoff_minutes)
        job.finished_at = now
        db.commit()
        return {
            "status": "failed",
            "error": str(exc),
            "job_id": job.id,
            "retry_count": job.retry_count,
            "next_retry_at": job.next_retry_at.isoformat(),
            "primary_db_safe": True,
        }


async def run_background_notion_sync(user_id: int, trigger_type: str = "auto") -> None:
    """Background task entry point using an independent DB session."""
    db = SessionLocal()
    try:
        conn = db.query(NotionConnection).filter(NotionConnection.user_id == user_id).first()
        if not conn or not conn.parent_page_id:
            return
        if trigger_type == "auto" and not conn.auto_sync_enabled:
            return
        await execute_notion_sync_job(db, user_id, trigger_type=trigger_type)
    except Exception as exc:
        logger.warning("Background Notion sync skipped/failed for user %s: %s", user_id, exc)
    finally:
        db.close()
