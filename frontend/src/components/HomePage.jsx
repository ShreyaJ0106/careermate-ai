import React, { useEffect, useState } from "react";
import { api } from "../api";
import { useI18n } from "../i18n";
import AuthView from "./AuthView";
import TryAnalyzer from "./TryAnalyzer";

export default function HomePage({ initialView = "home", onAuthenticated }) {
  const { lang, setLang, t } = useI18n();
  const [view, setView] = useState(initialView); // home | try
  const [authModalOpen, setAuthModalOpen] = useState(false);
  const [initialAuthMode, setInitialAuthMode] = useState("register");

  // Pre-warm hosted backend silently while the visitor reads the landing page
  useEffect(() => {
    api.wakeBackend();
  }, []);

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

  const features = [
    { badge: t("feat1Badge"), title: t("feat1Title"), desc: t("feat1Desc") },
    { badge: t("feat2Badge"), title: t("feat2Title"), desc: t("feat2Desc") },
    { badge: t("feat3Badge"), title: t("feat3Title"), desc: t("feat3Desc") },
    { badge: t("feat4Badge"), title: t("feat4Title"), desc: t("feat4Desc") },
  ];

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
            <button type="button" onClick={goHome}>{t("footerHome")}</button>
            <button type="button" onClick={goTry}>{t("tryFree")}</button>
          </div>
        </div>
        <div className="site-footer-bottom">
          {t("footerCopy")}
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

              <p className="landing-lead">{t("heroLead")}</p>
              <p className="landing-sublead">{t("heroSublead")}</p>

              <div className="landing-ctas">
                <button type="button" className="landing-cta-white" onClick={goTry}>
                  🚀 {t("heroCtaPrimary")}
                </button>
                <a href="#how-it-works" className="landing-cta-glass">
                  👀 {t("heroCtaSecondary")}
                </a>
              </div>

              <p className="landing-footnote">{t("heroFootnote")}</p>
            </div>
          </section>

          <section id="how-it-works" className="landing-features">
            <div className="landing-features-inner">
              <h2 className="landing-section-title">{t("featuresTitle")}</h2>
              <p className="landing-section-sub">{t("featuresSub")}</p>

              <div className="landing-feature-grid">
                {features.map((f) => (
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
