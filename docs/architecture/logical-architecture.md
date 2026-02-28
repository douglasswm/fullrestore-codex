# Logical Architecture

This document describes the logical organization of FullRestore's components and their relationships.

## System Context

```mermaid
C4Context
    title System Context Diagram

    Person(user, "Developer", "Deploys applications via natural language")
    System(fullrestore, "FullRestore", "Autonomous DevOps Platform")

    System_Ext(github, "GitHub", "Source code hosting")
    System_Ext(claude, "Claude AI", "Code analysis & intent generation")
    System_Ext(digitalocean, "DigitalOcean", "Cloud infrastructure")
    System_Ext(cloudflare, "Cloudflare", "Edge deployment")

    Rel(user, fullrestore, "Deploys via", "HTTPS/WebSocket")
    Rel(fullrestore, github, "Reads repos", "GitHub API")
    Rel(fullrestore, claude, "Analyzes code", "Claude API")
    Rel(fullrestore, digitalocean, "Provisions", "Terraform")
    Rel(fullrestore, cloudflare, "Provisions", "Terraform")
```

## Component Overview

```mermaid
flowchart TB
    subgraph Frontend["Frontend (Next.js)"]
        UI[React Components]
        Stores[Zustand Stores]
        Services[API Services]
        WS[WebSocket Client]
    end

    subgraph Backend["Backend (FastAPI)"]
        subgraph API["API Layer"]
            Auth[Auth Router]
            Deploy[Deployments Router]
            Repo[Repositories Router]
            Infra[Infrastructure Router]
            Webhook[Webhooks Router]
        end

        subgraph ServicesLayer["Services Layer"]
            AnalysisSvc[Analysis Service]
            CognitiveSvc[Cognitive Service]
            ExecutionSvc[Execution Service]
            GitHubSvc[GitHub Service]
            DeploySvc[Deployment Service]
        end

        subgraph Synthesizers["Synthesis Layer"]
            Factory[Synthesizer Factory]
            DOSynth[DigitalOcean Synthesizer]
            CFSynth[Cloudflare Synthesizer]
        end

        subgraph Execution["Execution Layer"]
            SecurityPipe[Security Pipeline]
            Sandbox[Docker Sandbox]
            TofuExec[OpenTofu Executor]
        end

        subgraph Workers["Celery Workers"]
            AnalysisWorker[Analysis Worker]
            DeployWorker[Deployment Worker]
            SyncWorker[State Sync Worker]
            CleanupWorker[Cleanup Worker]
        end
    end

    subgraph Data["Data Layer"]
        PG[(PostgreSQL)]
        Redis[(Redis)]
        S3[(S3/MinIO)]
    end

    subgraph External["External Services"]
        GitHub[GitHub API]
        Claude[Claude API]
        DO[DigitalOcean API]
        CF[Cloudflare API]
    end

    UI --> Services
    Services --> API
    WS --> API
    Stores --> Services

    API --> ServicesLayer
    ServicesLayer --> Synthesizers
    ServicesLayer --> Execution
    ServicesLayer --> Workers

    Workers --> ServicesLayer

    Execution --> Sandbox
    Sandbox --> TofuExec

    ServicesLayer --> PG
    ServicesLayer --> Redis
    Execution --> S3

    GitHubSvc --> GitHub
    CognitiveSvc --> Claude
    TofuExec --> DO
    TofuExec --> CF
```

## Backend Layer Details

### API Layer (`backend/src/api/`)

The API layer handles HTTP requests and WebSocket connections:

```mermaid
flowchart LR
    subgraph Routers
        auth["/auth"]
        deployments["/deployments"]
        repositories["/repositories"]
        providers["/providers"]
        infrastructure["/infrastructure"]
        webhooks["/webhooks"]
        chat["/chat"]
        proposals["/proposals"]
    end

    subgraph Middleware
        jwt[JWT Auth]
        ratelimit[Rate Limiting]
        errors[Error Handling]
        tracing[Request Tracing]
    end

    Request --> Middleware
    Middleware --> Routers
    Routers --> Response

    auth --> AuthService
    deployments --> DeploymentService
    repositories --> RepositoryService
    providers --> ProviderService
    infrastructure --> StateService
    webhooks --> WebhookHandlers
    chat --> ChatService
    proposals --> ProposalService
```

### Services Layer (`backend/src/services/`)

Core business logic services:

| Service | Responsibility | Key Methods |
|---------|---------------|-------------|
| `AnalysisService` | Code analysis, project detection | `analyze_repository()`, `detect_all_services()` |
| `CognitiveService` | AI intent generation | `generate_intent()`, `estimate_cost()` |
| `ExecutionService` | Deployment orchestration | `deploy()`, `destroy()`, `batch_deploy()` |
| `DeploymentService` | Deployment CRUD | `create_deployment()`, `update_status()` |
| `GitHubService` | GitHub API operations | `list_repos()`, `get_file_content()`, `create_pr()` |
| `ProviderService` | Credential management | `add_credential()`, `verify_credential()` |
| `StateService` | Infrastructure state | `sync_state()`, `check_drift()` |
| `ChatService` | AI chat functionality | `send_message()`, `stream_response()` |

### Synthesis Layer (`backend/src/synthesizers/`)

Deterministic compilers for infrastructure code:

```mermaid
classDiagram
    class BaseSynthesizer {
        <<abstract>>
        +generate_terraform(intent) TerraformOutput
        +validate_credentials(creds) bool
        +estimate_cost(intent) CostEstimate
        +synthesize(intent) SynthesisResult
    }

    class DigitalOceanSynthesizer {
        +generate_terraform(intent) TerraformOutput
        -_generate_app_platform(intent) str
        -_generate_droplet(intent) str
        -_generate_kubernetes(intent) str
    }

    class CloudflareSynthesizer {
        +generate_terraform(intent) TerraformOutput
        -_generate_pages(intent) str
        -_generate_workers(intent) str
    }

    class SynthesizerFactory {
        -_synthesizers: dict
        +get_synthesizer(provider) BaseSynthesizer
        +register(provider, cls) void
    }

    BaseSynthesizer <|-- DigitalOceanSynthesizer
    BaseSynthesizer <|-- CloudflareSynthesizer
    SynthesizerFactory --> BaseSynthesizer : creates
```

### Execution Layer (`backend/src/sandbox/`)

Sandboxed infrastructure execution:

```mermaid
flowchart TB
    subgraph SecurityPipeline["Security Pipeline"]
        gitleaks[Gitleaks<br/>Secret Detection]
        trivy[Trivy<br/>Vulnerability Scan]
        checkov[Checkov<br/>IaC Security]
        opa[OPA<br/>Policy Engine]
        syft[Syft<br/>SBOM Generation]
    end

    subgraph Sandbox["Docker Sandbox"]
        container[Ephemeral Container]
        tofu[OpenTofu Executor]
        workspace[Isolated Workspace]
    end

    subgraph Constraints["Security Constraints"]
        caps[CAP_DROP=ALL]
        readonly[Read-only FS]
        resources[Resource Limits]
        network[Network Isolation]
    end

    TerraformCode --> gitleaks
    gitleaks --> trivy
    trivy --> checkov
    checkov --> opa
    opa --> syft
    syft --> container

    container --> tofu
    tofu --> workspace

    Constraints --> container
```

### Worker Layer (`backend/src/workers/`)

Celery async task processing:

```mermaid
flowchart LR
    subgraph Queues
        analysis[analysis queue]
        deployment[deployment queue]
        statesync[state_sync queue]
        cleanup[cleanup queue]
    end

    subgraph Workers
        aw[Analysis Worker]
        dw[Deployment Worker]
        sw[State Sync Worker]
        cw[Cleanup Worker]
    end

    subgraph Tasks
        analyze[analyze_repository_task]
        deploy[deploy_task]
        destroy[destroy_task]
        rollback[rollback_task]
        sync[sync_deployment_state]
        clean[cleanup_expired_history]
    end

    analysis --> aw
    deployment --> dw
    statesync --> sw
    cleanup --> cw

    aw --> analyze
    dw --> deploy
    dw --> destroy
    dw --> rollback
    sw --> sync
    cw --> clean
```

## Frontend Layer Details

### Application Structure (`frontend/src/app/`)

Next.js App Router organization:

```
app/
├── layout.tsx              # Root layout with providers
├── page.tsx                # Landing page
├── auth/callback/          # OAuth callback handler
├── github/install/         # GitHub App installation
└── (authenticated)/        # Protected routes group
    ├── layout.tsx          # Sidebar layout
    ├── dashboard/          # Main dashboard
    ├── deployments/        # Deployment management
    │   ├── page.tsx        # List deployments
    │   ├── new/            # Create deployment
    │   └── [id]/           # Deployment details
    ├── repositories/       # Repository browser
    ├── infrastructure/     # Infrastructure dashboard
    ├── chat/               # AI assistant
    ├── settings/           # User settings
    └── audit/              # Audit trail (enterprise)
```

### State Management (`frontend/src/stores/`)

Zustand stores with persistence:

```mermaid
flowchart TB
    subgraph Stores
        auth[authStore<br/>User & Tokens]
        deploy[deploymentStore<br/>Deployments & Logs]
        infra[infrastructureStore<br/>State & Drift]
        chat[chatStore<br/>Sessions & Messages]
        notif[notificationStore<br/>Toasts & Alerts]
    end

    subgraph Persistence
        localStorage[(localStorage)]
    end

    subgraph Components
        pages[Page Components]
        layout[Layout Components]
        domain[Domain Components]
    end

    auth --> localStorage
    pages --> Stores
    layout --> Stores
    domain --> Stores
```

### Services Layer (`frontend/src/services/`)

API client and WebSocket handling:

```mermaid
flowchart LR
    subgraph Services
        api[ApiClient<br/>HTTP requests]
        auth[authService]
        deploy[deploymentsService]
        repos[repositoriesService]
        infra[infrastructureService]
    end

    subgraph WebSocket
        deployWS[DeploymentWebSocket<br/>Real-time logs]
        chatWS[ChatWebSocket<br/>AI streaming]
    end

    api --> Backend
    auth --> api
    deploy --> api
    repos --> api
    infra --> api

    deployWS --> Backend
    chatWS --> Backend
```

## Data Layer

### PostgreSQL Schema

See [ERD](./erd.md) for complete database schema.

Key tables:
- `users` - User accounts with quotas
- `deployments` - Deployment records and state
- `repositories` - Connected GitHub repositories
- `provider_credentials` - Encrypted cloud credentials
- `infrastructure_states` - Cached infrastructure state

### Redis Usage

```mermaid
flowchart TB
    subgraph Redis
        celery[Celery Broker<br/>Task Queue]
        cache[Cache<br/>GitHub tokens, health checks]
        sessions[Sessions<br/>WebSocket state]
        idempotency[Idempotency<br/>Webhook deduplication]
    end

    Workers --> celery
    GitHubService --> cache
    WebSocket --> sessions
    Webhooks --> idempotency
```

### S3/MinIO Storage

```mermaid
flowchart TB
    subgraph Buckets
        tfstate[fullrestore-tfstate<br/>Terraform state files]
        sboms[fullrestore-sboms<br/>SBOM JSON files]
        exports[fullrestore-exports<br/>Infrastructure exports]
    end

    Sandbox --> tfstate
    SecurityPipeline --> sboms
    ExportService --> exports
```

## Related Documentation

- [Physical Architecture](./physical-architecture.md) - Deployment topology
- [Class Diagrams](./class-diagrams.md) - Detailed code structure
- [Data Flow](./data-flow.md) - How data moves through the system
