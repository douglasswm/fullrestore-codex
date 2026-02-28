# FullRestore Branding Refresh Specification

## Overview

Update FullRestore's visual identity to adopt a distinctive pixel art aesthetic inspired by turbopuffer.com. The new branding will feature a pixel art spray bottle logo (referencing the Pokemon "Full Restore" healing item) and a dark, terminal-focused theme that appeals to developers.

## Problem Statement

The current FullRestore branding:
- Uses generic text-only wordmark with no distinctive icon/mascot
- Light cream theme doesn't differentiate from competitors (Railway, Render, Vercel)
- Misses opportunity to leverage the "Full Restore" naming (Pokemon reference)
- Lacks the retro/terminal aesthetic that resonates with developer audiences

## Goals

1. Create a memorable, distinctive brand identity
2. Establish visual consistency with the product's developer-focused positioning
3. Lean into the "Full Restore" naming with a pixel art spray bottle mascot
4. Adopt a dark theme that matches modern developer tool aesthetics

## Non-Goals

- Complete redesign of page layouts or information architecture
- Changes to copy/messaging content
- Mobile app branding (web only for now)

---

## User Stories

### US-1: Brand Recognition
**As a** developer visiting FullRestore for the first time
**I want to** see a distinctive, memorable logo
**So that** I can easily recognize and remember the brand

**Acceptance Criteria:**
- Logo includes a pixel art icon (spray bottle) alongside wordmark
- Logo is visible at favicon size (16x16) while remaining recognizable
- Logo works on both dark and light backgrounds

### US-2: Dark Theme Experience
**As a** developer who prefers dark mode interfaces
**I want to** experience a dark-themed landing page by default
**So that** the site feels native to my preferred developer environment

**Acceptance Criteria:**
- Landing page uses dark background by default
- All text has sufficient contrast for accessibility (WCAG AA)
- Green accent color remains prominent for brand continuity
- Warm orange accent for primary CTAs creates visual hierarchy

### US-3: Terminal/Retro Aesthetic
**As a** developer who appreciates retro computing aesthetics
**I want to** see ASCII-style diagrams and monospace typography
**So that** the visual design reinforces the CLI-first product positioning

**Acceptance Criteria:**
- Architecture diagrams use ASCII box-drawing characters
- Section labels maintain bracketed style `[ SECTION ]`
- Monospace font used for wordmark and technical content
- Terminal window components have retro styling with dotted borders

### US-4: Theme Toggle
**As a** user who prefers light mode
**I want to** toggle to a light theme if I prefer
**So that** I can use the site in my preferred color scheme

**Acceptance Criteria:**
- Theme toggle is easily accessible in navigation
- Light theme maintains brand identity while being readable
- User preference persists across sessions

---

## Requirements

### Logo Requirements

| ID | Requirement | Priority |
|----|-------------|----------|
| L-1 | Pixel art spray bottle icon in 16x16, 24x24, and 32x32 sizes | Must |
| L-2 | Icon clearly recognizable as a spray bottle/healing item | Must |
| L-3 | Green color palette matching brand (forest green family) | Must |
| L-4 | White/light sparkle pixels suggesting "healing/restore" effect | Should |
| L-5 | Wordmark in lowercase monospace: "fullrestore" | Must |
| L-6 | Combined logo (icon + wordmark) and standalone icon variants | Must |
| L-7 | Favicon version optimized for 16x16 display | Must |

### Color Theme Requirements

| ID | Requirement | Priority |
|----|-------------|----------|
| C-1 | Dark navy/charcoal primary background | Must |
| C-2 | Brightened emerald green as primary accent (visible on dark) | Must |
| C-3 | Warm orange secondary accent for CTAs | Should |
| C-4 | Proper text contrast meeting WCAG AA standards | Must |
| C-5 | Subtle green glow effects for interactive elements | Should |
| C-6 | Light theme variant available via toggle | Should |

### Typography Requirements

| ID | Requirement | Priority |
|----|-------------|----------|
| T-1 | Lowercase wordmark: "fullrestore" (not "FullRestore") | Must |
| T-2 | Monospace font family for logo and section headers | Must |
| T-3 | Maintain existing Geist font family | Should |

### Component Requirements

| ID | Requirement | Priority |
|----|-------------|----------|
| CP-1 | Reusable Logo component with size variants | Must |
| CP-2 | ASCII diagram component for architecture visualization | Should |
| CP-3 | Updated terminal window styling with dark theme | Must |
| CP-4 | Dotted/dashed border decorations (turbopuffer-style) | Should |

---

## Visual References

### Primary Inspiration: turbopuffer.com
- Pixel pufferfish logo
- Dark navy background with orange accents
- ASCII box-drawing architecture diagrams
- Monospace typography
- Terminal-focused developer aesthetic

### Logo Concept: Pixel Spray Bottle
The logo represents a Pokemon-style "Full Restore" spray bottle:
- Spray trigger mechanism at top
- Bottle body with liquid inside
- Sparkle/healing effect pixels
- Forest green color palette

```
Reference shape (ASCII representation):

      ▓▓          ← Spray nozzle
    ▓▓▓▓▓▓
    ██  ██        ← Trigger
  ████████████
  ██        ██    ← Bottle body
  ██  ░░░░  ██    ← Green liquid
  ██  ░░✦░  ██    ← Sparkle effect
  ██  ░░░░  ██
  ██████████████
```

---

## Success Metrics

1. **Brand Recall**: Users can describe/remember the logo after single visit
2. **Visual Differentiation**: Site is immediately distinguishable from competitors
3. **Developer Appeal**: Positive feedback from developer community
4. **Accessibility**: All color combinations pass WCAG AA contrast ratios

---

## Out of Scope (Future Iterations)

- Animated logo variants
- Logo usage guidelines document
- Marketing collateral (social media, swag)
- Email template branding
- Documentation site branding

---

## Appendix: Pokemon Full Restore Reference

The Pokemon "Full Restore" is a healing item that fully restores a Pokemon's HP and cures all status conditions. It's depicted as a yellow/gold spray bottle with a purple label.

For FullRestore (the product), we adapt this concept:
- **Spray bottle shape** = recognizable healing item silhouette
- **Green color** = brand continuity + infrastructure/growth symbolism
- **Sparkle pixels** = AI magic / automated healing of infrastructure
- **Pixel art style** = developer/retro aesthetic

This creates a meaningful connection between the brand name and visual identity while maintaining a professional, developer-focused appearance.
