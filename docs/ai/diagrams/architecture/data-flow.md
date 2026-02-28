# Data Flow

End-to-end data transformation from repository code to deployed infrastructure.

## Complete Deployment Flow

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26', 'background': '#1a1b26'}}}%%
flowchart TB
    subgraph Input["Input Sources"]
        User["User Request"]
        Webhook["GitHub Webhook"]
        Atlantis["Atlantis Event"]
    end

    subgraph Control["Control Plane"]
        API["FastAPI"]
        Auth["JWT Auth"]
        Queue["Celery Queue"]
    end

    subgraph Cognitive["Cognitive Plane"]
        Analysis["Analysis Service"]
        Claude["Claude API"]
        Intent["DeploymentIntent"]
    end

    subgraph Synthesis["Synthesis Plane"]
        Synth["Synthesizer"]
        TF["Terraform Code"]
    end

    subgraph Execution["Execution Plane"]
        Security["Security Pipeline"]
        Sandbox["Docker Sandbox"]
        Tofu["OpenTofu"]
    end

    subgraph Storage["Storage"]
        PG[("PostgreSQL")]
        Redis[("Redis")]
        S3[("S3")]
    end

    subgraph Output["Output"]
        Live["Live URL"]
        Logs["Deployment Logs"]
        State["Terraform State"]
        SBOM["SBOM JSON"]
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
    Security --> SBOM

    style Control fill:#24283b,stroke:#7aa2f7
    style Cognitive fill:#24283b,stroke:#bb9af7
    style Synthesis fill:#24283b,stroke:#9ece6a
    style Execution fill:#24283b,stroke:#e0af68
```

## Data Transformation Stages

### Stage 1: Repository Analysis

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
flowchart TB
    subgraph Input
        RepoURL["Repository URL"]
        Branch["Branch Name"]
    end

    subgraph Fetch["GitHub Fetch"]
        Clone["Clone/Fetch"]
        Files["File Listing"]
        Content["File Contents"]
    end

    subgraph Detection["Project Detection"]
        ConfigFiles["Config Files"]
        PackageJSON["package.json"]
        Dockerfile["Dockerfile"]
    end

    subgraph Extraction["Environment Extraction"]
        EnvExample[".env.example"]
        EnvTemplate[".env.template"]
        Classification["Variable Classification"]
    end

    subgraph Output
        AnalysisResult["AnalysisResult"]
    end

    RepoURL --> Clone
    Branch --> Clone
    Clone --> Files --> Content

    Content --> ConfigFiles
    Content --> PackageJSON
    Content --> Dockerfile

    Content --> EnvExample
    Content --> EnvTemplate
    EnvExample --> Classification
    EnvTemplate --> Classification

    ConfigFiles --> AnalysisResult
    PackageJSON --> AnalysisResult
    Dockerfile --> AnalysisResult
    Classification --> AnalysisResult

    style Detection fill:#24283b,stroke:#7aa2f7
    style Extraction fill:#24283b,stroke:#bb9af7
```

**Transformation Table:**

| Stage | Input | Output |
|-------|-------|--------|
| Fetch | repo URL, branch | File tree, contents |
| Detection | Config files | ProjectType enum |
| Env Extraction | .env.example | List[DetectedEnvVar] |
| Classification | Env var names | EnvVarClassification |

### Stage 2: Intent Generation

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
flowchart TB
    subgraph Input
        Analysis["AnalysisResult"]
        Provider["CloudProvider"]
        UserPrefs["User Preferences"]
    end

    subgraph PromptBuilding["Prompt Building"]
        Template["Load BAML Template"]
        Substitute["Variable Substitution"]
        Scrub["Secret Scrubbing"]
    end

    subgraph AICall["Claude API + BAML"]
        Request["Structured Request"]
        Response["Typed Response"]
    end

    subgraph Parsing["Response Parsing"]
        Validation["Pydantic Validation"]
        Diagram["ASCII Diagram"]
        Cost["Cost Estimation"]
    end

    subgraph Output
        Intent["DeploymentIntent"]
    end

    Analysis --> Template
    Provider --> Template
    UserPrefs --> Template

    Template --> Substitute --> Scrub --> Request

    Request --> Response
    Response --> Validation --> Diagram --> Cost --> Intent

    style PromptBuilding fill:#24283b,stroke:#bb9af7
    style AICall fill:#24283b,stroke:#7aa2f7
    style Parsing fill:#24283b,stroke:#9ece6a
```

**Transformation Table:**

| Stage | Input | Output |
|-------|-------|--------|
| Prompt Build | Analysis + template | BAML function call |
| Scrubbing | Raw data | Sanitized prompt |
| BAML Call | Structured prompt | Typed response |
| Validation | Response | DeploymentIntent (Pydantic) |

### Stage 3: Terraform Synthesis

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
flowchart TB
    subgraph Input
        Intent["DeploymentIntent"]
        DeployID["Deployment ID"]
    end

    subgraph Selection["Synthesizer Selection"]
        Factory["SynthesizerFactory"]
        ProviderSynth["Provider Synthesizer"]
    end

    subgraph Generation["Code Generation"]
        Main["main.tf"]
        Vars["variables.tf"]
        Outputs["outputs.tf"]
        TFVars["terraform.tfvars"]
        Backend["S3 Backend Config"]
    end

    subgraph Output
        TFOutput["TerraformOutput"]
    end

    Intent --> Factory --> ProviderSynth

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

    style Selection fill:#24283b,stroke:#9ece6a
    style Generation fill:#24283b,stroke:#7aa2f7
```

**Transformation Table:**

| Stage | Input | Output |
|-------|-------|--------|
| Factory | CloudProvider | BaseSynthesizer instance |
| main.tf | Intent fields | HCL resource blocks |
| variables.tf | Intent env vars | HCL variable blocks |
| outputs.tf | Target type | HCL output blocks |
| Backend | Deployment ID | S3 state configuration |

### Stage 4: Security Pipeline

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
flowchart TB
    subgraph Input
        TFCode["Terraform Code"]
        RepoPath["Repository Path"]
    end

    subgraph Scanners["Security Scanners"]
        GL["Gitleaks<br/>Secret Detection"]
        TR["Trivy<br/>Vuln Scanning"]
        CH["Checkov<br/>IaC Security"]
        OP["OPA<br/>Policy Engine"]
        SY["Syft<br/>SBOM Generation"]
    end

    subgraph Results["Scan Results"]
        GLR["SecretFindings"]
        TRR["Vulnerabilities"]
        CHR["FailedChecks"]
        OPR["PolicyViolations"]
        SYR["SBOM JSON"]
    end

    subgraph Aggregation
        Aggregate["Aggregate Results"]
        Decision{{"Pass/Fail?"}}
    end

    subgraph Output
        Pass["Pipeline Pass"]
        Fail["Pipeline Fail"]
        SBOM["SBOM to S3"]
    end

    RepoPath --> GL --> GLR
    TFCode --> TR --> TRR
    TFCode --> CH --> CHR
    TFCode --> OP --> OPR
    RepoPath --> SY --> SYR

    GLR --> Aggregate
    TRR --> Aggregate
    CHR --> Aggregate
    OPR --> Aggregate

    Aggregate --> Decision
    Decision -->|"All Pass"| Pass
    Decision -->|"Blocking Issue"| Fail

    SYR --> SBOM

    style Scanners fill:#24283b,stroke:#f7768e
    style Aggregation fill:#24283b,stroke:#e0af68
```

**Transformation Table:**

| Scanner | Input | Output | Blocks If |
|---------|-------|--------|-----------|
| Gitleaks | Repo files | Secret findings | Any secrets found |
| Trivy | Files/image | CVE list | Critical CVEs |
| Checkov | Terraform | Failed checks | Security violations |
| OPA | Terraform | Policy violations | Policy failures |
| Syft | Files/image | SBOM JSON | Never (non-blocking) |

### Stage 5: Sandbox Execution

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
flowchart TB
    subgraph Input
        TFFiles["Terraform Files"]
        Creds["Provider Credentials"]
        DeployID["Deployment ID"]
    end

    subgraph Setup["Container Setup"]
        WorkDir["Create Work Dir"]
        WriteFiles["Write TF Files"]
        EnvVars["Build Env Vars"]
    end

    subgraph Container["Docker Container"]
        Start["Start Container"]
        Init["tofu init"]
        Plan["tofu plan"]
        Apply["tofu apply"]
        Output["tofu output"]
    end

    subgraph Streaming["Log Streaming"]
        Capture["Capture stdout/stderr"]
        Scrub["Secret Scrubbing"]
        Stream["WebSocket Stream"]
    end

    subgraph Persistence["State Persistence"]
        ParseOutput["Parse Outputs"]
        UploadState["Upload to S3"]
        UpdateDB["Update Database"]
    end

    subgraph Output
        Result["SandboxResult"]
    end

    TFFiles --> WriteFiles
    Creds --> EnvVars
    DeployID --> WorkDir

    WorkDir --> Start
    WriteFiles --> Start
    EnvVars --> Start

    Start --> Init --> Plan --> Apply --> Output

    Init --> Capture
    Plan --> Capture
    Apply --> Capture
    Capture --> Scrub --> Stream

    Output --> ParseOutput
    Apply --> UploadState
    ParseOutput --> UpdateDB
    UploadState --> UpdateDB
    UpdateDB --> Result

    style Setup fill:#24283b,stroke:#7aa2f7
    style Container fill:#24283b,stroke:#e0af68
    style Streaming fill:#24283b,stroke:#9ece6a
```

**Transformation Table:**

| Stage | Input | Output |
|-------|-------|--------|
| Work Dir | Deployment ID | /workspace/{id}/ |
| Env Vars | Credentials | DO_TOKEN, CF_API_TOKEN, etc. |
| Init | Backend config | .terraform/ directory |
| Plan | TF files | Plan file, change counts |
| Apply | Plan | Created resources |
| Output | State | live_url, resource IDs |

## WebSocket Event Flow

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
sequenceDiagram
    participant W as Celery Worker
    participant S as Sandbox
    participant API as FastAPI
    participant R as Redis
    participant WS as WebSocket
    participant FE as Frontend

    W->>API: status: ANALYZING
    API->>R: Publish event
    R->>WS: Subscribe
    WS->>FE: status_update

    W->>S: Execute terraform
    loop Log streaming
        S->>W: Log line
        W->>API: Log entry
        API->>R: Publish log
        R->>WS: Forward
        WS->>FE: log event
        FE->>FE: Append to view
    end

    S->>W: Complete
    W->>API: status: LIVE, live_url
    API->>R: Publish
    R->>WS: Forward
    WS->>FE: completed
    FE->>FE: Show URL
```

**Event Types:**

| Event | Source | Data | Frontend Action |
|-------|--------|------|-----------------|
| `status_update` | Worker | {status, deployment_id} | Update status badge |
| `log` | Sandbox | {line, timestamp, type} | Append to log view |
| `completed` | Worker | {live_url, outputs, reasoning, cost_breakdown, validation_result} | Show success, URL, Context Lake data |
| `failed` | Worker | {error_message} | Show error |
| `agent_status` | Agent | {thought, tool_name, tool_status, duration_ms} | Add to thought trail |
| `health_check` | Executor | {status, attempt, latency_ms, status_code, error} | Update health status |
| `credential_required` | Executor | {provider, reason, required_fields, existing_hint} | Show credential card |
| `provider_suggestions` | Agent | {suggestions: [{provider, service, displayName, reason, estimatedCost, recommended}]} | Show provider pills |

## Related Diagrams

- [Four-Plane Model](./four-plane-model.md) - Architecture overview
- [Security Pipeline](../security/security-pipeline.md) - Security flow details
- [SBOM Lifecycle](../security/sbom-lifecycle.md) - SBOM storage flow
