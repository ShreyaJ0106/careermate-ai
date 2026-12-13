document.getElementById("clipBtn").addEventListener("click", async () => {
  const statusEl = document.getElementById("status");
  const baseUrl = (document.getElementById("appUrl").value || "http://localhost:5173").replace(/\/+$/, "");
  statusEl.textContent = "Reading job description...";

  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (!tab?.id) {
    statusEl.textContent = "No active browser tab found.";
    return;
  }

  const [{ result }] = await chrome.scripting.executeScript({
    target: { tabId: tab.id },
    func: () => {
      const title = document.querySelector("h1")?.innerText?.trim() || document.title || "";
      const bodyText = (document.body?.innerText || "").replace(/\s+/g, " ").trim();
      return `${title}\n${bodyText.slice(0, 2600)}`;
    },
  });

  const targetUrl = `${baseUrl}/try?jd=${encodeURIComponent(result || "")}`;
  await chrome.tabs.create({ url: targetUrl });
  statusEl.textContent = "Opened in CareerMate AI!";
});
