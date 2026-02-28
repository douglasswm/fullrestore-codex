# FullRestore Architecture Documentation

This directory contains comprehensive architecture documentation for the FullRestore autonomous DevOps platform.

## Table of Contents

### Overview
- [System Overview](./overview.md) - High-level architecture and Four-Plane Model

### Architecture Diagrams
- [Logical Architecture](./logical-architecture.md) - Component relationships and data flow
- [Physical Architecture](./physical-architecture.md) - Deployment topology (dev & prod)
- [Data Flow](./data-flow.md) - How data moves through the system

### UML Diagrams
- [Class Diagrams](./class-diagrams.md) - Models, services, and their relationships
- [Sequence Diagrams](./sequence-diagrams.md) - Key workflow interactions
- [Use Case Diagrams](./use-case-diagrams.md) - User interactions and system actors
- [Entity-Relationship Diagram](./erd.md) - Database schema and relationships

### Reference
- [API Reference](./api-reference.md) - REST API endpoints summary
- [Tech Stack](./tech-stack.md) - Complete technology stack details

## Quick Navigation

| I want to understand... | Read this |
|------------------------|-----------|
| How the system works at a high level | [System Overview](./overview.md) |
| How components interact | [Logical Architecture](./logical-architecture.md) |
| How deployment works | [Sequence Diagrams](./sequence-diagrams.md) |
| The database schema | [ERD](./erd.md) |
| What APIs are available | [API Reference](./api-reference.md) |
| How to deploy the system | [Physical Architecture](./physical-architecture.md) |

## Architecture Principles

FullRestore follows these constitutional principles:

1. **Determinism Over AI Guessing** - AI outputs structured Pydantic models only; no direct API calls from AI
2. **Isolation & Security** - Infrastructure execution ONLY in ephemeral sandboxes
3. **Stateless API** - All state in PostgreSQL/S3, no in-memory state
4. **Unidirectional Flow** - Data flows forward through planes; no backward data flow
5. **Test-Driven Development** - Tests before implementation
6. **Human-in-the-Loop** - Approval required before infrastructure changes; rejection triggers regeneration

## Context Lake UX (Pulumi Neo-Inspired)

The frontend implements enhanced UX patterns for deployment workflows:

| Feature | Component | Description |
|---------|-----------|-------------|
| Thought Trail | `ActionHistory` | AI reasoning displayed with "X tool calls, Y thoughts" |
| AI Reasoning | `ApprovalCard` | Explanation before approval decisions |
| Security Badges | `ApprovalCard` | Visual passed/warning/failed indicators |
| Cost Breakdown | `ApprovalCard` | Per-resource cost table |
| Rejection Flow | `ApprovalCard` | Request changes, regenerate with feedback |
| GitOps Workflow | `ApprovalCard`, `LinkedPRsSidebar` | PR-based infrastructure changes |
| Health Checks | `DeploymentStatus` | Verify app responds after provisioning |
| Credential Collection | `CredentialCollectionCard` | In-conversation credential entry |
| Provider Pills | `ProviderSuggestionPills` | Clickable provider suggestions |

## Diagram Format

All diagrams in this documentation use [Mermaid](https://mermaid.js.org/) syntax, which renders natively on GitHub. No external tools or images are required.

To view diagrams locally, you can use:
- GitHub's built-in Mermaid rendering (just push to GitHub)
- VS Code with Mermaid extension
- [Mermaid Live Editor](https://mermaid.live/)
