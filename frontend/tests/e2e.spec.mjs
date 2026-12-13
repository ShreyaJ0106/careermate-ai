import { test, expect } from "@playwright/test";

test("guest /try analyzer flow and signup into CareerMate workspace", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: /Job search is broken/i })).toBeVisible();

  await page.getByRole("button", { name: /Try free/i }).click();
  await expect(page.getByRole("heading", { name: /Find out why you're not getting interviews/i })).toBeVisible();

  await page.getByRole("button", { name: /See it in action/i }).click();
  await expect(page.getByText(/Skills Preview/i)).toBeVisible();

  await page.getByRole("button", { name: /Unlock full analysis/i }).click();
  const uniqueEmail = `e2e_${Date.now()}@careermate.ai`;
  await page.getByLabel("Full Name").fill("E2E Student");
  await page.getByLabel("Email Address").fill(uniqueEmail);
  await page.getByLabel("Password").fill("TestPassword123!");
  await page.getByRole("button", { name: /Create Account/i }).click();

  await expect(page.getByRole("heading", { name: "Dashboard" })).toBeVisible();
  await page.getByRole("button", { name: "AI Skill Hub" }).click();
  await expect(page.getByRole("heading", { name: /AI Skill Improvement Hub/i })).toBeVisible();

  await page.getByRole("button", { name: "Learning Roadmap" }).click();
  await expect(page.getByRole("heading", { name: /Learning Roadmap/i })).toBeVisible();

  await page.getByRole("button", { name: "Mock Tests & Interviews" }).click();
  await expect(page.getByRole("heading", { name: /Mock Tests/i })).toBeVisible();

  await page.getByRole("button", { name: "Ask Study Copilot" }).click();
  await page.getByRole("button", { name: "Ask Copilot" }).click();
  await expect(page.getByText(/Next Steps/i)).toBeVisible();
});
