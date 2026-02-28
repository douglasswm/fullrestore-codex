# FullRestore Architecture Diagrams

This directory contains comprehensive Mermaid.js architecture diagrams for the FullRestore autonomous DevOps platform.

## Viewing Diagrams

These diagrams render natively on:
- **GitHub** - Automatic Mermaid rendering in markdown
- **VS Code** - Install the [Mermaid extension](https://marketplace.visualstudio.com/items?itemName=bierner.markdown-mermaid)
- **Mermaid Live** - Copy diagram code to [mermaid.live](https://mermaid.live)

## Diagram Index

### Architecture
| Diagram | Description |
|---------|-------------|
| [Four-Plane Model](./architecture/four-plane-model.md) | High-level system architecture showing Control, Cognitive, Synthesis, and Execution planes |
| [Component Overview](./architecture/component-overview.md) | Detailed view of all system components and their connections |
| [Data Flow](./architecture/data-flow.md) | End-to-end data flow from repository to deployed infrastructure |
| [Use Case Diagrams](./architecture/use-case-diagrams.md) | User interactions and system actors |
| [Sequence Diagrams](./architecture/sequence-diagrams.md) | Detailed interaction flows for key workflows |

### Security & SBOM
| Diagram | Description |
|---------|-------------|
| [Security Pipeline](./security/security-pipeline.md) | DevSecOps pipeline with Gitleaks, Trivy, Checkov, OPA, and Syft |
| [SBOM Lifecycle](./security/sbom-lifecycle.md) | Software Bill of Materials generation, storage, and retrieval |

### AI & Cognitive Plane
| Diagram | Description |
|---------|-------------|
| [Agent Architecture](./ai/agent-architecture.md) | Pydantic AI agents with BAML tools |
| [Intent Generation](./ai/intent-generation.md) | Detailed flow of DeploymentIntent generation |
| [Cognitive Plane](./ai/cognitive-plane.md) | Complete cognitive plane with all AI components |

### Context Lake UX (Frontend)
| Feature | Component | WebSocket Events |
|---------|-----------|------------------|
| Thought Trail | `ActionHistory` | `agent_status` (thought, tool_name, status) |
| AI Reasoning | `ApprovalCard` | `completed` (reasoning, warnings) |
| Security Badges | `ApprovalCard` | `completed` (validation_result) |
| Cost Breakdown | `ApprovalCard` | `completed` (cost_breakdown) |
| Health Checks | `DeploymentStatus` | `health_check` (status, latency, code) |
| Credential Collection | `CredentialCollectionCard` | `credential_required` (provider, fields) |
| Provider Pills | `ProviderSuggestionPills` | `provider_suggestions` (suggestions) |

## Theme

These diagrams use a custom theme inspired by [beautiful-mermaid](https://github.com/lukilabs/beautiful-mermaid) with a Tokyo Night color palette:

- **Background**: `#1a1b26` (deep blue-black)
- **Foreground**: `#c0caf5` (soft lavender)
- **Accent**: `#7aa2f7` (bright blue)
- **Muted**: `#565f89` (gray-blue)

See [themes/fullrestore-theme.css](./themes/fullrestore-theme.css) for the complete theme definition.

## Architecture Principles

All diagrams reflect FullRestore's constitutional principles:

1. **Determinism Over AI Guessing** - AI outputs Pydantic models only; no direct API calls
2. **Isolation & Security** - Infrastructure execution ONLY in ephemeral sandboxes
3. **Stateless API** - All state in PostgreSQL/S3, no in-memory state
4. **Unidirectional Flow** - Data flows forward through planes; no backward calls
5. **Test-Driven Development** - Tests before implementation

## Related Documentation

- [Architecture Overview](../../architecture/README.md) - Main architecture docs
- [Tech Stack](../../architecture/tech-stack.md) - Technology stack details
- [CLAUDE.md](../../../CLAUDE.md) - Development guidelines
