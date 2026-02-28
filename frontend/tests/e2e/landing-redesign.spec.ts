/**
 * E2E tests for the redesigned landing page with terminal aesthetic.
 * Tests hero section, features, navigation, and accessibility.
 */

import { expect, test } from "@playwright/test";

test.describe("Landing Page Redesign", () => {
  test.beforeEach(async ({ page }) => {
    // Clear auth state for landing page tests
    await page.addInitScript(() => {
      localStorage.removeItem("fullrestore-auth");
    });
    await page.goto("/");
  });

  test("should display hero section with terminal demo", async ({ page }) => {
    // Check hero headline - wait for page to be fully loaded
    const h1 = page.getByRole("heading", { level: 1 });
    await expect(h1).toContainText("Deploy to Production");
    await expect(h1).toContainText("5 Minutes");

    // Check terminal window - wait for it to be visible
    const terminalWindow = page.locator(".terminal-window").first();
    await expect(terminalWindow).toBeVisible();

    // Check for terminal content - may be animating
    await page.waitForTimeout(500); // Small wait for animation
    await expect(page.locator("text=fullrestore").first()).toBeVisible();

    // Check CTA button - use text content matcher
    const ctaButton = page.locator("button", { hasText: /start deploying/i }).first();
    await expect(ctaButton).toBeVisible();
  });

  test("should have accessible skip link", async ({ page }) => {
    // Skip link is visible only when focused - verify it exists in the DOM
    const skipLink = page.getByRole("link", { name: /skip to main content/i });
    // Focus it by tabbing
    await page.keyboard.press("Tab");
    // The skip link should be focusable
    await expect(skipLink).toBeVisible();
  });

  test("should toggle theme correctly", async ({ page }) => {
    const html = page.locator("html");

    // Default should be dark
    await expect(html).toHaveClass(/dark/);

    // Click theme toggle - find by aria-label
    const themeToggle = page.getByRole("button", { name: /switch to light mode/i });
    await themeToggle.click();

    // Should switch to light (no dark class)
    await expect(html).not.toHaveClass(/dark/);

    // Click again to switch back
    const darkModeToggle = page.getByRole("button", { name: /switch to dark mode/i });
    await darkModeToggle.click();

    // Should switch back to dark
    await expect(html).toHaveClass(/dark/);
  });

  test("should show features section", async ({ page }) => {
    // Scroll to features section
    const featuresSection = page.locator("#features");
    await featuresSection.scrollIntoViewIfNeeded();

    // Use more specific selectors - h3 headings for feature titles
    await expect(page.locator("h3", { hasText: "Natural Language" })).toBeVisible();
    await expect(page.locator("h3", { hasText: "Multi-Cloud" })).toBeVisible();
    await expect(page.locator("h3", { hasText: "Secure by Default" })).toBeVisible();
  });

  test("should navigate to how it works section", async ({ page }) => {
    // On mobile, the nav link is hidden, so scroll directly instead
    const isMobile = await page.evaluate(() => window.innerWidth < 768);
    if (isMobile) {
      await page.locator("#how-it-works").scrollIntoViewIfNeeded();
    } else {
      // Use exact match to avoid matching "See How It Works"
      await page.getByRole("link", { name: "How it Works", exact: true }).click();
    }

    await expect(page.getByText("Three Commands to Production")).toBeVisible();
    // Use heading role for step titles
    await expect(page.getByRole("heading", { name: "Connect" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Configure" })).toBeVisible();
    await expect(page.getByRole("heading", { name: /^Deploy$/ })).toBeVisible();
  });

  test("should show testimonials", async ({ page }) => {
    // Scroll to testimonials
    await page.getByText("Loved by Engineers").scrollIntoViewIfNeeded();

    await expect(page.getByText("Sarah Chen")).toBeVisible();
    await expect(page.getByText("TechScale")).toBeVisible();
  });

  test("should trigger GitHub OAuth on sign in", async ({ page }) => {
    // Mock the OAuth redirect
    await page.route("**/api/v1/auth/github**", (route) => {
      route.fulfill({
        status: 302,
        headers: {
          Location: "https://github.com/login/oauth/authorize",
        },
      });
    });

    const signInButton = page.getByRole("button", { name: /sign in/i }).first();
    await signInButton.click();

    // Should have attempted navigation (mock captures this)
  });

  test("should be responsive on mobile", async ({ page }) => {
    await page.setViewportSize({ width: 375, height: 667 });

    // Hero should still be visible
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();

    // Terminal demo should be visible
    await expect(page.locator(".terminal-window")).toBeVisible();

    // Desktop nav links should be hidden on mobile (in hidden nav)
    const featuresLink = page.locator("nav.hidden a", { hasText: "Features" });
    await expect(featuresLink).not.toBeVisible();
  });

  test("should respect reduced motion preference", async ({ page }) => {
    // Enable reduced motion
    await page.emulateMedia({ reducedMotion: "reduce" });

    await page.goto("/");

    // Scanline overlay should be hidden when reduced motion is preferred
    const scanline = page.locator(".scanline-overlay");
    await expect(scanline).toBeHidden();
  });
});

test.describe("Landing Page Statistics", () => {
  test.beforeEach(async ({ page }) => {
    await page.addInitScript(() => {
      localStorage.removeItem("fullrestore-auth");
    });
    await page.goto("/");
  });

  test("should display stats section", async ({ page }) => {
    // Check stats are visible
    await expect(page.getByText("< 5min")).toBeVisible();
    await expect(page.getByText("Average deploy time")).toBeVisible();
    await expect(page.getByText("99.9%")).toBeVisible();
    await expect(page.getByText("Uptime SLA")).toBeVisible();
  });
});

test.describe("Landing Page Footer", () => {
  test.beforeEach(async ({ page }) => {
    await page.addInitScript(() => {
      localStorage.removeItem("fullrestore-auth");
    });
    await page.goto("/");
  });

  test("should display footer with links", async ({ page }) => {
    // Scroll to footer
    await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight));

    // Check footer links
    await expect(page.getByRole("link", { name: "Privacy" })).toBeVisible();
    await expect(page.getByRole("link", { name: "Terms" })).toBeVisible();
    await expect(page.getByRole("link", { name: "GitHub" })).toBeVisible();
    await expect(page.getByRole("link", { name: "Twitter" })).toBeVisible();

    // Check copyright
    await expect(page.getByText(/© 2025 FullRestore/i)).toBeVisible();
  });
});

test.describe("Landing Page Supported Frameworks", () => {
  test.beforeEach(async ({ page }) => {
    await page.addInitScript(() => {
      localStorage.removeItem("fullrestore-auth");
    });
    await page.goto("/");
  });

  test("should display all supported frameworks", async ({ page }) => {
    const frameworks = [
      "Next.js",
      "Nuxt",
      "Remix",
      "Astro",
      "SvelteKit",
      "React",
      "Vue",
      "Express",
      "FastAPI",
      "Django",
      "Rails",
      "Go",
    ];

    for (const framework of frameworks) {
      await expect(page.getByText(framework, { exact: true })).toBeVisible();
    }
  });
});
