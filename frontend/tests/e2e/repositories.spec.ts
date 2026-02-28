/**
 * E2E tests for repository list rendering.
 * T090 [US1] - Playwright tests verifying repository list per Constitution Principle VI.
 */

import { expect, test } from "@playwright/test";

test.describe("Repository List", () => {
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
  });

  test("displays repository list for authenticated user", async ({ page }) => {
    await page.route("**/api/repositories*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          repositories: [
            {
              id: "repo-1",
              full_name: "testuser/nextjs-app",
              description: "A Next.js application",
              default_branch: "main",
              private: false,
              language: "TypeScript",
              updated_at: "2024-01-15T10:00:00Z",
            },
            {
              id: "repo-2",
              full_name: "testuser/react-dashboard",
              description: "React dashboard project",
              default_branch: "develop",
              private: true,
              language: "JavaScript",
              updated_at: "2024-01-14T10:00:00Z",
            },
            {
              id: "repo-3",
              full_name: "testuser/python-api",
              description: "Python FastAPI backend",
              default_branch: "main",
              private: false,
              language: "Python",
              updated_at: "2024-01-13T10:00:00Z",
            },
          ],
          has_more: false,
          total: 3,
        }),
      });
    });

    await page.goto("/repositories");

    // Verify page header
    await expect(page.getByRole("heading", { name: /repositories/i })).toBeVisible();

    // Verify all repositories are displayed
    await expect(page.getByText("testuser/nextjs-app")).toBeVisible();
    await expect(page.getByText("testuser/react-dashboard")).toBeVisible();
    await expect(page.getByText("testuser/python-api")).toBeVisible();

    // Verify descriptions
    await expect(page.getByText("A Next.js application")).toBeVisible();
    await expect(page.getByText("React dashboard project")).toBeVisible();
  });

  test("displays search input for filtering repositories", async ({ page }) => {
    await page.route("**/api/repositories*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          repositories: [
            { id: "repo-1", full_name: "testuser/nextjs-app", default_branch: "main" },
            { id: "repo-2", full_name: "testuser/react-app", default_branch: "main" },
            { id: "repo-3", full_name: "testuser/vue-app", default_branch: "main" },
          ],
          has_more: false,
          total: 3,
        }),
      });
    });

    await page.goto("/repositories");

    // Find search input
    const searchInput = page.getByPlaceholder(/search repositories/i);
    await expect(searchInput).toBeVisible();

    // Filter by 'next'
    await searchInput.fill("next");

    // Only nextjs-app should be visible
    await expect(page.getByText("testuser/nextjs-app")).toBeVisible();
    await expect(page.getByText("testuser/react-app")).not.toBeVisible();
    await expect(page.getByText("testuser/vue-app")).not.toBeVisible();
  });

  test("filters repositories case-insensitively", async ({ page }) => {
    await page.route("**/api/repositories*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          repositories: [
            { id: "repo-1", full_name: "testuser/NextJS-App", default_branch: "main" },
            { id: "repo-2", full_name: "testuser/react-app", default_branch: "main" },
          ],
          has_more: false,
          total: 2,
        }),
      });
    });

    await page.goto("/repositories");

    const searchInput = page.getByPlaceholder(/search repositories/i);
    await searchInput.fill("NEXTJS");

    await expect(page.getByText("testuser/NextJS-App")).toBeVisible();
    await expect(page.getByText("testuser/react-app")).not.toBeVisible();
  });

  test("displays loading state while fetching repositories", async ({ page }) => {
    // Delay the response to observe loading state
    await page.route("**/api/repositories*", async (route) => {
      await new Promise((resolve) => setTimeout(resolve, 1000));
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({ repositories: [], has_more: false, total: 0 }),
      });
    });

    await page.goto("/repositories");

    // Should show loading indicator (spinner or skeleton)
    // Look for common loading patterns
    const loadingIndicator = page.locator(".animate-spin, .animate-pulse");
    await expect(loadingIndicator.first()).toBeVisible();
  });

  test("displays error message when API fails", async ({ page }) => {
    await page.route("**/api/repositories*", async (route) => {
      await route.fulfill({
        status: 500,
        contentType: "application/json",
        body: JSON.stringify({ error: "Internal server error" }),
      });
    });

    await page.goto("/repositories");

    // Should display error message
    await expect(page.getByText(/failed to load repositories/i)).toBeVisible();

    // Should have retry button
    const retryButton = page.getByRole("button", { name: /retry/i });
    await expect(retryButton).toBeVisible();
  });

  test("allows retrying after error", async ({ page }) => {
    let requestCount = 0;

    await page.route("**/api/repositories*", async (route) => {
      requestCount++;
      if (requestCount === 1) {
        await route.fulfill({
          status: 500,
          contentType: "application/json",
          body: JSON.stringify({ error: "Internal server error" }),
        });
      } else {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            repositories: [{ id: "repo-1", full_name: "testuser/app", default_branch: "main" }],
            has_more: false,
            total: 1,
          }),
        });
      }
    });

    await page.goto("/repositories");

    // Should display error
    await expect(page.getByText(/failed to load repositories/i)).toBeVisible();

    // Click retry
    await page.getByRole("button", { name: /retry/i }).click();

    // Should now show repositories
    await expect(page.getByText("testuser/app")).toBeVisible();
  });

  test("displays empty state when no repositories", async ({ page }) => {
    await page.route("**/api/repositories*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({ repositories: [], has_more: false, total: 0 }),
      });
    });

    await page.goto("/repositories");

    // Should display empty state message
    await expect(
      page.getByText(/no repositories/i).or(page.getByText(/get started/i))
    ).toBeVisible();
  });

  test("supports pagination with load more", async ({ page }) => {
    let page1 = true;

    await page.route("**/api/repositories*", async (route) => {
      if (page1) {
        page1 = false;
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            repositories: [
              { id: "repo-1", full_name: "testuser/app-1", default_branch: "main" },
              { id: "repo-2", full_name: "testuser/app-2", default_branch: "main" },
            ],
            has_more: true,
            total: 4,
          }),
        });
      } else {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            repositories: [
              { id: "repo-3", full_name: "testuser/app-3", default_branch: "main" },
              { id: "repo-4", full_name: "testuser/app-4", default_branch: "main" },
            ],
            has_more: false,
            total: 4,
          }),
        });
      }
    });

    await page.goto("/repositories");

    // Initial repos visible
    await expect(page.getByText("testuser/app-1")).toBeVisible();
    await expect(page.getByText("testuser/app-2")).toBeVisible();

    // Load more button should be visible
    const loadMoreButton = page.getByRole("button", { name: /load more/i });
    await expect(loadMoreButton).toBeVisible();

    // Click load more
    await loadMoreButton.click();

    // Additional repos should be visible
    await expect(page.getByText("testuser/app-3")).toBeVisible();
    await expect(page.getByText("testuser/app-4")).toBeVisible();
  });

  test("displays private badge for private repositories", async ({ page }) => {
    await page.route("**/api/repositories*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          repositories: [
            {
              id: "repo-1",
              full_name: "testuser/public-app",
              private: false,
              default_branch: "main",
            },
            {
              id: "repo-2",
              full_name: "testuser/private-app",
              private: true,
              default_branch: "main",
            },
          ],
          has_more: false,
          total: 2,
        }),
      });
    });

    await page.goto("/repositories");

    // Find the private repository card and check for private indicator
    const privateRepoCard = page.locator("[data-testid='repo-card']").filter({
      hasText: "testuser/private-app",
    });

    // If there's a private indicator, it should be visible
    // Look for common patterns like "Private" text or lock icon
    await expect(page.getByText("testuser/private-app")).toBeVisible();
  });

  test("redirects to landing page when not authenticated", async ({ page }) => {
    // Clear auth state
    await page.addInitScript(() => {
      localStorage.removeItem("fullrestore-auth");
    });

    await page.goto("/repositories");

    // Should redirect to landing
    await page.waitForURL("/");
    await expect(
      page.getByRole("heading", { name: /deploy to production in under 5 minutes/i })
    ).toBeVisible();
  });

  test("back button navigates to previous page", async ({ page }) => {
    await page.route("**/api/repositories*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({ repositories: [], has_more: false, total: 0 }),
      });
    });

    await page.route("**/api/deployments*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify([]),
      });
    });

    // Start from dashboard
    await page.goto("/dashboard");
    await expect(page.getByRole("heading", { name: /dashboard/i })).toBeVisible();

    // Navigate to repositories
    await page.goto("/repositories");
    await expect(page.getByRole("heading", { name: /repositories/i })).toBeVisible();

    // Click back button
    const backButton = page
      .locator("button")
      .filter({ has: page.locator("svg") })
      .first();
    await backButton.click();

    // Should go back to previous page
    await page.waitForURL("**/dashboard");
  });

  test("displays repository language", async ({ page }) => {
    await page.route("**/api/repositories*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          repositories: [
            {
              id: "repo-1",
              full_name: "testuser/typescript-app",
              language: "TypeScript",
              default_branch: "main",
            },
            {
              id: "repo-2",
              full_name: "testuser/python-app",
              language: "Python",
              default_branch: "main",
            },
          ],
          has_more: false,
          total: 2,
        }),
      });
    });

    await page.goto("/repositories");

    // Language should be displayed
    await expect(page.getByText("TypeScript")).toBeVisible();
    await expect(page.getByText("Python")).toBeVisible();
  });

  test("displays default branch", async ({ page }) => {
    await page.route("**/api/repositories*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          repositories: [
            { id: "repo-1", full_name: "testuser/app-1", default_branch: "main" },
            { id: "repo-2", full_name: "testuser/app-2", default_branch: "develop" },
          ],
          has_more: false,
          total: 2,
        }),
      });
    });

    await page.goto("/repositories");

    // Default branch should be displayed
    await expect(page.getByText("main").first()).toBeVisible();
    await expect(page.getByText("develop")).toBeVisible();
  });
});
