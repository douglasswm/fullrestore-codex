# Use Case Diagrams

User interactions and system actors for the FullRestore platform.

## System Context Use Cases

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26', 'background': '#1a1b26'}}}%%
flowchart TB
    subgraph Actors["Actors"]
        Dev["👤 Developer"]
        Admin["👤 Admin"]
        GH["🔗 GitHub"]
        Atlantis["🔗 Atlantis"]
    end

    subgraph FullRestore["FullRestore Platform"]
        subgraph Auth["Authentication"]
            Login["Login with GitHub"]
            Logout["Logout"]
            ManageTokens["Manage API Tokens"]
        end

        subgraph Repos["Repository Management"]
            ConnectRepo["Connect Repository"]
            AnalyzeRepo["Analyze Repository"]
            ScanServices["Scan for Services"]
            ManageGroups["Manage Repo Groups"]
        end

        subgraph Deploy["Deployment"]
            Preview["Preview Deployment"]
            Deploy["Deploy Application"]
            GitOpsDeploy["GitOps Deploy (PR)"]
            Rollback["Rollback Version"]
            Destroy["Destroy Deployment"]
        end

        subgraph Infra["Infrastructure"]
            ViewState["View Infrastructure State"]
            CheckDrift["Check for Drift"]
            SyncState["Sync State"]
            ExportInfra["Export Infrastructure"]
            DownloadSBOM["Download SBOM"]
        end

        subgraph Config["Configuration"]
            ManageCreds["Manage Cloud Credentials"]
            SetQuotas["Set User Quotas"]
            ConfigAutoDeploy["Configure Auto-Deploy"]
        end

        subgraph AI["AI Assistant"]
            Chat["Chat with AI"]
            GetSuggestions["Get Suggestions"]
            RefineConfig["Refine Configuration"]
        end
    end

    Dev --> Login
    Dev --> ConnectRepo
    Dev --> AnalyzeRepo
    Dev --> Preview
    Dev --> Deploy
    Dev --> GitOpsDeploy
    Dev --> Rollback
    Dev --> ViewState
    Dev --> Chat
    Dev --> ManageCreds
    Dev --> DownloadSBOM

    Admin --> SetQuotas
    Admin --> ManageTokens

    GH --> AnalyzeRepo
    GH --> GitOpsDeploy
    Atlantis --> GitOpsDeploy

    style Auth fill:#24283b,stroke:#7aa2f7
    style Repos fill:#24283b,stroke:#9ece6a
    style Deploy fill:#24283b,stroke:#bb9af7
    style Infra fill:#24283b,stroke:#e0af68
    style Config fill:#24283b,stroke:#7dcfff
    style AI fill:#24283b,stroke:#f7768e
```

## Deployment Use Cases

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
flowchart TB
    subgraph Actors
        Dev["👤 Developer"]
        GH["🔗 GitHub Webhook"]
        Atlantis["🔗 Atlantis"]
    end

    subgraph DeploymentCases["Deployment Use Cases"]
        subgraph Manual["Manual Deployment"]
            UC1["Select Repository"]
            UC2["Choose Provider & Tier"]
            UC3["Preview Intent"]
            UC4["Review Cost Estimate"]
            UC5["Confirm & Deploy"]
        end

        subgraph Auto["Auto Deployment"]
            UC6["Enable Auto-Deploy"]
            UC7["Receive Push Webhook"]
            UC8["Trigger Redeploy"]
        end

        subgraph GitOps["GitOps Workflow"]
            UC9["Enable GitOps Mode"]
            UC10["Create PR with Terraform"]
            UC11["Atlantis Plan"]
            UC12["Review Plan Output"]
            UC13["Approve & Merge PR"]
            UC14["Atlantis Apply"]
        end

        subgraph Lifecycle["Lifecycle Management"]
            UC15["View Deployment Logs"]
            UC16["View Deployment History"]
            UC17["Rollback to Version"]
            UC18["Destroy Deployment"]
            UC19["Cancel In-Progress"]
        end
    end

    Dev --> UC1 --> UC2 --> UC3 --> UC4 --> UC5

    Dev --> UC6
    GH --> UC7 --> UC8

    Dev --> UC9 --> UC10
    Atlantis --> UC11 --> UC12
    Dev --> UC13
    Atlantis --> UC14

    Dev --> UC15
    Dev --> UC16
    Dev --> UC17
    Dev --> UC18
    Dev --> UC19

    style Manual fill:#24283b,stroke:#9ece6a
    style Auto fill:#24283b,stroke:#7aa2f7
    style GitOps fill:#24283b,stroke:#bb9af7
    style Lifecycle fill:#24283b,stroke:#e0af68
```

## Repository Management Use Cases

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
flowchart TB
    subgraph Actors
        Dev["👤 Developer"]
        GHApp["🔗 GitHub App"]
    end

    subgraph RepoCases["Repository Use Cases"]
        subgraph Connect["Connection"]
            UC1["Install GitHub App"]
            UC2["Select Repositories"]
            UC3["Grant Permissions"]
        end

        subgraph Analysis["Analysis"]
            UC4["Trigger Analysis"]
            UC5["Detect Project Type"]
            UC6["Extract Env Variables"]
            UC7["Scan for Services"]
            UC8["Detect Monorepo"]
        end

        subgraph Organization["Organization"]
            UC9["Create Repo Group"]
            UC10["Add Repos to Group"]
            UC11["Batch Deploy Group"]
        end

        subgraph Config["Configuration"]
            UC12["Set Default Branch"]
            UC13["Configure Env Vars"]
            UC14["Enable Auto-Deploy"]
        end
    end

    Dev --> UC1
    GHApp --> UC2 --> UC3

    Dev --> UC4
    UC4 --> UC5
    UC4 --> UC6
    UC4 --> UC7
    UC4 --> UC8

    Dev --> UC9 --> UC10 --> UC11

    Dev --> UC12
    Dev --> UC13
    Dev --> UC14

    style Connect fill:#24283b,stroke:#7aa2f7
    style Analysis fill:#24283b,stroke:#bb9af7
    style Organization fill:#24283b,stroke:#9ece6a
    style Config fill:#24283b,stroke:#e0af68
```

## Infrastructure Management Use Cases

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
flowchart TB
    subgraph Actors
        Dev["👤 Developer"]
        Scheduler["⏰ Celery Beat"]
    end

    subgraph InfraCases["Infrastructure Use Cases"]
        subgraph Monitoring["State Monitoring"]
            UC1["View Dashboard"]
            UC2["List Resources by Provider"]
            UC3["View Resource Details"]
            UC4["Check Health Status"]
        end

        subgraph Drift["Drift Detection"]
            UC5["Manual Drift Check"]
            UC6["Scheduled Drift Check"]
            UC7["View Drift Report"]
            UC8["Reconcile Drift"]
        end

        subgraph Export["Export & Compliance"]
            UC9["Export as JSON"]
            UC10["Export as YAML"]
            UC11["Export as CSV"]
            UC12["Export as Terraform"]
            UC13["Download SBOM"]
        end

        subgraph Sync["State Sync"]
            UC14["Sync Single Deployment"]
            UC15["Sync All Deployments"]
            UC16["Force Refresh"]
        end
    end

    Dev --> UC1 --> UC2 --> UC3
    Dev --> UC4

    Dev --> UC5
    Scheduler --> UC6
    UC5 --> UC7
    UC6 --> UC7
    Dev --> UC8

    Dev --> UC9
    Dev --> UC10
    Dev --> UC11
    Dev --> UC12
    Dev --> UC13

    Dev --> UC14
    Scheduler --> UC15
    Dev --> UC16

    style Monitoring fill:#24283b,stroke:#7aa2f7
    style Drift fill:#24283b,stroke:#f7768e
    style Export fill:#24283b,stroke:#9ece6a
    style Sync fill:#24283b,stroke:#e0af68
```

## Security & Compliance Use Cases

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
flowchart TB
    subgraph Actors
        Dev["👤 Developer"]
        System["⚙️ System"]
    end

    subgraph SecurityCases["Security Use Cases"]
        subgraph Scanning["Security Scanning"]
            UC1["Run Secret Scan"]
            UC2["Run Vulnerability Scan"]
            UC3["Run IaC Security Scan"]
            UC4["Run Policy Check"]
            UC5["Generate SBOM"]
        end

        subgraph Review["Security Review"]
            UC6["View Scan Results"]
            UC7["View Vulnerabilities"]
            UC8["View Policy Violations"]
            UC9["View SBOM Contents"]
        end

        subgraph Credentials["Credential Management"]
            UC10["Add Cloud Credential"]
            UC11["Verify Credential"]
            UC12["Rotate Credential"]
            UC13["Remove Credential"]
        end

        subgraph Audit["Audit & Compliance"]
            UC14["View Audit Trail"]
            UC15["Export Compliance Report"]
            UC16["View Deployment History"]
        end
    end

    System --> UC1
    System --> UC2
    System --> UC3
    System --> UC4
    System --> UC5

    Dev --> UC6
    Dev --> UC7
    Dev --> UC8
    Dev --> UC9

    Dev --> UC10 --> UC11
    Dev --> UC12
    Dev --> UC13

    Dev --> UC14
    Dev --> UC15
    Dev --> UC16

    style Scanning fill:#24283b,stroke:#f7768e
    style Review fill:#24283b,stroke:#e0af68
    style Credentials fill:#24283b,stroke:#7aa2f7
    style Audit fill:#24283b,stroke:#9ece6a
```

## AI Assistant Use Cases

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
flowchart TB
    subgraph Actors
        Dev["👤 Developer"]
    end

    subgraph AICases["AI Assistant Use Cases"]
        subgraph Chat["Conversational AI"]
            UC1["Start Chat Session"]
            UC2["Ask About Deployment"]
            UC3["Get Error Diagnosis"]
            UC4["Request Optimization Tips"]
        end

        subgraph Intent["Intent Generation"]
            UC5["Generate Deployment Intent"]
            UC6["Review AI Suggestions"]
            UC7["Accept/Modify Intent"]
        end

        subgraph Refinement["Configuration Refinement"]
            UC8["Request Scaling Change"]
            UC9["Request Region Change"]
            UC10["Add/Remove Env Vars"]
            UC11["Change Resource Specs"]
        end

        subgraph Proposals["Infrastructure Proposals"]
            UC12["Describe Infrastructure Need"]
            UC13["Review AI Proposal"]
            UC14["Modify Proposal"]
            UC15["Accept & Deploy"]
        end
    end

    Dev --> UC1 --> UC2
    Dev --> UC3
    Dev --> UC4

    Dev --> UC5 --> UC6 --> UC7

    Dev --> UC8
    Dev --> UC9
    Dev --> UC10
    Dev --> UC11

    Dev --> UC12 --> UC13 --> UC14 --> UC15

    style Chat fill:#24283b,stroke:#bb9af7
    style Intent fill:#24283b,stroke:#7aa2f7
    style Refinement fill:#24283b,stroke:#9ece6a
    style Proposals fill:#24283b,stroke:#e0af68
```

## Actor Descriptions

| Actor | Type | Description |
|-------|------|-------------|
| **Developer** | Primary | End user deploying applications |
| **Admin** | Primary | Platform administrator managing quotas and settings |
| **GitHub** | External | Source code hosting, webhooks |
| **GitHub App** | External | Installed app for repository access |
| **Atlantis** | External | GitOps automation for Terraform |
| **Celery Beat** | System | Scheduled task executor |
| **System** | System | Internal automated processes |

## Use Case Priorities

| Priority | Use Cases |
|----------|-----------|
| **P0 - Critical** | Login, Deploy, View Logs, Destroy |
| **P1 - High** | Preview, Rollback, Manage Credentials, Check Drift |
| **P2 - Medium** | GitOps Deploy, Export, Chat with AI, Groups |
| **P3 - Low** | Batch Deploy, Custom Policies, Compliance Reports |

## Related Diagrams

- [Sequence Diagrams](./sequence-diagrams.md) - Detailed interaction flows
- [Component Overview](./component-overview.md) - System components
- [Data Flow](./data-flow.md) - Data transformations
