from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from ..models import (
    LearningRoadmap,
    RoadmapTask,
    StudentProfile,
)
from .skill_hub import PRACTICAL_AND_PROJECTS, analyze_student_skills


def generate_personalized_roadmap(
    db: Session,
    user_id: int,
    target_role: Optional[str] = None,
    job_application_id: Optional[int] = None,
    weekly_hours: Optional[int] = None,
    preferred_language: Optional[str] = None,
    weeks: int = 4,
) -> Dict[str, Any]:
    profile = db.query(StudentProfile).filter(StudentProfile.user_id == user_id).first()
    eff_hours = weekly_hours or (profile.weekly_hours if profile else 10)
    eff_lang = preferred_language or (profile.preferred_language if profile else "en")

    gap = analyze_student_skills(
        db=db,
        user_id=user_id,
        target_role=target_role,
        job_application_id=job_application_id,
        language=eff_lang,
    )
    eff_role = gap["target_role"]

    # Sort skills so missing & high-priority weak skills come first; skip already verified_mastered unless no gaps
    candidate_skills = [s for s in gap["skills"] if s["status"] != "verified_mastered"]
    if not candidate_skills:
        candidate_skills = gap["skills"]

    candidate_skills.sort(
        key=lambda s: (
            0 if s["status"] == "missing" else 1,
            -int(s["priority_score"]),
        )
    )

    title = f"{eff_role} – {weeks}-Week Personalized Roadmap"
    roadmap = LearningRoadmap(
        user_id=user_id,
        title=title,
        target_role=eff_role,
        job_application_id=job_application_id,
        weekly_hours=eff_hours,
        preferred_language=eff_lang,
        summary=(
            f"Tailored {weeks}-week plan ({eff_hours} hrs/week, language: {eff_lang.upper()}) "
            f"focusing on {len(gap['missing_skills'])} missing and {len(gap['weak_or_in_progress_skills'])} developing skills."
        ),
    )
    db.add(roadmap)
    db.flush()

    hours_per_task = max(1.0, round(eff_hours / 4.0, 1))
    tasks_to_create: List[RoadmapTask] = []

    for week in range(1, weeks + 1):
        skill_idx = (week - 1) % max(1, len(candidate_skills))
        skill_info = candidate_skills[skill_idx]
        skill_name = skill_info["skill_name"]
        priority = skill_info["priority_label"]
        resources = skill_info["resources"]
        res = resources[0] if resources else None
        guides = PRACTICAL_AND_PROJECTS.get(skill_name, {})

        # Day 1: Curated Video / Resource
        res_desc = (
            f"Watch {res['educator_name']}: {res['title']} ({res['language'].upper()}, {res['difficulty']}) — {res['youtube_url']}"
            if res
            else f"Study core concepts of {skill_name}."
        )
        tasks_to_create.append(
            RoadmapTask(
                roadmap_id=roadmap.id,
                user_id=user_id,
                job_application_id=job_application_id,
                week_number=week,
                day_number=1,
                skill_name=skill_name,
                task_type="video",
                title=f"Study {skill_name} fundamentals",
                description=res_desc,
                priority=priority,
                estimated_hours=hours_per_task,
            )
        )

        # Day 3: Practical Exercise
        tasks_to_create.append(
            RoadmapTask(
                roadmap_id=roadmap.id,
                user_id=user_id,
                job_application_id=job_application_id,
                week_number=week,
                day_number=3,
                skill_name=skill_name,
                task_type="exercise",
                title=f"Practical Drill: {skill_name}",
                description=guides.get("exercise", f"Complete hands-on exercise for {skill_name}."),
                priority=priority,
                estimated_hours=hours_per_task,
            )
        )

        # Day 5: Mini Project + Link Submission
        tasks_to_create.append(
            RoadmapTask(
                roadmap_id=roadmap.id,
                user_id=user_id,
                job_application_id=job_application_id,
                week_number=week,
                day_number=5,
                skill_name=skill_name,
                task_type="project",
                title=f"Project Milestone: {skill_name}",
                description=guides.get("project", f"Build a mini-project applying {skill_name} and submit repository URL."),
                priority=priority,
                estimated_hours=round(hours_per_task * 1.5, 1),
            )
        )

        # Day 6: Skill Assessment / Mock Check
        tasks_to_create.append(
            RoadmapTask(
                roadmap_id=roadmap.id,
                user_id=user_id,
                job_application_id=job_application_id,
                week_number=week,
                day_number=6,
                skill_name=skill_name,
                task_type="assessment",
                title=f"Skill Verification Quiz: {skill_name}",
                description=f"Pass the {skill_name} assessment (>=66%) to validate mastery.",
                priority=priority,
                estimated_hours=1.0,
            )
        )

    for task in tasks_to_create:
        db.add(task)
    db.commit()
    db.refresh(roadmap)
    return serialize_roadmap(db, roadmap)


def serialize_roadmap(db: Session, roadmap: LearningRoadmap) -> Dict[str, Any]:
    tasks = (
        db.query(RoadmapTask)
        .filter(RoadmapTask.roadmap_id == roadmap.id)
        .order_by(RoadmapTask.week_number.asc(), RoadmapTask.day_number.asc(), RoadmapTask.id.asc())
        .all()
    )
    by_week: Dict[int, List[Dict[str, Any]]] = defaultdict(list)
    completed_count = 0
    projects_submitted = 0
    hours_completed = 0.0

    for t in tasks:
        if t.status == "completed":
            completed_count += 1
            hours_completed += float(t.estimated_hours or 0.0)
        if t.project_submission_url:
            projects_submitted += 1
        by_week[t.week_number].append(
            {
                "id": t.id,
                "week_number": t.week_number,
                "day_number": t.day_number,
                "skill_name": t.skill_name,
                "task_type": t.task_type,
                "title": t.title,
                "description": t.description,
                "priority": t.priority,
                "estimated_hours": t.estimated_hours,
                "status": t.status,
                "project_submission_url": t.project_submission_url,
                "completed_at": t.completed_at.isoformat() if t.completed_at else None,
            }
        )

    weekly_achievements = []
    for week_num in sorted(by_week.keys()):
        week_tasks = by_week[week_num]
        done = sum(1 for x in week_tasks if x["status"] == "completed")
        total = len(week_tasks)
        pct = round((done / total) * 100.0, 1) if total else 0.0
        weekly_achievements.append(
            {
                "week_number": week_num,
                "completed_tasks": done,
                "total_tasks": total,
                "completion_percentage": pct,
                "badge": "Week Mastered" if pct == 100.0 else ("On Track" if pct >= 50.0 else "In Progress"),
                "tasks": week_tasks,
            }
        )

    total_tasks = len(tasks)
    overall_pct = round((completed_count / total_tasks) * 100.0, 1) if total_tasks else 0.0

    return {
        "id": roadmap.id,
        "title": roadmap.title,
        "target_role": roadmap.target_role,
        "job_application_id": roadmap.job_application_id,
        "weekly_hours": roadmap.weekly_hours,
        "preferred_language": roadmap.preferred_language,
        "summary": roadmap.summary,
        "created_at": roadmap.created_at.isoformat() if roadmap.created_at else None,
        "stats": {
            "total_tasks": total_tasks,
            "completed_tasks": completed_count,
            "overall_percentage": overall_pct,
            "projects_submitted": projects_submitted,
            "hours_completed": round(hours_completed, 1),
        },
        "weeks": weekly_achievements,
    }


def update_roadmap_task(
    db: Session,
    user_id: int,
    task_id: int,
    status_value: Optional[str] = None,
    project_submission_url: Optional[str] = None,
) -> Dict[str, Any]:
    task = db.query(RoadmapTask).filter(RoadmapTask.id == task_id, RoadmapTask.user_id == user_id).first()
    if not task:
        raise ValueError("Roadmap task not found")

    if project_submission_url is not None:
        task.project_submission_url = project_submission_url.strip()
        if task.project_submission_url and status_value is None:
            task.status = "completed"
            task.completed_at = datetime.now(timezone.utc)

    if status_value is not None:
        task.status = status_value
        task.completed_at = datetime.now(timezone.utc) if status_value == "completed" else None

    db.commit()
    db.refresh(task)
    roadmap = db.query(LearningRoadmap).filter(LearningRoadmap.id == task.roadmap_id).first()
    return serialize_roadmap(db, roadmap)


def build_roadmap_ics_calendar(db: Session, user_id: int, roadmap_id: int) -> str:
    """Export weekly learning roadmap tasks as an RFC 5545 .ics calendar file."""
    roadmap = (
        db.query(LearningRoadmap)
        .filter(LearningRoadmap.id == roadmap_id, LearningRoadmap.user_id == user_id)
        .first()
    )
    if not roadmap:
        raise ValueError("Learning roadmap not found")

    tasks = (
        db.query(RoadmapTask)
        .filter(RoadmapTask.roadmap_id == roadmap.id)
        .order_by(RoadmapTask.week_number.asc(), RoadmapTask.day_number.asc(), RoadmapTask.id.asc())
        .all()
    )
    base_day = (datetime.now(timezone.utc) + timedelta(days=1)).replace(hour=18, minute=0, second=0, microsecond=0)
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//CareerMate AI//Learning Roadmap//EN",
        "CALSCALE:GREGORIAN",
    ]
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    for t in tasks:
        offset_days = (max(1, t.week_number) - 1) * 7 + (max(1, t.day_number) - 1)
        start_dt = base_day + timedelta(days=offset_days)
        dur_minutes = max(30, int(round(float(t.estimated_hours or 1.0) * 60)))
        end_dt = start_dt + timedelta(minutes=dur_minutes)
        summary = f"[CareerMate] W{t.week_number}: {t.title}".replace("\n", " ")
        desc = (t.description or "").replace("\n", " ")
        lines.extend(
            [
                "BEGIN:VEVENT",
                f"UID:careermate-task-{t.id}@careermate.ai",
                f"DTSTAMP:{stamp}",
                f"DTSTART:{start_dt.strftime('%Y%m%dT%H%M%SZ')}",
                f"DTEND:{end_dt.strftime('%Y%m%dT%H%M%SZ')}",
                f"SUMMARY:{summary}",
                f"DESCRIPTION:{desc}",
                "END:VEVENT",
            ]
        )

    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"
