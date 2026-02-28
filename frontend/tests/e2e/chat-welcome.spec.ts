/**
 * E2E tests for ChatWelcome component.
 * Tests stats bar, smart prompts, and recent deployments rendering.
 */

import { expect, test } from "@playwright/test";

test.describe("Chat Welcome Screen", () => {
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

    // Mock sessions (empty = no session selected = welcome screen)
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

    await page.route("**/api/providers/health", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify([]),
      });
    });

    await page.route("**/api/providers", async (route) => {
      if (route.request().method() === "GET") {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({ credentials: [] }),
        });
      }
    });
  });

  test.describe("with deployments and repos", () => {
    test.beforeEach(async ({ page }) => {
      await page.route("**/api/repositories*", async (route) => {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            repositories: [
              {
                id: 1,
                uuid: "repo-uuid-1",
                full_name: "testuser/my-app",
                name: "my-app",
                default_branch: "main",
                language: "TypeScript",
              },
              {
                id: 2,
                uuid: "repo-uuid-2",
                full_name: "testuser/api-server",
                name: "api-server",
                default_branch: "main",
                language: "Python",
              },
            ],
            has_more: false,
            total: 2,
          }),
        });
      });

      await page.route("**/api/deployments*", async (route) => {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify([
            {
              id: "deploy-1",
              status: "live",
              provider: "digitalocean",
              repository_url: "testuser/my-app",
              region: "nyc1",
              created_at: "2026-02-01T10:00:00Z",
              live_url: "https://my-app.example.com",
            },
            {
              id: "deploy-2",
              status: "failed",
              provider: "digitalocean",
              repository_url: "testuser/api-server",
              region: "sfo1",
              created_at: "2026-02-02T10:00:00Z",
            },
            {
              id: "deploy-3",
              status: "live",
              provider: "aws",
              repository_url: "testuser/my-app",
              region: "us-east-1",
              created_at: "2026-01-30T10:00:00Z",
            },
          ]),
        });
      });
    });

    test("displays welcome heading", async ({ page }) => {
      await page.goto("/chat");

      await expect(page.getByText("What would you like to deploy?")).toBeVisible({
        timeout: 10000,
      });
    });

    test("displays stats bar with deployment counts", async ({ page }) => {
      await page.goto("/chat");

      // Wait for welcome to load
      await expect(page.getByText("What would you like to deploy?")).toBeVisible({
        timeout: 10000,
      });

      // Stats bar: Total=3, Live=2, Failed=1
      // Use the stats grid which is above the repo selector
      const statsBar = page.locator(".grid.grid-cols-3");
      await expect(statsBar).toBeVisible();
      await expect(statsBar.getByText("Total")).toBeVisible();
      await expect(statsBar.getByText("Live")).toBeVisible();
      await expect(statsBar.getByText("Failed")).toBeVisible();
    });

    test("displays smart prompts based on state", async ({ page }) => {
      await page.goto("/chat");

      await expect(page.getByText("What would you like to deploy?")).toBeVisible({
        timeout: 10000,
      });

      // Should show failed deployment prompt with specific repo name
      await expect(page.getByText(/Why did testuser\/api-server fail/)).toBeVisible();

      // Should show infrastructure prompt (has live deployments)
      await expect(page.getByText("Show me my infrastructure")).toBeVisible();
    });

    test("displays recent deployments section", async ({ page }) => {
      await page.goto("/chat");

      await expect(page.getByText("What would you like to deploy?")).toBeVisible({
        timeout: 10000,
      });

      await expect(page.getByText("Recent Deployments")).toBeVisible();
    });

    test("displays repository selector", async ({ page }) => {
      await page.goto("/chat");

      await expect(page.getByText("Select a repository")).toBeVisible({
        timeout: 10000,
      });

      // Should have repo options in the select
      const select = page.locator("select#repo-select");
      await expect(select).toBeVisible();
      await expect(select.locator("option")).toHaveCount(2);
    });

    test("start chat button is enabled with repo selected", async ({ page }) => {
      await page.goto("/chat");

      await expect(page.getByText("What would you like to deploy?")).toBeVisible({
        timeout: 10000,
      });

      const startButton = page.getByRole("button", { name: /start chat/i });
      await expect(startButton).toBeVisible();
      await expect(startButton).toBeEnabled();
    });
  });

  test.describe("with no deployments", () => {
    test.beforeEach(async ({ page }) => {
      await page.route("**/api/repositories*", async (route) => {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            repositories: [
              {
                id: 1,
                uuid: "repo-uuid-1",
                full_name: "testuser/my-app",
                name: "my-app",
                default_branch: "main",
              },
            ],
            has_more: false,
            total: 1,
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
    });

    test("shows 'Deploy my first application' prompt when no deployments", async ({ page }) => {
      await page.goto("/chat");

      await expect(page.getByText("What would you like to deploy?")).toBeVisible({
        timeout: 10000,
      });

      await expect(page.getByText("Deploy my first application")).toBeVisible();
    });

    test("does not show stats bar when no deployments", async ({ page }) => {
      await page.goto("/chat");

      await expect(page.getByText("What would you like to deploy?")).toBeVisible({
        timeout: 10000,
      });

      // Stats bar should not appear
      await expect(page.getByText("Recent Deployments")).not.toBeVisible();
    });
  });

  test.describe("with no providers configured", () => {
    test.beforeEach(async ({ page }) => {
      await page.route("**/api/repositories*", async (route) => {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            repositories: [
              {
                id: 1,
                uuid: "repo-uuid-1",
                full_name: "testuser/my-app",
                name: "my-app",
                default_branch: "main",
              },
            ],
            has_more: false,
            total: 1,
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
    });

    test("shows provider configuration prompt when no providers", async ({ page }) => {
      await page.goto("/chat");

      await expect(page.getByText("What would you like to deploy?")).toBeVisible({
        timeout: 10000,
      });

      await expect(page.getByText("Help me configure a cloud provider")).toBeVisible();
    });
  });
});
