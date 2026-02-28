/**
 * E2E tests for deployment status updates in real-time.
 * T092 [US1] - Playwright tests verifying deployment status per Constitution Principle VI.
 */

import { expect, test } from "@playwright/test";

test.describe("Deployment Status Display", () => {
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

  test("displays pending deployment status", async ({ page }) => {
    await page.route("**/api/deployments/deploy-123", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          id: "deploy-123",
          repository_url: "testuser/my-app",
          branch: "main",
          provider: "digitalocean",
          status: "pending",
          logs: [],
          created_at: new Date().toISOString(),
        }),
      });
    });

    await page.goto("/deployments/deploy-123");

    // Verify pending status is displayed
    await expect(page.getByText(/pending/i)).toBeVisible();
  });

  test("displays analyzing deployment status", async ({ page }) => {
    await page.route("**/api/deployments/deploy-123", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          id: "deploy-123",
          repository_url: "testuser/my-app",
          branch: "main",
          provider: "digitalocean",
          status: "analyzing",
          logs: [
            {
              timestamp: new Date().toISOString(),
              message: "Analyzing repository...",
              log_type: "system",
            },
          ],
          created_at: new Date().toISOString(),
        }),
      });
    });

    await page.goto("/deployments/deploy-123");

    await expect(page.getByText(/analyzing/i)).toBeVisible();
  });

  test("displays generating deployment status", async ({ page }) => {
    await page.route("**/api/deployments/deploy-123", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          id: "deploy-123",
          repository_url: "testuser/my-app",
          branch: "main",
          provider: "digitalocean",
          status: "generating",
          logs: [
            {
              timestamp: new Date().toISOString(),
              message: "Generating Terraform configuration...",
              log_type: "system",
            },
          ],
          created_at: new Date().toISOString(),
        }),
      });
    });

    await page.goto("/deployments/deploy-123");

    await expect(page.getByText(/generating/i)).toBeVisible();
  });

  test("displays provisioning deployment status", async ({ page }) => {
    await page.route("**/api/deployments/deploy-123", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          id: "deploy-123",
          repository_url: "testuser/my-app",
          branch: "main",
          provider: "digitalocean",
          status: "provisioning",
          logs: [
            {
              timestamp: new Date().toISOString(),
              message: "Provisioning infrastructure...",
              log_type: "system",
            },
          ],
          created_at: new Date().toISOString(),
        }),
      });
    });

    await page.goto("/deployments/deploy-123");

    await expect(page.getByText(/provisioning/i)).toBeVisible();
  });

  test("displays completed deployment status with live URL", async ({ page }) => {
    await page.route("**/api/deployments/deploy-123", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          id: "deploy-123",
          repository_url: "testuser/my-app",
          branch: "main",
          provider: "digitalocean",
          status: "completed",
          live_url: "https://my-app.ondigitalocean.app",
          logs: [
            {
              timestamp: new Date().toISOString(),
              message: "Deployment complete!",
              log_type: "system",
            },
          ],
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString(),
        }),
      });
    });

    await page.goto("/deployments/deploy-123");

    // Verify completed status
    await expect(page.getByText(/completed/i).or(page.getByText(/success/i))).toBeVisible();

    // Verify live URL is displayed and clickable
    const viewSiteButton = page.getByRole("link", { name: /view site/i });
    await expect(viewSiteButton).toBeVisible();
    await expect(viewSiteButton).toHaveAttribute("href", "https://my-app.ondigitalocean.app");
  });

  test("displays failed deployment status with error message", async ({ page }) => {
    await page.route("**/api/deployments/deploy-123", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          id: "deploy-123",
          repository_url: "testuser/my-app",
          branch: "main",
          provider: "digitalocean",
          status: "failed",
          error_message: "Failed to provision: Invalid API token",
          logs: [
            {
              timestamp: new Date().toISOString(),
              message: "Error: Invalid API token",
              log_type: "stderr",
            },
          ],
          created_at: new Date().toISOString(),
        }),
      });
    });

    await page.goto("/deployments/deploy-123");

    // Verify failed status
    await expect(page.getByText(/failed/i)).toBeVisible();

    // Verify error message
    await expect(page.getByText(/invalid api token/i)).toBeVisible();
  });

  test("displays cancelled deployment status", async ({ page }) => {
    await page.route("**/api/deployments/deploy-123", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          id: "deploy-123",
          repository_url: "testuser/my-app",
          branch: "main",
          provider: "digitalocean",
          status: "cancelled",
          logs: [],
          created_at: new Date().toISOString(),
        }),
      });
    });

    await page.goto("/deployments/deploy-123");

    await expect(page.getByText(/cancelled/i)).toBeVisible();
  });

  test("shows cancel button for in-progress deployments", async ({ page }) => {
    await page.route("**/api/deployments/deploy-123", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          id: "deploy-123",
          repository_url: "testuser/my-app",
          branch: "main",
          provider: "digitalocean",
          status: "provisioning",
          logs: [],
          created_at: new Date().toISOString(),
        }),
      });
    });

    await page.goto("/deployments/deploy-123");

    // Cancel button should be visible for in-progress deployments
    const cancelButton = page.getByRole("button", { name: /cancel/i });
    await expect(cancelButton).toBeVisible();
  });

  test("hides cancel button for completed deployments", async ({ page }) => {
    await page.route("**/api/deployments/deploy-123", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          id: "deploy-123",
          repository_url: "testuser/my-app",
          branch: "main",
          provider: "digitalocean",
          status: "completed",
          live_url: "https://my-app.ondigitalocean.app",
          logs: [],
          created_at: new Date().toISOString(),
        }),
      });
    });

    await page.goto("/deployments/deploy-123");

    // Cancel button should not be visible for completed deployments
    const cancelButton = page.getByRole("button", { name: /cancel/i });
    await expect(cancelButton).not.toBeVisible();
  });

  test("cancels deployment when cancel button clicked", async ({ page }) => {
    let cancelled = false;

    await page.route("**/api/deployments/deploy-123", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          id: "deploy-123",
          repository_url: "testuser/my-app",
          branch: "main",
          provider: "digitalocean",
          status: cancelled ? "cancelled" : "provisioning",
          logs: [],
          created_at: new Date().toISOString(),
        }),
      });
    });

    await page.route("**/api/deployments/deploy-123/cancel", async (route) => {
      cancelled = true;
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({ success: true }),
      });
    });

    await page.goto("/deployments/deploy-123");

    // Click cancel button
    await page.getByRole("button", { name: /cancel/i }).click();

    // Status should update (might need page refresh depending on implementation)
    // The cancel API was called successfully
    expect(cancelled).toBe(true);
  });

  test("displays deployment details in overview tab", async ({ page }) => {
    await page.route("**/api/deployments/deploy-123", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          id: "deploy-123",
          repository_url: "testuser/my-app",
          branch: "main",
          provider: "digitalocean",
          region: "nyc1",
          status: "completed",
          live_url: "https://my-app.ondigitalocean.app",
          logs: [],
          created_at: "2024-01-15T10:00:00Z",
          updated_at: "2024-01-15T10:05:00Z",
        }),
      });
    });

    await page.goto("/deployments/deploy-123");

    // Verify overview tab is active by default
    await expect(page.getByRole("button", { name: /overview/i })).toBeVisible();

    // Verify deployment details
    await expect(page.getByText("testuser/my-app")).toBeVisible();
    await expect(page.getByText("main")).toBeVisible();
    await expect(page.getByText("digitalocean")).toBeVisible();
    await expect(page.getByText("nyc1")).toBeVisible();
  });

  test("switches between overview and logs tabs", async ({ page }) => {
    await page.route("**/api/deployments/deploy-123", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          id: "deploy-123",
          repository_url: "testuser/my-app",
          branch: "main",
          provider: "digitalocean",
          status: "completed",
          logs: [
            { timestamp: new Date().toISOString(), message: "Log entry 1", log_type: "system" },
            { timestamp: new Date().toISOString(), message: "Log entry 2", log_type: "stdout" },
          ],
          created_at: new Date().toISOString(),
        }),
      });
    });

    await page.goto("/deployments/deploy-123");

    // Verify overview tab content
    await expect(page.getByText(/deployment details/i)).toBeVisible();

    // Click logs tab
    await page.getByRole("button", { name: /logs/i }).click();

    // Verify logs tab content
    await expect(page.getByText("Log entry 1")).toBeVisible();
    await expect(page.getByText("Log entry 2")).toBeVisible();

    // Switch back to overview
    await page.getByRole("button", { name: /overview/i }).click();

    // Verify back on overview
    await expect(page.getByText(/deployment details/i)).toBeVisible();
  });

  test("shows log count badge on logs tab", async ({ page }) => {
    await page.route("**/api/deployments/deploy-123", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          id: "deploy-123",
          repository_url: "testuser/my-app",
          branch: "main",
          provider: "digitalocean",
          status: "provisioning",
          logs: [
            { timestamp: new Date().toISOString(), message: "Log 1", log_type: "system" },
            { timestamp: new Date().toISOString(), message: "Log 2", log_type: "system" },
            { timestamp: new Date().toISOString(), message: "Log 3", log_type: "system" },
          ],
          created_at: new Date().toISOString(),
        }),
      });
    });

    await page.goto("/deployments/deploy-123");

    // Logs tab should show count badge
    const logsTab = page.getByRole("button", { name: /logs/i });
    await expect(logsTab).toContainText("3");
  });

  test("displays recent logs preview in overview", async ({ page }) => {
    await page.route("**/api/deployments/deploy-123", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          id: "deploy-123",
          repository_url: "testuser/my-app",
          branch: "main",
          provider: "digitalocean",
          status: "provisioning",
          logs: [
            {
              timestamp: new Date().toISOString(),
              message: "Starting deployment...",
              log_type: "system",
            },
            {
              timestamp: new Date().toISOString(),
              message: "Cloning repository...",
              log_type: "system",
            },
          ],
          created_at: new Date().toISOString(),
        }),
      });
    });

    await page.goto("/deployments/deploy-123");

    // Verify recent logs section in overview
    await expect(page.getByText(/recent logs/i)).toBeVisible();
    await expect(page.getByText("Starting deployment...")).toBeVisible();
  });

  test("shows loading state while fetching deployment", async ({ page }) => {
    await page.route("**/api/deployments/deploy-123", async (route) => {
      // Delay response to see loading state
      await new Promise((resolve) => setTimeout(resolve, 500));
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          id: "deploy-123",
          repository_url: "testuser/my-app",
          branch: "main",
          provider: "digitalocean",
          status: "completed",
          logs: [],
          created_at: new Date().toISOString(),
        }),
      });
    });

    await page.goto("/deployments/deploy-123");

    // Should show loading state
    await expect(page.getByText(/loading deployment/i)).toBeVisible();

    // Wait for content to load
    await expect(page.getByText("testuser/my-app")).toBeVisible();
  });

  test("shows deployment not found for invalid ID", async ({ page }) => {
    await page.route("**/api/deployments/invalid-id", async (route) => {
      await route.fulfill({
        status: 404,
        contentType: "application/json",
        body: JSON.stringify({ error: "Deployment not found" }),
      });
    });

    await page.goto("/deployments/invalid-id");

    // Should show not found message
    await expect(page.getByText(/deployment not found/i)).toBeVisible();

    // Should have link to dashboard
    await expect(page.getByRole("link", { name: /dashboard/i })).toBeVisible();
  });

  test("back button navigates to dashboard", async ({ page }) => {
    await page.route("**/api/deployments/deploy-123", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          id: "deploy-123",
          repository_url: "testuser/my-app",
          branch: "main",
          provider: "digitalocean",
          status: "completed",
          logs: [],
          created_at: new Date().toISOString(),
        }),
      });
    });

    await page.route("**/api/deployments*", async (route) => {
      if (!route.request().url().includes("/deploy-123")) {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify([]),
        });
      }
    });

    await page.goto("/deployments/deploy-123");

    // Wait for content
    await expect(page.getByText("testuser/my-app")).toBeVisible();

    // Click back button
    const backButton = page
      .locator("button")
      .filter({ has: page.locator("svg") })
      .first();
    await backButton.click();

    // Should navigate to dashboard
    await page.waitForURL("**/dashboard");
  });

  test("redirects to home when not authenticated", async ({ page }) => {
    // Clear auth
    await page.addInitScript(() => {
      localStorage.removeItem("fullrestore-auth");
    });

    await page.goto("/deployments/deploy-123");

    // Should redirect to landing page
    await page.waitForURL("/");
    await expect(page.getByRole("heading", { name: /deploy to production/i })).toBeVisible();
  });

  test("displays created and updated timestamps", async ({ page }) => {
    await page.route("**/api/deployments/deploy-123", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          id: "deploy-123",
          repository_url: "testuser/my-app",
          branch: "main",
          provider: "digitalocean",
          status: "completed",
          logs: [],
          created_at: "2024-01-15T10:00:00Z",
          updated_at: "2024-01-15T10:30:00Z",
        }),
      });
    });

    await page.goto("/deployments/deploy-123");

    // Verify timestamp labels exist
    await expect(page.getByText(/created/i)).toBeVisible();
    await expect(page.getByText(/last updated/i)).toBeVisible();
  });
});

test.describe("Dashboard Deployment List", () => {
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

  test("displays deployments on dashboard", async ({ page }) => {
    await page.route("**/api/deployments*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify([
          {
            id: "deploy-1",
            repository_url: "testuser/app-one",
            status: "completed",
            live_url: "https://app-one.ondigitalocean.app",
            created_at: "2024-01-15T10:00:00Z",
          },
          {
            id: "deploy-2",
            repository_url: "testuser/app-two",
            status: "failed",
            error_message: "Build failed",
            created_at: "2024-01-14T10:00:00Z",
          },
          {
            id: "deploy-3",
            repository_url: "testuser/app-three",
            status: "provisioning",
            created_at: "2024-01-16T10:00:00Z",
          },
        ]),
      });
    });

    await page.goto("/dashboard");

    // Verify all deployments are listed
    await expect(page.getByText("testuser/app-one")).toBeVisible();
    await expect(page.getByText("testuser/app-two")).toBeVisible();
    await expect(page.getByText("testuser/app-three")).toBeVisible();

    // Verify status indicators
    await expect(page.getByText(/completed/i).first()).toBeVisible();
    await expect(page.getByText(/failed/i)).toBeVisible();
    await expect(page.getByText(/provisioning/i)).toBeVisible();
  });

  test("shows new deployment button", async ({ page }) => {
    await page.route("**/api/deployments*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify([]),
      });
    });

    await page.goto("/dashboard");

    // New deployment button should be visible
    const newDeployButton = page
      .getByRole("button", { name: /new deployment/i })
      .or(page.getByRole("link", { name: /new deployment/i }));
    await expect(newDeployButton).toBeVisible();
  });

  test("clicking deployment navigates to detail page", async ({ page }) => {
    await page.route("**/api/deployments*", async (route) => {
      if (route.request().url().includes("/deploy-123")) {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            id: "deploy-123",
            repository_url: "testuser/my-app",
            branch: "main",
            provider: "digitalocean",
            status: "completed",
            logs: [],
            created_at: new Date().toISOString(),
          }),
        });
      } else {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify([
            {
              id: "deploy-123",
              repository_url: "testuser/my-app",
              status: "completed",
              created_at: new Date().toISOString(),
            },
          ]),
        });
      }
    });

    await page.goto("/dashboard");

    // Click on deployment
    await page.getByText("testuser/my-app").click();

    // Should navigate to deployment detail
    await page.waitForURL("**/deployments/deploy-123");
  });
});
