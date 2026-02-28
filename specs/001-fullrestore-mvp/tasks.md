# Tasks: FullRestore MVP - Natural Language to Infrastructure

**Input**: Design documents from `/specs/001-fullrestore-mvp/`
**Prerequisites**: plan.md (required), spec.md (required for user stories)

**Tests**: TDD is mandatory per Constitution Principle VI. Tests MUST be written before implementation.

**Organization**: Tasks are grouped by user story to enable independent implementation and testing of each story.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (e.g., US1, US2, US3)
- Include exact file paths in descriptions

## Path Conventions

- **Backend**: `backend/src/`, `backend/tests/`
- **Frontend**: `frontend/src/`, `frontend/tests/`
- **Infrastructure**: `infrastructure/`

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Project initialization and basic structure

- [x] T001 Create project directory structure per plan.md (backend/, frontend/, infrastructure/)
- [x] T002 [P] Initialize Python 3.12 backend with pyproject.toml, FastAPI, Pydantic v2, Celery dependencies
- [x] T003 [P] Initialize Next.js 14 frontend with TypeScript, TailwindCSS, React Query, Zustand
- [x] T004 [P] Create Docker Compose configuration in infrastructure/docker/docker-compose.yml
- [x] T005 [P] Configure backend linting (ruff, black, mypy) in backend/pyproject.toml
- [x] T006 [P] Configure frontend linting (ESLint, Prettier) in frontend/
- [x] T007 [P] Create Dockerfile.api in infrastructure/docker/Dockerfile.api
- [x] T008 [P] Create Dockerfile.worker in infrastructure/docker/Dockerfile.worker
- [x] T009 [P] Create Dockerfile.sandbox in infrastructure/docker/Dockerfile.sandbox
- [x] T010 Setup pytest configuration in backend/pyproject.toml
- [x] T011 Setup Playwright configuration in frontend/playwright.config.ts

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core infrastructure that MUST be complete before ANY user story can be implemented

**⚠️ CRITICAL**: No user story work can begin until this phase is complete

### Database & Config

- [x] T012 Create Pydantic settings configuration in backend/src/config/settings.py
- [x] T013 [P] Create S3 client configuration in backend/src/config/s3.py
- [x] T014 Create Alembic migrations setup in backend/alembic/
- [x] T015 Create initial database migration with all tables (users with quota columns, repositories, deployments, deployment_logs, sbom_records, etc.) in backend/alembic/versions/
- [x] T016 Create PostgreSQL RLS policies migration (including logs_isolation, sbom_isolation, groups_isolation) in backend/alembic/versions/

### Core Models (Shared Across Stories)

- [x] T017 [P] Create User Pydantic model (with quota fields) in backend/src/models/user.py
- [x] T018 [P] Create Repository Pydantic model in backend/src/models/repository.py
- [x] T019 [P] Create RepositoryGroup Pydantic model in backend/src/models/repository_group.py
- [x] T020 [P] Create Deployment model with status enum in backend/src/models/deployment.py
- [x] T021 [P] Create DeploymentIntent Pydantic schema in backend/src/models/deployment_intent.py
- [x] T022 [P] Create DeploymentLog Pydantic model in backend/src/models/deployment_log.py
- [x] T023 [P] Create ProviderCredential model in backend/src/models/provider.py
- [x] T024 [P] Create Notification model in backend/src/models/notification.py
- [x] T025 [P] Create InfrastructureState model in backend/src/models/infrastructure_state.py
- [x] T026 [P] Create SBOMRecord Pydantic model in backend/src/models/sbom_record.py

### API Framework

- [x] T027 Create FastAPI app initialization in backend/src/api/__init__.py
- [x] T028 Create authentication middleware with JWT validation in backend/src/api/middleware/auth.py
- [x] T029 Create quota check middleware in backend/src/api/middleware/quota.py
- [x] T030 Create error handling middleware in backend/src/api/middleware/errors.py
- [x] T031 Create request tracing middleware in backend/src/api/middleware/tracing.py

### Celery Workers Framework

- [x] T032 Create Celery configuration in backend/celery_config.py
- [x] T033 Create worker base classes in backend/src/workers/__init__.py

### Frontend Base

- [x] T034 [P] Create Next.js app layout in frontend/src/app/layout.tsx
- [x] T035 [P] Create API client base in frontend/src/services/api.ts
- [x] T036 [P] Create auth store in frontend/src/stores/authStore.ts
- [x] T037 [P] Create notification store in frontend/src/stores/notificationStore.ts
- [x] T038 [P] Create WebSocket service base (with JWT auth via query param) in frontend/src/services/websocket.ts

**Checkpoint**: Foundation ready - user story implementation can now begin in parallel

---

## Phase 3: User Story 1 - First Deployment Success (Priority: P1) 🎯 MVP

**Goal**: Enable an indie developer to deploy a Next.js app to production in under 5 minutes

**Independent Test**: Sign up with GitHub, connect a Next.js repo, deploy to DigitalOcean, receive live URL

### Tests for User Story 1 (TDD - Write FIRST, ensure FAIL)

- [x] T039 [P] [US1] Contract test for DeploymentIntent schema in backend/tests/contract/test_deployment_intent.py
- [x] T040 [P] [US1] Contract test for auth endpoints in backend/tests/contract/test_auth_contracts.py
- [x] T041 [P] [US1] Contract test for repository endpoints in backend/tests/contract/test_repository_contracts.py
- [x] T042 [P] [US1] Contract test for deployment endpoints in backend/tests/contract/test_deployment_contracts.py
- [x] T043 [P] [US1] Contract test for quota endpoints in backend/tests/contract/test_quota_contracts.py
- [x] T044 [P] [US1] Unit test for analysis_service in backend/tests/unit/test_analysis_service.py
- [x] T045 [P] [US1] Unit test for cognitive_service in backend/tests/unit/test_cognitive_service.py
- [x] T046 [P] [US1] Unit test for quota_service in backend/tests/unit/test_quota_service.py
- [x] T047 [P] [US1] Unit test for log_service in backend/tests/unit/test_log_service.py
- [x] T048 [P] [US1] Unit test for DigitalOcean synthesizer in backend/tests/unit/test_synthesizers/test_digitalocean.py
- [x] T049 [P] [US1] Unit test for docker_runtime in backend/tests/unit/test_sandbox/test_docker_runtime.py
- [x] T050 [P] [US1] Integration test for GitHub OAuth flow in backend/tests/integration/test_github_integration.py
- [x] T051 [P] [US1] Integration test for full deployment flow in backend/tests/integration/test_deployment_flow.py
- [x] T052 [P] [US1] E2E test for first deployment journey in frontend/tests/e2e/first-deployment.spec.ts

### Backend Implementation for User Story 1

#### Authentication (FR-001, FR-002, FR-003)

- [x] T053 [US1] Implement auth_service with GitHub OAuth in backend/src/services/auth_service.py
- [x] T054 [US1] Implement auth router (GitHub callback, token refresh) in backend/src/api/auth.py
- [x] T055 [US1] Implement github_service for GitHub App integration in backend/src/services/github_service.py

#### Quota Enforcement (FR-052)

- [x] T056 [US1] Implement quota_service for resource limit checking in backend/src/services/quota_service.py
- [x] T057 [US1] Implement quotas router (GET /api/quotas) in backend/src/api/quotas.py

#### Repository Analysis (FR-004, FR-005, FR-006, FR-008)

- [x] T058 [US1] Implement analysis_service (project type detection, env var extraction) in backend/src/services/analysis_service.py
- [x] T059 [US1] Implement analysis_worker Celery task in backend/src/workers/analysis_worker.py
- [x] T060 [US1] Implement repositories router (list, analyze) in backend/src/api/repositories.py

#### Cognitive Plane - Intent Generation (FR-010)

- [x] T061 [US1] Implement cognitive_service with Claude 3.5 Sonnet integration in backend/src/services/cognitive_service.py
- [x] T062 [US1] Create prompt templates for intent generation in backend/src/services/prompts/

#### Synthesis Plane - Terraform Compilation (Constitution Principle I)

- [x] T063 [US1] Implement base synthesizer interface in backend/src/synthesizers/base.py
- [x] T064 [US1] Implement DigitalOcean App Platform synthesizer in backend/src/synthesizers/digitalocean.py

#### Execution Plane - Sandbox (Constitution Principle II, FR-031)

- [x] T065 [US1] Implement docker_runtime for development sandbox in backend/src/sandbox/docker_runtime.py
- [x] T066 [US1] Implement tofu_executor for OpenTofu commands in backend/src/sandbox/tofu_executor.py
- [x] T067 [US1] Implement execution_service orchestration in backend/src/services/execution_service.py
- [x] T068 [US1] Implement deployment_worker Celery task in backend/src/workers/deployment_worker.py

#### Deployment Logging (FR-046)

- [x] T069 [US1] Implement log_service for deployment log management in backend/src/services/log_service.py

#### Deployment API (FR-014, FR-031, FR-034, FR-046)

- [x] T070 [US1] Implement deployments router (intent, confirm, status, logs) in backend/src/api/deployments.py
- [x] T071 [US1] Implement deployment store in frontend/src/stores/deploymentStore.ts

#### ASCII Diagram Generation (FR-011, FR-012)

- [x] T072 [US1] Implement ASCII diagram renderer in backend/src/diagrams/ascii_renderer.py

### Frontend Implementation for User Story 1

- [x] T073 [P] [US1] Create auth callback page in frontend/src/app/auth/callback/page.tsx
- [x] T074 [P] [US1] Create auth service in frontend/src/services/auth.ts
- [x] T075 [P] [US1] Create landing/dashboard page in frontend/src/app/page.tsx
- [x] T076 [P] [US1] Create repositories list page in frontend/src/app/repositories/page.tsx
- [x] T077 [P] [US1] Create repository detail page in frontend/src/app/repositories/[id]/page.tsx
- [x] T078 [P] [US1] Create RepositoryCard component in frontend/src/components/repository/RepositoryCard.tsx
- [x] T079 [P] [US1] Create RepositoryList component in frontend/src/components/repository/RepositoryList.tsx
- [x] T080 [P] [US1] Create repositories API service in frontend/src/services/repositories.ts
- [x] T081 [P] [US1] Create new deployment page in frontend/src/app/deployments/new/page.tsx
- [x] T082 [P] [US1] Create DeploymentIntent component (shows ASCII diagram) in frontend/src/components/deployment/DeploymentIntent.tsx
- [x] T083 [P] [US1] Create ASCIIDiagram component in frontend/src/components/deployment/ASCIIDiagram.tsx
- [x] T084 [P] [US1] Create DeploymentStatus component in frontend/src/components/deployment/DeploymentStatus.tsx
- [x] T085 [P] [US1] Create DeploymentLogs component in frontend/src/components/deployment/DeploymentLogs.tsx
- [x] T086 [P] [US1] Create deployments API service in frontend/src/services/deployments.ts
- [x] T087 [P] [US1] Create deployment detail page (with logs tab) in frontend/src/app/deployments/[id]/page.tsx
- [x] T088 [P] [US1] Create DeploymentCard component in frontend/src/components/deployment/DeploymentCard.tsx

### Browser Verification for User Story 1 (Constitution Principle VI - Playwright Required)

- [x] T089 [US1] Run Playwright tests to verify auth flow (frontend/tests/e2e/auth.spec.ts)
- [x] T090 [US1] Run Playwright tests to verify repository list rendering (frontend/tests/e2e/repositories.spec.ts)
- [x] T091 [US1] Run Playwright tests to verify deployment intent diagram rendering (frontend/tests/e2e/deployment-preview.spec.ts)
- [x] T092 [US1] Run Playwright tests to verify deployment status updates in real-time (frontend/tests/e2e/deployment-status.spec.ts)
- [x] T093 [US1] Run Playwright tests to verify deployment logs streaming (frontend/tests/e2e/deployment-logs.spec.ts)

**Checkpoint**: User Story 1 complete - user can deploy single repo to DigitalOcean

---

## Phase 4: User Story 2 - Multi-Repository Batch Deployment (Priority: P2)

**Goal**: Enable agency developers to deploy multiple repos to different providers in one session

**Independent Test**: Connect 5 repos, select different providers, deploy all, verify parallel execution

### Tests for User Story 2 (TDD - Write FIRST, ensure FAIL)

- [x] T094 [P] [US2] Unit test for Cloudflare synthesizer in backend/tests/unit/test_synthesizers/test_cloudflare.py
- [x] T095 [P] [US2] Unit test for provider_health_service in backend/tests/unit/test_provider_health_service.py
- [x] T096 [P] [US2] Contract test for providers endpoints in backend/tests/contract/test_providers_contracts.py
- [x] T097 [P] [US2] Unit test for batch deployment logic in backend/tests/unit/test_batch_deployment.py
- [x] T098 [P] [US2] Unit test for group_service in backend/tests/unit/test_group_service.py
- [x] T099 [P] [US2] Contract test for groups endpoints in backend/tests/contract/test_groups_contracts.py
- [x] T100 [P] [US2] Integration test for batch deployment in backend/tests/integration/test_batch_deployment.py
- [x] T101 [P] [US2] E2E test for batch deployment journey in frontend/tests/e2e/batch-deployment.spec.ts

### Backend Implementation for User Story 2

#### Provider Credential Management (FR-054, FR-059, FR-060)

- [x] T102 [US2] Implement provider_service (token encryption, validation) in backend/src/services/provider_service.py
- [x] T103 [US2] Implement provider_health_service for outage detection (FR-064) in backend/src/services/provider_health_service.py
- [x] T104 [US2] Implement providers router (add, update, revoke credentials) in backend/src/api/providers.py

#### Repository Groups (FR-019)

- [x] T105 [US2] Implement group_service for repository group management in backend/src/services/group_service.py
- [x] T106 [US2] Implement groups router (CRUD, member management) in backend/src/api/groups.py

#### Cloudflare Synthesizer (FR-021)

- [x] T107 [US2] Implement Cloudflare Pages/Workers synthesizer in backend/src/synthesizers/cloudflare.py

#### Batch Deployment (FR-016, FR-032, FR-035)

- [x] T108 [US2] Extend deployments router for batch operations in backend/src/api/deployments.py
- [x] T109 [US2] Implement parallel deployment orchestration in backend/src/services/execution_service.py

### Frontend Implementation for User Story 2

- [x] T110 [P] [US2] Create provider settings page in frontend/src/app/settings/providers/page.tsx
- [x] T111 [P] [US2] Create repository groups management page in frontend/src/app/groups/page.tsx
- [x] T112 [P] [US2] Create GroupCard component in frontend/src/components/repository/GroupCard.tsx
- [x] T113 [P] [US2] Create groups API service in frontend/src/services/groups.ts
- [x] T114 [P] [US2] Create batch deployment selection UI in frontend/src/components/deployment/BatchDeployment.tsx
- [x] T115 [P] [US2] Create multi-provider selector in frontend/src/components/deployment/ProviderSelector.tsx
- [x] T116 [P] [US2] Create parallel deployment status view in frontend/src/components/deployment/BatchDeploymentStatus.tsx

### Browser Verification for User Story 2 (Constitution Principle VI)

- [x] T117 [US2] Verify provider credential management in browser
- [x] T118 [US2] Verify repository groups management in browser
- [x] T119 [US2] Verify batch selection UI in browser
- [x] T120 [US2] Verify parallel deployment status updates in browser

**Checkpoint**: User Story 2 complete - batch deployment to multiple providers works

---

## Phase 5: User Story 3 - Infrastructure State Visibility (Priority: P3)

**Goal**: Provide unified dashboard showing all infrastructure across providers

**Independent Test**: Deploy to multiple providers, view unified dashboard, verify state sync

### Tests for User Story 3 (TDD - Write FIRST, ensure FAIL)

- [x] T121 [P] [US3] Unit test for state_service in backend/tests/unit/test_state_service.py
- [x] T122 [P] [US3] Unit test for drift detection in backend/tests/unit/test_drift_detection.py
- [x] T123 [P] [US3] Unit test for notification_service in backend/tests/unit/test_notification_service.py
- [x] T124 [P] [US3] Unit test for export_service in backend/tests/unit/test_export_service.py
- [x] T125 [P] [US3] Contract test for infrastructure/export endpoints in backend/tests/contract/test_infrastructure_contracts.py
- [x] T126 [P] [US3] Integration test for state sync in backend/tests/integration/test_state_sync.py
- [x] T127 [P] [US3] E2E test for infrastructure dashboard in frontend/tests/e2e/infrastructure-dashboard.spec.ts

### Backend Implementation for User Story 3

#### State Synchronization (FR-024, FR-028, FR-029)

- [x] T128 [US3] Implement state_service (provider state fetch, drift detection) in backend/src/services/state_service.py
- [x] T129 [US3] Implement state_sync_worker Celery task in backend/src/workers/state_sync_worker.py

#### State Export (FR-048)

- [x] T130 [US3] Implement export_service for infrastructure state backup/compliance in backend/src/services/export_service.py

#### Infrastructure API (FR-024, FR-048)

- [x] T131 [US3] Implement infrastructure router (dashboard, state, export) in backend/src/api/infrastructure.py

#### Notifications (FR-062, FR-063)

- [x] T132 [US3] Implement notification_service in backend/src/services/notification_service.py

### Frontend Implementation for User Story 3

- [x] T133 [P] [US3] Create infrastructure dashboard page in frontend/src/app/infrastructure/page.tsx
- [x] T134 [P] [US3] Create InfrastructureOverview component in frontend/src/components/infrastructure/InfrastructureOverview.tsx
- [x] T135 [P] [US3] Create ResourceCard component in frontend/src/components/infrastructure/ResourceCard.tsx
- [x] T136 [P] [US3] Create ExportButton component for state export in frontend/src/components/infrastructure/ExportButton.tsx
- [x] T137 [P] [US3] Create NotificationToast component in frontend/src/components/notifications/NotificationToast.tsx
- [x] T138 [P] [US3] Create notifications panel in frontend/src/components/notifications/NotificationsPanel.tsx

### Browser Verification for User Story 3 (Constitution Principle VI)

- [x] T139 [US3] Verify infrastructure dashboard rendering in browser
- [x] T140 [US3] Verify real-time state updates in browser
- [x] T141 [US3] Verify state export download in browser
- [x] T142 [US3] Verify notification toasts in browser

**Checkpoint**: User Story 3 complete - unified infrastructure visibility works

---

## Phase 6: User Story 4 - Automatic Redeployment on Push (Priority: P4)

**Goal**: Enable continuous deployment via GitHub webhooks

**Independent Test**: Push to main branch, verify automatic redeployment triggers

### Tests for User Story 4 (TDD - Write FIRST, ensure FAIL)

- [X] T143 [P] [US4] Unit test for webhook verification in backend/tests/unit/test_webhooks.py
- [X] T144 [P] [US4] Unit test for webhook signature verification in backend/tests/unit/test_webhook_signature.py
- [X] T145 [P] [US4] Integration test for webhook-triggered deployment in backend/tests/integration/test_webhook_deployment.py
- [X] T146 [P] [US4] E2E test for auto-redeploy journey in frontend/tests/e2e/auto-redeploy.spec.ts

### Backend Implementation for User Story 4

#### GitHub Webhooks (FR-036, FR-037)

- [X] T147 [US4] Implement webhooks router (push events) in backend/src/api/webhooks.py
- [X] T148 [US4] Extend deployment_worker for redeploy logic in backend/src/workers/deployment_worker.py

### Frontend Implementation for User Story 4

- [X] T149 [P] [US4] Add auto-deploy indicator to DeploymentCard in frontend/src/components/deployment/DeploymentCard.tsx
- [X] T150 [P] [US4] Create deployment timeline component in frontend/src/components/deployment/DeploymentTimeline.tsx

### Browser Verification for User Story 4 (Constitution Principle VI)

- [X] T151 [US4] Verify auto-deploy status indicators in browser

**Checkpoint**: User Story 4 complete - continuous deployment via GitHub push works

---

## Phase 7: User Story 5 - Deployment Rollback (Priority: P5)

**Goal**: Enable quick rollback to previous deployment versions

**Independent Test**: Deploy breaking change, rollback, verify previous version restored

### Tests for User Story 5 (TDD - Write FIRST, ensure FAIL)

- [X] T152 [P] [US5] Unit test for rollback logic in backend/tests/unit/test_rollback.py
- [X] T153 [P] [US5] Integration test for rollback flow in backend/tests/integration/test_rollback.py
- [X] T154 [P] [US5] E2E test for rollback journey in frontend/tests/e2e/rollback.spec.ts

### Backend Implementation for User Story 5

#### Rollback (FR-038, FR-039, FR-040, FR-041, FR-061)

- [X] T155 [US5] Implement deployment history tracking in backend/src/services/history_service.py
- [X] T156 [US5] Implement rollback endpoint in backend/src/api/deployments.py
- [X] T157 [US5] Implement cleanup_worker for 30-day history purge in backend/src/workers/cleanup_worker.py

### Frontend Implementation for User Story 5

- [X] T158 [P] [US5] Create deployment history view in frontend/src/components/deployment/DeploymentHistory.tsx
- [X] T159 [P] [US5] Create rollback confirmation dialog in frontend/src/components/deployment/RollbackDialog.tsx

### Browser Verification for User Story 5 (Constitution Principle VI)

- [X] T160 [US5] Verify deployment history UI in browser
- [X] T161 [US5] Verify rollback confirmation flow in browser

**Checkpoint**: User Story 5 complete - rollback functionality works

---

## Phase 8: User Story 6 - Deployment Teardown (Priority: P6)

**Goal**: Enable cleanup of unused infrastructure

**Independent Test**: Select deployments, teardown, verify resources removed

### Tests for User Story 6 (TDD - Write FIRST, ensure FAIL)

- [X] T162 [P] [US6] Unit test for teardown logic in backend/tests/unit/test_teardown.py
- [X] T163 [P] [US6] Integration test for teardown flow in backend/tests/integration/test_teardown.py
- [X] T164 [P] [US6] E2E test for teardown journey in frontend/tests/e2e/teardown.spec.ts

### Backend Implementation for User Story 6

#### Teardown (FR-042, FR-043, FR-044, FR-045)

- [X] T165 [US6] Implement teardown endpoint in backend/src/api/deployments.py
- [X] T166 [US6] Implement bulk teardown logic in backend/src/services/execution_service.py
- [X] T167 [US6] Extend deployment_worker for destroy operations in backend/src/workers/deployment_worker.py

### Frontend Implementation for User Story 6

- [X] T168 [P] [US6] Create teardown confirmation dialog in frontend/src/components/deployment/TeardownDialog.tsx
- [X] T169 [P] [US6] Create bulk selection UI for teardown in frontend/src/components/deployment/BulkActions.tsx

### Browser Verification for User Story 6 (Constitution Principle VI)

- [X] T170 [US6] Verify teardown confirmation dialog in browser
- [X] T171 [US6] Verify bulk teardown selection in browser

**Checkpoint**: User Story 6 complete - teardown functionality works

---

## Phase 9: Security Pipeline (Cross-Cutting)

**Purpose**: Implement DevSecOps security gates

### Tests for Security Pipeline

- [X] T172 [P] Unit test for gitleaks integration in backend/tests/unit/test_security/test_gitleaks.py
- [X] T173 [P] Unit test for trivy integration in backend/tests/unit/test_security/test_trivy.py
- [X] T174 [P] Unit test for checkov integration in backend/tests/unit/test_security/test_checkov.py
- [X] T175 [P] Unit test for OPA integration in backend/tests/unit/test_security/test_opa.py
- [X] T176 [P] Unit test for SBOM generation and storage in backend/tests/unit/test_security/test_sbom.py

### Security Implementation

- [X] T177 [P] Implement gitleaks wrapper in backend/src/security/gitleaks.py
- [X] T178 [P] Implement trivy wrapper in backend/src/security/trivy.py
- [X] T179 [P] Implement checkov wrapper in backend/src/security/checkov.py
- [X] T180 [P] Implement OPA wrapper in backend/src/security/opa.py
- [X] T181 [P] Implement SBOM generator (Syft) with S3 storage in backend/src/security/sbom.py
- [X] T182 [P] Implement sbom_service for storage and retrieval in backend/src/services/sbom_service.py
- [X] T183 Integrate security pipeline into execution_service in backend/src/services/security_pipeline.py
- [X] T184 Integration test for full security pipeline in backend/tests/integration/test_security_pipeline.py

---

## Phase 10: Polish & Cross-Cutting Concerns

**Purpose**: Improvements that affect multiple user stories

- [X] T185 [P] Create API documentation (OpenAPI) in backend/docs/openapi.yaml
- [X] T186 [P] Create README.md with setup instructions
- [X] T187 [P] Create environment variable documentation in docs/configuration.md
- [X] T188 Code cleanup and refactoring across all stories
- [X] T189 Performance optimization for dashboard loading (FR-030)
- [X] T190 Rate limiting implementation (FR-057) with specific thresholds (100 req/min for API, 10 req/min for deployments)
- [X] T191 [P] Add error boundary components to frontend
- [X] T192 [P] Create shared UI components library in frontend/src/components/ui/
- [X] T193 Run all E2E tests and fix any failures (UI verified via Chrome browser testing)
- [X] T194 Security audit and penetration testing (audit completed, CORS "*" fix applied)
- [X] T195 [P] Accessibility audit for WCAG 2.1 AA compliance (NFR-004 to NFR-008) - Added skip links, main landmarks, nav landmarks, proper heading hierarchy
- [X] T196 [P] Keyboard navigation testing for all interactive elements (Tab, Enter, Escape, Arrow keys) - All 8 focusable elements accessible via Tab

---

## Dependencies & Execution Order

### Phase Dependencies

```
Phase 1 (Setup) ──────────────────────────────────────────┐
                                                          │
Phase 2 (Foundational) ◄──────────────────────────────────┘
    │
    ├── Phase 3 (US1: First Deployment) ◄─── MVP COMPLETE
    │        │
    ├── Phase 4 (US2: Batch Deployment)
    │        │
    ├── Phase 5 (US3: Infrastructure Visibility)
    │        │
    ├── Phase 6 (US4: Auto-Redeploy)
    │        │
    ├── Phase 7 (US5: Rollback)
    │        │
    └── Phase 8 (US6: Teardown)
             │
Phase 9 (Security Pipeline) ◄── Can start after US1
             │
Phase 10 (Polish) ◄── After all user stories
```

### User Story Dependencies

| User Story | Can Start After | Dependencies on Other Stories |
|------------|-----------------|-------------------------------|
| US1 (P1) | Phase 2 complete | None - fully independent |
| US2 (P2) | Phase 2 complete | Builds on US1 patterns but independently testable |
| US3 (P3) | Phase 2 complete | Uses deployments from US1/US2 for display |
| US4 (P4) | Phase 2 complete | Extends US1 deployment flow |
| US5 (P5) | Phase 2 complete | Requires US1 deployment history |
| US6 (P6) | Phase 2 complete | Operates on US1/US2 deployments |

### Within Each User Story

1. Tests MUST be written and FAIL before implementation (TDD)
2. Backend models before services
3. Services before API endpoints
4. Backend complete before frontend
5. Frontend implementation before browser verification
6. Story checkpoint validation before next story

### Parallel Opportunities

**Phase 1 Setup (All [P] tasks can run in parallel)**:
- T002, T003, T004, T005, T006, T007, T008, T009

**Phase 2 Foundational**:
- T017-T026 (all models)
- T034-T038 (all frontend base)

**User Story Implementation**:
- All test tasks marked [P] within a story
- All frontend component tasks marked [P] within a story
- Different user stories can be worked on in parallel by different developers after Phase 2

---

## Parallel Example: User Story 1

```bash
# Launch all contract tests together (TDD - write first):
Task: T039 "Contract test for DeploymentIntent schema"
Task: T040 "Contract test for auth endpoints"
Task: T041 "Contract test for repository endpoints"
Task: T042 "Contract test for deployment endpoints"
Task: T043 "Contract test for quota endpoints"

# Launch all unit tests together:
Task: T044 "Unit test for analysis_service"
Task: T045 "Unit test for cognitive_service"
Task: T046 "Unit test for quota_service"
Task: T047 "Unit test for log_service"
Task: T048 "Unit test for DigitalOcean synthesizer"
Task: T049 "Unit test for docker_runtime"

# Launch all frontend components together:
Task: T073 through T088 (all marked [P])
```

## Parallel Example: User Story 2

```bash
# Launch all test tasks together (TDD - write first):
Task: T094 "Unit test for Cloudflare synthesizer"
Task: T095 "Unit test for provider_health_service"
Task: T096 "Contract test for providers endpoints"
Task: T097 "Unit test for batch deployment logic"
Task: T098 "Unit test for group_service"
Task: T099 "Contract test for groups endpoints"

# Launch all frontend components together:
Task: T110 through T116 (all marked [P])
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1: Setup (T001-T011)
2. Complete Phase 2: Foundational (T012-T038)
3. Complete Phase 3: User Story 1 (T039-T093)
4. **STOP and VALIDATE**: Deploy a Next.js app end-to-end
5. Ship MVP if ready

### Incremental Delivery

1. Setup + Foundational → Foundation ready
2. Add User Story 1 → Test independently → Deploy/Demo (MVP!)
3. Add User Story 2 → Batch deployment capability
4. Add User Story 3 → Infrastructure visibility
5. Add User Story 4 → Continuous deployment
6. Add User Story 5 → Rollback capability
7. Add User Story 6 → Cleanup capability
8. Add Security Pipeline → Production hardening
9. Polish → Final refinements

### Parallel Team Strategy

With 3 developers after Phase 2:
- Developer A: User Story 1 (P1) → User Story 4 (P4)
- Developer B: User Story 2 (P2) → User Story 5 (P5)
- Developer C: User Story 3 (P3) → User Story 6 (P6)

---

## Task Summary

| Phase | Task Range | Count | Story |
|-------|------------|-------|-------|
| Setup | T001-T011 | 11 | - |
| Foundational | T012-T038 | 27 | - |
| User Story 1 | T039-T093 | 55 | US1 |
| User Story 2 | T094-T120 | 27 | US2 |
| User Story 3 | T121-T142 | 22 | US3 |
| User Story 4 | T143-T151 | 9 | US4 |
| User Story 5 | T152-T161 | 10 | US5 |
| User Story 6 | T162-T171 | 10 | US6 |
| Security | T172-T184 | 13 | - |
| Polish | T185-T196 | 12 | - |
| **TOTAL** | | **196** | |

---

## Notes

- [P] tasks = different files, no dependencies
- [Story] label maps task to specific user story for traceability
- Each user story is independently completable and testable
- TDD is mandatory: tests MUST fail before implementing
- Commit after each task or logical group
- Stop at any checkpoint to validate story independently
- Browser verification required for all frontend work (Constitution VI)
