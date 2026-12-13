from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import StudentProfile, User
from ..schemas import ProfileOut, ProfileUpdate

router = APIRouter(prefix="/api/profile", tags=["profile"])


def _to_profile_out(profile: StudentProfile) -> ProfileOut:
    return ProfileOut(
        id=profile.id,
        user_id=profile.user_id,
        target_role=profile.target_role or "Full Stack Developer",
        target_roles=profile.target_roles_json or [profile.target_role or "Full Stack Developer"],
        current_skills=profile.current_skills_json or [],
        resume_text=profile.resume_text or "",
        experience_level=profile.experience_level or "student",
        preferred_language=profile.preferred_language or "en",
        weekly_hours=profile.weekly_hours or 10,
        updated_at=profile.updated_at,
    )


@router.get("", response_model=ProfileOut)
def get_profile(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    profile = db.query(StudentProfile).filter(StudentProfile.user_id == current_user.id).first()
    if not profile:
        profile = StudentProfile(user_id=current_user.id)
        db.add(profile)
        db.commit()
        db.refresh(profile)
    return _to_profile_out(profile)


@router.put("", response_model=ProfileOut)
def update_profile(
    payload: ProfileUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile = db.query(StudentProfile).filter(StudentProfile.user_id == current_user.id).first()
    if not profile:
        profile = StudentProfile(user_id=current_user.id)
        db.add(profile)

    if payload.target_role is not None:
        profile.target_role = payload.target_role.strip()
        roles = list(profile.target_roles_json or [])
        if profile.target_role and profile.target_role not in roles:
            roles.insert(0, profile.target_role)
            profile.target_roles_json = roles
    if payload.target_roles is not None:
        profile.target_roles_json = [r.strip() for r in payload.target_roles if r.strip()]
        if profile.target_roles_json and payload.target_role is None:
            profile.target_role = profile.target_roles_json[0]
    if payload.current_skills is not None:
        profile.current_skills_json = [s.strip() for s in payload.current_skills if s.strip()]
    if payload.resume_text is not None:
        profile.resume_text = payload.resume_text
    if payload.experience_level is not None:
        profile.experience_level = payload.experience_level
    if payload.preferred_language is not None:
        profile.preferred_language = payload.preferred_language
    if payload.weekly_hours is not None:
        profile.weekly_hours = payload.weekly_hours

    db.commit()
    db.refresh(profile)
    return _to_profile_out(profile)
