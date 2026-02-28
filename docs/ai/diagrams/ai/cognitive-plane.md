# Cognitive Plane

Complete view of the AI-powered Cognitive Plane with all components and interactions.

## Overview

The Cognitive Plane is the AI-powered center of FullRestore, responsible for code analysis, intent generation, and intelligent decision-making. It uses Pydantic AI agents with BAML-powered structured extraction.

## Cognitive Plane Architecture

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26', 'background': '#1a1b26'}}}%%
flowchart TB
    subgraph Input["From Control Plane"]
        AnalysisReq["Analysis Request"]
        RepoData["Repository Data"]
        UserPrefs["User Preferences"]
    end

    subgraph CognitivePlane["Cognitive Plane"]
        subgraph Services["Services Layer"]
            AnalysisSvc["Analysis Service"]
            CognitiveSvc["Cognitive Service"]
            ChatSvc["Chat Service"]
        end

        subgraph Agents["Pydantic AI Agents"]
            IntentAgent["Intent Agent"]
            RefineAgent["Refinement Agent"]
            DeployAgent["Deployment Agent"]
        end

        subgraph BAML["BAML Layer"]
            GenIntent["GenerateDeploymentIntent"]
            ExtractEnv["ExtractEnvironmentVars"]
            Validate["ValidateDeploymentSpec"]
            ParseInfra["ParseExistingInfrastructure"]
        end

        subgraph LLM["LLM Clients"]
            Sonnet["Claude Sonnet"]
            Haiku["Claude Haiku"]
        end

        subgraph SecretHandling["Secret Handling"]
            Scrubber["SecretScrubber"]
        end
    end

    subgraph Output["To Synthesis Plane"]
        Intent["DeploymentIntent"]
        Proposal["InfrastructureProposal"]
    end

    Input --> Services
    Services --> Agents
    Agents --> BAML
    BAML --> LLM
    Services --> SecretHandling
    SecretHandling --> BAML

    Agents --> Output

    style CognitivePlane fill:#1a1b26,stroke:#bb9af7
    style Services fill:#24283b,stroke:#7aa2f7
    style Agents fill:#24283b,stroke:#bb9af7
    style BAML fill:#24283b,stroke:#9ece6a
    style LLM fill:#24283b,stroke:#e0af68
```

## Service Layer

### Analysis Service

Repository analysis without AI (deterministic):

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
flowchart LR
    subgraph Input
        RepoURL["Repository URL"]
        Branch["Branch"]
    end

    subgraph AnalysisService["Analysis Service"]
        Fetch["Fetch Files"]
        Detect["Detect Project Type"]
        ParseEnv["Parse Env Files"]
        DetectServices["Detect Services"]
    end

    subgraph Output
        Analysis["AnalysisResult"]
        Monorepo["MonorepoAnalysis"]
    end

    Input --> AnalysisService --> Output

    style AnalysisService fill:#24283b,stroke:#7aa2f7
```

**Key Methods:**
| Method | Purpose |
|--------|---------|
| `analyze_repository()` | Full repository analysis |
| `detect_all_services()` | Multi-service/monorepo detection |
| `_detect_project_type()` | Identify framework/language |
| `_extract_env_vars()` | Parse .env.example files |

### Cognitive Service

AI-powered intent generation:

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
flowchart LR
    subgraph Input
        Analysis["AnalysisResult"]
        Provider["CloudProvider"]
        Tier["ScalingTier"]
    end

    subgraph CognitiveService["Cognitive Service"]
        Factory["AgentFactory"]
        IntentAgent["Intent Agent"]
        DiagramGen["ASCII Diagram"]
        CostCalc["Cost Calculator"]
    end

    subgraph Output
        Intent["DeploymentIntent"]
    end

    Input --> CognitiveService --> Output

    style CognitiveService fill:#24283b,stroke:#bb9af7
```

**Key Methods:**
| Method | Purpose |
|--------|---------|
| `generate_intent()` | Main intent generation |
| `estimate_cost()` | Cost estimation |
| `stream_chat_response()` | AI chat streaming |
| `generate_infrastructure_proposal()` | NL to infrastructure |

### Chat Service

AI assistant with streaming:

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
sequenceDiagram
    participant FE as Frontend
    participant WS as WebSocket
    participant CS as ChatService
    participant Agent as Chat Agent
    participant Claude as Claude API

    FE->>WS: Send message
    WS->>CS: Handle message
    CS->>Agent: Process with context

    loop Token streaming
        Agent->>Claude: Request
        Claude-->>Agent: Token
        Agent-->>CS: Token
        CS-->>WS: Token
        WS-->>FE: Update UI
    end

    Agent-->>CS: Complete
    CS-->>WS: Done
    WS-->>FE: Finalize
```

## Agent Factory

Centralized agent creation with lazy loading:

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
flowchart TB
    subgraph Factory["AgentFactory (Singleton)"]
        GetFactory["get_agent_factory()"]
        GetModel["get_model()"]
        CreateIntent["create_intent_agent()"]
        CreateRefine["create_refinement_agent()"]
        CreateDeploy["create_deployment_agent()"]
    end

    subgraph LLMProviders["LLM Providers"]
        Anthropic["Anthropic Direct"]
        Bedrock["AWS Bedrock"]
        VertexAI["GCP VertexAI"]
        Ollama["Ollama Local"]
    end

    subgraph Agents["Created Agents"]
        Intent["Intent Agent"]
        Refine["Refinement Agent"]
        Deploy["Deployment Agent"]
    end

    Factory --> LLMProviders
    Factory --> Agents

    style Factory fill:#24283b,stroke:#bb9af7
```

## BAML Integration

### Schema-Aligned Parsing

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
flowchart LR
    subgraph Traditional["Traditional Approach"]
        Prompt1["Full JSON Schema in prompt"]
        Response1["Free-form JSON response"]
        Parse1["Manual parsing + validation"]
    end

    subgraph BAML["BAML Approach"]
        Prompt2["Compiled type hints"]
        Response2["Schema-aligned extraction"]
        Parse2["Direct Pydantic model"]
    end

    Traditional -->|"~5000 tokens"| Output1["DeploymentIntent"]
    BAML -->|"~1000 tokens"| Output2["DeploymentIntent"]

    style Traditional fill:#24283b,stroke:#f7768e
    style BAML fill:#24283b,stroke:#9ece6a
```

### BAML Function Mapping

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
flowchart TB
    subgraph Functions["BAML Functions"]
        Gen["GenerateDeploymentIntent"]
        Env["ExtractEnvironmentVars"]
        Val["ValidateDeploymentSpec"]
        Parse["ParseExistingInfrastructure"]
    end

    subgraph Agents["Using Agent"]
        Intent["Intent Agent"]
        Refine["Refinement Agent"]
        Deploy["Deployment Agent"]
    end

    subgraph Client["LLM Client"]
        Sonnet["Claude Sonnet"]
        Haiku["Claude Haiku"]
    end

    Gen --> Intent
    Env --> Intent
    Val --> Intent
    Val --> Refine
    Parse --> Deploy

    Gen --> Sonnet
    Env --> Sonnet
    Parse --> Sonnet
    Val --> Haiku

    style Functions fill:#24283b,stroke:#9ece6a
    style Client fill:#24283b,stroke:#e0af68
```

## Secret Handling

### SecretScrubber Pipeline

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
flowchart LR
    subgraph Input
        RawData["Raw Input Data"]
    end

    subgraph Scrubber["SecretScrubber"]
        Detect["Detect Patterns"]
        Replace["Replace with Placeholders"]
        Log["Audit Log"]
    end

    subgraph Output
        Clean["Sanitized Data"]
    end

    subgraph LLM
        Claude["Claude API"]
    end

    RawData --> Scrubber --> Clean --> Claude

    style Scrubber fill:#24283b,stroke:#f7768e
```

**Patterns Scrubbed:**
- API keys and tokens
- Connection strings
- Private keys
- Passwords
- AWS credentials
- Other sensitive patterns

## Data Flow Through Cognitive Plane

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
flowchart TB
    subgraph Control["From Control Plane"]
        Request["Deploy Request"]
    end

    subgraph Cognitive["Cognitive Plane"]
        A1["1. Analyze Repository"]
        A2["2. Detect Project Type"]
        A3["3. Extract Env Vars"]
        A4["4. Generate Intent"]
        A5["5. Validate Intent"]
        A6["6. Generate Diagram"]
        A7["7. Estimate Cost"]
    end

    subgraph Output["To Synthesis Plane"]
        Intent["DeploymentIntent"]
    end

    Request --> A1 --> A2 --> A3 --> A4 --> A5 --> A6 --> A7 --> Intent

    style Cognitive fill:#24283b,stroke:#bb9af7
```

### Data Transformations

| Step | Input | Output |
|------|-------|--------|
| 1. Analyze | Repo URL, Branch | File tree, contents |
| 2. Detect | Config files | ProjectType enum |
| 3. Extract | .env files, code | DetectedEnvVar[] |
| 4. Generate | Analysis + prefs | DeploymentIntent |
| 5. Validate | Intent | ValidationResult |
| 6. Diagram | Intent | ASCII string |
| 7. Cost | Intent | float (USD/month) |

## Constitutional Constraints

The Cognitive Plane strictly follows these rules:

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
flowchart TB
    subgraph Allowed["Allowed Operations"]
        Read["Read repository files"]
        Analyze["Analyze code structure"]
        Generate["Generate Pydantic models"]
        Validate["Validate configurations"]
    end

    subgraph Forbidden["Forbidden Operations"]
        API["Direct API calls"]
        Write["Write to storage"]
        Execute["Execute infrastructure"]
        Modify["Modify state"]
    end

    style Allowed fill:#24283b,stroke:#9ece6a
    style Forbidden fill:#24283b,stroke:#f7768e
```

**Rules:**
1. **AI outputs Pydantic models only** - No direct cloud API calls
2. **Read-only operations** - No state modifications
3. **Scrubbed inputs** - All sensitive data sanitized
4. **Forward flow only** - No callbacks to Control Plane

## Code Location

```
backend/src/services/
├── analysis_service.py       # Repository analysis
├── cognitive_service.py      # AI intent generation
├── chat_service.py           # AI chat
└── agents/
    ├── __init__.py
    ├── base.py               # AgentDeps, prompts
    ├── factory.py            # AgentFactory
    ├── intent_agent.py
    ├── refinement_agent.py
    └── deployment_agent_pydantic.py

backend/src/baml_src/
├── clients.baml
├── deployment_intent.baml
├── environment_extraction.baml
├── infrastructure_parsing.baml
├── validation.baml
└── generators.baml

backend/src/services/llm/
├── __init__.py
├── anthropic_client.py
├── bedrock_client.py
├── vertex_client.py
└── ollama_client.py
```

## Related Diagrams

- [Agent Architecture](./agent-architecture.md) - Agent details
- [Intent Generation](./intent-generation.md) - Intent flow
- [Four-Plane Model](../architecture/four-plane-model.md) - System context
- [Data Flow](../architecture/data-flow.md) - End-to-end flow
