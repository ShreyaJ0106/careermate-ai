import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from urllib.parse import quote_plus, urlparse

import httpx
from sqlalchemy.orm import Session

from ..models import (
    CuratedResource,
    JobApplication,
    PracticalExerciseProgress,
    ResourceProgress,
    SkillAssessment,
    SkillCatalog,
    StudentProfile,
    StudentSkill,
)


def _yt_search(query: str) -> str:
    return f"https://www.youtube.com/results?search_query={quote_plus(query)}"


# Verified official channel URLs + deterministic YouTube search URLs (never invented video IDs)
CURATED_SKILL_SEED: List[Dict[str, Any]] = [
    {
        "name": "Python",
        "slug": "python",
        "category": "Programming",
        "description": "Core Python syntax, OOP, virtual environments, testing, and automation.",
        "resources": [
            {
                "educator_name": "Corey Schafer",
                "title": "Python Tutorials & OOP Fundamentals (Channel)",
                "resource_type": "channel",
                "youtube_url": "https://www.youtube.com/@coreyms",
                "language": "en",
                "difficulty": "beginner",
                "sequence_order": 1,
            },
            {
                "educator_name": "Tech With Tim",
                "title": "Python Projects & Software Engineering",
                "resource_type": "playlist",
                "youtube_url": "https://www.youtube.com/@TechWithTim",
                "language": "en",
                "difficulty": "intermediate",
                "sequence_order": 2,
            },
            {
                "educator_name": "CodeWithHarry",
                "title": "Python Programming Tutorials in Hindi",
                "resource_type": "playlist",
                "youtube_url": "https://www.youtube.com/@CodeWithHarry",
                "language": "hi",
                "difficulty": "beginner",
                "sequence_order": 1,
            },
        ],
    },
    {
        "name": "Backend Development",
        "slug": "backend-development",
        "category": "Backend",
        "description": "REST APIs, FastAPI/Node/Django, authentication, and databases.",
        "resources": [
            {
                "educator_name": "freeCodeCamp",
                "title": "Backend Development & API Engineering Courses",
                "resource_type": "channel",
                "youtube_url": "https://www.youtube.com/@freecodecamp",
                "language": "en",
                "difficulty": "beginner",
                "sequence_order": 1,
            },
            {
                "educator_name": "Corey Schafer",
                "title": "Python Web Backends, Flask & Django Series",
                "resource_type": "playlist",
                "youtube_url": _yt_search("Corey Schafer Python backend Django Flask"),
                "language": "en",
                "difficulty": "intermediate",
                "sequence_order": 2,
            },
            {
                "educator_name": "CodeWithHarry",
                "title": "Backend Web Development in Hindi",
                "resource_type": "playlist",
                "youtube_url": _yt_search("CodeWithHarry backend web development Hindi"),
                "language": "hi",
                "difficulty": "beginner",
                "sequence_order": 1,
            },
        ],
    },
    {
        "name": "Web Development",
        "slug": "web-development",
        "category": "Frontend & Full Stack",
        "description": "HTML, CSS, JavaScript, React, TypeScript, and modern full-stack patterns.",
        "resources": [
            {
                "educator_name": "Hitesh Choudhary",
                "title": "Modern Web Development & JavaScript / React",
                "resource_type": "channel",
                "youtube_url": "https://www.youtube.com/@HiteshCodeLab",
                "language": "en",
                "difficulty": "beginner",
                "sequence_order": 1,
            },
            {
                "educator_name": "freeCodeCamp",
                "title": "Full Stack React & TypeScript Masterclasses",
                "resource_type": "playlist",
                "youtube_url": _yt_search("freeCodeCamp React TypeScript full course"),
                "language": "en",
                "difficulty": "intermediate",
                "sequence_order": 2,
            },
            {
                "educator_name": "CodeWithHarry",
                "title": "Sigma Web Development Course in Hindi",
                "resource_type": "playlist",
                "youtube_url": _yt_search("CodeWithHarry Sigma Web Development Hindi"),
                "language": "hi",
                "difficulty": "beginner",
                "sequence_order": 1,
            },
        ],
    },
    {
        "name": "Java & Open Source",
        "slug": "java-open-source",
        "category": "Programming",
        "description": "Java core, OOP, Git/GitHub workflows, and open-source contribution practices.",
        "resources": [
            {
                "educator_name": "Kunal Kushwaha",
                "title": "Java Bootcamp, Git & Open Source Contributions",
                "resource_type": "channel",
                "youtube_url": "https://www.youtube.com/@KunalKushwaha",
                "language": "en",
                "difficulty": "beginner",
                "sequence_order": 1,
            },
            {
                "educator_name": "CodeWithHarry",
                "title": "Java Complete Course in Hindi",
                "resource_type": "playlist",
                "youtube_url": _yt_search("CodeWithHarry Java tutorials in Hindi"),
                "language": "hi",
                "difficulty": "beginner",
                "sequence_order": 1,
            },
        ],
    },
    {
        "name": "DSA",
        "slug": "dsa",
        "category": "Computer Science",
        "description": "Arrays, trees, graphs, dynamic programming, and technical interview problem solving.",
        "resources": [
            {
                "educator_name": "take U forward",
                "title": "Striver's A2Z DSA & Interview Preparation",
                "resource_type": "channel",
                "youtube_url": "https://www.youtube.com/@takeUforward",
                "language": "en",
                "difficulty": "intermediate",
                "sequence_order": 1,
            },
            {
                "educator_name": "Kunal Kushwaha",
                "title": "DSA Bootcamp in Java",
                "resource_type": "playlist",
                "youtube_url": _yt_search("Kunal Kushwaha DSA Bootcamp Java"),
                "language": "en",
                "difficulty": "beginner",
                "sequence_order": 1,
            },
            {
                "educator_name": "CodeWithHarry",
                "title": "Data Structures & Algorithms in Hindi",
                "resource_type": "playlist",
                "youtube_url": _yt_search("CodeWithHarry DSA playlist Hindi"),
                "language": "hi",
                "difficulty": "beginner",
                "sequence_order": 1,
            },
        ],
    },
    {
        "name": "Docker & DevOps",
        "slug": "docker-devops",
        "category": "Cloud & DevOps",
        "description": "Docker containers, CI/CD pipelines, Kubernetes basics, and cloud deployment.",
        "resources": [
            {
                "educator_name": "TechWorld with Nana",
                "title": "Docker, Kubernetes & Complete DevOps Guides",
                "resource_type": "channel",
                "youtube_url": "https://www.youtube.com/@TechWorldwithNana",
                "language": "en",
                "difficulty": "beginner",
                "sequence_order": 1,
            },
            {
                "educator_name": "Hitesh Choudhary",
                "title": "Docker & Production Deployment Walkthroughs",
                "resource_type": "playlist",
                "youtube_url": _yt_search("Hitesh Choudhary Docker DevOps"),
                "language": "hi",
                "difficulty": "intermediate",
                "sequence_order": 2,
            },
        ],
    },
    {
        "name": "AI & Machine Learning",
        "slug": "ai-ml",
        "category": "AI / Data",
        "description": "Machine learning pipelines, deep learning, NLP, LLMs, and model evaluation.",
        "resources": [
            {
                "educator_name": "Krish Naik",
                "title": "End-to-End Machine Learning, Deep Learning & GenAI",
                "resource_type": "channel",
                "youtube_url": "https://www.youtube.com/@krishnaik06",
                "language": "en",
                "difficulty": "beginner",
                "sequence_order": 1,
            },
            {
                "educator_name": "freeCodeCamp",
                "title": "Machine Learning with Python Full Curriculum",
                "resource_type": "playlist",
                "youtube_url": _yt_search("freeCodeCamp Machine Learning with Python"),
                "language": "en",
                "difficulty": "intermediate",
                "sequence_order": 2,
            },
            {
                "educator_name": "Krish Naik",
                "title": "Machine Learning & Data Science in Hindi",
                "resource_type": "playlist",
                "youtube_url": _yt_search("Krish Naik Machine Learning Hindi"),
                "language": "hi",
                "difficulty": "beginner",
                "sequence_order": 1,
            },
        ],
    },
    {
        "name": "SQL & Data Analytics",
        "slug": "sql-data-analytics",
        "category": "Data",
        "description": "SQL queries, joins, window functions, data cleaning, BI dashboards, and analytics.",
        "resources": [
            {
                "educator_name": "Alex The Analyst",
                "title": "SQL, Excel, Tableau & Data Analyst Bootcamp",
                "resource_type": "channel",
                "youtube_url": "https://www.youtube.com/@AlexTheAnalyst",
                "language": "en",
                "difficulty": "beginner",
                "sequence_order": 1,
            },
            {
                "educator_name": "CodeWithHarry",
                "title": "SQL Tutorial for Beginners in Hindi",
                "resource_type": "playlist",
                "youtube_url": _yt_search("CodeWithHarry SQL tutorial Hindi"),
                "language": "hi",
                "difficulty": "beginner",
                "sequence_order": 1,
            },
        ],
    },
]

ROLE_SKILL_MAP: Dict[str, List[str]] = {
    "full stack developer": ["Web Development", "Backend Development", "Python", "SQL & Data Analytics", "Docker & DevOps", "DSA"],
    "backend developer": ["Python", "Backend Development", "SQL & Data Analytics", "Docker & DevOps", "DSA"],
    "frontend developer": ["Web Development", "DSA", "Backend Development"],
    "data analyst": ["SQL & Data Analytics", "Python", "AI & Machine Learning"],
    "machine learning engineer": ["Python", "AI & Machine Learning", "SQL & Data Analytics", "Docker & DevOps", "DSA"],
    "ai engineer": ["Python", "AI & Machine Learning", "Backend Development", "Docker & DevOps"],
    "devops engineer": ["Docker & DevOps", "Python", "Backend Development"],
    "software engineer": ["DSA", "Java & Open Source", "Python", "Backend Development", "SQL & Data Analytics"],
    "java developer": ["Java & Open Source", "DSA", "SQL & Data Analytics", "Backend Development", "Docker & DevOps"],
}

SKILL_KEYWORDS: Dict[str, List[str]] = {
    "Python": ["python", "fastapi", "django", "flask", "pandas", "numpy"],
    "Backend Development": ["backend", "rest api", "api", "fastapi", "express", "node", "microservices", "auth", "jwt"],
    "Web Development": ["react", "javascript", "typescript", "html", "css", "frontend", "next.js", "web"],
    "Java & Open Source": ["java", "spring", "git", "open source", "maven"],
    "DSA": ["dsa", "data structures", "algorithms", "leetcode", "dynamic programming", "trees", "graphs"],
    "Docker & DevOps": ["docker", "kubernetes", "ci/cd", "devops", "aws", "linux", "terraform"],
    "AI & Machine Learning": ["machine learning", "ai", "llm", "nlp", "deep learning", "scikit", "pytorch", "tensorflow"],
    "SQL & Data Analytics": ["sql", "postgres", "mysql", "analytics", "tableau", "power bi", "data analysis"],
}

PRACTICAL_AND_PROJECTS: Dict[str, Dict[str, Any]] = {
    "Python": {
        "exercise": "Write a CLI log parser with pytest unit tests and type hints that aggregates error counts by module.",
        "project": "Build an async API rate-limiter and CSV report exporter package with 85%+ test coverage.",
    },
    "Backend Development": {
        "exercise": "Implement JWT authentication with refresh rotation and role-based access control on two FastAPI endpoints.",
        "project": "Build a multi-tenant Task & Webhook Service with SQLite/PostgreSQL migrations and OpenAPI docs.",
    },
    "Web Development": {
        "exercise": "Build an accessible filterable table with debounced search, keyboard navigation, and responsive cards.",
        "project": "Create a responsive Job & Skill Dashboard in React with optimistic UI updates and error boundaries.",
    },
    "Java & Open Source": {
        "exercise": "Create a generic repository service in Java with JUnit tests and submit a clean PR with conventional commits.",
        "project": "Build a modular CLI Issue Tracker in Java and document contribution guidelines (CONTRIBUTING.md).",
    },
    "DSA": {
        "exercise": "Solve 5 timed problems: Sliding Window, Binary Search on Answer, BFS Shortest Path, Merge Intervals, and 0/1 Knapsack.",
        "project": "Implement a benchmarked Graph Route Planner & Autocomplete Trie library with complexity notes.",
    },
    "Docker & DevOps": {
        "exercise": "Write a multi-stage Dockerfile for a Python/React app and a docker-compose setup with healthchecks.",
        "project": "Containerize a FastAPI + Postgres stack with GitHub Actions CI pipeline for automated tests and linting.",
    },
    "AI & Machine Learning": {
        "exercise": "Train and cross-validate a baseline vs tuned classification pipeline with precision/recall/F1 error analysis.",
        "project": "Build a Job-Resume Semantic Matcher & Skill Extractor service with reproducible evaluation metrics.",
    },
    "SQL & Data Analytics": {
        "exercise": "Write SQL queries using CTEs, RANK() window functions, and cohort retention aggregations.",
        "project": "Create a Job Market Analytics dataset pipeline & dashboard tracking salary bands and skill demand.",
    },
}

ASSESSMENT_BANK: Dict[str, List[Dict[str, Any]]] = {
    "Python": [
        {
            "id": "py-1",
            "prompt": "Why are mutable default arguments like `def add(item, bucket=[])` discouraged in Python?",
            "options": [
                "They raise a SyntaxError at import time",
                "The default list is evaluated once at function definition and shared across calls",
                "Lists cannot be passed to functions with type hints",
                "They double memory usage on every recursive call",
            ],
            "answer": "The default list is evaluated once at function definition and shared across calls",
            "explanation": "Default argument expressions are evaluated once when `def` executes, not on each call.",
        },
        {
            "id": "py-2",
            "prompt": "Which construct ensures resources like files or DB sessions are reliably released even if an exception occurs?",
            "options": ["lambda expression", "context manager (`with` statement)", "global keyword", "list comprehension"],
            "answer": "context manager (`with` statement)",
            "explanation": "Context managers implement `__enter__` and `__exit__` to guarantee deterministic cleanup.",
        },
        {
            "id": "py-3",
            "prompt": "What is the average-case time complexity of key lookup in a Python `dict`?",
            "options": ["O(n)", "O(log n)", "O(1)", "O(n log n)"],
            "answer": "O(1)",
            "explanation": "Python dictionaries use open-addressed hash tables giving O(1) average lookup.",
        },
    ],
    "DSA": [
        {
            "id": "dsa-1",
            "prompt": "Which traversal guarantees finding the shortest path in an unweighted graph?",
            "options": ["Depth-First Search (DFS)", "Breadth-First Search (BFS)", "Topological Sort", "In-order Traversal"],
            "answer": "Breadth-First Search (BFS)",
            "explanation": "BFS explores vertices level by level in order of edge distance from the source.",
        },
        {
            "id": "dsa-2",
            "prompt": "What data structure best supports retrieving the minimum element in O(1) and popping it in O(log n)?",
            "options": ["Min-Heap (Priority Queue)", "Doubly Linked List", "Hash Set", "Stack"],
            "answer": "Min-Heap (Priority Queue)",
            "explanation": "A binary min-heap keeps the smallest element at index 0 and re-heapifies on pop in O(log n).",
        },
        {
            "id": "dsa-3",
            "prompt": "When is binary search applicable?",
            "options": [
                "Only on linked lists",
                "Whenever the search space or predicate is monotonic",
                "Only when elements are unique strings",
                "Only on unsorted arrays of even length",
            ],
            "answer": "Whenever the search space or predicate is monotonic",
            "explanation": "Monotonicity allows discarding half the search space each step.",
        },
    ],
    "SQL & Data Analytics": [
        {
            "id": "sql-1",
            "prompt": "Which SQL clause filters groups *after* aggregation (`GROUP BY`) has been computed?",
            "options": ["WHERE", "HAVING", "ORDER BY", "DISTINCT"],
            "answer": "HAVING",
            "explanation": "`WHERE` filters rows before grouping; `HAVING` filters grouped rows after aggregation.",
        },
        {
            "id": "sql-2",
            "prompt": "What is the key difference between `ROW_NUMBER()` and `DENSE_RANK()`?",
            "options": [
                "ROW_NUMBER() assigns unique sequential numbers even for ties; DENSE_RANK() assigns the same rank to ties without gaps",
                "DENSE_RANK() only works without ORDER BY",
                "ROW_NUMBER() ignores NULLs automatically",
                "They produce identical output on all inputs",
            ],
            "answer": "ROW_NUMBER() assigns unique sequential numbers even for ties; DENSE_RANK() assigns the same rank to ties without gaps",
            "explanation": "With ties, `ROW_NUMBER()` breaks ties arbitrarily while `DENSE_RANK()` keeps equal ranks without skipping numbers.",
        },
        {
            "id": "sql-3",
            "prompt": "Which join keeps all rows from the left table and NULLs for unmatched right table columns?",
            "options": ["INNER JOIN", "LEFT JOIN", "CROSS JOIN", "SELF JOIN"],
            "answer": "LEFT JOIN",
            "explanation": "A `LEFT OUTER JOIN` preserves every row from the left relation.",
        },
    ],
}


def _default_questions_for_skill(skill_name: str) -> List[Dict[str, Any]]:
    if skill_name in ASSESSMENT_BANK:
        return ASSESSMENT_BANK[skill_name]
    return [
        {
            "id": f"{skill_name.lower().replace(' ', '-')}-1",
            "prompt": f"Which practice best demonstrates production readiness in {skill_name}?",
            "options": [
                "Automated testing, clear error handling, and reproducible documentation",
                "Skipping validation to ship faster",
                "Storing secrets directly in frontend components",
                "Relying solely on watching tutorials without building projects",
            ],
            "answer": "Automated testing, clear error handling, and reproducible documentation",
            "explanation": "Verified engineering mastery requires testing, sound security, and hands-on implementation.",
        },
        {
            "id": f"{skill_name.lower().replace(' ', '-')}-2",
            "prompt": f"When debugging an issue in {skill_name}, what is the most reliable first step?",
            "options": [
                "Create a minimal reproducible test case and inspect logs/inputs",
                "Delete all tests and rewrite everything blindly",
                "Ignore edge cases in production",
                "Hardcode mock outputs into the API",
            ],
            "answer": "Create a minimal reproducible test case and inspect logs/inputs",
            "explanation": "Minimal reproduction isolates root cause quickly and verifies the fix.",
        },
        {
            "id": f"{skill_name.lower().replace(' ', '-')}-3",
            "prompt": f"What separates conceptual familiarity from verified mastery in {skill_name}?",
            "options": [
                "Passing assessments and shipping a working practical exercise or project",
                "Bookmarking playlists",
                "Watching a single overview video",
                "Adding the keyword to a resume without practice",
            ],
            "answer": "Passing assessments and shipping a working practical exercise or project",
            "explanation": "Applied validation proves you can solve real problems independently.",
        },
    ]


def ensure_skill_catalog_seeded(db: Session) -> None:
    """Idempotently seed core skills and verified curated YouTube educators."""
    existing_skills = {s.slug: s for s in db.query(SkillCatalog).all()}
    for item in CURATED_SKILL_SEED:
        skill = existing_skills.get(item["slug"])
        if not skill:
            skill = SkillCatalog(
                name=item["name"],
                slug=item["slug"],
                category=item["category"],
                description=item["description"],
            )
            db.add(skill)
            db.flush()
            existing_skills[item["slug"]] = skill

        existing_res_keys = {
            (r.educator_name, r.title, r.language)
            for r in db.query(CuratedResource).filter(CuratedResource.skill_id == skill.id).all()
        }
        for res in item["resources"]:
            key = (res["educator_name"], res["title"], res["language"])
            if key not in existing_res_keys:
                db.add(
                    CuratedResource(
                        educator_name=res["educator_name"],
                        skill_id=skill.id,
                        skill_name=skill.name,
                        title=res["title"],
                        resource_type=res["resource_type"],
                        youtube_url=res["youtube_url"],
                        language=res["language"],
                        difficulty=res["difficulty"],
                        sequence_order=res["sequence_order"],
                        is_verified=True,
                    )
                )
    db.commit()


def extract_skills_from_text(text: str) -> List[str]:
    lowered = text.lower()
    found: List[str] = []
    for canonical, keywords in SKILL_KEYWORDS.items():
        for kw in keywords:
            if re.search(r"\b" + re.escape(kw) + r"\b", lowered):
                found.append(canonical)
                break
    return found


def _canonicalize_skill_names(raw_skills: List[str]) -> List[str]:
    result: List[str] = []
    seen = set()
    for raw in raw_skills:
        low = raw.strip().lower()
        if not low:
            continue
        matched = None
        for canonical, keywords in SKILL_KEYWORDS.items():
            if low == canonical.lower() or any(kw in low for kw in keywords):
                matched = canonical
                break
        label = matched or raw.strip()
        if label.lower() not in seen:
            seen.add(label.lower())
            result.append(label)
    return result


def analyze_student_skills(
    db: Session,
    user_id: int,
    target_role: Optional[str] = None,
    job_application_id: Optional[int] = None,
    job_description: Optional[str] = None,
    explicit_student_skills: Optional[List[str]] = None,
    language: str = "all",
) -> Dict[str, Any]:
    ensure_skill_catalog_seeded(db)
    profile = db.query(StudentProfile).filter(StudentProfile.user_id == user_id).first()

    effective_role = target_role or (profile.target_role if profile else "Full Stack Developer")
    required_skills: List[str] = []

    if job_application_id:
        job = (
            db.query(JobApplication)
            .filter(JobApplication.id == job_application_id, JobApplication.user_id == user_id)
            .first()
        )
        if job:
            effective_role = job.role_title
            required_skills.extend(job.required_skills_json or [])
            if job.job_description:
                required_skills.extend(extract_skills_from_text(job.job_description))

    if job_description:
        required_skills.extend(extract_skills_from_text(job_description))

    if not required_skills:
        role_key = effective_role.strip().lower()
        for k, v in ROLE_SKILL_MAP.items():
            if k in role_key or role_key in k:
                required_skills = list(v)
                break
        if not required_skills:
            required_skills = ["Python", "Web Development", "Backend Development", "SQL & Data Analytics", "DSA"]

    required_skills = _canonicalize_skill_names(required_skills)

    student_skill_inputs: List[str] = []
    if explicit_student_skills is not None:
        student_skill_inputs.extend(explicit_student_skills)
    elif profile:
        student_skill_inputs.extend(profile.current_skills_json or [])
        if profile.resume_text:
            student_skill_inputs.extend(extract_skills_from_text(profile.resume_text))
    student_skills_norm = {s.lower() for s in _canonicalize_skill_names(student_skill_inputs)}

    catalog_by_name = {s.name.lower(): s for s in db.query(SkillCatalog).all()}
    existing_student_skills = {
        ss.skill_id: ss for ss in db.query(StudentSkill).filter(StudentSkill.user_id == user_id).all()
    }

    analysis_rows: List[Dict[str, Any]] = []
    missing_skills: List[str] = []
    weak_skills: List[str] = []
    verified_skills: List[str] = []

    for idx, req_name in enumerate(required_skills):
        skill_obj = catalog_by_name.get(req_name.lower())
        if not skill_obj:
            slug = re.sub(r"[^a-z0-9]+", "-", req_name.lower()).strip("-")
            skill_obj = SkillCatalog(name=req_name, slug=slug, category="Role Specific")
            db.add(skill_obj)
            db.flush()
            catalog_by_name[req_name.lower()] = skill_obj

        ss = existing_student_skills.get(skill_obj.id)
        priority_score = max(30, 100 - idx * 12)
        has_in_profile = req_name.lower() in student_skills_norm

        if not ss:
            initial_status = "weak" if has_in_profile else "missing"
            initial_prof = "beginner" if has_in_profile else "none"
            ss = StudentSkill(
                user_id=user_id,
                skill_id=skill_obj.id,
                source="resume_or_profile" if has_in_profile else "gap_analysis",
                proficiency_level=initial_prof,
                status=initial_status,
                priority_score=priority_score,
            )
            db.add(ss)
            db.flush()
            existing_student_skills[skill_obj.id] = ss
        else:
            ss.priority_score = priority_score
            if has_in_profile and ss.status == "missing":
                ss.status = "weak"
                ss.proficiency_level = "beginner"

        # Enforce mastery integrity: only verified_mastered if assessment_passed AND (practical or project)
        if ss.assessment_passed and (ss.practical_completed or ss.project_submitted):
            ss.status = "verified_mastered"
            ss.proficiency_level = "advanced"
        elif ss.status == "verified_mastered":
            ss.status = "in_progress"

        if ss.status == "missing":
            missing_skills.append(skill_obj.name)
        elif ss.status in ("weak", "in_progress"):
            weak_skills.append(skill_obj.name)
        else:
            verified_skills.append(skill_obj.name)

        res_query = db.query(CuratedResource).filter(CuratedResource.skill_id == skill_obj.id)
        if language in ("en", "hi"):
            res_query = res_query.filter(CuratedResource.language == language)
        resources = res_query.order_by(CuratedResource.sequence_order.asc()).all()

        progress_map = {
            rp.resource_id: rp.status
            for rp in db.query(ResourceProgress).filter(ResourceProgress.user_id == user_id).all()
        }

        guides = PRACTICAL_AND_PROJECTS.get(
            skill_obj.name,
            {
                "exercise": f"Complete a hands-on coding/design drill focused on {skill_obj.name}.",
                "project": f"Build and document a portfolio mini-project demonstrating {skill_obj.name}.",
            },
        )

        analysis_rows.append(
            {
                "skill_id": skill_obj.id,
                "skill_name": skill_obj.name,
                "category": skill_obj.category,
                "status": ss.status,
                "proficiency_level": ss.proficiency_level,
                "priority_score": ss.priority_score,
                "priority_label": "high" if ss.priority_score >= 80 else ("medium" if ss.priority_score >= 55 else "low"),
                "practical_completed": ss.practical_completed,
                "project_submitted": ss.project_submitted,
                "assessment_passed": ss.assessment_passed,
                "practical_exercise": guides["exercise"],
                "project_recommendation": guides["project"],
                "resources": [
                    {
                        "id": r.id,
                        "educator_name": r.educator_name,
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
                ],
            }
        )

    db.commit()
    return {
        "target_role": effective_role,
        "required_skills": required_skills,
        "missing_skills": missing_skills,
        "weak_or_in_progress_skills": weak_skills,
        "verified_mastered_skills": verified_skills,
        "skills": analysis_rows,
    }


def update_resource_progress(db: Session, user_id: int, resource_id: int, status_value: str) -> Dict[str, Any]:
    resource = db.query(CuratedResource).filter(CuratedResource.id == resource_id).first()
    if not resource:
        raise ValueError("Curated resource not found")

    rp = (
        db.query(ResourceProgress)
        .filter(ResourceProgress.user_id == user_id, ResourceProgress.resource_id == resource_id)
        .first()
    )
    if not rp:
        rp = ResourceProgress(user_id=user_id, resource_id=resource_id, status=status_value)
        db.add(rp)
    else:
        rp.status = status_value

    if status_value == "completed":
        rp.watched_at = datetime.now(timezone.utc)

    # Critical requirement: watching a video NEVER marks a skill as mastered.
    ss = (
        db.query(StudentSkill)
        .filter(StudentSkill.user_id == user_id, StudentSkill.skill_id == resource.skill_id)
        .first()
    )
    if ss and ss.status == "missing" and status_value in ("in_progress", "completed"):
        ss.status = "in_progress"
        ss.proficiency_level = "beginner"

    db.commit()
    db.refresh(rp)
    return {
        "resource_id": resource_id,
        "skill_id": resource.skill_id,
        "resource_status": rp.status,
        "skill_status": ss.status if ss else "in_progress",
        "mastery_note": "Video progress recorded. Complete practical/project work and pass the skill assessment to earn Verified Mastery.",
    }


def submit_practical_or_project(
    db: Session,
    user_id: int,
    skill_id: int,
    exercise_type: str,
    title: str,
    submission_text: str,
    project_url: str,
) -> Dict[str, Any]:
    skill = db.query(SkillCatalog).filter(SkillCatalog.id == skill_id).first()
    if not skill:
        raise ValueError("Skill not found")

    entry = PracticalExerciseProgress(
        user_id=user_id,
        skill_id=skill_id,
        exercise_type=exercise_type,
        title=title,
        submission_text=submission_text,
        project_url=project_url,
        status="completed",
    )
    db.add(entry)

    ss = db.query(StudentSkill).filter(StudentSkill.user_id == user_id, StudentSkill.skill_id == skill_id).first()
    if not ss:
        ss = StudentSkill(user_id=user_id, skill_id=skill_id, status="in_progress", proficiency_level="intermediate")
        db.add(ss)

    if exercise_type == "project":
        ss.project_submitted = True
    else:
        ss.practical_completed = True

    if ss.assessment_passed and (ss.practical_completed or ss.project_submitted):
        ss.status = "verified_mastered"
        ss.proficiency_level = "advanced"
    elif ss.status == "missing":
        ss.status = "in_progress"
        ss.proficiency_level = "intermediate"

    db.commit()
    return {
        "skill_id": skill_id,
        "skill_name": skill.name,
        "practical_completed": ss.practical_completed,
        "project_submitted": ss.project_submitted,
        "assessment_passed": ss.assessment_passed,
        "skill_status": ss.status,
    }


def get_assessment_questions(db: Session, skill_id: int) -> Dict[str, Any]:
    skill = db.query(SkillCatalog).filter(SkillCatalog.id == skill_id).first()
    if not skill:
        raise ValueError("Skill not found")
    questions = _default_questions_for_skill(skill.name)
    return {
        "skill_id": skill.id,
        "skill_name": skill.name,
        "passing_percentage": 66.0,
        "questions": [
            {"id": q["id"], "prompt": q["prompt"], "options": q["options"]} for q in questions
        ],
    }


def grade_skill_assessment(
    db: Session,
    user_id: int,
    skill_id: int,
    answers: Dict[str, str],
) -> Dict[str, Any]:
    skill = db.query(SkillCatalog).filter(SkillCatalog.id == skill_id).first()
    if not skill:
        raise ValueError("Skill not found")

    questions = _default_questions_for_skill(skill.name)
    correct_count = 0
    feedback = []
    for q in questions:
        chosen = answers.get(q["id"], "")
        is_right = chosen.strip() == q["answer"].strip()
        if is_right:
            correct_count += 1
        feedback.append(
            {
                "id": q["id"],
                "prompt": q["prompt"],
                "your_answer": chosen,
                "correct_answer": q["answer"],
                "is_correct": is_right,
                "explanation": q["explanation"],
            }
        )

    score_pct = round((correct_count / len(questions)) * 100.0, 1) if questions else 0.0
    passed = score_pct >= 66.0

    record = SkillAssessment(
        user_id=user_id,
        skill_id=skill_id,
        score=score_pct,
        max_score=100.0,
        passed=passed,
        answers_json=answers,
        feedback_json={"items": feedback},
    )
    db.add(record)

    ss = db.query(StudentSkill).filter(StudentSkill.user_id == user_id, StudentSkill.skill_id == skill_id).first()
    if not ss:
        ss = StudentSkill(user_id=user_id, skill_id=skill_id, status="in_progress")
        db.add(ss)

    ss.last_assessed_at = datetime.now(timezone.utc)
    if passed:
        ss.assessment_passed = True
        if ss.practical_completed or ss.project_submitted:
            ss.status = "verified_mastered"
            ss.proficiency_level = "advanced"
        else:
            ss.status = "in_progress"
            ss.proficiency_level = "intermediate"
    else:
        ss.status = "weak"
        ss.proficiency_level = "beginner"

    db.commit()
    return {
        "skill_id": skill_id,
        "skill_name": skill.name,
        "score": score_pct,
        "passed": passed,
        "skill_status": ss.status,
        "requires_practical_for_mastery": passed and not (ss.practical_completed or ss.project_submitted),
        "feedback": feedback,
    }


async def verify_github_repository(
    db: Session,
    user_id: int,
    skill_id: int,
    repo_url: str,
) -> Dict[str, Any]:
    """Verify a public GitHub repository for real project proof (README, languages, tests, CI)."""
    skill = db.query(SkillCatalog).filter(SkillCatalog.id == skill_id).first()
    if not skill:
        raise ValueError("Skill not found")

    parsed = urlparse(repo_url.strip())
    if parsed.scheme not in {"http", "https"} or (parsed.hostname or "").lower() not in {"github.com", "www.github.com"}:
        raise ValueError("Please provide a valid https://github.com/<owner>/<repo> URL.")

    parts = [p for p in parsed.path.strip("/").split("/") if p]
    if len(parts) < 2:
        raise ValueError("GitHub URL must include owner and repository name (e.g. https://github.com/owner/repo).")

    owner, repo = parts[0], parts[1].removesuffix(".git")
    api_base = f"https://api.github.com/repos/{owner}/{repo}"
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "CareerMateAI-Verifier/1.0"}

    async with httpx.AsyncClient(timeout=12.0) as client:
        repo_resp = await client.get(api_base, headers=headers)
        if repo_resp.status_code == 404:
            raise ValueError("Public GitHub repository not found. Ensure the repo is public.")
        repo_resp.raise_for_status()
        repo_data = repo_resp.json()

        lang_resp = await client.get(f"{api_base}/languages", headers=headers)
        languages = list((lang_resp.json() if lang_resp.status_code == 200 else {}).keys())

        contents_resp = await client.get(f"{api_base}/contents", headers=headers)
        root_names = (
            [item.get("name", "").lower() for item in contents_resp.json() if isinstance(item, dict)]
            if contents_resp.status_code == 200 and isinstance(contents_resp.json(), list)
            else []
        )

    has_readme = any(n.startswith("readme") for n in root_names)
    has_tests = any("test" in n or n in {"pytest.ini", "vitest.config.js", "jest.config.js"} for n in root_names)
    has_ci = ".github" in root_names or "dockerfile" in root_names

    proof_score = 40 + (25 if has_readme else 0) + (20 if has_tests else 0) + (15 if has_ci else 0)
    verified = proof_score >= 65

    if verified:
        submit_practical_or_project(
            db=db,
            user_id=user_id,
            skill_id=skill_id,
            exercise_type="project",
            title=f"GitHub Verified: {owner}/{repo}",
            submission_text=f"Languages: {', '.join(languages) or 'N/A'} | README: {has_readme} | Tests: {has_tests} | CI/Docker: {has_ci}",
            project_url=f"https://github.com/{owner}/{repo}",
        )

    return {
        "skill_id": skill_id,
        "skill_name": skill.name,
        "repo": f"{owner}/{repo}",
        "repo_url": f"https://github.com/{owner}/{repo}",
        "description": repo_data.get("description") or "",
        "stars": repo_data.get("stargazers_count", 0),
        "languages": languages,
        "checks": {
            "has_readme": has_readme,
            "has_tests": has_tests,
            "has_ci_or_docker": has_ci,
        },
        "proof_score": proof_score,
        "verified": verified,
        "message": (
            "Repository verified and recorded as project proof!"
            if verified
            else "Repository inspected, but missing README or tests (score < 65). Add a README and tests to verify."
        ),
    }


def generate_project_readme_and_talking_points(
    title: str,
    tech_stack: List[str],
    summary: str,
    repo_url: str = "",
) -> Dict[str, Any]:
    clean_title = title.strip() or "CareerMate Portfolio Project"
    stack_str = ", ".join(tech_stack) if tech_stack else "Python, FastAPI, React"
    clean_summary = summary.strip() or f"Production-style {clean_title} built with {stack_str}."
    clone_line = f"git clone {repo_url.strip()}" if repo_url.strip() else "git clone https://github.com/<your-username>/<repo-name>.git"

    readme_md = (
        f"# {clean_title}\n\n"
        f"{clean_summary}\n\n"
        f"## Tech Stack\n"
        + "\n".join(f"- {t}" for t in (tech_stack or ["Python", "FastAPI", "React"]))
        + "\n\n## Architecture Highlights\n"
        "- Clean separation between API routing, business services, and persistence.\n"
        "- Strict input validation and automated test coverage for core edge cases.\n\n"
        "## Local Setup\n"
        "```bash\n"
        f"{clone_line}\n"
        "# Install dependencies and run tests\n"
        "pytest -v\n"
        "```\n"
    )

    talking_points = [
        f"Problem & Design: Explain why you chose {stack_str} for {clean_title} and how you structured modules cleanly.",
        "Reliability & Testing: Describe the validation rules and automated test cases that prevent regressions.",
        "Trade-off & Next Step: Share one architectural trade-off you made (e.g., simplicity vs scale) and how you'd scale it 10x.",
    ]
    return {"title": clean_title, "readme_markdown": readme_md, "talking_points": talking_points}


SKILL_CHEAT_SHEETS: Dict[str, Dict[str, Any]] = {
    "Python": {
        "core_concepts": ["List/dict comprehensions & generators", "Context managers (`with`) & exception safety", "Type hints, dataclasses, and `pytest` fixtures"],
        "pitfalls": ["Mutable default arguments (`def f(x=[])`)", "Modifying a list while iterating over it", "Swallowing exceptions with bare `except:`"],
        "rapid_qa": [
            {"q": "Difference between `is` and `==`?", "a": "`is` compares object identity (`id()`); `==` compares value equality."},
            {"q": "Why use generators?", "a": "Lazy evaluation yields items one at a time in O(1) memory instead of materializing full lists."},
        ],
    },
    "DSA": {
        "core_concepts": ["Two Pointers & Sliding Window (O(n))", "Hash Maps for O(1) complement lookup", "BFS (unweighted shortest path) vs DFS & Binary Search on monotonic space"],
        "pitfalls": ["Off-by-one bounds in binary search (`lo <= hi` vs `lo < hi`)", "Forgetting visited sets in graph traversal (infinite loops)"],
        "rapid_qa": [
            {"q": "When to use a Min-Heap?", "a": "Top-K queries, streaming medians, or Dijkstra's shortest path (O(log n) push/pop)."},
            {"q": "How to spot Dynamic Programming?", "a": "Overlapping subproblems + optimal substructure."},
        ],
    },
    "SQL & Data Analytics": {
        "core_concepts": ["Execution order: FROM -> WHERE -> GROUP BY -> HAVING -> SELECT -> ORDER BY", "CTEs (`WITH`) & Window functions (`ROW_NUMBER`, `DENSE_RANK`, `LAG`)", "Composite B-tree indexes matching `(filter_col, sort_col)`"],
        "pitfalls": ["Using `WHERE` instead of `HAVING` on aggregates", "NULL comparisons (`= NULL` fails; always use `IS NULL`)"],
        "rapid_qa": [
            {"q": "INNER JOIN vs LEFT JOIN?", "a": "LEFT JOIN keeps all left rows with NULLs for unmatched right rows; INNER keeps only matches."},
        ],
    },
}


def get_skill_cheat_sheet(db: Session, skill_id: int, language: str = "en") -> Dict[str, Any]:
    skill = db.query(SkillCatalog).filter(SkillCatalog.id == skill_id).first()
    if not skill:
        raise ValueError("Skill not found")
    data = SKILL_CHEAT_SHEETS.get(
        skill.name,
        {
            "core_concepts": [
                f"Core design patterns and production conventions for {skill.name}",
                "Input validation, error handling, and automated testing",
                "Observability, logging, and performance bottlenecks",
            ],
            "pitfalls": [
                "Skipping edge-case tests before shipping",
                "Tight coupling between transport layer and business logic",
            ],
            "rapid_qa": [
                {"q": f"How do you verify quality in {skill.name}?", "a": "Combine automated unit/integration tests with clear failure-mode handling."},
            ],
        },
    )
    if language == "hi":
        data = {
            "core_concepts": [f"[Hinglish] {c} — real project me iska use aur edge cases samjhein." for c in data["core_concepts"]],
            "pitfalls": [f"[Dhyan dein] {p}" for p in data["pitfalls"]],
            "rapid_qa": [
                {"q": f"[Interview Sawal] {qa['q']}", "a": f"[Jawab] {qa['a']}"} for qa in data["rapid_qa"]
            ],
        }
    markdown = (
        f"# 15-Minute Pre-Interview Cheat Sheet ({language.upper()}): {skill.name}\n\n"
        "## Core Concepts\n" + "\n".join(f"- {c}" for c in data["core_concepts"]) + "\n\n"
        "## Common Pitfalls\n" + "\n".join(f"- {p}" for p in data["pitfalls"]) + "\n\n"
        "## Rapid-Fire Q&A\n" + "\n".join(f"- **Q:** {qa['q']}\n  **A:** {qa['a']}" for qa in data["rapid_qa"]) + "\n"
    )
    return {"skill_id": skill.id, "skill_name": skill.name, "language": language, **data, "markdown": markdown}

