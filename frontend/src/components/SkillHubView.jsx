import React, { useEffect, useState } from "react";
import { api } from "../api";
import { useI18n } from "../i18n";

export default function SkillHubView({ profile, jobs }) {
  const { t } = useI18n();
  const [targetRole, setTargetRole] = useState(profile?.target_role || "Full Stack Developer");
  const [selectedJobId, setSelectedJobId] = useState("");
  const [language, setLanguage] = useState(profile?.preferred_language || "all");
  const [analysis, setAnalysis] = useState(null);
  const [selectedSkillId, setSelectedSkillId] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  // Focused action panels for selected skill
  const [panelMode, setPanelMode] = useState("resources"); // resources | quiz | practical | cheatsheet
  const [activeQuiz, setActiveQuiz] = useState(null);
  const [quizAnswers, setQuizAnswers] = useState({});
  const [quizResult, setQuizResult] = useState(null);
  const [practicalType, setPracticalType] = useState("project");
  const [practicalTitle, setPracticalTitle] = useState("");
  const [projectUrl, setProjectUrl] = useState("");
  const [submissionText, setSubmissionText] = useState("");
  const [githubUrl, setGithubUrl] = useState("");
  const [githubResult, setGithubResult] = useState(null);
  const [readmeOutput, setReadmeOutput] = useState(null);
  const [cheatSheet, setCheatSheet] = useState(null);
  const [cheatLang, setCheatLang] = useState(profile?.preferred_language === "hi" ? "hi" : "en");

  async function runAnalysis(langOverride = language) {
    setLoading(true);
    setError("");
    try {
      const res = await api.analyzeSkills({
        target_role: targetRole,
        job_application_id: selectedJobId ? Number(selectedJobId) : null,
        language: langOverride,
      });
      setAnalysis(res);
      if (res.skills?.length) {
        setSelectedSkillId((prev) =>
          res.skills.some((s) => s.skill_id === prev) ? prev : res.skills[0].skill_id
        );
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    runAnalysis();
  }, []);

  const selectedSkill = analysis?.skills?.find((s) => s.skill_id === selectedSkillId) || null;

  async function handleVideoStatus(resourceId, nextStatus) {
    setError("");
    setNotice("");
    try {
      const res = await api.trackResourceProgress(resourceId, nextStatus);
      setNotice(res.mastery_note);
      await runAnalysis();
    } catch (err) {
      setError(err.message);
    }
  }

  async function openQuiz(skillId) {
    setError("");
    setQuizResult(null);
    setQuizAnswers({});
    try {
      const quiz = await api.getAssessment(skillId);
      setActiveQuiz(quiz);
      setPanelMode("quiz");
    } catch (err) {
      setError(err.message);
    }
  }

  async function submitQuiz(e) {
    e.preventDefault();
    if (!activeQuiz) return;
    try {
      const res = await api.submitAssessment(activeQuiz.skill_id, quizAnswers);
      setQuizResult(res);
      await runAnalysis();
    } catch (err) {
      setError(err.message);
    }
  }

  async function submitPractical(e) {
    e.preventDefault();
    if (!selectedSkill) return;
    try {
      const res = await api.submitPractical({
        skill_id: selectedSkill.skill_id,
        exercise_type: practicalType,
        title: practicalTitle || `${selectedSkill.skill_name} ${practicalType}`,
        submission_text: submissionText,
        project_url: projectUrl,
      });
      setNotice(`Submitted ${practicalType} for ${res.skill_name}. Status: ${res.skill_status.replace("_", " ").toUpperCase()}`);
      setPracticalTitle("");
      setProjectUrl("");
      setSubmissionText("");
      setPanelMode("resources");
      await runAnalysis();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleVerifyGitHub(e) {
    e.preventDefault();
    const trimmed = githubUrl.trim();
    if (!selectedSkill || !trimmed) return;
    if (!/^https?:\/\/(www\.)?github\.com\/[^/\s]+\/[^/\s]+/i.test(trimmed)) {
      setError("Please enter a valid GitHub repository URL (e.g. https://github.com/user/repo).");
      return;
    }
    setError("");
    try {
      const res = await api.verifyGitHubRepo(selectedSkill.skill_id, githubUrl.trim());
      setGithubResult(res);
      setNotice(res.message);
      await runAnalysis();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleGenerateReadme() {
    if (!selectedSkill) return;
    setError("");
    try {
      const res = await api.generateProjectReadme({
        title: practicalTitle || `${selectedSkill.skill_name} Portfolio Project`,
        tech_stack: [selectedSkill.skill_name, "Testing", "REST API"],
        summary: submissionText || selectedSkill.project_recommendation,
        repo_url: projectUrl || githubUrl,
      });
      setReadmeOutput(res);
    } catch (err) {
      setError(err.message);
    }
  }

  async function openCheatSheet(skillId, langOverride = cheatLang) {
    setError("");
    try {
      const res = await api.getCheatSheet(skillId, langOverride);
      setCheatSheet(res);
      setPanelMode("cheatsheet");
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleDownloadCheatSheet() {
    if (!selectedSkill) return;
    try {
      const blob = await api.downloadCheatSheetMd(selectedSkill.skill_id, cheatLang);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${selectedSkill.skill_name.toLowerCase().replace(/\s+/g, "-")}-cheat-sheet.md`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err.message);
    }
  }

  function statusBadge(status) {
    if (status === "verified_mastered") return <span className="badge badge-success">Mastered</span>;
    if (status === "in_progress") return <span className="badge badge-info">In Progress</span>;
    if (status === "weak") return <span className="badge badge-warning">Weak</span>;
    return <span className="badge badge-danger">Missing</span>;
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <h2>{t("skillHubTitle")}</h2>
          <p className="muted">Pick a target role, select a skill on the left, and complete lessons, practicals, and assessments.</p>
        </div>
      </div>

      {/* Compact Filter Bar */}
      <section className="card" style={{ marginBottom: "1.25rem" }}>
        <div className="grid-4" style={{ alignItems: "end" }}>
          <div className="field" style={{ marginBottom: 0 }}>
            <label htmlFor="hub-role">Target Role</label>
            <input id="hub-role" value={targetRole} onChange={(e) => setTargetRole(e.target.value)} />
          </div>
          <div className="field" style={{ marginBottom: 0 }}>
            <label htmlFor="hub-job">Saved Job (optional)</label>
            <select id="hub-job" value={selectedJobId} onChange={(e) => setSelectedJobId(e.target.value)}>
              <option value="">-- Target Role --</option>
              {jobs.map((j) => (
                <option key={j.id} value={j.id}>
                  {j.company_name} — {j.role_title}
                </option>
              ))}
            </select>
          </div>
          <div className="field" style={{ marginBottom: 0 }}>
            <label htmlFor="hub-lang">Language</label>
            <select
              id="hub-lang"
              value={language}
              onChange={(e) => {
                setLanguage(e.target.value);
                runAnalysis(e.target.value);
              }}
            >
              <option value="all">English + Hindi</option>
              <option value="en">English Only</option>
              <option value="hi">Hindi Only</option>
            </select>
          </div>
          <button type="button" className="btn" onClick={() => runAnalysis()} disabled={loading}>
            {loading ? "Analyzing..." : "Analyze Skills"}
          </button>
        </div>
      </section>

      {error && <div className="alert alert-error" role="alert">{error}</div>}
      {notice && <div className="alert alert-info" role="status" aria-live="polite">{notice}</div>}

      {analysis && (
        <div className="skill-master-grid">
          {/* Left: Clean Skill List */}
          <aside className="card">
            <h3 style={{ marginBottom: "0.35rem" }}>Skills ({analysis.skills.length})</h3>
            <p className="muted" style={{ margin: "0 0 0.85rem 0", fontSize: "0.82rem" }}>
              {analysis.missing_skills.length} missing · {analysis.weak_or_in_progress_skills.length} developing ·{" "}
              {analysis.verified_mastered_skills.length} mastered
            </p>
            <div style={{ display: "flex", flexDirection: "column", gap: "0.5rem" }}>
              {analysis.skills.map((skill) => (
                <button
                  key={skill.skill_id}
                  type="button"
                  className={`skill-list-btn ${selectedSkillId === skill.skill_id ? "active" : ""}`}
                  onClick={() => {
                    setSelectedSkillId(skill.skill_id);
                    setPanelMode("resources");
                    setQuizResult(null);
                  }}
                >
                  <div style={{ minWidth: 0, flex: 1 }}>
                    <div style={{ fontWeight: 600 }}>{skill.skill_name}</div>
                    <div className="muted" style={{ fontSize: "0.75rem" }}>
                      Priority: {skill.priority_label}
                    </div>
                  </div>
                  {statusBadge(skill.status)}
                </button>
              ))}
            </div>
          </aside>

          {/* Right: Single Selected Skill Workspace */}
          {selectedSkill && (
            <section className="card">
              <div className="page-header" style={{ marginBottom: "1rem" }}>
                <div>
                  <div style={{ display: "flex", alignItems: "center", gap: "0.6rem", flexWrap: "wrap" }}>
                    <h3 style={{ margin: 0, fontSize: "1.3rem" }}>{selectedSkill.skill_name}</h3>
                    {statusBadge(selectedSkill.status)}
                  </div>
                  <p className="muted" style={{ margin: "0.3rem 0 0 0", fontSize: "0.84rem" }}>
                    Videos never auto-grant mastery — pass the quiz (&ge;66%) and submit a practical/project to unlock Verified Mastered.
                  </p>
                </div>
              </div>

              <div className="tabs">
                <button
                  type="button"
                  className={`tab-btn ${panelMode === "resources" ? "active" : ""}`}
                  onClick={() => setPanelMode("resources")}
                >
                  YouTube Educators ({selectedSkill.resources.length})
                </button>
                <button
                  type="button"
                  className={`tab-btn ${panelMode === "practical" ? "active" : ""}`}
                  onClick={() => setPanelMode("practical")}
                >
                  Practical &amp; Project
                </button>
                <button
                  type="button"
                  className={`tab-btn ${panelMode === "quiz" ? "active" : ""}`}
                  onClick={() => openQuiz(selectedSkill.skill_id)}
                >
                  Skill Assessment
                </button>
                <button
                  type="button"
                  className={`tab-btn ${panelMode === "cheatsheet" ? "active" : ""}`}
                  onClick={() => openCheatSheet(selectedSkill.skill_id)}
                >
                  15-Min Cheat Sheet
                </button>
              </div>

              {panelMode === "resources" && (
                <div className="stack">
                  {selectedSkill.resources.length === 0 ? (
                    <p className="muted">No resources match the selected language filter. Switch to English + Hindi above.</p>
                  ) : (
                    selectedSkill.resources.map((res) => (
                      <div key={res.id} className="card-soft" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "1rem", flexWrap: "wrap" }}>
                        <div>
                          <div style={{ display: "flex", gap: "0.45rem", alignItems: "center", marginBottom: "0.25rem" }}>
                            <strong>{res.educator_name}</strong>
                            <span className="badge badge-info">Step #{res.sequence_order}</span>
                            <span className="badge badge-warning">{res.language === "hi" ? "Hindi" : "English"} · {res.difficulty}</span>
                          </div>
                          <div className="muted">{res.title}</div>
                        </div>
                        <div style={{ display: "flex", gap: "0.6rem", alignItems: "center" }}>
                          <a href={res.youtube_url} target="_blank" rel="noreferrer" className="btn btn-secondary btn-sm">
                            Watch ↗
                          </a>
                          <button
                            type="button"
                            className={`btn btn-sm ${res.progress_status === "completed" ? "btn-secondary" : ""}`}
                            onClick={() =>
                              handleVideoStatus(res.id, res.progress_status === "completed" ? "in_progress" : "completed")
                            }
                          >
                            {res.progress_status === "completed" ? "Watched ✓" : "Mark Watched"}
                          </button>
                        </div>
                      </div>
                    ))
                  )}
                </div>
              )}

              {panelMode === "practical" && (
                <div className="stack">
                  <div className="grid-2">
                    <div className="card-soft">
                      <strong>Practical Exercise</strong>
                      <p className="muted" style={{ margin: "0.35rem 0 0 0" }}>{selectedSkill.practical_exercise}</p>
                    </div>
                    <div className="card-soft">
                      <strong>Project Recommendation</strong>
                      <p className="muted" style={{ margin: "0.35rem 0 0 0" }}>{selectedSkill.project_recommendation}</p>
                    </div>
                  </div>
                  <form onSubmit={submitPractical} className="card-soft">
                    <div className="grid-2">
                      <div className="field">
                        <label>Submission Type</label>
                        <select value={practicalType} onChange={(e) => setPracticalType(e.target.value)}>
                          <option value="exercise">Practical Exercise</option>
                          <option value="project">Project</option>
                        </select>
                      </div>
                      <div className="field">
                        <label>Title</label>
                        <input value={practicalTitle} onChange={(e) => setPracticalTitle(e.target.value)} placeholder={`${selectedSkill.skill_name} Project`} />
                      </div>
                    </div>
                    <div className="field">
                      <label>GitHub / Project Link (optional)</label>
                      <input value={projectUrl} onChange={(e) => setProjectUrl(e.target.value)} placeholder="https://github.com/..." />
                    </div>
                    <div className="field">
                      <label>Notes</label>
                      <textarea rows={2} value={submissionText} onChange={(e) => setSubmissionText(e.target.value)} />
                    </div>
                    <div style={{ display: "flex", gap: "0.6rem", flexWrap: "wrap" }}>
                      <button type="submit" className="btn">Submit Practical / Project</button>
                      <button type="button" className="btn btn-secondary" onClick={handleGenerateReadme}>
                        Generate README &amp; Talking Points
                      </button>
                    </div>
                  </form>

                  <form onSubmit={handleVerifyGitHub} className="card-soft">
                    <strong>Verify via GitHub Repository</strong>
                    <p className="muted" style={{ margin: "0.25rem 0 0.6rem" }}>
                      Inspects README, languages, tests, and CI config as verified project proof.
                    </p>
                    <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
                      <input
                        value={githubUrl}
                        onChange={(e) => setGithubUrl(e.target.value)}
                        placeholder="https://github.com/username/repository"
                        style={{ flex: 1, minWidth: "min(220px, 100%)" }}
                      />
                      <button type="submit" className="btn btn-secondary">Verify GitHub Repo</button>
                    </div>
                    {githubResult && (
                      <div className="muted" style={{ marginTop: "0.6rem", fontSize: "0.85rem" }}>
                        <strong>Proof Score: {githubResult.proof_score}/100</strong> · Languages:{" "}
                        {githubResult.languages.join(", ") || "N/A"} · README: {githubResult.checks.has_readme ? "✓" : "✕"} · Tests:{" "}
                        {githubResult.checks.has_tests ? "✓" : "✕"} · CI/Docker: {githubResult.checks.has_ci_or_docker ? "✓" : "✕"}
                      </div>
                    )}
                  </form>

                  {readmeOutput && (
                    <div className="card-soft">
                      <strong>Interview Talking Points</strong>
                      <ul style={{ paddingLeft: "1.15rem", fontSize: "0.86rem" }}>
                        {readmeOutput.talking_points.map((tp, i) => (
                          <li key={i}>{tp}</li>
                        ))}
                      </ul>
                      <strong>Generated README.md</strong>
                      <textarea rows={7} readOnly value={readmeOutput.readme_markdown} style={{ fontFamily: "ui-monospace, monospace", fontSize: "0.82rem", marginTop: "0.4rem" }} />
                    </div>
                  )}
                </div>
              )}

              {panelMode === "cheatsheet" && cheatSheet && (
                <div className="stack">
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.5rem" }}>
                    <strong>15-Minute Pre-Interview Cheat Sheet: {cheatSheet.skill_name}</strong>
                    <div style={{ display: "flex", gap: "0.45rem", flexWrap: "wrap" }}>
                      <button
                        type="button"
                        className="btn btn-secondary btn-sm"
                        onClick={() => {
                          const next = cheatLang === "en" ? "hi" : "en";
                          setCheatLang(next);
                          openCheatSheet(selectedSkill.skill_id, next);
                        }}
                      >
                        Language: {cheatLang === "hi" ? "Hindi / Hinglish" : "English"}
                      </button>
                      <button type="button" className="btn btn-secondary btn-sm" onClick={handleDownloadCheatSheet}>
                        Download .md
                      </button>
                    </div>
                  </div>
                  <div className="card-soft">
                    <strong>Core Concepts</strong>
                    <ul style={{ paddingLeft: "1.15rem", marginBottom: 0 }}>
                      {cheatSheet.core_concepts.map((c, i) => <li key={i}>{c}</li>)}
                    </ul>
                  </div>
                  <div className="card-soft">
                    <strong>Common Pitfalls</strong>
                    <ul style={{ paddingLeft: "1.15rem", marginBottom: 0 }}>
                      {cheatSheet.pitfalls.map((p, i) => <li key={i}>{p}</li>)}
                    </ul>
                  </div>
                  <div className="card-soft">
                    <strong>Rapid-Fire Q&amp;A</strong>
                    {cheatSheet.rapid_qa.map((qa, i) => (
                      <div key={i} style={{ marginTop: "0.5rem", fontSize: "0.88rem" }}>
                        <div><strong>Q:</strong> {qa.q}</div>
                        <div className="muted"><strong>A:</strong> {qa.a}</div>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {panelMode === "quiz" && activeQuiz && (
                <form onSubmit={submitQuiz} className="stack">
                  {activeQuiz.questions.map((q, idx) => (
                    <div key={q.id} className="card-soft">
                      <p style={{ margin: "0 0 0.5rem 0", fontWeight: 600 }}>
                        {idx + 1}. {q.prompt}
                      </p>
                      {q.options.map((opt) => (
                        <label key={opt} style={{ display: "flex", gap: "0.5rem", alignItems: "center", marginBottom: "0.35rem", cursor: "pointer" }}>
                          <input
                            type="radio"
                            name={q.id}
                            value={opt}
                            checked={quizAnswers[q.id] === opt}
                            onChange={() => setQuizAnswers({ ...quizAnswers, [q.id]: opt })}
                            style={{ width: "auto" }}
                          />
                          <span>{opt}</span>
                        </label>
                      ))}
                    </div>
                  ))}
                  <div>
                    <button type="submit" className="btn">Submit Assessment</button>
                  </div>
                  {quizResult && (
                    <div className={`alert ${quizResult.passed ? "alert-success" : "alert-warning"}`}>
                      <strong>Score: {quizResult.score}%</strong> — {quizResult.passed ? "Passed!" : "Needs review."} Status:{" "}
                      <strong>{quizResult.skill_status}</strong>
                    </div>
                  )}
                </form>
              )}
            </section>
          )}
        </div>
      )}
    </div>
  );
}
