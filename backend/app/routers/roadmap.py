from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import LearningRoadmap, User
from ..schemas import RoadmapGenerateRequest, RoadmapTaskUpdate
from ..services.notion_sync import run_background_notion_sync
from ..services.roadmap import (
    build_roadmap_ics_calendar,
    generate_personalized_roadmap,
    serialize_roadmap,
    update_roadmap_task,
)

router = APIRouter(prefix="/api/roadmap", tags=["roadmap"])


@router.post("/generate")
def create_roadmap(
    payload: RoadmapGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return generate_personalized_roadmap(
        db=db,
        user_id=current_user.id,
        target_role=payload.target_role,
        job_application_id=payload.job_application_id,
        weekly_hours=payload.weekly_hours,
        preferred_language=payload.preferred_language,
        weeks=payload.weeks,
    )


@router.get("")
def get_latest_roadmap(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    roadmaps = (
        db.query(LearningRoadmap)
        .filter(LearningRoadmap.user_id == current_user.id)
        .order_by(LearningRoadmap.created_at.desc())
        .all()
    )
    if not roadmaps:
        return {"roadmaps": [], "active": None}
    serialized = [serialize_roadmap(db, r) for r in roadmaps]
    return {"roadmaps": serialized, "active": serialized[0]}


@router.patch("/tasks/{task_id}")
def patch_roadmap_task(
    task_id: int,
    payload: RoadmapTaskUpdate,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        res = update_roadmap_task(
            db=db,
            user_id=current_user.id,
            task_id=task_id,
            status_value=payload.status,
            project_submission_url=payload.project_submission_url,
        )
        background_tasks.add_task(run_background_notion_sync, current_user.id, "auto")
        return res
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.get("/{roadmap_id}/calendar.ics")
def download_roadmap_ics(
    roadmap_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        ics = build_roadmap_ics_calendar(db, current_user.id, roadmap_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return Response(
        content=ics,
        media_type="text/calendar",
        headers={"Content-Disposition": f'attachment; filename="careermate-roadmap-{roadmap_id}.ics"'},
    )
