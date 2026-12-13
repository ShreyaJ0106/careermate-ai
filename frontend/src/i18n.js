import React, { createContext, useContext, useEffect, useState } from "react";

const TRANSLATIONS = {
  en: {
    brandName: "CareerMate AI",
    brandTagline: "AI Career & Prep Suite",
    skipToMain: "Skip to main content",
    navDashboard: "Dashboard & ATS",
    navSkills: "AI Skill Hub",
    navRoadmap: "Learning Roadmap",
    navPrep: "Mock Tests & Interviews",
    navAdmin: "Admin Dashboard",
    askCopilot: "Ask Study Copilot",
    signOut: "Sign Out",
    darkMode: "Dark Mode",
    lightMode: "Light Mode",
    installApp: "Install App",
    offlineNotice: "You are offline — cached roadmaps and flashcards remain available.",
    tryFree: "Try free",
    signIn: "Sign In",
    heroTitle1: "Job search is broken.",
    heroTitle2: "We're fixing it.",
    tryHeadline: "Find out why you're not getting interviews",
    trySubtitle: "Paste any job description and get an AI match score, skill gaps, and a verdict in 10 seconds.",
    tryDemoBtn: "See it in action — no resume needed →",
    analyzeMatch: "Analyze Match",
    dashboardTitle: "Dashboard",
    learningOverview: "Learning Overview",
    resumeMatchATS: "Resume Match & ATS",
    offerCalculator: "Offer Calculator",
    outreach: "Outreach",
    readinessShare: "Readiness Card & Extension",
    skillHubTitle: "AI Skill Improvement Hub",
    roadmapTitle: "Learning Roadmap & Notion",
    weeklyPlan: "Weekly Plan",
    publishNotion: "Publish to Notion",
    prepTitle: "Mock Tests & AI Interviews",
    mockTests: "Mock Tests",
    aiInterviews: "AI Interviews",
    loop3: "3-Round Loop",
    dailyDrill: "Daily Drill",
    flashcards: "Flashcards",
    performance: "Performance",
    adminTitle: "Platform Admin & Observability",
  },
  hi: {
    brandName: "CareerMate AI",
    brandTagline: "AI करियर और तैयारी सूट",
    skipToMain: "मुख्य सामग्री पर जाएं",
    navDashboard: "डैशबोर्ड और ATS",
    navSkills: "AI स्किल हब",
    navRoadmap: "लर्निंग रोडमैप",
    navPrep: "मॉक टेस्ट और इंटरव्यू",
    navAdmin: "एडमिन डैशबोर्ड",
    askCopilot: "स्टडी कोपायलट से पूछें",
    signOut: "लॉग आउट",
    darkMode: "डार्क मोड",
    lightMode: "लाइट मोड",
    installApp: "ऐप इंस्टॉल करें",
    offlineNotice: "आप ऑफ़लाइन हैं — सेव किया गया रोडमैप और फ्लैशकार्ड उपलब्ध हैं।",
    tryFree: "मुफ़्त आज़माएँ",
    signIn: "साइन इन",
    heroTitle1: "जॉब सर्च मुश्किल है।",
    heroTitle2: "हम इसे आसान बना रहे हैं।",
    tryHeadline: "जानें कि आपको इंटरव्यू कॉल क्यों नहीं आ रहे",
    trySubtitle: "कोई भी जॉब विवरण पेस्ट करें और 10 सेकंड में AI मैच स्कोर और स्किल गैप्स देखें।",
    tryDemoBtn: "बिना रिज़्यूमे के डेमो देखें →",
    analyzeMatch: "मैच विश्लेषण करें",
    dashboardTitle: "डैशबोर्ड",
    learningOverview: "लर्निंग ओवरव्यू",
    resumeMatchATS: "रिज़्यूमे मैच और ATS",
    offerCalculator: "ऑफर कैलकुलेटर",
    outreach: "आउटरीच",
    readinessShare: "रेडीनेस कार्ड और एक्सटेंशन",
    skillHubTitle: "AI स्किल सुधार हब",
    roadmapTitle: "लर्निंग रोडमैप और Notion",
    weeklyPlan: "साप्ताहिक योजना",
    publishNotion: "Notion में पब्लिश करें",
    prepTitle: "मॉक टेस्ट और AI इंटरव्यू",
    mockTests: "मॉक टेस्ट",
    aiInterviews: "AI इंटरव्यू",
    loop3: "3-राउंड लूप",
    dailyDrill: "दैनिक अभ्यास",
    flashcards: "फ्लैशकार्ड",
    performance: "प्रदर्शन",
    adminTitle: "प्लेटफ़ॉर्म एडमिन और ऑब्ज़र्वेबिलिटी",
  },
};

const I18nContext = createContext({
  lang: "en",
  setLang: () => {},
  t: (key) => TRANSLATIONS.en[key] || key,
});

export function I18nProvider({ children }) {
  const [lang, setLang] = useState(() => localStorage.getItem("careermate_lang") || "en");

  useEffect(() => {
    localStorage.setItem("careermate_lang", lang);
    document.documentElement.lang = lang;
  }, [lang]);

  function t(key, fallback) {
    return TRANSLATIONS[lang]?.[key] || TRANSLATIONS.en[key] || fallback || key;
  }

  return React.createElement(I18nContext.Provider, { value: { lang, setLang, t } }, children);
}

export function useI18n() {
  return useContext(I18nContext);
}
