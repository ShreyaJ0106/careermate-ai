import React, { useEffect, useState } from "react";
import { api, setStoredToken } from "../api";
import { useI18n } from "../i18n";
import { evaluatePassword, PasswordInput, PasswordStrengthChecklist } from "./PasswordField";

export default function AuthView({ onAuthenticated, embedded = false, initialMode = "login" }) {
  const { t } = useI18n();
  const [mode, setMode] = useState(initialMode); // login | register | forgot
  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);

  // Forgot / Reset password state
  const [resetRequested, setResetRequested] = useState(false);
  const [resetToken, setResetToken] = useState("");
  const [devResetToken, setDevResetToken] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");

  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [slowNotice, setSlowNotice] = useState(false);

  useEffect(() => {
    if (!loading) {
      setSlowNotice(false);
      return;
    }
    const id = setTimeout(() => setSlowNotice(true), 4000);
    return () => clearTimeout(id);
  }, [loading]);

  function switchMode(nextMode) {
    setMode(nextMode);
    setError("");
    setNotice("");
    if (nextMode !== "forgot") {
      setResetRequested(false);
      setResetToken("");
      setDevResetToken("");
      setNewPassword("");
      setConfirmPassword("");
    }
  }

  async function handleAuthSubmit(e) {
    e.preventDefault();
    setError("");
    setNotice("");

    if (mode === "register") {
      const { valid } = evaluatePassword(password);
      if (!valid) {
        setError("Please satisfy all password strength requirements before creating your account.");
        return;
      }
    }

    setLoading(true);
    try {
      if (mode === "register") {
        await api.register({ email, full_name: fullName, password });
      }
      const res = await api.login({ email, password });
      setStoredToken(res.access_token);
      const user = await api.me();
      onAuthenticated(user);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function handleForgotSubmit(e) {
    e.preventDefault();
    setError("");
    setNotice("");
    setLoading(true);
    try {
      const res = await api.forgotPassword(email);
      setResetRequested(true);
      setNotice(res.message || "Reset instructions issued.");
      if (res.dev_reset_token) {
        setDevResetToken(res.dev_reset_token);
        setResetToken(res.dev_reset_token);
      } else {
        setDevResetToken("");
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function handleResetSubmit(e) {
    e.preventDefault();
    setError("");
    setNotice("");

    const { valid } = evaluatePassword(newPassword);
    if (!valid) {
      setError("New password does not meet all security constraints.");
      return;
    }
    if (newPassword !== confirmPassword) {
      setError("New password and confirmation do not match.");
      return;
    }

    setLoading(true);
    try {
      const res = await api.resetPassword({ token: resetToken.trim(), new_password: newPassword });
      switchMode("login");
      setPassword("");
      setNotice(res.message || "Password updated. You can now sign in.");
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  const passwordEvaluation = evaluatePassword(password);
  const newPasswordEvaluation = evaluatePassword(newPassword);

  return (
    <main className={embedded ? "" : "auth-wrap"}>
      <section className="card auth-card" aria-labelledby="auth-heading">
        <div className="brand" style={{ marginBottom: "1rem" }}>
          <div className="brand-row">
            <img src="/careermate-logo.jpg" alt="CareerMate AI logo" className="brand-logo" style={{ width: 48, height: 48 }} />
            <div>
              <h1 id="auth-heading">{t("brandName")}</h1>
            </div>
          </div>
        </div>

        <div className="tabs" role="tablist" aria-label="Authentication mode">
          <button
            type="button"
            role="tab"
            aria-selected={mode === "login"}
            className={`tab-btn ${mode === "login" ? "active" : ""}`}
            onClick={() => switchMode("login")}
          >
            {t("signIn")}
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={mode === "register"}
            className={`tab-btn ${mode === "register" ? "active" : ""}`}
            onClick={() => switchMode("register")}
          >
            {t("createAccount")}
          </button>
        </div>

        <p className="muted" style={{ fontSize: "0.78rem", margin: "0 0 0.75rem" }}>
          {t("requiredLegend")}
        </p>

        {error && (
          <div className="alert alert-error" role="alert">
            {error}
          </div>
        )}
        {notice && (
          <div className="alert alert-success" role="status" aria-live="polite">
            {notice}
          </div>
        )}
        {slowNotice && (
          <div className="alert alert-info" role="status" aria-live="polite">
            {t("wakingServer")}
          </div>
        )}

        {mode === "forgot" ? (
          <div className="stack" style={{ gap: "0.75rem" }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <h3 style={{ margin: 0 }}>Reset Password</h3>
              <button type="button" className="btn btn-secondary btn-sm" onClick={() => switchMode("login")}>
                ← Back to Sign In
              </button>
            </div>

            {!resetRequested ? (
              <form onSubmit={handleForgotSubmit}>
                <div className="field">
                  <label htmlFor="reset-email">Account Email Address<span className="required-star" aria-hidden="true">*</span></label>
                  <input
                    id="reset-email"
                    type="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="student@careermate.ai"
                  />
                </div>
                <button type="submit" className="btn" style={{ width: "100%", justifyContent: "center" }} disabled={loading}>
                  {loading ? "Generating reset code..." : "Send Reset Code"}
                </button>
              </form>
            ) : (
              <form onSubmit={handleResetSubmit}>
                {devResetToken && (
                  <div className="alert alert-info" style={{ fontSize: "0.82rem", marginBottom: "0.75rem" }}>
                    <strong>Local Dev Reset Code:</strong> <code>{devResetToken}</code>
                  </div>
                )}

                <div className="field">
                  <label htmlFor="reset-token">Reset Code<span className="required-star" aria-hidden="true">*</span></label>
                  <input
                    id="reset-token"
                    type="text"
                    required
                    value={resetToken}
                    onChange={(e) => setResetToken(e.target.value)}
                    placeholder="Paste your 15-minute reset code"
                  />
                </div>

                <div className="field">
                  <label htmlFor="new-password">New Secure Password<span className="required-star" aria-hidden="true">*</span></label>
                  <PasswordInput
                    id="new-password"
                    showPassword={showPassword}
                    onToggleShow={() => setShowPassword((v) => !v)}
                    minLength={8}
                    value={newPassword}
                    onChange={(e) => setNewPassword(e.target.value)}
                    placeholder="Minimum 8 chars with A-Z, a-z, 0-9 & symbol"
                  />
                  <PasswordStrengthChecklist password={newPassword} />
                </div>

                <div className="field">
                  <label htmlFor="confirm-password">Confirm New Password<span className="required-star" aria-hidden="true">*</span></label>
                  <PasswordInput
                    id="confirm-password"
                    showPassword={showPassword}
                    onToggleShow={() => setShowPassword((v) => !v)}
                    minLength={8}
                    value={confirmPassword}
                    onChange={(e) => setConfirmPassword(e.target.value)}
                    placeholder="Re-enter your new password"
                  />
                  {confirmPassword && confirmPassword !== newPassword && (
                    <div style={{ color: "var(--danger-text, #dc2626)", fontSize: "0.78rem", marginTop: "0.25rem" }}>
                      Passwords do not match.
                    </div>
                  )}
                </div>

                <div style={{ display: "flex", gap: "0.5rem" }}>
                  <button
                    type="button"
                    className="btn btn-secondary"
                    onClick={() => setResetRequested(false)}
                    disabled={loading}
                  >
                    Resend
                  </button>
                  <button
                    type="submit"
                    className="btn"
                    style={{ flex: 1, justifyContent: "center" }}
                    disabled={loading || !newPasswordEvaluation.valid || newPassword !== confirmPassword}
                  >
                    {loading ? "Updating..." : "Update Password"}
                  </button>
                </div>
              </form>
            )}
          </div>
        ) : (
          <form onSubmit={handleAuthSubmit}>
            {mode === "register" && (
              <div className="field">
                <label htmlFor="full-name">Full Name<span className="required-star" aria-hidden="true">*</span></label>
                <input
                  id="full-name"
                  type="text"
                  required
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Aarav Sharma"
                />
              </div>
            )}

            <div className="field">
              <label htmlFor="email">Email Address<span className="required-star" aria-hidden="true">*</span></label>
              <input
                id="email"
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="student@careermate.ai"
              />
            </div>

            <div className="field">
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "0.5rem" }}>
                <label htmlFor="password" style={{ marginBottom: 0 }}>Password<span className="required-star" aria-hidden="true">*</span></label>
                {mode === "login" && (
                  <button
                    type="button"
                    onClick={() => switchMode("forgot")}
                    style={{
                      background: "none",
                      border: "none",
                      color: "var(--primary, #4f46e5)",
                      cursor: "pointer",
                      fontSize: "0.82rem",
                      fontWeight: 600,
                      padding: 0,
                    }}
                  >
                    Forgot password?
                  </button>
                )}
              </div>
              <div style={{ marginTop: "0.35rem" }}>
                <PasswordInput
                  id="password"
                  showPassword={showPassword}
                  onToggleShow={() => setShowPassword((v) => !v)}
                  minLength={mode === "register" ? 8 : 1}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder={mode === "register" ? "Min 8 chars, upper, lower, number & symbol" : "Enter your password"}
                />
              </div>
              {mode === "register" && <PasswordStrengthChecklist password={password} />}
            </div>

            <button
              type="submit"
              className="btn"
              style={{ width: "100%", justifyContent: "center" }}
              disabled={loading || (mode === "register" && !passwordEvaluation.valid)}
            >
              {loading ? "Please wait..." : mode === "login" ? t("signIn") : "Create Account & Continue"}
            </button>
          </form>
        )}
      </section>
    </main>
  );
}
