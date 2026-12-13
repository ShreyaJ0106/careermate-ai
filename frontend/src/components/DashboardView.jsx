import React, { useEffect, useState } from "react";
import { api } from "../api";
import { useI18n } from "../i18n";
import TryAnalyzer from "./TryAnalyzer";

export default function DashboardView({ jobs, onNavigate, onProfileUpdated }) {
  const { t } = useI18n();
  const [subTab, setSubTab] = useState("overview"); // overview | ats | offers | share
  const [dash, setDash] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  // Offer Comparator
  const [offers, setOffers] = useState([]);
  const [offerForm, setOfferForm] = useState({
    company_name: "",
    role_title: "",
    base_salary: 120000,
    bonus: 10000,
    equity_annual: 15000,
    cost_of_living_index: 100,
    skill_growth_score: 8,
    remote_mode: "hybrid",
  });

  // Public Readiness Card
  const [readiness, setReadiness] = useState(null);

  // Outreach Follow-Up Tracker
  const [outreachItems, setOutreachItems] = useState([]);
  const [outreachForm, setOutreachForm] = useState({
    company_name: "",
    role_title: "",
    contact_name: "",
    channel: "linkedin",
    stage: "day0",
  });

  async function loadDashboard() {
    setLoading(true);
    setError("");
    try {
      const [data, offerRes, readyRes, outRes] = await Promise.all([
        api.getDashboard(),
        api.getOffers(),
        api.getReadinessSettings(),
        api.getOutreach(),
      ]);
      setDash(data);
      setOffers(offerRes.offers || []);
      setReadiness(readyRes);
      setOutreachItems(outRes.items || []);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadDashboard();
  }, []);

  async function handleAddOffer(e) {
    e.preventDefault();
    setError("");
    try {
      await api.addOffer({
        ...offerForm,
        base_salary: Number(offerForm.base_salary),
        bonus: Number(offerForm.bonus),
        equity_annual: Number(offerForm.equity_annual),
        cost_of_living_index: Number(offerForm.cost_of_living_index),
        skill_growth_score: Number(offerForm.skill_growth_score),
      });
      setOfferForm({ ...offerForm, company_name: "", role_title: "" });
      const offerRes = await api.getOffers();
      setOffers(offerRes.offers || []);
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleDeleteOffer(id) {
    try {
      await api.deleteOffer(id);
      const offerRes = await api.getOffers();
      setOffers(offerRes.offers || []);
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleSaveReadiness(e) {
    e.preventDefault();
    if (!readiness) return;
    setError("");
    setNotice("");
    try {
      const updated = await api.updateReadinessSettings({
        is_public: readiness.is_public,
        slug: readiness.slug,
        headline: readiness.headline,
        bio: readiness.bio,
      });
      setReadiness(updated);
      setNotice("Shareable readiness card settings saved.");
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleDownloadDigest() {
    setError("");
    try {
      const blob = await api.downloadWeeklyDigestPDF();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "CareerMate-Weekly-Digest.pdf";
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleAddOutreach(e) {
    e.preventDefault();
    setError("");
    try {
      await api.addOutreach(outreachForm);
      setOutreachForm({ ...outreachForm, company_name: "", role_title: "", contact_name: "" });
      const res = await api.getOutreach();
      setOutreachItems(res.items || []);
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleAdvanceOutreach(item, nextStatus, nextStage) {
    try {
      await api.updateOutreach(item.id, { status: nextStatus, stage: nextStage });
      const res = await api.getOutreach();
      setOutreachItems(res.items || []);
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <h2>{t("dashboardTitle")}</h2>
          <p className="muted">Learning showcase, Resume Match &amp; ATS, Offer Comparison, and Shareable Readiness Card.</p>
        </div>
        <div className="tabs" style={{ marginBottom: 0 }}>
          <button type="button" className={`tab-btn ${subTab === "overview" ? "active" : ""}`} onClick={() => setSubTab("overview")}>
            {t("learningOverview")}
          </button>
          <button type="button" className={`tab-btn ${subTab === "ats" ? "active" : ""}`} onClick={() => setSubTab("ats")}>
            {t("resumeMatchATS")}
          </button>
          <button type="button" className={`tab-btn ${subTab === "offers" ? "active" : ""}`} onClick={() => setSubTab("offers")}>
            {t("offerCalculator")} ({offers.length})
          </button>
          <button type="button" className={`tab-btn ${subTab === "outreach" ? "active" : ""}`} onClick={() => setSubTab("outreach")}>
            {t("outreach")} ({outreachItems.length})
          </button>
          <button type="button" className={`tab-btn ${subTab === "share" ? "active" : ""}`} onClick={() => setSubTab("share")}>
            {t("readinessShare")}
          </button>
        </div>
      </div>

      {error && <div className="alert alert-error" role="alert">{error}</div>}
      {notice && <div className="alert alert-success" role="status" aria-live="polite">{notice}</div>}

      {subTab === "overview" && (
        loading && !dash ? (
          <div className="grid-4" aria-busy="true" aria-label="Loading dashboard metrics">
            {[1, 2, 3, 4].map((n) => (
              <div key={n} className="card">
                <div className="skeleton" style={{ height: 14, width: "55%", marginBottom: 12 }} />
                <div className="skeleton" style={{ height: 30, width: "45%", marginBottom: 8 }} />
                <div className="skeleton" style={{ height: 12, width: "75%" }} />
              </div>
            ))}
          </div>
        ) : (
          dash && (
            <div className="stack">
              <section className="grid-4">
                <div className="card">
                  <div className="muted">Verified Skills</div>
                  <div className="stat-value">{dash.metrics.verified_skills_count}</div>
                  <div className="muted" style={{ fontSize: "0.8rem" }}>
                    {dash.metrics.in_progress_skills_count} in progress · {dash.metrics.missing_or_weak_count} gaps
                  </div>
                </div>
                <div className="card">
                  <div className="muted">Videos &amp; Practicals</div>
                  <div className="stat-value">
                    {dash.metrics.videos_completed_count} / {dash.metrics.practicals_submitted_count}
                  </div>
                  <div className="muted" style={{ fontSize: "0.8rem" }}>
                    {dash.metrics.assessments_passed_count} quizzes passed
                  </div>
                </div>
                <div className="card">
                  <div className="muted">Roadmap Progress</div>
                  <div className="stat-value">{dash.metrics.roadmap_completion_pct}%</div>
                  <div className="progress-bar" style={{ marginTop: "0.5rem" }}>
                    <div className="progress-fill" style={{ width: `${dash.metrics.roadmap_completion_pct}%` }} />
                  </div>
                </div>
                <div className="card">
                  <div className="muted">Tests &amp; Interviews</div>
                  <div className="stat-value">
                    {dash.metrics.avg_mock_test_pct}% · {dash.metrics.avg_interview_score}/10
                  </div>
                  <div className="muted" style={{ fontSize: "0.8rem" }}>
                    {dash.metrics.mock_tests_completed} tests · {dash.metrics.interviews_completed} interviews
                    {dash.metrics.resume_versions_count > 0 && (
                      <>
                        {" · "}Latest ATS {dash.metrics.latest_ats_score}%
                        {dash.metrics.resume_versions_count >= 2 && (
                          <> ({dash.metrics.ats_score_improvement >= 0 ? "+" : ""}{dash.metrics.ats_score_improvement} pts)</>
                        )}
                      </>
                    )}
                  </div>
                </div>
              </section>

              <div className="grid-2">
                <section className="card">
                  <h3>Skill Mastery ({dash.profile.target_role})</h3>
                  {dash.skills.length === 0 ? (
                    <p className="muted">Run a skill gap analysis in AI Skill Hub to populate your skill breakdown.</p>
                  ) : (
                    <div style={{ display: "flex", flexWrap: "wrap", gap: "0.45rem", marginBottom: "1rem" }}>
                      {dash.skills.map((s) => (
                        <div key={s.skill_id} className="card-soft" style={{ padding: "0.5rem 0.75rem" }}>
                          <strong>{s.skill_name}</strong>{" "}
                          <span
                            className={`badge ${
                              s.status === "verified_mastered"
                                ? "badge-success"
                                : s.status === "in_progress"
                                ? "badge-info"
                                : s.status === "weak"
                                ? "badge-warning"
                                : "badge-danger"
                            }`}
                          >
                            {s.status.replace("_", " ")}
                          </span>
                        </div>
                      ))}
                    </div>
                  )}
                  <button type="button" className="btn btn-secondary btn-sm" onClick={() => onNavigate("skills")}>
                    Open AI Skill Hub →
                  </button>
                </section>

                <section className="card">
                  <h3>Roadmap &amp; Notion Sync</h3>
                  {dash.active_roadmap ? (
                    <div className="card-soft" style={{ marginBottom: "0.9rem" }}>
                      <strong>{dash.active_roadmap.title}</strong>
                      <p className="muted" style={{ margin: "0.3rem 0 0 0" }}>
                        {dash.active_roadmap.stats.completed_tasks}/{dash.active_roadmap.stats.total_tasks} tasks ·{" "}
                        {dash.metrics.hours_logged}h logged
                      </p>
                    </div>
                  ) : (
                    <p className="muted">No roadmap generated yet.</p>
                  )}

                  <div className="card-soft" style={{ marginBottom: "1rem" }}>
                    <strong>Notion:</strong>{" "}
                    <span className={`badge ${dash.notion.connected ? "badge-success" : "badge-warning"}`}>
                      {dash.notion.connected ? `Connected (${dash.notion.sync_status})` : "Not Connected"}
                    </span>
                  </div>

                  <div style={{ display: "flex", gap: "0.6rem", flexWrap: "wrap" }}>
                    <button type="button" className="btn btn-secondary btn-sm" onClick={() => onNavigate("roadmap")}>
                      Roadmap &amp; Notion →
                    </button>
                    <button type="button" className="btn btn-secondary btn-sm" onClick={handleDownloadDigest}>
                      Weekly Digest PDF
                    </button>
                    <button type="button" className="btn btn-sm" onClick={() => setSubTab("ats")}>
                      Analyze Resume Match →
                    </button>
                  </div>
                </section>
              </div>
            </div>
          )
        )
      )}

      {subTab === "ats" && (
        <div className="card" style={{ maxWidth: "820px" }}>
          <TryAnalyzer
            user={{ active: true }}
            jobs={jobs}
            initialResumeText={dash?.profile?.resume_text || ""}
            onSavedToProfile={async () => {
              await loadDashboard();
              if (onProfileUpdated) await onProfileUpdated();
            }}
          />
        </div>
      )}

      {subTab === "offers" && (
        <div className="stack">
          <section className="card">
            <h3>Add Offer to Compare</h3>
            <form onSubmit={handleAddOffer} className="grid-4" style={{ alignItems: "end" }}>
              <div className="field">
                <label>Company<span className="required-star" aria-hidden="true">*</span></label>
                <input required value={offerForm.company_name} onChange={(e) => setOfferForm({ ...offerForm, company_name: e.target.value })} placeholder="Stripe" />
              </div>
              <div className="field">
                <label>Role<span className="required-star" aria-hidden="true">*</span></label>
                <input required value={offerForm.role_title} onChange={(e) => setOfferForm({ ...offerForm, role_title: e.target.value })} placeholder="Backend Engineer" />
              </div>
              <div className="field">
                <label>Base Salary<span className="required-star" aria-hidden="true">*</span></label>
                <input required type="number" min={0} value={offerForm.base_salary} onChange={(e) => setOfferForm({ ...offerForm, base_salary: e.target.value })} />
              </div>
              <div className="field">
                <label>Bonus + Equity / yr</label>
                <input
                  type="number"
                  min={0}
                  value={Number(offerForm.bonus) + Number(offerForm.equity_annual)}
                  onChange={(e) => setOfferForm({ ...offerForm, bonus: e.target.value, equity_annual: 0 })}
                />
              </div>
              <div className="field">
                <label>COL Index (100 = avg)</label>
                <input type="number" min={40} max={250} value={offerForm.cost_of_living_index} onChange={(e) => setOfferForm({ ...offerForm, cost_of_living_index: e.target.value })} />
              </div>
              <div className="field">
                <label>Skill Growth (1–10)</label>
                <input type="number" min={1} max={10} value={offerForm.skill_growth_score} onChange={(e) => setOfferForm({ ...offerForm, skill_growth_score: e.target.value })} />
              </div>
              <div className="field">
                <label>Work Mode</label>
                <select value={offerForm.remote_mode} onChange={(e) => setOfferForm({ ...offerForm, remote_mode: e.target.value })}>
                  <option value="remote">Remote</option>
                  <option value="hybrid">Hybrid</option>
                  <option value="onsite">Onsite</option>
                </select>
              </div>
              <div className="field">
                <button type="submit" className="btn">Add Offer</button>
              </div>
            </form>
          </section>

          <section className="card">
            <h3>Ranked Offers Comparison</h3>
            {offers.length === 0 ? (
              <p className="muted">Add 2+ offers above to compare COL-adjusted compensation and growth score side-by-side.</p>
            ) : (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Company &amp; Role</th>
                      <th>Total Comp</th>
                      <th>COL-Adjusted</th>
                      <th>Growth</th>
                      <th>Mode</th>
                      <th>Score</th>
                      <th></th>
                    </tr>
                  </thead>
                  <tbody>
                    {offers.map((o) => (
                      <tr key={o.id}>
                        <td><strong>{o.company_name}</strong> — {o.role_title}</td>
                        <td>{o.total_comp.toLocaleString()}</td>
                        <td>{o.real_purchasing_power.toLocaleString()}</td>
                        <td>{o.skill_growth_score}/10</td>
                        <td>{o.remote_mode}</td>
                        <td><span className="badge badge-success">{o.overall_score}/100</span></td>
                        <td>
                          <button type="button" className="btn btn-secondary btn-sm" onClick={() => handleDeleteOffer(o.id)}>
                            Remove
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </div>
      )}

      {subTab === "outreach" && (
        <div className="stack">
          <section className="card">
            <h3>Referral &amp; Follow-Up Sequencer</h3>
            <p className="muted">Track Day 0 → Day 4 → Day 10 follow-ups with ready-to-send outreach messages.</p>
            <form onSubmit={handleAddOutreach} className="grid-4" style={{ alignItems: "end" }}>
              <div className="field">
                <label>Company<span className="required-star" aria-hidden="true">*</span></label>
                <input required value={outreachForm.company_name} onChange={(e) => setOutreachForm({ ...outreachForm, company_name: e.target.value })} placeholder="Stripe" />
              </div>
              <div className="field">
                <label>Role<span className="required-star" aria-hidden="true">*</span></label>
                <input required value={outreachForm.role_title} onChange={(e) => setOutreachForm({ ...outreachForm, role_title: e.target.value })} placeholder="Backend Engineer" />
              </div>
              <div className="field">
                <label>Contact Name</label>
                <input value={outreachForm.contact_name} onChange={(e) => setOutreachForm({ ...outreachForm, contact_name: e.target.value })} placeholder="Priya (Recruiter)" />
              </div>
              <div className="field">
                <button type="submit" className="btn">Create Sequence</button>
              </div>
            </form>
          </section>

          <section className="card">
            <h3>Active Sequences</h3>
            {outreachItems.length === 0 ? (
              <p className="muted">No outreach sequences yet. Create one above.</p>
            ) : (
              <div className="stack">
                {outreachItems.map((item) => (
                  <div key={item.id} className="card-soft">
                    <div style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: "0.5rem", marginBottom: "0.4rem" }}>
                      <div>
                        <strong>{item.company_name}</strong> — {item.role_title} ({item.stage.toUpperCase()})
                      </div>
                      <span className={`badge ${item.status === "replied" ? "badge-success" : "badge-info"}`}>
                        {item.status} · Follow-up: {item.next_follow_up_date}
                      </span>
                    </div>
                    <p className="muted" style={{ margin: "0 0 0.6rem 0", fontSize: "0.86rem" }}>{item.template_message}</p>
                    <div style={{ display: "flex", gap: "0.45rem", flexWrap: "wrap" }}>
                      <button type="button" className="btn btn-secondary btn-sm" onClick={() => handleAdvanceOutreach(item, "sent", "day4")}>
                        Advance to Day 4
                      </button>
                      <button type="button" className="btn btn-secondary btn-sm" onClick={() => handleAdvanceOutreach(item, "sent", "day10")}>
                        Advance to Day 10
                      </button>
                      <button type="button" className="btn btn-sm" onClick={() => handleAdvanceOutreach(item, "replied", "replied")}>
                        Mark Replied
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>
      )}

      {subTab === "share" && readiness && (
        <div className="grid-2">
          <section className="card">
            <h3>Shareable Readiness Card (`/u/{readiness.slug}`)</h3>
            <p className="muted">Shows verified skills, completed projects, and milestones—never private resumes or raw interview notes.</p>
            <form onSubmit={handleSaveReadiness}>
              <div className="field">
                <label>URL Slug</label>
                <input value={readiness.slug} onChange={(e) => setReadiness({ ...readiness, slug: e.target.value })} />
              </div>
              <div className="field">
                <label>Headline</label>
                <input value={readiness.headline} onChange={(e) => setReadiness({ ...readiness, headline: e.target.value })} />
              </div>
              <div className="field">
                <label>Bio</label>
                <textarea rows={3} value={readiness.bio} onChange={(e) => setReadiness({ ...readiness, bio: e.target.value })} />
              </div>
              <label style={{ display: "flex", gap: "0.5rem", alignItems: "center", marginBottom: "1rem", cursor: "pointer" }}>
                <input
                  type="checkbox"
                  checked={readiness.is_public}
                  onChange={(e) => setReadiness({ ...readiness, is_public: e.target.checked })}
                  style={{ width: "auto" }}
                />
                <span>Make readiness card public at <code>{window.location.origin}/u/{readiness.slug}</code></span>
              </label>
              <div style={{ display: "flex", gap: "0.6rem", flexWrap: "wrap" }}>
                <button type="submit" className="btn">Save Card Settings</button>
                {readiness.is_public && (
                  <a href={`/u/${readiness.slug}`} target="_blank" rel="noreferrer" className="btn btn-secondary">
                    Preview Public Card ↗
                  </a>
                )}
              </div>
            </form>
          </section>

          <section className="card">
            <h3>Chrome Extension: &ldquo;Analyze This Job&rdquo;</h3>
            <p className="muted">
              A ready-to-load Manifest V3 Chrome extension is included in the repository under <code>chrome-extension/</code>.
            </p>
            <ol style={{ paddingLeft: "1.2rem", color: "var(--text-muted)", fontSize: "0.9rem" }}>
              <li>Open <code>chrome://extensions</code> in Chrome and enable <strong>Developer mode</strong>.</li>
              <li>Click <strong>Load unpacked</strong> and select the <code>CareerMate-AI/chrome-extension</code> folder.</li>
              <li>Open any job board posting and click the extension to send the JD straight into CareerMate AI.</li>
            </ol>
          </section>
        </div>
      )}
    </div>
  );
}
