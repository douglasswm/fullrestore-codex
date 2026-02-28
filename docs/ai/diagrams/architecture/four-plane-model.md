# Four-Plane Architecture Model

FullRestore implements a strict four-plane architecture with unidirectional data flow. This ensures deterministic behavior, security isolation, and clear separation of concerns.

## High-Level Overview

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26', 'background': '#1a1b26', 'mainBkg': '#24283b', 'nodeBorder': '#414868', 'clusterBkg': '#1a1b26', 'clusterBorder': '#414868', 'titleColor': '#c0caf5', 'edgeLabelBackground': '#1a1b26'}}}%%
flowchart LR
    subgraph Control["Control Plane"]
        direction TB
        API["FastAPI<br/>REST + WebSocket"]
        Queue["Celery<br/>Task Queue"]
    end

    subgraph Cognitive["Cognitive Plane"]
        direction TB
        Agents["Pydantic AI<br/>Agents"]
        BAML["BAML<br/>Structured Extraction"]
        Claude["Claude API"]
    end

    subgraph Synthesis["Synthesis Plane"]
        direction TB
        Factory["Synthesizer<br/>Factory"]
        Synth["Provider<br/>Synthesizers"]
        TF["Terraform<br/>JSON"]
    end

    subgraph Execution["Execution Plane"]
        direction TB
        Security["Security<br/>Pipeline"]
        Sandbox["Docker /<br/>Firecracker"]
        Tofu["OpenTofu<br/>Executor"]
    end

    Control -->|"AnalysisResult"| Cognitive
    Cognitive -->|"DeploymentIntent"| Synthesis
    Synthesis -->|"TerraformOutput"| Execution

    style Control fill:#24283b,stroke:#7aa2f7,color:#c0caf5
    style Cognitive fill:#24283b,stroke:#bb9af7,color:#c0caf5
    style Synthesis fill:#24283b,stroke:#9ece6a,color:#c0caf5
    style Execution fill:#24283b,stroke:#e0af68,color:#c0caf5
```

## Plane Descriptions

### Control Plane (Blue)

The entry point for all user interactions and external events.

**Components:**
- **FastAPI** - REST API and WebSocket endpoints
- **Celery** - Async task queue with dedicated queues

**Responsibilities:**
- JWT authentication and authorization
- Request validation and quota checking
- Task scheduling and orchestration
- WebSocket event distribution
- Webhook processing (GitHub, Atlantis)

**Data Output:** `AnalysisResult` - Repository metadata, project type, detected env vars

---

### Cognitive Plane (Purple)

AI-powered analysis and intent generation using Pydantic AI agents with BAML tools.

**Components:**
- **Pydantic AI Agents** - Intent, Refinement, Deployment
- **BAML Tools** - Structured extraction functions
- **Claude API** - LLM backend (Sonnet for generation, Haiku for validation)

**Responsibilities:**
- Code analysis and project detection
- Environment variable extraction
- DeploymentIntent generation
- Configuration validation
- Cost estimation

**Data Output:** `DeploymentIntent` - Complete deployment specification (Pydantic model)

---

### Synthesis Plane (Green)

Deterministic transformation of AI-generated intent into infrastructure code.

**Components:**
- **Synthesizer Factory** - Provider selection
- **Provider Synthesizers** - DigitalOcean, Cloudflare, AWS, etc.
- **Terraform Generator** - HCL/JSON code generation

**Responsibilities:**
- Provider-specific Terraform generation
- Variable and output file creation
- Backend configuration (S3 state)
- Cost estimation refinement

**Data Output:** `TerraformOutput` - main.tf, variables.tf, outputs.tf, terraform.tfvars

---

### Execution Plane (Orange)

Secure, isolated infrastructure provisioning.

**Components:**
- **Security Pipeline** - Gitleaks, Trivy, Checkov, OPA, Syft
- **Docker Sandbox** (dev) / **Firecracker microVM** (prod)
- **OpenTofu Executor** - init, plan, apply, destroy

**Responsibilities:**
- Security scanning and policy enforcement
- Ephemeral execution environment
- Terraform state management
- Log streaming and output capture

**Data Output:** `SandboxResult` - live_url, outputs, state_key

## Detailed Flow

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
flowchart TB
    subgraph Input["User Input"]
        User["Developer"]
        GH["GitHub Webhook"]
    end

    subgraph Control["Control Plane"]
        API["FastAPI"]
        JWT["JWT Auth"]
        Celery["Celery Queue"]
    end

    subgraph Cognitive["Cognitive Plane"]
        Analysis["Analysis Service"]
        Intent["Intent Agent"]
        BAML["BAML Tools"]
    end

    subgraph Synthesis["Synthesis Plane"]
        SynthFactory["Synthesizer Factory"]
        DOSynth["DigitalOcean"]
        CFSynth["Cloudflare"]
    end

    subgraph Execution["Execution Plane"]
        SecPipe["Security Pipeline"]
        Sandbox["Sandbox"]
        Tofu["OpenTofu"]
    end

    subgraph Storage["Data Layer"]
        PG[("PostgreSQL")]
        Redis[("Redis")]
        S3[("S3/MinIO")]
    end

    subgraph Output["Output"]
        URL["Live URL"]
        Logs["Logs"]
        State["TF State"]
    end

    User -->|"POST /deployments"| API
    GH -->|"push event"| API
    API --> JWT
    JWT --> Celery

    Celery --> Analysis
    Analysis --> Intent
    Intent --> BAML

    BAML -->|"DeploymentIntent"| SynthFactory
    SynthFactory --> DOSynth
    SynthFactory --> CFSynth

    DOSynth -->|"TerraformOutput"| SecPipe
    CFSynth -->|"TerraformOutput"| SecPipe

    SecPipe --> Sandbox
    Sandbox --> Tofu

    Tofu --> URL
    Sandbox --> Logs
    Tofu --> State

    Control -.-> PG
    Control -.-> Redis
    Execution -.-> S3

    style Control fill:#24283b,stroke:#7aa2f7
    style Cognitive fill:#24283b,stroke:#bb9af7
    style Synthesis fill:#24283b,stroke:#9ece6a
    style Execution fill:#24283b,stroke:#e0af68
```

## Key Constraints

### Unidirectional Data Flow

```
Control → Cognitive → Synthesis → Execution
    ↓         ↓           ↓          ↓
   User    Claude     Terraform   Cloud API
```

**Rules:**
- No plane may call back to an upstream plane
- Each plane produces typed output consumed by the next
- Side effects only in Control (writes) and Execution (cloud APIs)

### Mode Enforcement

| Mode | Control | Cognitive | Synthesis | Execution |
|------|---------|-----------|-----------|-----------|
| **PLAN** | Read | Read | Generate | Plan only |
| **APPLY** | Read/Write | Read | Generate | Plan + Apply |

### Constitutional Principles

1. **AI outputs Pydantic models only** - No direct API calls from Cognitive Plane
2. **Execution in sandboxes only** - Never on host system
3. **State in storage only** - PostgreSQL, Redis, S3; no in-memory state
4. **Forward flow only** - Strict unidirectional data movement

## Related Diagrams

- [Component Overview](./component-overview.md) - Detailed component diagram
- [Data Flow](./data-flow.md) - End-to-end data transformation
- [Security Pipeline](../security/security-pipeline.md) - Execution plane security
- [Agent Architecture](../ai/agent-architecture.md) - Cognitive plane details
