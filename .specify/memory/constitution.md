<!--
SYNC IMPACT REPORT
==================
Version change: 1.2.0 → 2.0.0
Bump rationale: Major architecture shift - AI now generates Terraform directly (MAJOR)

Replaced sections:
- Principle I: "Determinism Over AI Guessing" → "AI-Assisted Compliance"
- Principle IV: "Unidirectional Data Flow" → "Context Lake Architecture"

Modified sections:
- Enforcement Rules: Removed "AI making direct API calls" blocker, added Context Lake and GitOps blockers
- Constitution Checks: Updated to reflect new architecture

Key changes:
- AI acts as Senior DevOps Assistant generating Terraform/OpenTofu directly
- Context Lake provides grounding (provider schemas, repo analysis, history, policies)
- Generated infrastructure MUST be committed to user's repository (GitOps)
- Security scanning (checkov/trivy/tfsec) validates all generated code
- Synthesizer-based approach deprecated in favor of grounded LLM generation

ICP repositioning:
- FROM: "Developers with zero DevOps knowledge who want magic deployments"
- TO: "Developers who want an AI senior DevOps engineer to help them deploy securely"

Templates requiring updates:
- .specify/templates/plan-template.md: Update Constitution Check table for new principles
- .specify/templates/tasks-template.md: Update plane references to Context Lake architecture

Follow-up TODOs:
- Implement Context Lake module (provider_schemas, deployment_history, security_policies)
- Create Terraform generation agent to replace intent agent + synthesizers
- Add GitOps PR creation service
- Deprecate synthesizer code
-->

# fullrestore.ai Constitution

## Core Principles

### I. AI-Assisted Compliance

The AI acts as a Senior DevOps Assistant, generating Terraform/OpenTofu directly while ensuring
secure, compliant deployments through Context Lake grounding.

**Context Lake Requirements** - AI MUST be grounded by:
- Provider schemas from Terraform Registry (exact API definitions)
- Repository analysis (project type, dependencies, environment variables)
- Deployment history (successful patterns, learned preferences)
- Security policies (organizational compliance requirements)

**Generation Requirements**:
- AI MUST generate valid Terraform/OpenTofu that passes `terraform validate`
- AI MUST explain infrastructure decisions for transparency
- Generated code MUST pass security scanning (checkov/trivy/tfsec)
- Critical security findings MUST block deployment

**GitOps Requirements**:
- Generated infrastructure MUST be committed to user's repository
- User owns and can extend the infrastructure code
- Full transparency - no hidden infrastructure

**Rationale**: Direct Terraform generation scales to any cloud provider without maintaining
thousands of lines of synthesizer code. Context Lake grounding prevents hallucinations by
providing real API schemas and organizational context. The developer reviews and owns
the infrastructure code, supported by an AI senior DevOps assistant.

### II. Isolation & Security

Infrastructure execution happens ONLY in ephemeral, isolated sandboxes. Tenant isolation
is non-negotiable.

- `tofu apply` MUST execute ONLY in ephemeral containers (Docker/Firecracker)
- Execution plane MUST be completely separated from API server
- No cross-tenant data leakage is permitted under any circumstances
- Sandbox environments MUST be destroyed after each execution
- Credentials MUST NOT persist in execution environment beyond job lifetime

**Rationale**: Autonomous infrastructure changes carry significant blast radius risk.
Isolation ensures that a compromised or buggy execution cannot affect other tenants
or the control plane.

### III. Stateless API Design

The API layer remains stateless; all persistence is delegated to external stores.

- API servers MUST NOT maintain in-memory state between requests
- All metadata MUST be persisted to PostgreSQL
- Terraform state and plans MUST be stored in S3-compatible storage
- Horizontal scaling MUST work without session affinity
- Any API server instance MUST be able to handle any request

**Rationale**: Stateless design enables horizontal scaling, simplifies failover, and
eliminates a class of bugs related to stale or inconsistent in-memory state.

### IV. Context Lake Architecture

Data flows through a grounded generation pipeline: Context → Generation → Validation → GitOps → Execution.

**Context Lake** (feeds Generation):
- Provider schemas from Terraform Registry
- Repository analysis (ingestion)
- Deployment history
- Security policies

**Generation Plane** (AI Agent):
- Receives grounded context from Context Lake
- Generates Terraform/OpenTofu directly
- Outputs infrastructure code + reasoning

**Validation Pipeline**:
- `terraform validate` (syntax)
- Security scanning (checkov/trivy/tfsec)
- `terraform plan` (change preview)

**GitOps Plane**:
- Creates PR in user's repository
- Infrastructure code committed to `infra/` directory
- User approval required before execution

**Execution Plane** (unchanged):
- `tofu apply` in ephemeral sandbox
- Complete isolation per execution
- Credentials scoped to job lifetime

**Flow Diagram**:
```
Context Lake ──┐
               ├──► Generation ──► Validation ──► GitOps ──► Execution
User Request ──┘        │              │            │           │
                   (AI Agent)    (Security)    (User PR)   (Sandbox)
```

**Rationale**: Context Lake grounding replaces schema constraints as the hallucination
prevention mechanism. The AI generates infrastructure with full knowledge of real
provider APIs, organizational policies, and historical patterns.

### V. Documentation Separation of Concerns

Documentation follows strict separation between WHAT/WHY (spec.md) and HOW (plan.md).

**spec.md - Product Perspective (What & Why)**:
- MUST remain technology-agnostic
- MUST NOT contain implementation details (frameworks, libraries, architecture patterns)
- MUST NOT use technical terminology except domain terms
- Focus: User Stories, Requirements, Success Criteria
- Question: "What should the system do and why?"
- Target audience: Product Owner, Stakeholders, Domain Experts

**plan.md - Engineering Perspective (How)**:
- MUST contain ALL technical details and implementation decisions
- MUST specify frameworks, libraries, architecture patterns
- MUST define Technical Context (Language, Dependencies, Storage, Testing)
- MUST document Constitution Checks and Complexity Tracking
- Question: "How do we implement the requirements from spec.md?"
- Target audience: Developers, Tech Leads, Code Reviewers

**Rationale**: Clear separation prevents mixing of business requirements and technical
decisions. spec.md remains maintainable even when tech stack changes. Product discussions
focus on user value instead of implementation.

### VI. Test-Driven Development

All code MUST be developed using Test-Driven Development (TDD). Tests are written first,
verified to fail, then implementation makes them pass.

**Backend & API Development**:
- Tests MUST be written BEFORE implementation code
- Tests MUST fail initially (Red phase) before writing implementation
- Implementation MUST be minimal to pass tests (Green phase)
- Refactoring follows only after tests pass (Refactor phase)
- Contract tests MUST verify API boundaries
- Integration tests MUST cover cross-service communication

**Frontend Development & Verification**:
- Component tests MUST be written before component implementation
- E2E tests MUST cover critical user journeys
- ALL browser verification MUST be done using Playwright automated tests
- Manual browser testing is NOT acceptable - Playwright tests are the source of truth

**Browser Verification Requirements**:
- Playwright tests MUST verify all frontend functionality
- Tests MUST run automatically as part of the verification process
- Visual regression, interaction, and user flow tests MUST be automated
- Browser verification tasks are complete ONLY when Playwright tests pass
- No feature is considered "verified" without passing Playwright tests

**Test Categories**:
- **Unit Tests**: Isolated logic, no external dependencies
- **Contract Tests**: API boundary verification
- **Integration Tests**: Cross-component and cross-service flows
- **E2E Tests (Playwright)**: Full user journey validation in browser - REQUIRED for all frontend work

**Rationale**: TDD ensures code correctness from the start, prevents regressions, and
creates living documentation. Playwright automation ensures consistent, repeatable
browser verification that can be run in CI/CD pipelines and doesn't depend on manual
testing which is error-prone and non-reproducible.

## Enforcement Rules

Violations of constitutional principles are blockers for merge.

- Technical details in spec.md: **BLOCKER**
- AI generation without Context Lake grounding: **BLOCKER**
- Generated Terraform failing security scan (critical findings): **BLOCKER**
- Infrastructure changes without GitOps commit: **BLOCKER**
- Infrastructure execution outside sandbox: **BLOCKER**
- Cross-tenant data access: **BLOCKER**
- Stateful API endpoints: **BLOCKER**
- Implementation code written before tests: **BLOCKER**
- Frontend changes without passing Playwright tests: **BLOCKER**
- Manual browser verification instead of Playwright automation: **BLOCKER**

All "HOW" discussions belong in plan.md or code comments, never in spec.md.

Constitution Checks in plan.md MUST validate:
1. No technology references in corresponding spec.md
2. AI generation grounded by Context Lake (provider schemas, repo analysis, policies)
3. Execution isolation is maintained
4. Generated Terraform committed to user repository (GitOps)
5. Security scan passes before deployment
6. API endpoints are stateless
7. Tests written before implementation (TDD Red-Green-Refactor)
8. Browser verification done via Playwright automated tests (no manual testing)

## Governance

This constitution supersedes all other development practices. Amendments require:

1. **Proposal**: Document the proposed change with rationale
2. **Review**: Technical review by at least two maintainers
3. **Migration Plan**: For breaking changes, document migration path
4. **Version Bump**: Follow semantic versioning (MAJOR.MINOR.PATCH)
   - MAJOR: Principle removal or backward-incompatible redefinition
   - MINOR: New principle or materially expanded guidance
   - PATCH: Clarifications, wording, typo fixes

**Compliance Review**:
- All PRs MUST pass Constitution Check in plan.md
- Code reviews MUST verify principle compliance
- Complexity violations MUST be justified in Complexity Tracking section

**Version**: 2.0.0 | **Ratified**: 2025-12-20 | **Last Amended**: 2026-02-05
