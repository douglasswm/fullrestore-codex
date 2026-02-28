/**
 * E2E tests for deployment teardown journey.
 * T164 [US6] - E2E test for teardown functionality.
 */

import { expect, test } from "@playwright/test";

test.describe("Deployment Teardown (T164)", () => {
  const mockDeploymentId = "deploy-123-abc";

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

  test.describe("Teardown Dialog (T170)", () => {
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
    });

    test("should show delete/teardown button on deployment detail page", async ({ page }) => {
      await page.goto(`/deployments/${mockDeploymentId}`);

      // Should have a delete or teardown button
      await expect(
        page
          .getByRole("button", { name: /delete/i })
          .or(page.getByRole("button", { name: /teardown/i }))
      ).toBeVisible();
    });

    test("should open teardown confirmation dialog", async ({ page }) => {
      await page.goto(`/deployments/${mockDeploymentId}`);

      // Click delete/teardown button
      await page
        .getByRole("button", { name: /delete/i })
        .or(page.getByRole("button", { name: /teardown/i }))
        .click();

      // Should show confirmation dialog
      await expect(page.getByRole("dialog")).toBeVisible();
      await expect(page.getByText(/are you sure/i)).toBeVisible();
    });

    test("should warn about permanent deletion", async ({ page }) => {
      await page.goto(`/deployments/${mockDeploymentId}`);

      // Open dialog
      await page
        .getByRole("button", { name: /delete/i })
        .or(page.getByRole("button", { name: /teardown/i }))
        .click();

      // Should show warning about permanent deletion
      await expect(
        page
          .getByText(/permanent/i)
          .or(page.getByText(/cannot be undone/i).or(page.getByText(/will destroy/i)))
      ).toBeVisible();
    });

    test("should cancel teardown when cancel is clicked", async ({ page }) => {
      await page.goto(`/deployments/${mockDeploymentId}`);

      // Open dialog
      await page
        .getByRole("button", { name: /delete/i })
        .or(page.getByRole("button", { name: /teardown/i }))
        .click();

      // Click cancel
      await page.getByRole("button", { name: /cancel/i }).click();

      // Dialog should close
      await expect(page.getByRole("dialog")).not.toBeVisible();
    });
  });

  test.describe("Teardown Flow (T171)", () => {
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

      // Mock teardown endpoint (DELETE)
      await page.route(`**/api/deployments/${mockDeploymentId}`, async (route) => {
        if (route.request().method() === "DELETE") {
          await route.fulfill({
            status: 200,
            body: JSON.stringify({
              status: "destroying",
              task_id: "task-destroy-123",
              message: "Infrastructure teardown started",
              resources_to_destroy: [],
            }),
          });
        } else {
          // GET request for detail
          await route.fulfill({
            status: 200,
            body: JSON.stringify({
              id: mockDeploymentId,
              repository_url: "https://github.com/user/repo",
              status: "live",
              provider: "digitalocean",
            }),
          });
        }
      });
    });

    test("should execute teardown when confirmed", async ({ page }) => {
      await page.goto(`/deployments/${mockDeploymentId}`);

      // Open and confirm teardown
      await page
        .getByRole("button", { name: /delete/i })
        .or(page.getByRole("button", { name: /teardown/i }))
        .click();
      await page.getByRole("button", { name: /confirm/i }).click();

      // Should show destroying status or redirect
      await expect(
        page
          .getByText(/destroying/i)
          .or(page.getByText(/teardown started/i).or(page.getByText(/being destroyed/i)))
      ).toBeVisible();
    });

    test("should show destroying status during operation", async ({ page }) => {
      // Mock deployment in destroying state
      await page.route(`**/api/deployments/${mockDeploymentId}`, async (route) => {
        await route.fulfill({
          status: 200,
          body: JSON.stringify({
            id: mockDeploymentId,
            repository_url: "https://github.com/user/repo",
            status: "destroying",
            provider: "digitalocean",
          }),
        });
      });

      await page.goto(`/deployments/${mockDeploymentId}`);

      // Should show destroying status
      await expect(page.getByText(/destroying/i)).toBeVisible();
    });

    test("should show destroyed status after completion", async ({ page }) => {
      // Mock deployment in destroyed state
      await page.route(`**/api/deployments/${mockDeploymentId}`, async (route) => {
        await route.fulfill({
          status: 200,
          body: JSON.stringify({
            id: mockDeploymentId,
            repository_url: "https://github.com/user/repo",
            status: "destroyed",
            provider: "digitalocean",
          }),
        });
      });

      await page.goto(`/deployments/${mockDeploymentId}`);

      // Should show destroyed status
      await expect(page.getByText(/destroyed/i)).toBeVisible();
    });
  });

  test.describe("Bulk Teardown (T171)", () => {
    test.beforeEach(async ({ page }) => {
      // Mock deployments list
      await page.route("**/api/deployments*", async (route) => {
        if (route.request().method() === "GET") {
          await route.fulfill({
            status: 200,
            body: JSON.stringify([
              {
                id: "deploy-1",
                repository_url: "https://github.com/user/repo1",
                status: "live",
                provider: "digitalocean",
              },
              {
                id: "deploy-2",
                repository_url: "https://github.com/user/repo2",
                status: "live",
                provider: "cloudflare",
              },
              {
                id: "deploy-3",
                repository_url: "https://github.com/user/repo3",
                status: "failed",
                provider: "digitalocean",
              },
            ]),
          });
        }
      });

      // Mock bulk teardown endpoint
      await page.route("**/api/deployments/bulk-teardown", async (route) => {
        await route.fulfill({
          status: 200,
          body: JSON.stringify({
            accepted: ["deploy-1", "deploy-2"],
            rejected: [],
          }),
        });
      });
    });

    test("should show selection checkboxes in list view", async ({ page }) => {
      await page.goto("/deployments");

      // Should have checkboxes for selection
      const checkboxes = page.getByRole("checkbox");
      // At least one checkbox should be visible
      await expect(checkboxes.first()).toBeVisible();
    });

    test("should enable bulk actions when items selected", async ({ page }) => {
      await page.goto("/deployments");

      // Select a deployment
      await page.getByRole("checkbox").first().click();

      // Bulk actions should become visible
      await expect(
        page
          .getByRole("button", { name: /delete selected/i })
          .or(page.getByRole("button", { name: /bulk/i }))
      ).toBeVisible();
    });

    test("should open bulk teardown dialog", async ({ page }) => {
      await page.goto("/deployments");

      // Select deployments
      await page.getByRole("checkbox").first().click();

      // Click bulk delete
      await page
        .getByRole("button", { name: /delete selected/i })
        .or(page.getByRole("button", { name: /bulk delete/i }))
        .click();

      // Should show confirmation dialog
      await expect(page.getByRole("dialog")).toBeVisible();
      await expect(page.getByText(/are you sure/i)).toBeVisible();
    });

    test("should show count of selected deployments", async ({ page }) => {
      await page.goto("/deployments");

      // Select multiple deployments
      const checkboxes = page.getByRole("checkbox");
      await checkboxes.nth(0).click();
      await checkboxes.nth(1).click();

      // Should show count
      await expect(page.getByText(/2 selected/i).or(page.getByText(/selected: 2/i))).toBeVisible();
    });
  });

  test.describe("Teardown Error Handling", () => {
    test("should show error when teardown fails", async ({ page }) => {
      await page.route(`**/api/deployments/${mockDeploymentId}`, async (route) => {
        if (route.request().method() === "DELETE") {
          await route.fulfill({
            status: 500,
            body: JSON.stringify({
              detail: "Teardown failed: Provider error",
            }),
          });
        } else {
          await route.fulfill({
            status: 200,
            body: JSON.stringify({
              id: mockDeploymentId,
              status: "live",
              repository_url: "https://github.com/user/repo",
              provider: "digitalocean",
            }),
          });
        }
      });

      await page.goto(`/deployments/${mockDeploymentId}`);

      // Open and confirm teardown
      await page
        .getByRole("button", { name: /delete/i })
        .or(page.getByRole("button", { name: /teardown/i }))
        .click();
      await page.getByRole("button", { name: /confirm/i }).click();

      // Should show error
      await expect(page.getByText(/error/i).or(page.getByText(/failed/i))).toBeVisible();
    });

    test("should show conflict error when already destroying", async ({ page }) => {
      await page.route(`**/api/deployments/${mockDeploymentId}`, async (route) => {
        if (route.request().method() === "DELETE") {
          await route.fulfill({
            status: 409,
            body: JSON.stringify({
              detail: "Deployment is already being destroyed",
            }),
          });
        } else {
          await route.fulfill({
            status: 200,
            body: JSON.stringify({
              id: mockDeploymentId,
              status: "live",
              repository_url: "https://github.com/user/repo",
              provider: "digitalocean",
            }),
          });
        }
      });

      await page.goto(`/deployments/${mockDeploymentId}`);

      // Open and confirm teardown
      await page
        .getByRole("button", { name: /delete/i })
        .or(page.getByRole("button", { name: /teardown/i }))
        .click();
      await page.getByRole("button", { name: /confirm/i }).click();

      // Should show conflict message
      await expect(
        page.getByText(/already being destroyed/i).or(page.getByText(/already/i))
      ).toBeVisible();
    });
  });

  test.describe("Disabled States", () => {
    test("should disable teardown for destroying deployment", async ({ page }) => {
      await page.route(`**/api/deployments/${mockDeploymentId}`, async (route) => {
        await route.fulfill({
          status: 200,
          body: JSON.stringify({
            id: mockDeploymentId,
            status: "destroying",
            repository_url: "https://github.com/user/repo",
            provider: "digitalocean",
          }),
        });
      });

      await page.goto(`/deployments/${mockDeploymentId}`);

      // Delete button should be disabled or hidden
      const deleteButton = page
        .getByRole("button", { name: /delete/i })
        .or(page.getByRole("button", { name: /teardown/i }));

      // Either disabled or not present
      if ((await deleteButton.count()) > 0) {
        await expect(deleteButton).toBeDisabled();
      }
    });

    test("should hide teardown for destroyed deployment", async ({ page }) => {
      await page.route(`**/api/deployments/${mockDeploymentId}`, async (route) => {
        await route.fulfill({
          status: 200,
          body: JSON.stringify({
            id: mockDeploymentId,
            status: "destroyed",
            repository_url: "https://github.com/user/repo",
            provider: "digitalocean",
          }),
        });
      });

      await page.goto(`/deployments/${mockDeploymentId}`);

      // Delete button should not be visible for destroyed deployments
      await expect(
        page
          .getByRole("button", { name: /delete/i })
          .or(page.getByRole("button", { name: /teardown/i }))
      ).not.toBeVisible();
    });
  });
});
