import React, { useEffect, useRef, useState } from "react";
import { api } from "../api";
import { useI18n } from "../i18n";

export default function TryAnalyzer({
  user,
  jobs = [],
  initialResumeText = "",
  onUnlockClick,
  onSavedToProfile,
}) {
  const { t } = useI18n();
  const [inputMode, setInputMode] = useState("upload"); // upload | paste
  const [selectedFile, setSelectedFile] = useState(null);
  const [resumeText, setResumeText] = useState(initialResumeText);
  const [selectedJobId, setSelectedJobId] = useState("");
  const [jobDescription, setJobDescription] = useState("");
  const [jobUrl, setJobUrl] = useState("");
  const [result, setResult] = useState(null);
  const [jdIntel, setJdIntel] = useState(null);
  const [versions, setVersions] = useState([]);
  const [coverLetterData, setCoverLetterData] = useState(null);
  const [tryConfig, setTryConfig] = useState({ captcha_enabled: false, turnstile_site_key: "" });
  const [captchaToken, setCaptchaToken] = useState("");
  const [honeypot, setHoneypot] = useState("");
  const [loading, setLoading] = useState(false);
  const [slowNotice, setSlowNotice] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const fileInputRef = useRef(null);
  const turnstileRef = useRef(null);

  useEffect(() => {
    if (!loading) {
      setSlowNotice(false);
      return;
    }
    const id = setTimeout(() => setSlowNotice(true), 4000);
    return () => clearTimeout(id);
  }, [loading]);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const jdParam = params.get("jd");
    if (jdParam) {
      setJobDescription(jdParam);
      setInputMode("paste");
    }
    if (user) {
      api.getResumeVersions().then((res) => setVersions(res.versions || [])).catch(() => {});
    } else {
      api.getTryConfig().then(setTryConfig).catch(() => {});
    }
  }, [user]);

  useEffect(() => {
    if (!tryConfig.captcha_enabled || !tryConfig.turnstile_site_key || user) return;
    const scriptId = "cf-turnstile-script";
    const renderWidget = () => {
      if (window.turnstile && turnstileRef.current) {
        turnstileRef.current.innerHTML = "";
        window.turnstile.render(turnstileRef.current, {
          sitekey: tryConfig.turnstile_site_key,
          callback: (tok) => setCaptchaToken(tok),
        });
      }
    };
    if (!document.getElementById(scriptId)) {
      const s = document.createElement("script");
      s.id = scriptId;
      s.src = "https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit";
      s.async = true;
      s.onload = renderWidget;
      document.head.appendChild(s);
    } else {
      renderWidget();
    }
  }, [tryConfig, user]);

  async function runSampleDemo() {
    setLoading(true);
    setError("");
    setNotice("");
    try {
      const fd = new FormData();
      fd.append("use_sample", "true");
      if (captchaToken) fd.append("captcha_token", captchaToken);
      if (honeypot) fd.append("website", honeypot);
      const data = await api.tryAnalyze(fd);
      setResult(data);
      if (data.sample_jd) setJobDescription(data.sample_jd);
      if (data.extracted_resume_text && !resumeText) {
        setResumeText(data.extracted_resume_text);
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function handleAnalyze(e) {
    e.preventDefault();
    setLoading(true);
    setError("");
    setNotice("");
    try {
      if (user && selectedJobId && inputMode === "paste") {
        const res = await api.checkResumeATS({
          resume_text: resumeText,
          job_application_id: Number(selectedJobId),
          save_to_profile: false,
        });
        setResult(res);
        api.checkJDIntel({ role_title: res.role_title, job_description: jobDescription || res.role_title }).then(setJdIntel).catch(() => {});
      } else if (user && selectedJobId && inputMode === "upload" && selectedFile) {
        const fd = new FormData();
        fd.append("file", selectedFile);
        fd.append("job_application_id", selectedJobId);
        fd.append("save_to_profile", "true");
        const res = await api.uploadResumeForATS(fd);
        setResult(res);
        api.checkJDIntel({ role_title: res.role_title, job_description: jobDescription || res.role_title }).then(setJdIntel).catch(() => {});
        setResumeText(res.extracted_resume_text || "");
        if (onSavedToProfile) await onSavedToProfile();
      } else {
        const fd = new FormData();
        if (inputMode === "upload" && selectedFile) {
          fd.append("file", selectedFile);
        } else {
          fd.append("resume_text", resumeText);
        }
        const selectedJob = jobs.find((j) => String(j.id) === String(selectedJobId));
        const jd = selectedJob ? `${selectedJob.role_title}\n${selectedJob.job_description}` : jobDescription;
        fd.append("job_description", jd);
        if (captchaToken) fd.append("captcha_token", captchaToken);
        if (honeypot) fd.append("website", honeypot);
        const res = await api.tryAnalyze(fd);
        setResult(res);
        if (user) {
          api.checkJDIntel({ role_title: res.role_title, job_description: jd }).then(setJdIntel).catch(() => {});
        }
        if (res.extracted_resume_text) setResumeText(res.extracted_resume_text);
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function handleSaveEditedResume() {
    if (!user) return;
    setLoading(true);
    setError("");
    setNotice("");
    try {
      const res = await api.checkResumeATS({
        resume_text: resumeText,
        job_application_id: selectedJobId ? Number(selectedJobId) : null,
        job_description: selectedJobId ? null : jobDescription,
        save_to_profile: true,
      });
      setResult(res);
      setNotice(`Saved updated resume to your profile. New ATS Score: ${res.ats_score}/100.`);
      const vRes = await api.getResumeVersions().catch(() => null);
      if (vRes) setVersions(vRes.versions || []);
      if (onSavedToProfile) await onSavedToProfile();
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function handleImportJobUrl() {
    if (!jobUrl.trim()) return;
    setLoading(true);
    setError("");
    setNotice("");
    try {
      const data = await api.importJobUrl(jobUrl.trim());
      setJobDescription(`${data.role_title}\n${data.job_description}`);
      setSelectedJobId("");
      setNotice(`Imported JD from URL (${data.extracted_skills.length} skills detected).`);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function handleDownloadPDF() {
    setError("");
    try {
      const blob = await api.exportResumePDF(resumeText);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "CareerMate-ATS-Resume.pdf";
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleGenerateCoverLetter() {
    setLoading(true);
    setError("");
    try {
      const res = await api.generateCoverLetter({
        resume_text: resumeText,
        job_application_id: selectedJobId ? Number(selectedJobId) : null,
        job_description: selectedJobId ? null : jobDescription,
      });
      setCoverLetterData(res);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  function appendSuggestion(snippet) {
    setResumeText((prev) => (prev ? `${prev.trim()}\n${snippet}` : snippet));
    setNotice("Added suggestion below. Click 'Save Changes & Re-Score' to update your ATS score.");
  }

  function toneForScore(score) {
    if (score >= 75) return "green";
    if (score >= 50) return "amber";
    return "red";
  }

  function strokeColor(tone) {
    if (tone === "green") return "#16a34a";
    if (tone === "amber") return "#f59e0b";
    return "#dc2626";
  }

  const canAnalyze =
    Boolean(jobDescription.trim() || selectedJobId) &&
    ((inputMode === "upload" && Boolean(selectedFile)) || (inputMode === "paste" && Boolean(resumeText.trim())));

  const matchedPills = result
    ? [...new Set([...(result.matched_skills || []), ...(result.matched_keywords || [])])]
    : [];
  const gapPills = result
    ? [...new Set([...(result.missing_skills || []), ...(result.missing_keywords || [])])]
    : [];

  return (
    <div>
      <header className="try-header">
        <h1 className="try-title">{t("tryHeadline")}</h1>
        <p className="try-subtitle">{t("trySubtitle")}</p>

        {!result && (
          <div>
            <button type="button" className="try-demo-btn" onClick={runSampleDemo} disabled={loading}>
              {loading ? "Analyzing..." : t("tryDemoBtn")}
            </button>
            <div className="try-demo-caption">Uses a sample resume · Free · No sign-up</div>
          </div>
        )}
      </header>

      {error && <div className="alert alert-error" role="alert">{error}</div>}
      {notice && <div className="alert alert-success" role="status" aria-live="polite">{notice}</div>}
      {slowNotice && (
        <div className="alert alert-info" role="status" aria-live="polite">
          {t("wakingServer")}
        </div>
      )}

      {!result ? (
        <>
          <div className="try-divider">or use your own resume</div>
          <p className="muted" style={{ fontSize: "0.78rem", margin: "0 0 0.75rem" }}>
            {t("requiredLegend")}
          </p>

          <form onSubmit={handleAnalyze} className="stack">
            <input
              type="text"
              name="website"
              tabIndex={-1}
              autoComplete="off"
              aria-hidden="true"
              value={honeypot}
              onChange={(e) => setHoneypot(e.target.value)}
              style={{ position: "absolute", left: "-9999px", width: "1px", height: "1px" }}
            />
            <div>
              <div className="try-resume-head">
                <span className="try-label">Your resume<span className="required-star" aria-hidden="true">*</span></span>
                <div className="seg-toggle" role="tablist" aria-label="Resume input method">
                  <button
                    type="button"
                    role="tab"
                    aria-selected={inputMode === "upload"}
                    className={`seg-btn ${inputMode === "upload" ? "active" : ""}`}
                    onClick={() => setInputMode("upload")}
                  >
                    Upload PDF
                  </button>
                  <button
                    type="button"
                    role="tab"
                    aria-selected={inputMode === "paste"}
                    className={`seg-btn ${inputMode === "paste" ? "active" : ""}`}
                    onClick={() => setInputMode("paste")}
                  >
                    Paste text
                  </button>
                </div>
              </div>

              {inputMode === "upload" ? (
                <div
                  className="dropzone"
                  role="button"
                  tabIndex={0}
                  onClick={() => fileInputRef.current?.click()}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" || e.key === " ") fileInputRef.current?.click();
                  }}
                >
                  <svg
                    className="dropzone-icon"
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="1.8"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  >
                    <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" />
                    <polyline points="17 8 12 3 7 8" />
                    <line x1="12" y1="3" x2="12" y2="15" />
                  </svg>
                  <div style={{ fontSize: "0.875rem", color: "var(--text-muted)" }}>
                    {selectedFile ? (
                      <strong>Selected: {selectedFile.name}</strong>
                    ) : (
                      <>
                        Click to upload your resume <strong>PDF</strong> (or DOCX / TXT)
                      </>
                    )}
                  </div>
                  <div style={{ fontSize: "0.75rem", color: "var(--text-muted)" }}>Max 5MB</div>
                  <input
                    ref={fileInputRef}
                    type="file"
                    accept=".pdf,.docx,.txt,.md"
                    style={{ display: "none" }}
                    onChange={(e) => setSelectedFile(e.target.files?.[0] || null)}
                  />
                </div>
              ) : (
                <textarea
                  className="try-textarea"
                  rows={6}
                  value={resumeText}
                  onChange={(e) => setResumeText(e.target.value)}
                  placeholder="Paste your resume text here..."
                />
              )}
            </div>

            {user && jobs.length > 0 && (
              <div className="field" style={{ marginBottom: 0 }}>
                <label htmlFor="try-saved-job">Saved job application (optional)</label>
                <select
                  id="try-saved-job"
                  value={selectedJobId}
                  onChange={(e) => setSelectedJobId(e.target.value)}
                >
                  <option value="">-- Paste job description below --</option>
                  {jobs.map((j) => (
                    <option key={j.id} value={j.id}>
                      {j.company_name} — {j.role_title}
                    </option>
                  ))}
                </select>
              </div>
            )}

            {!selectedJobId && (
              <div>
                {user && (
                  <div style={{ display: "flex", gap: "0.5rem", marginBottom: "0.65rem", flexWrap: "wrap" }}>
                    <input
                      value={jobUrl}
                      onChange={(e) => setJobUrl(e.target.value)}
                      placeholder="Optional: paste a job posting URL to auto-import JD..."
                      style={{ flex: 1, minWidth: "min(220px, 100%)" }}
                    />
                    <button type="button" className="btn btn-secondary btn-sm" onClick={handleImportJobUrl} disabled={loading || !jobUrl.trim()}>
                      Import URL
                    </button>
                  </div>
                )}
                <label htmlFor="try-jd" className="try-label" style={{ display: "block", marginBottom: "0.4rem" }}>
                  Job description<span className="required-star" aria-hidden="true">*</span>
                </label>
                <textarea
                  id="try-jd"
                  className="try-textarea"
                  rows={8}
                  value={jobDescription}
                  onChange={(e) => setJobDescription(e.target.value)}
                  placeholder="Paste the job description here..."
                />
              </div>
            )}

            {!user && tryConfig.captcha_enabled && (
              <div>
                {tryConfig.turnstile_site_key ? (
                  <div ref={turnstileRef} aria-label="Security verification widget" />
                ) : (
                  <p className="muted" style={{ fontSize: "0.8rem", margin: 0 }}>
                    CAPTCHA protection active (rate limit: {tryConfig.burst_limit_per_min}/min).
                  </p>
                )}
              </div>
            )}

            <div>
              <button type="submit" className="try-analyze-btn" disabled={!canAnalyze || loading}>
                {loading ? "Analyzing..." : t("analyzeMatch")}
              </button>
            </div>
          </form>
        </>
      ) : (
        <div>
          <button
            type="button"
            className="try-back-btn"
            onClick={() => {
              setResult(null);
              setNotice("");
            }}
          >
            ← Analyze a different job
          </button>

          {(() => {
            const score = Math.round(result.ats_score);
            const tone = toneForScore(score);
            const r = 40;
            const c = 2 * Math.PI * r;
            const offset = c - (score / 100) * c;

            return (
              <>
                {/* Score Donut + Diagnostic Narrative */}
                <div className="score-row">
                  <div className={`score-box ${tone}`}>
                    <div className="donut-wrap">
                      <svg width="96" height="96" style={{ transform: "rotate(-90deg)" }}>
                        <circle cx="48" cy="48" r={r} fill="none" stroke="#e5e7eb" strokeWidth="8" />
                        <circle
                          cx="48"
                          cy="48"
                          r={r}
                          fill="none"
                          stroke={strokeColor(tone)}
                          strokeWidth="8"
                          strokeDasharray={c}
                          strokeDashoffset={offset}
                          strokeLinecap="round"
                        />
                      </svg>
                      <div className="donut-center">
                        <span className="donut-num">{score}</span>
                        <span className="donut-sub">/ 100</span>
                      </div>
                    </div>
                    <div style={{ fontSize: "0.875rem", fontWeight: 600 }}>{result.verdict_label}</div>
                  </div>

                  <p style={{ margin: 0, fontSize: "0.92rem", lineHeight: 1.65, color: "var(--text)", paddingTop: "0.25rem" }}>
                    {result.diagnostic_narrative}
                  </p>
                </div>

                {/* Verdict Callout Banner */}
                <div className={`verdict-banner ${tone}`}>{result.verdict_banner}</div>

                {/* Skills Preview Card */}
                <section className="preview-card">
                  <div style={{ fontSize: "0.875rem", fontWeight: 600, marginBottom: "0.9rem" }}>Skills Preview</div>

                  <div style={{ marginBottom: "0.9rem" }}>
                    <div style={{ fontSize: "0.75rem", color: "#737373", marginBottom: "0.45rem" }}>Matched skills</div>
                    <div className="pill-list">
                      {matchedPills.length === 0 ? (
                        <span className="muted" style={{ fontSize: "0.8rem" }}>None detected yet</span>
                      ) : (
                        <>
                          {matchedPills.slice(0, 4).map((p) => (
                            <span key={p} className="pill-green">{p}</span>
                          ))}
                          {matchedPills.length > 4 && (
                            <span style={{ fontSize: "0.75rem", color: "#737373", fontStyle: "italic" }}>
                              +{matchedPills.length - 4} more
                            </span>
                          )}
                        </>
                      )}
                    </div>
                  </div>

                  <div>
                    <div style={{ fontSize: "0.75rem", color: "#737373", marginBottom: "0.45rem" }}>Critical gaps</div>
                    <div className="pill-list">
                      {gapPills.length === 0 ? (
                        <span className="pill-green">No critical skill gaps</span>
                      ) : (
                        gapPills.slice(0, 6).map((g) => (
                          <span key={g} className="pill-red">{g}</span>
                        ))
                      )}
                    </div>
                  </div>
                </section>

                {/* Guest Teaser Gate vs Logged-In Full ATS Editor */}
                {!user ? (
                  <div>
                    <div style={{ fontSize: "0.875rem", fontWeight: 600, color: "#737373", marginBottom: "0.75rem" }}>
                      Want the full picture?
                    </div>
                    <div className="teaser-gate">
                      <div className="teaser-blur">
                        <div style={{ fontWeight: 600, marginBottom: "0.5rem" }}>Full ATS Breakdown &amp; Required Edits</div>
                        <div className="pill-list" style={{ marginBottom: "1rem" }}>
                          <span className="pill-amber">Keywords 31/45</span>
                          <span className="pill-amber">Impact 14/20</span>
                          <span className="pill-amber">Sections 16/20</span>
                        </div>
                        <div className="grid-2">
                          <div className="card-soft">Tailored Summary &amp; Bullets</div>
                          <div className="card-soft">Skill Hub + Learning Roadmap</div>
                        </div>
                      </div>
                      <div className="teaser-overlay">
                        <div style={{ fontSize: "1rem", fontWeight: 600, color: "var(--text)", marginBottom: "0.35rem" }}>
                          {gapPills.length > 0
                            ? `You're missing ${gapPills.length} key skills — see exact fixes`
                            : "Unlock full ATS breakdown & resume editor"}
                        </div>
                        <div style={{ fontSize: "0.875rem", color: "#737373", marginBottom: "1rem" }}>
                          ATS breakdown · tailored bullets · Skill Hub · Notion roadmap sync
                        </div>
                        <button type="button" className="try-demo-btn" onClick={onUnlockClick}>
                          Unlock full analysis — free
                        </button>
                        <div style={{ fontSize: "0.75rem", color: "#737373", marginTop: "0.55rem" }}>
                          Free to start · Instant access
                        </div>
                      </div>
                    </div>
                  </div>
                ) : (
                  <div className="stack">
                    {/* Itemized ATS Breakdown */}
                    <section className="card">
                      <h3>Full ATS Breakdown</h3>
                      <div className="grid-4" style={{ marginBottom: "1rem" }}>
                        <div className="card-soft">
                          <div className="muted">Keywords &amp; Skills</div>
                          <div className="stat-value" style={{ fontSize: "1.3rem" }}>
                            {result.breakdown.keyword_skill_match.score}/{result.breakdown.keyword_skill_match.max}
                          </div>
                        </div>
                        <div className="card-soft">
                          <div className="muted">Sections</div>
                          <div className="stat-value" style={{ fontSize: "1.3rem" }}>
                            {result.breakdown.section_completeness.score}/{result.breakdown.section_completeness.max}
                          </div>
                        </div>
                        <div className="card-soft">
                          <div className="muted">Impact &amp; Metrics</div>
                          <div className="stat-value" style={{ fontSize: "1.3rem" }}>
                            {result.breakdown.impact_and_metrics.score}/{result.breakdown.impact_and_metrics.max}
                          </div>
                        </div>
                        <div className="card-soft">
                          <div className="muted">Formatting</div>
                          <div className="stat-value" style={{ fontSize: "1.3rem" }}>
                            {result.breakdown.formatting_readability.score}/{result.breakdown.formatting_readability.max}
                          </div>
                        </div>
                      </div>

                      {result.changes_required?.length > 0 && (
                        <div className="stack" style={{ gap: "0.55rem" }}>
                          <strong>Changes Required</strong>
                          {result.changes_required.map((ch, idx) => (
                            <div key={idx} className="card-soft" style={{ padding: "0.75rem 0.9rem", fontSize: "0.875rem" }}>
                              <span className={`badge ${ch.priority === "high" ? "badge-danger" : "badge-warning"}`}>
                                {ch.section}
                              </span>{" "}
                              {ch.change}
                            </div>
                          ))}
                        </div>
                      )}
                    </section>

                    {jdIntel && (
                      <section className="card">
                        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.5rem" }}>
                          <h3 style={{ margin: 0 }}>JD Seniority &amp; Red-Flag Detector</h3>
                          <span className="badge badge-info">Estimated Level: {jdIntel.estimated_level}</span>
                        </div>
                        <p className="muted" style={{ margin: "0.5rem 0" }}>{jdIntel.application_advice}</p>
                        {jdIntel.red_flags.length === 0 ? (
                          <span className="pill-green">No JD red flags detected</span>
                        ) : (
                          <div className="stack" style={{ gap: "0.45rem" }}>
                            {jdIntel.red_flags.map((rf, idx) => (
                              <div key={idx} className="card-soft" style={{ fontSize: "0.86rem" }}>
                                <span className={`badge ${rf.severity === "high" ? "badge-danger" : "badge-warning"}`}>
                                  {rf.severity.toUpperCase()}
                                </span>{" "}
                                {rf.flag}
                              </div>
                            ))}
                          </div>
                        )}
                      </section>
                    )}

                    {/* Editable Resume + Suggested Additions */}
                    <section className="card">
                      <h3>Edit Resume &amp; Re-Score ATS</h3>
                      <div className="card-soft" style={{ marginBottom: "1rem" }}>
                        <div style={{ fontSize: "0.84rem", marginBottom: "0.4rem" }}>
                          <strong>Tailored Summary:</strong> {result.suggested_summary}
                        </div>
                        <button
                          type="button"
                          className="btn btn-secondary btn-sm"
                          onClick={() => appendSuggestion(result.suggested_summary)}
                        >
                          + Insert Summary
                        </button>
                        {result.suggested_bullets?.map((b, idx) => (
                          <div key={idx} style={{ marginTop: "0.6rem" }}>
                            <div className="muted" style={{ fontSize: "0.84rem" }}>{b}</div>
                            <button
                              type="button"
                              className="btn btn-secondary btn-sm"
                              style={{ marginTop: "0.25rem" }}
                              onClick={() => appendSuggestion(b)}
                            >
                              + Insert Bullet
                            </button>
                          </div>
                        ))}
                      </div>

                      <textarea
                        className="try-textarea"
                        rows={8}
                        value={resumeText}
                        onChange={(e) => setResumeText(e.target.value)}
                      />
                      <div style={{ marginTop: "0.75rem", display: "flex", gap: "0.6rem", flexWrap: "wrap" }}>
                        <button
                          type="button"
                          className="btn"
                          disabled={loading || !resumeText.trim()}
                          onClick={handleSaveEditedResume}
                        >
                          {loading ? "Saving..." : "Save Changes & Re-Score ATS"}
                        </button>
                        <button
                          type="button"
                          className="btn btn-secondary"
                          disabled={!resumeText.trim()}
                          onClick={handleDownloadPDF}
                        >
                          Export ATS PDF
                        </button>
                        <button
                          type="button"
                          className="btn btn-secondary"
                          disabled={loading || !resumeText.trim()}
                          onClick={handleGenerateCoverLetter}
                        >
                          Generate Cover Letter &amp; DM
                        </button>
                      </div>
                    </section>

                    {coverLetterData && (
                      <section className="card">
                        <h3>Tailored Cover Letter &amp; Recruiter DM</h3>
                        <p className="muted" style={{ marginTop: 0 }}>
                          Honest framing for {coverLetterData.role_title} ({coverLetterData.company_name})
                        </p>
                        <textarea className="try-textarea" rows={7} readOnly value={coverLetterData.cover_letter} />
                        <div className="card-soft" style={{ marginTop: "0.75rem" }}>
                          <strong>LinkedIn / Recruiter DM:</strong>
                          <p style={{ margin: "0.35rem 0 0 0", fontSize: "0.88rem" }}>{coverLetterData.recruiter_dm}</p>
                        </div>
                      </section>
                    )}

                    {versions.length > 0 && (
                      <section className="card">
                        <h3>Resume Version History ({versions.length})</h3>
                        <div className="stack" style={{ gap: "0.5rem" }}>
                          {versions.slice(0, 5).map((v) => (
                            <div key={v.id} className="card-soft" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "0.6rem", flexWrap: "wrap" }}>
                              <div>
                                <strong>v{v.version_number}</strong> · {v.role_title} ·{" "}
                                <span className={`badge ${v.ats_score >= 75 ? "badge-success" : "badge-warning"}`}>
                                  ATS {v.ats_score}/100
                                </span>
                              </div>
                              <button
                                type="button"
                                className="btn btn-secondary btn-sm"
                                onClick={() => {
                                  setResumeText(v.resume_text);
                                  setNotice(`Loaded v${v.version_number} into the editor.`);
                                }}
                              >
                                Load Version
                              </button>
                            </div>
                          ))}
                        </div>
                      </section>
                    )}
                  </div>
                )}
              </>
            );
          })()}
        </div>
      )}
    </div>
  );
}
