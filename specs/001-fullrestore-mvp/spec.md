# Feature Specification: FullRestore MVP - Natural Language to Infrastructure

**Feature Branch**: `001-fullrestore-mvp`
**Created**: 2025-12-20
**Status**: Draft
**Input**: User description: "Build FullRestore, an autonomous DevOps platform that enables developers to deploy multiple applications across repositories using natural language."

## Clarifications

### Session 2025-12-20

- Q: How should users provide their cloud provider credentials? → A: Users enter API tokens via secure in-app settings (encrypted storage)
- Q: What are the valid states a Deployment can be in? → A: Pending → Provisioning → Deploying → Live → Failed → Destroying → Destroyed
- Q: How long should deployment history be retained? → A: 30 days (standard retention, sufficient for most rollback needs)
- Q: How should users be notified of deployment events? → A: In-app notifications only (dashboard alerts, toast messages)
- Q: What should happen during cloud provider outages? → A: Fail immediately with clear provider status message, allow manual retry

## User Scenarios & Testing *(mandatory)*

### User Story 1 - First Deployment Success (Priority: P1)

As an indie developer with zero DevOps experience, I want to deploy my Next.js application to production using natural language so that I can focus on building features instead of learning infrastructure.

**Why this priority**: This is the core value proposition. If a non-technical user cannot successfully deploy their first app in under 5 minutes, the product fails its primary mission.

**Independent Test**: Can be fully tested by signing up, connecting a GitHub repository containing a Next.js app, and completing deployment to receive a live URL - delivers immediate production deployment value.

**Acceptance Scenarios**:

1. **Given** a new user with a GitHub account containing a Next.js repository, **When** they sign up and connect their repository, **Then** they see a dashboard showing their repository with detected project type "Next.js"

2. **Given** a user viewing their connected repository, **When** they select it for deployment and choose a cloud provider, **Then** they see a deployment intent diagram showing all resources to be provisioned

3. **Given** a user viewing a deployment intent, **When** they confirm deployment, **Then** the system provisions infrastructure and they receive a live URL within 5 minutes

4. **Given** a user with a completed deployment, **When** they view their dashboard, **Then** they see the deployment status, live URL, and infrastructure diagram

---

### User Story 2 - Multi-Repository Batch Deployment (Priority: P2)

As an agency developer managing multiple client projects, I want to deploy several repositories to different cloud providers in a single session so that I can efficiently manage diverse client infrastructure.

**Why this priority**: Scales the core value proposition to power users. Without multi-repo support, the product is limited to single-project developers.

**Independent Test**: Can be fully tested by connecting 5 repositories, selecting different cloud providers for each, and deploying all in one session - delivers batch deployment efficiency.

**Acceptance Scenarios**:

1. **Given** a user with 5 connected repositories, **When** they select all repositories for deployment, **Then** they can choose a cloud provider for each repository independently

2. **Given** a user with multiple repositories selected, **When** they configure different cloud providers (DigitalOcean for 3, Cloudflare for 2), **Then** each repository shows its own deployment intent diagram

3. **Given** a user ready to deploy multiple repositories, **When** they confirm batch deployment, **Then** deployments execute in parallel and they see real-time status for each

4. **Given** one deployment fails while others succeed, **When** the batch completes, **Then** successful deployments are live and the failed deployment shows clear error information without affecting others

---

### User Story 3 - Infrastructure State Visibility (Priority: P3)

As a startup founder with applications deployed across multiple cloud providers, I want a unified dashboard showing all my infrastructure so that I can understand what I have deployed, where it runs, and how components connect.

**Why this priority**: Addresses the "what do I have deployed?" problem. Essential for ongoing management but not required for initial deployment value.

**Independent Test**: Can be fully tested by deploying to multiple providers and viewing the unified infrastructure dashboard - delivers visibility and control.

**Acceptance Scenarios**:

1. **Given** a user with deployments across DigitalOcean and Cloudflare, **When** they view the infrastructure dashboard, **Then** they see all resources grouped by provider with status indicators

2. **Given** a user viewing the infrastructure overview, **When** they click on a specific project, **Then** they see a detailed architecture diagram showing all components and their relationships

3. **Given** a user viewing a project's infrastructure, **When** they view resource details, **Then** they see live URLs, resource specifications, health status, and last deployment time

4. **Given** actual cloud infrastructure changes, **When** the user refreshes the dashboard, **Then** the state syncs within 30 seconds and reflects the current cloud provider state

---

### User Story 4 - Automatic Redeployment on Push (Priority: P4)

As a developer actively iterating on my application, I want my deployments to automatically update when I push to my main branch so that I can maintain continuous deployment without manual intervention.

**Why this priority**: Critical for developer workflow but depends on initial deployment being successful first.

**Independent Test**: Can be fully tested by making a code change, pushing to main branch, and verifying the deployment updates automatically - delivers continuous deployment.

**Acceptance Scenarios**:

1. **Given** a user with an active deployment, **When** they push a commit to the main branch, **Then** the system automatically triggers a redeployment

2. **Given** an automatic redeployment is triggered, **When** the deployment completes, **Then** the user sees the updated deployment status and the live URL reflects the new code

3. **Given** an automatic redeployment fails, **When** the user views their dashboard, **Then** they see clear error information and the previous deployment remains live

---

### User Story 5 - Deployment Rollback (Priority: P5)

As a developer who deployed a breaking change, I want to rollback to a previous deployment version so that I can quickly restore service without manual intervention.

**Why this priority**: Essential for production reliability but depends on deployment history being established.

**Independent Test**: Can be fully tested by deploying a breaking change, initiating rollback, and verifying previous version is restored - delivers production safety net.

**Acceptance Scenarios**:

1. **Given** a user with multiple deployment versions in history, **When** they view deployment history, **Then** they see all previous deployments with timestamps and can identify which version to restore

2. **Given** a user viewing deployment history, **When** they select a previous version and confirm rollback, **Then** the system redeploys that version and the live URL reflects the restored code

3. **Given** a rollback is in progress, **When** the rollback completes, **Then** the user sees confirmation and the current deployment reflects the rolled-back version

---

### User Story 6 - Deployment Teardown (Priority: P6)

As a developer with test deployments I no longer need, I want to tear down individual deployments or bulk-remove multiple deployments so that I can clean up unused infrastructure.

**Why this priority**: Resource management is important but not critical for initial value delivery.

**Independent Test**: Can be fully tested by selecting deployments and confirming teardown, then verifying infrastructure is removed - delivers resource cleanup.

**Acceptance Scenarios**:

1. **Given** a user with active deployments, **When** they select a deployment and choose teardown, **Then** they see a confirmation dialog listing all resources that will be destroyed

2. **Given** a user confirms teardown, **When** the teardown completes, **Then** all associated infrastructure is removed and the deployment no longer appears in their dashboard

3. **Given** a user with multiple deployments, **When** they select multiple deployments for bulk teardown, **Then** all selected deployments are removed in parallel

---

### Edge Cases

- What happens when a repository has no detectable project type?
  - System displays "Unknown project type" and offers manual configuration options or suggests supported project types

- What happens when GitHub API rate limits are exceeded?
  - System queues requests and processes them when rate limits reset, showing estimated wait time to user

- What happens when cloud provider credentials become invalid during deployment?
  - System halts deployment safely, notifies user of credential issue, and provides guidance to reconnect provider

- What happens when cloud provider experiences an outage during deployment?
  - System fails the deployment immediately with clear provider status message, sets deployment to Failed state, and allows user to manually retry when provider recovers

- What happens when a user tries to deploy a private repository without proper permissions?
  - System shows clear error explaining the permission requirement and links to GitHub App installation settings

- What happens when infrastructure state differs from expected (drift)?
  - Dashboard indicates drift with warning, shows differences, and offers option to sync or reconcile

- What happens when the same repository is deployed to multiple providers simultaneously?
  - Each deployment is tracked independently with clear provider labels; user can manage each separately

- What happens when a user revokes GitHub App access mid-deployment?
  - Active deployments continue to completion (already have cloned code); future redeployments blocked with clear message to reinstall GitHub App

- What happens when GitHub webhook delivery fails?
  - GitHub retries delivery with exponential backoff for up to 3 days; system processes webhooks idempotently using delivery ID

- What happens when teardown fails midway?
  - System marks deployment as "Destroying (Partial)"; retains Terraform state for manual cleanup; provides destroy retry button

- What happens when rollback fails?
  - Previous version remains live; rollback attempt is logged with failure reason; user can retry or choose different version

- What happens when the repository is empty or has only non-code files?
  - System shows "No deployable code detected" with guidance on supported project types and file signatures

- What happens during simultaneous deployments to the same repository from different browser sessions?
  - First deployment to reach "Provisioning" state wins; concurrent attempts receive error "Deployment already in progress"

## Requirements *(mandatory)*

### Functional Requirements

#### Authentication & Onboarding
- **FR-001**: System MUST allow users to sign up and sign in using their GitHub account
- **FR-002**: System MUST present the FullRestore GitHub App for installation on user-selected repositories (required permissions: Contents read, Metadata read, Webhooks write)
- **FR-003**: System MUST display a dashboard listing all connected repositories after GitHub App installation

#### Repository Analysis
- **FR-004**: System MUST detect project type from file signatures (package.json for Node.js, go.mod for Go, requirements.txt for Python, Dockerfile for containers, etc.)
- **FR-005**: System MUST identify environment variables referenced in code and prompt user for values
- **FR-006**: System MUST recommend optimal cloud provider based on detected project characteristics
- **FR-007**: System MUST support analyzing multiple repositories concurrently
- **FR-008**: System MUST complete repository analysis within 30 seconds for typical projects (≤10,000 files, ≤500MB total size, ≤100 direct dependencies)
- **FR-009**: System MUST never require users to write infrastructure code

#### Deployment Intent & Visualization
- **FR-010**: System MUST generate a deployment intent summary before any infrastructure provisioning
- **FR-011**: System MUST display deployment intent as an ASCII architecture diagram showing all resources, connections, and expected URLs
- **FR-012**: System MUST render diagrams within 500 milliseconds
- **FR-013**: System MUST allow users to adjust deployment parameters (environment variables, region, scaling tier: basic/professional/production with defined resource allocations) before confirmation
- **FR-014**: System MUST require explicit user confirmation before provisioning any infrastructure

#### Multi-Repository Management
- **FR-015**: Users MUST be able to connect unlimited repositories from their GitHub account (soft limit: 1,000 repos per user; contact support to increase)
- **FR-016**: Users MUST be able to deploy multiple repositories simultaneously
- **FR-017**: Each repository MUST maintain independent deployment state and history
- **FR-018**: Users MUST be able to filter, search, and organize repositories in the dashboard
- **FR-019**: Users MUST be able to group related repositories by project or client

#### Cloud Provider Integration
- **FR-020**: System MUST support DigitalOcean App Platform for containerized applications, APIs, and backend services
- **FR-021**: System MUST support Cloudflare Pages/Workers for static sites, SPAs, and edge functions
- **FR-022**: Users MUST be able to choose their preferred cloud provider per repository
- **FR-023**: Users MUST be able to set a default provider preference for new repositories

#### Infrastructure State Dashboard
- **FR-024**: System MUST provide a real-time unified dashboard showing all deployed infrastructure across all cloud providers
- **FR-025**: Dashboard MUST aggregate resources and group by provider, repository, and resource type
- **FR-026**: Dashboard MUST display resource health, status, uptime, and last deployment time
- **FR-027**: Dashboard MUST display architecture diagrams for each deployed project
- **FR-028**: System MUST sync infrastructure state with actual cloud provider state within 30 seconds
- **FR-029**: System MUST detect and alert on drift between expected and actual state
- **FR-030**: Dashboard MUST load within 1 second regardless of repository count

#### Deployment Execution
- **FR-031**: System MUST provision infrastructure and deploy applications based on confirmed deployment intent
- **FR-032**: System MUST execute parallel deployments where dependencies allow
- **FR-033**: System MUST provide real-time deployment status updates with less than 2 second latency
- **FR-062**: System MUST display in-app notifications (dashboard alerts, toast messages) for deployment events (success, failure, drift detected)
- **FR-063**: Users MUST be able to view notification history in the dashboard
- **FR-034**: System MUST provide live URLs upon successful deployment completion
- **FR-035**: System MUST handle partial success (some repos deploy, others fail with clear reporting)

#### Continuous Deployment
- **FR-036**: System MUST trigger automatic redeployment when users push to the main branch
- **FR-037**: System MUST preserve previous deployment for rollback if redeployment fails

#### Deployment History & Rollback
- **FR-038**: System MUST preserve all deployment history per repository with timestamps for 30 days
- **FR-061**: System MUST automatically purge deployment history older than 30 days
- **FR-039**: Users MUST be able to view what was deployed, when, and to which provider
- **FR-040**: Users MUST be able to rollback to any previous deployment version
- **FR-041**: Previous deployment states MUST be restorable without data loss

#### Deployment Teardown
- **FR-042**: Users MUST be able to tear down individual deployments
- **FR-043**: Users MUST be able to bulk-remove multiple deployments simultaneously
- **FR-044**: System MUST show confirmation with list of resources before teardown
- **FR-045**: System MUST remove all associated infrastructure on teardown confirmation

#### State & Export
- **FR-046**: Users MUST be able to view deployment logs per repository
- **FR-047**: Infrastructure state MUST never be lost or corrupted
- **FR-048**: Users MUST be able to export infrastructure state for backup or compliance
- **FR-049**: Cross-repository deployment events MUST be viewable in a unified timeline

#### Multi-Tenancy & Security
- **FR-050**: Each user's deployments MUST be completely isolated from other users
- **FR-051**: Users MUST NOT be able to see or access other users' repositories, deployments, or logs
- **FR-052**: Resource quotas MUST be enforceable per user
- **FR-053**: User credentials and tokens MUST never be logged or exposed
- **FR-054**: Cloud provider credentials MUST be stored securely with encryption at rest
- **FR-059**: Users MUST be able to add, update, and revoke cloud provider API tokens via in-app settings
- **FR-060**: System MUST validate API tokens before accepting them (verify provider connectivity)

#### Reliability
- **FR-055**: Deployment failures MUST NOT leave infrastructure in an inconsistent state
- **FR-056**: Failure in one repository deployment MUST NOT affect other repository deployments
- **FR-057**: System MUST handle GitHub API rate limits gracefully with queuing
- **FR-058**: System MUST retry transient failures with exponential backoff (initial delay 1s, max 5 retries, max delay 30s)
- **FR-064**: System MUST detect cloud provider outages and fail deployments immediately with clear status message
- **FR-065**: Users MUST be able to manually retry failed deployments caused by provider outages

### Non-Functional Requirements

#### API Rate Limiting
- **NFR-001**: API endpoints MUST enforce rate limits: 100 requests/minute for general API, 10 requests/minute for deployment triggers, 5 requests/minute for analysis triggers
- **NFR-002**: Rate limit responses MUST include `Retry-After` header with seconds until reset
- **NFR-003**: Rate limit errors MUST return HTTP 429 with clear message indicating limit type and reset time

#### Accessibility
- **NFR-004**: Dashboard and all interactive elements MUST be keyboard navigable (Tab, Enter, Escape, Arrow keys)
- **NFR-005**: All form inputs MUST have associated labels and ARIA attributes for screen readers
- **NFR-006**: Color contrast MUST meet WCAG 2.1 AA standards (4.5:1 for normal text, 3:1 for large text)
- **NFR-007**: Deployment status changes MUST be announced via ARIA live regions for screen reader users
- **NFR-008**: ASCII diagrams MUST have text alternatives describing the infrastructure topology

#### Error Messages
- **NFR-009**: Error messages MUST include: error code, human-readable description, affected resource, and suggested resolution action
- **NFR-010**: Deployment failure messages MUST specify: which step failed, last successful step, and whether retry is recommended

#### WebSocket Behavior
- **NFR-011**: WebSocket connections MUST send heartbeat every 30 seconds; client disconnect after 90 seconds of no heartbeat
- **NFR-012**: WebSocket reconnection MUST use exponential backoff (1s, 2s, 4s, 8s, max 30s)

### Key Entities

- **User**: A person who signs up via GitHub OAuth; owns repositories and deployments; has provider preferences and resource quotas
- **Repository**: A GitHub repository connected via the GitHub App; has detected project type, environment variables, and deployment history
- **Deployment**: A provisioned infrastructure instance for a repository; has status (Pending → Provisioning → Deploying → Live → Failed → Destroying → Destroyed), live URL, cloud provider, version history, and resource specifications
  - **Status Transitions**:
    - Pending → Provisioning (triggered by user confirm)
    - Provisioning → Deploying (Terraform init complete)
    - Deploying → Live (Terraform apply success)
    - Deploying → Failed (Terraform apply error)
    - Live → Destroying (user teardown)
    - Destroying → Destroyed (Terraform destroy success)
    - Any → Failed (timeout, provider outage, security gate block)
- **Deployment Intent**: A proposed deployment configuration awaiting user confirmation; includes resources, diagram, parameters, and expected URLs
- **Infrastructure State**: The current state of all deployed resources for a user; synced with cloud providers and supports drift detection
- **Cloud Provider**: An integrated hosting platform (DigitalOcean, Cloudflare); has credentials, supported project types, and resource definitions
- **Repository Group**: A user-defined collection of related repositories; supports organization by project or client

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A user with zero DevOps experience can deploy a Next.js app to production in under 5 minutes from signup
- **SC-002**: A user can deploy 5 different repositories to 2 different cloud providers in a single session
- **SC-003**: Users can understand proposed infrastructure from the deployment intent diagram before confirming deployment
- **SC-004**: Users can view all their infrastructure across all providers in a single unified dashboard
- **SC-005**: Subsequent deployments on git push complete automatically without user intervention
- **SC-006**: Users can understand what was deployed, where, and why from the deployment summary
- **SC-007**: System achieves 99% deployment success rate for supported project types
- **SC-008**: Failure in one deployment does not cascade to affect other deployments
- **SC-009**: Infrastructure state dashboard accurately reflects actual cloud provider state within 30 seconds of changes
- **SC-010**: Repository analysis completes within 30 seconds for typical projects
- **SC-011**: Parallel repository analysis scales efficiently (10 repos analyzed in under 2 minutes)
- **SC-012**: Dashboard loads within 1 second regardless of number of connected repositories
- **SC-013**: Deployment status updates appear in real-time with less than 2 second latency
- **SC-014**: Infrastructure diagrams render within 500 milliseconds

## Assumptions

- Users have GitHub accounts and their applications are hosted in GitHub repositories
- Users have or will create accounts with supported cloud providers (DigitalOcean, Cloudflare)
- Supported project types for MVP: Node.js/Next.js, static sites, Python applications, Go applications, Dockerized applications
- Authentication uses GitHub OAuth as the sole sign-in method for MVP
- ASCII diagrams are sufficient for deployment visualization in MVP (graphical diagrams in future phase)
- Custom domains are out of scope for MVP; users receive provider-generated URLs
- Database provisioning beyond provider-managed add-ons is out of scope for MVP

## Out of Scope (MVP)

- Custom domains (users use provided URLs initially)
- Multi-region deployments within a single provider
- Database provisioning and management beyond provider-managed add-ons
- Kubernetes deployments
- Cost tracking and optimization recommendations
- Team collaboration and shared workspaces
- AWS, GCP, and Azure support (Phase 2)
- Graphical diagram rendering (ASCII diagrams only for MVP)
- Provider migration (moving deployment from one provider to another)
