import React from "react";

export const PASSWORD_RULES = [
  { id: "len", label: "At least 8 characters", test: (p) => p.length >= 8 },
  { id: "upper", label: "At least 1 uppercase letter (A-Z)", test: (p) => /[A-Z]/.test(p) },
  { id: "lower", label: "At least 1 lowercase letter (a-z)", test: (p) => /[a-z]/.test(p) },
  { id: "digit", label: "At least 1 number (0-9)", test: (p) => /[0-9]/.test(p) },
  { id: "special", label: "At least 1 special character (!@#$...)", test: (p) => /[^A-Za-z0-9\s]/.test(p) },
  { id: "nospace", label: "No spaces", test: (p) => p.length > 0 && !/\s/.test(p) },
];

export function evaluatePassword(password) {
  const checks = PASSWORD_RULES.map((rule) => ({ ...rule, passed: rule.test(password) }));
  return { checks, valid: checks.every((c) => c.passed) };
}

export function PasswordStrengthChecklist({ password }) {
  const { checks } = evaluatePassword(password);
  return (
    <ul
      aria-label="Password strength requirements"
      style={{
        listStyle: "none",
        padding: "0.55rem 0.75rem",
        margin: "0.45rem 0 0",
        borderRadius: "8px",
        background: "var(--card-soft, rgba(99, 102, 241, 0.06))",
        fontSize: "0.78rem",
        display: "grid",
        gap: "0.22rem",
      }}
    >
      {checks.map((rule) => (
        <li
          key={rule.id}
          style={{
            color: rule.passed ? "var(--success-text, #16a34a)" : "var(--text-muted, #64748b)",
            fontWeight: rule.passed ? 600 : 400,
          }}
        >
          {rule.passed ? "✓" : "○"} {rule.label}
        </li>
      ))}
    </ul>
  );
}

export function PasswordInput({
  id,
  value,
  onChange,
  showPassword,
  onToggleShow,
  placeholder,
  minLength,
  required = true,
}) {
  return (
    <div className="password-input-wrap">
      <input
        id={id}
        type={showPassword ? "text" : "password"}
        required={required}
        minLength={minLength}
        value={value}
        onChange={onChange}
        placeholder={placeholder}
        style={{ paddingRight: "2.65rem" }}
      />
      <button
        type="button"
        className="password-eye-btn"
        aria-label={showPassword ? "Hide password" : "Show password"}
        title={showPassword ? "Hide password" : "Show password"}
        onClick={onToggleShow}
      >
        {showPassword ? "🙈" : "👁️"}
      </button>
    </div>
  );
}
