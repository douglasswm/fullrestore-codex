# Data Flow

This document describes how data flows through the FullRestore system, from user input to deployed infrastructure.

## High-Level Data Flow

```mermaid
flowchart TB
    subgraph Input["Input Sources"]
        User[User Request]
        Webhook[GitHub Webhook]
        Atlantis[Atlantis Event]
    end

    subgraph Control["Control Plane"]
        API[FastAPI]
        Auth[JWT Auth]
        Queue[Celery Queue]
    end

    subgraph Cognitive["Cognitive Plane"]
        Analysis[Analysis Service]
        Claude[Claude API]
        Intent[DeploymentIntent]
    end

    subgraph Synthesis["Synthesis Plane"]
        Synth[Synthesizer]
        TF[Terraform Code]
    end

    subgraph Execution["Execution Plane"]
        Security[Security Pipeline]
        Sandbox[Docker Sandbox]
        Tofu[OpenTofu]
    end

    subgraph Storage["Storage"]
        PG[(PostgreSQL)]
        Redis[(Redis)]
        S3[(S3)]
    end

    subgraph Output["Output"]
        Live[Live URL]
        Logs[Deployment Logs]
        State[Terraform State]
    end

    User --> API
    Webhook --> API
    Atlantis --> API

    API --> Auth
    Auth --> Queue
    Queue --> Analysis

    Analysis --> Claude
    Claude --> Intent
    Intent --> Synth

    Synth --> TF
    TF --> Security
    Security --> Sandbox
    Sandbox --> Tofu

    API --> PG
    Queue --> Redis
    Tofu --> S3

    Tofu --> Live
    Sandbox --> Logs
    Tofu --> State
```

## Detailed Data Flows

### 1. Authentication Flow

```mermaid
sequenceDiagram
    participant Browser
    participant Frontend
    participant API
    participant GitHub
    participant Redis
    participant PostgreSQL

    Browser->>Frontend: Click Login
    Frontend->>API: GET /auth/github
    API->>Redis: Store CSRF state
    API-->>Frontend: OAuth URL

    Frontend->>GitHub: Redirect to OAuth
    GitHub-->>Browser: Auth code + state
    Browser->>Frontend: Callback with code

    Frontend->>API: GET /auth/callback
    API->>Redis: Validate state
    API->>GitHub: Exchange code for token
    GitHub-->>API: Access token

    API->>GitHub: GET /user
    GitHub-->>API: User profile

    API->>PostgreSQL: Find or create user
    PostgreSQL-->>API: User record

    API->>API: Generate JWT
    API-->>Frontend: Tokens + user data

    Frontend->>Frontend: Store in Zustand
```

**Data Transformed:**
| Stage | Input | Output |
|-------|-------|--------|
| OAuth Init | User click | CSRF state, OAuth URL |
| OAuth Callback | Auth code | GitHub access token |
| User Lookup | GitHub profile | User record (UUID) |
| JWT Creation | User ID | Access + Refresh tokens |

### 2. Repository Analysis Flow

```mermaid
flowchart TB
    subgraph Input
        RepoURL[Repository URL]
        Branch[Branch Name]
    end

    subgraph Fetch["GitHub Fetch"]
        Clone[Clone/Fetch Repo]
        Files[File Listing]
        Content[File Contents]
    end

    subgraph Detection["Project Detection"]
        ConfigFiles[Config File Detection]
        PackageJSON[package.json Analysis]
        Dockerfile[Dockerfile Analysis]
    end

    subgraph Extraction["Environment Extraction"]
        EnvExample[.env.example Parsing]
        EnvTemplate[.env.template Parsing]
        Classification[Variable Classification]
    end

    subgraph Output
        AnalysisResult[AnalysisResult]
    end

    RepoURL --> Clone
    Branch --> Clone
    Clone --> Files
    Files --> Content

    Content --> ConfigFiles
    Content --> PackageJSON
    Content --> Dockerfile

    ConfigFiles --> ProjectType
    PackageJSON --> ProjectType
    Dockerfile --> ProjectType

    Content --> EnvExample
    Content --> EnvTemplate
    EnvExample --> Classification
    EnvTemplate --> Classification

    ProjectType --> AnalysisResult
    Classification --> AnalysisResult
```

**Data Transformed:**
| Stage | Input | Output |
|-------|-------|--------|
| Fetch | repo URL, branch | File tree, contents |
| Detection | Config files | ProjectType enum |
| Env Extraction | .env.example | List[DetectedEnvVar] |
| Classification | Env var names | EnvVarClassification |

### 3. Intent Generation Flow

```mermaid
flowchart TB
    subgraph Input
        Analysis[AnalysisResult]
        Provider[CloudProvider]
        UserPrefs[User Preferences]
    end

    subgraph PromptBuilding["Prompt Building"]
        Template[Load Template]
        Substitute[Variable Substitution]
        Scrub[Secret Scrubbing]
    end

    subgraph AICall["Claude API"]
        Request[API Request]
        Response[JSON Response]
    end

    subgraph Parsing["Response Parsing"]
        JSONParse[JSON Extraction]
        Validation[Pydantic Validation]
        Diagram[ASCII Diagram Generation]
    end

    subgraph Output
        Intent[DeploymentIntent]
    end

    Analysis --> Template
    Provider --> Template
    UserPrefs --> Template

    Template --> Substitute
    Substitute --> Scrub
    Scrub --> Request

    Request --> Response
    Response --> JSONParse
    JSONParse --> Validation
    Validation --> Diagram
    Diagram --> Intent
```

**Data Transformed:**
| Stage | Input | Output |
|-------|-------|--------|
| Prompt Build | Analysis + template | Formatted prompt |
| Scrubbing | Raw data | Sanitized prompt |
| Claude Call | Prompt | Raw JSON string |
| Validation | JSON | DeploymentIntent (Pydantic) |

### 4. Terraform Synthesis Flow

```mermaid
flowchart TB
    subgraph Input
        Intent[DeploymentIntent]
        DeployID[Deployment ID]
    end

    subgraph Selection["Synthesizer Selection"]
        Factory[SynthesizerFactory]
        ProviderSynth[Provider Synthesizer]
    end

    subgraph Generation["Code Generation"]
        Main[main.tf Generation]
        Vars[variables.tf Generation]
        Outputs[outputs.tf Generation]
        TFVars[terraform.tfvars Generation]
        Backend[S3 Backend Config]
    end

    subgraph Output
        TFOutput[TerraformOutput]
    end

    Intent --> Factory
    Factory --> ProviderSynth

    Intent --> Main
    Intent --> Vars
    Intent --> Outputs
    Intent --> TFVars
    DeployID --> Backend

    Main --> TFOutput
    Vars --> TFOutput
    Outputs --> TFOutput
    TFVars --> TFOutput
    Backend --> TFOutput
```

**Data Transformed:**
| Stage | Input | Output |
|-------|-------|--------|
| Factory | CloudProvider | BaseSynthesizer instance |
| main.tf | Intent fields | HCL resource blocks |
| variables.tf | Intent env vars | HCL variable blocks |
| outputs.tf | Target type | HCL output blocks |
| Backend | Deployment ID | S3 state configuration |

### 5. Security Pipeline Flow

```mermaid
flowchart TB
    subgraph Input
        TFCode[Terraform Code]
        RepoPath[Repository Path]
    end

    subgraph Scanners["Security Scanners"]
        Gitleaks[Gitleaks<br/>Secret Detection]
        Trivy[Trivy<br/>Vuln Scanning]
        Checkov[Checkov<br/>IaC Security]
        OPA[OPA<br/>Policy Engine]
        Syft[Syft<br/>SBOM Generation]
    end

    subgraph Results["Scan Results"]
        GitleaksResult[SecretFindings]
        TrivyResult[Vulnerabilities]
        CheckovResult[FailedChecks]
        OPAResult[PolicyViolations]
        SBOMResult[SBOM JSON]
    end

    subgraph Aggregation
        Aggregate[Aggregate Results]
        Decision[Pass/Fail Decision]
    end

    subgraph Output
        PipelineResult[SecurityPipelineResult]
    end

    RepoPath --> Gitleaks
    TFCode --> Trivy
    TFCode --> Checkov
    TFCode --> OPA
    RepoPath --> Syft

    Gitleaks --> GitleaksResult
    Trivy --> TrivyResult
    Checkov --> CheckovResult
    OPA --> OPAResult
    Syft --> SBOMResult

    GitleaksResult --> Aggregate
    TrivyResult --> Aggregate
    CheckovResult --> Aggregate
    OPAResult --> Aggregate
    SBOMResult --> Aggregate

    Aggregate --> Decision
    Decision --> PipelineResult
```

**Data Transformed:**
| Scanner | Input | Output | Blocks If |
|---------|-------|--------|-----------|
| Gitleaks | Repo files | Secret findings | Any secrets found |
| Trivy | Docker image/files | CVE list | Critical CVEs |
| Checkov | Terraform | Failed checks | Security violations |
| OPA | Terraform | Policy violations | Policy failures |
| Syft | Docker image | SBOM JSON | Never (non-blocking) |

### 6. Sandbox Execution Flow

```mermaid
flowchart TB
    subgraph Input
        TFFiles[Terraform Files]
        Credentials[Provider Credentials]
        DeployID[Deployment ID]
    end

    subgraph Setup["Container Setup"]
        WorkDir[Create Work Directory]
        WriteFiles[Write TF Files]
        EnvVars[Build Env Variables]
    end

    subgraph Container["Docker Container"]
        Start[Start Container]
        Init[tofu init]
        Plan[tofu plan]
        Apply[tofu apply]
        Output[tofu output]
    end

    subgraph Streaming["Log Streaming"]
        Capture[Capture stdout/stderr]
        Scrub[Secret Scrubbing]
        Stream[WebSocket Stream]
    end

    subgraph Persistence["State Persistence"]
        ParseOutput[Parse Outputs]
        UploadState[Upload to S3]
        UpdateDB[Update Database]
    end

    subgraph Output
        Result[SandboxResult]
    end

    TFFiles --> WriteFiles
    Credentials --> EnvVars
    DeployID --> WorkDir

    WorkDir --> Start
    WriteFiles --> Start
    EnvVars --> Start

    Start --> Init
    Init --> Plan
    Plan --> Apply
    Apply --> Output

    Init --> Capture
    Plan --> Capture
    Apply --> Capture
    Capture --> Scrub
    Scrub --> Stream

    Output --> ParseOutput
    Apply --> UploadState
    ParseOutput --> UpdateDB
    UploadState --> UpdateDB

    UpdateDB --> Result
```

**Data Transformed:**
| Stage | Input | Output |
|-------|-------|--------|
| Work Dir | Deployment ID | /workspace/{id}/ |
| Env Vars | Credentials | DO_TOKEN, CF_API_TOKEN, etc. |
| Init | Backend config | .terraform/ directory |
| Plan | TF files | Plan file, change counts |
| Apply | Plan | Created resources |
| Output | State | live_url, resource IDs |
| Upload | State file | S3 key |

### 7. WebSocket Event Flow

```mermaid
flowchart TB
    subgraph Sources["Event Sources"]
        Worker[Celery Worker]
        Sandbox[Sandbox Process]
        GitHub[GitHub Webhook]
    end

    subgraph API["API Layer"]
        Handler[Event Handler]
        Publish[Redis Publish]
    end

    subgraph Distribution["WebSocket Distribution"]
        Subscribe[Redis Subscribe]
        Connections[Active Connections]
        Filter[Connection Filter]
    end

    subgraph Client["Frontend Client"]
        Receive[Receive Message]
        Parse[Parse Event]
        Update[Update Store]
        Render[Re-render UI]
    end

    Worker --> Handler
    Sandbox --> Handler
    GitHub --> Handler

    Handler --> Publish
    Publish --> Subscribe
    Subscribe --> Connections
    Connections --> Filter

    Filter --> Receive
    Receive --> Parse
    Parse --> Update
    Update --> Render
```

**Event Types:**
| Event | Source | Data | Frontend Action |
|-------|--------|------|-----------------|
| `status_update` | Worker | {status, deployment_id} | Update status badge |
| `log` | Sandbox | {line, timestamp, type} | Append to log view |
| `completed` | Worker | {live_url, outputs} | Show success, URL |
| `failed` | Worker | {error_message} | Show error |
| `heartbeat` | API | {} | Reset timeout |

### 8. State Sync Flow

```mermaid
flowchart TB
    subgraph Trigger["Sync Triggers"]
        Beat[Celery Beat<br/>Every 5 min]
        Manual[Manual Sync]
        Webhook[Provider Webhook]
    end

    subgraph Fetch["State Fetching"]
        S3Download[Download from S3]
        ParseState[Parse State JSON]
        ExtractResources[Extract Resources]
    end

    subgraph Compare["State Comparison"]
        ProviderAPI[Query Provider API]
        CurrentState[Get Current State]
        Diff[Compare States]
    end

    subgraph Update["Update Storage"]
        UpdateCache[Update Cache]
        DetectDrift[Detect Drift]
        Notify[Create Notification]
    end

    Beat --> S3Download
    Manual --> S3Download
    Webhook --> S3Download

    S3Download --> ParseState
    ParseState --> ExtractResources

    ExtractResources --> ProviderAPI
    ProviderAPI --> CurrentState
    ExtractResources --> Diff
    CurrentState --> Diff

    Diff --> UpdateCache
    Diff --> DetectDrift
    DetectDrift --> Notify
```

## Data Storage Locations

```mermaid
flowchart LR
    subgraph PostgreSQL["PostgreSQL"]
        Users[users]
        Deployments[deployments]
        Repos[repositories]
        Creds[provider_credentials]
        States[infrastructure_states]
        History[deployment_history]
        Logs[deployment_logs]
    end

    subgraph Redis["Redis"]
        TaskQueue[Celery Tasks]
        TokenCache[GitHub Tokens]
        Sessions[WebSocket Sessions]
        Idempotency[Webhook Dedup]
        RateLimit[Rate Limit Counters]
    end

    subgraph S3["S3/MinIO"]
        TFState[Terraform State]
        Plans[Plan Files]
        SBOMs[SBOM JSON]
        Exports[Infrastructure Exports]
    end
```

## Related Documentation

- [Sequence Diagrams](./sequence-diagrams.md) - Detailed workflow timelines
- [Class Diagrams](./class-diagrams.md) - Data structures
- [ERD](./erd.md) - Database schema
- [Logical Architecture](./logical-architecture.md) - Component organization
