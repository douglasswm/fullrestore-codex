# System Overview

FullRestore is an autonomous DevOps platform that enables "Natural Language to Infrastructure" deployment. Users connect GitHub repositories, the system analyzes codebases with AI (Claude), generates deployment intents, compiles to OpenTofu/Terraform, and executes in isolated sandboxes to deliver live URLs.

## Four-Plane Architecture Model

FullRestore uses a strict four-plane architecture with unidirectional data flow:

```
┌─────────────────────────────────────────────────────────────────────────┐
│                          USER INTERFACE LAYER                           │
│   Next.js 14 │ React │ Zustand │ WebSocket │ TailwindCSS               │
└────────────────────────────────┬────────────────────────────────────────┘
                                 │
                                 ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                     PLANE 1: CONTROL (Ingestion)                        │
│                                                                         │
│   FastAPI │ JWT Auth │ GitHub OAuth │ Rate Limiting │ Webhooks         │
│                                                                         │
│   Responsibilities:                                                     │
│   • Receive user requests and GitHub webhook events                     │
│   • Authenticate and authorize requests                                 │
│   • Queue tasks for async processing                                    │
│   • Stream real-time updates via WebSocket                              │
└────────────────────────────────┬────────────────────────────────────────┘
                                 │
                                 ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                      PLANE 2: COGNITIVE (AI)                            │
│                                                                         │
│   Claude API │ LangChain │ Prompt Templates │ Pydantic Models          │
│                                                                         │
│   Responsibilities:                                                     │
│   • Analyze repository structure and detect project type                │
│   • Generate DeploymentIntent from analysis                             │
│   • Provide infrastructure recommendations                              │
│   • Power conversational AI assistant                                   │
│                                                                         │
│   CRITICAL: Outputs ONLY structured Pydantic models                     │
│             NEVER makes direct infrastructure API calls                 │
└────────────────────────────────┬────────────────────────────────────────┘
                                 │
                                 ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                      PLANE 3: SYNTHESIS (Compilers)                     │
│                                                                         │
│   Deterministic Compilers │ Provider-Specific Synthesizers             │
│                                                                         │
│   Responsibilities:                                                     │
│   • Transform DeploymentIntent → Terraform/OpenTofu code                │
│   • Generate provider-specific configurations                           │
│   • Calculate cost estimates                                            │
│   • Ensure reproducible, deterministic output                           │
│                                                                         │
│   Supported Providers:                                                  │
│   • DigitalOcean (App Platform, Droplets, Kubernetes)                   │
│   • Cloudflare (Pages, Workers)                                         │
│   • AWS (planned)                                                       │
└────────────────────────────────┬────────────────────────────────────────┘
                                 │
                                 ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                      PLANE 4: EXECUTION (Sandbox)                       │
│                                                                         │
│   Docker Sandbox │ OpenTofu │ Security Pipeline │ State Management     │
│                                                                         │
│   Responsibilities:                                                     │
│   • Run security scans (Gitleaks, Trivy, Checkov, OPA)                  │
│   • Execute Terraform in isolated containers                            │
│   • Manage infrastructure state in S3                                   │
│   • Generate SBOMs for compliance                                       │
│                                                                         │
│   Security: All execution in ephemeral, resource-limited containers     │
└─────────────────────────────────────────────────────────────────────────┘
```

## Data Flow Constraints

**CRITICAL**: Data flows strictly forward through planes.

```
User Request → Control → Cognitive → Synthesis → Execution → Infrastructure
                  │          │           │           │
                  │          │           │           └─► Live URL returned
                  │          │           └─► Terraform code generated
                  │          └─► DeploymentIntent (Pydantic) generated
                  └─► Request validated, task queued
```

**Prohibited Flows:**
- Cognitive Plane CANNOT call infrastructure APIs directly
- Synthesis Plane CANNOT modify Cognitive outputs
- Execution Plane CANNOT call back to Cognitive for decisions
- No plane may call back to upstream planes

## Core Concepts

### DeploymentIntent

The `DeploymentIntent` is the central data structure that bridges AI analysis and infrastructure provisioning:

```python
class DeploymentIntent(BaseModel):
    version: str                    # Schema version
    project_type: ProjectType       # NEXTJS, PYTHON, GO, etc.
    cloud_provider: CloudProvider   # DIGITALOCEAN, CLOUDFLARE, etc.
    deployment_target: DeploymentTarget  # APP_PLATFORM, DROPLET, etc.
    region: str                     # nyc1, sfo1, etc.
    scaling_tier: ScalingTier       # FREE, STARTER, PROFESSIONAL
    resources: ResourceSpec         # CPU, memory, instances
    environment_variables: list[str]  # Required env vars
    build_command: str | None       # npm run build, etc.
    start_command: str | None       # npm start, etc.
    dockerfile_path: str | None     # Path to Dockerfile
    ascii_diagram: str | None       # Visual representation
```

### Synthesizers

Synthesizers are deterministic compilers that transform `DeploymentIntent` into provider-specific Terraform code:

```
DeploymentIntent
       │
       ▼
┌──────────────────┐
│ SynthesizerFactory │
└────────┬─────────┘
         │
    ┌────┴────┬────────────┐
    ▼         ▼            ▼
┌───────┐ ┌───────┐  ┌───────────┐
│  DO   │ │  CF   │  │   AWS     │
│Synth. │ │Synth. │  │ Synth.   │
└───┬───┘ └───┬───┘  └─────┬────┘
    │         │            │
    ▼         ▼            ▼
  main.tf   main.tf     main.tf
  vars.tf   vars.tf     vars.tf
  out.tf    out.tf      out.tf
```

### Security Pipeline

Every deployment passes through a security pipeline before execution:

```
Terraform Code
       │
       ▼
┌──────────────┐
│   Gitleaks   │──► Secret Detection (BLOCKS if secrets found)
└──────┬───────┘
       ▼
┌──────────────┐
│    Trivy     │──► Vulnerability Scan (BLOCKS if critical CVEs)
└──────┬───────┘
       ▼
┌──────────────┐
│   Checkov    │──► IaC Security Scan (BLOCKS if violations)
└──────┬───────┘
       ▼
┌──────────────┐
│     OPA      │──► Policy Evaluation (BLOCKS if policy violations)
└──────┬───────┘
       ▼
┌──────────────┐
│    Syft      │──► SBOM Generation (non-blocking)
└──────┬───────┘
       ▼
   Sandbox Execution
```

## Key Workflows

### Standard Deployment
1. User selects repository and branch
2. System analyzes codebase (Cognitive Plane)
3. AI generates `DeploymentIntent`
4. User reviews and confirms
5. Synthesizer generates Terraform (Synthesis Plane)
6. Security pipeline runs (Execution Plane)
7. Terraform applies in sandbox
8. Live URL returned to user

### GitOps Deployment (Atlantis)
1. User enables GitOps mode
2. System creates PR with Terraform code
3. Atlantis runs `terraform plan` on PR
4. User reviews plan output in PR
5. User approves and merges PR
6. Atlantis runs `terraform apply`
7. Deployment goes live

### Auto-Deploy (Webhook)
1. GitHub sends push webhook
2. System identifies affected deployments
3. Redeploy triggered automatically
4. Same flow as standard deployment

## Related Documentation

- [Logical Architecture](./logical-architecture.md) - Detailed component relationships
- [Sequence Diagrams](./sequence-diagrams.md) - Step-by-step workflow diagrams
- [Class Diagrams](./class-diagrams.md) - Code structure and models
