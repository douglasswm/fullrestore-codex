/**
 * E2E tests for first deployment journey.
 * T052 [US1] - TDD: Write FIRST, ensure FAIL before implementation.
 */

import { expect, test } from "@playwright/test";

test.describe("First Deployment Journey", () => {
  test.beforeEach(async ({ page }) => {
    // Mock authentication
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

  test("displays real-time deployment logs", async ({ page }) => {
    await page.goto("/deployments/deploy-123");

    // Mock initial deployment state
    await page.route("**/api/deployments/deploy-123", async (route) => {
      await route.fulfill({
        status: 200,
        body: JSON.stringify({
          id: "deploy-123",
          status: "provisioning",
          logs: [
            {
              timestamp: "2024-01-01T00:00:00Z",
              message: "Starting deployment...",
              type: "system",
            },
            {
              timestamp: "2024-01-01T00:00:01Z",
              message: "Generating infrastructure...",
              type: "system",
            },
          ],
        }),
      });
    });

    await expect(page.getByText(/Starting deployment/i)).toBeVisible();
    await expect(page.getByText(/Generating infrastructure/i)).toBeVisible();
  });

  test("allows cancellation of in-progress deployment", async ({ page }) => {
    await page.goto("/deployments/deploy-123");

    await page.route("**/api/deployments/deploy-123", async (route) => {
      if (route.request().method() === "GET") {
        await route.fulfill({
          status: 200,
          body: JSON.stringify({
            id: "deploy-123",
            status: "provisioning",
          }),
        });
      } else if (route.request().method() === "DELETE") {
        await route.fulfill({
          status: 200,
          body: JSON.stringify({
            id: "deploy-123",
            status: "cancelled",
          }),
        });
      }
    });

    await page.getByRole("button", { name: /cancel deployment/i }).click();

    // Confirm cancellation
    await page.getByRole("button", { name: /yes, cancel/i }).click();

    await expect(page.getByText(/deployment cancelled/i)).toBeVisible();
  });
});

test.describe("GitHub OAuth Flow", () => {
  test("redirects to GitHub for authentication", async ({ page }) => {
    // Clear any existing auth
    await page.addInitScript(() => {
      localStorage.removeItem("fullrestore-auth");
    });

    await page.goto("/");

    const loginButton = page.getByRole("button", { name: /sign in/i }).first();
    await expect(loginButton).toBeVisible();

    // Check that clicking login redirects to GitHub
    const [popup] = await Promise.all([page.waitForEvent("popup"), loginButton.click()]);

    expect(popup.url()).toContain("github.com/login/oauth");
  });

  test("handles OAuth callback and stores tokens", async ({ page }) => {
    await page.route("**/api/auth/github/callback*", async (route) => {
      await route.fulfill({
        status: 200,
        body: JSON.stringify({
          access_token: "jwt-access-token",
          refresh_token: "jwt-refresh-token",
          user: {
            id: "user-123",
            github_username: "testuser",
            avatar_url: "https://avatars.githubusercontent.com/u/12345678",
          },
        }),
      });
    });

    await page.goto("/auth/callback?code=test-oauth-code");

    // Should redirect to dashboard after successful auth
    await page.waitForURL("**/dashboard");

    // Verify tokens are stored
    const authState = await page.evaluate(() => {
      return localStorage.getItem("fullrestore-auth");
    });

    expect(authState).toBeTruthy();
    const parsed = JSON.parse(authState!);
    expect(parsed.state.accessToken).toBe("jwt-access-token");
  });
});

test.describe("Deployment Monitoring", () => {
  test.beforeEach(async ({ page }) => {
    await page.addInitScript(() => {
      localStorage.setItem(
        "fullrestore-auth",
        JSON.stringify({
          state: {
            user: { id: "user-123", github_username: "testuser" },
            accessToken: "mock-token",
            isAuthenticated: true,
          },
        })
      );
    });
  });

  test("shows deployment history on dashboard", async ({ page }) => {
    await page.route("**/api/deployments", async (route) => {
      await route.fulfill({
        status: 200,
        body: JSON.stringify([
          {
            id: "deploy-1",
            repository: "testuser/app1",
            status: "completed",
            live_url: "https://app1.ondigitalocean.app",
            created_at: "2024-01-15T10:00:00Z",
          },
          {
            id: "deploy-2",
            repository: "testuser/app2",
            status: "failed",
            error_message: "Invalid credentials",
            created_at: "2024-01-14T10:00:00Z",
          },
        ]),
      });
    });

    await page.goto("/dashboard");

    await expect(page.getByText(/app1/i)).toBeVisible();
    await expect(page.getByText(/completed/i)).toBeVisible();
    await expect(page.getByText(/app2/i)).toBeVisible();
    await expect(page.getByText(/failed/i)).toBeVisible();
  });

  test("allows viewing deployment details", async ({ page }) => {
    await page.route("**/api/deployments/deploy-123", async (route) => {
      await route.fulfill({
        status: 200,
        body: JSON.stringify({
          id: "deploy-123",
          repository: "testuser/my-app",
          status: "completed",
          live_url: "https://my-app.ondigitalocean.app",
          intent: {
            project_type: "nextjs",
            cloud_provider: "digitalocean",
            region: "nyc1",
          },
          logs: [
            { message: "Deployment started", timestamp: "2024-01-15T10:00:00Z" },
            { message: "Infrastructure provisioned", timestamp: "2024-01-15T10:02:00Z" },
            { message: "Deployment complete", timestamp: "2024-01-15T10:03:00Z" },
          ],
        }),
      });
    });

    await page.goto("/deployments/deploy-123");

    await expect(page.getByText(/my-app/i)).toBeVisible();
    await expect(page.getByText(/digitalocean/i)).toBeVisible();
    await expect(page.getByText(/nyc1/i)).toBeVisible();
    await expect(page.getByRole("link", { name: /my-app\.ondigitalocean\.app/i })).toBeVisible();
  });
});
