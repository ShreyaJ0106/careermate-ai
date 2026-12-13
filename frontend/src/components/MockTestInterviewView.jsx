import React, { useEffect, useRef, useState } from "react";
import { api } from "../api";
import { useI18n } from "../i18n";
import {
  flushOfflineFlashcardReviews,
  loadOfflineFlashcards,
  queueOfflineFlashcardReview,
  saveOfflineFlashcards,
} from "../offlineCache";

const ALL_Q_TYPES = [
  { id: "mcq", label: "MCQ" },
  { id: "aptitude", label: "Aptitude" },
  { id: "logical", label: "Logical" },
  { id: "coding", label: "Coding" },
  { id: "technical", label: "Technical" },
  { id: "scenario", label: "Scenario" },
];

export default function MockTestInterviewView({ jobs, initialJobId = "" }) {
  const { t } = useI18n();
  const [subTab, setSubTab] = useState("mock"); // mock | interview | dashboard
  const [selectedJobId, setSelectedJobId] = useState(initialJobId ? String(initialJobId) : "");
  const [showCustomJD, setShowCustomJD] = useState(false);
  const [companyName, setCompanyName] = useState("");
  const [roleTitle, setRoleTitle] = useState("Full Stack Developer");
  const [jdText, setJdText] = useState("");
  const [jdAnalysis, setJdAnalysis] = useState(null);
  const [error, setError] = useState("");

  // Mock test state
  const [difficulty, setDifficulty] = useState("medium");
  const [isTimed, setIsTimed] = useState(true);
  const [durationMinutes, setDurationMinutes] = useState(25);
  const [questionCount, setQuestionCount] = useState(6);
  const [selectedTypes, setSelectedTypes] = useState(ALL_Q_TYPES.map((t) => t.id));
  const [activeTest, setActiveTest] = useState(null);
  const [answers, setAnswers] = useState({});
  const [secondsLeft, setSecondsLeft] = useState(0);
  const [testHistory, setTestHistory] = useState([]);

  // Interview state
  const [interviewMode, setInterviewMode] = useState("technical");
  const [interviewLanguage, setInterviewLanguage] = useState("en");
  const [maxQuestions, setMaxQuestions] = useState(4);
  const [activeInterview, setActiveInterview] = useState(null);
  const [interviewHistory, setInterviewHistory] = useState([]);
  const [answerDraft, setAnswerDraft] = useState("");
  const [inputMode, setInputMode] = useState("text");
  const [isRecording, setIsRecording] = useState(false);
  const [voiceMetrics, setVoiceMetrics] = useState(null);
  const recognitionRef = useRef(null);
  const voiceStartRef = useRef(null);

  // Dashboard & Prep Plan state
  const [dashboard, setDashboard] = useState(null);
  const [jobPrepPlan, setJobPrepPlan] = useState(null);
  const [codingRuns, setCodingRuns] = useState({});
  const [microDrill, setMicroDrill] = useState(null);
  const [drillAnswers, setDrillAnswers] = useState({});
  const [drillResult, setDrillResult] = useState(null);
  const [flashcards, setFlashcards] = useState(null);
  const [flippedCardId, setFlippedCardId] = useState(null);
  const [activeLoop, setActiveLoop] = useState(null);
  const [loopHistory, setLoopHistory] = useState([]);
  const [loopAnswer, setLoopAnswer] = useState("");

  useEffect(() => {
    if (initialJobId) setSelectedJobId(String(initialJobId));
  }, [initialJobId]);

  useEffect(() => {
    loadLists();
    const handleOnline = async () => {
      const flushed = await flushOfflineFlashcardReviews(api.reviewFlashcard);
      if (flushed > 0) {
        try {
          const deck = await api.getFlashcards();
          setFlashcards(deck);
          saveOfflineFlashcards(deck);
        } catch {
          // ignore if still transitioning
        }
      }
    };
    window.addEventListener("online", handleOnline);
    return () => window.removeEventListener("online", handleOnline);
  }, []);

  async function loadLists() {
    try {
      await flushOfflineFlashcardReviews(api.reviewFlashcard);
      const [tests, interviews, dash, drill, deck, loops] = await Promise.all([
        api.listMockTests(),
        api.listInterviews(),
        api.getPrepDashboard(),
        api.getMicroDrills(),
        api.getFlashcards(),
        api.listInterviewLoops(),
      ]);
      setTestHistory(tests);
      setInterviewHistory(interviews);
      setDashboard(dash);
      setMicroDrill(drill);
      setFlashcards(deck);
      saveOfflineFlashcards(deck);
      setLoopHistory(loops);
    } catch (err) {
      const cachedDeck = loadOfflineFlashcards();
      if (cachedDeck) {
        setFlashcards(cachedDeck);
      } else {
        setError(err.message);
      }
    }
  }

  useEffect(() => {
    if (!activeTest || activeTest.status === "submitted" || !activeTest.is_timed || secondsLeft <= 0) return;
    const id = setInterval(() => setSecondsLeft((prev) => (prev > 0 ? prev - 1 : 0)), 1000);
    return () => clearInterval(id);
  }, [activeTest, secondsLeft]);

  function toggleType(typeId) {
    setSelectedTypes((prev) =>
      prev.includes(typeId) ? (prev.length > 1 ? prev.filter((x) => x !== typeId) : prev) : [...prev, typeId]
    );
  }

  async function handleAnalyzeJD() {
    setError("");
    try {
      const res = await api.analyzeJD({
        job_application_id: selectedJobId ? Number(selectedJobId) : null,
        company_name: companyName,
        role_title: roleTitle,
        job_description: jdText || null,
      });
      setJdAnalysis(res);
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleStartMockTest(e) {
    e.preventDefault();
    setError("");
    try {
      const res = await api.createMockTest({
        jd_analysis_id: jdAnalysis?.id || null,
        job_application_id: selectedJobId ? Number(selectedJobId) : null,
        role_title: roleTitle,
        job_description: jdText || null,
        difficulty,
        is_timed: isTimed,
        duration_minutes: Number(durationMinutes),
        question_count: Number(questionCount),
        question_types: selectedTypes,
      });
      setActiveTest(res);
      setAnswers({});
      setSecondsLeft(res.is_timed ? res.duration_minutes * 60 : 0);
      await loadLists();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleSubmitTest(e) {
    e.preventDefault();
    if (!activeTest) return;
    setError("");
    try {
      const graded = await api.submitMockTest(activeTest.id, answers);
      setActiveTest(graded);
      await loadLists();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleStartInterview(e) {
    e.preventDefault();
    setError("");
    try {
      const session = await api.startInterview({
        jd_analysis_id: jdAnalysis?.id || null,
        job_application_id: selectedJobId ? Number(selectedJobId) : null,
        company_name: companyName,
        role_title: roleTitle,
        job_description: jdText || null,
        mode: interviewMode,
        language: interviewLanguage,
        max_questions: Number(maxQuestions),
      });
      setActiveInterview(session);
      setAnswerDraft("");
      setVoiceMetrics(null);
      await loadLists();
    } catch (err) {
      setError(err.message);
    }
  }

  function startVoiceCapture() {
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRecognition) {
      setError("Voice capture requires Chrome or Edge SpeechRecognition. You can type your answer instead.");
      return;
    }
    setError("");
    const rec = new SpeechRecognition();
    rec.lang = "en-US";
    rec.interimResults = true;
    rec.continuous = true;
    voiceStartRef.current = Date.now();
    let finalTranscript = answerDraft ? `${answerDraft} ` : "";

    rec.onresult = (event) => {
      let interim = "";
      for (let i = event.resultIndex; i < event.results.length; i++) {
        const chunk = event.results[i][0].transcript;
        if (event.results[i].isFinal) finalTranscript += `${chunk} `;
        else interim += chunk;
      }
      setAnswerDraft((finalTranscript + interim).trim());
      setInputMode("voice");
    };
    rec.onerror = () => setIsRecording(false);
    rec.onend = () => {
      setIsRecording(false);
      const durationSec = Math.max(1, (Date.now() - (voiceStartRef.current || Date.now())) / 1000);
      const wc = finalTranscript.trim().split(/\s+/).filter(Boolean).length;
      setVoiceMetrics({
        duration_seconds: Number(durationSec.toFixed(1)),
        word_count: wc,
        words_per_minute: Number(((wc / durationSec) * 60).toFixed(1)),
        pause_count: 0,
      });
    };
    recognitionRef.current = rec;
    rec.start();
    setIsRecording(true);
  }

  function stopVoiceCapture() {
    if (recognitionRef.current) recognitionRef.current.stop();
    setIsRecording(false);
  }

  async function handleSubmitInterviewAnswer(e) {
    e.preventDefault();
    if (!activeInterview || !answerDraft.trim()) return;
    setError("");
    try {
      const updated = await api.respondInterview(activeInterview.id, {
        answer_text: answerDraft,
        input_mode: inputMode,
        speech_metrics: inputMode === "voice" ? voiceMetrics : null,
      });
      setActiveInterview(updated);
      setAnswerDraft("");
      setInputMode("text");
      setVoiceMetrics(null);
      await loadLists();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleGenerateJobPlan() {
    if (!selectedJobId) return;
    setError("");
    try {
      const plan = await api.generateJobPrepPlan(Number(selectedJobId));
      setJobPrepPlan(plan);
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleRunCoding(question) {
    setError("");
    const code = answers[question.id] ?? question.rubric?.starter_code ?? "";
    try {
      const res = await api.runCodingTests(question.id, code);
      setCodingRuns((prev) => ({ ...prev, [question.id]: res }));
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleSubmitMicroDrill(e) {
    e.preventDefault();
    setError("");
    try {
      const res = await api.submitMicroDrills(drillAnswers);
      setDrillResult(res);
      await loadLists();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleSyncFlashcards() {
    setError("");
    try {
      const deck = await api.syncMistakeFlashcards();
      setFlashcards(deck);
      saveOfflineFlashcards(deck);
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleReviewFlashcard(cardId, rating) {
    setError("");
    if (typeof navigator !== "undefined" && !navigator.onLine) {
      queueOfflineFlashcardReview(cardId, rating);
      setFlippedCardId(null);
      setFlashcards((prev) => {
        if (!prev) return prev;
        const remaining = (prev.due_cards || []).filter((c) => c.id !== cardId);
        const updated = { ...prev, due_cards: remaining, due_count: remaining.length };
        saveOfflineFlashcards(updated);
        return updated;
      });
      return;
    }
    try {
      await api.reviewFlashcard(cardId, rating);
      setFlippedCardId(null);
      const deck = await api.getFlashcards();
      setFlashcards(deck);
      saveOfflineFlashcards(deck);
    } catch (err) {
      queueOfflineFlashcardReview(cardId, rating);
      setError(`${err.message} (review queued offline)`);
    }
  }

  async function handleStartLoop(e) {
    e.preventDefault();
    setError("");
    try {
      const lp = await api.startInterviewLoop({
        company_name: companyName,
        role_title: roleTitle,
        job_description: jdText,
      });
      setActiveLoop(lp);
      setLoopAnswer("");
      await loadLists();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleRespondLoop(e) {
    e.preventDefault();
    if (!activeLoop?.active_session || !loopAnswer.trim()) return;
    setError("");
    try {
      await api.respondInterview(activeLoop.active_session.id, {
        answer_text: loopAnswer,
        input_mode: "text",
      });
      setLoopAnswer("");
      const loops = await api.listInterviewLoops();
      setLoopHistory(loops);
      const refreshed = loops.find((l) => l.id === activeLoop.id);
      if (refreshed) setActiveLoop(refreshed);
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleAdvanceLoop() {
    if (!activeLoop) return;
    setError("");
    try {
      const updated = await api.advanceInterviewLoop(activeLoop.id);
      setActiveLoop(updated);
      await loadLists();
    } catch (err) {
      setError(err.message);
    }
  }

  function formatTimer(secs) {
    return `${String(Math.floor(secs / 60)).padStart(2, "0")}:${String(secs % 60).padStart(2, "0")}`;
  }

  const jobTargetBlock = (
    <div className="card-soft" style={{ marginBottom: "1rem" }}>
      <div className="grid-2" style={{ alignItems: "end" }}>
        <div className="field" style={{ marginBottom: 0 }}>
          <label htmlFor="prep-job-select">Target Job</label>
          <select id="prep-job-select" value={selectedJobId} onChange={(e) => setSelectedJobId(e.target.value)}>
            <option value="">-- Custom Role / Paste JD --</option>
            {jobs.map((j) => (
              <option key={j.id} value={j.id}>
                {j.company_name} — {j.role_title}
              </option>
            ))}
          </select>
        </div>
        <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
          <button type="button" className="btn btn-secondary btn-sm" onClick={() => setShowCustomJD((v) => !v)}>
            {showCustomJD ? "Hide JD Details" : "Customize JD / Analyze"}
          </button>
          {selectedJobId && (
            <button type="button" className="btn btn-secondary btn-sm" onClick={handleGenerateJobPlan}>
              Build Job Prep Plan
            </button>
          )}
        </div>
      </div>

      {showCustomJD && (
        <div style={{ marginTop: "0.85rem" }}>
          {!selectedJobId && (
            <div className="grid-2">
              <div className="field">
                <label>Company</label>
                <input value={companyName} onChange={(e) => setCompanyName(e.target.value)} placeholder="e.g. Stripe" />
              </div>
              <div className="field">
                <label>Role Title</label>
                <input value={roleTitle} onChange={(e) => setRoleTitle(e.target.value)} />
              </div>
            </div>
          )}
          {!selectedJobId && (
            <div className="field">
              <label>Job Description</label>
              <textarea rows={3} value={jdText} onChange={(e) => setJdText(e.target.value)} placeholder="Paste JD text..." />
            </div>
          )}
          <button type="button" className="btn btn-secondary btn-sm" onClick={handleAnalyzeJD}>
            Extract Skills &amp; Topics
          </button>
          {jdAnalysis && (
            <p className="muted" style={{ margin: "0.6rem 0 0 0", fontSize: "0.85rem" }}>
              <strong>Skills:</strong> {jdAnalysis.required_skills.join(", ")} · <strong>Topics:</strong>{" "}
              {jdAnalysis.interview_topics.join(", ")}
            </p>
          )}
        </div>
      )}
    </div>
  );

  return (
    <div>
      <div className="page-header">
        <div>
          <h2>{t("prepTitle")}</h2>
          <p className="muted">Practice job-specific assessments, run 1-on-1 AI interviews, and review performance trends.</p>
        </div>
        <div className="tabs" style={{ marginBottom: 0 }}>
          <button type="button" className={`tab-btn ${subTab === "mock" ? "active" : ""}`} onClick={() => setSubTab("mock")}>
            {t("mockTests")}
          </button>
          <button type="button" className={`tab-btn ${subTab === "interview" ? "active" : ""}`} onClick={() => setSubTab("interview")}>
            {t("aiInterviews")}
          </button>
          <button type="button" className={`tab-btn ${subTab === "loop" ? "active" : ""}`} onClick={() => setSubTab("loop")}>
            {t("loop3")}
          </button>
          <button type="button" className={`tab-btn ${subTab === "drill" ? "active" : ""}`} onClick={() => setSubTab("drill")}>
            {t("dailyDrill")} {microDrill ? `(${microDrill.streak_days}d)` : ""}
          </button>
          <button type="button" className={`tab-btn ${subTab === "flashcards" ? "active" : ""}`} onClick={() => setSubTab("flashcards")}>
            {t("flashcards")} {flashcards ? `(${flashcards.due_count})` : ""}
          </button>
          <button type="button" className={`tab-btn ${subTab === "dashboard" ? "active" : ""}`} onClick={() => setSubTab("dashboard")}>
            {t("performance")}
          </button>
        </div>
      </div>

      {error && <div className="alert alert-error" role="alert">{error}</div>}

      {subTab === "mock" && (
        <div className="stack">
          {!activeTest ? (
            <section className="card">
              <h3>Configure Mock Test</h3>
              {jobTargetBlock}
              <form onSubmit={handleStartMockTest}>
                <div className="grid-4">
                  <div className="field">
                    <label>Difficulty</label>
                    <select value={difficulty} onChange={(e) => setDifficulty(e.target.value)}>
                      <option value="easy">Easy</option>
                      <option value="medium">Medium</option>
                      <option value="hard">Hard</option>
                    </select>
                  </div>
                  <div className="field">
                    <label>Timer</label>
                    <select value={isTimed ? "timed" : "untimed"} onChange={(e) => setIsTimed(e.target.value === "timed")}>
                      <option value="timed">Timed</option>
                      <option value="untimed">Untimed</option>
                    </select>
                  </div>
                  <div className="field">
                    <label>Minutes</label>
                    <input type="number" min={5} max={180} disabled={!isTimed} value={durationMinutes} onChange={(e) => setDurationMinutes(e.target.value)} />
                  </div>
                  <div className="field">
                    <label>Questions</label>
                    <input type="number" min={4} max={20} value={questionCount} onChange={(e) => setQuestionCount(e.target.value)} />
                  </div>
                </div>
                <div className="field">
                  <label>Question Types</label>
                  <div style={{ display: "flex", flexWrap: "wrap", gap: "0.45rem" }}>
                    {ALL_Q_TYPES.map((qt) => (
                      <button
                        key={qt.id}
                        type="button"
                        className={`btn btn-sm ${selectedTypes.includes(qt.id) ? "" : "btn-secondary"}`}
                        onClick={() => toggleType(qt.id)}
                      >
                        {qt.label}
                      </button>
                    ))}
                  </div>
                </div>
                <button type="submit" className="btn">Start Mock Test</button>
              </form>
            </section>
          ) : (
            <section className="card">
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.75rem", marginBottom: "1rem" }}>
                <div>
                  <h3 style={{ margin: 0 }}>{activeTest.title}</h3>
                  <span className="muted">
                    {activeTest.difficulty} · {activeTest.is_timed ? `Time left: ${formatTimer(secondsLeft)}` : "Untimed"}
                  </span>
                </div>
                <div style={{ display: "flex", gap: "0.6rem", alignItems: "center" }}>
                  {activeTest.status === "submitted" && (
                    <span className={`badge ${activeTest.percentage >= 70 ? "badge-success" : "badge-warning"}`}>
                      {activeTest.percentage}% ({activeTest.total_score}/{activeTest.max_score})
                    </span>
                  )}
                  <button type="button" className="btn btn-secondary btn-sm" onClick={() => setActiveTest(null)}>
                    New Test
                  </button>
                </div>
              </div>

              <form onSubmit={handleSubmitTest} className="stack">
                {activeTest.questions.map((q) => (
                  <div key={q.id} className="card-soft">
                    <div style={{ display: "flex", justifyContent: "space-between", marginBottom: "0.35rem" }}>
                      <span className="badge badge-info">
                        {q.question_type.toUpperCase()}
                        {q.rubric?.language ? ` (${q.rubric.language.toUpperCase()})` : ""} · {q.topic}
                      </span>
                      <span className="muted">{q.max_points} pts</span>
                    </div>
                    <p style={{ fontWeight: 600, margin: "0 0 0.6rem 0" }}>
                      {q.order_index}. {q.prompt}
                    </p>
                    {q.options?.length > 0 ? (
                      q.options.map((opt) => (
                        <label key={opt} style={{ display: "flex", alignItems: "center", gap: "0.5rem", marginBottom: "0.35rem", cursor: "pointer" }}>
                          <input
                            type="radio"
                            name={`q-${q.id}`}
                            disabled={activeTest.status === "submitted"}
                            checked={(activeTest.status === "submitted" ? q.student_answer : answers[q.id]) === opt}
                            onChange={() => setAnswers({ ...answers, [q.id]: opt })}
                            style={{ width: "auto" }}
                          />
                          <span>{opt}</span>
                        </label>
                      ))
                    ) : (
                      <div>
                        <textarea
                          rows={q.question_type === "coding" ? 7 : 3}
                          style={q.question_type === "coding" ? { fontFamily: "ui-monospace, monospace", fontSize: "0.85rem" } : undefined}
                          disabled={activeTest.status === "submitted"}
                          value={
                            activeTest.status === "submitted"
                              ? q.student_answer
                              : answers[q.id] ?? q.rubric?.starter_code ?? ""
                          }
                          onChange={(e) => setAnswers({ ...answers, [q.id]: e.target.value })}
                          placeholder="Write your response..."
                        />
                        {q.question_type === "coding" && (q.rubric?.test_cases || q.rubric?.language === "sql") && activeTest.status !== "submitted" && (
                          <div style={{ marginTop: "0.55rem" }}>
                            <button type="button" className="btn btn-secondary btn-sm" onClick={() => handleRunCoding(q)}>
                              {q.rubric?.language === "sql"
                                ? "Run SQL Query"
                                : q.rubric?.language === "javascript"
                                ? "Run JS Tests"
                                : "Run Python Tests"}
                            </button>
                            {codingRuns[q.id] && (
                              <div className="card-soft" style={{ marginTop: "0.5rem", fontSize: "0.84rem" }}>
                                <strong>
                                  Passed {codingRuns[q.id].passed_count}/{codingRuns[q.id].total_count} test cases
                                </strong>
                                {codingRuns[q.id].results.map((r, idx) => (
                                  <div key={idx} style={{ color: r.passed ? "var(--success-text, #15803d)" : "var(--danger-text, #b91c1c)", marginTop: "0.2rem" }}>
                                    {r.passed ? "✓" : "✕"} {r.name} {r.error ? `— ${r.error}` : !r.passed ? `(expected ${JSON.stringify(r.expected)}, got ${JSON.stringify(r.actual)})` : ""}
                                  </div>
                                ))}
                              </div>
                            )}
                          </div>
                        )}
                      </div>
                    )}
                    {activeTest.status === "submitted" && (
                      <div className={`alert ${q.is_correct ? "alert-success" : "alert-warning"}`} style={{ marginTop: "0.65rem", marginBottom: 0 }}>
                        <div><strong>{q.score_awarded}/{q.max_points}</strong> — {q.ai_feedback}</div>
                        <div className="muted" style={{ color: "#e2e8f0", marginTop: "0.25rem" }}>
                          <strong>Expected:</strong> {q.correct_answer}
                        </div>
                      </div>
                    )}
                  </div>
                ))}
                {activeTest.status !== "submitted" && (
                  <div><button type="submit" className="btn">Submit &amp; Grade Test</button></div>
                )}
              </form>
            </section>
          )}
        </div>
      )}

      {subTab === "interview" && (
        <div className="stack">
          {!activeInterview ? (
            <section className="card">
              <h3>Start AI Interview</h3>
              {jobTargetBlock}
              <form onSubmit={handleStartInterview} className="grid-4" style={{ alignItems: "end" }}>
                <div className="field" style={{ marginBottom: 0 }}>
                  <label>Mode</label>
                  <select value={interviewMode} onChange={(e) => setInterviewMode(e.target.value)}>
                    <option value="technical">Technical</option>
                    <option value="grill_me">Resume &ldquo;Grill Me&rdquo; Mode</option>
                    <option value="system_design">System Design</option>
                    <option value="hr">HR</option>
                    <option value="behavioral">Behavioral (STAR)</option>
                    <option value="managerial">Managerial</option>
                  </select>
                </div>
                <div className="field" style={{ marginBottom: 0 }}>
                  <label>Language</label>
                  <select value={interviewLanguage} onChange={(e) => setInterviewLanguage(e.target.value)}>
                    <option value="en">English</option>
                    <option value="hi">Hindi / Hinglish</option>
                  </select>
                </div>
                <div className="field" style={{ marginBottom: 0 }}>
                  <label>Questions</label>
                  <select value={maxQuestions} onChange={(e) => setMaxQuestions(e.target.value)}>
                    <option value={3}>3 Questions</option>
                    <option value={4}>4 Questions</option>
                    <option value={5}>5 Questions</option>
                  </select>
                </div>
                <button type="submit" className="btn">Start AI Interview</button>
              </form>
            </section>
          ) : (
            <section className="card">
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.6rem", marginBottom: "0.75rem" }}>
                <div>
                  <h3 style={{ margin: 0 }}>{activeInterview.mode.toUpperCase()} Interview — {activeInterview.role_title}</h3>
                  <span className="muted">
                    Question {activeInterview.current_question_index} of {activeInterview.max_questions} · {activeInterview.status}
                  </span>
                </div>
                <button type="button" className="btn btn-secondary btn-sm" onClick={() => setActiveInterview(null)}>
                  New Session
                </button>
              </div>

              <div className="alert alert-info">{activeInterview.measurement_disclaimer}</div>

              <div className="stack">
                {activeInterview.turns.filter((t) => t.answer_text).map((turn) => (
                  <div key={turn.id} className="card-soft">
                    <div style={{ display: "flex", justifyContent: "space-between" }}>
                      <strong>Turn {turn.turn_number} · {turn.topic}</strong>
                      <span className="badge badge-success">{turn.overall_turn_score}/10</span>
                    </div>
                    <p style={{ margin: "0.35rem 0", fontWeight: 600 }}>Q: {turn.question_text}</p>
                    <p className="muted" style={{ margin: "0 0 0.35rem 0" }}>Your Answer ({turn.input_mode}): {turn.answer_text}</p>
                    {turn.speech_metrics && (
                      <div style={{ display: "flex", flexWrap: "wrap", gap: "0.35rem", marginBottom: "0.4rem" }}>
                        <span className="badge badge-info">{turn.speech_metrics.word_count || 0} words</span>
                        {turn.speech_metrics.words_per_minute > 0 && (
                          <span className="badge badge-info">{turn.speech_metrics.words_per_minute} WPM</span>
                        )}
                        <span className="badge badge-warning">Fillers: {turn.speech_metrics.filler_word_count || 0}</span>
                        {turn.speech_metrics.star_elements?.measurable_result && (
                          <span className="badge badge-success">Quantified Result Detected</span>
                        )}
                      </div>
                    )}
                    <p style={{ margin: "0.25rem 0", fontSize: "0.88rem" }}><strong>Feedback:</strong> {turn.feedback_text}</p>
                    <p className="muted" style={{ margin: 0, fontSize: "0.85rem" }}><strong>Sample Improved:</strong> {turn.sample_improved_answer}</p>
                  </div>
                ))}

                {activeInterview.current_question && activeInterview.status === "active" && (
                  <form onSubmit={handleSubmitInterviewAnswer} className="card-soft">
                    <span className="badge badge-info">
                      Question #{activeInterview.current_question.turn_number}
                      {activeInterview.current_question.is_follow_up ? " · Follow-Up" : ""}
                    </span>
                    <p style={{ fontWeight: 700, fontSize: "1.05rem" }}>{activeInterview.current_question.question_text}</p>
                    <textarea
                      rows={4}
                      value={answerDraft}
                      onChange={(e) => setAnswerDraft(e.target.value)}
                      placeholder="Type or dictate your response..."
                    />
                    <div style={{ display: "flex", gap: "0.6rem", marginTop: "0.75rem" }}>
                      <button type="submit" className="btn" disabled={!answerDraft.trim()}>Submit Answer</button>
                      {!isRecording ? (
                        <button type="button" className="btn btn-secondary" onClick={startVoiceCapture}>Voice Answer</button>
                      ) : (
                        <button type="button" className="btn btn-danger" onClick={stopVoiceCapture}>Stop Voice</button>
                      )}
                    </div>
                  </form>
                )}
              </div>
            </section>
          )}
        </div>
      )}

      {subTab === "loop" && (
        <div className="stack">
          {!activeLoop ? (
            <section className="card">
              <h3>Full 3-Round Interview Loop Simulator</h3>
              <p className="muted">
                Simulates Round 1 (HR Screening) → Round 2 (Technical) → Round 3 (System Design) with a combined Hire / Lean Hire / Prep More scorecard.
              </p>
              <form onSubmit={handleStartLoop} className="grid-3" style={{ alignItems: "end" }}>
                <div className="field" style={{ marginBottom: 0 }}>
                  <label>Company (optional)</label>
                  <input value={companyName} onChange={(e) => setCompanyName(e.target.value)} placeholder="Acme Tech" />
                </div>
                <div className="field" style={{ marginBottom: 0 }}>
                  <label>Target Role<span className="required-star" aria-hidden="true">*</span></label>
                  <input required value={roleTitle} onChange={(e) => setRoleTitle(e.target.value)} />
                </div>
                <button type="submit" className="btn">Start 3-Round Loop</button>
              </form>
              {loopHistory.length > 0 && (
                <div style={{ marginTop: "1.1rem" }}>
                  <strong>Previous Loops</strong>
                  {loopHistory.slice(0, 3).map((lp) => (
                    <div key={lp.id} className="card-soft" style={{ marginTop: "0.5rem", display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                      <div>
                        <strong>{lp.role_title}</strong> ({lp.verdict}) · Combined: {lp.combined_score}/10
                      </div>
                      <button type="button" className="btn btn-secondary btn-sm" onClick={() => setActiveLoop(lp)}>
                        Open
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </section>
          ) : (
            <section className="card">
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.5rem", marginBottom: "1rem" }}>
                <div>
                  <h3 style={{ margin: 0 }}>{activeLoop.role_title} — 3-Round Loop</h3>
                  <span className="muted">Round {activeLoop.current_round}/3 · Verdict: <strong>{activeLoop.verdict}</strong></span>
                </div>
                <div style={{ display: "flex", gap: "0.5rem" }}>
                  {activeLoop.status === "completed" && (
                    <span className="badge badge-success">Combined: {activeLoop.combined_score}/10 ({activeLoop.verdict})</span>
                  )}
                  <button type="button" className="btn btn-secondary btn-sm" onClick={() => setActiveLoop(null)}>Back</button>
                </div>
              </div>

              <div className="grid-3" style={{ marginBottom: "1rem" }}>
                {activeLoop.rounds.map((r) => (
                  <div key={r.round} className="card-soft">
                    <strong>{r.label}</strong>
                    <div className="muted">
                      {r.session.status === "completed" ? `Score: ${r.session.overall_score}/10` : "In Progress"}
                    </div>
                  </div>
                ))}
              </div>

              {activeLoop.active_session?.status === "active" && activeLoop.active_session.current_question ? (
                <form onSubmit={handleRespondLoop} className="card-soft">
                  <span className="badge badge-info">
                    Round {activeLoop.current_round} · Question {activeLoop.active_session.current_question.turn_number}
                  </span>
                  <p style={{ fontWeight: 600 }}>{activeLoop.active_session.current_question.question_text}</p>
                  <textarea rows={4} value={loopAnswer} onChange={(e) => setLoopAnswer(e.target.value)} placeholder="Type your round response..." />
                  <div style={{ marginTop: "0.65rem" }}>
                    <button type="submit" className="btn" disabled={!loopAnswer.trim()}>Submit Round Answer</button>
                  </div>
                </form>
              ) : (
                activeLoop.status !== "completed" && (
                  <button type="button" className="btn" onClick={handleAdvanceLoop}>
                    {activeLoop.rounds.length < 3 ? `Start Round ${activeLoop.rounds.length + 1} →` : "Compute Final Loop Scorecard"}
                  </button>
                )
              )}
            </section>
          )}
        </div>
      )}

      {subTab === "flashcards" && flashcards && (
        <section className="card">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.6rem", marginBottom: "1rem" }}>
            <div>
              <h3 style={{ margin: 0 }}>Spaced-Repetition Flashcards</h3>
              <p className="muted" style={{ margin: "0.25rem 0 0 0" }}>
                {flashcards.due_count} due now · {flashcards.total_cards} total (auto-generated from missed tests &amp; weak interview answers)
              </p>
            </div>
            <button type="button" className="btn btn-secondary btn-sm" onClick={handleSyncFlashcards}>
              Import Mistakes into Deck
            </button>
          </div>

          {flashcards.due_cards.length === 0 ? (
            <p className="muted">All caught up! No flashcards due right now.</p>
          ) : (
            (() => {
              const card = flashcards.due_cards[0];
              const isFlipped = flippedCardId === card.id;
              return (
                <div className="card-soft">
                  <div style={{ display: "flex", justifyContent: "space-between", marginBottom: "0.5rem" }}>
                    <span className="badge badge-info">{card.topic}</span>
                    <span className="muted">Source: {card.source} · Interval: {card.interval_days}d</span>
                  </div>
                  <p style={{ fontWeight: 700, fontSize: "1.05rem" }}>{card.front_prompt}</p>
                  {!isFlipped ? (
                    <button type="button" className="btn btn-secondary btn-sm" onClick={() => setFlippedCardId(card.id)}>
                      Show Answer
                    </button>
                  ) : (
                    <div>
                      <div className="alert alert-info" style={{ whiteSpace: "pre-line" }}>{card.back_answer}</div>
                      <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
                        <button type="button" className="btn btn-danger btn-sm" onClick={() => handleReviewFlashcard(card.id, "again")}>
                          Again (0d)
                        </button>
                        <button type="button" className="btn btn-secondary btn-sm" onClick={() => handleReviewFlashcard(card.id, "good")}>
                          Good
                        </button>
                        <button type="button" className="btn btn-sm" onClick={() => handleReviewFlashcard(card.id, "easy")}>
                          Easy
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              );
            })()
          )}
        </section>
      )}

      {subTab === "drill" && microDrill && (
        <section className="card">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.6rem", marginBottom: "1rem" }}>
            <div>
              <h3 style={{ margin: 0 }}>Daily 10-Minute Micro-Drill ({microDrill.drill_date})</h3>
              <p className="muted" style={{ margin: "0.25rem 0 0 0" }}>
                3 quick questions prioritized from your weak topics to keep momentum high.
              </p>
            </div>
            <span className="badge badge-success">Streak: {microDrill.streak_days} day(s)</span>
          </div>

          <form onSubmit={handleSubmitMicroDrill} className="stack">
            {microDrill.questions.map((q, idx) => (
              <div key={q.id} className="card-soft">
                <div style={{ marginBottom: "0.35rem" }}>
                  <span className="badge badge-info">{q.topic}</span>
                </div>
                <p style={{ fontWeight: 600, margin: "0 0 0.5rem 0" }}>
                  {idx + 1}. {q.prompt}
                </p>
                {q.options.map((opt) => (
                  <label key={opt} style={{ display: "flex", gap: "0.5rem", alignItems: "center", marginBottom: "0.35rem", cursor: "pointer" }}>
                    <input
                      type="radio"
                      name={q.id}
                      value={opt}
                      checked={drillAnswers[q.id] === opt}
                      onChange={() => setDrillAnswers({ ...drillAnswers, [q.id]: opt })}
                      style={{ width: "auto" }}
                    />
                    <span>{opt}</span>
                  </label>
                ))}
              </div>
            ))}
            <div>
              <button type="submit" className="btn">Submit Daily Drill</button>
            </div>
          </form>

          {drillResult && (
            <div className="alert alert-success" style={{ marginTop: "1rem", marginBottom: 0 }}>
              <strong>Score: {drillResult.score}/{drillResult.max_score} ({drillResult.percentage}%)</strong> · Current Streak: {drillResult.streak_days} day(s)
            </div>
          )}
        </section>
      )}

      {subTab === "dashboard" && (
        <div className="stack">
          {dashboard && (
            <>
              <div className="grid-4">
                <div className="card">
                  <div className="muted">Mock Tests</div>
                  <div className="stat-value">{dashboard.summary.total_mock_tests}</div>
                </div>
                <div className="card">
                  <div className="muted">Avg Test %</div>
                  <div className="stat-value">{dashboard.summary.average_mock_test_percentage}%</div>
                </div>
                <div className="card">
                  <div className="muted">AI Interviews</div>
                  <div className="stat-value">{dashboard.summary.total_interviews}</div>
                </div>
                <div className="card">
                  <div className="muted">Avg Interview</div>
                  <div className="stat-value">{dashboard.summary.average_interview_score}/10</div>
                </div>
              </div>

              <div className="grid-2">
                <section className="card">
                  <h3>Weak Areas &amp; Recommendations</h3>
                  {dashboard.weak_topics.length === 0 ? (
                    <p className="muted">No weak topics flagged yet.</p>
                  ) : (
                    dashboard.weak_topics.map((w) => (
                      <div key={w.topic} className="card-soft" style={{ marginBottom: "0.5rem" }}>
                        <strong>{w.topic}</strong> — {w.average_percentage}% avg
                      </div>
                    ))
                  )}
                  {dashboard.recommended_videos.slice(0, 3).map((v, i) => (
                    <div key={i} className="card-soft" style={{ marginTop: "0.5rem" }}>
                      <strong>{v.educator_name}:</strong>{" "}
                      <a href={v.youtube_url} target="_blank" rel="noreferrer">{v.title} ↗</a>
                    </div>
                  ))}
                </section>

                <section className="card">
                  <h3>Recent Practice History</h3>
                  {testHistory.slice(0, 3).map((t) => (
                    <div key={t.id} className="card-soft" style={{ marginBottom: "0.5rem", display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                      <div>
                        <strong>{t.title}</strong>
                        <div className="muted">{t.percentage}%</div>
                      </div>
                      <button type="button" className="btn btn-secondary btn-sm" onClick={() => { setActiveTest(t); setSubTab("mock"); }}>
                        Review
                      </button>
                    </div>
                  ))}
                  {interviewHistory.slice(0, 3).map((s) => (
                    <div key={s.id} className="card-soft" style={{ marginBottom: "0.5rem", display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                      <div>
                        <strong>{s.mode.toUpperCase()} — {s.role_title}</strong>
                        <div className="muted">{s.overall_score}/10</div>
                      </div>
                      <button type="button" className="btn btn-secondary btn-sm" onClick={() => { setActiveInterview(s); setSubTab("interview"); }}>
                        Open
                      </button>
                    </div>
                  ))}
                </section>
              </div>
            </>
          )}

          {jobPrepPlan && (
            <section className="card">
              <h3>{jobPrepPlan.title}</h3>
              <p className="muted">{jobPrepPlan.summary}</p>
            </section>
          )}
        </div>
      )}
    </div>
  );
}
