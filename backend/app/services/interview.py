import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from ..models import InterviewLoop, InterviewSession, InterviewTurn, JDAnalysis, StudentProfile
from .ai_client import call_llm_json
from .mock_tests import analyze_job_description

MEASUREMENT_DISCLAIMER = (
    "Evaluation scores measure answer content (relevance, completeness, clarity, communication structure, "
    "and technical correctness). Observable voice characteristics (word count, words per minute, pauses) are "
    "descriptive only; CareerMate AI never claims to measure personality, confidence, or facial expressions."
)


def _generate_question_plan(
    mode: str,
    role_title: str,
    company_name: str,
    skills: List[str],
    resume_text: str,
    max_questions: int,
) -> List[Dict[str, str]]:
    company_label = company_name or "the target company"
    skill_1 = skills[0] if len(skills) > 0 else "your primary technical stack"
    skill_2 = skills[1] if len(skills) > 1 else "system architecture"
    resume_hint = "your resume projects" if resume_text.strip() else "a recent project you built"

    plans = {
        "technical": [
            {
                "topic": skill_1,
                "question": f"For the {role_title} role at {company_label}, walk through how you used {skill_1} in {resume_hint} and explain one key technical trade-off you made.",
            },
            {
                "topic": skill_2,
                "question": f"How would you design and test a scalable {skill_2} component for {company_label} that handles sudden traffic spikes or partial dependency failures?",
            },
            {
                "topic": "Debugging & Quality",
                "question": f"Describe a tough bug or performance bottleneck you resolved in {skill_1}. How did you isolate the root cause and prevent regressions?",
            },
            {
                "topic": "Data & API Reliability",
                "question": "How do you ensure data consistency, input validation, and backward compatibility when evolving an API or database schema?",
            },
            {
                "topic": "Security & Deployment",
                "question": "What security checks and observability signals do you prioritize before deploying a backend or full-stack feature to production?",
            },
        ],
        "hr": [
            {
                "topic": "Motivation & Role Fit",
                "question": f"Why are you interested in the {role_title} opportunity at {company_label}, and how does it align with your preparation so far?",
            },
            {
                "topic": "Strengths & Growth",
                "question": "Which technical strength from your background will add immediate value, and which skill are you actively improving right now?",
            },
            {
                "topic": "Team Collaboration",
                "question": "Tell me about a time you received constructive feedback on your work. How did you respond and what changed afterward?",
            },
            {
                "topic": "Prioritization",
                "question": "How do you manage competing deadlines when preparing deliverables or learning new tools under time constraints?",
            },
            {
                "topic": "Career Vision",
                "question": f"What do you hope to accomplish in your first 90 days as a {role_title}?",
            },
        ],
        "behavioral": [
            {
                "topic": "Problem Ownership (STAR)",
                "question": "Tell me about a time a project requirement was ambiguous or changed late in development. What steps did you take to clarify and deliver it?",
            },
            {
                "topic": "Conflict Resolution (STAR)",
                "question": "Describe a technical disagreement with a teammate. How did you evaluate options and reach alignment?",
            },
            {
                "topic": "Learning Agility (STAR)",
                "question": f"Share an example where you had to learn {skill_1} or another unfamiliar technology quickly to unblock a project.",
            },
            {
                "topic": "Handling Setbacks (STAR)",
                "question": "Tell me about a mistake or failed experiment in a project. What did you learn and how did you improve your process?",
            },
            {
                "topic": "Impact & Metrics (STAR)",
                "question": "Describe the project from your resume you are most proud of and quantify the outcome or improvement you achieved.",
            },
        ],
        "managerial": [
            {
                "topic": "Delivery Planning",
                "question": f"If tasked with leading a small feature pod for {role_title} at {company_label}, how would you scope milestones, risks, and QA gates?",
            },
            {
                "topic": "Technical Trade-offs",
                "question": "How do you decide between shipping a pragmatic MVP quickly versus investing upfront in deeper architectural refactoring?",
            },
            {
                "topic": "Cross-Functional Alignment",
                "question": "How would you communicate a critical technical delay or security risk to non-engineering stakeholders?",
            },
            {
                "topic": "Mentorship & Code Review",
                "question": "What principles guide your code reviews so they raise engineering quality while remaining supportive for junior peers?",
            },
            {
                "topic": "Post-Incident Culture",
                "question": "After a production incident, how do you lead a blameless postmortem and ensure follow-up actions actually ship?",
            },
        ],
        "system_design": [
            {
                "topic": "High-Level Architecture & Scale",
                "question": f"Design the core backend architecture for a {role_title} platform at {company_label} handling 10x traffic spikes. What components, load balancing, and data stores do you choose?",
            },
            {
                "topic": "Caching & Database Bottlenecks",
                "question": "How do you prevent database hotspots and cache stampedes using Redis/CDN, read replicas, or composite indexing?",
            },
            {
                "topic": "Async Queues & Idempotency",
                "question": "How would you design background sync jobs and webhook retries so transient downstream outages do not drop or duplicate user updates?",
            },
            {
                "topic": "Rate Limiting & Resilience",
                "question": "Explain how you would implement API rate limiting, circuit breakers, and graceful degradation when an external AI or third-party API slows down.",
            },
            {
                "topic": "Observability & Trade-offs",
                "question": "Which latency SLIs, error budgets, and distributed tracing signals would you monitor, and what single bottleneck would you fix first?",
            },
        ],
        "grill_me": _build_grill_me_questions(role_title, skills, resume_text),
    }
    selected = plans.get(mode, plans["technical"])
    return selected[:max_questions]


def _build_grill_me_questions(role_title: str, skills: List[str], resume_text: str) -> List[Dict[str, str]]:
    claims = [
        ln.strip(" -•*\t")
        for ln in (resume_text or "").splitlines()
        if len(ln.strip()) > 24 and (
            any(ch.isdigit() for ch in ln)
            or any(k in ln.lower() for k in ("built", "reduced", "improved", "designed", "api", "sql", "%"))
        )
    ]
    claim_1 = claims[0] if claims else f"your flagship {role_title} project"
    claim_2 = claims[1] if len(claims) > 1 else f"your hands-on work with {skills[0] if skills else 'backend systems'}"
    skill_1 = skills[0] if skills else "Python"
    skill_2 = skills[1] if len(skills) > 1 else "SQL & Data Analytics"

    return [
        {
            "topic": "Resume Claim Verification",
            "question": f"On your resume, you highlight: \"{claim_1}\". Walk through the exact baseline metric, how you verified the improvement, and what failed on your first attempt.",
        },
        {
            "topic": f"Deep Dive: {skill_1}",
            "question": f"You list {skill_1} on your resume. What is a subtle production bug or concurrency/edge-case trap in {skill_1}, and how did your implementation guard against it?",
        },
        {
            "topic": "Architecture Ownership",
            "question": f"Regarding \"{claim_2}\": why did you choose that specific architecture over a simpler alternative, and what breaks first at 10x scale?",
        },
        {
            "topic": f"Trade-offs in {skill_2}",
            "question": f"If I inspect your {skill_2} code right now, which tests, schema constraints, or error-handling paths would prove it's production-ready?",
        },
        {
            "topic": "Post-Project Reflection",
            "question": "Looking back at your top resume project, what one design decision would you rewrite today and why?",
        },
    ]


async def start_interview_session(
    db: Session,
    user_id: int,
    mode: str = "technical",
    jd_analysis_id: Optional[int] = None,
    job_application_id: Optional[int] = None,
    company_name: str = "",
    role_title: Optional[str] = None,
    job_description: Optional[str] = None,
    max_questions: int = 5,
    language: str = "en",
) -> Dict[str, Any]:
    if jd_analysis_id:
        jd = db.query(JDAnalysis).filter(JDAnalysis.id == jd_analysis_id, JDAnalysis.user_id == user_id).first()
        if not jd:
            raise ValueError("JD analysis not found")
    else:
        jd = analyze_job_description(
            db=db,
            user_id=user_id,
            job_application_id=job_application_id,
            company_name=company_name,
            role_title=role_title or "Software Engineer",
            job_description=job_description,
        )

    profile = db.query(StudentProfile).filter(StudentProfile.user_id == user_id).first()
    resume_text = profile.resume_text if profile else ""
    skills = jd.required_skills_json or ["Python", "Backend Development"]

    plan = _generate_question_plan(
        mode=mode,
        role_title=jd.role_title,
        company_name=jd.company_name,
        skills=skills,
        resume_text=resume_text,
        max_questions=max_questions,
    )

    first_q = plan[0]
    if language == "hi":
        first_q = {
            "topic": first_q["topic"],
            "question": f"[Hindi/Hinglish Mode] {first_q['question']} (Aap English ya Hinglish me jawab de sakte hain.)",
        }
    ai_q = await call_llm_json(
        system_prompt="Return JSON `{\"question\": \"...\", \"topic\": \"...\"}` for a single interview opening question.",
        user_prompt=f"Mode: {mode}\nRole: {jd.role_title}\nCompany: {jd.company_name}\nSkills: {skills}\nResume: {resume_text[:800]}",
    )
    if ai_q and isinstance(ai_q.get("question"), str) and len(ai_q["question"].strip()) > 15:
        first_q = {"topic": str(ai_q.get("topic") or first_q["topic"]), "question": ai_q["question"].strip()}

    session = InterviewSession(
        user_id=user_id,
        jd_analysis_id=jd.id,
        job_application_id=jd.job_application_id,
        mode=mode,
        company_name=jd.company_name,
        role_title=jd.role_title,
        status="active",
        current_question_index=1,
        max_questions=max_questions,
    )
    db.add(session)
    db.flush()

    turn = InterviewTurn(
        session_id=session.id,
        turn_number=1,
        is_follow_up=False,
        topic=first_q["topic"],
        question_text=first_q["question"],
    )
    db.add(turn)
    db.commit()
    db.refresh(session)
    return serialize_interview_session(db, session)


def _compute_observable_speech_metrics(answer_text: str, input_mode: str, raw_metrics: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    words = re.findall(r"\b\w+\b", answer_text)
    word_count = len(words)
    filler_words = re.findall(r"\b(um|uh|basically|actually|literally)\b", answer_text.lower())
    star_detected = {
        "situation_context": any(k in answer_text.lower() for k in ("situation", "context", "when", "project", "during")),
        "action_taken": any(k in answer_text.lower() for k in ("implemented", "built", "designed", "refactored", "tested", "led", "added")),
        "measurable_result": bool(re.search(r"(\d+%|\d+x|reduced|improved|increased|saved|latency|reliability)", answer_text.lower())),
    }

    if input_mode != "voice" and not raw_metrics:
        return {
            "input_mode": "text",
            "word_count": word_count,
            "filler_word_count": len(filler_words),
            "star_elements": star_detected,
        }

    raw = raw_metrics or {}
    duration = float(raw.get("duration_seconds") or 0.0)
    reported_wc = int(raw.get("word_count") or word_count)
    wpm = float(raw.get("words_per_minute") or (round((reported_wc / duration) * 60.0, 1) if duration > 0 else 0.0))
    pauses = int(raw.get("pause_count") or 0)

    pace_observation = "Not timed"
    if wpm > 0:
        if wpm < 105:
            pace_observation = f"Measured speaking rate: {wpm} WPM (slower, deliberate pace)"
        elif wpm <= 160:
            pace_observation = f"Measured speaking rate: {wpm} WPM (moderate conversational pace)"
        else:
            pace_observation = f"Measured speaking rate: {wpm} WPM (fast pace; consider brief pauses)"

    return {
        "input_mode": "voice",
        "word_count": reported_wc,
        "duration_seconds": duration,
        "words_per_minute": wpm,
        "pause_count": pauses,
        "filler_word_count": len(filler_words),
        "star_elements": star_detected,
        "observable_pace_note": pace_observation,
        "note": "Observable speech measurements only; not an assessment of personality, confidence, or emotion.",
    }


def _evaluate_interview_answer(
    mode: str,
    topic: str,
    question_text: str,
    answer_text: str,
    role_title: str,
) -> Dict[str, Any]:
    cleaned = answer_text.strip()
    lowered = cleaned.lower()
    words = re.findall(r"\b\w+\b", cleaned)
    wc = len(words)

    # Relevance: overlap with topic/question terms
    q_terms = {w for w in re.findall(r"\b[a-zA-Z]{4,}\b", f"{topic} {question_text}".lower()) if w not in {"what", "when", "where", "which", "would", "could", "explain", "describe", "about", "with", "your"}}
    matched_terms = [t for t in q_terms if t in lowered]
    relevance = min(10.0, round(4.5 + (len(matched_terms) / max(1, len(q_terms))) * 5.5, 1))
    if wc < 10:
        relevance = min(relevance, 4.0)

    # Completeness: concrete examples, metrics, edge cases, or STAR structure
    structure_markers = ["because", "therefore", "trade-off", "result", "metric", "improved", "tested", "situation", "action", "example", "for instance", "latency", "error"]
    hits = sum(1 for m in structure_markers if m in lowered)
    completeness = min(10.0, round(3.0 + min(wc, 90) / 22.0 + hits * 0.8, 1))

    # Clarity & Communication: sentence count, length balance
    sentences = [s for s in re.split(r"[.!?]+", cleaned) if s.strip()]
    clarity = min(10.0, round(4.0 + min(len(sentences), 5) * 1.0 + (1.0 if wc >= 25 else 0.0), 1))
    communication = min(10.0, round((clarity + completeness) / 2.0 + (0.5 if hits >= 2 else 0.0), 1))

    # Technical correctness (weighted especially for technical/managerial)
    tech_markers = ["api", "database", "index", "test", "cache", "async", "oauth", "schema", "complexity", "scale", "retry", "security", "validation", "queue", "monitor"]
    tech_hits = sum(1 for m in tech_markers if m in lowered)
    if mode in ("technical", "managerial", "system_design", "grill_me"):
        technical_correctness = min(10.0, round(3.5 + tech_hits * 1.3 + (1.5 if wc >= 30 else 0.0), 1))
    else:
        technical_correctness = min(10.0, round(6.0 + tech_hits * 0.8 + (1.0 if wc >= 25 else 0.0), 1))

    scores = {
        "relevance": relevance,
        "completeness": completeness,
        "clarity": clarity,
        "communication": communication,
        "technical_correctness": technical_correctness,
    }
    overall = round(sum(scores.values()) / len(scores), 1)

    strengths = []
    gaps = []
    if relevance >= 7.0:
        strengths.append("Directly addressed the prompt and role context.")
    else:
        gaps.append("Anchor your response more explicitly to the question's core topic.")
    if hits >= 2:
        strengths.append("Used concrete reasoning or outcome-oriented framing.")
    else:
        gaps.append("Add a concrete example, measurable outcome, or explicit trade-off (STAR / problem-action-result).")
    if mode == "technical" and tech_hits < 2:
        gaps.append(f"Include specific implementation details (e.g., validation, testing, failure handling, or complexity) for {topic}.")

    feedback = " ".join(strengths + gaps)
    sample_improved = (
        f"In a recent {role_title} project involving {topic}, I started by clarifying constraints and failure modes. "
        f"Specifically, I implemented input validation, isolated the core logic with automated tests, and measured the impact "
        f"(reducing errors and improving reliability). The key trade-off was balancing initial implementation speed against maintainability, "
        f"which we verified through monitoring and code review."
    )
    suggestions = [
        f"Practice structuring answers with Context -> Action -> Trade-off -> Measurable Outcome for {topic}.",
        "Review targeted videos and complete a practical exercise in the Skill Hub if concepts felt high-level.",
    ]

    needs_follow_up = overall < 7.2 or wc < 28
    return {
        "scores": scores,
        "overall": overall,
        "feedback": feedback,
        "sample_improved_answer": sample_improved,
        "practice_suggestions": suggestions,
        "needs_follow_up": needs_follow_up,
    }


async def submit_interview_response(
    db: Session,
    user_id: int,
    session_id: int,
    answer_text: str,
    input_mode: str = "text",
    speech_metrics: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    session = (
        db.query(InterviewSession)
        .filter(InterviewSession.id == session_id, InterviewSession.user_id == user_id)
        .first()
    )
    if not session:
        raise ValueError("Interview session not found")
    if session.status == "completed":
        raise ValueError("Interview session is already completed")

    current_turn = (
        db.query(InterviewTurn)
        .filter(InterviewTurn.session_id == session.id, InterviewTurn.answer_text == "")
        .order_by(InterviewTurn.turn_number.desc())
        .first()
    )
    if not current_turn:
        raise ValueError("No pending interview question found")

    obs_metrics = _compute_observable_speech_metrics(answer_text, input_mode, speech_metrics)
    eval_res = _evaluate_interview_answer(
        mode=session.mode,
        topic=current_turn.topic,
        question_text=current_turn.question_text,
        answer_text=answer_text,
        role_title=session.role_title,
    )

    # Optional backend AI refinement of feedback while keeping transparent rubric keys
    ai_eval = await call_llm_json(
        system_prompt=(
            "Evaluate this candidate interview answer strictly on content: relevance, completeness, clarity, "
            "communication, technical_correctness (0-10 floats). Never mention personality, confidence, or facial expressions. "
            "Return JSON: {scores, feedback, sample_improved_answer, follow_up_question}."
        ),
        user_prompt=f"Mode: {session.mode}\nQuestion: {current_turn.question_text}\nAnswer: {answer_text}",
    )
    if ai_eval and isinstance(ai_eval.get("scores"), dict):
        required_keys = {"relevance", "completeness", "clarity", "communication", "technical_correctness"}
        if required_keys.issubset(ai_eval["scores"].keys()):
            try:
                bounded = {k: round(min(10.0, max(0.0, float(ai_eval["scores"][k]))), 1) for k in required_keys}
                eval_res["scores"] = bounded
                eval_res["overall"] = round(sum(bounded.values()) / len(bounded), 1)
                if isinstance(ai_eval.get("feedback"), str) and ai_eval["feedback"].strip():
                    eval_res["feedback"] = ai_eval["feedback"].strip()
                if isinstance(ai_eval.get("sample_improved_answer"), str) and ai_eval["sample_improved_answer"].strip():
                    eval_res["sample_improved_answer"] = ai_eval["sample_improved_answer"].strip()
            except (TypeError, ValueError):
                pass

    current_turn.answer_text = answer_text.strip()
    current_turn.input_mode = input_mode
    current_turn.speech_metrics_json = obs_metrics
    current_turn.scores_json = eval_res["scores"]
    current_turn.overall_turn_score = eval_res["overall"]
    current_turn.feedback_text = eval_res["feedback"]
    current_turn.sample_improved_answer = eval_res["sample_improved_answer"]
    current_turn.practice_suggestions_json = eval_res["practice_suggestions"]
    current_turn.answered_at = datetime.now(timezone.utc)

    answered_turns = [t for t in session.turns if t.answered_at is not None or t.id == current_turn.id]
    main_questions_asked = sum(1 for t in session.turns if not t.is_follow_up)
    next_turn_num = len(session.turns) + 1

    # Decide: adaptive follow-up (at most 1 follow-up per main question) vs next main question vs finish
    if (
        not current_turn.is_follow_up
        and eval_res["needs_follow_up"]
        and main_questions_asked <= session.max_questions
    ):
        follow_up_q = (
            f"Follow-up on {current_turn.topic}: Could you give a concrete example, edge case, or measurable outcome "
            f"that illustrates your approach?"
        )
        if ai_eval and isinstance(ai_eval.get("follow_up_question"), str) and len(ai_eval["follow_up_question"].strip()) > 12:
            follow_up_q = ai_eval["follow_up_question"].strip()

        db.add(
            InterviewTurn(
                session_id=session.id,
                turn_number=next_turn_num,
                is_follow_up=True,
                parent_turn_id=current_turn.id,
                topic=current_turn.topic,
                question_text=follow_up_q,
            )
        )
    elif main_questions_asked < session.max_questions:
        jd = db.query(JDAnalysis).filter(JDAnalysis.id == session.jd_analysis_id).first()
        profile = db.query(StudentProfile).filter(StudentProfile.user_id == user_id).first()
        plan = _generate_question_plan(
            mode=session.mode,
            role_title=session.role_title,
            company_name=session.company_name,
            skills=(jd.required_skills_json if jd else ["Python"]),
            resume_text=(profile.resume_text if profile else ""),
            max_questions=session.max_questions,
        )
        next_item = plan[min(main_questions_asked, len(plan) - 1)]
        session.current_question_index = main_questions_asked + 1
        db.add(
            InterviewTurn(
                session_id=session.id,
                turn_number=next_turn_num,
                is_follow_up=False,
                topic=next_item["topic"],
                question_text=next_item["question"],
            )
        )
    else:
        _finalize_session_metrics(session, answered_turns)

    db.commit()
    db.refresh(session)
    return serialize_interview_session(db, session)


def _finalize_session_metrics(session: InterviewSession, turns: List[InterviewTurn]) -> None:
    scored = [t for t in turns if t.scores_json]
    if scored:
        keys = ["relevance", "completeness", "clarity", "communication", "technical_correctness"]
        breakdown = {
            k: round(sum(float(t.scores_json.get(k, 0.0)) for t in scored) / len(scored), 1)
            for k in keys
        }
        overall = round(sum(t.overall_turn_score for t in scored) / len(scored), 1)
        weak_areas = list(dict.fromkeys([t.topic for t in scored if t.overall_turn_score < 7.0]))
    else:
        breakdown = {}
        overall = 0.0
        weak_areas = []

    session.overall_score = overall
    session.rubric_breakdown_json = breakdown
    session.weak_areas_json = weak_areas
    session.recommendations_json = [
        f"Drill structured answers and real project examples on: {', '.join(weak_areas)}"
        if weak_areas
        else "Maintain strong STAR/technical clarity and try Hard difficulty mock tests next."
    ]
    session.status = "completed"
    session.completed_at = datetime.now(timezone.utc)


def complete_interview_session(db: Session, user_id: int, session_id: int) -> Dict[str, Any]:
    session = (
        db.query(InterviewSession)
        .filter(InterviewSession.id == session_id, InterviewSession.user_id == user_id)
        .first()
    )
    if not session:
        raise ValueError("Interview session not found")
    _finalize_session_metrics(session, [t for t in session.turns if t.answer_text])
    db.commit()
    db.refresh(session)
    return serialize_interview_session(db, session)


def serialize_interview_session(db: Session, session: InterviewSession) -> Dict[str, Any]:
    turns = (
        db.query(InterviewTurn)
        .filter(InterviewTurn.session_id == session.id)
        .order_by(InterviewTurn.turn_number.asc())
        .all()
    )
    pending_turn = next((t for t in turns if not t.answer_text), None)
    return {
        "id": session.id,
        "jd_analysis_id": session.jd_analysis_id,
        "job_application_id": session.job_application_id,
        "mode": session.mode,
        "company_name": session.company_name,
        "role_title": session.role_title,
        "status": session.status,
        "current_question_index": session.current_question_index,
        "max_questions": session.max_questions,
        "overall_score": session.overall_score,
        "rubric_breakdown": session.rubric_breakdown_json or {},
        "weak_areas": session.weak_areas_json or [],
        "recommendations": session.recommendations_json or [],
        "measurement_disclaimer": MEASUREMENT_DISCLAIMER,
        "started_at": session.started_at.isoformat() if session.started_at else None,
        "completed_at": session.completed_at.isoformat() if session.completed_at else None,
        "current_question": (
            {
                "turn_number": pending_turn.turn_number,
                "is_follow_up": pending_turn.is_follow_up,
                "topic": pending_turn.topic,
                "question_text": pending_turn.question_text,
            }
            if pending_turn
            else None
        ),
        "turns": [
            {
                "id": t.id,
                "turn_number": t.turn_number,
                "is_follow_up": t.is_follow_up,
                "topic": t.topic,
                "question_text": t.question_text,
                "answer_text": t.answer_text,
                "input_mode": t.input_mode,
                "speech_metrics": t.speech_metrics_json or {},
                "scores": t.scores_json or {},
                "overall_turn_score": t.overall_turn_score,
                "feedback_text": t.feedback_text,
                "sample_improved_answer": t.sample_improved_answer,
                "practice_suggestions": t.practice_suggestions_json or [],
                "answered_at": t.answered_at.isoformat() if t.answered_at else None,
            }
            for t in turns
        ],
    }


LOOP_ROUNDS = [
    {"round": 1, "mode": "hr", "label": "Round 1: HR Screening"},
    {"round": 2, "mode": "technical", "label": "Round 2: Technical Deep-Dive"},
    {"round": 3, "mode": "system_design", "label": "Round 3: System Design & Architecture"},
]


async def start_interview_loop(
    db: Session,
    user_id: int,
    role_title: str,
    company_name: str = "",
    job_description: str = "",
) -> Dict[str, Any]:
    r1 = await start_interview_session(
        db=db,
        user_id=user_id,
        mode=LOOP_ROUNDS[0]["mode"],
        company_name=company_name,
        role_title=role_title,
        job_description=job_description,
        max_questions=2,
    )
    loop = InterviewLoop(
        user_id=user_id,
        company_name=company_name,
        role_title=role_title,
        job_description=job_description,
        round_session_ids_json=[r1["id"]],
        current_round=1,
        status="active",
        verdict="In Progress",
    )
    db.add(loop)
    db.commit()
    db.refresh(loop)
    return serialize_interview_loop(db, loop)


async def advance_interview_loop(db: Session, user_id: int, loop_id: int) -> Dict[str, Any]:
    loop = db.query(InterviewLoop).filter(InterviewLoop.id == loop_id, InterviewLoop.user_id == user_id).first()
    if not loop:
        raise ValueError("Interview loop not found")

    session_ids = list(loop.round_session_ids_json or [])
    if session_ids:
        last_session = db.query(InterviewSession).filter(InterviewSession.id == session_ids[-1]).first()
        if last_session and last_session.status != "completed":
            complete_interview_session(db, user_id, last_session.id)

    if len(session_ids) < 3:
        next_idx = len(session_ids)
        next_round_cfg = LOOP_ROUNDS[next_idx]
        next_sess = await start_interview_session(
            db=db,
            user_id=user_id,
            mode=next_round_cfg["mode"],
            company_name=loop.company_name,
            role_title=loop.role_title,
            job_description=loop.job_description,
            max_questions=2,
        )
        session_ids.append(next_sess["id"])
        loop.round_session_ids_json = session_ids
        loop.current_round = next_idx + 1
    else:
        _finalize_loop(db, loop)

    db.commit()
    db.refresh(loop)
    return serialize_interview_loop(db, loop)


def _finalize_loop(db: Session, loop: InterviewLoop) -> None:
    session_ids = list(loop.round_session_ids_json or [])
    sessions = [db.query(InterviewSession).filter(InterviewSession.id == sid).first() for sid in session_ids]
    scores = [s.overall_score for s in sessions if s and s.status == "completed"]
    combined = round(sum(scores) / len(scores), 1) if scores else 0.0
    if combined >= 7.8:
        verdict = "Hire"
    elif combined >= 6.4:
        verdict = "Lean Hire"
    else:
        verdict = "Prep More"

    loop.combined_score = combined
    loop.verdict = verdict
    loop.status = "completed"
    loop.completed_at = datetime.now(timezone.utc)


def serialize_interview_loop(db: Session, loop: InterviewLoop) -> Dict[str, Any]:
    session_ids = list(loop.round_session_ids_json or [])
    rounds = []
    for idx, sid in enumerate(session_ids):
        sess = db.query(InterviewSession).filter(InterviewSession.id == sid).first()
        if sess:
            rounds.append(
                {
                    "round": idx + 1,
                    "label": LOOP_ROUNDS[idx]["label"],
                    "session": serialize_interview_session(db, sess),
                }
            )
    if len(rounds) == 3 and all(r["session"]["status"] == "completed" for r in rounds) and loop.status != "completed":
        _finalize_loop(db, loop)
        db.commit()
        db.refresh(loop)

    return {
        "id": loop.id,
        "company_name": loop.company_name,
        "role_title": loop.role_title,
        "current_round": loop.current_round,
        "status": loop.status,
        "combined_score": loop.combined_score,
        "verdict": loop.verdict,
        "rounds": rounds,
        "active_session": rounds[-1]["session"] if rounds else None,
    }
