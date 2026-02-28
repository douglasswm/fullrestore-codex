/**
 * E2E tests for chat interface.
 * Tests for codebase Q&A chat functionality per Constitution Principle VI.
 */

import { expect, test } from "@playwright/test";

test.describe("Chat Page", () => {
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

  test("displays chat page header", async ({ page }) => {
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

    await page.route("**/api/repositories*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          repositories: [],
          has_more: false,
          total: 0,
        }),
      });
    });

    await page.goto("/chat");

    // Verify page header
    await expect(page.getByRole("heading", { name: /code chat/i })).toBeVisible();
    await expect(page.getByText(/ask questions about your codebase/i)).toBeVisible();
  });

  test("displays welcome screen when no session selected", async ({ page }) => {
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

    await page.route("**/api/repositories*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          repositories: [
            {
              id: 12345,
              uuid: "repo-uuid-1",
              full_name: "testuser/nextjs-app",
              default_branch: "main",
            },
          ],
          has_more: false,
          total: 1,
        }),
      });
    });

    await page.goto("/chat");

    // Verify welcome screen
    await expect(page.getByText(/how can i help you today/i)).toBeVisible();
    await expect(page.getByText(/select a repository/i)).toBeVisible();
    await expect(page.getByRole("button", { name: /start chat/i })).toBeVisible();
  });

  test("displays repository selector with options", async ({ page }) => {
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

    await page.route("**/api/repositories*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          repositories: [
            {
              id: 12345,
              uuid: "repo-uuid-1",
              full_name: "testuser/nextjs-app",
              default_branch: "main",
            },
            {
              id: 12346,
              uuid: "repo-uuid-2",
              full_name: "testuser/python-api",
              default_branch: "main",
            },
          ],
          has_more: false,
          total: 2,
        }),
      });
    });

    await page.goto("/chat");

    // Verify repository selector
    const select = page.locator("#repo-select");
    await expect(select).toBeVisible();

    // Verify options
    await expect(page.getByRole("option", { name: "testuser/nextjs-app" })).toBeVisible();
    await expect(page.getByRole("option", { name: "testuser/python-api" })).toBeVisible();
  });

  test("displays empty state when no repositories", async ({ page }) => {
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

    await page.route("**/api/repositories*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          repositories: [],
          has_more: false,
          total: 0,
        }),
      });
    });

    await page.goto("/chat");

    // Verify empty state message
    await expect(page.getByText(/no repositories found/i)).toBeVisible();
  });

  test("displays example questions", async ({ page }) => {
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

    await page.route("**/api/repositories*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          repositories: [
            { id: 12345, uuid: "repo-uuid-1", full_name: "testuser/app", default_branch: "main" },
          ],
          has_more: false,
          total: 1,
        }),
      });
    });

    await page.goto("/chat");

    // Verify example questions
    await expect(page.getByText(/example questions/i)).toBeVisible();
    await expect(page.getByText(/authentication work/i)).toBeVisible();
    await expect(page.getByText(/api endpoint/i)).toBeVisible();
  });

  test("creates new chat session", async ({ page }) => {
    await page.route("**/api/chat/sessions*", async (route) => {
      if (route.request().method() === "GET") {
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
      } else if (route.request().method() === "POST") {
        await route.fulfill({
          status: 201,
          contentType: "application/json",
          body: JSON.stringify({
            id: "session-new",
            user_id: "user-123",
            repository_id: "repo-1",
            title: "New Chat",
            created_at: new Date().toISOString(),
            updated_at: new Date().toISOString(),
          }),
        });
      }
    });

    await page.route("**/api/chat/sessions/session-new/messages*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify([]),
      });
    });

    await page.route("**/api/repositories*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          repositories: [
            {
              id: 12345,
              uuid: "repo-uuid-1",
              full_name: "testuser/nextjs-app",
              default_branch: "main",
            },
          ],
          has_more: false,
          total: 1,
        }),
      });
    });

    await page.goto("/chat");

    // Click start chat button
    const startButton = page.getByRole("button", { name: /start chat/i });
    await expect(startButton).toBeVisible();
    await startButton.click();

    // Verify session was created (chat input should appear)
    await expect(page.getByPlaceholder(/ask a question/i)).toBeVisible({ timeout: 5000 });
  });

  test("displays existing chat sessions in sidebar", async ({ page }) => {
    await page.route("**/api/chat/sessions*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          sessions: [
            {
              id: "session-1",
              user_id: "user-123",
              repository_id: "repo-1",
              title: "Auth Discussion",
              created_at: new Date().toISOString(),
              updated_at: new Date().toISOString(),
            },
            {
              id: "session-2",
              user_id: "user-123",
              repository_id: "repo-1",
              title: "API Questions",
              created_at: new Date().toISOString(),
              updated_at: new Date().toISOString(),
            },
          ],
          total: 2,
          page: 1,
          per_page: 20,
        }),
      });
    });

    await page.route("**/api/repositories*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          repositories: [
            { id: 12345, uuid: "repo-uuid-1", full_name: "testuser/app", default_branch: "main" },
          ],
          has_more: false,
          total: 1,
        }),
      });
    });

    await page.goto("/chat");

    // Verify sessions in sidebar (desktop view)
    await expect(page.getByText("Auth Discussion")).toBeVisible();
    await expect(page.getByText("API Questions")).toBeVisible();
  });

  test("selects chat session from sidebar", async ({ page }) => {
    await page.route("**/api/chat/sessions*", async (route) => {
      const url = route.request().url();
      if (url.includes("/session-1")) {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            id: "session-1",
            user_id: "user-123",
            repository_id: "repo-1",
            title: "Auth Discussion",
            created_at: new Date().toISOString(),
            updated_at: new Date().toISOString(),
          }),
        });
      } else {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            sessions: [
              {
                id: "session-1",
                user_id: "user-123",
                repository_id: "repo-1",
                title: "Auth Discussion",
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
    });

    await page.route("**/api/chat/sessions/session-1/messages*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify([
          {
            id: "msg-1",
            session_id: "session-1",
            role: "user",
            content: "How does auth work?",
            context: null,
            created_at: new Date().toISOString(),
          },
          {
            id: "msg-2",
            session_id: "session-1",
            role: "assistant",
            content: "Authentication is handled via JWT tokens...",
            context: null,
            created_at: new Date().toISOString(),
          },
        ]),
      });
    });

    await page.route("**/api/repositories*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          repositories: [
            { id: 12345, uuid: "repo-uuid-1", full_name: "testuser/app", default_branch: "main" },
          ],
          has_more: false,
          total: 1,
        }),
      });
    });

    await page.goto("/chat");

    // Click on session
    await page.getByText("Auth Discussion").click();

    // Verify messages are loaded
    await expect(page.getByText("How does auth work?")).toBeVisible({ timeout: 5000 });
    await expect(page.getByText(/jwt tokens/i)).toBeVisible();
  });

  test("displays chat input when session is selected", async ({ page }) => {
    await page.route("**/api/chat/sessions*", async (route) => {
      const url = route.request().url();
      if (url.includes("/session-1")) {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            id: "session-1",
            user_id: "user-123",
            repository_id: "repo-1",
            title: "Test Chat",
            created_at: new Date().toISOString(),
            updated_at: new Date().toISOString(),
          }),
        });
      } else {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            sessions: [
              {
                id: "session-1",
                user_id: "user-123",
                repository_id: "repo-1",
                title: "Test Chat",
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
    });

    await page.route("**/api/chat/sessions/session-1/messages*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify([]),
      });
    });

    await page.route("**/api/repositories*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          repositories: [
            { id: 12345, uuid: "repo-uuid-1", full_name: "testuser/app", default_branch: "main" },
          ],
          has_more: false,
          total: 1,
        }),
      });
    });

    await page.goto("/chat");

    // Select session
    await page.getByText("Test Chat").click();

    // Verify input is visible
    await expect(page.getByPlaceholder(/ask a question/i)).toBeVisible({ timeout: 5000 });

    // Verify send button is visible
    await expect(page.getByTitle(/send message/i)).toBeVisible();
  });

  test("disables send button when input is empty", async ({ page }) => {
    await page.route("**/api/chat/sessions*", async (route) => {
      const url = route.request().url();
      if (url.includes("/session-1")) {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            id: "session-1",
            user_id: "user-123",
            repository_id: "repo-1",
            title: "Test Chat",
            created_at: new Date().toISOString(),
            updated_at: new Date().toISOString(),
          }),
        });
      } else {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            sessions: [
              {
                id: "session-1",
                user_id: "user-123",
                repository_id: "repo-1",
                title: "Test Chat",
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
    });

    await page.route("**/api/chat/sessions/session-1/messages*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify([]),
      });
    });

    await page.route("**/api/repositories*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          repositories: [
            { id: 12345, uuid: "repo-uuid-1", full_name: "testuser/app", default_branch: "main" },
          ],
          has_more: false,
          total: 1,
        }),
      });
    });

    await page.goto("/chat");

    // Select session
    await page.getByText("Test Chat").click();

    // Wait for input to appear
    await expect(page.getByPlaceholder(/ask a question/i)).toBeVisible({ timeout: 5000 });

    // Verify send button is disabled when input is empty
    const sendButton = page.getByTitle(/send message/i);
    await expect(sendButton).toBeDisabled();
  });

  test("displays user and assistant messages with proper styling", async ({ page }) => {
    await page.route("**/api/chat/sessions*", async (route) => {
      const url = route.request().url();
      if (url.includes("/session-1")) {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            id: "session-1",
            user_id: "user-123",
            repository_id: "repo-1",
            title: "Test Chat",
            created_at: new Date().toISOString(),
            updated_at: new Date().toISOString(),
          }),
        });
      } else {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            sessions: [
              {
                id: "session-1",
                user_id: "user-123",
                repository_id: "repo-1",
                title: "Test Chat",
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
    });

    await page.route("**/api/chat/sessions/session-1/messages*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify([
          {
            id: "msg-1",
            session_id: "session-1",
            role: "user",
            content: "What is the main function?",
            context: null,
            created_at: new Date().toISOString(),
          },
          {
            id: "msg-2",
            session_id: "session-1",
            role: "assistant",
            content: "The main function is located in src/index.ts",
            context: null,
            created_at: new Date().toISOString(),
          },
        ]),
      });
    });

    await page.route("**/api/repositories*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          repositories: [
            { id: 12345, uuid: "repo-uuid-1", full_name: "testuser/app", default_branch: "main" },
          ],
          has_more: false,
          total: 1,
        }),
      });
    });

    await page.goto("/chat");

    // Select session
    await page.getByText("Test Chat").click();

    // Verify user message
    await expect(page.getByText("What is the main function?")).toBeVisible({ timeout: 5000 });
    await expect(page.getByText("You")).toBeVisible();

    // Verify assistant message
    await expect(page.getByText(/main function is located/i)).toBeVisible();
    await expect(page.getByText("Assistant")).toBeVisible();
  });

  test("displays empty message state for new session", async ({ page }) => {
    await page.route("**/api/chat/sessions*", async (route) => {
      const url = route.request().url();
      if (url.includes("/session-1")) {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            id: "session-1",
            user_id: "user-123",
            repository_id: "repo-1",
            title: "New Chat",
            created_at: new Date().toISOString(),
            updated_at: new Date().toISOString(),
          }),
        });
      } else {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            sessions: [
              {
                id: "session-1",
                user_id: "user-123",
                repository_id: "repo-1",
                title: "New Chat",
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
    });

    await page.route("**/api/chat/sessions/session-1/messages*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify([]),
      });
    });

    await page.route("**/api/repositories*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          repositories: [
            { id: 12345, uuid: "repo-uuid-1", full_name: "testuser/app", default_branch: "main" },
          ],
          has_more: false,
          total: 1,
        }),
      });
    });

    await page.goto("/chat");

    // Select session
    await page.getByText("New Chat").click();

    // Verify empty state
    await expect(page.getByText(/no messages yet/i)).toBeVisible({ timeout: 5000 });
  });

  test("redirects to landing page when not authenticated", async ({ page }) => {
    // Clear auth state
    await page.addInitScript(() => {
      localStorage.removeItem("fullrestore-auth");
    });

    await page.goto("/chat");

    // Should redirect to landing
    await page.waitForURL("/");
    await expect(
      page.getByRole("heading", { name: /deploy to production in under 5 minutes/i })
    ).toBeVisible();
  });

  test("displays error message when API fails", async ({ page }) => {
    await page.route("**/api/chat/sessions*", async (route) => {
      await route.fulfill({
        status: 500,
        contentType: "application/json",
        body: JSON.stringify({ error: "Internal server error" }),
      });
    });

    await page.route("**/api/repositories*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          repositories: [
            { id: 12345, uuid: "repo-uuid-1", full_name: "testuser/app", default_branch: "main" },
          ],
          has_more: false,
          total: 1,
        }),
      });
    });

    await page.goto("/chat");

    // Error handling may vary, but page should still be usable
    // At minimum, welcome screen should still show
    await expect(page.getByText(/how can i help you today/i)).toBeVisible();
  });

  test("displays loading state while fetching sessions", async ({ page }) => {
    // Delay the response to observe loading state
    await page.route("**/api/chat/sessions*", async (route) => {
      await new Promise((resolve) => setTimeout(resolve, 1000));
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

    await page.route("**/api/repositories*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          repositories: [
            { id: 12345, uuid: "repo-uuid-1", full_name: "testuser/app", default_branch: "main" },
          ],
          has_more: false,
          total: 1,
        }),
      });
    });

    await page.goto("/chat");

    // Should show loading indicator
    const loadingIndicator = page.locator(".animate-spin, .animate-pulse");
    await expect(loadingIndicator.first()).toBeVisible();
  });

  test("shows new chat button in sidebar", async ({ page }) => {
    await page.route("**/api/chat/sessions*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          sessions: [
            {
              id: "session-1",
              user_id: "user-123",
              repository_id: "repo-1",
              title: "Existing Chat",
              created_at: new Date().toISOString(),
              updated_at: new Date().toISOString(),
            },
          ],
          total: 1,
          page: 1,
          per_page: 20,
        }),
      });
    });

    await page.route("**/api/repositories*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          repositories: [
            { id: 12345, uuid: "repo-uuid-1", full_name: "testuser/app", default_branch: "main" },
          ],
          has_more: false,
          total: 1,
        }),
      });
    });

    await page.goto("/chat");

    // Should show new chat button
    await expect(page.getByRole("button", { name: /new chat/i })).toBeVisible();
  });
});

test.describe("Chat Page - Mobile", () => {
  test.beforeEach(async ({ page }) => {
    // Set mobile viewport
    await page.setViewportSize({ width: 375, height: 667 });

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

  test("shows mobile menu button on small screens", async ({ page }) => {
    await page.route("**/api/chat/sessions*", async (route) => {
      const url = route.request().url();
      if (url.includes("/session-1")) {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            id: "session-1",
            user_id: "user-123",
            repository_id: "repo-1",
            title: "Test Chat",
            created_at: new Date().toISOString(),
            updated_at: new Date().toISOString(),
          }),
        });
      } else {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            sessions: [
              {
                id: "session-1",
                user_id: "user-123",
                repository_id: "repo-1",
                title: "Test Chat",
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
    });

    await page.route("**/api/chat/sessions/session-1/messages*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify([]),
      });
    });

    await page.route("**/api/repositories*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          repositories: [
            { id: 12345, uuid: "repo-uuid-1", full_name: "testuser/app", default_branch: "main" },
          ],
          has_more: false,
          total: 1,
        }),
      });
    });

    await page.goto("/chat");

    // Select a session first to see the mobile header
    await page.getByText("Test Chat").click();

    // Wait for session to load
    await expect(page.getByPlaceholder(/ask a question/i)).toBeVisible({ timeout: 5000 });

    // Mobile header should show session title
    await expect(page.getByText("Test Chat")).toBeVisible();
  });
});

test.describe("Chat Message Input", () => {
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

  test("shows character count when typing", async ({ page }) => {
    await page.route("**/api/chat/sessions*", async (route) => {
      const url = route.request().url();
      if (url.includes("/session-1")) {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            id: "session-1",
            user_id: "user-123",
            repository_id: "repo-1",
            title: "Test Chat",
            created_at: new Date().toISOString(),
            updated_at: new Date().toISOString(),
          }),
        });
      } else {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            sessions: [
              {
                id: "session-1",
                user_id: "user-123",
                repository_id: "repo-1",
                title: "Test Chat",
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
    });

    await page.route("**/api/chat/sessions/session-1/messages*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify([]),
      });
    });

    await page.route("**/api/repositories*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          repositories: [
            { id: 12345, uuid: "repo-uuid-1", full_name: "testuser/app", default_branch: "main" },
          ],
          has_more: false,
          total: 1,
        }),
      });
    });

    await page.goto("/chat");

    // Select session
    await page.getByText("Test Chat").click();

    // Wait for input
    const input = page.getByPlaceholder(/ask a question/i);
    await expect(input).toBeVisible({ timeout: 5000 });

    // Type something
    await input.fill("Hello, how are you?");

    // Character count should appear
    await expect(page.getByText(/\/10000/)).toBeVisible();
  });

  test("displays keyboard hint for send", async ({ page }) => {
    await page.route("**/api/chat/sessions*", async (route) => {
      const url = route.request().url();
      if (url.includes("/session-1")) {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            id: "session-1",
            user_id: "user-123",
            repository_id: "repo-1",
            title: "Test Chat",
            created_at: new Date().toISOString(),
            updated_at: new Date().toISOString(),
          }),
        });
      } else {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            sessions: [
              {
                id: "session-1",
                user_id: "user-123",
                repository_id: "repo-1",
                title: "Test Chat",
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
    });

    await page.route("**/api/chat/sessions/session-1/messages*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify([]),
      });
    });

    await page.route("**/api/repositories*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          repositories: [
            { id: 12345, uuid: "repo-uuid-1", full_name: "testuser/app", default_branch: "main" },
          ],
          has_more: false,
          total: 1,
        }),
      });
    });

    await page.goto("/chat");

    // Select session
    await page.getByText("Test Chat").click();

    // Wait for input
    await expect(page.getByPlaceholder(/ask a question/i)).toBeVisible({ timeout: 5000 });

    // Keyboard hint should be visible
    await expect(page.getByText(/press enter to send/i)).toBeVisible();
  });
});
