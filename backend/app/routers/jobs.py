from datetime import datetime, timezone
from typing import List
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import JobApplication, StudentProfile, User
from ..schemas import JobApplicationCreate, JobApplicationOut, JobApplicationUpdate
from ..services.notion_sync import run_background_notion_sync
from ..services.skill_hub import extract_skills_from_text

router = APIRouter(prefix="/api/jobs", tags=["jobs"])


def _compute_match_score(student_skills: List[str], required_skills: List[str]) -> float:
    if not required_skills:
        return 75.0
    student_norm = {s.strip().lower() for s in student_skills}
    req_norm = {s.strip().lower() for s in required_skills if s.strip()}
    if not req_norm:
        return 75.0
    overlap = len(student_norm & req_norm)
    return round((overlap / len(req_norm)) * 100.0, 1)


def _to_job_out(job: JobApplication) -> JobApplicationOut:
    return JobApplicationOut(
        id=job.id,
        company_name=job.company_name,
        role_title=job.role_title,
        job_description=job.job_description or "",
        required_skills=job.required_skills_json or [],
        status=job.status,
        match_score=job.match_score,
        notes=job.notes or "",
        created_at=job.created_at,
        updated_at=job.updated_at,
    )


@router.get("", response_model=List[JobApplicationOut])
def list_jobs(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    jobs = (
        db.query(JobApplication)
        .filter(JobApplication.user_id == current_user.id)
        .order_by(JobApplication.updated_at.desc())
        .all()
    )
    return [_to_job_out(j) for j in jobs]


@router.post("", response_model=JobApplicationOut, status_code=status.HTTP_201_CREATED)
def create_job(
    payload: JobApplicationCreate,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile = db.query(StudentProfile).filter(StudentProfile.user_id == current_user.id).first()
    student_skills = list(profile.current_skills_json or []) if profile else []

    req_skills = [s.strip() for s in payload.required_skills if s.strip()]
    if not req_skills and payload.job_description:
        req_skills = extract_skills_from_text(f"{payload.role_title}\n{payload.job_description}")

    job = JobApplication(
        user_id=current_user.id,
        company_name=payload.company_name.strip(),
        role_title=payload.role_title.strip(),
        job_description=payload.job_description,
        required_skills_json=req_skills,
        status=payload.status,
        match_score=_compute_match_score(student_skills, req_skills),
        applied_at=datetime.now(timezone.utc) if payload.status == "applied" else None,
        notes=payload.notes,
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    background_tasks.add_task(run_background_notion_sync, current_user.id, "auto")
    return _to_job_out(job)


@router.patch("/{job_id}", response_model=JobApplicationOut)
def update_job(
    job_id: int,
    payload: JobApplicationUpdate,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    job = (
        db.query(JobApplication)
        .filter(JobApplication.id == job_id, JobApplication.user_id == current_user.id)
        .first()
    )
    if not job:
        raise HTTPException(status_code=404, detail="Job application not found")

    if payload.company_name is not None:
        job.company_name = payload.company_name.strip()
    if payload.role_title is not None:
        job.role_title = payload.role_title.strip()
    if payload.job_description is not None:
        job.job_description = payload.job_description
    if payload.required_skills is not None:
        job.required_skills_json = [s.strip() for s in payload.required_skills if s.strip()]
    elif payload.job_description is not None and not job.required_skills_json:
        job.required_skills_json = extract_skills_from_text(f"{job.role_title}\n{job.job_description}")
    if payload.status is not None:
        job.status = payload.status
        if payload.status == "applied" and job.applied_at is None:
            job.applied_at = datetime.now(timezone.utc)
    if payload.notes is not None:
        job.notes = payload.notes

    profile = db.query(StudentProfile).filter(StudentProfile.user_id == current_user.id).first()
    student_skills = list(profile.current_skills_json or []) if profile else []
    job.match_score = _compute_match_score(student_skills, job.required_skills_json or [])

    db.commit()
    db.refresh(job)
    background_tasks.add_task(run_background_notion_sync, current_user.id, "auto")
    return _to_job_out(job)


@router.delete("/{job_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_job(
    job_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    job = (
        db.query(JobApplication)
        .filter(JobApplication.id == job_id, JobApplication.user_id == current_user.id)
        .first()
    )
    if not job:
        raise HTTPException(status_code=404, detail="Job application not found")
    db.delete(job)
    db.commit()
