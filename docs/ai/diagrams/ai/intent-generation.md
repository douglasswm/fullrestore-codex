# Intent Generation Flow

Detailed flow of DeploymentIntent generation using the Intent Agent with BAML tools.

## Overview

The Intent Agent transforms repository analysis into a structured `DeploymentIntent` Pydantic model that drives the entire deployment pipeline.

## End-to-End Flow

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26', 'background': '#1a1b26'}}}%%
flowchart TB
    subgraph Input["Input Data"]
        Repo["Repository URL"]
        Branch["Branch Name"]
        Provider["Cloud Provider"]
        Tier["Scaling Tier"]
        UserReqs["User Requirements"]
    end

    subgraph Analysis["Repository Analysis"]
        Clone["Clone/Fetch Repo"]
        Detect["Detect Project Type"]
        ExtractFiles["Extract Config Files"]
        EnvVars["Parse Env Vars"]
    end

    subgraph Agent["Intent Agent"]
        Deps["IntentAgentDeps"]
        GenTool["generate_intent_structure()"]
        EnvTool["extract_environment_vars()"]
        ValidateTool["validate_deployment_spec()"]
    end

    subgraph BAML["BAML Functions"]
        GenIntent["GenerateDeploymentIntent"]
        ExtractEnv["ExtractEnvironmentVars"]
        Validate["ValidateDeploymentSpec"]
    end

    subgraph Claude["Claude API"]
        Sonnet["Claude Sonnet<br/>(generation)"]
        Haiku["Claude Haiku<br/>(validation)"]
    end

    subgraph Output["Output"]
        Intent["DeploymentIntent"]
        Diagram["ASCII Diagram"]
        Cost["Cost Estimate"]
    end

    Repo --> Clone
    Branch --> Clone
    Clone --> Detect --> ExtractFiles --> EnvVars

    EnvVars --> Deps
    Provider --> Deps
    Tier --> Deps
    UserReqs --> Deps

    Deps --> GenTool --> GenIntent --> Sonnet
    Deps --> EnvTool --> ExtractEnv --> Sonnet
    Deps --> ValidateTool --> Validate --> Haiku

    Sonnet --> Intent
    Intent --> Diagram
    Intent --> Cost

    style Analysis fill:#24283b,stroke:#7aa2f7
    style Agent fill:#24283b,stroke:#bb9af7
    style BAML fill:#24283b,stroke:#9ece6a
```

## Sequence Diagram

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
sequenceDiagram
    participant API as FastAPI
    participant CS as CognitiveService
    participant IA as IntentAgent
    participant BAML as BAML Client
    participant Claude as Claude API

    API->>CS: generate_intent(analysis, provider, tier)

    CS->>IA: Create IntentAgentDeps
    Note over IA: deps.analysis = analysis<br/>deps.provider = provider<br/>deps.tier = tier

    CS->>IA: run_agent()

    IA->>IA: Load system prompt
    Note over IA: INTENT_SYSTEM_PROMPT<br/>with mode={mode}

    loop Agent reasoning
        IA->>IA: Decide next tool
        IA->>BAML: Call BAML function
        BAML->>Claude: Structured request
        Claude-->>BAML: Typed response
        BAML-->>IA: Pydantic model
    end

    IA->>BAML: generate_intent_structure()
    BAML->>Claude: GenerateDeploymentIntent
    Claude-->>BAML: DeploymentIntentOutput
    BAML-->>IA: Intent fields

    IA->>BAML: extract_environment_vars()
    BAML->>Claude: ExtractEnvironmentVars
    Claude-->>BAML: EnvVarExtraction[]
    BAML-->>IA: Env vars list

    IA->>BAML: validate_deployment_spec()
    Note over BAML: Uses Haiku (cheaper)
    BAML->>Claude: ValidateDeploymentSpec
    Claude-->>BAML: ValidationResult
    BAML-->>IA: Validation status

    IA-->>CS: DeploymentIntent

    CS->>CS: Generate ASCII diagram
    CS->>CS: Calculate cost estimate

    CS-->>API: DeploymentIntent + diagram + cost
```

## DeploymentIntent Schema

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
classDiagram
    class DeploymentIntent {
        +str version
        +ProjectType project_type
        +CloudProvider cloud_provider
        +DeploymentTarget deployment_target
        +str region
        +ScalingTier scaling_tier
        +ResourceSpec resources
        +ScalingConfig scaling
        +list~str~ environment_variables
        +str build_command
        +str start_command
        +str output_directory
        +str dockerfile_path
        +DeploymentMode deployment_mode
        +float estimated_monthly_cost_usd
        +str ascii_diagram
    }

    class ResourceSpec {
        +str instance_size
        +int cpu_count
        +int memory_mb
        +int disk_gb
    }

    class ScalingConfig {
        +int min_instances
        +int max_instances
        +bool auto_scale
        +int cpu_threshold
    }

    class ProjectType {
        <<enumeration>>
        NEXTJS
        REACT
        PYTHON
        FASTAPI
        DOCKER
        STATIC
        ...
    }

    class CloudProvider {
        <<enumeration>>
        DIGITALOCEAN
        CLOUDFLARE
        AWS
        GCP
        AZURE
    }

    class DeploymentTarget {
        <<enumeration>>
        APP_PLATFORM
        DROPLET
        KUBERNETES
        PAGES
        WORKERS
        LAMBDA
    }

    class ScalingTier {
        <<enumeration>>
        FREE
        STARTER
        PROFESSIONAL
        ENTERPRISE
    }

    DeploymentIntent --> ResourceSpec
    DeploymentIntent --> ScalingConfig
    DeploymentIntent --> ProjectType
    DeploymentIntent --> CloudProvider
    DeploymentIntent --> DeploymentTarget
    DeploymentIntent --> ScalingTier
```

## BAML Function: GenerateDeploymentIntent

### Input Schema

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
flowchart LR
    subgraph Input["BAML Input"]
        Analysis["AnalysisResult<br/>project_type<br/>package_manager<br/>dependencies<br/>env_vars"]
        Provider["CloudProvider<br/>enum"]
        Tier["ScalingTier<br/>enum"]
        Reqs["UserRequirements<br/>optional constraints"]
    end

    subgraph Function["GenerateDeploymentIntent"]
        Process["BAML Schema-Aligned<br/>Parsing"]
    end

    subgraph Output["BAML Output"]
        Intent["DeploymentIntentOutput<br/>type-safe<br/>validated"]
    end

    Input --> Function --> Output

    style Function fill:#24283b,stroke:#bb9af7
```

### Output Schema

```
DeploymentIntentOutput:
  - project_type: ProjectType
  - deployment_target: DeploymentTarget
  - resources: ResourceSpec
  - scaling: ScalingConfig
  - build_command: string?
  - start_command: string?
  - output_directory: string?
  - dockerfile_path: string?
  - environment_variables: string[]
```

## Environment Variable Extraction

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
flowchart TB
    subgraph Sources["Extraction Sources"]
        EnvExample[".env.example"]
        EnvTemplate[".env.template"]
        Dockerfile["Dockerfile ENV"]
        PackageJSON["package.json scripts"]
        Code["Source code imports"]
    end

    subgraph BAML["ExtractEnvironmentVars"]
        Parse["Parse all sources"]
        Classify["Classify variables"]
        Dedupe["Deduplicate"]
    end

    subgraph Output["EnvVarExtraction[]"]
        Var1["DATABASE_URL<br/>source: ENV_EXAMPLE<br/>is_secret: true<br/>is_required: true"]
        Var2["API_KEY<br/>source: CODE<br/>is_secret: true<br/>is_required: true"]
        Var3["PORT<br/>source: DOCKERFILE<br/>is_secret: false<br/>is_required: false"]
    end

    Sources --> BAML --> Output

    style BAML fill:#24283b,stroke:#9ece6a
```

### EnvVarExtraction Schema

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
classDiagram
    class EnvVarExtraction {
        +str name
        +EnvVarSource source
        +bool is_secret
        +bool is_required
        +str default_value
        +str description
    }

    class EnvVarSource {
        <<enumeration>>
        CODE
        DOCKERFILE
        CONFIG
        PACKAGE_JSON
        ENV_EXAMPLE
        ENV_TEMPLATE
    }

    EnvVarExtraction --> EnvVarSource
```

## Validation Flow

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
flowchart TB
    subgraph Input["Generated Intent"]
        Intent["DeploymentIntent"]
    end

    subgraph Validation["ValidateDeploymentSpec (Haiku)"]
        ResourceCheck["Resource compatibility"]
        RegionCheck["Region availability"]
        ScalingCheck["Scaling sanity"]
        BuildCheck["Build command validity"]
        CostCheck["Cost within budget"]
        ProviderCheck["Provider constraints"]
    end

    subgraph Output["ValidationResult"]
        Errors["errors: string[]"]
        Warnings["warnings: string[]"]
        Suggestions["suggestions: string[]"]
    end

    Intent --> Validation --> Output

    style Validation fill:#24283b,stroke:#e0af68
```

### Validation Checks

| Check | Description |
|-------|-------------|
| Resource compatibility | Instance size exists for provider |
| Region availability | Region supported by provider |
| Scaling sanity | min <= max, reasonable thresholds |
| Build command validity | Command makes sense for project type |
| Cost within budget | If budget specified, cost estimate OK |
| Provider constraints | Max instances, region limits, etc. |

## ASCII Diagram Generation

After intent generation, an ASCII diagram is created for user visualization:

```
┌─────────────────────────────────────────────────────────┐
│                    DigitalOcean                          │
│  ┌─────────────────────────────────────────────────────┐│
│  │              App Platform (nyc1)                    ││
│  │  ┌───────────────────────────────────────────────┐  ││
│  │  │         nextjs-app (professional)             │  ││
│  │  │  ┌─────────┐  ┌─────────┐  ┌─────────┐       │  ││
│  │  │  │ Web 1   │  │ Web 2   │  │ Web 3   │       │  ││
│  │  │  │ 1 CPU   │  │ 1 CPU   │  │ 1 CPU   │       │  ││
│  │  │  │ 1GB RAM │  │ 1GB RAM │  │ 1GB RAM │       │  ││
│  │  │  └─────────┘  └─────────┘  └─────────┘       │  ││
│  │  │                                               │  ││
│  │  │  Auto-scaling: 1-5 instances @ 70% CPU       │  ││
│  │  └───────────────────────────────────────────────┘  ││
│  └─────────────────────────────────────────────────────┘│
│                                                         │
│  Estimated Cost: $12.00/month                           │
└─────────────────────────────────────────────────────────┘
```

## Code Location

```
backend/src/services/
├── cognitive_service.py          # generate_intent() entry point
└── agents/
    ├── intent_agent.py           # Intent Agent implementation
    └── base.py                   # System prompts

backend/src/baml_src/
├── deployment_intent.baml        # GenerateDeploymentIntent
├── environment_extraction.baml   # ExtractEnvironmentVars
└── validation.baml               # ValidateDeploymentSpec

backend/src/models/
└── deployment_intent.py          # Pydantic models
```

## Related Diagrams

- [Agent Architecture](./agent-architecture.md) - All agents overview
- [Cognitive Plane](./cognitive-plane.md) - Full cognitive plane
- [Data Flow](../architecture/data-flow.md) - Intent in context
