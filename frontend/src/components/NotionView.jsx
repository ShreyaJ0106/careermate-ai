import React, { useEffect, useState } from "react";
import { api } from "../api";

export default function NotionView({ embedded = false, hasActiveRoadmap = false }) {
  const [status, setStatus] = useState(null);
  const [pages, setPages] = useState([]);
  const [selectedPageId, setSelectedPageId] = useState("");
  const [manualPageId, setManualPageId] = useState("");
  const [reportPreview, setReportPreview] = useState(null);
  const [oauthInfo, setOauthInfo] = useState(null);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function loadNotion() {
    try {
      const [st, preview] = await Promise.all([api.getNotionStatus(), api.previewNotionReport()]);
      setStatus(st);
      setReportPreview(preview);
      setSelectedPageId(st.parent_page_id || "");
    } catch (err) {
      setError(err.message);
    }
  }

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    if (params.get("notion_connected") === "1") {
      setMessage("Notion workspace connected! Select a destination page below and click Add Roadmap & Progress to Notion.");
      window.history.replaceState({}, "", window.location.pathname);
    } else if (params.get("notion_error")) {
      setError(`Notion authorization failed: ${params.get("notion_error")}`);
      window.history.replaceState({}, "", window.location.pathname);
    }
    loadNotion();
  }, []);

  async function handleConnectOAuth() {
    setError("");
    try {
      const data = await api.startNotionOAuth();
      setOauthInfo(data);
      if (data.configured) {
        window.location.href = data.authorize_url;
      }
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleFetchPages() {
    setError("");
    try {
      const res = await api.getNotionPages();
      setPages(res.pages || []);
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleSaveDestination(e) {
    e.preventDefault();
    const pid = selectedPageId || manualPageId.trim();
    if (!pid) return;
    const matched = pages.find((p) => p.id === pid);
    setError("");
    setMessage("");
    try {
      await api.setNotionDestination({
        parent_page_id: pid,
        parent_page_title: matched?.title || "CareerMate Destination Page",
      });
      setMessage("Destination Notion page saved.");
      await loadNotion();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleManualSync() {
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const res = await api.syncNotion();
      if (res.status === "succeeded") {
        setMessage(`Synchronized successfully at ${new Date(res.last_synced_at).toLocaleString()}.`);
      } else {
        setError(`Sync failed (${res.error}). CareerMate AI primary database remains safe. Retry scheduled.`);
      }
      await loadNotion();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleRetry() {
    setBusy(true);
    setError("");
    try {
      await api.retryNotionSync();
      await loadNotion();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleToggleAutoSync() {
    if (!status) return;
    try {
      await api.updateNotionSettings(!status.auto_sync_enabled);
      await loadNotion();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleDisconnect() {
    try {
      const res = await api.disconnectNotion();
      setMessage(res.message);
      setPages([]);
      await loadNotion();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handlePullTasks() {
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const res = await api.pullNotionTasks();
      setMessage(`Synced from Notion: ${res.pulled_completed || 0} completed task(s) updated in CareerMate AI.`);
      await loadNotion();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section
      id="roadmap-notion-sync"
      className={embedded ? "card" : ""}
      style={embedded ? { marginTop: "1.25rem", borderColor: "var(--accent)" } : undefined}
    >
      <div className="page-header" style={embedded ? { marginBottom: "1rem" } : undefined}>
        <div>
          {embedded ? (
            <h3 style={{ margin: 0 }}>Finalize & Add Roadmap to Notion</h3>
          ) : (
            <h2>Notion Career Progress Integration</h2>
          )}
          <p className="muted" style={{ margin: embedded ? "0.25rem 0 0 0" : undefined }}>
            {hasActiveRoadmap
              ? "Your roadmap is ready — connect Notion, pick a destination page, and sync your weekly plan, skills, applications, mock tests, and interviews."
              : "Connect your Notion workspace to publish your finalized learning roadmap, skills, applications, mock tests, and interview feedback."}
          </p>
        </div>
      </div>

      {message && <div className="alert alert-success">{message}</div>}
      {error && <div className="alert alert-error">{error}</div>}

      {oauthInfo && !oauthInfo.configured && (
        <div className="alert alert-warning">
          <strong>Backend OAuth Configuration Needed:</strong> Set <code>NOTION_CLIENT_ID</code> and{" "}
          <code>NOTION_CLIENT_SECRET</code> in <code>backend/.env</code> to authorize live Notion workspaces. Tokens stay encrypted on the backend and are never exposed to React.
        </div>
      )}

      {status && (
        <section className="card" style={{ marginBottom: "1rem" }}>
          <div style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: "1rem", alignItems: "center" }}>
            <div>
              <div style={{ display: "flex", alignItems: "center", gap: "0.6rem" }}>
                <h3 style={{ margin: 0 }}>Connection Status</h3>
                <span className={`badge ${status.connected ? "badge-success" : "badge-warning"}`}>
                  {status.connected ? "Connected to Notion" : "Not Connected"}
                </span>
              </div>
              <p className="muted" style={{ margin: "0.35rem 0 0 0" }}>
                Last Sync: {status.last_synced_at ? new Date(status.last_synced_at).toLocaleString() : "Never synced"} · Status:{" "}
                <strong>{status.sync_status}</strong>
              </p>
              {status.last_error && (
                <p style={{ color: "#fca5a5", margin: "0.25rem 0 0 0", fontSize: "0.86rem" }}>
                  Last Error: {status.last_error}
                </p>
              )}
            </div>

            <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
              {!status.connected ? (
                <button type="button" className="btn" onClick={handleConnectOAuth}>
                  Connect Notion Account (OAuth)
                </button>
              ) : (
                <>
                  <button type="button" className="btn" onClick={handleManualSync} disabled={busy || !status.parent_page_id}>
                    {busy ? "Syncing..." : embedded ? "Add Roadmap & Progress to Notion" : "Manual Sync Now"}
                  </button>
                  <button type="button" className="btn btn-secondary" onClick={handlePullTasks} disabled={busy || !status.parent_page_id}>
                    Pull Checked Tasks
                  </button>
                  {status.sync_status === "failed" && (
                    <button type="button" className="btn btn-secondary" onClick={handleRetry} disabled={busy}>
                      Retry Failed Sync
                    </button>
                  )}
                  <button type="button" className="btn btn-secondary" onClick={handleToggleAutoSync}>
                    Auto-Sync: {status.auto_sync_enabled ? "ON" : "OFF"}
                  </button>
                  <button type="button" className="btn btn-danger" onClick={handleDisconnect}>
                    Disconnect Notion
                  </button>
                </>
              )}
            </div>
          </div>

          {status.connected && (
            <form onSubmit={handleSaveDestination} style={{ marginTop: "1rem", paddingTop: "1rem", borderTop: "1px solid var(--border)" }}>
              <div className="grid-3" style={{ alignItems: "end" }}>
                <div className="field" style={{ marginBottom: 0 }}>
                  <label>Authorized Notion Pages</label>
                  <select value={selectedPageId} onChange={(e) => setSelectedPageId(e.target.value)}>
                    <option value="">-- Select Authorized Page --</option>
                    {pages.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.title}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="field" style={{ marginBottom: 0 }}>
                  <label>Or Enter Page ID</label>
                  <input
                    value={manualPageId}
                    onChange={(e) => setManualPageId(e.target.value)}
                    placeholder="Notion destination page ID"
                  />
                </div>
                <div style={{ display: "flex", gap: "0.5rem" }}>
                  <button type="button" className="btn btn-secondary" onClick={handleFetchPages}>
                    Load Pages
                  </button>
                  <button type="submit" className="btn">Save Destination</button>
                </div>
              </div>
            </form>
          )}
        </section>
      )}

      {reportPreview && (
        <section className="card">
          <h3 style={{ marginTop: 0 }}>Career Report Structure Ready for Notion</h3>
          <p className="muted">
            CareerMate AI stays the primary database—progress is never lost if Notion is unreachable. Historical mock test and interview attempts are appended with timestamps.
          </p>
          <div className="grid-3">
            <div className="card-soft">
              <strong>Target Roles</strong>
              <div className="muted">{reportPreview.target_roles.join(", ")}</div>
            </div>
            <div className="card-soft">
              <strong>Skills Tracking</strong>
              <div className="muted">
                Current: {reportPreview.current_skills.length} · Missing: {reportPreview.missing_skills.length} · Verified: {reportPreview.mastered_skills.length}
              </div>
            </div>
            <div className="card-soft">
              <strong>Learning & Roadmap</strong>
              <div className="muted">
                Resources Done: {reportPreview.completed_resources.length} · Weekly Tasks: {reportPreview.weekly_tasks.length}
              </div>
            </div>
            <div className="card-soft">
              <strong>Job Application Tracker</strong>
              <div className="muted">{reportPreview.job_applications.length} applications tracked</div>
            </div>
            <div className="card-soft">
              <strong>Mock Test History</strong>
              <div className="muted">{reportPreview.mock_test_attempts.length} timestamped attempts</div>
            </div>
            <div className="card-soft">
              <strong>AI Interview History</strong>
              <div className="muted">{reportPreview.interview_attempts.length} timestamped sessions</div>
            </div>
          </div>
        </section>
      )}
    </section>
  );
}
