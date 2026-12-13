from typing import Dict, Literal
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import InterviewLoop, InterviewSession, MockTest, MockTestQuestion, User
from ..schemas import (
    InterviewRespondRequest,
    InterviewStartRequest,
    JDAnalyzeRequest,
    MockTestCreateRequest,
    MockTestSubmitRequest,
)
from ..services.interview import (
    advance_interview_loop,
    complete_interview_session,
    serialize_interview_loop,
    serialize_interview_session,
    start_interview_loop,
    start_interview_session,
    submit_interview_response,
)
from ..services.mock_tests import (
    analyze_job_description,
    generate_mock_test,
    grade_mock_test,
    run_coding_solution,
    serialize_mock_test,
)
from ..services.notion_sync import run_background_notion_sync
from ..services.prep_dashboard import (
    ask_study_copilot,
    generate_job_preparation_plan,
    get_daily_micro_drill,
    get_performance_dashboard,
    list_flashcards_with_due,
    review_flashcard,
    submit_daily_micro_drill,
    sync_flashcards_from_mistakes,
    update_roadmap_from_prep_activity,
)

router = APIRouter(prefix="/api/prep", tags=["mock-tests-and-interviews"])


class CodingRunRequest(BaseModel):
    question_id: int
    code: str


class MicroDrillSubmitRequest(BaseModel):
    answers: Dict[str, str]


class FlashcardReviewRequest(BaseModel):
    rating: Literal["again", "good", "easy"]


class InterviewLoopStartRequest(BaseModel):
    company_name: str = ""
    role_title: str = "Backend Engineer"
    job_description: str = ""


class CopilotAskRequest(BaseModel):
    question: str = "What should I practice in the next 45 minutes?"


@router.post("/jd/analyze")
def analyze_jd(
    payload: JDAnalyzeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        jd = analyze_job_description(
            db=db,
            user_id=current_user.id,
            job_application_id=payload.job_application_id,
            company_name=payload.company_name or "",
            role_title=payload.role_title or "",
            job_description=payload.job_description,
        )
        return {
            "id": jd.id,
            "job_application_id": jd.job_application_id,
            "company_name": jd.company_name,
            "role_title": jd.role_title,
            "required_skills": jd.required_skills_json or [],
            "aptitude_areas": jd.aptitude_areas_json or [],
            "responsibilities": jd.responsibilities_json or [],
            "interview_topics": jd.interview_topics_json or [],
            "created_at": jd.created_at.isoformat() if jd.created_at else None,
        }
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/mock-tests")
async def create_mock_test(
    payload: MockTestCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        test = await generate_mock_test(
            db=db,
            user_id=current_user.id,
            jd_analysis_id=payload.jd_analysis_id,
            job_application_id=payload.job_application_id,
            role_title=payload.role_title,
            job_description=payload.job_description,
            difficulty=payload.difficulty,
            is_timed=payload.is_timed,
            duration_minutes=payload.duration_minutes,
            question_count=payload.question_count,
            question_types=payload.question_types,
        )
        return serialize_mock_test(test, include_answers=False)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.get("/mock-tests")
def list_mock_tests(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    tests = (
        db.query(MockTest)
        .filter(MockTest.user_id == current_user.id)
        .order_by(MockTest.started_at.desc())
        .all()
    )
    return [serialize_mock_test(t, include_answers=(t.status == "submitted")) for t in tests]


@router.get("/mock-tests/{test_id}")
def get_mock_test(
    test_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    test = db.query(MockTest).filter(MockTest.id == test_id, MockTest.user_id == current_user.id).first()
    if not test:
        raise HTTPException(status_code=404, detail="Mock test not found")
    return serialize_mock_test(test, include_answers=(test.status == "submitted"))


@router.post("/mock-tests/{test_id}/submit")
def submit_mock_test(
    test_id: int,
    payload: MockTestSubmitRequest,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        res = grade_mock_test(db, current_user.id, test_id, payload.answers)
        weak_topics = [
            topic for topic, info in res.get("topic_scores", {}).items() if info.get("percentage", 0) < 70
        ]
        update_roadmap_from_prep_activity(
            db, current_user.id, "mock_test", res.get("job_application_id"), weak_topics
        )
        background_tasks.add_task(run_background_notion_sync, current_user.id, "auto")
        return res
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/interviews")
async def create_interview(
    payload: InterviewStartRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return await start_interview_session(
            db=db,
            user_id=current_user.id,
            mode=payload.mode,
            jd_analysis_id=payload.jd_analysis_id,
            job_application_id=payload.job_application_id,
            company_name=payload.company_name or "",
            role_title=payload.role_title,
            job_description=payload.job_description,
            max_questions=payload.max_questions,
            language=payload.language,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.get("/interviews")
def list_interviews(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    sessions = (
        db.query(InterviewSession)
        .filter(InterviewSession.user_id == current_user.id)
        .order_by(InterviewSession.started_at.desc())
        .all()
    )
    return [serialize_interview_session(db, s) for s in sessions]


@router.get("/interviews/{session_id}")
def get_interview(
    session_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    session = (
        db.query(InterviewSession)
        .filter(InterviewSession.id == session_id, InterviewSession.user_id == current_user.id)
        .first()
    )
    if not session:
        raise HTTPException(status_code=404, detail="Interview session not found")
    return serialize_interview_session(db, session)


@router.post("/interviews/{session_id}/respond")
async def respond_interview(
    session_id: int,
    payload: InterviewRespondRequest,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        res = await submit_interview_response(
            db=db,
            user_id=current_user.id,
            session_id=session_id,
            answer_text=payload.answer_text,
            input_mode=payload.input_mode,
            speech_metrics=payload.speech_metrics.model_dump() if payload.speech_metrics else None,
        )
        if res.get("status") == "completed":
            update_roadmap_from_prep_activity(
                db, current_user.id, "interview", res.get("job_application_id"), res.get("weak_areas", [])
            )
            background_tasks.add_task(run_background_notion_sync, current_user.id, "auto")
        return res
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/interviews/{session_id}/complete")
def finish_interview(
    session_id: int,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        res = complete_interview_session(db, current_user.id, session_id)
        update_roadmap_from_prep_activity(
            db, current_user.id, "interview", res.get("job_application_id"), res.get("weak_areas", [])
        )
        background_tasks.add_task(run_background_notion_sync, current_user.id, "auto")
        return res
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.get("/dashboard")
def prep_dashboard(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_performance_dashboard(db, current_user.id)


@router.post("/plan/{job_application_id}")
def create_job_prep_plan(
    job_application_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return generate_job_preparation_plan(db, current_user.id, job_application_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/coding/run")
def run_coding_tests(
    payload: CodingRunRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = (
        db.query(MockTestQuestion)
        .join(MockTest, MockTestQuestion.mock_test_id == MockTest.id)
        .filter(MockTestQuestion.id == payload.question_id, MockTest.user_id == current_user.id)
        .first()
    )
    if not q:
        raise HTTPException(status_code=404, detail="Mock test coding question not found")
    try:
        return run_coding_solution(payload.code, q.rubric_json or {})
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/micro-drills")
def fetch_micro_drill(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_daily_micro_drill(db, current_user.id)


@router.post("/micro-drills/submit")
def submit_micro_drill(
    payload: MicroDrillSubmitRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return submit_daily_micro_drill(db, current_user.id, payload.answers)


@router.get("/flashcards")
def get_flashcards(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return list_flashcards_with_due(db, current_user.id)


@router.post("/flashcards/sync-mistakes")
def sync_mistake_flashcards(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    created = sync_flashcards_from_mistakes(db, current_user.id)
    data = list_flashcards_with_due(db, current_user.id)
    data["newly_added"] = created
    return data


@router.post("/flashcards/{card_id}/review")
def rate_flashcard(
    card_id: int,
    payload: FlashcardReviewRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return review_flashcard(db, current_user.id, card_id, payload.rating)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/interview-loops")
async def create_interview_loop(
    payload: InterviewLoopStartRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return await start_interview_loop(
        db=db,
        user_id=current_user.id,
        role_title=payload.role_title,
        company_name=payload.company_name,
        job_description=payload.job_description,
    )


@router.get("/interview-loops")
def list_interview_loops(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    loops = (
        db.query(InterviewLoop)
        .filter(InterviewLoop.user_id == current_user.id)
        .order_by(InterviewLoop.created_at.desc())
        .all()
    )
    return [serialize_interview_loop(db, lp) for lp in loops]


@router.get("/interview-loops/{loop_id}")
def get_interview_loop(
    loop_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    loop = db.query(InterviewLoop).filter(InterviewLoop.id == loop_id, InterviewLoop.user_id == current_user.id).first()
    if not loop:
        raise HTTPException(status_code=404, detail="Interview loop not found")
    return serialize_interview_loop(db, loop)


@router.post("/interview-loops/{loop_id}/advance")
async def next_interview_loop_round(
    loop_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return await advance_interview_loop(db, current_user.id, loop_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/copilot")
async def query_study_copilot(
    payload: CopilotAskRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return await ask_study_copilot(db, current_user.id, payload.question)
