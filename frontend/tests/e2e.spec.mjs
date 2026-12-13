import { test, expect } from "@playwright/test";

test("guest /try flow, signup, dark mode switch, account settings, and navigation", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: /Dream job ahead/i })).toBeVisible();
  await expect(page.getByRole("switch", { name: /Toggle dark mode/i })).toHaveCount(0);

  await page.getByRole("button", { name: /Try free/i }).click();
  await expect(page.getByRole("heading", { name: /Find out why you're not getting interviews/i })).toBeVisible();

  await page.getByRole("button", { name: /See it in action/i }).click();
  await expect(page.getByText(/Skills Preview/i)).toBeVisible();

  await page.getByRole("button", { name: /Unlock full analysis/i }).click();
  const uniqueEmail = `e2e_${Date.now()}@careermate.ai`;
  await page.getByLabel(/Full Name/i).fill("E2E Student");
  await page.getByLabel(/Email Address/i).fill(uniqueEmail);
  await page.getByLabel(/^Password/i).fill("TestPassword123!");
  await page.getByRole("button", { name: /Create Account/i }).click();

  await expect(page.getByRole("heading", { name: "Dashboard" })).toBeVisible();
  await expect(page.getByRole("switch", { name: /Toggle dark mode/i })).toBeVisible();
  await page.getByRole("switch", { name: /Toggle dark mode/i }).click();

  await page.getByRole("button", { name: /Account & Password/i }).click();
  await expect(page.getByRole("heading", { name: /Account & Security/i })).toBeVisible();
  await page.getByRole("button", { name: /Close Account Settings/i }).click();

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

test("mobile 375px layout renders without horizontal overflow", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await page.goto("/");
  await expect(page.getByRole("heading", { name: /Dream job ahead/i })).toBeVisible();
  const hasHorizontalOverflow = await page.evaluate(
    () => document.documentElement.scrollWidth > window.innerWidth + 1
  );
  expect(hasHorizontalOverflow).toBeFalsy();
});
