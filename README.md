# CareerMate AI

> **Live App:** https://careermate-web-lx7o.onrender.com  
> **Free Resume Match Analyzer:** https://careermate-web-lx7o.onrender.com/try  
> **API Docs (FastAPI Swagger):** https://careermate-api.onrender.com/docs  

Full-stack FastAPI + React platform covering:
1. **Dashboard & Resume ATS Analyzer**: Resume upload (`PDF`, `DOCX`, `TXT`), 0–100 JD match & ATS scoring, critical gap diagnostics, cover letter & outreach generator, offer comparison calculator, and shareable readiness cards (plus a public `/try` analyzer).
2. **AI Skill Improvement Hub**: Skill gap analysis, priority ranking, 10 curated YouTube educators (English & Hindi), verified official/search YouTube links, practical exercises, project recommendations, skill assessments, and verified mastery rules (video views never auto-grant mastery).
3. **Personalized Learning Roadmap & Notion Sync**: Weekly study plans tailored to target role, missing skills, weekly hours, and language preference with `.ics` calendar export, task tracking, project link submissions, and official Notion API OAuth 2.0 career report sync with background jobs and retries.
4. **Job-Specific Mock Tests & AI Interview Preparation**: JD analyzer, validated multi-format mock tests (`mcq`, `aptitude`, `logical`, `coding`, `technical`, `scenario`), timed/untimed runner, 1-on-1 AI interview simulator (`HR`, `Technical`, `Behavioral`, `Managerial`) with text & voice input, adaptive follow-ups, 3-round interview loop, daily micro-drills, and spaced-repetition flashcards.
5. **Platform, Security & Quality**: Role-based Admin & Observability dashboard, structured JSON logging & latency metrics, dual rate limits + Cloudflare Turnstile support on `/try-analyze`, EN/HI internationalization, Dark Mode, PWA offline roadmap/flashcards, and strong password constraints with reset flow.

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
