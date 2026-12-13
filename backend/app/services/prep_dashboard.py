from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from ..models import (
    CuratedResource,
    Flashcard,
    InterviewSession,
    InterviewTurn,
    JobApplication,
    LearningRoadmap,
    MicroDrillAttempt,
    MockTest,
    MockTestQuestion,
    RoadmapTask,
    StudentProfile,
)
from .ai_client import call_llm_json
from .mock_tests import CURATED_QUESTION_BANK, OBJECTIVE_TYPES
from .roadmap import generate_personalized_roadmap, serialize_roadmap
from .skill_hub import PRACTICAL_AND_PROJECTS, analyze_student_skills


def get_performance_dashboard(db: Session, user_id: int) -> Dict[str, Any]:
    tests = (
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
    jobs = {
        j.id: j for j in db.query(JobApplication).filter(JobApplication.user_id == user_id).all()
    }

    test_history = [
        {
            "id": t.id,
            "title": t.title,
            "job_application_id": t.job_application_id,
            "difficulty": t.difficulty,
            "percentage": t.percentage,
            "submitted_at": t.submitted_at.isoformat() if t.submitted_at else None,
        }
        for t in tests
    ]
    interview_history = [
        {
            "id": s.id,
            "mode": s.mode,
            "role_title": s.role_title,
            "company_name": s.company_name,
            "job_application_id": s.job_application_id,
            "overall_score": s.overall_score,
            "completed_at": s.completed_at.isoformat() if s.completed_at else None,
        }
        for s in interviews
    ]

    # Identify weak topics across tests and interviews
    topic_percentages: Dict[str, List[float]] = defaultdict(list)
    for t in tests:
        for topic, stats in (t.topic_scores_json or {}).items():
            topic_percentages[topic].append(float(stats.get("percentage", 0.0)))

    weak_topics: List[Dict[str, Any]] = []
    for topic, scores in topic_percentages.items():
        avg = round(sum(scores) / len(scores), 1)
        if avg < 75.0:
            weak_topics.append({"topic": topic, "average_percentage": avg, "attempts": len(scores)})
    weak_topics.sort(key=lambda x: x["average_percentage"])

    weak_interview_areas: List[str] = []
    for s in interviews:
        for area in s.weak_areas_json or []:
            if area not in weak_interview_areas:
                weak_interview_areas.append(area)

    # Recommendations: targeted videos + practical projects
    profile = db.query(StudentProfile).filter(StudentProfile.user_id == user_id).first()
    lang = profile.preferred_language if profile else "en"
    weak_names = [w["topic"] for w in weak_topics] + weak_interview_areas
    resources = db.query(CuratedResource).filter(CuratedResource.language == lang).all()
    recommended_videos = []
    seen_urls = set()
    for r in resources:
        if any(w.lower() in r.skill_name.lower() or r.skill_name.lower() in w.lower() for w in weak_names):
            if r.youtube_url not in seen_urls:
                seen_urls.add(r.youtube_url)
                recommended_videos.append(
                    {
                        "educator_name": r.educator_name,
                        "skill": r.skill_name,
                        "title": r.title,
                        "youtube_url": r.youtube_url,
                        "language": r.language,
                    }
                )
    if not recommended_videos:
        for r in resources[:4]:
            recommended_videos.append(
                {
                    "educator_name": r.educator_name,
                    "skill": r.skill_name,
                    "title": r.title,
                    "youtube_url": r.youtube_url,
                    "language": r.language,
                }
            )

    recommended_projects = []
    for w in weak_names[:4]:
        guide = PRACTICAL_AND_PROJECTS.get(w)
        if guide:
            recommended_projects.append({"skill": w, "project": guide["project"], "exercise": guide["exercise"]})

    # Cross-application comparison
    app_buckets: Dict[int, Dict[str, Any]] = {}
    for jid, job in jobs.items():
        app_tests = [t for t in tests if t.job_application_id == jid]
        app_interviews = [s for s in interviews if s.job_application_id == jid]
        app_buckets[jid] = {
            "job_application_id": jid,
            "company_name": job.company_name,
            "role_title": job.role_title,
            "skill_match_score": job.match_score,
            "mock_test_count": len(app_tests),
            "avg_mock_test_pct": round(sum(t.percentage for t in app_tests) / len(app_tests), 1)
            if app_tests
            else None,
            "interview_count": len(app_interviews),
            "avg_interview_score": round(sum(s.overall_score for s in app_interviews) / len(app_interviews), 1)
            if app_interviews
            else None,
        }

    avg_test_pct = round(sum(t.percentage for t in tests) / len(tests), 1) if tests else 0.0
    avg_int_score = round(sum(s.overall_score for s in interviews) / len(interviews), 1) if interviews else 0.0

    return {
        "summary": {
            "total_mock_tests": len(tests),
            "average_mock_test_percentage": avg_test_pct,
            "total_interviews": len(interviews),
            "average_interview_score": avg_int_score,
        },
        "mock_test_history": test_history,
        "interview_history": interview_history,
        "weak_topics": weak_topics,
        "weak_interview_areas": weak_interview_areas,
        "recommended_videos": recommended_videos[:6],
        "recommended_projects": recommended_projects,
        "application_comparison": list(app_buckets.values()),
    }


def generate_job_preparation_plan(db: Session, user_id: int, job_application_id: int) -> Dict[str, Any]:
    job = (
        db.query(JobApplication)
        .filter(JobApplication.id == job_application_id, JobApplication.user_id == user_id)
        .first()
    )
    if not job:
        raise ValueError("Job application not found")

    # Check weak test/interview topics for this job to inject targeted practice tasks
    gap = analyze_student_skills(db=db, user_id=user_id, job_application_id=job_application_id)
    base_plan = generate_personalized_roadmap(
        db=db,
        user_id=user_id,
        target_role=job.role_title,
        job_application_id=job_application_id,
        weeks=3,
    )

    roadmap_id = base_plan["id"]
    roadmap = db.query(LearningRoadmap).filter(LearningRoadmap.id == roadmap_id).first()
    roadmap.title = f"{job.company_name} – {job.role_title} Prep Plan"

    # Append job-specific mock test & AI interview milestones
    db.add(
        RoadmapTask(
            roadmap_id=roadmap_id,
            user_id=user_id,
            job_application_id=job_application_id,
            week_number=2,
            day_number=7,
            skill_name=gap["required_skills"][0] if gap["required_skills"] else job.role_title,
            task_type="mock_test",
            title=f"Timed Mock Test for {job.company_name} ({job.role_title})",
            description="Complete a medium-difficulty timed mock test covering technical, aptitude, and coding sections.",
            priority="high",
            estimated_hours=1.0,
        )
    )
    db.add(
        RoadmapTask(
            roadmap_id=roadmap_id,
            user_id=user_id,
            job_application_id=job_application_id,
            week_number=3,
            day_number=7,
            skill_name=job.role_title,
            task_type="interview",
            title=f"AI Technical & Behavioral Interview Simulation ({job.company_name})",
            description="Complete one Technical and one Behavioral AI interview session and review sample improved answers.",
            priority="high",
            estimated_hours=1.5,
        )
    )
    db.commit()
    db.refresh(roadmap)
    return serialize_roadmap(db, roadmap)


def update_roadmap_from_prep_activity(
    db: Session,
    user_id: int,
    activity_type: str,
    job_application_id: Optional[int],
    weak_topics: List[str],
) -> None:
    """Update matching roadmap task and add targeted follow-up review tasks when weak areas emerge."""
    q = db.query(RoadmapTask).filter(
        RoadmapTask.user_id == user_id,
        RoadmapTask.task_type == activity_type,
        RoadmapTask.status == "pending",
    )
    if job_application_id is not None:
        q = q.filter(RoadmapTask.job_application_id == job_application_id)
    matching_task = q.order_by(RoadmapTask.week_number.asc()).first()
    if matching_task:
        matching_task.status = "completed"
        matching_task.completed_at = datetime.now(timezone.utc)

    if weak_topics:
        active_roadmap = (
            db.query(LearningRoadmap)
            .filter(LearningRoadmap.user_id == user_id)
            .order_by(LearningRoadmap.created_at.desc())
            .first()
        )
        if active_roadmap:
            top_weak = weak_topics[0]
            already_queued = (
                db.query(RoadmapTask)
                .filter(
                    RoadmapTask.roadmap_id == active_roadmap.id,
                    RoadmapTask.skill_name == top_weak,
                    RoadmapTask.status == "pending",
                    RoadmapTask.title.like("Targeted Drill:%"),
                )
                .first()
            )
            if not already_queued:
                db.add(
                    RoadmapTask(
                        roadmap_id=active_roadmap.id,
                        user_id=user_id,
                        job_application_id=job_application_id,
                        week_number=1,
                        day_number=7,
                        skill_name=top_weak,
                        task_type="exercise",
                        title=f"Targeted Drill: Improve {top_weak}",
                        description=f"Added automatically based on recent {activity_type.replace('_', ' ')} performance.",
                        priority="high",
                        estimated_hours=1.5,
                    )
                )
    db.commit()


def _compute_drill_streak(db: Session, user_id: int) -> int:
    rows = (
        db.query(MicroDrillAttempt.drill_date)
        .filter(MicroDrillAttempt.user_id == user_id)
        .distinct()
        .all()
    )
    dates = sorted({r[0] for r in rows}, reverse=True)
    if not dates:
        return 0
    today = date.today()
    yesterday = today - timedelta(days=1)
    first = date.fromisoformat(dates[0])
    if first not in (today, yesterday):
        return 0
    streak = 0
    expected = first
    date_set = {date.fromisoformat(d) for d in dates}
    while expected in date_set:
        streak += 1
        expected = expected - timedelta(days=1)
    return streak


def get_daily_micro_drill(db: Session, user_id: int) -> Dict[str, Any]:
    dash = get_performance_dashboard(db, user_id)
    weak_names = {w["topic"].lower() for w in dash["weak_topics"]}
    objective_bank = [q for q in CURATED_QUESTION_BANK if q["question_type"] in OBJECTIVE_TYPES]
    objective_bank.sort(key=lambda q: (0 if q["topic"].lower() in weak_names else 1))
    selected = objective_bank[:3]

    today_str = date.today().isoformat()
    today_attempt = (
        db.query(MicroDrillAttempt)
        .filter(MicroDrillAttempt.user_id == user_id, MicroDrillAttempt.drill_date == today_str)
        .order_by(MicroDrillAttempt.completed_at.desc())
        .first()
    )
    return {
        "drill_date": today_str,
        "streak_days": _compute_drill_streak(db, user_id),
        "completed_today": bool(today_attempt),
        "latest_today_score": today_attempt.score if today_attempt else None,
        "questions": [
            {
                "id": f"drill-{idx}",
                "topic": q["topic"],
                "question_type": q["question_type"],
                "prompt": q["prompt"],
                "options": q["options"],
            }
            for idx, q in enumerate(selected, start=1)
        ],
    }


def submit_daily_micro_drill(db: Session, user_id: int, answers: Dict[str, str]) -> Dict[str, Any]:
    dash = get_performance_dashboard(db, user_id)
    weak_names = {w["topic"].lower() for w in dash["weak_topics"]}
    objective_bank = [q for q in CURATED_QUESTION_BANK if q["question_type"] in OBJECTIVE_TYPES]
    objective_bank.sort(key=lambda q: (0 if q["topic"].lower() in weak_names else 1))
    selected = objective_bank[:3]

    correct = 0
    feedback = []
    topics = []
    for idx, q in enumerate(selected, start=1):
        qid = f"drill-{idx}"
        chosen = (answers.get(qid) or "").strip()
        is_right = chosen == q["correct_answer"].strip()
        if is_right:
            correct += 1
        topics.append(q["topic"])
        feedback.append(
            {
                "id": qid,
                "topic": q["topic"],
                "your_answer": chosen,
                "correct_answer": q["correct_answer"],
                "is_correct": is_right,
                "explanation": q["explanation"],
            }
        )

    score = round(correct * 10.0, 1)
    max_score = round(len(selected) * 10.0, 1)
    today_str = date.today().isoformat()
    db.add(
        MicroDrillAttempt(
            user_id=user_id,
            drill_date=today_str,
            score=score,
            max_score=max_score,
            topics_json=list(dict.fromkeys(topics)),
        )
    )
    db.commit()
    return {
        "drill_date": today_str,
        "score": score,
        "max_score": max_score,
        "percentage": round((score / max_score) * 100.0, 1) if max_score else 0.0,
        "streak_days": _compute_drill_streak(db, user_id),
        "feedback": feedback,
    }


def sync_flashcards_from_mistakes(db: Session, user_id: int) -> int:
    """Create spaced-repetition flashcards from missed mock test questions & weak interview turns."""
    existing_fronts = {
        f.front_prompt for f in db.query(Flashcard).filter(Flashcard.user_id == user_id).all()
    }
    created = 0

    missed_qs = (
        db.query(MockTestQuestion)
        .join(MockTest, MockTestQuestion.mock_test_id == MockTest.id)
        .filter(MockTest.user_id == user_id, MockTest.status == "submitted", MockTestQuestion.is_correct == False)
        .all()
    )
    for q in missed_qs:
        if q.prompt not in existing_fronts:
            db.add(
                Flashcard(
                    user_id=user_id,
                    topic=q.topic,
                    front_prompt=q.prompt,
                    back_answer=f"Answer: {q.correct_answer}\nWhy: {q.explanation}",
                    source="mistake",
                )
            )
            existing_fronts.add(q.prompt)
            created += 1

    weak_turns = (
        db.query(InterviewTurn)
        .join(InterviewSession, InterviewTurn.session_id == InterviewSession.id)
        .filter(InterviewSession.user_id == user_id, InterviewTurn.answer_text != "", InterviewTurn.overall_turn_score < 7.0)
        .all()
    )
    for t in weak_turns:
        if t.question_text not in existing_fronts:
            db.add(
                Flashcard(
                    user_id=user_id,
                    topic=t.topic,
                    front_prompt=t.question_text,
                    back_answer=f"Sample Improved Answer: {t.sample_improved_answer}",
                    source="interview",
                )
            )
            existing_fronts.add(t.question_text)
            created += 1

    if not existing_fronts:
        for q in CURATED_QUESTION_BANK[:3]:
            db.add(
                Flashcard(
                    user_id=user_id,
                    topic=q["topic"],
                    front_prompt=q["prompt"],
                    back_answer=f"{q['correct_answer']}\n{q['explanation']}",
                    source="curated",
                )
            )
            created += 1

    if created:
        db.commit()
    return created


def list_flashcards_with_due(db: Session, user_id: int) -> Dict[str, Any]:
    sync_flashcards_from_mistakes(db, user_id)
    now = datetime.now(timezone.utc)
    cards = (
        db.query(Flashcard)
        .filter(Flashcard.user_id == user_id)
        .order_by(Flashcard.due_at.asc(), Flashcard.id.asc())
        .all()
    )

    def _is_due(c: Flashcard) -> bool:
        dt = c.due_at
        if dt is None:
            return True
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt <= now

    due_cards = [c for c in cards if _is_due(c)]
    return {
        "total_cards": len(cards),
        "due_count": len(due_cards),
        "due_cards": [
            {
                "id": c.id,
                "topic": c.topic,
                "front_prompt": c.front_prompt,
                "back_answer": c.back_answer,
                "source": c.source,
                "interval_days": c.interval_days,
                "repetitions": c.repetitions,
                "last_rating": c.last_rating,
            }
            for c in due_cards
        ],
    }


def review_flashcard(db: Session, user_id: int, card_id: int, rating: str) -> Dict[str, Any]:
    card = db.query(Flashcard).filter(Flashcard.id == card_id, Flashcard.user_id == user_id).first()
    if not card:
        raise ValueError("Flashcard not found")

    now = datetime.now(timezone.utc)
    if rating == "again":
        next_interval = 0
        card.repetitions = 0
    elif rating == "good":
        next_interval = max(1, card.interval_days * 2) if card.interval_days > 0 else 1
        card.repetitions += 1
    else:  # easy
        next_interval = max(3, card.interval_days * 3) if card.interval_days > 0 else 3
        card.repetitions += 1

    card.interval_days = next_interval
    card.last_rating = rating
    card.due_at = now + timedelta(days=next_interval)
    db.commit()
    db.refresh(card)
    return {
        "id": card.id,
        "interval_days": card.interval_days,
        "last_rating": card.last_rating,
        "due_at": card.due_at.isoformat(),
    }


async def ask_study_copilot(db: Session, user_id: int, question: str) -> Dict[str, Any]:
    """Contextual AI study mentor grounded in the student's actual skill gaps, roadmap, and test history."""
    profile = db.query(StudentProfile).filter(StudentProfile.user_id == user_id).first()
    dash = get_performance_dashboard(db, user_id)
    gap = analyze_student_skills(db=db, user_id=user_id, language=profile.preferred_language if profile else "en")
    roadmap = (
        db.query(LearningRoadmap)
        .filter(LearningRoadmap.user_id == user_id)
        .order_by(LearningRoadmap.created_at.desc())
        .first()
    )
    pending_tasks = (
        db.query(RoadmapTask)
        .filter(RoadmapTask.roadmap_id == roadmap.id, RoadmapTask.status == "pending")
        .order_by(RoadmapTask.week_number.asc(), RoadmapTask.day_number.asc())
        .limit(3)
        .all()
        if roadmap
        else []
    )

    weak_topics = [w["topic"] for w in dash["weak_topics"]] + dash["weak_interview_areas"]
    missing = gap["missing_skills"]
    focus_topic = (weak_topics or missing or gap["required_skills"] or ["Python"])[0]

    action_steps = []
    if pending_tasks:
        action_steps.append(f"Finish your next roadmap task: '{pending_tasks[0].title}' ({pending_tasks[0].estimated_hours}h).")
    if weak_topics:
        action_steps.append(f"Drill weak test/interview topic '{weak_topics[0]}' using Daily Micro-Drills or Flashcards.")
    if missing:
        action_steps.append(f"Close missing skill '{missing[0]}' in AI Skill Hub: watch 1 curated tutorial, then build its practical exercise.")
    if not action_steps:
        action_steps = [
            f"Take a medium-difficulty timed mock test focusing on {focus_topic}.",
            "Run one Resume 'Grill Me' AI interview session to stress-test your project bullets.",
            "Review 5 spaced-repetition flashcards.",
        ]

    answer = (
        f"Based on your current {gap['target_role']} profile ({len(missing)} missing skills, "
        f"{len(weak_topics)} weak practice topics, {len(pending_tasks)} upcoming roadmap tasks), "
        f"focus your next study block on **{focus_topic}**."
    )

    ai_res = await call_llm_json(
        system_prompt="Return JSON `{\"answer\": \"...\", \"action_steps\": [\"...\", \"...\"]}` giving concise study advice grounded in the user context.",
        user_prompt=f"Question: {question}\nRole: {gap['target_role']}\nMissing: {missing}\nWeak: {weak_topics}\nPending tasks: {[t.title for t in pending_tasks]}",
    )
    if ai_res and isinstance(ai_res.get("answer"), str) and ai_res["answer"].strip():
        answer = ai_res["answer"].strip()
    if ai_res and isinstance(ai_res.get("action_steps"), list) and ai_res["action_steps"]:
        action_steps = [str(s) for s in ai_res["action_steps"][:4]]

    return {
        "question": question,
        "focus_topic": focus_topic,
        "answer": answer,
        "action_steps": action_steps,
        "recommended_videos": dash["recommended_videos"][:3],
    }
