import { expect, test } from "@playwright/test";

test("dashboard renders and navigation works", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: /Flight-Debrief/i })).toBeVisible();
  await page.getByRole("link", { name: /Ingest Logs/i }).first().click();
  await page.waitForURL(/\/upload$/);
});

test("upload page renders dropzone", async ({ page }) => {
  await page.goto("/upload");
  await expect(page.getByText(/Drop \.ulg/i)).toBeVisible();
});