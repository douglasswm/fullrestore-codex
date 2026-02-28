/**
 * E2E tests for onboarding wizard flow.
 * Tests the multi-step setup process for new users.
 */

import { expect, test } from "@playwright/test";

test.describe("Onboarding Wizard", () => {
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
            accessToken: "valid-access-token",
            refreshToken: "valid-refresh-token",
            isAuthenticated: true,
          },
        })
      );
    });

    // Mock onboarding status API - new user who hasn't completed onboarding
    await page.route("**/api/users/me/onboarding-status", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          onboarding_completed: false,
          has_github_app_installed: true,
          has_provider_credentials: false,
          has_state_storage: false,
          has_repository: false,
          has_deployment: false,
          next_step: "provider",
        }),
      });
    });
  });

  test("displays welcome step with username", async ({ page }) => {
    await page.goto("/onboarding");

    // Check welcome message includes username
    await expect(
      page.getByRole("heading", { name: /welcome to fullrestore, testuser/i })
    ).toBeVisible();

    // Check progress indicator shows all steps - use exact match
    await expect(page.getByText("Welcome", { exact: true })).toBeVisible();
    await expect(page.getByText("Provider", { exact: true })).toBeVisible();
    await expect(page.getByText("State Storage", { exact: true })).toBeVisible();
    await expect(page.getByText("Ready", { exact: true })).toBeVisible();

    // Get Started button should be visible
    const getStartedButton = page.getByRole("button", { name: /get started/i });
    await expect(getStartedButton).toBeVisible();
  });

  test("navigates from welcome to provider step", async ({ page }) => {
    await page.goto("/onboarding");

    // Click Get Started
    await page.getByRole("button", { name: /get started/i }).click();

    // Should show provider step heading
    await expect(page.getByRole("heading", { name: /connect your cloud provider/i })).toBeVisible();

    // Should show token input (password type)
    await expect(page.locator('input[type="password"]')).toBeVisible();
  });

  test("validates provider token before allowing continue", async ({ page }) => {
    await page.goto("/onboarding");
    await page.getByRole("button", { name: /get started/i }).click();

    // Save & Continue should be disabled without valid token
    const saveButton = page.getByRole("button", { name: /save & continue/i });
    await expect(saveButton).toBeDisabled();

    // Enter a token
    await page.locator('input[type="password"]').fill("dop_v1_test_token_12345");

    // Mock verify endpoint - invalid token
    await page.route("**/api/providers/digitalocean/verify", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          is_valid: false,
          error_message: "Invalid token",
        }),
      });
    });

    // Click verify
    await page.getByRole("button", { name: /verify/i }).click();

    // Should show error
    await expect(page.getByText(/token verification failed/i)).toBeVisible();

    // Save button still disabled
    await expect(saveButton).toBeDisabled();
  });

  test("back button navigates to previous step", async ({ page }) => {
    await page.goto("/onboarding");

    // Go to provider step
    await page.getByRole("button", { name: /get started/i }).click();
    await expect(page.getByRole("heading", { name: /connect your cloud provider/i })).toBeVisible();

    // Click back
    await page.getByRole("button", { name: /back/i }).click();

    // Should return to welcome
    await expect(page.getByRole("heading", { name: /welcome to fullrestore/i })).toBeVisible();
  });

  test("redirects completed users to dashboard", async ({ page }) => {
    // Mock completed onboarding status
    await page.route("**/api/users/me/onboarding-status", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          onboarding_completed: true,
          onboarding_completed_at: "2026-01-25T12:00:00Z",
          has_provider_credentials: true,
          has_state_storage: true,
        }),
      });
    });

    // Mock dashboard API
    await page.route("**/api/deployments*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify([]),
      });
    });

    await page.goto("/onboarding");

    // Should redirect to dashboard
    await page.waitForURL("**/dashboard", { timeout: 10000 });
  });

  test("redirects unauthenticated users to landing", async ({ page }) => {
    // Clear auth state
    await page.addInitScript(() => {
      localStorage.removeItem("fullrestore-auth");
    });

    await page.goto("/onboarding");

    // Should redirect to landing page
    await page.waitForURL("/", { timeout: 10000 });
  });
});

test.describe("Auth Callback Onboarding Redirect", () => {
  test("requires GitHub App installation before proceeding", async ({ page }) => {
    // Mock OAuth callback returning requires_installation
    await page.route("**/api/auth/github/callback*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          tokens: {
            access_token: "jwt-access-token",
            refresh_token: "jwt-refresh-token",
          },
          user: {
            id: "user-123",
            github_username: "testuser",
            avatar_url: "https://avatars.githubusercontent.com/u/12345678",
          },
          requires_installation: true,
          github_app_installation_url: "https://github.com/apps/fullrestore/installations/new",
        }),
      });
    });

    await page.goto("/auth/callback?code=valid-oauth-code&state=test-state");

    // Should show GitHub App installation prompt
    await expect(
      page.getByRole("heading", { name: /install fullrestore github app/i })
    ).toBeVisible();

    // No skip button should be available (checking it doesn't exist)
    const skipButtons = page.getByRole("button", { name: /skip/i });
    await expect(skipButtons).toHaveCount(0);
  });
});
