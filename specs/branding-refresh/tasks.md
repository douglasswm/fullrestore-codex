# FullRestore Branding Refresh - Tasks

## Phase 1: Logo Assets

- [ ] **T1.1** Design pixel spray bottle icon in 24x24 grid
  - Green bottle body with trigger mechanism
  - Liquid fill with sparkle pixels
  - Export as SVG

- [ ] **T1.2** Create size variants
  - 16x16 PNG (favicon)
  - 24x24 PNG (small contexts)
  - 32x32 PNG (standard)
  - 64x64 PNG (retina)

- [ ] **T1.3** Generate favicon.ico
  - Multi-resolution ICO file
  - Update `frontend/public/favicon.ico`

- [ ] **T1.4** Create logo directory structure
  - `frontend/public/logo/` directory
  - Add all logo variants

## Phase 2: Tailwind Configuration

- [ ] **T2.1** Add navy color palette to tailwind.config.ts
  ```
  navy: DEFAULT #0f1419, 50 #1a2027, 100 #252d35, 200 #2d3748
  ```

- [ ] **T2.2** Add warm (orange) accent palette
  ```
  warm: DEFAULT #f97316, 400 #fb923c, 500 #f97316, 600 #ea580c
  ```

- [ ] **T2.3** Add brightened emerald palette for dark mode
  ```
  emerald: DEFAULT #10b981, 400 #34d399, 500 #10b981
  ```

## Phase 3: Logo Component

- [ ] **T3.1** Create `frontend/src/components/brand/Logo.tsx`
  - Props: size (sm/md/lg), showWordmark (boolean), variant (dark/light)
  - Render pixel icon + "fullrestore" wordmark
  - Use next/image for optimization

- [ ] **T3.2** Create `frontend/src/components/brand/index.ts`
  - Export Logo component

- [ ] **T3.3** Add Logo component tests
  - Test all size variants render
  - Test wordmark visibility toggle
  - Test dark/light variants

## Phase 4: Landing Page Updates

- [ ] **T4.1** Update page.tsx header
  - Replace text "FullRestore" with `<Logo />` component
  - Update header background for dark theme

- [ ] **T4.2** Update page.tsx hero section
  - Change `bg-cream` to `bg-navy`
  - Update all text colors for dark background
  - Update button colors (warm orange primary CTA)

- [ ] **T4.3** Update page.tsx stats section
  - Dark background variant
  - Ensure numbers have high contrast

- [ ] **T4.4** Update page.tsx features section
  - Dark card backgrounds
  - Update badge colors for visibility

- [ ] **T4.5** Update page.tsx how-it-works section
  - Dark theme code blocks
  - Update step number colors

- [ ] **T4.6** Update page.tsx testimonials section
  - Dark card styling
  - Avatar contrast adjustments

- [ ] **T4.7** Update page.tsx footer
  - Dark background
  - Light text colors

## Phase 5: ASCII Diagram Component

- [ ] **T5.1** Create `frontend/src/components/ui/AsciiDiagram.tsx`
  - Accept children as ASCII art string
  - Render in monospace pre block
  - Add dotted border decoration
  - Optional title prop

- [ ] **T5.2** Add ASCII diagram to landing page
  - Replace or supplement terminal demo
  - Show architecture flow diagram

- [ ] **T5.3** Add component tests for AsciiDiagram

## Phase 6: Terminal Window Updates

- [ ] **T6.1** Update TerminalWindow.tsx colors
  - Darker background matching navy palette
  - Green glow effect on border
  - Dotted border decoration option

- [ ] **T6.2** Update AnimatedTerminal component
  - Ensure text colors work on dark background
  - Update cursor blink color

## Phase 7: Theme Toggle & Persistence

- [ ] **T7.1** Ensure ThemeToggle works with new dark default
  - Dark mode is default
  - Toggle switches to light (cream) theme
  - Preference persists in localStorage

- [ ] **T7.2** Update layout.tsx
  - Set default theme class on html element
  - Handle SSR/hydration properly

## Phase 8: Testing

- [ ] **T8.1** Create/update `tests/e2e/branding.spec.ts`
  - Logo visibility tests
  - Dark theme default test
  - Theme toggle functionality test

- [ ] **T8.2** Update existing landing page tests
  - Adjust selectors if needed for dark theme
  - Update color assertions

- [ ] **T8.3** Accessibility audit
  - Run axe-core on landing page
  - Verify WCAG AA contrast ratios
  - Test keyboard navigation on dark theme

- [ ] **T8.4** Visual verification with Claude in Chrome
  - Screenshot dark theme landing page
  - Verify logo renders at all sizes
  - Check mobile responsive view

## Phase 9: Documentation

- [ ] **T9.1** Update README if needed
  - Note dark theme default
  - Logo usage notes

---

## Task Dependencies

```
T1.1 → T1.2 → T1.3 → T1.4
                        ↓
T2.1 + T2.2 + T2.3 → T3.1 → T4.*
                        ↓
                      T5.1 → T5.2
                        ↓
                      T6.1 → T6.2
                        ↓
                      T7.1 → T7.2
                        ↓
                      T8.* (all testing)
```

## Priority Order

1. **Critical Path**: T1.1-T1.4, T2.1-T2.3, T3.1, T4.1-T4.2
2. **High Priority**: T4.3-T4.7, T7.1-T7.2
3. **Medium Priority**: T5.1-T5.3, T6.1-T6.2
4. **Final**: T8.1-T8.4, T9.1
