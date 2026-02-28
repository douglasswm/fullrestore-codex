# Component Overview

A comprehensive view of all FullRestore system components and their interconnections.

## Complete System Architecture

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26', 'background': '#1a1b26', 'mainBkg': '#24283b'}}}%%
flowchart TB
    subgraph Frontend["Frontend (Next.js 14)"]
        direction TB
        UI["React Components"]
        Stores["Zustand Stores"]
        Services["API Services"]
        WS["WebSocket Client"]
    end

    subgraph Backend["Backend (FastAPI)"]
        subgraph API["API Layer"]
            Auth["Auth Router"]
            Deploy["Deployments"]
            Repo["Repositories"]
            Infra["Infrastructure"]
            Webhooks["Webhooks"]
            Chat["Chat/AI"]
        end

        subgraph ServicesLayer["Services Layer"]
            AnalysisSvc["Analysis<br/>Service"]
            CognitiveSvc["Cognitive<br/>Service"]
            ExecutionSvc["Execution<br/>Service"]
            GitHubSvc["GitHub<br/>Service"]
            SBOMSvc["SBOM<br/>Service"]
        end

        subgraph Agents["Pydantic AI Agents"]
            IntentAgent["Intent Agent"]
            RefineAgent["Refinement Agent"]
            DeployAgent["Deployment Agent"]
        end

        subgraph Synthesizers["Synthesis Layer"]
            Factory["Factory"]
            DOSynth["DigitalOcean"]
            CFSynth["Cloudflare"]
        end

        subgraph Security["Security Pipeline"]
            Gitleaks["Gitleaks"]
            Trivy["Trivy"]
            Checkov["Checkov"]
            OPA["OPA"]
            Syft["Syft"]
        end

        subgraph Execution["Execution Layer"]
            Sandbox["Docker Sandbox"]
            TofuExec["OpenTofu"]
        end

        subgraph Workers["Celery Workers"]
            AnalysisW["Analysis"]
            DeployW["Deployment"]
            SyncW["State Sync"]
            CleanupW["Cleanup"]
        end
    end

    subgraph Data["Data Layer"]
        PG[("PostgreSQL 16<br/>+ Row Level Security")]
        Redis[("Redis 7.x<br/>Celery + Cache")]
        S3[("S3/MinIO<br/>State + SBOMs")]
    end

    subgraph External["External Services"]
        GitHub["GitHub API"]
        Claude["Claude API"]
        DO["DigitalOcean"]
        CF["Cloudflare"]
    end

    %% Frontend connections
    UI --> Services
    Services --> API
    WS --> API
    Stores --> Services

    %% API to Services
    API --> ServicesLayer
    API --> Workers

    %% Services connections
    ServicesLayer --> Agents
    Agents --> CognitiveSvc
    CognitiveSvc --> Synthesizers
    ServicesLayer --> Security
    Security --> Execution

    %% Worker connections
    Workers --> ServicesLayer

    %% Data connections
    ServicesLayer --> PG
    Workers --> Redis
    Execution --> S3
    SBOMSvc --> S3

    %% External connections
    GitHubSvc --> GitHub
    Agents --> Claude
    TofuExec --> DO
    TofuExec --> CF

    style Frontend fill:#24283b,stroke:#7aa2f7
    style Backend fill:#1a1b26,stroke:#565f89
    style Data fill:#24283b,stroke:#9ece6a
    style External fill:#24283b,stroke:#e0af68
```

## Backend Component Details

### API Layer

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
flowchart LR
    subgraph Middleware
        JWT["JWT Auth"]
        RateLimit["Rate Limiting"]
        Errors["Error Handler"]
        Tracing["Request Tracing"]
    end

    subgraph Routers
        auth["/auth"]
        deployments["/deployments"]
        repositories["/repositories"]
        providers["/providers"]
        infrastructure["/infrastructure"]
        webhooks["/webhooks"]
        chat["/chat"]
    end

    Request --> Middleware
    Middleware --> Routers
    Routers --> Response

    style Middleware fill:#24283b,stroke:#7aa2f7
    style Routers fill:#24283b,stroke:#bb9af7
```

| Router | Responsibility |
|--------|---------------|
| `/auth` | GitHub OAuth, JWT tokens, user profile |
| `/deployments` | CRUD, preview, approve, rollback, SBOM |
| `/repositories` | List, connect, analyze, scan |
| `/providers` | Credential management, validation |
| `/infrastructure` | State sync, drift check, export |
| `/webhooks` | GitHub push, Atlantis events |
| `/chat` | AI assistant, streaming responses |

### Services Layer

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
flowchart TB
    subgraph Core["Core Services"]
        Analysis["AnalysisService<br/>analyze_repository()<br/>detect_all_services()"]
        Cognitive["CognitiveService<br/>generate_intent()<br/>estimate_cost()"]
        Execution["ExecutionService<br/>deploy()<br/>destroy()"]
    end

    subgraph Supporting["Supporting Services"]
        Deployment["DeploymentService<br/>CRUD operations"]
        GitHub["GitHubService<br/>API operations"]
        Provider["ProviderService<br/>Credentials"]
        State["StateService<br/>Sync + Drift"]
        SBOM["SBOMService<br/>Store + Retrieve"]
    end

    Analysis --> GitHub
    Cognitive --> Analysis
    Execution --> Cognitive
    Execution --> SBOM

    style Core fill:#24283b,stroke:#bb9af7
    style Supporting fill:#24283b,stroke:#565f89
```

### Worker Architecture

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
flowchart LR
    subgraph Queues["Celery Queues"]
        Q1["analysis"]
        Q2["deployment"]
        Q3["state_sync"]
        Q4["cleanup"]
    end

    subgraph Workers["Worker Processes"]
        W1["Analysis Worker"]
        W2["Deployment Worker"]
        W3["State Sync Worker"]
        W4["Cleanup Worker"]
    end

    subgraph Tasks["Task Functions"]
        T1["analyze_repository_task"]
        T2["deploy_task<br/>destroy_task<br/>rollback_task"]
        T3["sync_deployment_state<br/>sync_all_states"]
        T4["cleanup_expired_history<br/>cleanup_old_sboms"]
    end

    Q1 --> W1 --> T1
    Q2 --> W2 --> T2
    Q3 --> W3 --> T3
    Q4 --> W4 --> T4

    style Queues fill:#24283b,stroke:#7aa2f7
    style Workers fill:#24283b,stroke:#bb9af7
    style Tasks fill:#24283b,stroke:#9ece6a
```

## Frontend Component Details

### Application Structure

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
flowchart TB
    subgraph App["Next.js App Router"]
        Root["/ (Landing)"]
        AuthCB["/auth/callback"]

        subgraph Protected["(authenticated)/"]
            Dashboard["/dashboard"]
            Deployments["/deployments"]
            DeployNew["/deployments/new"]
            DeployDetail["/deployments/[id]"]
            Repos["/repositories"]
            Infra["/infrastructure"]
            Chat["/chat"]
            Settings["/settings"]
        end
    end

    subgraph Components["Component Library"]
        UI["ui/ (shadcn/ui)"]
        Domain["deployment/<br/>repository/<br/>infrastructure/"]
        Layout["Sidebar<br/>Header<br/>Footer"]
    end

    subgraph ContextLake["Context Lake UX"]
        ThoughtTrail["ActionHistory<br/>(Thought Trail)"]
        ApprovalCard["ApprovalCard<br/>(AI Reasoning, Security)"]
        HealthChecks["DeploymentStatus<br/>(Live Outputs, Health)"]
        ProviderPills["ProviderSuggestionPills"]
        CredCard["CredentialCollectionCard"]
        PRSidebar["LinkedPRsSidebar"]
    end

    subgraph State["Zustand Stores"]
        AuthStore["authStore"]
        DeployStore["deploymentStore<br/>+ Context Lake State"]
        InfraStore["infrastructureStore"]
        ChatStore["chatStore"]
    end

    Protected --> Components
    Components --> ContextLake
    ContextLake --> State
    Components --> State

    style App fill:#24283b,stroke:#7aa2f7
    style Components fill:#24283b,stroke:#bb9af7
    style ContextLake fill:#24283b,stroke:#9ece6a
    style State fill:#24283b,stroke:#e0af68
```

### State Management

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
flowchart TB
    subgraph Stores["Zustand Stores"]
        Auth["authStore<br/>user, tokens, githubApp"]
        Deploy["deploymentStore<br/>deployments, preview, logs"]
        Infra["infrastructureStore<br/>states, drift, exports"]
        Chat["chatStore<br/>sessions, messages, streaming"]
        Notif["notificationStore<br/>toasts, alerts"]
    end

    subgraph ContextLakeState["Context Lake State (deploymentStore)"]
        Thoughts["thoughts, aiReasoning"]
        Validation["validationResult, costBreakdown"]
        Health["healthChecks, healthStatus"]
        GitOps["prStatus, linkedPRs, infraRepoUrl"]
        Creds["credentialRequest"]
        Providers["providerSuggestions, selectedProvider"]
    end

    subgraph Persistence
        LS[("localStorage")]
    end

    subgraph Components
        Pages["Page Components"]
        Layout["Layout Components"]
        Domain["Domain Components"]
        ContextLake["Context Lake UX"]
    end

    Auth --> LS
    Pages --> Stores
    Layout --> Stores
    Domain --> Stores
    ContextLake --> ContextLakeState
    Deploy --> ContextLakeState

    style Stores fill:#24283b,stroke:#bb9af7
    style ContextLakeState fill:#24283b,stroke:#9ece6a
    style Persistence fill:#24283b,stroke:#e0af68
```

### Context Lake UX Components

| Component | Purpose | Key State |
|-----------|---------|-----------|
| `ActionHistory` | Thought trail with AI reasoning | `thoughts`, `agentToolHistory` |
| `ApprovalCard` | AI reasoning, security, cost, rejection | `aiReasoning`, `validationResult`, `costBreakdown`, `prStatus` |
| `DeploymentStatus` | Live outputs, health checks | `infrastructureOutputs`, `healthChecks`, `healthStatus` |
| `CredentialCollectionCard` | In-conversation credential entry | `credentialRequest` |
| `ProviderSuggestionPills` | Clickable provider selection | `providerSuggestions`, `selectedProvider` |
| `LinkedPRsSidebar` | GitOps PR display | `linkedPRs`, `infraRepoUrl` |

## Data Layer Details

### Database Schema Overview

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
erDiagram
    users ||--o{ deployments : owns
    users ||--o{ repositories : owns
    users ||--o{ provider_credentials : owns

    repositories ||--o{ deployments : source

    deployments ||--o{ deployment_logs : has
    deployments ||--o{ deployment_history : versions
    deployments ||--o{ sbom_records : has
    deployments ||--o{ infrastructure_states : has

    users {
        uuid id PK
        int github_id UK
        string github_username
        int quota_deployments
    }

    deployments {
        uuid id PK
        uuid user_id FK
        uuid repository_id FK
        enum status
        jsonb deployment_intent
        string live_url
    }

    sbom_records {
        uuid id PK
        uuid deployment_id FK
        text sbom_s3_key
        int package_count
        jsonb vulnerability_summary
    }
```

### Storage Distribution

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
flowchart LR
    subgraph PostgreSQL
        Users["users"]
        Deployments["deployments"]
        Repos["repositories"]
        Creds["provider_credentials"]
        States["infrastructure_states"]
        SBOM["sbom_records"]
    end

    subgraph Redis
        TaskQueue["Celery Tasks"]
        TokenCache["GitHub Tokens"]
        Sessions["WebSocket State"]
        Idempotency["Webhook Dedup"]
    end

    subgraph S3["S3/MinIO"]
        TFState["Terraform State"]
        SBOMs["SBOM JSON"]
        Exports["Infrastructure Exports"]
    end

    style PostgreSQL fill:#24283b,stroke:#7aa2f7
    style Redis fill:#24283b,stroke:#f7768e
    style S3 fill:#24283b,stroke:#9ece6a
```

## Related Diagrams

- [Four-Plane Model](./four-plane-model.md) - High-level architecture
- [Data Flow](./data-flow.md) - End-to-end data transformation
- [Security Pipeline](../security/security-pipeline.md) - Security components
- [Agent Architecture](../ai/agent-architecture.md) - AI components
