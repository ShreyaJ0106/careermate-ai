import React, { useEffect, useState } from "react";
import { api } from "../api";
import { evaluatePassword, PasswordInput, PasswordStrengthChecklist } from "./PasswordField";

export default function AccountModal({ user, profile, onClose, onAccountUpdated }) {
  const [fullName, setFullName] = useState(user?.full_name || "");
  const [targetRole, setTargetRole] = useState(profile?.target_role || "Full Stack Developer");
  const [weeklyHours, setWeeklyHours] = useState(profile?.weekly_hours || 10);

  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);

  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    const onKeyDown = (e) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [onClose]);

  async function handleProfileSave(e) {
    e.preventDefault();
    setError("");
    setNotice("");
    setSaving(true);
    try {
      const updatedUser = await api.updateAccount({ full_name: fullName.trim() });
      await api.updateProfile({
        target_role: targetRole.trim() || "Full Stack Developer",
        weekly_hours: Number(weeklyHours) || 10,
      });
      await onAccountUpdated(updatedUser);
      setNotice("Account settings updated.");
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  }

  async function handlePasswordChange(e) {
    e.preventDefault();
    setError("");
    setNotice("");
    const { valid } = evaluatePassword(newPassword);
    if (!valid) {
      setError("New password must satisfy all security constraints.");
      return;
    }
    if (newPassword !== confirmPassword) {
      setError("New password and confirmation do not match.");
      return;
    }
    setSaving(true);
    try {
      const res = await api.changePassword({
        current_password: currentPassword,
        new_password: newPassword,
      });
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
      setNotice(res.message || "Password updated.");
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  }

  const newPwEval = evaluatePassword(newPassword);

  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true" aria-label="Account Settings">
      <div className="modal-panel" style={{ maxWidth: "540px" }}>
        <button type="button" className="modal-close" aria-label="Close Account Settings" onClick={onClose}>
          ✕
        </button>
        <section className="card">
          <h3 style={{ marginBottom: "0.25rem" }}>Account &amp; Security</h3>
          <p className="muted" style={{ marginTop: 0 }}>
            Signed in as <strong>{user?.email}</strong> ({user?.role}) · Fields marked{" "}
            <span className="required-star" aria-hidden="true">*</span> are required.
          </p>

          {error && <div className="alert alert-error" role="alert">{error}</div>}
          {notice && <div className="alert alert-success" role="status" aria-live="polite">{notice}</div>}

          <form onSubmit={handleProfileSave} style={{ marginBottom: "1.25rem" }}>
            <div className="field">
              <label htmlFor="acc-name">
                Full Name<span className="required-star" aria-hidden="true">*</span>
              </label>
              <input id="acc-name" required value={fullName} onChange={(e) => setFullName(e.target.value)} />
            </div>
            <div className="grid-2">
              <div className="field">
                <label htmlFor="acc-role">
                  Target Role<span className="required-star" aria-hidden="true">*</span>
                </label>
                <input id="acc-role" required value={targetRole} onChange={(e) => setTargetRole(e.target.value)} />
              </div>
              <div className="field">
                <label htmlFor="acc-hours">Study Hours / Week</label>
                <input
                  id="acc-hours"
                  type="number"
                  min={1}
                  max={80}
                  value={weeklyHours}
                  onChange={(e) => setWeeklyHours(e.target.value)}
                />
              </div>
            </div>
            <button type="submit" className="btn btn-sm" disabled={saving}>
              {saving ? "Saving..." : "Save Profile"}
            </button>
          </form>

          <hr style={{ border: "none", borderTop: "1px solid var(--border)", margin: "1rem 0" }} />

          <form onSubmit={handlePasswordChange}>
            <h4 style={{ margin: "0 0 0.75rem" }}>Change Password</h4>
            <div className="field">
              <label htmlFor="acc-curr-pw">
                Current Password<span className="required-star" aria-hidden="true">*</span>
              </label>
              <PasswordInput
                id="acc-curr-pw"
                showPassword={showPassword}
                onToggleShow={() => setShowPassword((v) => !v)}
                value={currentPassword}
                onChange={(e) => setCurrentPassword(e.target.value)}
                placeholder="Enter current password"
              />
            </div>
            <div className="field">
              <label htmlFor="acc-new-pw">
                New Secure Password<span className="required-star" aria-hidden="true">*</span>
              </label>
              <PasswordInput
                id="acc-new-pw"
                showPassword={showPassword}
                onToggleShow={() => setShowPassword((v) => !v)}
                minLength={8}
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                placeholder="Min 8 chars, upper, lower, number & symbol"
              />
              <PasswordStrengthChecklist password={newPassword} />
            </div>
            <div className="field">
              <label htmlFor="acc-confirm-pw">
                Confirm New Password<span className="required-star" aria-hidden="true">*</span>
              </label>
              <PasswordInput
                id="acc-confirm-pw"
                showPassword={showPassword}
                onToggleShow={() => setShowPassword((v) => !v)}
                minLength={8}
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                placeholder="Re-enter new password"
              />
              {confirmPassword && confirmPassword !== newPassword && (
                <div style={{ color: "var(--danger-text, #dc2626)", fontSize: "0.78rem", marginTop: "0.25rem" }}>
                  Passwords do not match.
                </div>
              )}
            </div>
            <button
              type="submit"
              className="btn btn-secondary btn-sm"
              disabled={saving || !newPwEval.valid || newPassword !== confirmPassword}
            >
              {saving ? "Updating..." : "Update Password"}
            </button>
          </form>
        </section>
      </div>
    </div>
  );
}
