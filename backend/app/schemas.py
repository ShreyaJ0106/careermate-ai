from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, EmailStr, Field, field_validator

from .security import validate_strong_password


# ---------- AUTH & CORE ----------

class UserRegister(BaseModel):
    email: EmailStr
    full_name: str = Field(..., min_length=2, max_length=255)
    password: str = Field(..., min_length=8, max_length=128)

    @field_validator("password")
    @classmethod
    def check_strong_password(cls, value: str) -> str:
        return validate_strong_password(value)


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str = Field(..., min_length=12, max_length=256)
    new_password: str = Field(..., min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def check_strong_new_password(cls, value: str) -> str:
        return validate_strong_password(value)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def check_strong_changed_password(cls, value: str) -> str:
        return validate_strong_password(value)


class UserAccountUpdate(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=255)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserOut(BaseModel):
    id: int
    email: EmailStr
    full_name: str
    role: str = "student"
    created_at: datetime

    model_config = {"from_attributes": True}


class ProfileUpdate(BaseModel):
    target_role: Optional[str] = None
    target_roles: Optional[List[str]] = None
    current_skills: Optional[List[str]] = None
    resume_text: Optional[str] = None
    experience_level: Optional[str] = None
    preferred_language: Optional[Literal["en", "hi"]] = None
    weekly_hours: Optional[int] = Field(default=None, ge=1, le=80)


class ProfileOut(BaseModel):
    id: int
    user_id: int
    target_role: str
    target_roles: List[str]
    current_skills: List[str]
    resume_text: str
    experience_level: str
    preferred_language: str
    weekly_hours: int
    updated_at: datetime


class JobApplicationCreate(BaseModel):
    company_name: str = Field(..., min_length=1, max_length=255)
    role_title: str = Field(..., min_length=1, max_length=255)
    job_description: str = ""
    required_skills: List[str] = Field(default_factory=list)
    status: Literal["saved", "applied", "interviewing", "offer", "rejected"] = "saved"
    notes: str = ""


class JobApplicationUpdate(BaseModel):
    company_name: Optional[str] = None
    role_title: Optional[str] = None
    job_description: Optional[str] = None
    required_skills: Optional[List[str]] = None
    status: Optional[Literal["saved", "applied", "interviewing", "offer", "rejected"]] = None
    notes: Optional[str] = None


class JobApplicationOut(BaseModel):
    id: int
    company_name: str
    role_title: str
    job_description: str
    required_skills: List[str]
    status: str
    match_score: float
    notes: str
    created_at: datetime
    updated_at: datetime


# ---------- MODULE 1: SKILL HUB ----------

class SkillAnalyzeRequest(BaseModel):
    target_role: Optional[str] = None
    job_application_id: Optional[int] = None
    job_description: Optional[str] = None
    student_skills: Optional[List[str]] = None
    language: Optional[Literal["en", "hi", "all"]] = "all"


class ResourceProgressUpdate(BaseModel):
    status: Literal["not_started", "in_progress", "completed"]


class PracticalSubmission(BaseModel):
    skill_id: int
    exercise_type: Literal["exercise", "project"] = "exercise"
    title: str
    submission_text: str = ""
    project_url: str = ""


class SkillAssessmentSubmission(BaseModel):
    answers: Dict[str, str]  # question_id -> selected option


# ---------- MODULE 3: LEARNING ROADMAP ----------

class RoadmapGenerateRequest(BaseModel):
    target_role: Optional[str] = None
    job_application_id: Optional[int] = None
    weekly_hours: Optional[int] = Field(default=None, ge=1, le=60)
    preferred_language: Optional[Literal["en", "hi"]] = None
    weeks: int = Field(default=4, ge=1, le=12)


class RoadmapTaskUpdate(BaseModel):
    status: Optional[Literal["pending", "completed"]] = None
    project_submission_url: Optional[str] = None


# ---------- MODULE 4: MOCK TESTS & AI INTERVIEWS ----------

class JDAnalyzeRequest(BaseModel):
    job_application_id: Optional[int] = None
    company_name: Optional[str] = ""
    role_title: Optional[str] = ""
    job_description: Optional[str] = None


class MockTestCreateRequest(BaseModel):
    jd_analysis_id: Optional[int] = None
    job_application_id: Optional[int] = None
    role_title: Optional[str] = None
    job_description: Optional[str] = None
    difficulty: Literal["easy", "medium", "hard"] = "medium"
    is_timed: bool = True
    duration_minutes: int = Field(default=30, ge=5, le=180)
    question_count: int = Field(default=8, ge=4, le=20)
    question_types: List[
        Literal["mcq", "aptitude", "logical", "coding", "technical", "scenario"]
    ] = Field(default_factory=lambda: ["mcq", "aptitude", "logical", "coding", "technical", "scenario"])


class MockTestSubmitRequest(BaseModel):
    answers: Dict[str, str]  # str(question_id) -> answer


class InterviewStartRequest(BaseModel):
    jd_analysis_id: Optional[int] = None
    job_application_id: Optional[int] = None
    company_name: Optional[str] = ""
    role_title: Optional[str] = None
    job_description: Optional[str] = None
    mode: Literal["hr", "technical", "behavioral", "managerial", "system_design", "grill_me"] = "technical"
    language: Literal["en", "hi"] = "en"
    max_questions: int = Field(default=5, ge=2, le=10)


class SpeechMetrics(BaseModel):
    duration_seconds: Optional[float] = Field(default=None, ge=0)
    word_count: Optional[int] = Field(default=None, ge=0)
    words_per_minute: Optional[float] = Field(default=None, ge=0)
    pause_count: Optional[int] = Field(default=None, ge=0)


class InterviewRespondRequest(BaseModel):
    answer_text: str = Field(..., min_length=1)
    input_mode: Literal["text", "voice"] = "text"
    speech_metrics: Optional[SpeechMetrics] = None


# ---------- MODULE 2: NOTION INTEGRATION ----------

class NotionDestinationRequest(BaseModel):
    parent_page_id: str = Field(..., min_length=1)
    parent_page_title: str = "CareerMate AI Workspace"


class NotionSettingsUpdate(BaseModel):
    auto_sync_enabled: bool
