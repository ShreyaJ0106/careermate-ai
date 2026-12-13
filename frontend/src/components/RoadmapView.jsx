import React, { useEffect, useState } from "react";
import { api } from "../api";
import { useI18n } from "../i18n";
import { loadOfflineRoadmap, saveOfflineRoadmap } from "../offlineCache";
import NotionView from "./NotionView";

export default function RoadmapView({ profile, jobs }) {
  const { t } = useI18n();
  const [subTab, setSubTab] = useState(() => {
    const params = new URLSearchParams(window.location.search);
    return params.has("notion_connected") || params.has("notion_error") ? "notion" : "plan";
  });
  const [showGenerator, setShowGenerator] = useState(false);
  const [selectedWeek, setSelectedWeek] = useState(1);

  const [targetRole, setTargetRole] = useState(profile?.target_role || "Full Stack Developer");
  const [weeklyHours, setWeeklyHours] = useState(profile?.weekly_hours || 10);
  const [language, setLanguage] = useState(profile?.preferred_language || "en");
  const [weeks, setWeeks] = useState(4);
  const [jobId, setJobId] = useState("");
  const [activeRoadmap, setActiveRoadmap] = useState(null);
  const [usingOfflineCache, setUsingOfflineCache] = useState(false);
  const [projectDrafts, setProjectDrafts] = useState({});
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function loadRoadmap() {
    try {
      const res = await api.getRoadmap();
      setActiveRoadmap(res.active);
      setUsingOfflineCache(false);
      if (res.active) {
        saveOfflineRoadmap(res.active);
      } else {
        setShowGenerator(true);
      }
    } catch (err) {
      const cached = loadOfflineRoadmap();
      if (cached) {
        setActiveRoadmap(cached);
        setUsingOfflineCache(true);
      } else {
        setError(err.message);
      }
    }
  }

  useEffect(() => {
    loadRoadmap();
  }, []);

  async function handleGenerate(e) {
    e.preventDefault();
    setLoading(true);
    setError("");
    try {
      const res = await api.generateRoadmap({
        target_role: targetRole,
        job_application_id: jobId ? Number(jobId) : null,
        weekly_hours: Number(weeklyHours),
        preferred_language: language,
        weeks: Number(weeks),
      });
      setActiveRoadmap(res);
      setUsingOfflineCache(false);
      saveOfflineRoadmap(res);
      setSelectedWeek(1);
      setShowGenerator(false);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function toggleTask(task) {
    try {
      const nextStatus = task.status === "completed" ? "pending" : "completed";
      const updated = await api.updateRoadmapTask(task.id, { status: nextStatus });
      setActiveRoadmap(updated);
      saveOfflineRoadmap(updated);
    } catch (err) {
      setError(err.message);
    }
  }

  async function submitProjectLink(taskId) {
    const url = (projectDrafts[taskId] || "").trim();
    if (!url) return;
    if (!/^https?:\/\/\S+/i.test(url)) {
      setError("Please enter a valid project URL starting with http:// or https://.");
      return;
    }
    setError("");
    try {
      const updated = await api.updateRoadmapTask(taskId, { project_submission_url: url });
      setActiveRoadmap(updated);
      saveOfflineRoadmap(updated);
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleExportCalendar() {
    if (!activeRoadmap) return;
    setError("");
    try {
      const blob = await api.downloadRoadmapCalendar(activeRoadmap.id);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `careermate-roadmap-${activeRoadmap.id}.ics`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err.message);
    }
  }

  const currentWeek =
    activeRoadmap?.weeks?.find((w) => w.week_number === selectedWeek) || activeRoadmap?.weeks?.[0] || null;

  return (
    <div>
      <div className="page-header">
        <div>
          <h2>{t("roadmapTitle")}</h2>
          <p className="muted">Follow your weekly study plan one week at a time, then publish your finalized roadmap to Notion.</p>
        </div>
        <div className="tabs" style={{ marginBottom: 0 }}>
          <button
            type="button"
            className={`tab-btn ${subTab === "plan" ? "active" : ""}`}
            onClick={() => setSubTab("plan")}
          >
            {t("weeklyPlan")}
          </button>
          <button
            type="button"
            className={`tab-btn ${subTab === "notion" ? "active" : ""}`}
            onClick={() => setSubTab("notion")}
          >
            {t("publishNotion")}
          </button>
        </div>
      </div>

      {usingOfflineCache && (
        <div className="alert alert-info" role="status" aria-live="polite">
          Showing cached offline roadmap. Reconnect to sync changes with the server.
        </div>
      )}
      {error && <div className="alert alert-error" role="alert">{error}</div>}

      {subTab === "plan" && (
        <div className="stack">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.75rem" }}>
            <button type="button" className="btn btn-secondary btn-sm" onClick={() => setShowGenerator((v) => !v)}>
              {showGenerator ? "Hide Generator" : "+ Generate New Roadmap"}
            </button>
            {activeRoadmap && (
              <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
                <button type="button" className="btn btn-secondary btn-sm" onClick={handleExportCalendar}>
                  Export Calendar (.ics)
                </button>
                <button type="button" className="btn btn-sm" onClick={() => setSubTab("notion")}>
                  Finalize &amp; Add to Notion →
                </button>
              </div>
            )}
          </div>

          {showGenerator && (
            <section className="card">
              <h3>Create Weekly Learning Plan</h3>
              <form onSubmit={handleGenerate} className="grid-3" style={{ alignItems: "end" }}>
                <div className="field">
                  <label htmlFor="rm-role">Target Role<span className="required-star" aria-hidden="true">*</span></label>
                  <input required id="rm-role" value={targetRole} onChange={(e) => setTargetRole(e.target.value)} />
                </div>
                <div className="field">
                  <label htmlFor="rm-hours">Hours / Week</label>
                  <input id="rm-hours" type="number" min={1} max={60} value={weeklyHours} onChange={(e) => setWeeklyHours(e.target.value)} />
                </div>
                <div className="field">
                  <label htmlFor="rm-lang">Language</label>
                  <select id="rm-lang" value={language} onChange={(e) => setLanguage(e.target.value)}>
                    <option value="en">English</option>
                    <option value="hi">Hindi</option>
                  </select>
                </div>
                <div className="field">
                  <label htmlFor="rm-weeks">Duration</label>
                  <select id="rm-weeks" value={weeks} onChange={(e) => setWeeks(e.target.value)}>
                    <option value={2}>2 Weeks</option>
                    <option value={3}>3 Weeks</option>
                    <option value={4}>4 Weeks</option>
                    <option value={6}>6 Weeks</option>
                  </select>
                </div>
                <div className="field">
                  <label htmlFor="rm-job">Optional Job Focus</label>
                  <select id="rm-job" value={jobId} onChange={(e) => setJobId(e.target.value)}>
                    <option value="">General Target Role</option>
                    {jobs.map((j) => (
                      <option key={j.id} value={j.id}>
                        {j.company_name} — {j.role_title}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="field">
                  <button type="submit" className="btn" disabled={loading}>
                    {loading ? "Generating..." : "Build Weekly Roadmap"}
                  </button>
                </div>
              </form>
            </section>
          )}

          {activeRoadmap && (
            <>
              <section className="card">
                <div style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: "1rem", alignItems: "center" }}>
                  <div>
                    <h3 style={{ margin: 0 }}>{activeRoadmap.title}</h3>
                    <p className="muted" style={{ margin: "0.25rem 0 0 0" }}>
                      {activeRoadmap.stats.completed_tasks}/{activeRoadmap.stats.total_tasks} tasks ·{" "}
                      {activeRoadmap.stats.hours_completed}h logged · {activeRoadmap.stats.projects_submitted} projects submitted
                    </p>
                  </div>
                  <div style={{ minWidth: "min(220px, 100%)", flex: "1 1 220px" }}>
                    <div style={{ display: "flex", justifyContent: "space-between", fontSize: "0.84rem", marginBottom: "0.3rem" }}>
                      <span>Overall Progress</span>
                      <strong>{activeRoadmap.stats.overall_percentage}%</strong>
                    </div>
                    <div className="progress-bar">
                      <div className="progress-fill" style={{ width: `${activeRoadmap.stats.overall_percentage}%` }} />
                    </div>
                  </div>
                </div>
              </section>

              {/* Week Selector Pills */}
              <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
                {activeRoadmap.weeks.map((w) => (
                  <button
                    key={w.week_number}
                    type="button"
                    className={`tab-btn ${currentWeek?.week_number === w.week_number ? "active" : ""}`}
                    onClick={() => setSelectedWeek(w.week_number)}
                    style={{ border: "1px solid var(--border)" }}
                  >
                    Week {w.week_number} ({w.completion_percentage}%)
                  </button>
                ))}
              </div>

              {currentWeek && (
                <section className="card">
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "1rem" }}>
                    <h3 style={{ margin: 0 }}>Week {currentWeek.week_number} Tasks</h3>
                    <span className={`badge ${currentWeek.completion_percentage === 100 ? "badge-success" : "badge-info"}`}>
                      {currentWeek.badge}
                    </span>
                  </div>

                  <div className="stack">
                    {currentWeek.tasks.map((task) => (
                      <div key={task.id} className="card-soft">
                        <div style={{ display: "flex", justifyContent: "space-between", gap: "0.75rem", flexWrap: "wrap", alignItems: "center" }}>
                          <label style={{ display: "flex", alignItems: "center", gap: "0.6rem", cursor: "pointer", fontWeight: 600 }}>
                            <input
                              type="checkbox"
                              checked={task.status === "completed"}
                              onChange={() => toggleTask(task)}
                              style={{ width: "auto" }}
                            />
                            <span style={{ textDecoration: task.status === "completed" ? "line-through" : "none" }}>
                              Day {task.day_number}: {task.title}
                            </span>
                          </label>
                          <div style={{ display: "flex", gap: "0.45rem", alignItems: "center" }}>
                            <span className="badge badge-info">{task.skill_name}</span>
                            <span className="muted">{task.estimated_hours}h</span>
                          </div>
                        </div>
                        <p className="muted" style={{ margin: "0.4rem 0 0 0" }}>{task.description}</p>

                        {task.task_type === "project" && (
                          <div style={{ display: "flex", gap: "0.5rem", marginTop: "0.65rem", flexWrap: "wrap" }}>
                            <input
                              placeholder="https://github.com/your-project-link"
                              value={projectDrafts[task.id] ?? task.project_submission_url ?? ""}
                              onChange={(e) => setProjectDrafts({ ...projectDrafts, [task.id]: e.target.value })}
                              style={{ flex: 1, minWidth: "min(220px, 100%)" }}
                            />
                            <button type="button" className="btn btn-sm" onClick={() => submitProjectLink(task.id)}>
                              Submit Link
                            </button>
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                </section>
              )}
            </>
          )}
        </div>
      )}

      {subTab === "notion" && (
        <NotionView embedded hasActiveRoadmap={Boolean(activeRoadmap)} />
      )}
    </div>
  );
}
