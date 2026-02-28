/**
 * E2E tests for Neo-style message components.
 * Verifies that rich components (plan_summary, file_changes, resource_preview,
 * pr_created, thought_trail) render correctly in chat messages.
 */

import { expect, test } from "@playwright/test";

const SESSION_ID = "session-components-1";

/** Sample message with all Neo-style component types. */
const messageWithComponents = {
  id: "msg-components-1",
  session_id: SESSION_ID,
  role: "assistant",
  content: "Here is your infrastructure plan.",
  components: [
    {
      type: "plan_summary",
      provider: "digitalocean",
      resource_count: 3,
      estimated_cost: { monthly: 12.0, hourly: 0.0164 },
      warnings: ["No backups configured", "Single region deployment"],
    },
    {
      type: "file_changes",
      files: [
        {
          path: "main.tf",
          content:
            'resource "digitalocean_droplet" "app" {\n  name   = "app"\n  region = "blr1"\n  size   = "s-1vcpu-1gb"\n}',
          language: "hcl",
          change_type: "added",
        },
        {
          path: "variables.tf",
          content: 'variable "do_token" {\n  type = string\n}',
          language: "hcl",
          change_type: "added",
        },
      ],
      total_lines: 8,
    },
    {
      type: "resource_preview",
      resources: [
        {
          type: "digitalocean_droplet",
          name: "app",
          provider: "digitalocean",
          estimated_cost: 6.0,
        },
        {
          type: "digitalocean_firewall",
          name: "app",
          provider: "digitalocean",
          estimated_cost: 0.0,
        },
        { type: "digitalocean_domain", name: "app", provider: "digitalocean", estimated_cost: 0.0 },
      ],
      total_cost: 6.0,
    },
    {
      type: "thought_trail",
      reasoning:
        "Selected blr1 region for proximity to users in India. Using s-1vcpu-1gb for starter tier.",
      steps: ["Analyzed repository structure", "Selected optimal provider config"],
    },
  ],
  context: null,
  created_at: new Date().toISOString(),
};

const prCreatedMessage = {
  id: "msg-pr-1",
  session_id: SESSION_ID,
  role: "assistant",
  content: "Pull request created!",
  components: [
    {
      type: "pr_created",
      pr_url: "https://github.com/testuser/app/pull/42",
      pr_number: 42,
      repository: "testuser/app",
      branch: "fullrestore-deployment",
      status: "pending_review",
      title: "Deploy app infrastructure",
      description: "Review the Terraform changes and merge to apply.",
    },
  ],
  context: null,
  created_at: new Date().toISOString(),
};

function setupRoutes(page: import("@playwright/test").Page, messages: unknown[]) {
  return Promise.all([
    page.route("**/api/chat/sessions*", async (route) => {
      const url = route.request().url();
      if (url.includes(SESSION_ID) && !url.includes("messages")) {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            id: SESSION_ID,
            user_id: "user-123",
            repository_id: "repo-1",
            title: "Deploy to DigitalOcean",
            created_at: new Date().toISOString(),
            updated_at: new Date().toISOString(),
          }),
        });
      } else if (url.includes("messages")) {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify(messages),
        });
      } else {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            sessions: [
              {
                id: SESSION_ID,
                user_id: "user-123",
                repository_id: "repo-1",
                title: "Deploy to DigitalOcean",
                created_at: new Date().toISOString(),
                updated_at: new Date().toISOString(),
              },
            ],
            total: 1,
            page: 1,
            per_page: 20,
          }),
        });
      }
    }),
    page.route("**/api/repositories*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          repositories: [
            { id: 12345, uuid: "repo-1", full_name: "testuser/app", default_branch: "main" },
          ],
          has_more: false,
          total: 1,
        }),
      });
    }),
  ]);
}

test.describe("Neo-style Message Components", () => {
  test.beforeEach(async ({ page }) => {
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

  test("renders plan summary card with provider, resources, and cost", async ({ page }) => {
    await setupRoutes(page, [messageWithComponents]);
    await page.goto("/chat");
    await page.getByText("Deploy to DigitalOcean").click();

    // Plan Summary Card
    await expect(page.getByText("Infrastructure Plan")).toBeVisible({ timeout: 5000 });
    await expect(page.getByText("digitalocean")).toBeVisible();
    await expect(page.getByText("3")).toBeVisible(); // resource_count
    await expect(page.getByText("$12.00/mo")).toBeVisible();
  });

  test("renders plan summary warnings when present", async ({ page }) => {
    await setupRoutes(page, [messageWithComponents]);
    await page.goto("/chat");
    await page.getByText("Deploy to DigitalOcean").click();

    await expect(page.getByText("Warnings")).toBeVisible({ timeout: 5000 });
    await expect(page.getByText("No backups configured")).toBeVisible();
    await expect(page.getByText("Single region deployment")).toBeVisible();
  });

  test("renders file changes card with file list", async ({ page }) => {
    await setupRoutes(page, [messageWithComponents]);
    await page.goto("/chat");
    await page.getByText("Deploy to DigitalOcean").click();

    await expect(page.getByText("Terraform Files")).toBeVisible({ timeout: 5000 });
    await expect(page.getByText("(2 files)")).toBeVisible();
    await expect(page.getByText("main.tf")).toBeVisible();
    await expect(page.getByText("variables.tf")).toBeVisible();
  });

  test("file changes card expands to show code on click", async ({ page }) => {
    await setupRoutes(page, [messageWithComponents]);
    await page.goto("/chat");
    await page.getByText("Deploy to DigitalOcean").click();

    await expect(page.getByText("main.tf")).toBeVisible({ timeout: 5000 });

    // Code should be hidden initially
    await expect(page.getByText("digitalocean_droplet")).not.toBeVisible();

    // Click to expand
    await page.getByText("main.tf").click();

    // Code should now be visible
    await expect(page.getByText("digitalocean_droplet")).toBeVisible();
  });

  test("renders resource preview card with resource list", async ({ page }) => {
    await setupRoutes(page, [messageWithComponents]);
    await page.goto("/chat");
    await page.getByText("Deploy to DigitalOcean").click();

    await expect(page.getByText("Resources to Create")).toBeVisible({ timeout: 5000 });
    await expect(page.getByText("digitalocean_droplet.app")).toBeVisible();
    await expect(page.getByText("digitalocean_firewall.app")).toBeVisible();
    await expect(page.getByText("$6.00/month")).toBeVisible();
  });

  test("renders thought trail as collapsed by default", async ({ page }) => {
    await setupRoutes(page, [messageWithComponents]);
    await page.goto("/chat");
    await page.getByText("Deploy to DigitalOcean").click();

    await expect(page.getByText("AI Reasoning")).toBeVisible({ timeout: 5000 });

    // Reasoning text should be hidden initially
    await expect(page.getByText(/Selected blr1 region/)).not.toBeVisible();
  });

  test("thought trail expands on click to show reasoning", async ({ page }) => {
    await setupRoutes(page, [messageWithComponents]);
    await page.goto("/chat");
    await page.getByText("Deploy to DigitalOcean").click();

    await expect(page.getByText("AI Reasoning")).toBeVisible({ timeout: 5000 });
    await page.getByText("AI Reasoning").click();

    await expect(page.getByText(/Selected blr1 region/)).toBeVisible();
  });

  test("renders PR created card with link", async ({ page }) => {
    await setupRoutes(page, [prCreatedMessage]);
    await page.goto("/chat");
    await page.getByText("Deploy to DigitalOcean").click();

    await expect(page.getByText("Pull Request Created")).toBeVisible({ timeout: 5000 });
    await expect(page.getByText("Deploy app infrastructure")).toBeVisible();
    await expect(page.getByText("testuser/app")).toBeVisible();
    await expect(page.getByText("fullrestore-deployment")).toBeVisible();

    // PR link
    const prLink = page.getByRole("link", { name: /View PR #42/ });
    await expect(prLink).toBeVisible();
    await expect(prLink).toHaveAttribute("href", "https://github.com/testuser/app/pull/42");
    await expect(prLink).toHaveAttribute("target", "_blank");
  });

  test("renders message content alongside components", async ({ page }) => {
    await setupRoutes(page, [messageWithComponents]);
    await page.goto("/chat");
    await page.getByText("Deploy to DigitalOcean").click();

    // Both text content and components should be visible
    await expect(page.getByText("Here is your infrastructure plan.")).toBeVisible({
      timeout: 5000,
    });
    await expect(page.getByText("Infrastructure Plan")).toBeVisible();
  });

  test("renders messages without components normally", async ({ page }) => {
    const plainMessage = {
      id: "msg-plain",
      session_id: SESSION_ID,
      role: "assistant",
      content: "This is a regular message without components.",
      context: null,
      created_at: new Date().toISOString(),
    };

    await setupRoutes(page, [plainMessage]);
    await page.goto("/chat");
    await page.getByText("Deploy to DigitalOcean").click();

    await expect(page.getByText("This is a regular message without components.")).toBeVisible({
      timeout: 5000,
    });

    // No component cards should be visible
    await expect(page.getByText("Infrastructure Plan")).not.toBeVisible();
    await expect(page.getByText("Terraform Files")).not.toBeVisible();
  });
});
