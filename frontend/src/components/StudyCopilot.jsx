import React, { useEffect, useState } from "react";
import { api } from "../api";

export default function StudyCopilot({ onClose }) {
  const [question, setQuestion] = useState("What should I practice in the next 45 minutes?");
  const [reply, setReply] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    const onKeyDown = (e) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [onClose]);

  async function handleAsk(e) {
    e.preventDefault();
    if (!question.trim()) return;
    setLoading(true);
    setError("");
    try {
      const res = await api.askCopilot(question.trim());
      setReply(res);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true" aria-label="AI Study Copilot">
      <div className="modal-panel" style={{ maxWidth: "560px" }}>
        <button type="button" className="modal-close" aria-label="Close Study Copilot" onClick={onClose}>
          ✕
        </button>
        <section className="card">
          <h3>AI Study Copilot</h3>
          <p className="muted" style={{ marginTop: 0 }}>
            Grounded in your missing skills, weak test topics, and upcoming roadmap tasks.
          </p>
          {error && <div className="alert alert-error" role="alert">{error}</div>}
          <form onSubmit={handleAsk} className="stack" style={{ gap: "0.75rem" }}>
            <div style={{ display: "flex", gap: "0.45rem", flexWrap: "wrap" }}>
              {[
                "What should I practice in the next 45 minutes?",
                "How do I close my top missing skill?",
                "How do I prepare for a technical interview this week?",
              ].map((preset) => (
                <button
                  key={preset}
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={() => setQuestion(preset)}
                >
                  {preset}
                </button>
              ))}
            </div>
            <textarea
              rows={2}
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder="Ask anything about your study plan..."
            />
            <div>
              <button type="submit" className="btn" disabled={loading || !question.trim()}>
                {loading ? "Thinking..." : "Ask Copilot"}
              </button>
            </div>
          </form>

          {reply && (
            <div className="card-soft" style={{ marginTop: "1rem" }}>
              <span className="badge badge-info">Focus: {reply.focus_topic}</span>
              <p style={{ margin: "0.55rem 0", fontSize: "0.9rem" }}>{reply.answer}</p>
              <strong>Next Steps</strong>
              <ul style={{ paddingLeft: "1.15rem", margin: "0.35rem 0 0", fontSize: "0.86rem" }}>
                {reply.action_steps.map((st, idx) => (
                  <li key={idx}>{st}</li>
                ))}
              </ul>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
