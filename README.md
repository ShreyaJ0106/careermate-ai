# CareerMate AI

Full-stack FastAPI + React platform covering:
1. **AI Skill Improvement Hub**: Skill gap analysis, priority ranking, 10 curated YouTube educators (English & Hindi), verified official/search YouTube links, practical exercises, project recommendations, skill assessments, and verified mastery rules (video views never auto-grant mastery).
2. **Personalized Learning Roadmap**: Weekly study plans tailored to target role, missing skills, weekly hours, and language preference with task tracking, project link submissions, and weekly achievements.
3. **Job-Specific Mock Tests & AI Interview Preparation**: JD analyzer, validated multi-format mock tests (`mcq`, `aptitude`, `logical`, `coding`, `technical`, `scenario`), timed/untimed runner, 1-on-1 AI interview simulator (`HR`, `Technical`, `Behavioral`, `Managerial`) with text & voice input (observable speech metrics only), adaptive follow-ups, performance dashboard, and job-specific preparation plans.
4. **Notion Career Progress Integration**: Official Notion API OAuth 2.0 flow with encrypted backend-only token storage, destination page selector, idempotent career report sync, historical test/interview attempt preservation, manual & background auto-sync, retry handling, and clean disconnect.

## Local Development

### Backend
```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

### Frontend
```powershell
cd frontend
npm run dev
```

### Tests
```powershell
backend\.venv\Scripts\python.exe -m pytest backend\tests -v
cd frontend
npm run build
```
