import React, { useEffect, useState } from "react";
import { useI18n } from "../i18n";
import AuthView from "./AuthView";
import TryAnalyzer from "./TryAnalyzer";

const FEATURES = [
  {
    badge: "Resume & ATS",
    title: "Resume Match & ATS Analyzer",
    desc: "Upload a PDF, DOCX, or TXT resume, get an instant 0–100 match score against any JD, spot critical gaps, and re-score edits.",
  },
  {
    badge: "Skill Hub",
    title: "AI Skill Improvement Hub",
    desc: "Close missing skill gaps with 10 curated English & Hindi YouTube educators, hands-on practicals, and verification quizzes.",
  },
  {
    badge: "Roadmap + Notion",
    title: "Learning Roadmap & Notion Sync",
    desc: "Generate a weekly study plan around your schedule and publish your finalized roadmap & career report directly to Notion.",
  },
  {
    badge: "Practice",
    title: "Mock Tests & AI Interviews",
    desc: "Take job-specific MCQ, aptitude, coding, and scenario mock tests plus 1-on-1 HR, Technical, Behavioral & Managerial interviews.",
  },
];

export default function HomePage({ initialView = "home", theme = "light", onToggleTheme, onAuthenticated }) {
  const { lang, setLang, t } = useI18n();
  const [view, setView] = useState(initialView); // home | try
  const [authModalOpen, setAuthModalOpen] = useState(false);
  const [initialAuthMode, setInitialAuthMode] = useState("register");

  useEffect(() => {
    if (!authModalOpen) return;
    const onKeyDown = (e) => {
      if (e.key === "Escape") setAuthModalOpen(false);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [authModalOpen]);

  function openAuth(mode) {
    setInitialAuthMode(mode);
    setAuthModalOpen(true);
  }

  function goTry() {
    setView("try");
    if (window.location.pathname !== "/try") {
      window.history.pushState({}, "", "/try");
    }
  }

  function goHome() {
    setView("home");
    if (window.location.pathname !== "/") {
      window.history.pushState({}, "", "/");
    }
  }

  const header = (
    <header className="site-header">
      <div className="site-header-inner">
        <button type="button" className="brand-link" onClick={goHome}>
          <img src="/careermate-logo.jpg" alt="CareerMate AI logo" className="brand-logo-sm" />
          <span className="brand-name">Careermate</span>
        </button>

        <div className="header-actions">
          <button
            type="button"
            className="btn-indigo-outline"
            aria-label="Switch language"
            onClick={() => setLang(lang === "hi" ? "en" : "hi")}
          >
            {lang === "hi" ? "EN" : "हिंदी"}
          </button>
          {onToggleTheme && (
            <button
              type="button"
              className="btn-indigo-outline"
              aria-label="Toggle color theme"
              onClick={onToggleTheme}
            >
              {theme === "dark" ? t("lightMode") : t("darkMode")}
            </button>
          )}
          <button type="button" className="btn-indigo-outline" onClick={goTry}>
            {t("tryFree")}
          </button>
          <button type="button" className="btn-indigo" onClick={() => openAuth("login")}>
            {t("signIn")}
          </button>
        </div>
      </div>
    </header>
  );

  const footer = (
    <footer className="site-footer">
      <div className="site-footer-inner">
        <div className="site-footer-top">
          <div className="brand-link" style={{ color: "#ffffff" }}>
            <img src="/careermate-logo.jpg" alt="CareerMate AI logo" className="brand-logo-sm" />
            <span className="brand-name" style={{ color: "#ffffff" }}>Careermate</span>
          </div>
          <div className="site-footer-links">
            <button type="button" onClick={goHome}>Home</button>
            <button type="button" onClick={goTry}>Try free</button>
          </div>
        </div>
        <div className="site-footer-bottom">
          © 2026 CareerMate AI. Built for job seekers everywhere.
        </div>
      </div>
    </footer>
  );

  return (
    <div className={view === "try" ? "try-shell" : "landing-page"}>
      {header}

      {view === "try" ? (
        <main className="try-main">
          <TryAnalyzer
            user={null}
            onUnlockClick={() => openAuth("register")}
          />
        </main>
      ) : (
        <>
          <section className="landing-hero">
            <div className="landing-hero-inner">
              <h1 className="landing-title">
                {t("heroTitle1")}
                <span className="landing-title-soft">{t("heroTitle2")}</span>
              </h1>

              <p className="landing-lead">
                The AI career preparation &amp; job application hub that keeps your search organized — with smart tools to help you apply smarter.
              </p>

              <p className="landing-sublead">
                Feel in control when looking for a new job. Track applications, check resume match scores, build roadmaps in Notion, and land your dream role with confidence.
              </p>

              <div className="landing-ctas">
                <button type="button" className="landing-cta-white" onClick={goTry}>
                  🚀 Try Free Match Analyzer
                </button>
                <a href="#how-it-works" className="landing-cta-glass">
                  👀 See How It Works
                </a>
              </div>

              <p className="landing-footnote">
                No credit card required · Try the resume match analyzer without signing up
              </p>
            </div>
          </section>

          <section id="how-it-works" className="landing-features">
            <div className="landing-features-inner">
              <h2 className="landing-section-title">Everything you need in one clean workspace</h2>
              <p className="landing-section-sub">
                From resume match checking to skill mastery, weekly Notion roadmaps, and mock interviews.
              </p>

              <div className="landing-feature-grid">
                {FEATURES.map((f) => (
                  <article key={f.title} className="landing-feature-card">
                    <span className="badge badge-info">{f.badge}</span>
                    <h3>{f.title}</h3>
                    <p>{f.desc}</p>
                  </article>
                ))}
              </div>
            </div>
          </section>
        </>
      )}

      {footer}

      {authModalOpen && (
        <div className="modal-backdrop" role="dialog" aria-modal="true" aria-label="Sign in or create account">
          <div className="modal-panel">
            <button
              type="button"
              className="modal-close"
              aria-label="Close authentication modal"
              onClick={() => setAuthModalOpen(false)}
            >
              ✕
            </button>
            <AuthView
              embedded
              initialMode={initialAuthMode}
              onAuthenticated={(u) => {
                setAuthModalOpen(false);
                onAuthenticated(u);
              }}
            />
          </div>
        </div>
      )}
    </div>
  );
}
