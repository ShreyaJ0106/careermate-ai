from typing import List, Optional
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import CuratedResource, ResourceProgress, SkillCatalog, StudentSkill, User
from ..schemas import (
    PracticalSubmission,
    ResourceProgressUpdate,
    SkillAnalyzeRequest,
    SkillAssessmentSubmission,
)
from ..services.notion_sync import run_background_notion_sync
from ..services.skill_hub import (
    analyze_student_skills,
    ensure_skill_catalog_seeded,
    generate_project_readme_and_talking_points,
    get_assessment_questions,
    get_skill_cheat_sheet,
    grade_skill_assessment,
    submit_practical_or_project,
    update_resource_progress,
    verify_github_repository,
)

router = APIRouter(prefix="/api/skills", tags=["skill-hub"])


class GitHubVerifyRequest(BaseModel):
    skill_id: int
    repo_url: str


class ProjectReadmeRequest(BaseModel):
    title: str
    tech_stack: List[str] = []
    summary: str = ""
    repo_url: str = ""


@router.post("/analyze")
def analyze_skills(
    payload: SkillAnalyzeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return analyze_student_skills(
        db=db,
        user_id=current_user.id,
        target_role=payload.target_role,
        job_application_id=payload.job_application_id,
        job_description=payload.job_description,
        explicit_student_skills=payload.student_skills,
        language=payload.language or "all",
    )


@router.get("/recommendations")
def list_recommendations(
    language: str = Query(default="all", pattern="^(all|en|hi)$"),
    skill_id: Optional[int] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ensure_skill_catalog_seeded(db)
    query = db.query(CuratedResource)
    if language in ("en", "hi"):
        query = query.filter(CuratedResource.language == language)
    if skill_id is not None:
        query = query.filter(CuratedResource.skill_id == skill_id)

    resources = query.order_by(CuratedResource.skill_id.asc(), CuratedResource.sequence_order.asc()).all()
    progress_map = {
        rp.resource_id: rp.status
        for rp in db.query(ResourceProgress).filter(ResourceProgress.user_id == current_user.id).all()
    }
    return [
        {
            "id": r.id,
            "educator_name": r.educator_name,
            "skill_id": r.skill_id,
            "skill_taught": r.skill_name,
            "title": r.title,
            "resource_type": r.resource_type,
            "youtube_url": r.youtube_url,
            "language": r.language,
            "difficulty": r.difficulty,
            "sequence_order": r.sequence_order,
            "progress_status": progress_map.get(r.id, "not_started"),
        }
        for r in resources
    ]


@router.get("/catalog")
def get_skill_catalog(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ensure_skill_catalog_seeded(db)
    skills = db.query(SkillCatalog).order_by(SkillCatalog.name.asc()).all()
    student_map = {
        ss.skill_id: ss
        for ss in db.query(StudentSkill).filter(StudentSkill.user_id == current_user.id).all()
    }
    return [
        {
            "id": s.id,
            "name": s.name,
            "category": s.category,
            "description": s.description,
            "status": student_map[s.id].status if s.id in student_map else "unassessed",
            "assessment_passed": student_map[s.id].assessment_passed if s.id in student_map else False,
            "practical_completed": student_map[s.id].practical_completed if s.id in student_map else False,
            "project_submitted": student_map[s.id].project_submitted if s.id in student_map else False,
        }
        for s in skills
    ]


@router.post("/resources/{resource_id}/progress")
def track_resource_progress(
    resource_id: int,
    payload: ResourceProgressUpdate,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        res = update_resource_progress(db, current_user.id, resource_id, payload.status)
        background_tasks.add_task(run_background_notion_sync, current_user.id, "auto")
        return res
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/practicals")
def submit_practical(
    payload: PracticalSubmission,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        res = submit_practical_or_project(
            db=db,
            user_id=current_user.id,
            skill_id=payload.skill_id,
            exercise_type=payload.exercise_type,
            title=payload.title,
            submission_text=payload.submission_text,
            project_url=payload.project_url,
        )
        background_tasks.add_task(run_background_notion_sync, current_user.id, "auto")
        return res
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/verify-github")
async def verify_github_repo(
    payload: GitHubVerifyRequest,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        res = await verify_github_repository(db, current_user.id, payload.skill_id, payload.repo_url)
        if res.get("verified"):
            background_tasks.add_task(run_background_notion_sync, current_user.id, "auto")
        return res
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"GitHub API error: {exc}")


@router.post("/project-readme")
def build_project_readme(
    payload: ProjectReadmeRequest,
    current_user: User = Depends(get_current_user),
):
    return generate_project_readme_and_talking_points(
        title=payload.title,
        tech_stack=payload.tech_stack,
        summary=payload.summary,
        repo_url=payload.repo_url,
    )


@router.get("/{skill_id}/assessment")
def fetch_skill_assessment(
    skill_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return get_assessment_questions(db, skill_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/{skill_id}/assessment")
def submit_skill_assessment(
    skill_id: int,
    payload: SkillAssessmentSubmission,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        res = grade_skill_assessment(db, current_user.id, skill_id, payload.answers)
        background_tasks.add_task(run_background_notion_sync, current_user.id, "auto")
        return res
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.get("/{skill_id}/cheat-sheet")
def fetch_cheat_sheet(
    skill_id: int,
    language: str = Query(default="en", pattern="^(en|hi)$"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return get_skill_cheat_sheet(db, skill_id, language=language)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.get("/{skill_id}/cheat-sheet.md")
def download_cheat_sheet_md(
    skill_id: int,
    language: str = Query(default="en", pattern="^(en|hi)$"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        sheet = get_skill_cheat_sheet(db, skill_id, language=language)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return Response(
        content=sheet["markdown"],
        media_type="text/markdown",
        headers={"Content-Disposition": f'attachment; filename="{sheet["skill_name"].lower().replace(" ", "-")}-cheat-sheet.md"'},
    )
