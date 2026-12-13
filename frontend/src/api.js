const RAW_API_URL = (import.meta.env.VITE_API_URL || "").trim().replace(/\/$/, "");
const API_BASE = RAW_API_URL ? `${RAW_API_URL}/api` : "/api";

export function getStoredToken() {
  return localStorage.getItem("careermate_token") || "";
}

export function setStoredToken(token) {
  if (token) {
    localStorage.setItem("careermate_token", token);
  } else {
    localStorage.removeItem("careermate_token");
  }
}

async function request(path, options = {}) {
  const token = getStoredToken();
  const headers = {
    "Content-Type": "application/json",
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
    ...(options.headers || {}),
  };

  const resp = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  if (resp.status === 204) {
    return null;
  }

  const text = await resp.text();
  let data = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = { detail: text };
  }

  if (!resp.ok) {
    let message = `Request failed (${resp.status})`;
    if (typeof data?.detail === "string") {
      message = data.detail;
    } else if (Array.isArray(data?.detail) && data.detail.length > 0) {
      message = data.detail.map((item) => item?.msg || JSON.stringify(item)).join(" ");
    }
    const err = new Error(message);
    err.status = resp.status;
    throw err;
  }
  return data;
}

export const api = {
  // Health / Cold-start wake ping
  wakeBackend: () => fetch(`${API_BASE}/health`).catch(() => null),

  // Auth
  register: (payload) => request("/auth/register", { method: "POST", body: JSON.stringify(payload) }),
  login: (payload) => request("/auth/login", { method: "POST", body: JSON.stringify(payload) }),
  forgotPassword: (email) => request("/auth/forgot-password", { method: "POST", body: JSON.stringify({ email }) }),
  resetPassword: (payload) => request("/auth/reset-password", { method: "POST", body: JSON.stringify(payload) }),
  me: () => request("/auth/me"),
  updateAccount: (payload) => request("/auth/me", { method: "PATCH", body: JSON.stringify(payload) }),
  changePassword: (payload) => request("/auth/change-password", { method: "POST", body: JSON.stringify(payload) }),

  // Profile & Jobs
  getProfile: () => request("/profile"),
  updateProfile: (payload) => request("/profile", { method: "PUT", body: JSON.stringify(payload) }),
  getDashboard: () => request("/dashboard"),
  uploadResumeForATS: async (formData) => {
    const token = getStoredToken();
    const resp = await fetch(`${API_BASE}/dashboard/resume-upload`, {
      method: "POST",
      headers: token ? { Authorization: `Bearer ${token}` } : {},
      body: formData,
    });
    const data = await resp.json().catch(() => null);
    if (!resp.ok) {
      throw new Error(data?.detail || `Upload failed (${resp.status})`);
    }
    return data;
  },
  checkResumeATS: (payload) =>
    request("/dashboard/resume-ats", { method: "POST", body: JSON.stringify(payload) }),
  tryAnalyze: async (formData) => {
    const resp = await fetch(`${API_BASE}/dashboard/try-analyze`, {
      method: "POST",
      body: formData,
    });
    const data = await resp.json().catch(() => null);
    if (!resp.ok) {
      throw new Error(data?.detail || `Analysis failed (${resp.status})`);
    }
    return data;
  },
  getTryConfig: () => request("/dashboard/try-config"),
  getAdminOverview: () => request("/admin/overview"),
  listAdminUsers: (q = "", role = "") => {
    const params = new URLSearchParams();
    if (q) params.set("q", q);
    if (role) params.set("role", role);
    const qs = params.toString();
    return request(`/admin/users${qs ? `?${qs}` : ""}`);
  },
  updateAdminUserRole: (userId, role) =>
    request(`/admin/users/${userId}/role`, { method: "PATCH", body: JSON.stringify({ role }) }),
  getResumeVersions: () => request("/dashboard/resume-versions"),
  exportResumePDF: async (resumeText) => {
    const token = getStoredToken();
    const resp = await fetch(`${API_BASE}/dashboard/resume-pdf`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify({ resume_text: resumeText }),
    });
    if (!resp.ok) throw new Error("Failed to export ATS PDF");
    return resp.blob();
  },
  generateCoverLetter: (payload) =>
    request("/dashboard/cover-letter", { method: "POST", body: JSON.stringify(payload) }),
  importJobUrl: (url) =>
    request("/dashboard/import-job-url", { method: "POST", body: JSON.stringify({ url }) }),
  getReadinessSettings: () => request("/dashboard/readiness-card/settings"),
  updateReadinessSettings: (payload) =>
    request("/dashboard/readiness-card/settings", { method: "PUT", body: JSON.stringify(payload) }),
  getPublicReadinessCard: (slug) => request(`/dashboard/public-readiness/${encodeURIComponent(slug)}`),
  checkJDIntel: (payload) =>
    request("/dashboard/jd-intel", { method: "POST", body: JSON.stringify(payload) }),
  getOffers: () => request("/dashboard/offers"),
  addOffer: (payload) => request("/dashboard/offers", { method: "POST", body: JSON.stringify(payload) }),
  deleteOffer: (id) => request(`/dashboard/offers/${id}`, { method: "DELETE" }),
  downloadWeeklyDigestPDF: async () => {
    const token = getStoredToken();
    const resp = await fetch(`${API_BASE}/dashboard/weekly-digest.pdf`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!resp.ok) throw new Error("Failed to download weekly digest PDF");
    return resp.blob();
  },
  getOutreach: () => request("/dashboard/outreach"),
  addOutreach: (payload) => request("/dashboard/outreach", { method: "POST", body: JSON.stringify(payload) }),
  updateOutreach: (id, payload) =>
    request(`/dashboard/outreach/${id}`, { method: "PATCH", body: JSON.stringify(payload) }),
  deleteOutreach: (id) => request(`/dashboard/outreach/${id}`, { method: "DELETE" }),
  listJobs: () => request("/jobs"),
  createJob: (payload) => request("/jobs", { method: "POST", body: JSON.stringify(payload) }),
  updateJob: (id, payload) => request(`/jobs/${id}`, { method: "PATCH", body: JSON.stringify(payload) }),
  deleteJob: (id) => request(`/jobs/${id}`, { method: "DELETE" }),

  // Module 1: Skill Hub
  analyzeSkills: (payload) => request("/skills/analyze", { method: "POST", body: JSON.stringify(payload) }),
  getRecommendations: (language = "all", skillId = null) =>
    request(`/skills/recommendations?language=${encodeURIComponent(language)}${skillId ? `&skill_id=${skillId}` : ""}`),
  trackResourceProgress: (resourceId, status) =>
    request(`/skills/resources/${resourceId}/progress`, { method: "POST", body: JSON.stringify({ status }) }),
  submitPractical: (payload) => request("/skills/practicals", { method: "POST", body: JSON.stringify(payload) }),
  getAssessment: (skillId) => request(`/skills/${skillId}/assessment`),
  submitAssessment: (skillId, answers) =>
    request(`/skills/${skillId}/assessment`, { method: "POST", body: JSON.stringify({ answers }) }),
  verifyGitHubRepo: (skillId, repoUrl) =>
    request("/skills/verify-github", { method: "POST", body: JSON.stringify({ skill_id: skillId, repo_url: repoUrl }) }),
  generateProjectReadme: (payload) =>
    request("/skills/project-readme", { method: "POST", body: JSON.stringify(payload) }),
  getCheatSheet: (skillId, language = "en") =>
    request(`/skills/${skillId}/cheat-sheet?language=${encodeURIComponent(language)}`),
  downloadCheatSheetMd: async (skillId, language = "en") => {
    const token = getStoredToken();
    const resp = await fetch(`${API_BASE}/skills/${skillId}/cheat-sheet.md?language=${encodeURIComponent(language)}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!resp.ok) throw new Error("Failed to download cheat sheet");
    return resp.blob();
  },

  // Module 3: Learning Roadmap
  generateRoadmap: (payload) => request("/roadmap/generate", { method: "POST", body: JSON.stringify(payload) }),
  getRoadmap: () => request("/roadmap"),
  updateRoadmapTask: (taskId, payload) =>
    request(`/roadmap/tasks/${taskId}`, { method: "PATCH", body: JSON.stringify(payload) }),
  downloadRoadmapCalendar: async (roadmapId) => {
    const token = getStoredToken();
    const resp = await fetch(`${API_BASE}/roadmap/${roadmapId}/calendar.ics`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!resp.ok) throw new Error("Failed to export study calendar");
    return resp.blob();
  },

  // Module 4: Mock Tests & AI Interviews
  analyzeJD: (payload) => request("/prep/jd/analyze", { method: "POST", body: JSON.stringify(payload) }),
  createMockTest: (payload) => request("/prep/mock-tests", { method: "POST", body: JSON.stringify(payload) }),
  listMockTests: () => request("/prep/mock-tests"),
  getMockTest: (id) => request(`/prep/mock-tests/${id}`),
  submitMockTest: (id, answers) =>
    request(`/prep/mock-tests/${id}/submit`, { method: "POST", body: JSON.stringify({ answers }) }),
  startInterview: (payload) => request("/prep/interviews", { method: "POST", body: JSON.stringify(payload) }),
  listInterviews: () => request("/prep/interviews"),
  respondInterview: (id, payload) =>
    request(`/prep/interviews/${id}/respond`, { method: "POST", body: JSON.stringify(payload) }),
  completeInterview: (id) => request(`/prep/interviews/${id}/complete`, { method: "POST" }),
  getPrepDashboard: () => request("/prep/dashboard"),
  generateJobPrepPlan: (jobId) => request(`/prep/plan/${jobId}`, { method: "POST" }),
  runCodingTests: (questionId, code) =>
    request("/prep/coding/run", { method: "POST", body: JSON.stringify({ question_id: questionId, code }) }),
  getMicroDrills: () => request("/prep/micro-drills"),
  submitMicroDrills: (answers) =>
    request("/prep/micro-drills/submit", { method: "POST", body: JSON.stringify({ answers }) }),
  getFlashcards: () => request("/prep/flashcards"),
  syncMistakeFlashcards: () => request("/prep/flashcards/sync-mistakes", { method: "POST" }),
  reviewFlashcard: (cardId, rating) =>
    request(`/prep/flashcards/${cardId}/review`, { method: "POST", body: JSON.stringify({ rating }) }),
  startInterviewLoop: (payload) =>
    request("/prep/interview-loops", { method: "POST", body: JSON.stringify(payload) }),
  listInterviewLoops: () => request("/prep/interview-loops"),
  advanceInterviewLoop: (loopId) =>
    request(`/prep/interview-loops/${loopId}/advance`, { method: "POST" }),
  askCopilot: (question) =>
    request("/prep/copilot", { method: "POST", body: JSON.stringify({ question }) }),

  // Module 2: Notion Integration
  startNotionOAuth: () => request("/notion/oauth/start"),
  getNotionPages: () => request("/notion/pages"),
  setNotionDestination: (payload) => request("/notion/destination", { method: "POST", body: JSON.stringify(payload) }),
  getNotionStatus: () => request("/notion/status"),
  previewNotionReport: () => request("/notion/preview-report"),
  syncNotion: () => request("/notion/sync", { method: "POST" }),
  pullNotionTasks: () => request("/notion/pull-tasks", { method: "POST" }),
  retryNotionSync: () => request("/notion/retry", { method: "POST" }),
  updateNotionSettings: (autoSyncEnabled) =>
    request("/notion/settings", { method: "PATCH", body: JSON.stringify({ auto_sync_enabled: autoSyncEnabled }) }),
  disconnectNotion: () => request("/notion/disconnect", { method: "DELETE" }),
};
