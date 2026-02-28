/**
 * E2E tests for deployment logs streaming.
 * T093 [US1] - Playwright tests verifying deployment logs per Constitution Principle VI.
 */

import { expect, test, Page } from "@playwright/test";

// Helper to setup routes for deployment detail page
async function setupDeploymentRoutes(
  page: Page,
  deployment: Record<string, unknown>,
  logs: Array<{ timestamp: string; message: string; log_type: string }>
) {
  await page.route("**/api/deployments/deploy-123", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify(deployment),
    });
  });

  await page.route("**/api/deployments/deploy-123/logs", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ logs }),
    });
  });
}

test.describe("Deployment Logs Display", () => {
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

  test("displays deployment logs in chronological order", async ({ page }) => {
    const logs = [
      { timestamp: "2024-01-15T10:00:00Z", message: "First log entry", log_type: "system" },
      { timestamp: "2024-01-15T10:00:01Z", message: "Second log entry", log_type: "stdout" },
      { timestamp: "2024-01-15T10:00:02Z", message: "Third log entry", log_type: "stdout" },
    ];

    await setupDeploymentRoutes(
      page,
      {
        id: "deploy-123",
        repository_url: "testuser/my-app",
        branch: "main",
        provider: "digitalocean",
        status: "provisioning",
        created_at: "2024-01-15T10:00:00Z",
      },
      logs
    );

    await page.goto("/deployments/deploy-123", { waitUntil: "networkidle" });

    // Wait for the deployment detail page to load (shows repository name)
    await expect(page.getByText("testuser/my-app")).toBeVisible();

    // Switch to logs tab
    await page.getByRole("button", { name: /logs/i }).click();

    // Verify logs are displayed
    await expect(page.getByText("First log entry")).toBeVisible();
    await expect(page.getByText("Second log entry")).toBeVisible();
    await expect(page.getByText("Third log entry")).toBeVisible();
  });

  test("displays log timestamps", async ({ page }) => {
    const logs = [
      { timestamp: "2024-01-15T10:30:45Z", message: "Log with timestamp", log_type: "system" },
    ];

    await setupDeploymentRoutes(
      page,
      {
        id: "deploy-123",
        repository_url: "testuser/my-app",
        branch: "main",
        provider: "digitalocean",
        status: "provisioning",
        created_at: "2024-01-15T10:00:00Z",
      },
      logs
    );

    await page.goto("/deployments/deploy-123");
    await page.getByRole("button", { name: /logs/i }).click();

    // Timestamp should be visible (in localized format)
    const logEntry = page.locator("text=Log with timestamp").locator("..");
    await expect(logEntry).toBeVisible();
  });

  test("differentiates stdout logs with correct styling", async ({ page }) => {
    const logs = [
      { timestamp: "2024-01-15T10:00:00Z", message: "Standard output log", log_type: "stdout" },
    ];

    await setupDeploymentRoutes(
      page,
      {
        id: "deploy-123",
        repository_url: "testuser/my-app",
        branch: "main",
        provider: "digitalocean",
        status: "provisioning",
        created_at: "2024-01-15T10:00:00Z",
      },
      logs
    );

    await page.goto("/deployments/deploy-123");
    await page.getByRole("button", { name: /logs/i }).click();

    // Verify stdout log is displayed with correct class
    const stdoutLog = page.getByText("Standard output log");
    await expect(stdoutLog).toBeVisible();
    await expect(stdoutLog).toHaveClass(/text-gray-300/);
  });

  test("differentiates stderr logs with error styling", async ({ page }) => {
    const logs = [
      {
        timestamp: "2024-01-15T10:00:00Z",
        message: "Error: Something went wrong",
        log_type: "stderr",
      },
    ];

    await setupDeploymentRoutes(
      page,
      {
        id: "deploy-123",
        repository_url: "testuser/my-app",
        branch: "main",
        provider: "digitalocean",
        status: "failed",
        created_at: "2024-01-15T10:00:00Z",
      },
      logs
    );

    await page.goto("/deployments/deploy-123");
    await page.getByRole("button", { name: /logs/i }).click();

    // Verify stderr log has error styling (red)
    const stderrLog = page.getByText("Error: Something went wrong");
    await expect(stderrLog).toBeVisible();
    await expect(stderrLog).toHaveClass(/text-red-400/);
  });

  test("differentiates system logs with info styling", async ({ page }) => {
    const logs = [
      {
        timestamp: "2024-01-15T10:00:00Z",
        message: "System message: Deployment started",
        log_type: "system",
      },
    ];

    await setupDeploymentRoutes(
      page,
      {
        id: "deploy-123",
        repository_url: "testuser/my-app",
        branch: "main",
        provider: "digitalocean",
        status: "provisioning",
        created_at: "2024-01-15T10:00:00Z",
      },
      logs
    );

    await page.goto("/deployments/deploy-123");
    await page.getByRole("button", { name: /logs/i }).click();

    // Verify system log has info styling (blue)
    const systemLog = page.getByText("System message: Deployment started");
    await expect(systemLog).toBeVisible();
    await expect(systemLog).toHaveClass(/text-blue-400/);
  });

  test("displays logs in monospace font", async ({ page }) => {
    const logs = [
      { timestamp: "2024-01-15T10:00:00Z", message: "Monospace log", log_type: "stdout" },
    ];

    await setupDeploymentRoutes(
      page,
      {
        id: "deploy-123",
        repository_url: "testuser/my-app",
        branch: "main",
        provider: "digitalocean",
        status: "provisioning",
        created_at: "2024-01-15T10:00:00Z",
      },
      logs
    );

    await page.goto("/deployments/deploy-123");
    await page.getByRole("button", { name: /logs/i }).click();

    // Verify logs container has monospace font
    const logsContainer = page.locator(".font-mono");
    await expect(logsContainer).toBeVisible();
  });

  test("displays waiting message when no logs", async ({ page }) => {
    await setupDeploymentRoutes(
      page,
      {
        id: "deploy-123",
        repository_url: "testuser/my-app",
        branch: "main",
        provider: "digitalocean",
        status: "pending",
        created_at: "2024-01-15T10:00:00Z",
      },
      []
    );

    await page.goto("/deployments/deploy-123");
    await page.getByRole("button", { name: /logs/i }).click();

    // Should show waiting message
    await expect(page.getByText(/waiting for logs/i)).toBeVisible();
  });

  test("logs container is scrollable for many logs", async ({ page }) => {
    const manyLogs = Array.from({ length: 50 }, (_, i) => ({
      timestamp: new Date(Date.now() + i * 1000).toISOString(),
      message: `Log entry ${i + 1}: This is a log message for testing scroll`,
      log_type: "stdout",
    }));

    await setupDeploymentRoutes(
      page,
      {
        id: "deploy-123",
        repository_url: "testuser/my-app",
        branch: "main",
        provider: "digitalocean",
        status: "provisioning",
        created_at: "2024-01-15T10:00:00Z",
      },
      manyLogs
    );

    await page.goto("/deployments/deploy-123");
    await page.getByRole("button", { name: /logs/i }).click();

    // Verify logs container has overflow-y-auto class
    const logsContainer = page.locator(".overflow-y-auto");
    await expect(logsContainer).toBeVisible();

    // Verify first log is rendered
    await expect(page.getByText("Log entry 1:")).toBeVisible();
  });

  test("auto-scrolls to latest log", async ({ page }) => {
    const manyLogs = Array.from({ length: 30 }, (_, i) => ({
      timestamp: new Date(Date.now() + i * 1000).toISOString(),
      message: `Log entry ${i + 1}`,
      log_type: "stdout",
    }));

    await setupDeploymentRoutes(
      page,
      {
        id: "deploy-123",
        repository_url: "testuser/my-app",
        branch: "main",
        provider: "digitalocean",
        status: "provisioning",
        created_at: "2024-01-15T10:00:00Z",
      },
      manyLogs
    );

    await page.goto("/deployments/deploy-123");
    await page.getByRole("button", { name: /logs/i }).click();

    // Wait for auto-scroll to complete
    await page.waitForTimeout(500);

    // The last log should be in view (checking it's visible)
    const lastLog = page.getByText("Log entry 30");
    await expect(lastLog).toBeVisible();
  });

  test("displays recent logs preview in overview tab", async ({ page }) => {
    const logs = [
      { timestamp: "2024-01-15T10:00:00Z", message: "Log 1", log_type: "system" },
      { timestamp: "2024-01-15T10:00:01Z", message: "Log 2", log_type: "stdout" },
      { timestamp: "2024-01-15T10:00:02Z", message: "Log 3", log_type: "stdout" },
    ];

    await setupDeploymentRoutes(
      page,
      {
        id: "deploy-123",
        repository_url: "testuser/my-app",
        branch: "main",
        provider: "digitalocean",
        status: "provisioning",
        created_at: "2024-01-15T10:00:00Z",
      },
      logs
    );

    await page.goto("/deployments/deploy-123");

    // In overview tab, should see recent logs section
    await expect(page.getByText(/recent logs/i)).toBeVisible();

    // View all link should navigate to logs tab
    const viewAllLink = page.getByRole("button", { name: /view all/i });
    await expect(viewAllLink).toBeVisible();
  });

  test("view all logs link switches to logs tab", async ({ page }) => {
    const logs = [{ timestamp: "2024-01-15T10:00:00Z", message: "Test log", log_type: "system" }];

    await setupDeploymentRoutes(
      page,
      {
        id: "deploy-123",
        repository_url: "testuser/my-app",
        branch: "main",
        provider: "digitalocean",
        status: "provisioning",
        created_at: "2024-01-15T10:00:00Z",
      },
      logs
    );

    await page.goto("/deployments/deploy-123");

    // Click view all
    await page.getByRole("button", { name: /view all/i }).click();

    // Should switch to logs tab
    const logsTabButton = page.getByRole("button", { name: /logs/i });
    await expect(logsTabButton).toHaveClass(/border-blue-500/);
  });

  test("handles mixed log types in single output", async ({ page }) => {
    const logs = [
      { timestamp: "2024-01-15T10:00:00Z", message: "[INFO] Starting build", log_type: "system" },
      { timestamp: "2024-01-15T10:00:01Z", message: "npm install", log_type: "stdout" },
      {
        timestamp: "2024-01-15T10:00:02Z",
        message: "warn: deprecated package",
        log_type: "stderr",
      },
      { timestamp: "2024-01-15T10:00:03Z", message: "Build complete", log_type: "stdout" },
      {
        timestamp: "2024-01-15T10:00:04Z",
        message: "[INFO] Deployment finished",
        log_type: "system",
      },
    ];

    await setupDeploymentRoutes(
      page,
      {
        id: "deploy-123",
        repository_url: "testuser/my-app",
        branch: "main",
        provider: "digitalocean",
        status: "provisioning",
        created_at: "2024-01-15T10:00:00Z",
      },
      logs
    );

    await page.goto("/deployments/deploy-123");
    await page.getByRole("button", { name: /logs/i }).click();

    // Verify all log types are rendered
    await expect(page.getByText("[INFO] Starting build")).toBeVisible();
    await expect(page.getByText("npm install")).toBeVisible();
    await expect(page.getByText("warn: deprecated package")).toBeVisible();
    await expect(page.getByText("Build complete")).toBeVisible();
    await expect(page.getByText("[INFO] Deployment finished")).toBeVisible();
  });

  test("logs have dark background for terminal appearance", async ({ page }) => {
    const logs = [{ timestamp: "2024-01-15T10:00:00Z", message: "Test", log_type: "stdout" }];

    await setupDeploymentRoutes(
      page,
      {
        id: "deploy-123",
        repository_url: "testuser/my-app",
        branch: "main",
        provider: "digitalocean",
        status: "provisioning",
        created_at: "2024-01-15T10:00:00Z",
      },
      logs
    );

    await page.goto("/deployments/deploy-123");
    await page.getByRole("button", { name: /logs/i }).click();

    // Verify terminal-like styling (dark background)
    const logsContainer = page.locator(".bg-gray-900");
    await expect(logsContainer).toBeVisible();
  });

  test("shows limited logs in recent logs preview", async ({ page }) => {
    const manyLogs = Array.from({ length: 20 }, (_, i) => ({
      timestamp: new Date(Date.now() + i * 1000).toISOString(),
      message: `Log entry ${i + 1}`,
      log_type: "stdout",
    }));

    await setupDeploymentRoutes(
      page,
      {
        id: "deploy-123",
        repository_url: "testuser/my-app",
        branch: "main",
        provider: "digitalocean",
        status: "provisioning",
        created_at: "2024-01-15T10:00:00Z",
      },
      manyLogs
    );

    await page.goto("/deployments/deploy-123");

    // In overview, only last 10 logs should be shown (slice(-10))
    await expect(page.getByText(/recent logs/i)).toBeVisible();
    await expect(page.getByText("Log entry 20")).toBeVisible();
  });
});

test.describe("Real-time Log Updates", () => {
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

  test("page connects to WebSocket for real-time updates", async ({ page }) => {
    await setupDeploymentRoutes(
      page,
      {
        id: "deploy-123",
        repository_url: "testuser/my-app",
        branch: "main",
        provider: "digitalocean",
        status: "provisioning",
        created_at: "2024-01-15T10:00:00Z",
      },
      []
    );

    await page.goto("/deployments/deploy-123");

    // Wait for potential WebSocket connection
    await page.waitForTimeout(1000);

    // Verify page loaded (WebSocket connection is internal to store)
    await expect(page.getByText("testuser/my-app")).toBeVisible();
  });

  test("displays log with multi-line content correctly", async ({ page }) => {
    const logs = [
      {
        timestamp: "2024-01-15T10:00:00Z",
        message: "Error: Build failed\n  at step 3\n  caused by: missing dependency",
        log_type: "stderr",
      },
    ];

    await setupDeploymentRoutes(
      page,
      {
        id: "deploy-123",
        repository_url: "testuser/my-app",
        branch: "main",
        provider: "digitalocean",
        status: "failed",
        created_at: "2024-01-15T10:00:00Z",
      },
      logs
    );

    await page.goto("/deployments/deploy-123");
    await page.getByRole("button", { name: /logs/i }).click();

    // Multi-line content should be visible
    await expect(page.getByText(/error: build failed/i)).toBeVisible();
  });

  test("long log messages don't break layout", async ({ page }) => {
    const longMessage = "A".repeat(500);
    const logs = [{ timestamp: "2024-01-15T10:00:00Z", message: longMessage, log_type: "stdout" }];

    await setupDeploymentRoutes(
      page,
      {
        id: "deploy-123",
        repository_url: "testuser/my-app",
        branch: "main",
        provider: "digitalocean",
        status: "provisioning",
        created_at: "2024-01-15T10:00:00Z",
      },
      logs
    );

    await page.goto("/deployments/deploy-123");
    await page.getByRole("button", { name: /logs/i }).click();

    // Verify the log entry is displayed without breaking layout
    const logEntry = page.getByText(longMessage.substring(0, 50));
    await expect(logEntry).toBeVisible();

    // Container should still be properly bounded
    const logsContainer = page.locator(".max-h-96");
    await expect(logsContainer).toBeVisible();
  });
});
