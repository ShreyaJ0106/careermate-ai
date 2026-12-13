from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Literal, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import require_admin
from ..models import (
    Flashcard,
    InterviewLoop,
    InterviewSession,
    JDAnalysis,
    JobApplication,
    JobOfferComparison,
    LearningRoadmap,
    MicroDrillAttempt,
    MockTest,
    NotionConnection,
    NotionSyncJob,
    OutreachFollowUp,
    PracticalExerciseProgress,
    PublicReadinessProfile,
    ResourceProgress,
    ResumeVersion,
    RoadmapTask,
    SkillAssessment,
    StudentSkill,
    TelemetryEvent,
    User,
)
from ..observability import summarize_service_health

router = APIRouter(prefix="/api/admin", tags=["admin"])


class UserRoleUpdate(BaseModel):
    role: Literal["student", "admin"]


def _active_user_ids_since(db: Session, since: datetime) -> int:
    """Count distinct active users across telemetry and core learning actions since a timestamp."""
    user_ids = set()
    for (uid,) in (
        db.query(TelemetryEvent.user_id)
        .filter(TelemetryEvent.user_id.isnot(None), TelemetryEvent.created_at >= since)
        .distinct()
        .all()
    ):
        if uid:
            user_ids.add(uid)
    for model, col in (
        (MockTest, MockTest.started_at),
        (InterviewSession, InterviewSession.started_at),
        (MicroDrillAttempt, MicroDrillAttempt.completed_at),
        (SkillAssessment, SkillAssessment.completed_at),
    ):
        for (uid,) in db.query(model.user_id).filter(col >= since).distinct().all():
            user_ids.add(uid)
    return len(user_ids)


def _compute_top_slow_endpoints(db: Session, limit: int = 8) -> List[Dict[str, Any]]:
    """Aggregate average and P95 HTTP endpoint latency from recent telemetry events."""
    http_events = (
        db.query(TelemetryEvent)
        .filter(TelemetryEvent.category == "http")
        .order_by(TelemetryEvent.created_at.desc())
        .limit(1000)
        .all()
    )
    grouped: Dict[str, List[TelemetryEvent]] = defaultdict(list)
    for ev in http_events:
        grouped[ev.name].append(ev)

    summary = []
    for name, items in grouped.items():
        latencies = sorted(float(i.latency_ms or 0.0) for i in items)
        count = len(latencies)
        avg_ms = round(sum(latencies) / count, 1) if count else 0.0
        p95_idx = min(count - 1, max(0, int(0.95 * (count - 1)))) if count else 0
        p95_ms = round(latencies[p95_idx], 1) if count else 0.0
        err_cnt = sum(1 for i in items if i.status == "error")
        summary.append(
            {
                "endpoint": name,
                "calls": count,
                "avg_latency_ms": avg_ms,
                "p95_latency_ms": p95_ms,
                "error_count": err_cnt,
            }
        )
    summary.sort(key=lambda r: (r["p95_latency_ms"], r["avg_latency_ms"]), reverse=True)
    return summary[:limit]


def _build_7d_trends(db: Session, now: datetime) -> List[Dict[str, Any]]:
    """Aggregate daily signups, /try runs, AI calls, and errors over the last 7 UTC days."""
    today = now.date()
    days = [today - timedelta(days=offset) for offset in range(6, -1, -1)]
    since = datetime.combine(days[0], datetime.min.time(), tzinfo=timezone.utc)

    buckets: Dict[str, Dict[str, Any]] = {
        d.isoformat(): {
            "date": d.isoformat(),
            "label": d.strftime("%b %d"),
            "signups": 0,
            "try_runs": 0,
            "ai_calls": 0,
            "errors": 0,
        }
        for d in days
    }

    for (created_at,) in db.query(User.created_at).filter(User.created_at >= since).all():
        if created_at:
            key = created_at.date().isoformat()
            if key in buckets:
                buckets[key]["signups"] += 1

    for ev in db.query(TelemetryEvent).filter(TelemetryEvent.created_at >= since).all():
        if not ev.created_at:
            continue
        key = ev.created_at.date().isoformat()
        if key not in buckets:
            continue
        if ev.name == "POST /api/dashboard/try-analyze":
            buckets[key]["try_runs"] += 1
        if ev.category == "ai":
            buckets[key]["ai_calls"] += 1
        if ev.status == "error":
            buckets[key]["errors"] += 1

    return list(buckets.values())


@router.get("/overview")
def get_admin_overview(
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    since_24h = now - timedelta(hours=24)
    since_7d = now - timedelta(days=7)
    since_30d = now - timedelta(days=30)

    total_users = db.query(User).count()
    admin_count = db.query(User).filter(User.role == "admin").count()
    student_count = total_users - admin_count

    growth = {
        "signups_24h": db.query(User).filter(User.created_at >= since_24h).count(),
        "signups_7d": db.query(User).filter(User.created_at >= since_7d).count(),
        "signups_30d": db.query(User).filter(User.created_at >= since_30d).count(),
        "dau": _active_user_ids_since(db, since_24h),
        "wau": _active_user_ids_since(db, since_7d),
    }

    security_and_abuse = {
        "rate_limit_blocks_429": db.query(TelemetryEvent).filter(TelemetryEvent.status_code == 429).count(),
        "auth_failures_401_403": db.query(TelemetryEvent).filter(TelemetryEvent.status_code.in_([401, 403])).count(),
        "server_errors_5xx": db.query(TelemetryEvent).filter(TelemetryEvent.status_code >= 500).count(),
    }

    skills_verified = db.query(StudentSkill).filter(StudentSkill.status == "verified_mastered").count()
    assessments_total = db.query(SkillAssessment).count()
    assessments_passed = db.query(SkillAssessment).filter(SkillAssessment.passed == True).count()
    resources_completed = db.query(ResourceProgress).filter(ResourceProgress.status == "completed").count()
    practicals_completed = db.query(PracticalExerciseProgress).count()
    roadmap_tasks_total = db.query(RoadmapTask).count()
    roadmap_tasks_completed = db.query(RoadmapTask).filter(RoadmapTask.status == "completed").count()
    micro_drills_completed = db.query(MicroDrillAttempt).count()
    jd_analyses_run = db.query(JDAnalysis).count()

    mock_tests_total = db.query(MockTest).count()
    mock_tests_submitted = db.query(MockTest).filter(MockTest.status == "submitted").count()
    mock_avg_score = db.query(func.avg(MockTest.percentage)).filter(MockTest.status == "submitted").scalar()

    interviews_started = db.query(InterviewSession).count()
    interviews_completed = db.query(InterviewSession).filter(InterviewSession.status == "completed").count()
    interview_avg_score = db.query(func.avg(InterviewSession.overall_score)).filter(InterviewSession.status == "completed").scalar()

    # Measured ATS score improvement across users with multiple saved ResumeVersions
    all_versions = db.query(ResumeVersion).order_by(ResumeVersion.user_id.asc(), ResumeVersion.version_number.asc()).all()
    versions_by_user: Dict[int, List[ResumeVersion]] = defaultdict(list)
    for rv in all_versions:
        versions_by_user[rv.user_id].append(rv)
    latest_ats_scores = [float(items[-1].ats_score or 0.0) for items in versions_by_user.values() if items]
    ats_deltas = [
        round(float(items[-1].ats_score or 0.0) - float(items[0].ats_score or 0.0), 1)
        for items in versions_by_user.values()
        if len(items) >= 2
    ]
    avg_latest_ats = round(sum(latest_ats_scores) / len(latest_ats_scores), 1) if latest_ats_scores else 0.0
    avg_ats_improvement = round(sum(ats_deltas) / len(ats_deltas), 1) if ats_deltas else 0.0
    best_ats_improvement = round(max(ats_deltas), 1) if ats_deltas else 0.0

    learning_and_quality = {
        "skills_verified_mastered": skills_verified,
        "skill_assessments_passed": assessments_passed,
        "skill_assessment_pass_rate_pct": round((assessments_passed / assessments_total) * 100.0, 1) if assessments_total else 0.0,
        "resources_completed": resources_completed,
        "practical_exercises_completed": practicals_completed,
        "roadmap_tasks_total": roadmap_tasks_total,
        "roadmap_tasks_completed": roadmap_tasks_completed,
        "roadmap_completion_rate_pct": round((roadmap_tasks_completed / roadmap_tasks_total) * 100.0, 1) if roadmap_tasks_total else 0.0,
        "micro_drills_completed": micro_drills_completed,
        "jd_analyses_run": jd_analyses_run,
        "mock_tests_submitted": mock_tests_submitted,
        "mock_test_completion_rate_pct": round((mock_tests_submitted / mock_tests_total) * 100.0, 1) if mock_tests_total else 0.0,
        "mock_test_avg_score_pct": round(float(mock_avg_score or 0.0), 1),
        "ai_interviews_completed": interviews_completed,
        "ai_interview_avg_score": round(float(interview_avg_score or 0.0), 1),
        "resume_users_tracked": len(versions_by_user),
        "avg_latest_ats_score": avg_latest_ats,
        "avg_ats_score_improvement": avg_ats_improvement,
        "best_ats_score_improvement": best_ats_improvement,
    }

    notion_sync_jobs = {
        "total": db.query(NotionSyncJob).count(),
        "succeeded": db.query(NotionSyncJob).filter(NotionSyncJob.status == "succeeded").count(),
        "failed": db.query(NotionSyncJob).filter(NotionSyncJob.status == "failed").count(),
        "queued_or_running": db.query(NotionSyncJob).filter(NotionSyncJob.status.in_(["queued", "running"])).count(),
    }

    feature_usage = {
        "resume_versions_saved": db.query(ResumeVersion).count(),
        "jd_analyses_run": jd_analyses_run,
        "skill_assessments_taken": assessments_total,
        "resources_completed": resources_completed,
        "practical_exercises_completed": practicals_completed,
        "learning_roadmaps_created": db.query(LearningRoadmap).count(),
        "mock_tests_created": mock_tests_total,
        "daily_micro_drills": micro_drills_completed,
        "ai_interviews_started": interviews_started,
        "interview_loops_started": db.query(InterviewLoop).count(),
        "flashcards_generated": db.query(Flashcard).count(),
        "job_applications_tracked": db.query(JobApplication).count(),
        "offers_compared": db.query(JobOfferComparison).count(),
        "outreach_sequences": db.query(OutreachFollowUp).count(),
        "notion_connections": db.query(NotionConnection).count(),
        "public_readiness_cards": db.query(PublicReadinessProfile).filter(PublicReadinessProfile.is_public == True).count(),
        "public_try_runs": db.query(TelemetryEvent).filter(TelemetryEvent.name == "POST /api/dashboard/try-analyze").count(),
    }

    service_health = summarize_service_health(db)
    recent_errors = (
        db.query(TelemetryEvent)
        .filter(TelemetryEvent.status == "error")
        .order_by(TelemetryEvent.created_at.desc())
        .limit(15)
        .all()
    )

    return {
        "users": {
            "total": total_users,
            "students": student_count,
            "admins": admin_count,
        },
        "growth": growth,
        "security_and_abuse": security_and_abuse,
        "learning_and_quality": learning_and_quality,
        "notion_sync_jobs": notion_sync_jobs,
        "trends_7d": _build_7d_trends(db, now),
        "top_slow_endpoints": _compute_top_slow_endpoints(db),
        "feature_usage": feature_usage,
        "service_health": service_health,
        "recent_errors": [
            {
                "id": e.id,
                "category": e.category,
                "name": e.name,
                "status_code": e.status_code,
                "latency_ms": e.latency_ms,
                "error_message": e.error_message,
                "request_id": e.request_id,
                "created_at": e.created_at.isoformat() if e.created_at else None,
            }
            for e in recent_errors
        ],
    }


@router.get("/users")
def list_users_for_admin(
    q: str = Query(default="", max_length=120),
    role: Optional[str] = Query(default=None),
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    query = db.query(User)
    search = q.strip()
    if search:
        pattern = f"%{search}%"
        query = query.filter(or_(User.email.ilike(pattern), User.full_name.ilike(pattern)))
    if role in ("student", "admin"):
        query = query.filter(User.role == role)

    users = query.order_by(User.created_at.desc()).limit(100).all()

    test_counts = dict(db.query(MockTest.user_id, func.count(MockTest.id)).group_by(MockTest.user_id).all())
    interview_counts = dict(db.query(InterviewSession.user_id, func.count(InterviewSession.id)).group_by(InterviewSession.user_id).all())
    roadmap_counts = dict(db.query(LearningRoadmap.user_id, func.count(LearningRoadmap.id)).group_by(LearningRoadmap.user_id).all())
    verified_counts = dict(
        db.query(StudentSkill.user_id, func.count(StudentSkill.id))
        .filter(StudentSkill.status == "verified_mastered")
        .group_by(StudentSkill.user_id)
        .all()
    )
    last_active_map = dict(
        db.query(TelemetryEvent.user_id, func.max(TelemetryEvent.created_at))
        .filter(TelemetryEvent.user_id.isnot(None))
        .group_by(TelemetryEvent.user_id)
        .all()
    )

    return {
        "users": [
            {
                "id": u.id,
                "email": u.email,
                "full_name": u.full_name,
                "role": u.role or "student",
                "created_at": u.created_at.isoformat() if u.created_at else None,
                "last_active_at": last_active_map[u.id].isoformat() if last_active_map.get(u.id) else None,
                "activity": {
                    "mock_tests": int(test_counts.get(u.id, 0)),
                    "interviews": int(interview_counts.get(u.id, 0)),
                    "roadmaps": int(roadmap_counts.get(u.id, 0)),
                    "skills_verified": int(verified_counts.get(u.id, 0)),
                },
            }
            for u in users
        ]
    }


@router.patch("/users/{user_id}/role")
def update_user_role(
    user_id: int,
    payload: UserRoleUpdate,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    target = db.query(User).filter(User.id == user_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    if target.id == admin_user.id and payload.role != "admin":
        raise HTTPException(status_code=400, detail="Admins cannot demote themselves")
    target.role = payload.role
    db.commit()
    return {"id": target.id, "email": target.email, "role": target.role}
