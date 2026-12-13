from typing import Literal, Optional
import httpx
from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..config import get_settings
from ..database import get_db
from ..deps import get_current_user
from ..models import JobOfferComparison, OutreachFollowUp, StudentProfile, User
from ..security import rate_limit
from ..services.dashboard_resume import (
    SAMPLE_TRY_JD,
    SAMPLE_TRY_RESUME,
    _build_diagnostic_and_verdict,
    advance_outreach_followup,
    analyze_jd_seniority_and_red_flags,
    create_offer_comparison,
    create_outreach_followup,
    evaluate_resume_ats_and_suitability,
    extract_resume_text_from_upload,
    generate_ats_resume_pdf_bytes,
    generate_cover_letter_and_outreach,
    generate_weekly_digest_pdf_bytes,
    get_learning_dashboard,
    get_or_update_readiness_profile,
    get_public_readiness_card,
    import_job_description_from_url,
    list_offer_comparisons,
    list_outreach_followups,
    list_resume_versions,
)
from ..services.notion_sync import run_background_notion_sync

router = APIRouter(prefix="/api/dashboard", tags=["dashboard-and-resume"])


class ResumeATSRequest(BaseModel):
    resume_text: Optional[str] = None
    job_application_id: Optional[int] = None
    role_title: Optional[str] = None
    job_description: Optional[str] = None
    save_to_profile: bool = False


class ResumePDFRequest(BaseModel):
    resume_text: Optional[str] = None


class CoverLetterRequest(BaseModel):
    resume_text: Optional[str] = None
    job_application_id: Optional[int] = None
    company_name: Optional[str] = None
    role_title: Optional[str] = None
    job_description: Optional[str] = None


class JobURLImportRequest(BaseModel):
    url: str


class ReadinessSettingsRequest(BaseModel):
    is_public: Optional[bool] = None
    slug: Optional[str] = None
    headline: Optional[str] = None
    bio: Optional[str] = None


class JDIntelRequest(BaseModel):
    role_title: str = ""
    job_description: str = ""


class OfferCreateRequest(BaseModel):
    company_name: str = Field(..., min_length=1)
    role_title: str = Field(..., min_length=1)
    base_salary: float = Field(..., ge=0)
    bonus: float = Field(default=0.0, ge=0)
    equity_annual: float = Field(default=0.0, ge=0)
    cost_of_living_index: float = Field(default=100.0, ge=40, le=300)
    skill_growth_score: int = Field(default=7, ge=1, le=10)
    remote_mode: Literal["remote", "hybrid", "onsite"] = "hybrid"


class OutreachCreateRequest(BaseModel):
    company_name: str = Field(..., min_length=1)
    role_title: str = Field(..., min_length=1)
    contact_name: str = ""
    channel: Literal["linkedin", "email"] = "linkedin"
    stage: Literal["day0", "day4", "day10"] = "day0"


class OutreachUpdateRequest(BaseModel):
    status: Literal["pending", "sent", "replied"]
    stage: Optional[Literal["day0", "day4", "day10", "replied"]] = None


@router.get("")
def fetch_learning_dashboard(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_learning_dashboard(db, current_user.id)


@router.post("/resume-upload")
async def upload_and_check_resume(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    job_application_id: Optional[int] = Form(default=None),
    role_title: Optional[str] = Form(default=None),
    job_description: Optional[str] = Form(default=None),
    save_to_profile: bool = Form(default=True),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    content = await file.read()
    if len(content) > 5 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Resume file must be 5 MB or smaller")
    try:
        extracted = extract_resume_text_from_upload(file.filename or "resume.txt", content)
        res = await evaluate_resume_ats_and_suitability(
            db=db,
            user_id=current_user.id,
            resume_text=extracted,
            job_application_id=job_application_id,
            role_title=role_title,
            job_description=job_description,
            save_to_profile=save_to_profile,
        )
        res = _build_diagnostic_and_verdict(res)
        if save_to_profile:
            background_tasks.add_task(run_background_notion_sync, current_user.id, "auto")
        res["uploaded_filename"] = file.filename
        return res
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/resume-ats")
async def check_resume_ats(
    payload: ResumeATSRequest,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        res = await evaluate_resume_ats_and_suitability(
            db=db,
            user_id=current_user.id,
            resume_text=payload.resume_text,
            job_application_id=payload.job_application_id,
            role_title=payload.role_title,
            job_description=payload.job_description,
            save_to_profile=payload.save_to_profile,
        )
        res = _build_diagnostic_and_verdict(res)
        if payload.save_to_profile:
            background_tasks.add_task(run_background_notion_sync, current_user.id, "auto")
        return res
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/try-config")
def get_try_config():
    settings = get_settings()
    return {
        "captcha_enabled": bool(settings.turnstile_secret_key or settings.require_captcha_on_try),
        "turnstile_site_key": settings.turnstile_site_key,
        "burst_limit_per_min": 5,
        "hourly_limit": 25,
    }


async def _verify_turnstile_token(token: Optional[str], client_ip: str) -> None:
    settings = get_settings()
    if not (settings.turnstile_secret_key or settings.require_captcha_on_try):
        return
    if not token or not token.strip():
        raise HTTPException(status_code=400, detail="CAPTCHA verification is required.")
    if not settings.turnstile_secret_key:
        raise HTTPException(status_code=403, detail="CAPTCHA verification failed (secret not configured).")

    async with httpx.AsyncClient(timeout=8.0) as client:
        resp = await client.post(
            "https://challenges.cloudflare.com/turnstile/v0/siteverify",
            data={
                "secret": settings.turnstile_secret_key,
                "response": token.strip(),
                "remoteip": client_ip,
            },
        )
        data = resp.json()
        if not data.get("success"):
            raise HTTPException(status_code=403, detail="CAPTCHA verification failed. Please retry.")


@router.post(
    "/try-analyze",
    dependencies=[
        Depends(rate_limit("public_try", max_requests=5, window_seconds=60)),
        Depends(rate_limit("public_try_hourly", max_requests=25, window_seconds=3600)),
    ],
)
async def public_try_analyze(
    request: Request,
    file: Optional[UploadFile] = File(default=None),
    resume_text: Optional[str] = Form(default=None),
    job_description: Optional[str] = Form(default=None),
    use_sample: bool = Form(default=False),
    captcha_token: Optional[str] = Form(default=None),
    website: str = Form(default=""),
    db: Session = Depends(get_db),
):
    """Public /try analyzer protected by dual rate limits, honeypot, payload caps, and Turnstile CAPTCHA."""
    if website.strip():
        raise HTTPException(status_code=400, detail="Invalid submission.")

    client_ip = request.client.host if request.client else "unknown"
    await _verify_turnstile_token(captcha_token, client_ip)

    if resume_text and len(resume_text) > 25000:
        raise HTTPException(status_code=400, detail="Resume text exceeds 25,000 character limit.")
    if job_description and len(job_description) > 15000:
        raise HTTPException(status_code=400, detail="Job description exceeds 15,000 character limit.")

    if use_sample:
        eff_resume = SAMPLE_TRY_RESUME
        eff_jd = SAMPLE_TRY_JD
    else:
        if file is not None and file.filename:
            content = await file.read()
            if len(content) > 5 * 1024 * 1024:
                raise HTTPException(status_code=400, detail="Resume file must be 5 MB or smaller")
            try:
                eff_resume = extract_resume_text_from_upload(file.filename, content)
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc))
        else:
            eff_resume = (resume_text or "").strip()
        eff_jd = (job_description or "").strip()

    if not eff_resume:
        raise HTTPException(status_code=400, detail="Please upload a resume file or paste resume text.")
    if not eff_jd:
        raise HTTPException(status_code=400, detail="Please paste a job description to analyze.")

    first_line = eff_jd.splitlines()[0].strip()[:80] if eff_jd else "Target Role"
    res = await evaluate_resume_ats_and_suitability(
        db=db,
        user_id=0,
        resume_text=eff_resume,
        job_application_id=None,
        role_title=first_line,
        job_description=eff_jd,
        save_to_profile=False,
    )
    out = _build_diagnostic_and_verdict(res)
    out["sample_jd"] = eff_jd
    return out


@router.get("/resume-versions")
def get_resume_versions(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return {"versions": list_resume_versions(db, current_user.id)}


@router.post("/resume-pdf")
def export_resume_pdf(
    payload: ResumePDFRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    text = (payload.resume_text or "").strip()
    if not text:
        profile = db.query(StudentProfile).filter(StudentProfile.user_id == current_user.id).first()
        text = (profile.resume_text or "").strip() if profile else ""
    try:
        pdf_bytes = generate_ats_resume_pdf_bytes(text, full_name=current_user.full_name)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="CareerMate-ATS-Resume.pdf"'},
    )


@router.post("/cover-letter")
async def create_cover_letter(
    payload: CoverLetterRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return await generate_cover_letter_and_outreach(
            db=db,
            user_id=current_user.id,
            resume_text=payload.resume_text,
            job_application_id=payload.job_application_id,
            company_name=payload.company_name,
            role_title=payload.role_title,
            job_description=payload.job_description,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/import-job-url")
async def import_jd_url(
    payload: JobURLImportRequest,
    current_user: User = Depends(get_current_user),
):
    try:
        return await import_job_description_from_url(payload.url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Failed to fetch job URL: {exc}")


@router.get("/readiness-card/settings")
def fetch_readiness_settings(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_or_update_readiness_profile(db, current_user.id)


@router.put("/readiness-card/settings")
def update_readiness_settings(
    payload: ReadinessSettingsRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return get_or_update_readiness_profile(
            db=db,
            user_id=current_user.id,
            is_public=payload.is_public,
            slug=payload.slug,
            headline=payload.headline,
            bio=payload.bio,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/public-readiness/{slug}")
def read_public_readiness(slug: str, db: Session = Depends(get_db)):
    try:
        return get_public_readiness_card(db, slug)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/jd-intel")
def check_jd_intel(
    payload: JDIntelRequest,
    current_user: User = Depends(get_current_user),
):
    return analyze_jd_seniority_and_red_flags(payload.job_description, payload.role_title)


@router.get("/offers")
def get_offers(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return {"offers": list_offer_comparisons(db, current_user.id)}


@router.post("/offers")
def add_offer(
    payload: OfferCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return create_offer_comparison(
        db=db,
        user_id=current_user.id,
        company_name=payload.company_name,
        role_title=payload.role_title,
        base_salary=payload.base_salary,
        bonus=payload.bonus,
        equity_annual=payload.equity_annual,
        cost_of_living_index=payload.cost_of_living_index,
        skill_growth_score=payload.skill_growth_score,
        remote_mode=payload.remote_mode,
    )


@router.delete("/offers/{offer_id}")
def remove_offer(
    offer_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = (
        db.query(JobOfferComparison)
        .filter(JobOfferComparison.id == offer_id, JobOfferComparison.user_id == current_user.id)
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Offer not found")
    db.delete(row)
    db.commit()
    return {"deleted": True}


@router.get("/weekly-digest.pdf")
def download_weekly_digest_pdf(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    pdf_bytes = generate_weekly_digest_pdf_bytes(db, current_user.id)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="CareerMate-Weekly-Digest.pdf"'},
    )


@router.get("/outreach")
def get_outreach_list(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return {"items": list_outreach_followups(db, current_user.id)}


@router.post("/outreach")
def add_outreach_item(
    payload: OutreachCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return create_outreach_followup(
        db=db,
        user_id=current_user.id,
        company_name=payload.company_name,
        role_title=payload.role_title,
        contact_name=payload.contact_name,
        channel=payload.channel,
        stage=payload.stage,
    )


@router.patch("/outreach/{outreach_id}")
def patch_outreach_item(
    outreach_id: int,
    payload: OutreachUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return advance_outreach_followup(db, current_user.id, outreach_id, payload.status, payload.stage)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.delete("/outreach/{outreach_id}")
def delete_outreach_item(
    outreach_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = (
        db.query(OutreachFollowUp)
        .filter(OutreachFollowUp.id == outreach_id, OutreachFollowUp.user_id == current_user.id)
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Outreach entry not found")
    db.delete(row)
    db.commit()
    return {"deleted": True}
