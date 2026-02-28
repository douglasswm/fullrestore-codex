/**
 * E2E tests for page redirects to /chat (Command Center).
 * After the generative UI consolidation, dashboard/repositories/infrastructure
 * all redirect to /chat.
 */

import { expect, test } from "@playwright/test";

test.describe("Page Redirects to Chat", () => {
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
            },
            accessToken: "mock-access-token",
            refreshToken: "mock-refresh-token",
            isAuthenticated: true,
          },
        })
      );
    });

    // Mock API routes needed by /chat page
    await page.route("**/api/chat/sessions*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          sessions: [],
          total: 0,
          page: 1,
          per_page: 20,
        }),
      });
    });

    await page.route("**/api/repositories*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          repositories: [],
          has_more: false,
          total: 0,
        }),
      });
    });

    await page.route("**/api/deployments*", async (route) => {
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
  });

  test("/dashboard redirects to /chat", async ({ page }) => {
    await page.goto("/dashboard");

    await page.waitForURL("**/chat", { timeout: 10000 });
    expect(page.url()).toContain("/chat");
  });

  test("/repositories redirects to /chat", async ({ page }) => {
    await page.goto("/repositories");

    await page.waitForURL("**/chat", { timeout: 10000 });
    expect(page.url()).toContain("/chat");
  });

  test("/infrastructure redirects to /chat", async ({ page }) => {
    await page.goto("/infrastructure");

    await page.waitForURL("**/chat", { timeout: 10000 });
    expect(page.url()).toContain("/chat");
  });

  test("unauthenticated /dashboard redirects to /", async ({ page }) => {
    // Clear auth state
    await page.addInitScript(() => {
      localStorage.removeItem("fullrestore-auth");
    });

    await page.goto("/dashboard");

    await page.waitForURL("/", { timeout: 10000 });
  });

  test("unauthenticated /repositories redirects to /", async ({ page }) => {
    // Clear auth state
    await page.addInitScript(() => {
      localStorage.removeItem("fullrestore-auth");
    });

    await page.goto("/repositories");

    await page.waitForURL("/", { timeout: 10000 });
  });

  test("unauthenticated /infrastructure redirects to /", async ({ page }) => {
    // Clear auth state
    await page.addInitScript(() => {
      localStorage.removeItem("fullrestore-auth");
    });

    await page.goto("/infrastructure");

    await page.waitForURL("/", { timeout: 10000 });
  });
});
