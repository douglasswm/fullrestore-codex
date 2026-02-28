/**
 * E2E tests for sidebar navigation component.
 * Tests responsive behavior, accessibility, and navigation functionality.
 */

import { expect, test } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";

test.describe("Sidebar Navigation", () => {
  test.beforeEach(async ({ page }) => {
    // Set up authenticated state
    await page.addInitScript(() => {
      localStorage.setItem(
        "fullrestore-auth",
        JSON.stringify({
          state: {
            user: {
              id: "user-123",
              github_username: "testuser",
              avatar_url: "https://avatars.githubusercontent.com/u/12345678",
              email: "testuser@example.com",
            },
            accessToken: "mock-access-token",
            refreshToken: "mock-refresh-token",
            isAuthenticated: true,
          },
        })
      );
    });

    // Mock API responses
    await page.route("**/api/deployments*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify([]),
      });
    });

    await page.route("**/api/repositories*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({ repositories: [], has_more: false, total: 0 }),
      });
    });

    await page.route("**/api/infrastructure*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          providers: [],
          total_resources: 0,
          healthy_resources: 0,
        }),
      });
    });

    await page.route("**/api/infrastructure/dashboard", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          providers: [],
          total_resources: 0,
          healthy_resources: 0,
          total_cost: { monthly: 0, currency: "USD" },
        }),
      });
    });

    await page.route("**/api/infrastructure/states*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify([]),
      });
    });

    await page.route("**/api/groups*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify([]),
      });
    });

    await page.route("**/api/providers*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify([]),
      });
    });

    await page.route("**/api/providers/health", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({}),
      });
    });
  });

  test.describe("Desktop Sidebar", () => {
    test.beforeEach(async ({ page }) => {
      // Set desktop viewport
      await page.setViewportSize({ width: 1280, height: 720 });
    });

    test("displays sidebar on desktop viewport", async ({ page }) => {
      await page.goto("/dashboard");

      // Sidebar should be visible
      const sidebar = page.locator("aside").first();
      await expect(sidebar).toBeVisible();

      // Should show logo
      await expect(page.getByText("FullRestore")).toBeVisible();
    });

    test("sidebar has correct navigation items", async ({ page }) => {
      await page.goto("/dashboard");

      // Check main navigation items
      await expect(page.getByRole("link", { name: /dashboard/i })).toBeVisible();
      await expect(page.getByRole("link", { name: /repositories/i })).toBeVisible();
      await expect(page.getByRole("link", { name: /infrastructure/i })).toBeVisible();
      await expect(page.getByRole("button", { name: /deployments/i })).toBeVisible();
    });

    test("shows user information in sidebar", async ({ page }) => {
      await page.goto("/dashboard");

      // Wait for the page to fully load - sidebar should be present
      const sidebar = page.locator("aside").first();
      await expect(sidebar).toBeVisible({ timeout: 15000 });

      // Wait for the page header which contains the username
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible({ timeout: 15000 });

      // User info should be visible at the bottom of the sidebar
      // The username is displayed in the sidebar's user info section
      await expect(sidebar.getByText("testuser")).toBeVisible({ timeout: 5000 });
    });

    test("highlights active nav item", async ({ page }) => {
      await page.goto("/dashboard");

      // Dashboard link should be active (has specific styling)
      const dashboardLink = page.getByRole("link", { name: /dashboard/i });
      await expect(dashboardLink).toHaveAttribute("aria-current", "page");
    });

    test("navigates to repositories page via sidebar", async ({ page }) => {
      await page.goto("/dashboard");

      // Wait for sidebar to be visible
      const sidebar = page.locator("aside").first();
      await expect(sidebar).toBeVisible({ timeout: 15000 });

      // Wait for page to load
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible({ timeout: 15000 });

      // Click on repositories link in sidebar
      await sidebar.getByRole("link", { name: /repositories/i }).click();

      // Should navigate to repositories page
      await page.waitForURL("**/repositories", { timeout: 10000 });
    });

    test("navigates to infrastructure page via sidebar", async ({ page }) => {
      await page.goto("/dashboard");

      // Wait for sidebar to be visible
      const sidebar = page.locator("aside").first();
      await expect(sidebar).toBeVisible({ timeout: 15000 });

      // Wait for page to load
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible({ timeout: 15000 });

      // Click on infrastructure link in sidebar
      await sidebar.getByRole("link", { name: /infrastructure/i }).click();

      // Should navigate to infrastructure page
      await page.waitForURL("**/infrastructure", { timeout: 10000 });
    });

    test("expands deployments submenu on click", async ({ page }) => {
      await page.goto("/dashboard");

      // Click on deployments to expand
      const deploymentsButton = page.getByRole("button", { name: /deployments/i });
      await deploymentsButton.click();

      // Submenu should be visible
      await expect(page.getByRole("link", { name: /history/i })).toBeVisible();
    });

    test("logout button logs out user", async ({ page }) => {
      await page.route("**/api/auth/logout", async (route) => {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({ success: true }),
        });
      });

      await page.goto("/dashboard");

      // Wait for sidebar to be visible
      const sidebar = page.locator("aside").first();
      await expect(sidebar).toBeVisible({ timeout: 15000 });

      // Wait for page to load
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible({ timeout: 15000 });

      // Click logout button in sidebar
      const logoutButton = sidebar.getByRole("button", { name: /logout/i });
      await expect(logoutButton).toBeVisible();
      await logoutButton.click();

      // Should redirect to landing page
      await page.waitForURL("/", { timeout: 10000 });

      // Auth state should be cleared
      const authState = await page.evaluate(() => {
        return localStorage.getItem("fullrestore-auth");
      });

      if (authState) {
        const parsed = JSON.parse(authState);
        expect(parsed.state.isAuthenticated).toBeFalsy();
      }
    });
  });

  test.describe("Mobile Sidebar", () => {
    test.beforeEach(async ({ page }) => {
      // Set mobile viewport
      await page.setViewportSize({ width: 375, height: 667 });
    });

    test("hides sidebar on mobile viewport", async ({ page }) => {
      await page.goto("/dashboard");

      // Desktop sidebar should be hidden on mobile (CSS hides it)
      // We check the computed style - the element exists but is hidden
      const desktopSidebar = page.locator("aside").first();
      await expect(desktopSidebar).toHaveCSS("display", "none");
    });

    test("displays mobile menu button on mobile viewport", async ({ page }) => {
      await page.goto("/dashboard");

      // Mobile menu button should be visible
      const menuButton = page.getByRole("button", { name: /open menu/i });
      await expect(menuButton).toBeVisible();
    });

    test("opens mobile sidebar when menu button clicked", async ({ page }) => {
      await page.goto("/dashboard");

      // Click mobile menu button
      await page.getByRole("button", { name: /open menu/i }).click();

      // Mobile sidebar should be visible
      const mobileSidebar = page.locator("aside[role='dialog']");
      await expect(mobileSidebar).toBeVisible();
    });

    test("closes mobile sidebar when close button clicked", async ({ page }) => {
      await page.goto("/dashboard");

      // Open mobile menu
      await page.getByRole("button", { name: /open menu/i }).click();

      // Click close button
      await page.getByRole("button", { name: /close menu/i }).click();

      // Mobile sidebar should be hidden
      const mobileSidebar = page.locator("aside[role='dialog']");
      await expect(mobileSidebar).not.toBeVisible();
    });

    test("closes mobile sidebar when backdrop clicked", async ({ page }) => {
      await page.goto("/dashboard");

      // Open mobile menu
      await page.getByRole("button", { name: /open menu/i }).click();

      // Click backdrop (the overlay)
      const backdrop = page.locator(".fixed.inset-0.bg-black\\/50");
      await backdrop.click();

      // Mobile sidebar should be hidden
      const mobileSidebar = page.locator("aside[role='dialog']");
      await expect(mobileSidebar).not.toBeVisible();
    });

    test("closes mobile sidebar when escape key pressed", async ({ page }) => {
      await page.goto("/dashboard");

      // Open mobile menu
      await page.getByRole("button", { name: /open menu/i }).click();

      // Press escape
      await page.keyboard.press("Escape");

      // Mobile sidebar should be hidden
      const mobileSidebar = page.locator("aside[role='dialog']");
      await expect(mobileSidebar).not.toBeVisible();
    });

    test("closes mobile sidebar after navigation", async ({ page }) => {
      await page.goto("/dashboard");

      // Open mobile menu
      await page.getByRole("button", { name: /open menu/i }).click();

      // Click on repositories link
      await page.getByRole("link", { name: /repositories/i }).click();

      // Should navigate and close sidebar
      await page.waitForURL("**/repositories");

      // Mobile sidebar should be hidden after navigation
      const mobileSidebar = page.locator("aside[role='dialog']");
      await expect(mobileSidebar).not.toBeVisible();
    });
  });

  test.describe("Accessibility", () => {
    test("sidebar passes accessibility audit on desktop", async ({ page }) => {
      await page.setViewportSize({ width: 1280, height: 720 });
      await page.goto("/dashboard");

      const results = await new AxeBuilder({ page }).include("aside").analyze();

      expect(results.violations).toEqual([]);
    });

    test("mobile sidebar passes accessibility audit", async ({ page }) => {
      await page.setViewportSize({ width: 375, height: 667 });
      await page.goto("/dashboard");

      // Open mobile menu
      await page.getByRole("button", { name: /open menu/i }).click();

      const results = await new AxeBuilder({ page }).include("aside[role='dialog']").analyze();

      expect(results.violations).toEqual([]);
    });

    test("sidebar navigation has correct ARIA labels", async ({ page }) => {
      await page.setViewportSize({ width: 1280, height: 720 });
      await page.goto("/dashboard");

      // Navigation should have aria-label
      const nav = page.locator("nav[aria-label='Main navigation']");
      await expect(nav).toBeVisible();
    });

    test("mobile sidebar has correct dialog role", async ({ page }) => {
      await page.setViewportSize({ width: 375, height: 667 });
      await page.goto("/dashboard");

      // Open mobile menu
      await page.getByRole("button", { name: /open menu/i }).click();

      // Should have dialog role and aria-modal
      const dialog = page.locator("aside[role='dialog'][aria-modal='true']");
      await expect(dialog).toBeVisible();
    });

    test("skip link is available for keyboard navigation", async ({ page }) => {
      await page.setViewportSize({ width: 1280, height: 720 });
      await page.goto("/dashboard");

      // Tab to skip link
      await page.keyboard.press("Tab");

      // Skip link should be visible when focused
      const skipLink = page.locator("a[href='#main-content']");
      await expect(skipLink).toBeFocused();
    });
  });

  test.describe("Section Labels", () => {
    test("displays section labels in uppercase", async ({ page }) => {
      await page.setViewportSize({ width: 1280, height: 720 });
      await page.goto("/dashboard");

      // Check for section labels
      await expect(page.getByText("FEATURES")).toBeVisible();
      await expect(page.getByText("ORGANIZATION")).toBeVisible();
      await expect(page.getByText("ACCOUNT")).toBeVisible();
    });
  });
});
