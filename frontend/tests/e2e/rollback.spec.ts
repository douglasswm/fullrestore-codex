/**
 * E2E tests for deployment rollback journey.
 * T154 [US5] - E2E test for rollback functionality.
 */

import { expect, test } from "@playwright/test";

test.describe("Deployment Rollback (T154)", () => {
  const mockDeploymentId = "deploy-123-abc";
  const mockUserId = "user-123";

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

  test.describe("Deployment History View (T160)", () => {
    test.beforeEach(async ({ page }) => {
      // Mock deployment detail
      await page.route(`**/api/deployments/${mockDeploymentId}`, async (route) => {
        await route.fulfill({
          status: 200,
          body: JSON.stringify({
            id: mockDeploymentId,
            repository_url: "https://github.com/user/repo",
            status: "live",
            provider: "digitalocean",
            region: "nyc1",
            live_url: "https://app.ondigitalocean.app",
            created_at: "2024-01-15T10:00:00Z",
            updated_at: "2024-01-15T10:30:00Z",
          }),
        });
      });

      // Mock deployment history
      await page.route(`**/api/deployments/${mockDeploymentId}/history`, async (route) => {
        await route.fulfill({
          status: 200,
          body: JSON.stringify({
            versions: [
              {
                version: 3,
                created_at: "2024-01-15T10:30:00Z",
                commit_sha: "abc123",
              },
              {
                version: 2,
                created_at: "2024-01-14T09:00:00Z",
                commit_sha: "def456",
              },
              {
                version: 1,
                created_at: "2024-01-13T08:00:00Z",
                commit_sha: "ghi789",
              },
            ],
          }),
        });
      });
    });

    test("should display deployment history on detail page", async ({ page }) => {
      await page.goto(`/deployments/${mockDeploymentId}`);

      // Should show history section
      await expect(page.getByText("Deployment History")).toBeVisible();

      // Should show version entries
      await expect(page.getByText("Version 3")).toBeVisible();
      await expect(page.getByText("Version 2")).toBeVisible();
      await expect(page.getByText("Version 1")).toBeVisible();
    });

    test("should show commit SHA for each version", async ({ page }) => {
      await page.goto(`/deployments/${mockDeploymentId}`);

      // Should show commit SHAs (first 7 chars typically displayed)
      await expect(page.getByText("abc123")).toBeVisible();
      await expect(page.getByText("def456")).toBeVisible();
    });

    test("should show rollback button for previous versions", async ({ page }) => {
      await page.goto(`/deployments/${mockDeploymentId}`);

      // Should have rollback buttons (not for current version)
      const rollbackButtons = page.getByRole("button", { name: /rollback/i });
      // Should have at least 2 rollback buttons (for versions 2 and 1)
      await expect(rollbackButtons).toHaveCount(2);
    });
  });

  test.describe("Rollback Flow (T161)", () => {
    test.beforeEach(async ({ page }) => {
      // Mock deployment detail
      await page.route(`**/api/deployments/${mockDeploymentId}`, async (route) => {
        await route.fulfill({
          status: 200,
          body: JSON.stringify({
            id: mockDeploymentId,
            repository_url: "https://github.com/user/repo",
            status: "live",
            provider: "digitalocean",
            region: "nyc1",
            live_url: "https://app.ondigitalocean.app",
            created_at: "2024-01-15T10:00:00Z",
          }),
        });
      });

      // Mock deployment history
      await page.route(`**/api/deployments/${mockDeploymentId}/history`, async (route) => {
        await route.fulfill({
          status: 200,
          body: JSON.stringify({
            versions: [
              { version: 2, created_at: "2024-01-15T10:00:00Z", commit_sha: "abc123" },
              { version: 1, created_at: "2024-01-14T09:00:00Z", commit_sha: "def456" },
            ],
          }),
        });
      });

      // Mock rollback endpoint
      await page.route(`**/api/deployments/${mockDeploymentId}/rollback`, async (route) => {
        if (route.request().method() === "POST") {
          await route.fulfill({
            status: 200,
            body: JSON.stringify({
              task_id: "task-rollback-123",
              status: "rolling_back",
              message: "Rolling back to version 1",
            }),
          });
        }
      });
    });

    test("should open rollback confirmation dialog", async ({ page }) => {
      await page.goto(`/deployments/${mockDeploymentId}`);

      // Click rollback button for version 1
      await page.getByRole("button", { name: /rollback to version 1/i }).click();

      // Should show confirmation dialog
      await expect(page.getByRole("dialog")).toBeVisible();
      await expect(page.getByText(/are you sure/i)).toBeVisible();
      await expect(page.getByText(/version 1/i)).toBeVisible();
    });

    test("should cancel rollback when cancel is clicked", async ({ page }) => {
      await page.goto(`/deployments/${mockDeploymentId}`);

      // Open dialog
      await page.getByRole("button", { name: /rollback to version 1/i }).click();

      // Click cancel
      await page.getByRole("button", { name: /cancel/i }).click();

      // Dialog should close
      await expect(page.getByRole("dialog")).not.toBeVisible();
    });

    test("should execute rollback when confirmed", async ({ page }) => {
      await page.goto(`/deployments/${mockDeploymentId}`);

      // Open dialog
      await page.getByRole("button", { name: /rollback to version 1/i }).click();

      // Confirm rollback
      await page.getByRole("button", { name: /confirm/i }).click();

      // Should show success message or status update
      await expect(
        page.getByText(/rolling back/i).or(page.getByText(/rollback started/i))
      ).toBeVisible();
    });

    test("should show rollback status during operation", async ({ page }) => {
      // Mock deployment in rolling_back state
      await page.route(`**/api/deployments/${mockDeploymentId}`, async (route) => {
        await route.fulfill({
          status: 200,
          body: JSON.stringify({
            id: mockDeploymentId,
            repository_url: "https://github.com/user/repo",
            status: "rolling_back",
            provider: "digitalocean",
          }),
        });
      });

      await page.goto(`/deployments/${mockDeploymentId}`);

      // Should show rolling back status
      await expect(page.getByText(/rolling back/i)).toBeVisible();
    });
  });

  test.describe("Rollback Error Handling", () => {
    test.beforeEach(async ({ page }) => {
      // Mock deployment detail
      await page.route(`**/api/deployments/${mockDeploymentId}`, async (route) => {
        await route.fulfill({
          status: 200,
          body: JSON.stringify({
            id: mockDeploymentId,
            repository_url: "https://github.com/user/repo",
            status: "live",
            provider: "digitalocean",
          }),
        });
      });

      // Mock deployment history
      await page.route(`**/api/deployments/${mockDeploymentId}/history`, async (route) => {
        await route.fulfill({
          status: 200,
          body: JSON.stringify({
            versions: [
              { version: 2, created_at: "2024-01-15T10:00:00Z", commit_sha: "abc123" },
              { version: 1, created_at: "2024-01-14T09:00:00Z", commit_sha: "def456" },
            ],
          }),
        });
      });
    });

    test("should show error when rollback fails", async ({ page }) => {
      // Mock failed rollback
      await page.route(`**/api/deployments/${mockDeploymentId}/rollback`, async (route) => {
        await route.fulfill({
          status: 500,
          body: JSON.stringify({
            detail: "Rollback failed: Provider error",
          }),
        });
      });

      await page.goto(`/deployments/${mockDeploymentId}`);

      // Open and confirm rollback
      await page.getByRole("button", { name: /rollback to version 1/i }).click();
      await page.getByRole("button", { name: /confirm/i }).click();

      // Should show error message
      await expect(page.getByText(/error/i).or(page.getByText(/failed/i))).toBeVisible();
    });

    test("should show conflict error when already rolling back", async ({ page }) => {
      // Mock conflict response
      await page.route(`**/api/deployments/${mockDeploymentId}/rollback`, async (route) => {
        await route.fulfill({
          status: 409,
          body: JSON.stringify({
            detail: "Deployment is already rolling back",
          }),
        });
      });

      await page.goto(`/deployments/${mockDeploymentId}`);

      // Try to rollback
      await page.getByRole("button", { name: /rollback to version 1/i }).click();
      await page.getByRole("button", { name: /confirm/i }).click();

      // Should show conflict message
      await expect(page.getByText(/already rolling back/i)).toBeVisible();
    });
  });

  test.describe("Empty History", () => {
    test("should show message when no history available", async ({ page }) => {
      await page.route(`**/api/deployments/${mockDeploymentId}`, async (route) => {
        await route.fulfill({
          status: 200,
          body: JSON.stringify({
            id: mockDeploymentId,
            repository_url: "https://github.com/user/repo",
            status: "live",
            provider: "digitalocean",
          }),
        });
      });

      await page.route(`**/api/deployments/${mockDeploymentId}/history`, async (route) => {
        await route.fulfill({
          status: 200,
          body: JSON.stringify({
            versions: [],
          }),
        });
      });

      await page.goto(`/deployments/${mockDeploymentId}`);

      // Should show no history message
      await expect(
        page.getByText(/no history/i).or(page.getByText(/no previous versions/i))
      ).toBeVisible();
    });
  });
});
