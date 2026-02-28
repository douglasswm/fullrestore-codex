# FullRestore Branding Refresh - Implementation Plan

## Constitution Check

| Principle | Status | Notes |
|-----------|--------|-------|
| Determinism Over AI Guessing | N/A | No AI code generation in this feature |
| Isolation & Security | N/A | UI-only changes |
| Stateless API | N/A | Frontend-only changes |
| Unidirectional Flow | N/A | No data flow changes |
| Doc Separation | PASS | spec.md = What/Why, plan.md = How |
| Test-Driven Development | PASS | Playwright tests for visual changes |

---

## Technical Implementation

### Phase 1: Logo Assets

**Create pixel art spray bottle SVG:**

```
File: frontend/public/logo/fullrestore-icon.svg
Sizes: 16x16, 24x24, 32x32, 64x64 (SVG scales, PNG exports for favicon)
```

**Pixel Grid Design (24x24 canvas):**
```
Row 1-3:   Spray nozzle (2px wide, dark green #095836)
Row 4-5:   Trigger mechanism (4px wide)
Row 6-18:  Bottle body (12px wide, rounded corners)
           - Border: forest-700 (#095836)
           - Fill: forest-500 (#0f7d4d)
           - Liquid: forest-400 (#15a366) with transparency
           - Sparkles: white (#ffffff) at positions (8,12), (15,14)
Row 19-24: Bottle base (10px wide)
```

**Files to create:**
- `frontend/public/logo/fullrestore-icon.svg` - Scalable vector
- `frontend/public/logo/fullrestore-icon-16.png` - Favicon
- `frontend/public/logo/fullrestore-icon-32.png` - Small contexts
- `frontend/public/favicon.ico` - Multi-size favicon

### Phase 2: Tailwind Dark Theme Colors

**Update `frontend/tailwind.config.ts`:**

```typescript
colors: {
  // Existing cream colors (keep for light mode)
  cream: { ... },

  // Existing forest colors (keep, used in both themes)
  forest: { ... },

  // NEW: Dark theme colors
  navy: {
    DEFAULT: "#0f1419",
    50: "#1a2027",
    100: "#252d35",
    200: "#2d3748",
    300: "#3d4a5c",
  },

  // NEW: Warm accent (orange for CTAs)
  warm: {
    DEFAULT: "#f97316",
    50: "#fff7ed",
    100: "#ffedd5",
    400: "#fb923c",
    500: "#f97316",
    600: "#ea580c",
  },

  // Brightened emerald for dark backgrounds
  emerald: {
    DEFAULT: "#10b981",
    400: "#34d399",
    500: "#10b981",
    600: "#059669",
  },
}
```

### Phase 3: Logo Component

**Create `frontend/src/components/brand/Logo.tsx`:**

```typescript
interface LogoProps {
  size?: "sm" | "md" | "lg";
  showWordmark?: boolean;
  variant?: "dark" | "light";
}

// Renders pixel spray bottle icon + "fullrestore" wordmark
// Uses next/image for optimized loading
// Supports dark/light variants
```

**Size mappings:**
- `sm`: 16px icon, text-sm wordmark
- `md`: 24px icon, text-lg wordmark (default)
- `lg`: 32px icon, text-2xl wordmark

### Phase 4: Landing Page Dark Theme

**Update `frontend/src/app/page.tsx`:**

1. Change default background: `bg-cream` → `bg-navy`
2. Update text colors for dark background
3. Replace "FullRestore" text with `<Logo />` component
4. Update header styling for dark theme
5. Update terminal window component colors
6. Add warm orange accent to primary CTAs

**CSS class changes:**
```
bg-cream → bg-navy dark:bg-navy
text-gray-900 → text-slate-100
text-gray-600 → text-slate-400
border-cream-200 → border-navy-200
bg-white → bg-navy-50
text-forest-500 → text-emerald-400 (brighter on dark)
```

### Phase 5: ASCII Diagram Component

**Create `frontend/src/components/ui/AsciiDiagram.tsx`:**

```typescript
interface AsciiDiagramProps {
  children: string;  // ASCII art content
  title?: string;
  className?: string;
}

// Renders pre-formatted ASCII art with:
// - Dark background (navy-50)
// - Monospace font
// - Dotted border decoration
// - Optional title in top border
```

**Usage example:**
```tsx
<AsciiDiagram title="fullrestore">
{`
┌────────┐  natural   ┌─────────┐  terraform
│ GitHub │ ─────────▶ │  Claude │ ─────────▶
│  repo  │  language  │   AI    │   intent
└────────┘            └─────────┘
`}
</AsciiDiagram>
```

### Phase 6: Terminal Window Updates

**Update `frontend/src/components/ui/TerminalWindow.tsx`:**

1. Add dotted border decoration (turbopuffer style)
2. Update color scheme for dark theme consistency
3. Add subtle green glow effect on hover
4. Ensure WCAG AA contrast for all text

---

## File Changes Summary

| File | Action | Description |
|------|--------|-------------|
| `public/logo/fullrestore-icon.svg` | Create | Pixel spray bottle SVG |
| `public/logo/fullrestore-icon-*.png` | Create | PNG exports for various sizes |
| `public/favicon.ico` | Replace | New pixel icon favicon |
| `tailwind.config.ts` | Modify | Add navy, warm, emerald colors |
| `src/components/brand/Logo.tsx` | Create | Reusable logo component |
| `src/components/ui/AsciiDiagram.tsx` | Create | ASCII diagram wrapper |
| `src/components/ui/TerminalWindow.tsx` | Modify | Dark theme updates |
| `src/app/page.tsx` | Modify | Dark theme, new logo |
| `src/app/layout.tsx` | Modify | Default dark theme |
| `tests/e2e/landing.spec.ts` | Modify | Update for dark theme |

---

## Testing Strategy

### Visual Tests (Playwright)

```typescript
// tests/e2e/branding.spec.ts

test('logo renders at all sizes', async ({ page }) => {
  await page.goto('/');
  // Verify logo icon is visible
  await expect(page.getByAltText('FullRestore logo')).toBeVisible();
  // Verify wordmark text
  await expect(page.getByText('fullrestore')).toBeVisible();
});

test('dark theme is default', async ({ page }) => {
  await page.goto('/');
  // Check background color
  const body = page.locator('body');
  await expect(body).toHaveCSS('background-color', 'rgb(15, 20, 25)');
});

test('theme toggle works', async ({ page }) => {
  await page.goto('/');
  await page.getByRole('button', { name: /theme/i }).click();
  // Verify light theme applied
  // ...
});

test('ascii diagram renders correctly', async ({ page }) => {
  await page.goto('/');
  // Verify ASCII characters render in monospace
  const diagram = page.locator('[data-testid="ascii-diagram"]');
  await expect(diagram).toBeVisible();
});
```

### Accessibility Tests

- Run axe-core on landing page
- Verify all color contrasts meet WCAG AA
- Check focus states are visible on dark background

### Visual Regression (Optional)

- Screenshot comparison for logo rendering
- Full page comparison for theme changes

---

## Rollout Plan

1. **Dev**: Implement on feature branch `feat/branding-refresh`
2. **Review**: Design review of pixel art logo
3. **Test**: Playwright tests pass, accessibility audit
4. **Staging**: Deploy to staging environment
5. **Production**: Merge to main, deploy

---

## Dependencies

- None (all changes are additive/visual)

## Risks

| Risk | Mitigation |
|------|------------|
| Pixel art doesn't scale well | Create multiple fixed-size exports |
| Dark theme contrast issues | Test with WCAG tools before merge |
| Existing light theme users confused | Keep theme toggle prominent |

---

## Estimated Effort

| Phase | Estimate |
|-------|----------|
| Phase 1: Logo Assets | Design work required |
| Phase 2: Tailwind Colors | Small |
| Phase 3: Logo Component | Small |
| Phase 4: Landing Page Dark Theme | Medium |
| Phase 5: ASCII Diagram Component | Small |
| Phase 6: Terminal Updates | Small |
| Testing | Medium |
| **Total** | Medium overall |
