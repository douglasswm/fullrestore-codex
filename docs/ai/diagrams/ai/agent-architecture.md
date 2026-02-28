# Agent Architecture

Pydantic AI agents with BAML-powered structured extraction for the Cognitive Plane.

## Overview

FullRestore uses three specialized Pydantic AI agents that leverage BAML (Boundary AI Markup Language) for type-safe, token-efficient structured extraction from Claude.

## Agent Hierarchy

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26', 'background': '#1a1b26'}}}%%
flowchart TB
    subgraph Factory["AgentFactory"]
        GetFactory["get_agent_factory()"]
    end

    subgraph Agents["Pydantic AI Agents"]
        Intent["Intent Agent<br/>Generates DeploymentIntent"]
        Refine["Refinement Agent<br/>Updates configuration"]
        Deploy["Deployment Agent<br/>Executes infrastructure"]
    end

    subgraph BAML["BAML Tools"]
        GenIntent["GenerateDeploymentIntent"]
        ExtractEnv["ExtractEnvironmentVars"]
        Validate["ValidateDeploymentSpec"]
        ParseInfra["ParseExistingInfrastructure"]
    end

    subgraph LLM["LLM Backends"]
        Sonnet["Claude Sonnet<br/>(generation)"]
        Haiku["Claude Haiku<br/>(validation)"]
    end

    Factory --> Agents

    Intent --> GenIntent
    Intent --> ExtractEnv
    Refine --> Validate
    Deploy --> ParseInfra

    GenIntent --> Sonnet
    ExtractEnv --> Sonnet
    Validate --> Haiku
    ParseInfra --> Sonnet

    style Agents fill:#24283b,stroke:#bb9af7
    style BAML fill:#24283b,stroke:#7aa2f7
    style LLM fill:#24283b,stroke:#9ece6a
```

## Agent Details

### Intent Agent

Analyzes repository information and generates the core `DeploymentIntent` Pydantic model.

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
flowchart LR
    subgraph Input["IntentAgentDeps"]
        Analysis["Repository Analysis"]
        Provider["Cloud Provider"]
        Tier["Scaling Tier"]
        Prefs["User Preferences"]
    end

    subgraph Tools["Agent Tools"]
        GenIntent["generate_intent_structure()"]
        ExtractEnv["extract_environment_vars()"]
        Pricing["get_resource_pricing()"]
        Validate["validate_deployment_spec()"]
    end

    subgraph Output
        Intent["DeploymentIntent"]
    end

    Input --> Tools --> Output

    style Tools fill:#24283b,stroke:#bb9af7
```

**Tools:**
| Tool | BAML Function | Purpose |
|------|--------------|---------|
| `generate_intent_structure()` | `GenerateDeploymentIntent` | Core intent generation |
| `extract_environment_vars()` | `ExtractEnvironmentVars` | Env var extraction from code |
| `get_resource_pricing()` | - | Cloud provider pricing query |
| `validate_deployment_spec()` | `ValidateDeploymentSpec` | Validation (uses Haiku) |

---

### Refinement Agent

Interactive configuration updates based on user feedback.

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
flowchart LR
    subgraph Input["RefinementAgentDeps"]
        CurrentIntent["Current Intent"]
        Feedback["User Feedback"]
        History["Change History"]
    end

    subgraph Tools["Agent Tools"]
        Scaling["update_scaling_config()"]
        Resources["update_resources()"]
        Region["update_region()"]
        Tier["update_scaling_tier()"]
        AddEnv["add_environment_variable()"]
        RemoveEnv["remove_environment_variable()"]
        Validate["validate_current_config()"]
        Summary["get_current_config_summary()"]
    end

    subgraph Output
        Result["RefinementResult"]
    end

    Input --> Tools --> Output

    style Tools fill:#24283b,stroke:#9ece6a
```

**Tools:**
| Tool | Purpose |
|------|---------|
| `update_scaling_config()` | Modify min/max instances, auto-scaling |
| `update_resources()` | Change CPU, memory, storage |
| `update_region()` | Change deployment region |
| `update_scaling_tier()` | Change tier (FREE/STARTER/PROFESSIONAL/ENTERPRISE) |
| `add_environment_variable()` | Add new env var |
| `remove_environment_variable()` | Remove existing env var |
| `validate_current_config()` | BAML validation |
| `get_current_config_summary()` | Return config snapshot |

---

### Deployment Agent

Executes infrastructure changes using Terraform/OpenTofu.

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
flowchart LR
    subgraph Input["DeploymentAgentDeps"]
        Intent["DeploymentIntent"]
        TFCode["Terraform JSON"]
        SandboxID["Sandbox ID"]
        HasCreds["Has Credentials"]
    end

    subgraph Tools["Agent Tools"]
        Plan["terraform_plan()"]
        Apply["terraform_apply()"]
        ParseInfra["parse_existing_infrastructure()"]
        Status["check_resource_status()"]
        Outputs["get_deployment_outputs()"]
        Diagnose["diagnose_error()"]
    end

    subgraph Output
        Result["DeploymentAgentResult"]
    end

    Input --> Tools --> Output

    style Tools fill:#24283b,stroke:#e0af68
```

**Tools:**
| Tool | Mode | Purpose |
|------|------|---------|
| `terraform_plan()` | PLAN + APPLY | Preview infrastructure changes |
| `terraform_apply()` | APPLY only | Execute changes |
| `parse_existing_infrastructure()` | Both | BAML parsing of existing infra |
| `check_resource_status()` | Both | Monitor resource health |
| `get_deployment_outputs()` | Both | Extract live URLs from state |
| `diagnose_error()` | Both | AI-powered error diagnosis |

## BAML Configuration

### File Structure

```
backend/src/baml_src/
├── clients.baml             # LLM provider config
├── deployment_intent.baml   # Intent schema
├── environment_extraction.baml
├── infrastructure_parsing.baml
├── validation.baml
└── generators.baml          # Python client generation
```

### LLM Client Configuration

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
flowchart TB
    subgraph Clients["BAML Clients"]
        Anthropic["Anthropic<br/>claude-sonnet-4-5<br/>max_tokens: 2048"]
        Haiku["AnthropicHaiku<br/>claude-3-5-haiku<br/>max_tokens: 1024"]
    end

    subgraph Usage["Usage Strategy"]
        Gen["Generation Tasks"]
        Val["Validation Tasks"]
    end

    Gen --> Anthropic
    Val --> Haiku

    style Clients fill:#24283b,stroke:#7aa2f7
```

### BAML Functions

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
classDiagram
    class GenerateDeploymentIntent {
        +input: AnalysisResult
        +input: CloudProvider
        +input: ScalingTier
        +output: DeploymentIntentOutput
    }

    class ExtractEnvironmentVars {
        +input: FileContents
        +output: EnvVarExtraction[]
    }

    class ValidateDeploymentSpec {
        +input: DeploymentIntent
        +output: ValidationResult
        +client: AnthropicHaiku
    }

    class ParseExistingInfrastructure {
        +input: TerraformState
        +output: InfrastructureAnalysis
    }
```

## Operational Modes

Agents enforce mode restrictions on their tools:

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
flowchart TB
    subgraph Modes["Agent Modes"]
        Plan["PLAN Mode<br/>Read-only analysis"]
        Apply["APPLY Mode<br/>Execute changes"]
    end

    subgraph Allowed["Tool Availability"]
        PlanTools["terraform_plan()<br/>parse_existing_infrastructure()<br/>check_resource_status()<br/>get_deployment_outputs()<br/>diagnose_error()"]
        ApplyTools["All PLAN tools<br/>+<br/>terraform_apply()"]
    end

    Plan --> PlanTools
    Apply --> ApplyTools

    style Plan fill:#24283b,stroke:#7aa2f7
    style Apply fill:#24283b,stroke:#e0af68
```

| Mode | terraform_plan | terraform_apply | Other tools |
|------|---------------|-----------------|-------------|
| **PLAN** | Yes | No (fails) | Yes |
| **APPLY** | Yes | Yes | Yes |

## Agent Dependencies Model

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
classDiagram
    class AgentDeps {
        <<abstract>>
        +str mode
        +get_baml_client() BAMLClient
    }

    class IntentAgentDeps {
        +AnalysisResult analysis
        +CloudProvider provider
        +ScalingTier tier
        +UserPreferences prefs
    }

    class RefinementAgentDeps {
        +DeploymentIntent current_intent
        +str user_feedback
        +list change_history
    }

    class DeploymentAgentDeps {
        +DeploymentIntent intent
        +str terraform_json
        +str sandbox_id
        +bool has_credentials
    }

    AgentDeps <|-- IntentAgentDeps
    AgentDeps <|-- RefinementAgentDeps
    AgentDeps <|-- DeploymentAgentDeps
```

## Token Efficiency

BAML's Schema-Aligned Parsing achieves ~80% token savings compared to JSON Schema:

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
flowchart LR
    subgraph Traditional["Traditional JSON Schema"]
        JSONSchema["JSON Schema in prompt"]
        JSONResponse["Full JSON response"]
        JSONParse["Manual parsing"]
    end

    subgraph BAML["BAML Approach"]
        BAMLSchema["Compiled schema"]
        StructuredResponse["Structured extraction"]
        TypedOutput["Pydantic model"]
    end

    Traditional -->|"~5000 tokens"| Result1["DeploymentIntent"]
    BAML -->|"~1000 tokens"| Result2["DeploymentIntent"]

    style Traditional fill:#24283b,stroke:#f7768e
    style BAML fill:#24283b,stroke:#9ece6a
```

## Code Location

```
backend/src/services/agents/
├── __init__.py
├── base.py                          # AgentDeps, system prompts
├── factory.py                       # AgentFactory singleton
├── intent_agent.py                  # Intent generation
├── refinement_agent.py              # Configuration updates
└── deployment_agent_pydantic.py     # Infrastructure execution

backend/src/baml_src/
├── clients.baml
├── deployment_intent.baml
├── environment_extraction.baml
├── infrastructure_parsing.baml
├── validation.baml
└── generators.baml
```

## Related Diagrams

- [Intent Generation](./intent-generation.md) - Detailed intent flow
- [Cognitive Plane](./cognitive-plane.md) - Full cognitive plane
- [Four-Plane Model](../architecture/four-plane-model.md) - System architecture
- [Data Flow](../architecture/data-flow.md) - End-to-end flow
