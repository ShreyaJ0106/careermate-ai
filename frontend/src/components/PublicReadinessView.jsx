import React, { useEffect, useState } from "react";
import { api } from "../api";

export default function PublicReadinessView({ slug, onBackHome }) {
  const [card, setCard] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .getPublicReadinessCard(slug)
      .then((data) => setCard(data))
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, [slug]);

  return (
    <div className="try-shell">
      <header className="site-header">
        <div className="site-header-inner">
          <button type="button" className="brand-link" onClick={onBackHome}>
            <img src="/careermate-logo.jpg" alt="CareerMate AI logo" className="brand-logo-sm" />
            <span className="brand-name">Careermate</span>
          </button>
          <button type="button" className="btn-indigo-outline" onClick={onBackHome}>
            Back to CareerMate AI
          </button>
        </div>
      </header>

      <main className="try-main">
        {loading && <div className="card">Loading readiness profile...</div>}
        {error && <div className="alert alert-error">{error}</div>}
        {card && (
          <div className="stack">
            <section className="card">
              <span className="badge badge-info">Verified CareerMate Readiness Card</span>
              <h1 style={{ margin: "0.65rem 0 0.25rem", fontSize: "1.7rem" }}>{card.headline}</h1>
              <div className="muted" style={{ marginBottom: "0.75rem" }}>Target Role: {card.target_role}</div>
              <p style={{ margin: 0, color: "#374151" }}>{card.bio}</p>
            </section>

            <section className="grid-4">
              <div className="card">
                <div className="muted">Verified Skills</div>
                <div className="stat-value">{card.milestones.verified_skills_count}</div>
              </div>
              <div className="card">
                <div className="muted">Assessments Passed</div>
                <div className="stat-value">{card.milestones.assessments_passed}</div>
              </div>
              <div className="card">
                <div className="muted">Roadmap Progress</div>
                <div className="stat-value">{card.milestones.roadmap_completion_pct}%</div>
              </div>
              <div className="card">
                <div className="muted">Mock Tests</div>
                <div className="stat-value">{card.milestones.mock_tests_completed}</div>
              </div>
            </section>

            <section className="card">
              <h3>Verified Mastered Skills</h3>
              {card.verified_skills.length === 0 ? (
                <p className="muted">No verified skills published yet.</p>
              ) : (
                <div className="pill-list">
                  {card.verified_skills.map((s) => (
                    <span key={s} className="pill-green">{s}</span>
                  ))}
                </div>
              )}
            </section>

            <section className="card">
              <h3>Verified Projects &amp; Practicals</h3>
              {card.projects.length === 0 ? (
                <p className="muted">No projects published yet.</p>
              ) : (
                <div className="stack">
                  {card.projects.map((p, idx) => (
                    <div key={idx} className="card-soft" style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: "0.5rem" }}>
                      <div>
                        <span className="badge badge-info">{p.type}</span> <strong>{p.title}</strong>
                      </div>
                      {p.project_url && (
                        <a href={p.project_url} target="_blank" rel="noreferrer">View Repository ↗</a>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </section>
          </div>
        )}
      </main>
    </div>
  );
}
