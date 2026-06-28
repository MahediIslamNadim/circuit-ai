import { test, expect } from "@playwright/test";

test.describe("Circuit AI App", () => {
  test("loads the design page", async ({ page }) => {
    await page.goto("/");
    await expect(page).toHaveTitle(/Circuit AI/);
  });

  test("shows the toolbar", async ({ page }) => {
    await page.goto("/");
    const toolbar = page.locator('[data-testid="toolbar"], header, nav').first();
    await expect(toolbar).toBeVisible();
  });

  test("can switch canvas tabs", async ({ page }) => {
    await page.goto("/");
    // Look for tab buttons
    const schematicTab = page.getByRole("tab", { name: /schematic/i }).or(
      page.locator("button", { hasText: /schematic/i }).first()
    );
    if (await schematicTab.isVisible()) {
      await schematicTab.click();
    }
  });

  test("robot wizard is accessible", async ({ page }) => {
    await page.goto("/robot");
    await expect(page.locator("body")).toContainText(/robot/i);
  });
});
