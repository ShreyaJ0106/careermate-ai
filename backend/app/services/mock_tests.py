import json
import re
import sqlite3
import subprocess
import sys
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from ..models import JDAnalysis, JobApplication, MockTest, MockTestQuestion
from .ai_client import call_llm_json
from .skill_hub import ROLE_SKILL_MAP, extract_skills_from_text

VALID_QUESTION_TYPES = {"mcq", "aptitude", "logical", "coding", "technical", "scenario"}
OBJECTIVE_TYPES = {"mcq", "aptitude", "logical"}

CURATED_QUESTION_BANK: List[Dict[str, Any]] = [
    # MCQ
    {
        "question_type": "mcq",
        "topic": "Python",
        "difficulty": "easy",
        "prompt": "Which HTTP status code best indicates a newly created resource after a successful POST request?",
        "options": ["200 OK", "201 Created", "204 No Content", "409 Conflict"],
        "correct_answer": "201 Created",
        "explanation": "201 Created explicitly indicates that one or more new resources were created.",
    },
    {
        "question_type": "mcq",
        "topic": "Backend Development",
        "difficulty": "medium",
        "prompt": "Why should OAuth access tokens for third-party APIs (like Notion) stay exclusively on the backend?",
        "options": [
            "Browsers cannot send JSON headers",
            "Exposing tokens in client JS risks XSS exfiltration and unauthorized workspace access",
            "FastAPI cannot validate CORS otherwise",
            "Tokens expire faster on React",
        ],
        "correct_answer": "Exposing tokens in client JS risks XSS exfiltration and unauthorized workspace access",
        "explanation": "Keeping OAuth tokens encrypted on the server prevents client-side theft and enforces least-privilege access.",
    },
    {
        "question_type": "mcq",
        "topic": "SQL & Data Analytics",
        "difficulty": "medium",
        "prompt": "Which SQL index strategy most improves a query filtering on `(user_id, created_at DESC)`?",
        "options": [
            "A composite B-tree index on `(user_id, created_at)`",
            "Removing primary keys",
            "Converting all columns to TEXT",
            "Using SELECT * instead of column lists",
        ],
        "correct_answer": "A composite B-tree index on `(user_id, created_at)`",
        "explanation": "A composite index matching the equality filter (`user_id`) and sort key (`created_at`) avoids full table scans and extra sorts.",
    },
    {
        "question_type": "mcq",
        "topic": "Web Development",
        "difficulty": "medium",
        "prompt": "In React, why should list items use stable unique IDs as `key` props instead of array indices when items can be reordered or deleted?",
        "options": [
            "Array indices cause syntax errors in JSX",
            "Stable keys prevent React from mis-associating component state and DOM nodes across updates",
            "Keys are required for CSS Grid layouts",
            "Stable keys encrypt props automatically",
        ],
        "correct_answer": "Stable keys prevent React from mis-associating component state and DOM nodes across updates",
        "explanation": "Index keys shift on insert/delete/reorder, leading to stale local state or unnecessary DOM mutations.",
    },
    {
        "question_type": "mcq",
        "topic": "Docker & DevOps",
        "difficulty": "hard",
        "prompt": "What is the main benefit of a multi-stage Dockerfile for a production service?",
        "options": [
            "It disables health checks to speed up startup",
            "It separates build toolchains from the minimal runtime image, shrinking image size and attack surface",
            "It runs multiple databases inside one PID",
            "It removes the need for environment variables",
        ],
        "correct_answer": "It separates build toolchains from the minimal runtime image, shrinking image size and attack surface",
        "explanation": "Multi-stage builds copy only compiled/runtime artifacts into the final image, excluding compilers and build caches.",
    },
    # Aptitude
    {
        "question_type": "aptitude",
        "topic": "Quantitative Aptitude",
        "difficulty": "easy",
        "prompt": "An API handles 240 requests per minute on average. After an optimization, latency drops so throughput increases by 25%. How many requests per minute does it handle now?",
        "options": ["265", "280", "300", "320"],
        "correct_answer": "300",
        "explanation": "240 * 1.25 = 300 requests per minute.",
    },
    {
        "question_type": "aptitude",
        "topic": "Quantitative Aptitude",
        "difficulty": "medium",
        "prompt": "Two background workers sync records to Notion. Worker A processes 100 records in 20 minutes and Worker B processes 100 records in 30 minutes. Working together, how many minutes will they take for 100 records?",
        "options": ["10 minutes", "12 minutes", "15 minutes", "25 minutes"],
        "correct_answer": "12 minutes",
        "explanation": "Combined rate = 1/20 + 1/30 = 5/60 = 1/12 job per minute, so 12 minutes.",
    },
    # Logical Reasoning
    {
        "question_type": "logical",
        "topic": "Logical Reasoning",
        "difficulty": "easy",
        "prompt": "All microservices in Cluster X pass health checks. Service Auth is deployed in Cluster X. Which conclusion MUST follow?",
        "options": [
            "Service Auth uses Python",
            "Service Auth passes health checks",
            "No services exist outside Cluster X",
            "Service Auth never restarts",
        ],
        "correct_answer": "Service Auth passes health checks",
        "explanation": "By universal instantiation (All A are B; x is A => x is B), Service Auth passes health checks.",
    },
    {
        "question_type": "logical",
        "topic": "Logical Reasoning",
        "difficulty": "medium",
        "prompt": "In a deployment pipeline, Build runs before Test, Test runs before Security Scan, and Deploy runs only after both Security Scan and DB Migration succeed. Which order is valid?",
        "options": [
            "Build -> Security Scan -> Test -> Deploy",
            "Build -> Test -> DB Migration -> Security Scan -> Deploy",
            "Test -> Build -> DB Migration -> Security Scan -> Deploy",
            "DB Migration -> Build -> Deploy -> Test",
        ],
        "correct_answer": "Build -> Test -> DB Migration -> Security Scan -> Deploy",
        "explanation": "Build precedes Test, Test precedes Security Scan, and Deploy comes after both Security Scan and DB Migration.",
    },
    # Coding
    {
        "question_type": "coding",
        "topic": "DSA",
        "difficulty": "medium",
        "prompt": "Write a Python function `two_sum(nums, target)` that returns the indices `[i, j]` of two numbers adding up to `target` in O(n) average time.",
        "options": [],
        "correct_answer": "def two_sum(nums, target):\n    seen = {}\n    for i, num in enumerate(nums):\n        need = target - num\n        if need in seen:\n            return [seen[need], i]\n        seen[num] = i\n    return []",
        "explanation": "A single-pass dictionary lookup avoids the O(n^2) nested loop. Time: O(n), Space: O(n).",
        "rubric_json": {
            "required_concepts": ["dict", "hash", "target -", "o(n)", "return"],
            "criteria": ["Correct algorithm using hash map/dict", "Handles single pass / O(n) time", "Passes unit test cases"],
            "starter_code": "def two_sum(nums, target):\n    # Return [i, j] indices where nums[i] + nums[j] == target\n    pass\n",
            "entry_point": "two_sum",
            "test_cases": [
                {"name": "Basic pair", "args": [[2, 7, 11, 15], 9], "expected": [0, 1]},
                {"name": "Middle pair", "args": [[3, 2, 4], 6], "expected": [1, 2]},
                {"name": "Duplicate values", "args": [[3, 3], 6], "expected": [0, 1]},
            ],
        },
    },
    {
        "question_type": "coding",
        "topic": "Python",
        "difficulty": "medium",
        "prompt": "Write a Python function `deduplicate_jobs(records)` that deduplicates a list of job dicts by `(company.lower(), role.lower())`, keeping the record with the largest `updated_at` integer/string.",
        "options": [],
        "correct_answer": "def deduplicate_jobs(records):\n    latest = {}\n    for rec in records:\n        key = (rec['company'].strip().lower(), rec['role'].strip().lower())\n        if key not in latest or rec['updated_at'] > latest[key]['updated_at']:\n            latest[key] = rec\n    return list(latest.values())",
        "explanation": "Keying by normalized composite tuple retains only the latest entry deterministically in O(n).",
        "rubric_json": {
            "required_concepts": ["dict", "key", "updated_at", "lower", "return"],
            "criteria": ["Composite key normalization", "Retains latest timestamp", "Passes unit test cases"],
            "starter_code": "def deduplicate_jobs(records):\n    # Each record has {'company': str, 'role': str, 'updated_at': int}\n    pass\n",
            "entry_point": "deduplicate_jobs",
            "test_cases": [
                {
                    "name": "Keeps latest duplicate",
                    "args": [[
                        {"company": "Stripe", "role": "Backend", "updated_at": 10},
                        {"company": "stripe", "role": "backend", "updated_at": 25},
                        {"company": "Vercel", "role": "Frontend", "updated_at": 15},
                    ]],
                    "expected": [
                        {"company": "stripe", "role": "backend", "updated_at": 25},
                        {"company": "Vercel", "role": "Frontend", "updated_at": 15},
                    ],
                },
            ],
        },
    },
    {
        "question_type": "coding",
        "topic": "SQL & Data Analytics",
        "difficulty": "medium",
        "prompt": "Write a SQL SELECT query against table `applications(id, company, role, match_score, status)` to return `company, role, match_score` for applications with `match_score >= 70`, ordered by `match_score DESC`.",
        "options": [],
        "correct_answer": "SELECT company, role, match_score FROM applications WHERE match_score >= 70 ORDER BY match_score DESC;",
        "explanation": "Filtering with WHERE before ORDER BY DESC returns qualifying roles ranked highest-first.",
        "rubric_json": {
            "language": "sql",
            "required_concepts": ["select", "from applications", "where", "order by"],
            "criteria": ["Filters match_score >= 70", "Orders descending", "Selects required columns"],
            "starter_code": "SELECT company, role, match_score\nFROM applications\nWHERE match_score >= 70\nORDER BY match_score DESC;\n",
            "seed_sql": (
                "CREATE TABLE applications (id INTEGER PRIMARY KEY, company TEXT, role TEXT, match_score REAL, status TEXT);"
                "INSERT INTO applications VALUES (1, 'Stripe', 'Backend', 88, 'applied');"
                "INSERT INTO applications VALUES (2, 'Vercel', 'Frontend', 62, 'saved');"
                "INSERT INTO applications VALUES (3, 'Cloudflare', 'Systems', 91, 'interviewing');"
            ),
            "expected_rows": [["Cloudflare", "Systems", 91.0], ["Stripe", "Backend", 88.0]],
        },
    },
    {
        "question_type": "coding",
        "topic": "Web Development",
        "difficulty": "easy",
        "prompt": "Write a JavaScript function `twoSum(nums, target)` that returns the indices `[i, j]` of two elements summing to `target`.",
        "options": [],
        "correct_answer": "function twoSum(nums, target) {\n  const seen = new Map();\n  for (let i = 0; i < nums.length; i++) {\n    const need = target - nums[i];\n    if (seen.has(need)) return [seen.get(need), i];\n    seen.set(nums[i], i);\n  }\n  return [];\n}",
        "explanation": "A Map stores previously seen values and indices for O(n) single-pass lookup.",
        "rubric_json": {
            "language": "javascript",
            "required_concepts": ["function", "map", "return"],
            "criteria": ["Uses Map/object lookup", "Returns correct index pair"],
            "starter_code": "function twoSum(nums, target) {\n  // Return [i, j] indices where nums[i] + nums[j] === target\n}\n",
            "entry_point": "twoSum",
            "test_cases": [
                {"name": "JS basic pair", "args": [[2, 7, 11, 15], 9], "expected": [0, 1]},
                {"name": "JS middle pair", "args": [[3, 2, 4], 6], "expected": [1, 2]},
            ],
        },
    },
    # Technical Open-Ended
    {
        "question_type": "technical",
        "topic": "Backend Development",
        "difficulty": "medium",
        "prompt": "How would you design background sync with retries so that a temporary third-party API outage (e.g., Notion 503) never loses user progress?",
        "options": [],
        "correct_answer": "Persist progress in the primary database first, enqueue an idempotent sync job with content hashes/entity IDs, and retry transient failures with exponential backoff.",
        "explanation": "Decoupling primary persistence from external sync via an idempotent job queue preserves data integrity.",
        "rubric_json": {
            "required_concepts": ["primary", "queue", "retry", "backoff", "idempoten", "hash"],
            "criteria": ["Primary DB written first", "Background job / retry with backoff", "Idempotency / duplicate prevention"],
        },
    },
    # Role-Specific Scenario
    {
        "question_type": "scenario",
        "topic": "Role Scenario",
        "difficulty": "hard",
        "prompt": "You are onboarding onto a team where an AI-generated feature occasionally returns malformed JSON or hallucinated links. Describe the guardrails you would put in place before showing outputs to students.",
        "options": [],
        "correct_answer": "Validate AI outputs against a strict Pydantic/JSON schema, verify URLs against an allowlist or curated catalog, provide deterministic fallbacks on validation failure, and log rejections for monitoring.",
        "explanation": "Schema validation + link allowlisting + deterministic fallback prevents broken UI and fabricated links.",
        "rubric_json": {
            "required_concepts": ["schema", "validat", "fallback", "allowlist", "verify", "log"],
            "criteria": ["Strict schema validation", "Link/content verification", "Graceful fallback handling"],
        },
    },
]


def analyze_job_description(
    db: Session,
    user_id: int,
    job_application_id: Optional[int] = None,
    company_name: str = "",
    role_title: str = "",
    job_description: Optional[str] = None,
) -> JDAnalysis:
    eff_company = company_name or ""
    eff_role = role_title or "Software Engineer"
    eff_jd = job_description or ""

    if job_application_id:
        job = (
            db.query(JobApplication)
            .filter(JobApplication.id == job_application_id, JobApplication.user_id == user_id)
            .first()
        )
        if not job:
            raise ValueError("Job application not found")
        eff_company = eff_company or job.company_name
        eff_role = job.role_title or eff_role
        eff_jd = eff_jd or job.job_description or f"Role: {job.role_title}. Skills: {', '.join(job.required_skills_json or [])}"

    if not eff_jd.strip():
        eff_jd = f"Target role: {eff_role}."

    extracted_skills = extract_skills_from_text(f"{eff_role}\n{eff_jd}")
    if not extracted_skills:
        for role_key, mapped in ROLE_SKILL_MAP.items():
            if role_key in eff_role.lower():
                extracted_skills = list(mapped)
                break
    if not extracted_skills:
        extracted_skills = ["Python", "Backend Development", "DSA", "SQL & Data Analytics"]

    aptitude_areas = ["Quantitative Aptitude", "Logical Reasoning", "Debugging & Edge-Case Analysis"]
    responsibilities = []
    for line in eff_jd.splitlines():
        cleaned = line.strip(" -*\t")
        if len(cleaned) > 20 and any(
            v in cleaned.lower()
            for v in ("build", "design", "develop", "implement", "optimize", "collaborate", "test", "deploy", "manage")
        ):
            responsibilities.append(cleaned)
    if not responsibilities:
        responsibilities = [
            f"Design and build reliable features for {eff_role}",
            "Write maintainable, tested code and collaborate across engineering and product",
            "Analyze performance bottlenecks and debug production issues",
        ]

    interview_topics = list(dict.fromkeys(extracted_skills + ["System & API Design", "Behavioral STAR Scenarios", "Problem Solving"]))

    analysis = JDAnalysis(
        user_id=user_id,
        job_application_id=job_application_id,
        company_name=eff_company,
        role_title=eff_role,
        raw_jd_text=eff_jd,
        required_skills_json=extracted_skills,
        aptitude_areas_json=aptitude_areas,
        responsibilities_json=responsibilities[:6],
        interview_topics_json=interview_topics[:8],
    )
    db.add(analysis)
    db.commit()
    db.refresh(analysis)
    return analysis


def validate_generated_question(item: Dict[str, Any]) -> bool:
    """Strict validation gate before any AI-generated or curated question reaches students."""
    q_type = str(item.get("question_type", "")).lower().strip()
    if q_type not in VALID_QUESTION_TYPES:
        return False
    prompt = str(item.get("prompt", "")).strip()
    correct = str(item.get("correct_answer", "")).strip()
    explanation = str(item.get("explanation", "")).strip()
    if len(prompt) < 12 or not correct or not explanation:
        return False

    if q_type in OBJECTIVE_TYPES:
        options = item.get("options") or []
        if not isinstance(options, list) or len(options) < 3:
            return False
        cleaned_opts = [str(o).strip() for o in options if str(o).strip()]
        if len(set(cleaned_opts)) < 3:
            return False
        if correct not in cleaned_opts:
            return False
    return True


async def generate_mock_test(
    db: Session,
    user_id: int,
    jd_analysis_id: Optional[int] = None,
    job_application_id: Optional[int] = None,
    role_title: Optional[str] = None,
    job_description: Optional[str] = None,
    difficulty: str = "medium",
    is_timed: bool = True,
    duration_minutes: int = 30,
    question_count: int = 8,
    question_types: Optional[List[str]] = None,
) -> MockTest:
    if jd_analysis_id:
        jd = db.query(JDAnalysis).filter(JDAnalysis.id == jd_analysis_id, JDAnalysis.user_id == user_id).first()
        if not jd:
            raise ValueError("JD analysis not found")
    else:
        jd = analyze_job_description(
            db=db,
            user_id=user_id,
            job_application_id=job_application_id,
            role_title=role_title or "Software Developer",
            job_description=job_description,
        )

    allowed_types = [t for t in (question_types or list(VALID_QUESTION_TYPES)) if t in VALID_QUESTION_TYPES]
    if not allowed_types:
        allowed_types = list(VALID_QUESTION_TYPES)

    # Optional backend-only AI generation with strict schema validation
    validated_pool: List[Dict[str, Any]] = []
    ai_data = await call_llm_json(
        system_prompt=(
            "Generate validated mock test questions as JSON `{ \"questions\": [...] }`. "
            "Each item must include question_type (mcq|aptitude|logical|coding|technical|scenario), "
            "topic, prompt, options (4 unique options for mcq/aptitude/logical; [] otherwise), "
            "correct_answer (must match one option verbatim for objective types), explanation, and rubric_json."
        ),
        user_prompt=(
            f"Role: {jd.role_title}\nSkills: {jd.required_skills_json}\n"
            f"Difficulty: {difficulty}\nCount: {question_count}\nTypes: {allowed_types}"
        ),
    )
    if ai_data and isinstance(ai_data.get("questions"), list):
        for candidate in ai_data["questions"]:
            if isinstance(candidate, dict) and validate_generated_question(candidate):
                if candidate.get("question_type") in allowed_types:
                    validated_pool.append(candidate)

    # Fill remainder from curated validated bank prioritized by JD skills + selected types
    target_skills_lower = {s.lower() for s in (jd.required_skills_json or [])}
    curated_candidates = [
        q for q in CURATED_QUESTION_BANK if q["question_type"] in allowed_types and validate_generated_question(q)
    ]
    curated_candidates.sort(
        key=lambda q: (
            0 if q["topic"].lower() in target_skills_lower else 1,
            0 if q.get("difficulty") == difficulty else 1,
        )
    )

    # Ensure variety across requested question_types
    selected: List[Dict[str, Any]] = list(validated_pool[:question_count])
    used_prompts = {q["prompt"] for q in selected}

    for qtype in allowed_types:
        if len(selected) >= question_count:
            break
        for q in curated_candidates:
            if q["question_type"] == qtype and q["prompt"] not in used_prompts:
                selected.append(q)
                used_prompts.add(q["prompt"])
                break

    for q in curated_candidates:
        if len(selected) >= question_count:
            break
        if q["prompt"] not in used_prompts:
            selected.append(q)
            used_prompts.add(q["prompt"])

    # If user requested more questions than unique bank entries, synthesize topic-bound validated items
    idx_extra = 0
    while len(selected) < question_count and jd.required_skills_json:
        skill = jd.required_skills_json[idx_extra % len(jd.required_skills_json)]
        idx_extra += 1
        synth = {
            "question_type": allowed_types[idx_extra % len(allowed_types)],
            "topic": skill,
            "prompt": f"[{jd.role_title}] Explain a real-world trade-off or debugging workflow when working with {skill} ({difficulty} level #{idx_extra}).",
            "options": [],
            "correct_answer": f"Identify constraints, test edge cases, benchmark bottlenecks, and verify changes for {skill}.",
            "explanation": f"Demonstrating structured trade-off analysis for {skill} reflects production readiness.",
            "rubric_json": {
                "required_concepts": ["trade-off", "test", "edge", "performance", "verify"],
                "criteria": ["Identifies real constraints", "Mentions testing/verification"],
            },
        }
        if synth["question_type"] in OBJECTIVE_TYPES:
            synth["options"] = [
                f"Measure baseline metrics, isolate edge cases, and add automated tests for {skill}",
                "Skip testing and deploy directly to production",
                "Duplicate business logic across every endpoint",
                "Ignore latency or error logs completely",
            ]
            synth["correct_answer"] = synth["options"][0]
        if validate_generated_question(synth) and synth["prompt"] not in used_prompts:
            selected.append(synth)
            used_prompts.add(synth["prompt"])

    max_score = sum(10.0 for _ in selected)
    test = MockTest(
        user_id=user_id,
        jd_analysis_id=jd.id,
        job_application_id=jd.job_application_id,
        title=f"{jd.role_title} Mock Assessment ({difficulty.title()})",
        difficulty=difficulty,
        is_timed=is_timed,
        duration_minutes=duration_minutes,
        status="in_progress",
        max_score=max_score,
    )
    db.add(test)
    db.flush()

    for idx, q in enumerate(selected, start=1):
        db.add(
            MockTestQuestion(
                mock_test_id=test.id,
                order_index=idx,
                question_type=q["question_type"],
                topic=q["topic"],
                prompt=q["prompt"],
                options_json=q.get("options") or [],
                correct_answer=q["correct_answer"],
                explanation=q["explanation"],
                rubric_json=q.get("rubric_json") or {},
                max_points=10.0,
                validation_status="validated",
            )
        )
    db.commit()
    db.refresh(test)
    return test


def serialize_mock_test(test: MockTest, include_answers: bool = False) -> Dict[str, Any]:
    show_solutions = include_answers or test.status == "submitted"
    questions_out = []
    for q in sorted(test.questions, key=lambda x: x.order_index):
        row: Dict[str, Any] = {
            "id": q.id,
            "order_index": q.order_index,
            "question_type": q.question_type,
            "topic": q.topic,
            "prompt": q.prompt,
            "options": q.options_json or [],
            "max_points": q.max_points,
            "rubric": q.rubric_json or {},
            "validation_status": q.validation_status,
        }
        if show_solutions:
            row.update(
                {
                    "student_answer": q.student_answer,
                    "correct_answer": q.correct_answer,
                    "explanation": q.explanation,
                    "is_correct": q.is_correct,
                    "score_awarded": q.score_awarded,
                    "ai_feedback": q.ai_feedback,
                }
            )
        questions_out.append(row)

    return {
        "id": test.id,
        "jd_analysis_id": test.jd_analysis_id,
        "job_application_id": test.job_application_id,
        "title": test.title,
        "difficulty": test.difficulty,
        "is_timed": test.is_timed,
        "duration_minutes": test.duration_minutes,
        "status": test.status,
        "total_score": test.total_score,
        "max_score": test.max_score,
        "percentage": test.percentage,
        "topic_scores": test.topic_scores_json or {},
        "started_at": test.started_at.isoformat() if test.started_at else None,
        "submitted_at": test.submitted_at.isoformat() if test.submitted_at else None,
        "questions": questions_out,
    }


def run_sql_coding_solution(sql_query: str, rubric: Dict[str, Any]) -> Dict[str, Any]:
    """Execute read-only SQL SELECT query in an isolated in-memory SQLite database."""
    seed_sql = rubric.get("seed_sql", "")
    expected_rows = rubric.get("expected_rows", [])
    cleaned = (sql_query or "").strip().rstrip(";")
    low = cleaned.lower()
    if not (low.startswith("select") or low.startswith("with")):
        return {"passed_count": 0, "total_count": 1, "results": [{"name": "SQL read-only check", "passed": False, "error": "Only SELECT / WITH queries are allowed."}]}
    blocked = ("drop ", "delete ", "update ", "insert ", "alter ", "attach ", "pragma ", ";")
    if any(b in low for b in blocked):
        return {"passed_count": 0, "total_count": 1, "results": [{"name": "SQL safety check", "passed": False, "error": "Mutating or multi-statement SQL is blocked."}]}

    conn = sqlite3.connect(":memory:")
    try:
        conn.executescript(seed_sql)
        cur = conn.execute(cleaned)
        actual_rows = [list(r) for r in cur.fetchall()]
        passed = actual_rows == expected_rows
        return {
            "passed_count": 1 if passed else 0,
            "total_count": 1,
            "results": [
                {
                    "name": "Query result rows",
                    "passed": passed,
                    "expected": expected_rows,
                    "actual": actual_rows,
                    "error": None,
                }
            ],
        }
    except Exception as exc:
        return {"passed_count": 0, "total_count": 1, "results": [{"name": "SQL execution", "passed": False, "error": str(exc)}]}
    finally:
        conn.close()


def run_js_coding_solution(code: str, rubric: Dict[str, Any]) -> Dict[str, Any]:
    """Execute student JavaScript function in an isolated Node.js subprocess."""
    entry_point = rubric.get("entry_point")
    test_cases = rubric.get("test_cases") or []
    lowered = (code or "").lower()
    if any(b in lowered for b in ("require(", "child_process", "process.", "fs.", "fetch(", "eval(")):
        return {"passed_count": 0, "total_count": len(test_cases), "results": [{"name": "Security check", "passed": False, "error": "Restricted API used."}]}

    harness = (
        f"{code}\n"
        f"const _fn = typeof {entry_point} === 'function' ? {entry_point} : null;\n"
        f"const _cases = {json.dumps(test_cases)};\n"
        "const _out = _cases.map((c) => {\n"
        "  try {\n"
        "    if (!_fn) throw new Error('Function not defined');\n"
        "    const actual = _fn(...c.args);\n"
        "    const passed = JSON.stringify(actual) === JSON.stringify(c.expected);\n"
        "    return { name: c.name, passed, expected: c.expected, actual, error: null };\n"
        "  } catch (e) {\n"
        "    return { name: c.name, passed: false, expected: c.expected, actual: null, error: String(e) };\n"
        "  }\n"
        "});\n"
        "console.log(JSON.stringify(_out));\n"
    )
    try:
        proc = subprocess.run(["node", "-e", harness], capture_output=True, text=True, timeout=2.5)
        if proc.returncode != 0:
            return {"passed_count": 0, "total_count": len(test_cases), "results": [{"name": "JS runtime", "passed": False, "error": (proc.stderr or "Execution error").strip()[:300]}]}
        results = json.loads(proc.stdout.strip())
        passed_count = sum(1 for r in results if r.get("passed"))
        return {"passed_count": passed_count, "total_count": len(test_cases), "results": results}
    except subprocess.TimeoutExpired:
        return {"passed_count": 0, "total_count": len(test_cases), "results": [{"name": "Timeout", "passed": False, "error": "Execution exceeded 2.5s limit."}]}
    except FileNotFoundError:
        return {"passed_count": 0, "total_count": len(test_cases), "results": [{"name": "Node runtime", "passed": False, "error": "Node.js binary unavailable."}]}


def run_coding_solution(code: str, rubric: Dict[str, Any]) -> Dict[str, Any]:
    lang = (rubric.get("language") or "python").lower()
    if lang == "sql":
        return run_sql_coding_solution(code, rubric)
    if lang == "javascript":
        return run_js_coding_solution(code, rubric)
    return run_python_coding_solution(code, rubric)


def run_python_coding_solution(code: str, rubric: Dict[str, Any]) -> Dict[str, Any]:
    """Execute student Python function against structured test cases in an isolated subprocess."""
    entry_point = rubric.get("entry_point")
    test_cases = rubric.get("test_cases") or []
    if not entry_point or not test_cases:
        raise ValueError("This question does not have runnable unit test cases.")

    lowered = code.lower()
    blocked = ("import os", "import sys", "import subprocess", "import socket", "import shutil", "__import__", "open(", "eval(", "exec(")
    if any(b in lowered for b in blocked):
        return {
            "passed_count": 0,
            "total_count": len(test_cases),
            "results": [{"name": "Security check", "passed": False, "error": "Restricted builtin/import used."}],
        }

    harness = (
        "import json\n"
        + code
        + "\n"
        + f"_fn = locals().get({json.dumps(entry_point)})\n"
        + f"_cases = json.loads({json.dumps(json.dumps(test_cases))})\n"
        + "_out = []\n"
        + "for _c in _cases:\n"
        + "    try:\n"
        + "        if _fn is None:\n"
        + f"            raise NameError('Function {entry_point} not defined')\n"
        + "        _res = _fn(*_c['args'])\n"
        + "        _out.append({'name': _c['name'], 'passed': _res == _c['expected'], 'expected': _c['expected'], 'actual': _res, 'error': None})\n"
        + "    except Exception as _exc:\n"
        + "        _out.append({'name': _c['name'], 'passed': False, 'expected': _c['expected'], 'actual': None, 'error': str(_exc)})\n"
        + "print(json.dumps(_out))\n"
    )
    try:
        proc = subprocess.run(
            [sys.executable, "-I", "-c", harness],
            capture_output=True,
            text=True,
            timeout=2.5,
        )
        if proc.returncode != 0:
            return {
                "passed_count": 0,
                "total_count": len(test_cases),
                "results": [{"name": "Runtime", "passed": False, "error": (proc.stderr or "Execution error").strip()[:300]}],
            }
        results = json.loads(proc.stdout.strip())
        passed_count = sum(1 for r in results if r.get("passed"))
        return {"passed_count": passed_count, "total_count": len(test_cases), "results": results}
    except subprocess.TimeoutExpired:
        return {
            "passed_count": 0,
            "total_count": len(test_cases),
            "results": [{"name": "Timeout", "passed": False, "error": "Code execution exceeded 2.5s limit."}],
        }


def _evaluate_subjective_answer(question: MockTestQuestion, student_answer: str) -> Dict[str, Any]:
    cleaned = student_answer.strip()
    if not cleaned:
        return {"score": 0.0, "is_correct": False, "feedback": "No answer provided."}

    rubric = question.rubric_json or {}
    if question.question_type == "coding" and (rubric.get("test_cases") or rubric.get("language") == "sql"):
        lang = (rubric.get("language") or "python").lower()
        should_run = (
            (lang == "sql" and ("select" in cleaned.lower() or "with" in cleaned.lower()))
            or (lang == "javascript" and f"function {rubric.get('entry_point')}" in cleaned)
            or (lang == "python" and f"def {rubric.get('entry_point')}" in cleaned)
        )
        if should_run:
            exec_res = run_coding_solution(cleaned, rubric)
            total = max(1, exec_res["total_count"])
            passed = exec_res["passed_count"]
            score = round((passed / total) * question.max_points, 1)
            return {
                "score": score,
                "is_correct": passed == total,
                "feedback": f"Live {lang.upper()} test execution: {passed}/{total} test case(s) passed.",
            }

    concepts = [str(c).lower() for c in rubric.get("required_concepts", [])]
    lowered = cleaned.lower()

    matched = [c for c in concepts if c in lowered]
    word_count = len(re.findall(r"\w+", cleaned))

    if concepts:
        concept_ratio = len(matched) / len(concepts)
    else:
        concept_ratio = 0.7 if word_count >= 20 else 0.35

    length_bonus = 0.2 if word_count >= 18 else (0.1 if word_count >= 8 else 0.0)
    raw_ratio = min(1.0, round(concept_ratio * 0.8 + length_bonus, 2))
    score = round(raw_ratio * question.max_points, 1)
    passed = raw_ratio >= 0.6

    missing = [c for c in concepts if c not in matched]
    feedback_parts = [f"Rubric match: {len(matched)}/{len(concepts) or 1} key concepts covered."]
    if missing:
        feedback_parts.append(f"Consider explicitly addressing: {', '.join(missing[:3])}.")
    else:
        feedback_parts.append("Strong coverage of core engineering concepts.")

    return {"score": score, "is_correct": passed, "feedback": " ".join(feedback_parts)}


def grade_mock_test(db: Session, user_id: int, test_id: int, answers: Dict[str, str]) -> Dict[str, Any]:
    test = db.query(MockTest).filter(MockTest.id == test_id, MockTest.user_id == user_id).first()
    if not test:
        raise ValueError("Mock test not found")

    total_awarded = 0.0
    max_total = 0.0
    topic_earned: Dict[str, float] = defaultdict(float)
    topic_possible: Dict[str, float] = defaultdict(float)

    for q in test.questions:
        ans = str(answers.get(str(q.id), "")).strip()
        q.student_answer = ans
        max_total += q.max_points
        topic_possible[q.topic] += q.max_points

        if q.question_type in OBJECTIVE_TYPES:
            is_right = ans == q.correct_answer.strip()
            score = q.max_points if is_right else 0.0
            q.is_correct = is_right
            q.score_awarded = score
            q.ai_feedback = "Correct!" if is_right else f"Incorrect. Expected: {q.correct_answer}"
        else:
            eval_res = _evaluate_subjective_answer(q, ans)
            q.is_correct = eval_res["is_correct"]
            q.score_awarded = eval_res["score"]
            q.ai_feedback = eval_res["feedback"]

        total_awarded += q.score_awarded
        topic_earned[q.topic] += q.score_awarded

    topic_scores = {
        topic: {
            "earned": round(topic_earned[topic], 1),
            "possible": round(topic_possible[topic], 1),
            "percentage": round((topic_earned[topic] / topic_possible[topic]) * 100.0, 1)
            if topic_possible[topic]
            else 0.0,
        }
        for topic in topic_possible
    }

    test.total_score = round(total_awarded, 1)
    test.max_score = round(max_total, 1)
    test.percentage = round((total_awarded / max_total) * 100.0, 1) if max_total else 0.0
    test.topic_scores_json = topic_scores
    test.status = "submitted"
    test.submitted_at = datetime.now(timezone.utc)

    db.commit()
    db.refresh(test)
    return serialize_mock_test(test, include_answers=True)
