# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Development Commands

```bash
npm run dev                         # Dev server (port 3000)
npm run build                       # Production build
npm run lint                        # ESLint
npm run lint:fix                    # Auto-fix linting
npm run format                      # Prettier format
npm run format:check                # Check formatting
npm run typecheck                   # TypeScript check (tsc --noEmit)

# Playwright E2E Testing
npm test                            # Run all tests (chromium, firefox, webkit, mobile)
npm run test:ui                     # Interactive UI mode
npm run test:debug                  # Debug with devtools
npx playwright test tests/e2e/file.spec.ts                    # Single file
npx playwright test tests/e2e/file.spec.ts --project=chromium # Single browser
npx playwright test -g "test name"                             # Single test by name
```

## Architecture

### State Management (Zustand)

Six stores manage application state:

- **authStore** (`stores/authStore.ts`) - User auth, tokens, GitHub app state. Key: `fullrestore-auth`
- **deploymentStore** (`stores/deploymentStore.ts`) - Deployments, previews, multi-service scanning, Context Lake UX state (thoughts, reasoning, validation, health checks, GitOps, credentials, provider suggestions)
- **notificationStore** (`stores/notificationStore.ts`) - Server notifications, toast system with `toast.success()`, `toast.error()`
- **chatStore** (`stores/chatStore.ts`) - AI chat sessions/messages, WebSocket streaming, SDK Agent state (agentMode, deploymentPhase, actionHistory)
- **infrastructureStore** (`stores/infrastructureStore.ts`) - Infrastructure states, drift detection, exports (JSON/YAML/CSV/Terraform)
- **proposalStore** (`stores/proposalStore.ts`) - Infrastructure proposals lifecycle, deployment progress via WebSocket

### API Client Pattern

Singleton `ApiClient` class in `services/api.ts`:

- Token set via `api.setToken()` (restored from authStore on rehydration)
- All requests include `Authorization: Bearer ${token}`
- Base URL: `NEXT_PUBLIC_API_URL` (default `http://localhost:8000`)
- Throws `ApiClientError` with status code on failure

Service layer (`services/*.ts`) wraps API client with domain-specific methods.

### WebSocket Systems

Two WebSocket classes handle real-time updates:

**DeploymentWebSocket** (`services/websocket.ts`):

- Message types: `status_update`, `log`, `completed`, `failed`, `error`
- Auto-reconnection (5 retries, 3s backoff), 30s heartbeat

**ChatWebSocket** (`services/chatWebsocket.ts`):

- Token streaming for AI chat responses
- Message types: `token`, `complete`, `error`, `heartbeat`, `pong`, `deployment_phase`, `tool_execution`, `deployment_result`
- 90s server timeout detection, auto-reconnect
- SDK Agent deployment events for real-time phase and action tracking

### SDK Agent UI Components

The chat page includes SDK deployment agent features:

- **AgentModeSelector** (`components/chat/AgentModeSelector.tsx`) - Toggle between ADVISOR (plan only) and COMMANDER (apply) modes with confirmation dialog
- **DeploymentPhaseTimeline** (`components/deployment/DeploymentPhaseTimeline.tsx`) - Visual progress indicator for deployment phases
- **ActionHistory** (`components/deployment/ActionHistory.tsx`) - Audit trail of tool executions with sensitive data masking
- **ConnectionStatus** (`components/chat/ConnectionStatus.tsx`) - WebSocket connection state indicator

**Security**: Action history uses `lib/security.ts` to mask sensitive values (API keys, passwords, tokens) before display.

**Types**: SDK Agent types are defined in `types/agent.ts` (AgentMode, DeploymentPhase, ActionHistoryItem, etc.)

### Context Lake UX Components (Pulumi Neo-Inspired)

Enhanced UX features for deployment workflow:

- **ActionHistory** (`components/deployment/ActionHistory.tsx`) - Thought trail with "X tool calls, Y thoughts" summary, interleaved AI reasoning
- **ApprovalCard** (`components/deployment/ApprovalCard.tsx`) - AI reasoning display, security badges (passed/warning/failed), cost breakdown table, rejection/regeneration workflow, GitOps PR creation
- **DeploymentStatus** (`components/deployment/DeploymentStatus.tsx`) - Live outputs (URLs, IPs with copy), health check status
- **CredentialCollectionCard** (`components/deployment/CredentialCollectionCard.tsx`) - In-conversation credential collection with provider icons
- **ProviderSuggestionPills** (`components/deployment/ProviderSuggestionPills.tsx`) - Clickable provider pills when user doesn't specify target
- **LinkedPRsSidebar** (`components/deployment/LinkedPRsSidebar.tsx`) - GitOps sidebar showing linked PRs
- **InfraRepoSettings** (`components/settings/InfraRepoSettings.tsx`) - Infrastructure repo configuration (personal/org/existing)

**WebSocket Events**: `agent_status` → thoughts, `health_check` → health status, `credential_required` → credential prompts, `provider_suggestions` → provider pills

### Route Groups

The `(authenticated)` route group in `src/app/(authenticated)/` wraps pages with `SidebarLayout` and auth protection. Routes include:

- `/dashboard` - Overview
- `/deployments`, `/deployments/[id]` - Deployment management
- `/repositories`, `/repositories/[owner]/[repo]` - Repository browser
- `/infrastructure` - Infrastructure state management
- `/chat` - AI assistant
- `/settings/providers` - Cloud provider config

### Key Data Types

```typescript
// Deployment statuses (in order)
type DeploymentStatus =
  | "pending"
  | "analyzing"
  | "generating"
  | "provisioning"
  | "live"
  | "failed"
  | "destroyed"
  | "unhealthy";

// Proposal statuses
type ProposalStatus =
  | "draft"
  | "pending"
  | "accepted"
  | "deploying"
  | "deployed"
  | "failed"
  | "updating";

// SDK Agent modes (types/agent.ts)
type AgentMode = "ADVISOR" | "COMMANDER";

// SDK Deployment phases
type DeploymentPhase =
  | "idle"
  | "planning"
  | "validating"
  | "applying"
  | "verifying"
  | "completed"
  | "failed";

// Context Lake UX types (stores/deploymentStore.ts)
type HealthStatus = "pending" | "checking" | "healthy" | "unhealthy" | "timeout";

interface PRStatus {
  state: "none" | "creating" | "open" | "merged" | "closed";
  prUrl?: string;
  prNumber?: number;
  branchName?: string;
  filesChanged?: number;
  linesAdded?: number;
  linesRemoved?: number;
}

interface ProviderSuggestion {
  provider: string;
  service: string;
  displayName: string;
  reason: string;
  estimatedCost?: string;
  recommended: boolean;
}
```

## Code Conventions

### Imports (ESLint enforced order)

```typescript
// 1. React/Next.js built-ins
import { useEffect, useState } from "react";
import Link from "next/link";

// 2. External packages
import { useQuery } from "@tanstack/react-query";

// 3. Internal with @/ alias
import { useAuthStore } from "@/stores/authStore";
import { cn } from "@/lib/utils";
```

### Component Pattern

All page components use `"use client"` directive. Standard structure:

1. Props interface
2. Router/store hooks at top of component
3. Auth check in `useEffect` → redirect if unauthenticated
4. Conditional render: loading → error → content

### Testing Requirements

**All frontend changes require Playwright tests** (merge blocker). Test files in `tests/e2e/`:

- Use accessible selectors: `page.getByRole()`, `page.getByText()`
- Mock API with `page.route()`
- Set auth state via localStorage in `page.addInitScript()`
- Tests run against chromium, firefox, webkit, and mobile viewports by default

### Visual Verification with Claude in Chrome

Use Claude in Chrome browser automation for visual verification of UI changes:

1. Start the dev server: `npm run dev`
2. Use `mcp__claude-in-chrome__tabs_context_mcp` to get available tabs
3. Use `mcp__claude-in-chrome__navigate` to open pages
4. Use `mcp__claude-in-chrome__computer` with `action: "screenshot"` to capture visual state
5. Use `mcp__claude-in-chrome__gif_creator` for multi-step interaction recordings

This provides visual confirmation that components render correctly beyond what E2E tests validate.

## Configuration Notes

- React Strict Mode disabled in `next.config.js` (prevents double effect invocation)
- Path alias `@/` maps to `./src/` (tsconfig)
- Prettier sorts Tailwind classes via `prettier-plugin-tailwindcss`
- GitHub avatar domains whitelisted for `next/image`
- Node.js >= 20.0.0 required

## Environment Variables

```bash
NEXT_PUBLIC_API_URL=http://localhost:8000    # Backend API (WebSocket URL derived automatically)
NEXT_PUBLIC_GITHUB_CLIENT_ID=<oauth-client-id>
```
