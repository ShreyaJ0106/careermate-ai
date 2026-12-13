from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from .database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, index=True, nullable=False)
    full_name = Column(String(255), nullable=False)
    hashed_password = Column(String(255), nullable=False)
    role = Column(String(32), default="student", nullable=False)  # student, admin
    created_at = Column(DateTime(timezone=True), default=utcnow)

    profile = relationship("StudentProfile", back_populates="user", uselist=False, cascade="all, delete-orphan")
    job_applications = relationship("JobApplication", back_populates="user", cascade="all, delete-orphan")
    notion_connection = relationship("NotionConnection", back_populates="user", uselist=False, cascade="all, delete-orphan")
    password_reset_tokens = relationship("PasswordResetToken", back_populates="user", cascade="all, delete-orphan")


class PasswordResetToken(Base):
    __tablename__ = "password_reset_tokens"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    token_hash = Column(String(128), index=True, nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    used = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    user = relationship("User", back_populates="password_reset_tokens")


class StudentProfile(Base):
    __tablename__ = "student_profiles"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    target_role = Column(String(255), default="Full Stack Developer")
    target_roles_json = Column(JSON, default=list)
    current_skills_json = Column(JSON, default=list)
    resume_text = Column(Text, default="")
    experience_level = Column(String(64), default="student")
    preferred_language = Column(String(16), default="en")
    weekly_hours = Column(Integer, default=10)
    created_at = Column(DateTime(timezone=True), default=utcnow)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    user = relationship("User", back_populates="profile")


class ResumeVersion(Base):
    __tablename__ = "resume_versions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    version_number = Column(Integer, default=1)
    role_title = Column(String(255), default="")
    ats_score = Column(Float, default=0.0)
    suitability = Column(String(128), default="")
    resume_text = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow)


class JobApplication(Base):
    __tablename__ = "job_applications"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    company_name = Column(String(255), nullable=False)
    role_title = Column(String(255), nullable=False)
    job_description = Column(Text, default="")
    required_skills_json = Column(JSON, default=list)
    status = Column(String(64), default="saved")  # saved, applied, interviewing, offer, rejected
    match_score = Column(Float, default=0.0)
    applied_at = Column(DateTime(timezone=True), nullable=True)
    notes = Column(Text, default="")
    created_at = Column(DateTime(timezone=True), default=utcnow)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    user = relationship("User", back_populates="job_applications")


# ---------- MODULE 1: AI SKILL IMPROVEMENT HUB ----------

class SkillCatalog(Base):
    __tablename__ = "skills_catalog"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(128), unique=True, index=True, nullable=False)
    slug = Column(String(128), unique=True, index=True, nullable=False)
    category = Column(String(128), default="General")
    description = Column(Text, default="")


class StudentSkill(Base):
    __tablename__ = "student_skills"
    __table_args__ = (UniqueConstraint("user_id", "skill_id", name="uq_user_skill"),)

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    skill_id = Column(Integer, ForeignKey("skills_catalog.id", ondelete="CASCADE"), nullable=False)
    source = Column(String(64), default="analysis")  # profile, resume, assessment, analysis
    proficiency_level = Column(String(32), default="none")  # none, beginner, intermediate, advanced
    status = Column(String(32), default="missing")  # missing, weak, in_progress, verified_mastered
    priority_score = Column(Integer, default=50)
    practical_completed = Column(Boolean, default=False)
    project_submitted = Column(Boolean, default=False)
    assessment_passed = Column(Boolean, default=False)
    last_assessed_at = Column(DateTime(timezone=True), nullable=True)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    skill = relationship("SkillCatalog")


class CuratedResource(Base):
    __tablename__ = "curated_resources"

    id = Column(Integer, primary_key=True, index=True)
    educator_name = Column(String(128), nullable=False)
    skill_id = Column(Integer, ForeignKey("skills_catalog.id", ondelete="CASCADE"), index=True, nullable=False)
    skill_name = Column(String(128), nullable=False)
    title = Column(String(255), nullable=False)
    resource_type = Column(String(32), default="playlist")  # channel, playlist, video
    youtube_url = Column(String(512), nullable=False)
    language = Column(String(16), default="en")  # en, hi
    difficulty = Column(String(32), default="beginner")  # beginner, intermediate, advanced
    sequence_order = Column(Integer, default=1)
    is_verified = Column(Boolean, default=True)

    skill = relationship("SkillCatalog")


class ResourceProgress(Base):
    __tablename__ = "resource_progress"
    __table_args__ = (UniqueConstraint("user_id", "resource_id", name="uq_user_resource"),)

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    resource_id = Column(Integer, ForeignKey("curated_resources.id", ondelete="CASCADE"), nullable=False)
    status = Column(String(32), default="not_started")  # not_started, in_progress, completed
    watched_at = Column(DateTime(timezone=True), nullable=True)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class SkillAssessment(Base):
    __tablename__ = "skill_assessments"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    skill_id = Column(Integer, ForeignKey("skills_catalog.id", ondelete="CASCADE"), nullable=False)
    score = Column(Float, default=0.0)
    max_score = Column(Float, default=100.0)
    passed = Column(Boolean, default=False)
    answers_json = Column(JSON, default=dict)
    feedback_json = Column(JSON, default=dict)
    completed_at = Column(DateTime(timezone=True), default=utcnow)


class PracticalExerciseProgress(Base):
    __tablename__ = "practical_exercise_progress"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    skill_id = Column(Integer, ForeignKey("skills_catalog.id", ondelete="CASCADE"), nullable=False)
    exercise_type = Column(String(32), default="exercise")  # exercise, project
    title = Column(String(255), nullable=False)
    submission_text = Column(Text, default="")
    project_url = Column(String(512), default="")
    status = Column(String(32), default="completed")
    completed_at = Column(DateTime(timezone=True), default=utcnow)


# ---------- MODULE 3: PERSONALIZED LEARNING ROADMAP ----------

class LearningRoadmap(Base):
    __tablename__ = "learning_roadmaps"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    title = Column(String(255), nullable=False)
    target_role = Column(String(255), nullable=False)
    job_application_id = Column(Integer, ForeignKey("job_applications.id", ondelete="SET NULL"), nullable=True)
    weekly_hours = Column(Integer, default=10)
    preferred_language = Column(String(16), default="en")
    summary = Column(Text, default="")
    created_at = Column(DateTime(timezone=True), default=utcnow)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    tasks = relationship("RoadmapTask", back_populates="roadmap", cascade="all, delete-orphan")


class RoadmapTask(Base):
    __tablename__ = "roadmap_tasks"

    id = Column(Integer, primary_key=True, index=True)
    roadmap_id = Column(Integer, ForeignKey("learning_roadmaps.id", ondelete="CASCADE"), index=True, nullable=False)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    job_application_id = Column(Integer, ForeignKey("job_applications.id", ondelete="SET NULL"), nullable=True)
    week_number = Column(Integer, default=1)
    day_number = Column(Integer, default=1)
    skill_name = Column(String(128), nullable=False)
    task_type = Column(String(32), default="video")  # video, exercise, project, assessment, mock_test, interview
    title = Column(String(255), nullable=False)
    description = Column(Text, default="")
    priority = Column(String(32), default="high")  # high, medium, low
    estimated_hours = Column(Float, default=1.5)
    status = Column(String(32), default="pending")  # pending, completed
    project_submission_url = Column(String(512), default="")
    completed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    roadmap = relationship("LearningRoadmap", back_populates="tasks")


# ---------- MODULE 4: MOCK TESTS & AI INTERVIEW PREPARATION ----------

class JDAnalysis(Base):
    __tablename__ = "jd_analyses"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    job_application_id = Column(Integer, ForeignKey("job_applications.id", ondelete="SET NULL"), nullable=True)
    company_name = Column(String(255), default="")
    role_title = Column(String(255), nullable=False)
    raw_jd_text = Column(Text, nullable=False)
    required_skills_json = Column(JSON, default=list)
    aptitude_areas_json = Column(JSON, default=list)
    responsibilities_json = Column(JSON, default=list)
    interview_topics_json = Column(JSON, default=list)
    created_at = Column(DateTime(timezone=True), default=utcnow)


class MockTest(Base):
    __tablename__ = "mock_tests"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    jd_analysis_id = Column(Integer, ForeignKey("jd_analyses.id", ondelete="CASCADE"), nullable=False)
    job_application_id = Column(Integer, ForeignKey("job_applications.id", ondelete="SET NULL"), nullable=True)
    title = Column(String(255), nullable=False)
    difficulty = Column(String(32), default="medium")  # easy, medium, hard
    is_timed = Column(Boolean, default=True)
    duration_minutes = Column(Integer, default=30)
    status = Column(String(32), default="in_progress")  # in_progress, submitted
    total_score = Column(Float, default=0.0)
    max_score = Column(Float, default=0.0)
    percentage = Column(Float, default=0.0)
    topic_scores_json = Column(JSON, default=dict)
    started_at = Column(DateTime(timezone=True), default=utcnow)
    submitted_at = Column(DateTime(timezone=True), nullable=True)

    questions = relationship("MockTestQuestion", back_populates="mock_test", cascade="all, delete-orphan")


class MockTestQuestion(Base):
    __tablename__ = "mock_test_questions"

    id = Column(Integer, primary_key=True, index=True)
    mock_test_id = Column(Integer, ForeignKey("mock_tests.id", ondelete="CASCADE"), index=True, nullable=False)
    order_index = Column(Integer, default=1)
    question_type = Column(String(32), nullable=False)  # mcq, aptitude, logical, coding, technical, scenario
    topic = Column(String(128), nullable=False)
    prompt = Column(Text, nullable=False)
    options_json = Column(JSON, default=list)
    correct_answer = Column(Text, nullable=False)
    explanation = Column(Text, nullable=False)
    rubric_json = Column(JSON, default=dict)
    max_points = Column(Float, default=10.0)
    validation_status = Column(String(32), default="validated")  # validated, rejected
    student_answer = Column(Text, default="")
    is_correct = Column(Boolean, nullable=True)
    score_awarded = Column(Float, default=0.0)
    ai_feedback = Column(Text, default="")

    mock_test = relationship("MockTest", back_populates="questions")


class MicroDrillAttempt(Base):
    __tablename__ = "micro_drill_attempts"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    drill_date = Column(String(16), index=True, nullable=False)  # YYYY-MM-DD
    score = Column(Float, default=0.0)
    max_score = Column(Float, default=30.0)
    topics_json = Column(JSON, default=list)
    completed_at = Column(DateTime(timezone=True), default=utcnow)


class PublicReadinessProfile(Base):
    __tablename__ = "public_readiness_profiles"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    slug = Column(String(96), unique=True, index=True, nullable=False)
    is_public = Column(Boolean, default=False)
    headline = Column(String(255), default="")
    bio = Column(Text, default="")
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class JobOfferComparison(Base):
    __tablename__ = "job_offer_comparisons"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    company_name = Column(String(255), nullable=False)
    role_title = Column(String(255), nullable=False)
    base_salary = Column(Float, default=0.0)
    bonus = Column(Float, default=0.0)
    equity_annual = Column(Float, default=0.0)
    cost_of_living_index = Column(Float, default=100.0)  # 100 = baseline
    skill_growth_score = Column(Integer, default=7)  # 1-10
    remote_mode = Column(String(32), default="hybrid")  # remote, hybrid, onsite
    total_comp = Column(Float, default=0.0)
    real_purchasing_power = Column(Float, default=0.0)
    overall_score = Column(Float, default=0.0)
    created_at = Column(DateTime(timezone=True), default=utcnow)


class Flashcard(Base):
    __tablename__ = "flashcards"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    topic = Column(String(128), nullable=False)
    front_prompt = Column(Text, nullable=False)
    back_answer = Column(Text, nullable=False)
    source = Column(String(64), default="mistake")  # mistake, interview, curated
    interval_days = Column(Integer, default=0)
    repetitions = Column(Integer, default=0)
    last_rating = Column(String(16), default="new")  # new, again, good, easy
    due_at = Column(DateTime(timezone=True), default=utcnow)
    created_at = Column(DateTime(timezone=True), default=utcnow)


class InterviewLoop(Base):
    __tablename__ = "interview_loops"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    company_name = Column(String(255), default="")
    role_title = Column(String(255), nullable=False)
    job_description = Column(Text, default="")
    round_session_ids_json = Column(JSON, default=list)  # [hr_id, technical_id, system_design_or_behavioral_id]
    current_round = Column(Integer, default=1)
    status = Column(String(32), default="active")  # active, completed
    combined_score = Column(Float, default=0.0)
    verdict = Column(String(64), default="In Progress")  # Hire, Lean Hire, Prep More
    created_at = Column(DateTime(timezone=True), default=utcnow)
    completed_at = Column(DateTime(timezone=True), nullable=True)


class OutreachFollowUp(Base):
    __tablename__ = "outreach_followups"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    company_name = Column(String(255), nullable=False)
    role_title = Column(String(255), nullable=False)
    contact_name = Column(String(255), default="")
    channel = Column(String(32), default="linkedin")  # linkedin, email
    stage = Column(String(32), default="day0")  # day0, day4, day10, replied
    next_follow_up_date = Column(String(16), default="")
    template_message = Column(Text, default="")
    status = Column(String(32), default="pending")  # pending, sent, replied
    created_at = Column(DateTime(timezone=True), default=utcnow)


class TelemetryEvent(Base):
    __tablename__ = "telemetry_events"

    id = Column(Integer, primary_key=True, index=True)
    category = Column(String(32), index=True, nullable=False)  # http, ai, notion
    name = Column(String(128), index=True, nullable=False)
    status = Column(String(16), index=True, default="ok")  # ok, error
    status_code = Column(Integer, default=200)
    latency_ms = Column(Float, default=0.0)
    error_message = Column(Text, default="")
    request_id = Column(String(64), default="")
    user_id = Column(Integer, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)


class InterviewSession(Base):
    __tablename__ = "interview_sessions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    jd_analysis_id = Column(Integer, ForeignKey("jd_analyses.id", ondelete="CASCADE"), nullable=False)
    job_application_id = Column(Integer, ForeignKey("job_applications.id", ondelete="SET NULL"), nullable=True)
    mode = Column(String(32), default="technical")  # hr, technical, behavioral, managerial
    company_name = Column(String(255), default="")
    role_title = Column(String(255), nullable=False)
    status = Column(String(32), default="active")  # active, completed
    current_question_index = Column(Integer, default=1)
    max_questions = Column(Integer, default=5)
    overall_score = Column(Float, default=0.0)
    rubric_breakdown_json = Column(JSON, default=dict)
    weak_areas_json = Column(JSON, default=list)
    recommendations_json = Column(JSON, default=list)
    started_at = Column(DateTime(timezone=True), default=utcnow)
    completed_at = Column(DateTime(timezone=True), nullable=True)

    turns = relationship("InterviewTurn", back_populates="session", cascade="all, delete-orphan")


class InterviewTurn(Base):
    __tablename__ = "interview_turns"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("interview_sessions.id", ondelete="CASCADE"), index=True, nullable=False)
    turn_number = Column(Integer, default=1)
    is_follow_up = Column(Boolean, default=False)
    parent_turn_id = Column(Integer, nullable=True)
    topic = Column(String(128), default="General")
    question_text = Column(Text, nullable=False)
    answer_text = Column(Text, default="")
    input_mode = Column(String(16), default="text")  # text, voice
    speech_metrics_json = Column(JSON, default=dict)
    scores_json = Column(JSON, default=dict)
    overall_turn_score = Column(Float, default=0.0)
    feedback_text = Column(Text, default="")
    sample_improved_answer = Column(Text, default="")
    practice_suggestions_json = Column(JSON, default=list)
    created_at = Column(DateTime(timezone=True), default=utcnow)
    answered_at = Column(DateTime(timezone=True), nullable=True)

    session = relationship("InterviewSession", back_populates="turns")


# ---------- MODULE 2: NOTION CAREER PROGRESS INTEGRATION ----------

class NotionConnection(Base):
    __tablename__ = "notion_connections"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    encrypted_access_token = Column(Text, nullable=False)
    workspace_id = Column(String(255), default="")
    workspace_name = Column(String(255), default="")
    bot_id = Column(String(255), default="")
    parent_page_id = Column(String(255), default="")
    parent_page_title = Column(String(255), default="")
    root_report_page_id = Column(String(255), default="")
    auto_sync_enabled = Column(Boolean, default=True)
    last_synced_at = Column(DateTime(timezone=True), nullable=True)
    sync_status = Column(String(32), default="idle")  # idle, syncing, succeeded, failed
    last_error = Column(Text, default="")
    connected_at = Column(DateTime(timezone=True), default=utcnow)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    user = relationship("User", back_populates="notion_connection")


class NotionSyncMapping(Base):
    __tablename__ = "notion_sync_mappings"
    __table_args__ = (UniqueConstraint("user_id", "entity_type", "entity_key", name="uq_notion_entity"),)

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    entity_type = Column(String(64), nullable=False)
    entity_key = Column(String(255), nullable=False)
    notion_page_id = Column(String(255), nullable=False)
    content_hash = Column(String(128), default="")
    last_synced_at = Column(DateTime(timezone=True), default=utcnow)


class NotionSyncJob(Base):
    __tablename__ = "notion_sync_jobs"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    trigger_type = Column(String(32), default="manual")  # manual, auto, retry
    status = Column(String(32), default="queued")  # queued, running, succeeded, failed
    retry_count = Column(Integer, default=0)
    max_retries = Column(Integer, default=3)
    next_retry_at = Column(DateTime(timezone=True), nullable=True)
    error_message = Column(Text, default="")
    details_json = Column(JSON, default=dict)
    created_at = Column(DateTime(timezone=True), default=utcnow)
    finished_at = Column(DateTime(timezone=True), nullable=True)
