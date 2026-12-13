import React, { useEffect, useState } from "react";
import { api } from "../api";
import { useI18n } from "../i18n";

export default function AdminDashboardView() {
  const { t } = useI18n();
  const [overview, setOverview] = useState(null);
  const [users, setUsers] = useState([]);
  const [userQuery, setUserQuery] = useState("");
  const [roleFilter, setRoleFilter] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  async function loadAdmin(q = userQuery, role = roleFilter) {
    setLoading(true);
    setError("");
    try {
      const [ov, usr] = await Promise.all([api.getAdminOverview(), api.listAdminUsers(q, role)]);
      setOverview(ov);
      setUsers(usr.users || []);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadAdmin("", "");
  }, []);

  async function handleUserFilterSubmit(e) {
    e.preventDefault();
    await loadAdmin(userQuery, roleFilter);
  }

  async function handleRoleChange(userId, nextRole) {
    setError("");
    try {
      await api.updateAdminUserRole(userId, nextRole);
      await loadAdmin(userQuery, roleFilter);
    } catch (err) {
      setError(err.message);
    }
  }

  function downloadFile(filename, content, mimeType) {
    const blob = new Blob([content], { type: mimeType });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
  }

  function handleExportJson() {
    if (!overview) return;
    downloadFile(
      "careermate-admin-metrics.json",
      JSON.stringify({ overview, users }, null, 2),
      "application/json",
    );
  }

  function handleExportErrorsCsv() {
    if (!overview) return;
    const header = "id,category,name,status_code,latency_ms,request_id,error_message,created_at";
    const escape = (val) => `"${String(val ?? "").replace(/"/g, '""')}"`;
    const rows = (overview.recent_errors || []).map((e) =>
      [e.id, e.category, e.name, e.status_code, e.latency_ms, e.request_id, e.error_message, e.created_at]
        .map(escape)
        .join(","),
    );
    downloadFile("careermate-telemetry-errors.csv", [header, ...rows].join("\n"), "text/csv;charset=utf-8");
  }

  const growth = overview?.growth || {};
  const abuse = overview?.security_and_abuse || {};
  const learning = overview?.learning_and_quality || {};
  const notionJobs = overview?.notion_sync_jobs || {};
  const slowEndpoints = overview?.top_slow_endpoints || [];

  return (
    <div>
      <div className="page-header">
        <div>
          <h2>{t("adminTitle")}</h2>
          <p className="muted">Platform growth, learning completion, service health, rate-limit blocks, and user roles.</p>
        </div>
        <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
          <button type="button" className="btn btn-secondary btn-sm" onClick={handleExportJson} disabled={!overview}>
            Export JSON
          </button>
          <button type="button" className="btn btn-secondary btn-sm" onClick={handleExportErrorsCsv} disabled={!overview}>
            Export Errors CSV
          </button>
          <button type="button" className="btn btn-secondary btn-sm" onClick={() => loadAdmin()} disabled={loading}>
            Refresh Metrics
          </button>
        </div>
      </div>

      {error && <div className="alert alert-error" role="alert">{error}</div>}

      {loading && !overview ? (
        <div className="grid-4" aria-busy="true" aria-label="Loading admin metrics">
          {[1, 2, 3, 4].map((n) => (
            <div key={n} className="card">
              <div className="skeleton" style={{ height: 14, width: "60%", marginBottom: 12 }} />
              <div className="skeleton" style={{ height: 30, width: "40%", marginBottom: 8 }} />
              <div className="skeleton" style={{ height: 12, width: "80%" }} />
            </div>
          ))}
        </div>
      ) : (
        overview && (
          <div className="stack">
            {/* Users, Growth, Security & Service Health */}
            <section className="grid-4">
              <div className="card">
                <div className="muted">Total Users &amp; Growth</div>
                <div className="stat-value">{overview.users.total}</div>
                <div className="muted" style={{ fontSize: "0.78rem" }}>
                  {overview.users.students} students · {overview.users.admins} admins
                </div>
                <div className="muted" style={{ fontSize: "0.75rem", marginTop: "0.25rem" }}>
                  +{growth.signups_24h ?? 0} (24h) · +{growth.signups_7d ?? 0} (7d) · +{growth.signups_30d ?? 0} (30d)
                </div>
              </div>
              <div className="card">
                <div className="muted">Active Users (DAU / WAU)</div>
                <div className="stat-value">
                  {growth.dau ?? 0} <span className="muted" style={{ fontSize: "1rem" }}>/ {growth.wau ?? 0}</span>
                </div>
                <div className="muted" style={{ fontSize: "0.78rem" }}>
                  24h active · 7d active
                </div>
              </div>
              <div className="card">
                <div className="muted">Abuse &amp; HTTP Security</div>
                <div className="stat-value">{abuse.rate_limit_blocks_429 ?? 0}</div>
                <div className="muted" style={{ fontSize: "0.78rem" }}>
                  429 rate-limit blocks · {abuse.auth_failures_401_403 ?? 0} auth (401/403) · {abuse.server_errors_5xx ?? 0} (5xx)
                </div>
              </div>
              <div className="card">
                <div className="muted">HTTP Health &amp; Latency</div>
                <div className="stat-value">{overview.service_health.http.error_rate_pct}%</div>
                <div className="muted" style={{ fontSize: "0.78rem" }}>
                  {overview.service_health.http.total_calls} calls · {overview.service_health.http.avg_latency_ms} ms avg
                </div>
              </div>
            </section>

            {/* AI, Notion & Assessment Quality KPIs */}
            <section className="grid-4">
              <div className="card">
                <div className="muted">AI Service Health</div>
                <div className="stat-value" style={{ fontSize: "1.35rem", textTransform: "uppercase" }}>
                  {overview.service_health.ai.status}
                </div>
                <div className="muted" style={{ fontSize: "0.78rem" }}>
                  {overview.service_health.ai.total_calls} calls · {overview.service_health.ai.error_rate_pct}% errors ·{" "}
                  {overview.service_health.ai.avg_latency_ms} ms
                </div>
              </div>
              <div className="card">
                <div className="muted">Notion Sync Jobs</div>
                <div className="stat-value" style={{ fontSize: "1.35rem", textTransform: "uppercase" }}>
                  {overview.service_health.notion.status}
                </div>
                <div className="muted" style={{ fontSize: "0.78rem" }}>
                  {notionJobs.succeeded ?? 0} ok · {notionJobs.failed ?? 0} failed · {notionJobs.queued_or_running ?? 0} active ({notionJobs.total ?? 0} total)
                </div>
              </div>
              <div className="card">
                <div className="muted">Mock Test Performance</div>
                <div className="stat-value">{learning.mock_test_avg_score_pct ?? 0}%</div>
                <div className="muted" style={{ fontSize: "0.78rem" }}>
                  {learning.mock_tests_submitted ?? 0} submitted ({learning.mock_test_completion_rate_pct ?? 0}% completion)
                </div>
              </div>
              <div className="card">
                <div className="muted">AI Interview Quality</div>
                <div className="stat-value">
                  {learning.ai_interview_avg_score ?? 0}<span className="muted" style={{ fontSize: "1rem" }}>/10</span>
                </div>
                <div className="muted" style={{ fontSize: "0.78rem" }}>
                  {learning.ai_interviews_completed ?? 0} completed interviews
                </div>
              </div>
            </section>

            {/* Learning Completion Counters */}
            <section className="card">
              <h3>Learning Completion &amp; Quality</h3>
              <div className="grid-4">
                <div className="card-soft">
                  <div className="muted" style={{ fontSize: "0.8rem" }}>Verified Mastered Skills</div>
                  <div className="stat-value" style={{ fontSize: "1.35rem" }}>{learning.skills_verified_mastered ?? 0}</div>
                </div>
                <div className="card-soft">
                  <div className="muted" style={{ fontSize: "0.8rem" }}>Assessment Pass Rate</div>
                  <div className="stat-value" style={{ fontSize: "1.35rem" }}>{learning.skill_assessment_pass_rate_pct ?? 0}%</div>
                  <div className="muted" style={{ fontSize: "0.75rem" }}>{learning.skill_assessments_passed ?? 0} passed</div>
                </div>
                <div className="card-soft">
                  <div className="muted" style={{ fontSize: "0.8rem" }}>Roadmap Task Completion</div>
                  <div className="stat-value" style={{ fontSize: "1.35rem" }}>{learning.roadmap_completion_rate_pct ?? 0}%</div>
                  <div className="muted" style={{ fontSize: "0.75rem" }}>
                    {learning.roadmap_tasks_completed ?? 0} / {learning.roadmap_tasks_total ?? 0} tasks
                  </div>
                </div>
                <div className="card-soft">
                  <div className="muted" style={{ fontSize: "0.8rem" }}>Daily Micro-Drills</div>
                  <div className="stat-value" style={{ fontSize: "1.35rem" }}>{learning.micro_drills_completed ?? 0}</div>
                </div>
                <div className="card-soft">
                  <div className="muted" style={{ fontSize: "0.8rem" }}>Avg Latest ATS Score</div>
                  <div className="stat-value" style={{ fontSize: "1.35rem" }}>{learning.avg_latest_ats_score ?? 0}%</div>
                  <div className="muted" style={{ fontSize: "0.75rem" }}>{learning.resume_users_tracked ?? 0} users tracked</div>
                </div>
                <div className="card-soft">
                  <div className="muted" style={{ fontSize: "0.8rem" }}>Avg ATS Improvement</div>
                  <div className="stat-value" style={{ fontSize: "1.35rem" }}>
                    {(learning.avg_ats_score_improvement ?? 0) >= 0 ? "+" : ""}
                    {learning.avg_ats_score_improvement ?? 0} pts
                  </div>
                  <div className="muted" style={{ fontSize: "0.75rem" }}>
                    Best: +{learning.best_ats_score_improvement ?? 0} pts
                  </div>
                </div>
              </div>
            </section>

            {/* 7-Day Trend Mini-Charts */}
            {Array.isArray(overview.trends_7d) && overview.trends_7d.length > 0 && (() => {
              const days = overview.trends_7d;
              const maxTry = Math.max(1, ...days.map((d) => d.try_runs || 0));
              const maxSignup = Math.max(1, ...days.map((d) => d.signups || 0));
              const maxAi = Math.max(1, ...days.map((d) => d.ai_calls || 0));
              const maxErr = Math.max(1, ...days.map((d) => d.errors || 0));
              const charts = [
                { title: "Signups (7d)", key: "signups", max: maxSignup, danger: false },
                { title: "Public /try Runs (7d)", key: "try_runs", max: maxTry, danger: false },
                { title: "AI Calls (7d)", key: "ai_calls", max: maxAi, danger: false },
                { title: "Telemetry Errors (7d)", key: "errors", max: maxErr, danger: true },
              ];
              return (
                <section className="card">
                  <h3>7-Day Activity Trends</h3>
                  <div className="grid-4">
                    {charts.map((ch) => (
                      <div key={ch.key} className="card-soft">
                        <div style={{ fontWeight: 600, fontSize: "0.85rem", marginBottom: "0.35rem" }}>{ch.title}</div>
                        <div className="trend-bars">
                          {days.map((d) => {
                            const val = d[ch.key] || 0;
                            const pct = val > 0 ? Math.max(12, Math.round((val / ch.max) * 100)) : 4;
                            return (
                              <div key={d.date} className="trend-col" title={`${d.label}: ${val}`}>
                                <span style={{ fontSize: "0.68rem", fontWeight: 600 }}>{val}</span>
                                <div className={`trend-bar ${ch.danger ? "danger" : ""}`} style={{ height: `${pct}%` }} />
                                <span className="muted" style={{ fontSize: "0.62rem" }}>{d.label.split(" ")[1]}</span>
                              </div>
                            );
                          })}
                        </div>
                      </div>
                    ))}
                  </div>
                </section>
              );
            })()}

            {/* Feature Usage */}
            <section className="card">
              <h3>Feature Usage</h3>
              <div className="grid-4">
                {Object.entries(overview.feature_usage).map(([key, val]) => (
                  <div key={key} className="card-soft">
                    <div className="muted" style={{ fontSize: "0.8rem" }}>{key.replace(/_/g, " ")}</div>
                    <div className="stat-value" style={{ fontSize: "1.35rem" }}>{val}</div>
                  </div>
                ))}
              </div>
            </section>

            {/* Top Slow Endpoints */}
            <section className="card">
              <h3>Top Endpoints by P95 Latency</h3>
              {slowEndpoints.length === 0 ? (
                <p className="muted">No endpoint telemetry recorded yet.</p>
              ) : (
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>Endpoint</th>
                        <th>Calls</th>
                        <th>Avg Latency</th>
                        <th>P95 Latency</th>
                        <th>Errors</th>
                      </tr>
                    </thead>
                    <tbody>
                      {slowEndpoints.map((ep) => (
                        <tr key={ep.endpoint}>
                          <td><code>{ep.endpoint}</code></td>
                          <td>{ep.calls}</td>
                          <td>{ep.avg_latency_ms} ms</td>
                          <td><strong>{ep.p95_latency_ms} ms</strong></td>
                          <td>{ep.error_count}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>

            {/* Role-Based Access Management with Search & Activity */}
            <section className="card">
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.65rem", marginBottom: "0.85rem" }}>
                <h3 style={{ margin: 0 }}>Users &amp; Role Management ({users.length})</h3>
                <form onSubmit={handleUserFilterSubmit} style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
                  <input
                    className="admin-search-input"
                    aria-label="Search users by name or email"
                    placeholder="Search name or email..."
                    value={userQuery}
                    onChange={(e) => setUserQuery(e.target.value)}
                  />
                  <select
                    aria-label="Filter users by role"
                    value={roleFilter}
                    onChange={(e) => {
                      const next = e.target.value;
                      setRoleFilter(next);
                      loadAdmin(userQuery, next);
                    }}
                    style={{ width: "auto" }}
                  >
                    <option value="">All roles</option>
                    <option value="student">student</option>
                    <option value="admin">admin</option>
                  </select>
                  <button type="submit" className="btn btn-secondary btn-sm">
                    Filter
                  </button>
                </form>
              </div>
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Name</th>
                      <th>Email</th>
                      <th>Activity</th>
                      <th>Role</th>
                      <th>Action</th>
                    </tr>
                  </thead>
                  <tbody>
                    {users.map((u) => (
                      <tr key={u.id}>
                        <td><strong>{u.full_name}</strong></td>
                        <td>{u.email}</td>
                        <td className="muted" style={{ fontSize: "0.82rem" }}>
                          {u.activity?.mock_tests ?? 0} tests · {u.activity?.interviews ?? 0} interviews ·{" "}
                          {u.activity?.roadmaps ?? 0} roadmaps · {u.activity?.skills_verified ?? 0} skills
                        </td>
                        <td>
                          <span className={`badge ${u.role === "admin" ? "badge-info" : "badge-success"}`}>
                            {u.role}
                          </span>
                        </td>
                        <td>
                          <select
                            aria-label={`Role for ${u.email}`}
                            value={u.role}
                            onChange={(e) => handleRoleChange(u.id, e.target.value)}
                            style={{ width: "auto" }}
                          >
                            <option value="student">student</option>
                            <option value="admin">admin</option>
                          </select>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>

            {/* Recent Errors */}
            <section className="card">
              <h3>Recent Telemetry Errors ({overview.recent_errors.length})</h3>
              {overview.recent_errors.length === 0 ? (
                <p className="muted">No recent errors logged.</p>
              ) : (
                <div className="stack" style={{ gap: "0.5rem" }}>
                  {overview.recent_errors.map((errItem) => (
                    <div key={errItem.id} className="card-soft" style={{ fontSize: "0.85rem" }}>
                      <span className="badge badge-danger">{errItem.category.toUpperCase()} {errItem.status_code}</span>{" "}
                      <strong>{errItem.name}</strong> ({errItem.latency_ms} ms) — {errItem.error_message || "HTTP error"}
                    </div>
                  ))}
                </div>
              )}
            </section>
          </div>
        )
      )}
    </div>
  );
}
