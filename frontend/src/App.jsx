import React, { useEffect, useState } from "react";
import { api, getStoredToken, setStoredToken } from "./api";
import AccountModal from "./components/AccountModal";
import AdminDashboardView from "./components/AdminDashboardView";
import DashboardView from "./components/DashboardView";
import HomePage from "./components/HomePage";
import MockTestInterviewView from "./components/MockTestInterviewView";
import PublicReadinessView from "./components/PublicReadinessView";
import RoadmapView from "./components/RoadmapView";
import SkillHubView from "./components/SkillHubView";
import StudyCopilot from "./components/StudyCopilot";
import { useI18n } from "./i18n";

export default function App() {
  const { lang, setLang, t } = useI18n();
  const [user, setUser] = useState(null);
  const [checkingAuth, setCheckingAuth] = useState(true);
  const [theme, setTheme] = useState(() => localStorage.getItem("cm_theme") || "light");
  const [isOffline, setIsOffline] = useState(() => (typeof navigator !== "undefined" ? !navigator.onLine : false));
  const [installPrompt, setInstallPrompt] = useState(null);
  const [activeTab, setActiveTab] = useState(() => {
    const params = new URLSearchParams(window.location.search);
    if (params.has("notion_connected") || params.has("notion_error")) return "roadmap";
    return "dashboard";
  });
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [profile, setProfile] = useState(null);
  const [jobs, setJobs] = useState([]);
  const [prepJobId, setPrepJobId] = useState("");
  const [copilotOpen, setCopilotOpen] = useState(false);
  const [accountOpen, setAccountOpen] = useState(false);

  const navItems = [
    { id: "dashboard", label: t("navDashboard") },
    { id: "skills", label: t("navSkills") },
    { id: "roadmap", label: t("navRoadmap") },
    { id: "prep", label: t("navPrep") },
    ...(user?.role === "admin" ? [{ id: "admin", label: t("navAdmin") }] : []),
  ];

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", user ? theme : "light");
    localStorage.setItem("cm_theme", theme);
  }, [theme, user]);

  useEffect(() => {
    const onOnline = () => setIsOffline(false);
    const onOffline = () => setIsOffline(true);
    const onBeforeInstall = (e) => {
      e.preventDefault();
      setInstallPrompt(e);
    };
    window.addEventListener("online", onOnline);
    window.addEventListener("offline", onOffline);
    window.addEventListener("beforeinstallprompt", onBeforeInstall);
    return () => {
      window.removeEventListener("online", onOnline);
      window.removeEventListener("offline", onOffline);
      window.removeEventListener("beforeinstallprompt", onBeforeInstall);
    };
  }, []);

  async function handleInstallPwa() {
    if (!installPrompt) return;
    await installPrompt.prompt();
    setInstallPrompt(null);
  }

  async function loadCoreData() {
    const [prof, jobList] = await Promise.all([api.getProfile(), api.listJobs()]);
    setProfile(prof);
    setJobs(jobList);
  }

  useEffect(() => {
    async function init() {
      if (!getStoredToken()) {
        setCheckingAuth(false);
        return;
      }
      try {
        const me = await api.me();
        setUser(me);
        await loadCoreData();
      } catch {
        setStoredToken("");
        setUser(null);
      } finally {
        setCheckingAuth(false);
      }
    }
    init();
  }, []);

  async function handleAuthenticated(authenticatedUser) {
    setUser(authenticatedUser);
    await loadCoreData();
    if (window.location.pathname === "/try") {
      window.history.replaceState({}, "", "/");
    }
    setActiveTab("dashboard");
  }

  function handleLogout() {
    setStoredToken("");
    setUser(null);
    setProfile(null);
    setJobs([]);
  }

  async function handleGeneratePrepPlanFromJobs(jobId) {
    await api.generateJobPrepPlan(jobId);
    setActiveTab("roadmap");
  }

  if (window.location.pathname.startsWith("/u/")) {
    const slug = window.location.pathname.slice(3).split("/")[0];
    if (slug) {
      return (
        <PublicReadinessView
          slug={slug}
          onBackHome={() => {
            window.history.pushState({}, "", "/");
            window.location.reload();
          }}
        />
      );
    }
  }

  if (checkingAuth) {
    return (
      <main className="auth-wrap">
        <div className="card">Loading CareerMate AI...</div>
      </main>
    );
  }

  if (!user) {
    return (
      <HomePage
        initialView={window.location.pathname === "/try" ? "try" : "home"}
        onAuthenticated={handleAuthenticated}
      />
    );
  }

  return (
    <div className="app-shell">
      <a href="#main-content" className="skip-link">
        {t("skipToMain")}
      </a>

      <header className="mobile-topbar">
        <div className="brand-row">
          <img src="/careermate-logo.jpg" alt="CareerMate AI logo" className="brand-logo" style={{ width: 32, height: 32 }} />
          <strong>{t("brandName")}</strong>
        </div>
        <button
          type="button"
          className="btn btn-secondary btn-sm"
          aria-expanded={mobileMenuOpen}
          aria-controls="primary-sidebar"
          onClick={() => setMobileMenuOpen((v) => !v)}
        >
          {mobileMenuOpen ? "Close Menu" : "Menu"}
        </button>
      </header>

      <aside id="primary-sidebar" className={`sidebar ${mobileMenuOpen ? "open" : ""}`} aria-label="Primary navigation">
        <div className="brand">
          <div className="brand-row">
            <img src="/careermate-logo.jpg" alt="CareerMate AI logo" className="brand-logo" />
            <div>
              <h1>{t("brandName")}</h1>
              <span>{t("brandTagline")}</span>
            </div>
          </div>
        </div>

        <nav className="nav-list" aria-label="Workspace modules">
          {navItems.map((item) => (
            <button
              key={item.id}
              type="button"
              aria-current={activeTab === item.id ? "page" : undefined}
              className={`nav-btn ${activeTab === item.id ? "active" : ""}`}
              onClick={() => {
                setActiveTab(item.id);
                setMobileMenuOpen(false);
              }}
            >
              <span>{item.label}</span>
            </button>
          ))}
        </nav>

        <div style={{ display: "flex", flexDirection: "column", gap: "0.5rem" }}>
          <div className="sidebar-prefs">
            <div className="theme-switch">
              <span className="theme-switch-label">{t("darkMode")}</span>
              <button
                type="button"
                role="switch"
                aria-checked={theme === "dark"}
                aria-label="Toggle dark mode"
                className={`switch-track ${theme === "dark" ? "on" : ""}`}
                onClick={() => setTheme((prev) => (prev === "dark" ? "light" : "dark"))}
              >
                <span className="switch-thumb" />
              </button>
            </div>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              aria-label="Switch interface language"
              onClick={() => setLang(lang === "hi" ? "en" : "hi")}
            >
              {lang === "hi" ? "EN" : "हिंदी"}
            </button>
          </div>
          {installPrompt && (
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              style={{ justifyContent: "center" }}
              onClick={handleInstallPwa}
            >
              {t("installApp")}
            </button>
          )}
          <button type="button" className="btn btn-sm" style={{ justifyContent: "center" }} onClick={() => setCopilotOpen(true)}>
            {t("askCopilot")}
          </button>
          <button type="button" className="btn btn-secondary btn-sm" style={{ justifyContent: "center" }} onClick={() => setAccountOpen(true)}>
            {t("accountSettings")}
          </button>
          <button type="button" className="btn btn-secondary" style={{ justifyContent: "center" }} onClick={handleLogout}>
            {t("signOut")}
          </button>
        </div>
      </aside>

      <main id="main-content" tabIndex={-1} className="main-area">
        {isOffline && (
          <div className="alert alert-info" role="status" aria-live="polite" style={{ marginBottom: "1rem" }}>
            {t("offlineNotice")}
          </div>
        )}
        {activeTab === "dashboard" && (
          <DashboardView
            jobs={jobs}
            onNavigate={(tab) => setActiveTab(tab)}
            onProfileUpdated={loadCoreData}
          />
        )}
        {activeTab === "skills" && <SkillHubView profile={profile} jobs={jobs} />}
        {activeTab === "roadmap" && <RoadmapView profile={profile} jobs={jobs} />}
        {activeTab === "prep" && <MockTestInterviewView jobs={jobs} initialJobId={prepJobId} />}
        {activeTab === "admin" && user?.role === "admin" && <AdminDashboardView />}
      </main>
      {copilotOpen && <StudyCopilot onClose={() => setCopilotOpen(false)} />}
      {accountOpen && (
        <AccountModal
          user={user}
          profile={profile}
          onClose={() => setAccountOpen(false)}
          onAccountUpdated={async (updatedUser) => {
            setUser(updatedUser);
            await loadCoreData();
          }}
        />
      )}
    </div>
  );
}
