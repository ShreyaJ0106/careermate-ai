import html
import io
import ipaddress
import re
import socket
from datetime import date, timedelta
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

import httpx
from sqlalchemy.orm import Session

from ..models import (
    CuratedResource,
    InterviewSession,
    JobApplication,
    JobOfferComparison,
    LearningRoadmap,
    MockTest,
    NotionConnection,
    OutreachFollowUp,
    PracticalExerciseProgress,
    PublicReadinessProfile,
    ResourceProgress,
    ResumeVersion,
    SkillAssessment,
    StudentProfile,
    StudentSkill,
    User,
)
from .ai_client import call_llm_json
from .roadmap import serialize_roadmap
from .skill_hub import ROLE_SKILL_MAP, extract_skills_from_text


ACTION_VERBS = {
    "architected",
    "automated",
    "built",
    "collaborated",
    "created",
    "delivered",
    "deployed",
    "designed",
    "developed",
    "engineered",
    "implemented",
    "improved",
    "integrated",
    "launched",
    "led",
    "migrated",
    "optimized",
    "reduced",
    "refactored",
    "scaled",
    "tested",
}

DOMAIN_KEYWORDS = [
    "api",
    "rest",
    "graphql",
    "microservices",
    "unit testing",
    "pytest",
    "ci/cd",
    "docker",
    "kubernetes",
    "sql",
    "postgresql",
    "sqlite",
    "react",
    "typescript",
    "javascript",
    "python",
    "java",
    "fastapi",
    "django",
    "git",
    "agile",
    "oauth",
    "cloud",
    "aws",
    "data structures",
    "algorithms",
    "machine learning",
]


def get_learning_dashboard(db: Session, user_id: int) -> Dict[str, Any]:
    profile = db.query(StudentProfile).filter(StudentProfile.user_id == user_id).first()
    student_skills = db.query(StudentSkill).filter(StudentSkill.user_id == user_id).all()

    completed_resources = (
        db.query(ResourceProgress, CuratedResource)
        .join(CuratedResource, ResourceProgress.resource_id == CuratedResource.id)
        .filter(ResourceProgress.user_id == user_id, ResourceProgress.status == "completed")
        .order_by(ResourceProgress.watched_at.desc())
        .all()
    )
    assessments = (
        db.query(SkillAssessment)
        .filter(SkillAssessment.user_id == user_id)
        .order_by(SkillAssessment.completed_at.desc())
        .all()
    )
    practicals = (
        db.query(PracticalExerciseProgress)
        .filter(PracticalExerciseProgress.user_id == user_id)
        .order_by(PracticalExerciseProgress.completed_at.desc())
        .all()
    )
    latest_roadmap = (
        db.query(LearningRoadmap)
        .filter(LearningRoadmap.user_id == user_id)
        .order_by(LearningRoadmap.created_at.desc())
        .first()
    )
    roadmap_data = serialize_roadmap(db, latest_roadmap) if latest_roadmap else None

    mock_tests = (
        db.query(MockTest)
        .filter(MockTest.user_id == user_id, MockTest.status == "submitted")
        .order_by(MockTest.submitted_at.desc())
        .all()
    )
    interviews = (
        db.query(InterviewSession)
        .filter(InterviewSession.user_id == user_id, InterviewSession.status == "completed")
        .order_by(InterviewSession.completed_at.desc())
        .all()
    )
    notion = db.query(NotionConnection).filter(NotionConnection.user_id == user_id).first()

    skills_breakdown = {
        "verified_mastered": [],
        "in_progress": [],
        "weak": [],
        "missing": [],
    }
    skill_rows = []
    for ss in student_skills:
        name = ss.skill.name if ss.skill else f"Skill #{ss.skill_id}"
        bucket = ss.status if ss.status in skills_breakdown else "weak"
        skills_breakdown[bucket].append(name)
        skill_rows.append(
            {
                "skill_id": ss.skill_id,
                "skill_name": name,
                "status": ss.status,
                "proficiency_level": ss.proficiency_level,
                "assessment_passed": ss.assessment_passed,
                "practical_completed": ss.practical_completed,
                "project_submitted": ss.project_submitted,
            }
        )

    avg_test = round(sum(t.percentage for t in mock_tests) / len(mock_tests), 1) if mock_tests else 0.0
    avg_interview = round(sum(i.overall_score for i in interviews) / len(interviews), 1) if interviews else 0.0

    resume_versions = (
        db.query(ResumeVersion)
        .filter(ResumeVersion.user_id == user_id)
        .order_by(ResumeVersion.version_number.asc())
        .all()
    )
    baseline_ats = round(float(resume_versions[0].ats_score), 1) if resume_versions else 0.0
    latest_ats = round(float(resume_versions[-1].ats_score), 1) if resume_versions else 0.0
    ats_improvement = round(latest_ats - baseline_ats, 1) if len(resume_versions) >= 2 else 0.0

    return {
        "profile": {
            "target_role": profile.target_role if profile else "Full Stack Developer",
            "current_skills": (profile.current_skills_json or []) if profile else [],
            "resume_text": (profile.resume_text or "") if profile else "",
            "has_resume": bool(profile and (profile.resume_text or "").strip()),
            "weekly_hours": profile.weekly_hours if profile else 10,
            "preferred_language": profile.preferred_language if profile else "en",
        },
        "metrics": {
            "verified_skills_count": len(skills_breakdown["verified_mastered"]),
            "in_progress_skills_count": len(skills_breakdown["in_progress"]),
            "missing_or_weak_count": len(skills_breakdown["missing"]) + len(skills_breakdown["weak"]),
            "videos_completed_count": len(completed_resources),
            "assessments_passed_count": sum(1 for a in assessments if a.passed),
            "practicals_submitted_count": len(practicals),
            "roadmap_completion_pct": roadmap_data["stats"]["overall_percentage"] if roadmap_data else 0.0,
            "hours_logged": roadmap_data["stats"]["hours_completed"] if roadmap_data else 0.0,
            "mock_tests_completed": len(mock_tests),
            "avg_mock_test_pct": avg_test,
            "interviews_completed": len(interviews),
            "avg_interview_score": avg_interview,
            "resume_versions_count": len(resume_versions),
            "baseline_ats_score": baseline_ats,
            "latest_ats_score": latest_ats,
            "ats_score_improvement": ats_improvement,
        },
        "skills": skill_rows,
        "completed_videos": [
            {
                "resource_id": rp.resource_id,
                "educator_name": res.educator_name,
                "skill": res.skill_name,
                "title": res.title,
                "youtube_url": res.youtube_url,
                "language": res.language,
                "watched_at": rp.watched_at.isoformat() if rp.watched_at else None,
            }
            for rp, res in completed_resources[:12]
        ],
        "practicals": [
            {
                "id": p.id,
                "type": p.exercise_type,
                "title": p.title,
                "project_url": p.project_url,
                "completed_at": p.completed_at.isoformat() if p.completed_at else None,
            }
            for p in practicals[:10]
        ],
        "active_roadmap": roadmap_data,
        "recent_mock_tests": [
            {
                "id": t.id,
                "title": t.title,
                "percentage": t.percentage,
                "difficulty": t.difficulty,
                "submitted_at": t.submitted_at.isoformat() if t.submitted_at else None,
            }
            for t in mock_tests[:5]
        ],
        "recent_interviews": [
            {
                "id": iv.id,
                "mode": iv.mode,
                "role_title": iv.role_title,
                "overall_score": iv.overall_score,
                "completed_at": iv.completed_at.isoformat() if iv.completed_at else None,
            }
            for iv in interviews[:5]
        ],
        "notion": {
            "connected": bool(notion),
            "sync_status": notion.sync_status if notion else "disconnected",
            "last_synced_at": notion.last_synced_at.isoformat() if (notion and notion.last_synced_at) else None,
        },
    }


def extract_resume_text_from_upload(filename: str, content_bytes: bytes) -> str:
    lower = (filename or "").lower()
    if lower.endswith(".pdf"):
        if not content_bytes.startswith(b"%PDF-"):
            raise ValueError("Invalid PDF file header (magic-byte check failed).")
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(content_bytes))
        pages = [(page.extract_text() or "").strip() for page in reader.pages]
        text = "\n".join(p for p in pages if p)
    elif lower.endswith(".docx"):
        if not content_bytes.startswith(b"PK\x03\x04"):
            raise ValueError("Invalid DOCX file header (magic-byte check failed).")
        from docx import Document

        doc = Document(io.BytesIO(content_bytes))
        paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
        text = "\n".join(paragraphs)
    elif lower.endswith(".txt") or lower.endswith(".md"):
        if b"\x00" in content_bytes:
            raise ValueError("Binary bytes detected in plain-text resume upload.")
        try:
            text = content_bytes.decode("utf-8")
        except UnicodeDecodeError:
            text = content_bytes.decode("latin-1", errors="ignore")
    else:
        raise ValueError("Unsupported file format. Please upload a .pdf, .docx, .txt, or .md resume.")

    cleaned = text.strip()
    if not cleaned:
        raise ValueError("Uploaded file contained no extractable text. Try pasting the text or uploading a text-based PDF/DOCX.")
    return cleaned


async def evaluate_resume_ats_and_suitability(
    db: Session,
    user_id: int,
    resume_text: Optional[str] = None,
    job_application_id: Optional[int] = None,
    role_title: Optional[str] = None,
    job_description: Optional[str] = None,
    save_to_profile: bool = False,
) -> Dict[str, Any]:
    profile = db.query(StudentProfile).filter(StudentProfile.user_id == user_id).first()
    eff_resume = (resume_text if resume_text is not None else (profile.resume_text if profile else "")).strip()
    if not eff_resume:
        raise ValueError("Please upload a resume file or enter resume text first.")

    eff_role = (role_title or "").strip()
    eff_company = ""
    eff_jd = (job_description or "").strip()
    explicit_req_skills: List[str] = []

    if job_application_id:
        job = (
            db.query(JobApplication)
            .filter(JobApplication.id == job_application_id, JobApplication.user_id == user_id)
            .first()
        )
        if not job:
            raise ValueError("Selected job application not found")
        eff_role = eff_role or job.role_title
        eff_company = job.company_name
        eff_jd = eff_jd or job.job_description or ""
        explicit_req_skills = list(job.required_skills_json or [])

    if not eff_role:
        eff_role = profile.target_role if profile else "Full Stack Developer"

    if not eff_jd and not explicit_req_skills:
        mapped = ROLE_SKILL_MAP.get(eff_role.lower(), ["Python", "Backend Development", "Web Development", "SQL & Data Analytics"])
        eff_jd = f"Target role: {eff_role}. Required skills: {', '.join(mapped)}."

    # 1. Extract JD skills + keywords
    jd_skills = list(dict.fromkeys(explicit_req_skills + extract_skills_from_text(f"{eff_role}\n{eff_jd}")))
    if not jd_skills:
        jd_skills = ROLE_SKILL_MAP.get(eff_role.lower(), ["Python", "Backend Development", "SQL & Data Analytics"])

    jd_lower = f"{eff_role} {eff_jd}".lower()
    jd_keywords = [kw for kw in DOMAIN_KEYWORDS if re.search(r"\b" + re.escape(kw) + r"\b", jd_lower)]

    resume_lower = eff_resume.lower()
    resume_skills = extract_skills_from_text(eff_resume)
    resume_skills_lower = {s.lower() for s in resume_skills}

    matched_skills = [s for s in jd_skills if s.lower() in resume_skills_lower or s.lower() in resume_lower]
    missing_skills = [s for s in jd_skills if s not in matched_skills]

    matched_keywords = [kw for kw in jd_keywords if re.search(r"\b" + re.escape(kw) + r"\b", resume_lower)]
    missing_keywords = [kw for kw in jd_keywords if kw not in matched_keywords]

    # 2. Itemized ATS Score (0 - 100)
    # A) Keyword & Skill Match (0 - 45)
    total_targets = len(jd_skills) + len(jd_keywords)
    matched_targets = len(matched_skills) + len(matched_keywords)
    keyword_score = round((matched_targets / max(1, total_targets)) * 45.0, 1)

    # B) Section Completeness (0 - 20)
    section_checks = {
        "contact": bool(re.search(r"(@|linkedin|github|\+?\d{7,})", resume_lower)),
        "summary": any(w in resume_lower for w in ("summary", "objective", "profile", "about")),
        "skills": "skill" in resume_lower or len(resume_skills) >= 2,
        "experience_or_projects": any(w in resume_lower for w in ("experience", "project", "internship", "built", "developed")),
        "education": any(w in resume_lower for w in ("education", "b.tech", "b.e", "bachelor", "master", "university", "college", "degree")),
    }
    section_score = round((sum(1 for v in section_checks.values() if v) / len(section_checks)) * 20.0, 1)

    # C) Measurable Impact & Action Verbs (0 - 20)
    metrics_matches = re.findall(r"(\d+%|\d+\+|\d+x|\d+\s*(ms|sec|users|requests|projects|clients))", resume_lower)
    verbs_found = [v for v in ACTION_VERBS if re.search(r"\b" + re.escape(v) + r"\b", resume_lower)]
    impact_score = round(min(10.0, len(metrics_matches) * 3.5) + min(10.0, len(verbs_found) * 2.0), 1)

    # D) Formatting & Readability (0 - 15)
    words = re.findall(r"\b\w+\b", eff_resume)
    word_count = len(words)
    lines = [ln.strip() for ln in eff_resume.splitlines() if ln.strip()]
    length_pts = 8.0 if 120 <= word_count <= 1200 else (4.0 if word_count >= 50 else 1.5)
    structure_pts = 7.0 if len(lines) >= 6 else (4.0 if len(lines) >= 3 else 1.5)
    formatting_score = round(length_pts + structure_pts, 1)

    ats_score = round(min(100.0, keyword_score + section_score + impact_score + formatting_score), 1)

    if ats_score >= 75.0:
        suitability = "Strong Match"
    elif ats_score >= 50.0:
        suitability = "Moderate Match — Revisions Recommended"
    else:
        suitability = "Low Match — Tailor Resume Before Applying"

    # 3. Actionable "Changes Required"
    changes_required: List[Dict[str, str]] = []
    if missing_skills:
        changes_required.append(
            {
                "priority": "high",
                "section": "Skills & Projects",
                "change": f"Add verifiable experience or project bullets demonstrating: {', '.join(missing_skills)}.",
            }
        )
    if missing_keywords:
        changes_required.append(
            {
                "priority": "high",
                "section": "ATS Keywords",
                "change": f"Naturally incorporate exact JD keywords where truthful: {', '.join(missing_keywords[:8])}.",
            }
        )
    if len(metrics_matches) < 2:
        changes_required.append(
            {
                "priority": "medium",
                "section": "Experience / Projects",
                "change": "Quantify at least 2–3 achievements with metrics (e.g., 'reduced API latency by 35%', 'tested 90%+ endpoints').",
            }
        )
    if not section_checks["summary"]:
        changes_required.append(
            {
                "priority": "medium",
                "section": "Professional Summary",
                "change": f"Add a concise 2-line Summary tailored to {eff_role} highlighting your core stack and recent projects.",
            }
        )
    if not section_checks["education"]:
        changes_required.append(
            {
                "priority": "low",
                "section": "Education",
                "change": "Include an Education section with degree, institution, and graduation year.",
            }
        )
    if word_count < 120:
        changes_required.append(
            {
                "priority": "medium",
                "section": "Formatting & Depth",
                "change": f"Expand project and experience details (currently {word_count} words; target 250–650 words for strong ATS coverage).",
            }
        )

    # Tailored additions the student can apply immediately
    focus_skill = missing_skills[0] if missing_skills else (jd_skills[0] if jd_skills else eff_role)
    suggested_summary = (
        f"Summary: Results-driven {eff_role} skilled in {', '.join((matched_skills or jd_skills)[:4])}. "
        f"Built tested, production-style applications with measurable reliability and clean architecture."
    )
    suggested_bullets = [
        f"• Engineered a {focus_skill} service/module for {eff_role} workflows with automated tests, improving reliability and reducing manual effort by 30%.",
        f"• Collaborated across REST APIs, database schema design, and CI checks while incorporating {', '.join((missing_keywords or ['testing', 'documentation'])[:3])}.",
    ]

    # Optional LLM enhancement for extra tailored feedback if OPENAI_API_KEY is configured
    ai_advice = await call_llm_json(
        system_prompt="Return JSON `{\"extra_recommendations\": [\"...\"]}` with 2 concise, truthful resume improvement tips.",
        user_prompt=f"Role: {eff_role}\nMissing skills: {missing_skills}\nResume excerpt: {eff_resume[:1200]}",
    )
    if ai_advice and isinstance(ai_advice.get("extra_recommendations"), list):
        for tip in ai_advice["extra_recommendations"][:2]:
            if isinstance(tip, str) and tip.strip():
                changes_required.append({"priority": "medium", "section": "AI Tailoring Tip", "change": tip.strip()})

    if save_to_profile and user_id > 0:
        if not profile:
            profile = StudentProfile(user_id=user_id)
            db.add(profile)
        profile.resume_text = eff_resume
        merged_skills = list(dict.fromkeys((profile.current_skills_json or []) + resume_skills))
        profile.current_skills_json = merged_skills

        latest_ver = (
            db.query(ResumeVersion)
            .filter(ResumeVersion.user_id == user_id)
            .order_by(ResumeVersion.version_number.desc())
            .first()
        )
        next_ver_num = (latest_ver.version_number + 1) if latest_ver else 1
        db.add(
            ResumeVersion(
                user_id=user_id,
                version_number=next_ver_num,
                role_title=eff_role,
                ats_score=ats_score,
                suitability=suitability,
                resume_text=eff_resume,
            )
        )
        db.commit()

    return {
        "role_title": eff_role,
        "company_name": eff_company,
        "ats_score": ats_score,
        "suitability": suitability,
        "word_count": word_count,
        "saved_to_profile": save_to_profile,
        "extracted_resume_text": eff_resume,
        "breakdown": {
            "keyword_skill_match": {"score": keyword_score, "max": 45},
            "section_completeness": {"score": section_score, "max": 20},
            "impact_and_metrics": {"score": impact_score, "max": 20},
            "formatting_readability": {"score": formatting_score, "max": 15},
        },
        "matched_skills": matched_skills,
        "missing_skills": missing_skills,
        "matched_keywords": matched_keywords,
        "missing_keywords": missing_keywords,
        "section_checks": section_checks,
        "changes_required": changes_required,
        "suggested_summary": suggested_summary,
        "suggested_bullets": suggested_bullets,
    }


def _build_diagnostic_and_verdict(result: Dict[str, Any]) -> Dict[str, Any]:
    score = result["ats_score"]
    missing = result["missing_skills"] + [k for k in result["missing_keywords"] if k not in result["missing_skills"]]
    top_gaps = missing[:3]
    matched = result["matched_skills"] + [k for k in result["matched_keywords"] if k not in result["matched_skills"]]

    if score >= 75:
        verdict_label = "Strong match"
        verdict_banner = "Apply now — your resume aligns strongly with this role's core requirements."
        narrative = (
            f"You're a {score}% match with strong coverage across {', '.join(matched[:4]) or 'core requirements'}. "
            f"Your resume demonstrates relevant skills and measurable impact. Highlight your top projects at the top before submitting."
        )
    elif score >= 50:
        verdict_label = "Partial match"
        gap_str = ", ".join(top_gaps[:2]) if top_gaps else "missing role keywords"
        verdict_banner = f"Apply — address {gap_str} gaps in your resume and cover letter"
        narrative = (
            f"You're a {score}% match, but missing key requirements this role emphasizes: {gap_str}. "
            f"Before applying, add concrete project bullets or practical experience demonstrating {gap_str} "
            f"and quantify your impact with clear metrics."
        )
    else:
        verdict_label = "Needs tailoring"
        gap_str = ", ".join(top_gaps[:3]) if top_gaps else "core role requirements"
        verdict_banner = f"Tailor first — close {gap_str} gaps before applying"
        narrative = (
            f"You're currently a {score}% match for {result['role_title']}. "
            f"Key gaps include {gap_str}. Update your skills and project bullets to reflect relevant experience, "
            f"and use the Skill Hub to build hands-on projects for missing areas."
        )

    return {
        **result,
        "verdict_label": verdict_label,
        "verdict_banner": verdict_banner,
        "diagnostic_narrative": narrative,
    }


SAMPLE_TRY_RESUME = (
    "Summary: Backend Engineer with 4 years of experience building scalable Python & Django APIs, "
    "PostgreSQL data models, and Redis caching layers.\n"
    "Contact: candidate@example.com | github.com/candidate\n"
    "Skills: Python, Django, PostgreSQL, Redis, REST APIs, Git, Unit Testing, SQL\n"
    "Experience:\n"
    "- Architected payment webhook services in Python/Django processing 50,000+ daily requests with 99.95% uptime.\n"
    "- Optimized PostgreSQL queries and Redis caching, reducing p95 API latency by 42%.\n"
    "Education:\n"
    "B.Tech in Computer Science"
)

SAMPLE_TRY_JD = (
    "Senior Backend Engineer — Payments Platform\n"
    "We are looking for a Backend Developer with 5+ years of experience in Python, Django/FastAPI, "
    "PostgreSQL, Redis, Kubernetes, Docker, Go, and CI/CD pipelines. You will design distributed "
    "microservices, optimize SQL queries, and maintain automated unit testing."
)


def list_resume_versions(db: Session, user_id: int) -> List[Dict[str, Any]]:
    versions = (
        db.query(ResumeVersion)
        .filter(ResumeVersion.user_id == user_id)
        .order_by(ResumeVersion.version_number.desc())
        .limit(15)
        .all()
    )
    return [
        {
            "id": v.id,
            "version_number": v.version_number,
            "role_title": v.role_title,
            "ats_score": v.ats_score,
            "suitability": v.suitability,
            "resume_text": v.resume_text,
            "created_at": v.created_at.isoformat() if v.created_at else None,
        }
        for v in versions
    ]


def generate_ats_resume_pdf_bytes(resume_text: str, full_name: str = "Candidate Resume") -> bytes:
    """Render a clean, single-column ATS-safe PDF using ReportLab."""
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import inch
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

    cleaned = (resume_text or "").strip()
    if not cleaned:
        raise ValueError("Resume text cannot be empty when exporting PDF.")

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=letter,
        leftMargin=0.65 * inch,
        rightMargin=0.65 * inch,
        topMargin=0.6 * inch,
        bottomMargin=0.6 * inch,
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "ResumeTitle",
        parent=styles["Heading1"],
        fontName="Helvetica-Bold",
        fontSize=15,
        spaceAfter=8,
    )
    heading_style = ParagraphStyle(
        "SectionHeading",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=11,
        spaceBefore=10,
        spaceAfter=4,
    )
    body_style = ParagraphStyle(
        "BodyLine",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=10,
        leading=14,
        spaceAfter=4,
    )

    story = [Paragraph(html.escape(full_name), title_style), Spacer(1, 4)]
    section_prefixes = ("summary:", "skills:", "experience:", "projects:", "education:", "contact:")

    for raw_line in cleaned.splitlines():
        line = raw_line.strip()
        if not line:
            story.append(Spacer(1, 5))
            continue
        escaped = html.escape(line)
        low = line.lower()
        if any(low.startswith(p) for p in section_prefixes) or (len(line) <= 28 and line.isupper()):
            if ":" in line and not low.startswith("http"):
                head, rest = line.split(":", 1)
                story.append(Paragraph(html.escape(head.strip().upper()), heading_style))
                if rest.strip():
                    story.append(Paragraph(html.escape(rest.strip()), body_style))
            else:
                story.append(Paragraph(escaped, heading_style))
        else:
            story.append(Paragraph(escaped, body_style))

    doc.build(story)
    return buf.getvalue()


async def generate_cover_letter_and_outreach(
    db: Session,
    user_id: int,
    resume_text: Optional[str] = None,
    job_application_id: Optional[int] = None,
    company_name: Optional[str] = None,
    role_title: Optional[str] = None,
    job_description: Optional[str] = None,
) -> Dict[str, Any]:
    user = db.query(User).filter(User.id == user_id).first()
    candidate_name = user.full_name if user else "Candidate"
    ats = await evaluate_resume_ats_and_suitability(
        db=db,
        user_id=user_id,
        resume_text=resume_text,
        job_application_id=job_application_id,
        role_title=role_title,
        job_description=job_description,
        save_to_profile=False,
    )

    target_role = ats["role_title"]
    target_company = (company_name or ats["company_name"] or "your team").strip()
    matched = ats["matched_skills"] or ats["matched_keywords"] or ["software engineering"]
    missing = ats["missing_skills"][:2]

    cover_letter = (
        f"Dear Hiring Team at {target_company},\n\n"
        f"I am excited to apply for the {target_role} position. With hands-on experience in "
        f"{', '.join(matched[:4])}, I have built and tested reliable systems focused on clean architecture, "
        f"maintainability, and measurable impact.\n\n"
        f"In my recent work, I have delivered tested features and solved practical engineering problems "
        f"aligned closely with your requirements for {target_role}. "
        + (
            f"While I am actively deepening my hands-on projects in {', '.join(missing)}, "
            f"my foundation in {matched[0]} allows me to ramp up quickly and contribute from day one.\n\n"
            if missing
            else "I am eager to bring this momentum and attention to quality to your team.\n\n"
        )
        + f"Thank you for your time and consideration.\n\nBest regards,\n{candidate_name}"
    )

    recruiter_dm = (
        f"Hi! I recently applied for the {target_role} role at {target_company}. "
        f"My background includes {', '.join(matched[:3])} with tested project work aligned to the JD. "
        f"Would love to connect or share a brief overview if helpful!"
    )

    ai_res = await call_llm_json(
        system_prompt="Return JSON `{\"cover_letter\": \"...\", \"recruiter_dm\": \"...\"}` tailored honestly to the resume and JD.",
        user_prompt=f"Candidate: {candidate_name}\nCompany: {target_company}\nRole: {target_role}\nMatched: {matched}\nGaps: {missing}\nResume: {ats['extracted_resume_text'][:900]}",
    )
    if ai_res and isinstance(ai_res.get("cover_letter"), str) and ai_res["cover_letter"].strip():
        cover_letter = ai_res["cover_letter"].strip()
    if ai_res and isinstance(ai_res.get("recruiter_dm"), str) and ai_res["recruiter_dm"].strip():
        recruiter_dm = ai_res["recruiter_dm"].strip()

    return {
        "company_name": target_company,
        "role_title": target_role,
        "ats_score": ats["ats_score"],
        "cover_letter": cover_letter,
        "recruiter_dm": recruiter_dm,
    }


def _is_public_hostname(hostname: str) -> bool:
    if not hostname or hostname.lower() in {"localhost", "127.0.0.1", "::1"}:
        return False
    try:
        ip_str = socket.gethostbyname(hostname)
        ip_obj = ipaddress.ip_address(ip_str)
        return not (
            ip_obj.is_private
            or ip_obj.is_loopback
            or ip_obj.is_link_local
            or ip_obj.is_reserved
            or ip_obj.is_multicast
        )
    except Exception:
        return False


async def import_job_description_from_url(url: str) -> Dict[str, Any]:
    parsed = urlparse(url.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("Please provide a valid http:// or https:// job posting URL.")
    hostname = parsed.hostname or ""
    if not _is_public_hostname(hostname):
        raise ValueError("Only public external job posting URLs are permitted.")

    async with httpx.AsyncClient(timeout=12.0, follow_redirects=True) as client:
        resp = await client.get(url.strip(), headers={"User-Agent": "CareerMateAI-JD-Importer/1.0"})
        resp.raise_for_status()
        raw_html = resp.text

    title_match = re.search(r"<title[^>]*>(.*?)</title>", raw_html, flags=re.IGNORECASE | re.DOTALL)
    role_title = html.unescape(re.sub(r"\s+", " ", title_match.group(1)).strip())[:120] if title_match else "Imported Job Role"

    no_scripts = re.sub(r"<(script|style|noscript)[^>]*>.*?</\1>", " ", raw_html, flags=re.IGNORECASE | re.DOTALL)
    plain = html.unescape(re.sub(r"<[^>]+>", "\n", no_scripts))
    lines = [re.sub(r"\s+", " ", ln).strip() for ln in plain.splitlines()]
    cleaned_lines = [ln for ln in lines if len(ln) >= 20]
    jd_text = "\n".join(cleaned_lines[:45])[:4000]
    if not jd_text:
        raise ValueError("Could not extract readable job description text from that URL. Try pasting the JD directly.")

    skills = extract_skills_from_text(f"{role_title}\n{jd_text}")
    return {
        "url": url.strip(),
        "role_title": role_title,
        "job_description": jd_text,
        "extracted_skills": skills,
    }


def get_or_update_readiness_profile(
    db: Session,
    user_id: int,
    is_public: Optional[bool] = None,
    slug: Optional[str] = None,
    headline: Optional[str] = None,
    bio: Optional[str] = None,
) -> Dict[str, Any]:
    user = db.query(User).filter(User.id == user_id).first()
    rec = db.query(PublicReadinessProfile).filter(PublicReadinessProfile.user_id == user_id).first()
    if not rec:
        base_slug = re.sub(r"[^a-z0-9]+", "-", (user.full_name if user else f"student-{user_id}").lower()).strip("-") or f"student-{user_id}"
        candidate_slug = f"{base_slug}-{user_id}"
        rec = PublicReadinessProfile(
            user_id=user_id,
            slug=candidate_slug,
            is_public=False,
            headline="Software Engineering Candidate",
            bio="Building verified skills, projects, and interview readiness on CareerMate AI.",
        )
        db.add(rec)
        db.flush()

    if is_public is not None:
        rec.is_public = is_public
    if slug is not None and slug.strip():
        clean_slug = re.sub(r"[^a-z0-9-]+", "-", slug.strip().lower()).strip("-")
        if len(clean_slug) < 3:
            raise ValueError("Slug must be at least 3 alphanumeric characters.")
        conflict = (
            db.query(PublicReadinessProfile)
            .filter(PublicReadinessProfile.slug == clean_slug, PublicReadinessProfile.user_id != user_id)
            .first()
        )
        if conflict:
            raise ValueError("That readiness URL slug is already taken.")
        rec.slug = clean_slug
    if headline is not None:
        rec.headline = headline.strip()
    if bio is not None:
        rec.bio = bio.strip()

    db.commit()
    db.refresh(rec)
    return {
        "slug": rec.slug,
        "is_public": rec.is_public,
        "headline": rec.headline,
        "bio": rec.bio,
        "share_path": f"/u/{rec.slug}",
    }


def get_public_readiness_card(db: Session, slug: str) -> Dict[str, Any]:
    rec = db.query(PublicReadinessProfile).filter(PublicReadinessProfile.slug == slug).first()
    if not rec or not rec.is_public:
        raise ValueError("Public readiness card not found or disabled.")
    dash = get_learning_dashboard(db, rec.user_id)
    verified_skills = [s["skill_name"] for s in dash["skills"] if s["status"] == "verified_mastered"]
    return {
        "slug": rec.slug,
        "headline": rec.headline,
        "bio": rec.bio,
        "target_role": dash["profile"]["target_role"],
        "verified_skills": verified_skills,
        "projects": [
            {"title": p["title"], "project_url": p["project_url"], "type": p["type"]}
            for p in dash["practicals"]
        ],
        "milestones": {
            "verified_skills_count": dash["metrics"]["verified_skills_count"],
            "assessments_passed": dash["metrics"]["assessments_passed_count"],
            "roadmap_completion_pct": dash["metrics"]["roadmap_completion_pct"],
            "mock_tests_completed": dash["metrics"]["mock_tests_completed"],
        },
    }


def analyze_jd_seniority_and_red_flags(jd_text: str, role_title: str = "") -> Dict[str, Any]:
    combined = f"{role_title}\n{jd_text}".strip()
    low = combined.lower()
    year_matches = [int(y) for y in re.findall(r"(\d+)\s*\+?\s*years?", low)]
    max_years = max(year_matches) if year_matches else 0
    skills = extract_skills_from_text(combined)

    claimed_junior = any(w in low for w in ("intern", "junior", "entry level", "entry-level", "fresher", "new grad"))
    claimed_senior = any(w in low for w in ("senior", "staff", "principal", "lead", "architect"))

    if max_years >= 5 or claimed_senior:
        estimated_level = "Senior / Lead"
    elif max_years >= 2:
        estimated_level = "Mid-Level"
    elif claimed_junior or max_years <= 1:
        estimated_level = "Entry / Junior"
    else:
        estimated_level = "Mid-Level (Unspecified Years)"

    red_flags: List[Dict[str, str]] = []
    if claimed_junior and max_years >= 3:
        red_flags.append(
            {
                "severity": "high",
                "flag": f"Title says Junior/Entry-Level but asks for {max_years}+ years of experience.",
            }
        )
    if len(skills) >= 7:
        red_flags.append(
            {
                "severity": "medium",
                "flag": f"Skill sprawl detected ({len(skills)} distinct skill areas listed). Likely a wish-list rather than strict requirements.",
            }
        )
    for buzz in ("rockstar", "ninja", "guru", "unpaid", "wear many hats"):
        if buzz in low:
            red_flags.append(
                {
                    "severity": "medium" if buzz != "unpaid" else "high",
                    "flag": f"Caution phrase detected: '{buzz}' — clarify scope, mentorship, and compensation expectations.",
                }
            )
    if not skills and len(jd_text.strip()) < 80:
        red_flags.append(
            {
                "severity": "low",
                "flag": "Very brief JD with few concrete technical details — prepare clarifying questions for HR screening.",
            }
        )

    advice = (
        "Apply confidently and highlight relevant projects — treat broad skill lists as nice-to-haves rather than hard gates."
        if len(red_flags) <= 1
        else "Address the key requirements upfront and use your screening call to clarify actual day-to-day scope."
    )
    return {
        "role_title": role_title or "Analyzed Role",
        "estimated_level": estimated_level,
        "max_years_requested": max_years,
        "skills_count": len(skills),
        "skills_detected": skills,
        "red_flags": red_flags,
        "application_advice": advice,
    }


def create_offer_comparison(
    db: Session,
    user_id: int,
    company_name: str,
    role_title: str,
    base_salary: float,
    bonus: float,
    equity_annual: float,
    cost_of_living_index: float,
    skill_growth_score: int,
    remote_mode: str,
) -> Dict[str, Any]:
    total_comp = round(float(base_salary) + float(bonus) + float(equity_annual), 2)
    col = max(40.0, float(cost_of_living_index or 100.0))
    real_pp = round(total_comp * (100.0 / col), 2)
    remote_bonus = 6.0 if remote_mode == "remote" else (3.0 if remote_mode == "hybrid" else 0.0)
    # Normalized composite score (0-100) balancing purchasing power, growth, and flexibility
    comp_component = min(54.0, round((real_pp / 200000.0) * 54.0, 1)) if real_pp > 0 else 0.0
    growth_component = round((min(10, max(1, skill_growth_score)) / 10.0) * 40.0, 1)
    overall = round(min(100.0, comp_component + growth_component + remote_bonus), 1)

    rec = JobOfferComparison(
        user_id=user_id,
        company_name=company_name.strip(),
        role_title=role_title.strip(),
        base_salary=base_salary,
        bonus=bonus,
        equity_annual=equity_annual,
        cost_of_living_index=col,
        skill_growth_score=skill_growth_score,
        remote_mode=remote_mode,
        total_comp=total_comp,
        real_purchasing_power=real_pp,
        overall_score=overall,
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return _serialize_offer(rec)


def _serialize_offer(o: JobOfferComparison) -> Dict[str, Any]:
    return {
        "id": o.id,
        "company_name": o.company_name,
        "role_title": o.role_title,
        "base_salary": o.base_salary,
        "bonus": o.bonus,
        "equity_annual": o.equity_annual,
        "cost_of_living_index": o.cost_of_living_index,
        "skill_growth_score": o.skill_growth_score,
        "remote_mode": o.remote_mode,
        "total_comp": o.total_comp,
        "real_purchasing_power": o.real_purchasing_power,
        "overall_score": o.overall_score,
    }


def list_offer_comparisons(db: Session, user_id: int) -> List[Dict[str, Any]]:
    rows = (
        db.query(JobOfferComparison)
        .filter(JobOfferComparison.user_id == user_id)
        .order_by(JobOfferComparison.overall_score.desc())
        .all()
    )
    return [_serialize_offer(r) for r in rows]


def generate_weekly_digest_pdf_bytes(db: Session, user_id: int) -> bytes:
    """Render a polished Weekly Career Progress Digest PDF using ReportLab."""
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import inch
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

    user = db.query(User).filter(User.id == user_id).first()
    dash = get_learning_dashboard(db, user_id)
    m = dash["metrics"]

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=letter,
        leftMargin=0.65 * inch,
        rightMargin=0.65 * inch,
        topMargin=0.6 * inch,
        bottomMargin=0.6 * inch,
    )
    styles = getSampleStyleSheet()
    h1 = ParagraphStyle("DigestH1", parent=styles["Heading1"], fontName="Helvetica-Bold", fontSize=16, spaceAfter=8)
    h2 = ParagraphStyle("DigestH2", parent=styles["Heading2"], fontName="Helvetica-Bold", fontSize=12, spaceBefore=10, spaceAfter=4)
    body = ParagraphStyle("DigestBody", parent=styles["Normal"], fontName="Helvetica", fontSize=10, leading=14, spaceAfter=4)

    story = [
        Paragraph(html.escape(f"CareerMate AI — Weekly Progress Digest ({date.today().isoformat()})"), h1),
        Paragraph(html.escape(f"Candidate: {user.full_name if user else 'Student'} | Target Role: {dash['profile']['target_role']}"), body),
        Spacer(1, 6),
        Paragraph("Key Progress Metrics", h2),
        Paragraph(f"• Verified Mastered Skills: {m['verified_skills_count']} ({m['in_progress_skills_count']} in progress, {m['missing_or_weak_count']} gaps)", body),
        Paragraph(f"• Videos Completed: {m['videos_completed_count']} | Practicals & Projects: {m['practicals_submitted_count']} | Quizzes Passed: {m['assessments_passed_count']}", body),
        Paragraph(f"• Roadmap Completion: {m['roadmap_completion_pct']}% ({m['hours_logged']}h logged)", body),
        Paragraph(f"• Mock Tests: {m['mock_tests_completed']} (Avg {m['avg_mock_test_pct']}%) | AI Interviews: {m['interviews_completed']} (Avg {m['avg_interview_score']}/10)", body),
        Paragraph("Skill Breakdown", h2),
    ]
    if dash["skills"]:
        for s in dash["skills"]:
            story.append(Paragraph(html.escape(f"• {s['skill_name']}: {s['status'].replace('_', ' ').title()}"), body))
    else:
        story.append(Paragraph("• Run a skill analysis in the AI Skill Hub to track skill mastery.", body))

    story.append(Paragraph("Completed Learning & Projects", h2))
    for v in dash["completed_videos"][:5]:
        story.append(Paragraph(html.escape(f"• Video [{v['skill']}]: {v['educator_name']} — {v['title']}"), body))
    for p in dash["practicals"][:5]:
        story.append(Paragraph(html.escape(f"• {p['type'].title()}: {p['title']} {p['project_url']}"), body))
    if not dash["completed_videos"] and not dash["practicals"]:
        story.append(Paragraph("• Complete tutorials and practical exercises to build verified portfolio proof.", body))

    doc.build(story)
    return buf.getvalue()


def _outreach_template(company: str, role: str, contact: str, stage: str) -> str:
    greet = f"Hi {contact}," if contact.strip() else "Hi there,"
    if stage == "day4":
        return (
            f"{greet} circling back briefly on my application for the {role} role at {company}. "
            f"I remain very excited about the team and would appreciate a quick chat if helpful!"
        )
    if stage == "day10":
        return (
            f"{greet} checking in one more time regarding the {role} opportunity at {company}. "
            f"I recently completed a relevant project milestone aligned to your stack—happy to share the repo link anytime."
        )
    return (
        f"{greet} I recently applied for the {role} position at {company} and noticed your work there. "
        f"I'd love to connect and share a brief summary of my projects aligned with the team's stack."
    )


def create_outreach_followup(
    db: Session,
    user_id: int,
    company_name: str,
    role_title: str,
    contact_name: str = "",
    channel: str = "linkedin",
    stage: str = "day0",
) -> Dict[str, Any]:
    days_ahead = 0 if stage == "day0" else (4 if stage == "day4" else 10)
    next_date = (date.today() + timedelta(days=days_ahead)).isoformat()
    msg = _outreach_template(company_name.strip(), role_title.strip(), contact_name, stage)
    rec = OutreachFollowUp(
        user_id=user_id,
        company_name=company_name.strip(),
        role_title=role_title.strip(),
        contact_name=contact_name.strip(),
        channel=channel,
        stage=stage,
        next_follow_up_date=next_date,
        template_message=msg,
        status="pending",
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return _serialize_outreach(rec)


def _serialize_outreach(o: OutreachFollowUp) -> Dict[str, Any]:
    return {
        "id": o.id,
        "company_name": o.company_name,
        "role_title": o.role_title,
        "contact_name": o.contact_name,
        "channel": o.channel,
        "stage": o.stage,
        "next_follow_up_date": o.next_follow_up_date,
        "template_message": o.template_message,
        "status": o.status,
    }


def list_outreach_followups(db: Session, user_id: int) -> List[Dict[str, Any]]:
    rows = (
        db.query(OutreachFollowUp)
        .filter(OutreachFollowUp.user_id == user_id)
        .order_by(OutreachFollowUp.created_at.desc())
        .all()
    )
    return [_serialize_outreach(r) for r in rows]


def advance_outreach_followup(db: Session, user_id: int, outreach_id: int, status_value: str, stage: Optional[str] = None) -> Dict[str, Any]:
    rec = db.query(OutreachFollowUp).filter(OutreachFollowUp.id == outreach_id, OutreachFollowUp.user_id == user_id).first()
    if not rec:
        raise ValueError("Outreach entry not found")
    rec.status = status_value
    if stage is not None:
        rec.stage = stage
        days_ahead = 0 if stage == "day0" else (4 if stage == "day4" else 10)
        rec.next_follow_up_date = (date.today() + timedelta(days=days_ahead)).isoformat()
        rec.template_message = _outreach_template(rec.company_name, rec.role_title, rec.contact_name, stage)
    db.commit()
    db.refresh(rec)
    return _serialize_outreach(rec)




