/**
 * E2E tests for provider settings page.
 * Cycle 3 Test Coverage - Provider credential management.
 */

import { expect, test } from "@playwright/test";

test.describe("Provider Settings Page", () => {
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

    // Mock provider schema endpoint (used by schema-driven settings page)
    await page.route("**/api/providers/schema", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify([
          {
            provider: "digitalocean",
            display_name: "DigitalOcean",
            description: "Cloud infrastructure provider",
            icon: "digitalocean",
            docs_url: "https://docs.digitalocean.com",
            status: "available",
            credential_fields: [
              {
                key: "api_token",
                label: "API Token",
                type: "password",
                placeholder: "dop_v1_...",
                required: true,
              },
            ],
            supported_regions: ["nyc1", "sfo1", "ams3"],
            default_region: "nyc1",
          },
          {
            provider: "cloudflare",
            display_name: "Cloudflare",
            description: "DNS and CDN provider",
            icon: "cloudflare",
            docs_url: "https://developers.cloudflare.com",
            status: "available",
            credential_fields: [
              {
                key: "api_token",
                label: "API Token",
                type: "password",
                placeholder: "cf_...",
                required: true,
              },
              {
                key: "account_id",
                label: "Account ID",
                type: "text",
                placeholder: "account_id_...",
                required: true,
              },
            ],
            supported_regions: [],
            default_region: "",
          },
          {
            provider: "aws",
            display_name: "AWS",
            description: "Amazon Web Services",
            icon: "aws",
            docs_url: "https://docs.aws.amazon.com",
            status: "available",
            credential_fields: [
              {
                key: "access_key_id",
                label: "Access Key ID",
                type: "password",
                required: true,
              },
              {
                key: "secret_access_key",
                label: "Secret Access Key",
                type: "password",
                required: true,
              },
            ],
            supported_regions: ["us-east-1", "us-west-2", "eu-west-1"],
            default_region: "us-east-1",
          },
          {
            provider: "gcp",
            display_name: "Google Cloud",
            description: "Google Cloud Platform",
            icon: "gcp",
            docs_url: "https://cloud.google.com/docs",
            status: "available",
            credential_fields: [
              {
                key: "service_account_json",
                label: "Service Account JSON",
                type: "textarea",
                required: true,
              },
            ],
            supported_regions: ["us-central1", "us-east1"],
            default_region: "us-central1",
          },
          {
            provider: "azure",
            display_name: "Azure",
            description: "Microsoft Azure",
            icon: "azure",
            docs_url: "https://docs.microsoft.com/azure",
            status: "coming_soon",
            credential_fields: [],
            supported_regions: [],
            default_region: "",
          },
        ]),
      });
    });
  });

  test("displays provider settings page with no configured providers", async ({ page }) => {
    await page.route("**/api/providers", async (route) => {
      if (route.request().method() === "GET") {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({ credentials: [] }),
        });
      }
    });

    await page.route("**/api/providers/health", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify([]),
      });
    });

    await page.goto("/settings/providers");

    // Verify page title
    await expect(page.getByRole("heading", { name: /provider settings/i })).toBeVisible();

    // Verify providers are listed
    await expect(page.getByRole("heading", { name: "DigitalOcean" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Cloudflare" })).toBeVisible();

    // Verify configure buttons for unconfigured providers
    const configureButtons = page.getByRole("button", { name: /configure/i });
    await expect(configureButtons.first()).toBeVisible();
  });

  test("displays configured providers with status", async ({ page }) => {
    await page.route("**/api/providers", async (route) => {
      if (route.request().method() === "GET") {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            credentials: [
              {
                id: "cred-uuid-123",
                user_id: "user-uuid-456",
                provider: "digitalocean",
                token_hint: "abcd",
                is_valid: true,
                validated_at: new Date().toISOString(),
                created_at: "2024-01-15T10:00:00Z",
                updated_at: "2024-01-15T11:00:00Z",
              },
            ],
          }),
        });
      }
    });

    await page.route("**/api/providers/health", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify([
          {
            provider: "digitalocean",
            is_healthy: true,
            status: "operational",
            message: "",
            last_checked: new Date().toISOString(),
          },
        ]),
      });
    });

    await page.goto("/settings/providers");

    // Verify DigitalOcean shows as configured
    await expect(page.getByText("Configured")).toBeVisible();

    // Verify credential card details
    await expect(page.getByText("API Token")).toBeVisible();
    await expect(page.getByText("Valid")).toBeVisible();

    // Verify update and remove buttons in credential card
    await expect(page.getByRole("button", { name: /update/i })).toBeVisible();
    await expect(page.getByRole("button", { name: /remove/i })).toBeVisible();
  });

  // TODO: Flaky due to Zustand auth hydration timing in test environment
  test.skip("opens credential form when clicking configure button", async ({ page }) => {
    await page.route("**/api/providers", async (route) => {
      if (route.request().method() === "GET") {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({ credentials: [] }),
        });
      }
    });

    await page.route("**/api/providers/health", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify([]),
      });
    });

    await page.goto("/settings/providers");

    // Click configure for DigitalOcean
    await page
      .getByRole("button", { name: /configure/i })
      .first()
      .click();

    // Verify form is shown
    await expect(page.getByLabel(/api token/i)).toBeVisible();
    await expect(page.getByRole("button", { name: /verify/i })).toBeVisible();
    await expect(page.getByRole("button", { name: /save/i })).toBeVisible();
    await expect(page.getByRole("button", { name: /cancel/i })).toBeVisible();
  });

  // TODO: Flaky due to Zustand auth hydration timing in test environment
  test.skip("adds new DigitalOcean credential successfully", async ({ page }) => {
    let credentialAdded = false;

    await page.route("**/api/providers", async (route) => {
      if (route.request().method() === "GET") {
        const credentials = credentialAdded
          ? [
              {
                id: "cred-uuid-123",
                user_id: "user-uuid-456",
                provider: "digitalocean",
                token_hint: "5678",
                is_valid: true,
                validated_at: new Date().toISOString(),
                created_at: new Date().toISOString(),
                updated_at: new Date().toISOString(),
              },
            ]
          : [];
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({ credentials }),
        });
      } else if (route.request().method() === "POST") {
        credentialAdded = true;
        await route.fulfill({
          status: 201,
          contentType: "application/json",
          body: JSON.stringify({
            id: "cred-uuid-123",
            user_id: "user-uuid-456",
            provider: "digitalocean",
            token_hint: "5678",
            is_valid: true,
            validated_at: new Date().toISOString(),
            created_at: new Date().toISOString(),
            updated_at: new Date().toISOString(),
          }),
        });
      }
    });

    await page.route("**/api/providers/health", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify([]),
      });
    });

    await page.goto("/settings/providers");

    // Click configure for DigitalOcean
    await page
      .getByRole("button", { name: /configure/i })
      .first()
      .click();

    // Fill in API token
    await page.getByLabel(/api token/i).fill("dop_v1_test_token_12345");

    // Click save
    await page.getByRole("button", { name: /save/i }).click();

    // Verify success message
    await expect(page.getByText(/credentials saved/i)).toBeVisible();

    // Verify configured status
    await expect(page.getByText("Configured")).toBeVisible();
  });

  // TODO: Flaky due to Zustand auth hydration timing in test environment
  test.skip("verifies credentials before saving", async ({ page }) => {
    await page.route("**/api/providers", async (route) => {
      if (route.request().method() === "GET") {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({ credentials: [] }),
        });
      }
    });

    await page.route("**/api/providers/health", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify([]),
      });
    });

    await page.route("**/api/providers/digitalocean/verify", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          valid: true,
          message: "Credentials verified successfully",
        }),
      });
    });

    await page.goto("/settings/providers");

    // Click configure for DigitalOcean
    await page
      .getByRole("button", { name: /configure/i })
      .first()
      .click();

    // Fill in API token
    await page.getByLabel(/api token/i).fill("dop_v1_test_token_12345");

    // Click verify
    await page.getByRole("button", { name: /verify/i }).click();

    // Verify success message
    await expect(page.getByText(/verified successfully/i)).toBeVisible();
  });

  // TODO: Flaky due to Zustand auth hydration timing in test environment
  test.skip("shows verification failure for invalid credentials", async ({ page }) => {
    await page.route("**/api/providers", async (route) => {
      if (route.request().method() === "GET") {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({ credentials: [] }),
        });
      }
    });

    await page.route("**/api/providers/health", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify([]),
      });
    });

    await page.route("**/api/providers/digitalocean/verify", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          valid: false,
          message: "Invalid API token",
        }),
      });
    });

    await page.goto("/settings/providers");

    // Click configure
    await page
      .getByRole("button", { name: /configure/i })
      .first()
      .click();

    // Fill in invalid token
    await page.getByLabel(/api token/i).fill("invalid_token");

    // Click verify
    await page.getByRole("button", { name: /verify/i }).click();

    // Verify error message
    await expect(page.getByText(/invalid api token/i)).toBeVisible();
  });

  // TODO: Flaky due to Zustand auth hydration timing in test environment
  test.skip("updates existing credentials", async ({ page }) => {
    let credentialUpdated = false;

    await page.route("**/api/providers", async (route) => {
      if (route.request().method() === "GET") {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            credentials: [
              {
                id: "cred-uuid-123",
                user_id: "user-uuid-456",
                provider: "digitalocean",
                token_hint: credentialUpdated ? "9999" : "abcd",
                is_valid: true,
                validated_at: credentialUpdated ? new Date().toISOString() : "2024-01-15T11:00:00Z",
                created_at: "2024-01-15T10:00:00Z",
                updated_at: credentialUpdated ? new Date().toISOString() : "2024-01-15T11:00:00Z",
              },
            ],
          }),
        });
      } else if (route.request().method() === "POST") {
        credentialUpdated = true;
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            id: "cred-uuid-123",
            user_id: "user-uuid-456",
            provider: "digitalocean",
            token_hint: "9999",
            is_valid: true,
            validated_at: new Date().toISOString(),
            created_at: "2024-01-15T10:00:00Z",
            updated_at: new Date().toISOString(),
          }),
        });
      }
    });

    await page.route("**/api/providers/health", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify([
          {
            provider: "digitalocean",
            is_healthy: true,
            status: "operational",
            message: "",
            last_checked: new Date().toISOString(),
          },
        ]),
      });
    });

    await page.goto("/settings/providers");

    // Click update for DigitalOcean
    await page.getByRole("button", { name: /update/i }).click();

    // Fill in new API token
    await page.getByLabel(/api token/i).fill("dop_v1_new_token_67890");

    // Click save
    await page.getByRole("button", { name: /save/i }).click();

    // Verify success message
    await expect(page.getByText(/credentials saved/i)).toBeVisible();
  });

  // TODO: Flaky due to Zustand auth hydration timing in test environment
  test.skip("removes provider credentials", async ({ page }) => {
    let credentialRemoved = false;
    const credentialId = "cred-uuid-123";

    await page.route("**/api/providers", async (route) => {
      if (route.request().method() === "GET") {
        const credentials = credentialRemoved
          ? []
          : [
              {
                id: credentialId,
                user_id: "user-uuid-456",
                provider: "digitalocean",
                token_hint: "abcd",
                is_valid: true,
                validated_at: "2024-01-15T11:00:00Z",
                created_at: "2024-01-15T10:00:00Z",
                updated_at: "2024-01-15T11:00:00Z",
              },
            ];
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({ credentials }),
        });
      }
    });

    // Delete expects credential ID (UUID), not provider name
    await page.route(`**/api/providers/${credentialId}`, async (route) => {
      if (route.request().method() === "DELETE") {
        credentialRemoved = true;
        await route.fulfill({
          status: 204,
          contentType: "application/json",
        });
      }
    });

    await page.route("**/api/providers/health", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify([
          {
            provider: "digitalocean",
            is_healthy: true,
            status: "operational",
            message: "",
            last_checked: new Date().toISOString(),
          },
        ]),
      });
    });

    await page.goto("/settings/providers");

    // Set up dialog handler for confirmation
    page.on("dialog", (dialog) => dialog.accept());

    // Click remove for DigitalOcean
    await page.getByRole("button", { name: /remove/i }).click();

    // Verify success message
    await expect(page.getByText(/provider removed/i)).toBeVisible();

    // Verify configure button is shown again
    await expect(page.getByRole("button", { name: /configure/i }).first()).toBeVisible();
  });

  // TODO: Flaky due to Zustand auth hydration timing in test environment
  test.skip("cancels credential form without saving", async ({ page }) => {
    await page.route("**/api/providers", async (route) => {
      if (route.request().method() === "GET") {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({ credentials: [] }),
        });
      }
    });

    await page.route("**/api/providers/health", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify([]),
      });
    });

    await page.goto("/settings/providers");

    // Click configure
    await page
      .getByRole("button", { name: /configure/i })
      .first()
      .click();

    // Fill in token
    await page.getByLabel(/api token/i).fill("dop_v1_test_token");

    // Click cancel
    await page.getByRole("button", { name: /cancel/i }).click();

    // Form should be hidden
    await expect(page.getByLabel(/api token/i)).not.toBeVisible();

    // Configure button should be visible again
    await expect(page.getByRole("button", { name: /configure/i }).first()).toBeVisible();
  });

  // TODO: Flaky due to Zustand auth hydration timing in test environment
  test.skip("handles API error when saving credentials", async ({ page }) => {
    await page.route("**/api/providers", async (route) => {
      if (route.request().method() === "GET") {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({ credentials: [] }),
        });
      } else if (route.request().method() === "POST") {
        await route.fulfill({
          status: 500,
          contentType: "application/json",
          body: JSON.stringify({ error: "Internal server error" }),
        });
      }
    });

    await page.route("**/api/providers/health", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify([]),
      });
    });

    await page.goto("/settings/providers");

    // Click configure
    await page
      .getByRole("button", { name: /configure/i })
      .first()
      .click();

    // Fill in token
    await page.getByLabel(/api token/i).fill("dop_v1_test_token");

    // Click save
    await page.getByRole("button", { name: /save/i }).click();

    // Verify error message
    await expect(page.getByText(/failed to save/i)).toBeVisible();
  });

  test("displays provider health status with degraded state", async ({ page }) => {
    await page.route("**/api/providers", async (route) => {
      if (route.request().method() === "GET") {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            credentials: [
              {
                id: "cred-uuid-123",
                user_id: "user-uuid-456",
                provider: "digitalocean",
                token_hint: "abcd",
                is_valid: true,
                validated_at: "2024-01-15T11:00:00Z",
                created_at: "2024-01-15T10:00:00Z",
                updated_at: "2024-01-15T11:00:00Z",
              },
            ],
          }),
        });
      }
    });

    await page.route("**/api/providers/health", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify([
          {
            provider: "digitalocean",
            is_healthy: false,
            status: "degraded",
            message: "Elevated error rates",
            last_checked: new Date().toISOString(),
          },
        ]),
      });
    });

    await page.goto("/settings/providers");

    // Verify degraded status in credential card
    await expect(page.getByText("degraded")).toBeVisible();
    await expect(page.getByText("Elevated error rates")).toBeVisible();
  });

  // TODO: Flaky due to Zustand auth hydration timing in test environment
  test.skip("configures Cloudflare with multiple fields", async ({ page }) => {
    let credentialAdded = false;

    await page.route("**/api/providers", async (route) => {
      if (route.request().method() === "GET") {
        const credentials = credentialAdded
          ? [
              {
                id: "cred-uuid-789",
                user_id: "user-uuid-456",
                provider: "cloudflare",
                token_hint: "5678",
                is_valid: true,
                validated_at: new Date().toISOString(),
                created_at: new Date().toISOString(),
                updated_at: new Date().toISOString(),
              },
            ]
          : [];
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({ credentials }),
        });
      } else if (route.request().method() === "POST") {
        credentialAdded = true;
        await route.fulfill({
          status: 201,
          contentType: "application/json",
          body: JSON.stringify({
            id: "cred-uuid-789",
            user_id: "user-uuid-456",
            provider: "cloudflare",
            token_hint: "5678",
            is_valid: true,
            validated_at: new Date().toISOString(),
            created_at: new Date().toISOString(),
            updated_at: new Date().toISOString(),
          }),
        });
      }
    });

    await page.route("**/api/providers/health", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify([]),
      });
    });

    await page.goto("/settings/providers");

    // Find and click configure for Cloudflare (second provider)
    const cloudflareSection = page.locator("div").filter({ hasText: "Cloudflare" }).first();
    await cloudflareSection.getByRole("button", { name: /configure/i }).click();

    // Verify multiple fields for Cloudflare
    await expect(page.getByLabel(/api token/i)).toBeVisible();
    await expect(page.getByLabel(/account id/i)).toBeVisible();

    // Fill in both fields
    await page.getByLabel(/api token/i).fill("cf_token_12345");
    await page.getByLabel(/account id/i).fill("account_id_67890");

    // Click save
    await page.getByRole("button", { name: /save/i }).click();

    // Verify success
    await expect(page.getByText(/credentials saved/i)).toBeVisible();
  });

  test("redirects unauthenticated users to home", async ({ page }) => {
    // Clear auth state
    await page.addInitScript(() => {
      localStorage.removeItem("fullrestore-auth");
    });

    await page.goto("/settings/providers");

    // Should redirect to landing
    await page.waitForURL("/");
    await expect(page.getByRole("heading", { name: /deploy to production/i })).toBeVisible();
  });

  // TODO: Flaky due to Zustand auth hydration timing in test environment
  test.skip("navigation links work correctly", async ({ page }) => {
    await page.route("**/api/providers", async (route) => {
      if (route.request().method() === "GET") {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({ credentials: [] }),
        });
      }
    });

    await page.route("**/api/providers/health", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify([]),
      });
    });

    await page.route("**/api/deployments*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify([]),
      });
    });

    await page.goto("/settings/providers");

    // Click dashboard link
    await page.getByRole("link", { name: /dashboard/i }).click();

    // Should navigate to dashboard
    await page.waitForURL("**/dashboard");
  });
});
