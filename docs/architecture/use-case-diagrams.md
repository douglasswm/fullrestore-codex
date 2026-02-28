# Use Case Diagrams

This document contains UML use case diagrams showing how users and systems interact with FullRestore.

## System Actors

| Actor | Type | Description |
|-------|------|-------------|
| **Developer** | Primary | End user who deploys applications |
| **GitHub** | External System | Source code hosting and webhooks |
| **Atlantis** | External System | GitOps automation for Terraform |
| **Claude AI** | External System | AI for code analysis and intent generation |
| **Cloud Provider** | External System | Infrastructure target (DO, CF, etc.) |

## Main Use Case Diagram

```mermaid
flowchart TB
    subgraph Actors
        dev((Developer))
        gh((GitHub))
        at((Atlantis))
    end

    subgraph "FullRestore Platform"
        subgraph "Authentication"
            uc1[Login via GitHub OAuth]
            uc2[Manage API Tokens]
            uc3[Install GitHub App]
        end

        subgraph "Repository Management"
            uc4[Browse Repositories]
            uc5[Analyze Repository]
            uc6[Scan for Services]
            uc7[Configure Auto-Deploy]
        end

        subgraph "Deployment Operations"
            uc8[Preview Deployment]
            uc9[Create Deployment]
            uc10[View Deployment Status]
            uc11[Stream Deployment Logs]
            uc12[Cancel Deployment]
            uc13[Teardown Deployment]
            uc14[Rollback Deployment]
            uc15[Batch Deploy]
        end

        subgraph "GitOps Workflow"
            uc16[Create GitOps PR]
            uc17[View Terraform Plan]
            uc18[Approve & Merge PR]
            uc19[Self-Correct Failed Plans]
        end

        subgraph "Infrastructure Management"
            uc20[View Infrastructure Dashboard]
            uc21[Sync Infrastructure State]
            uc22[Check for Drift]
            uc23[Export Infrastructure]
        end

        subgraph "Provider Management"
            uc24[Add Cloud Credentials]
            uc25[Verify Credentials]
            uc26[View Provider Health]
            uc27[Remove Credentials]
        end

        subgraph "AI Assistant"
            uc28[Chat with AI]
            uc29[Get Code Recommendations]
            uc30[Generate Infrastructure Proposals]
        end
    end

    %% Developer connections
    dev --> uc1
    dev --> uc3
    dev --> uc4
    dev --> uc5
    dev --> uc8
    dev --> uc9
    dev --> uc10
    dev --> uc13
    dev --> uc14
    dev --> uc16
    dev --> uc17
    dev --> uc18
    dev --> uc20
    dev --> uc24
    dev --> uc28

    %% GitHub connections
    gh --> uc7
    gh --> uc19

    %% Atlantis connections
    at --> uc17
    at --> uc19
```

## Detailed Use Cases by Category

### Authentication Use Cases

```mermaid
flowchart LR
    dev((Developer))

    subgraph "Authentication"
        uc1[Login via GitHub OAuth]
        uc2[Refresh Access Token]
        uc3[Logout]
        uc4[Install GitHub App]
        uc5[View GitHub App Status]
    end

    dev --> uc1
    dev --> uc3
    dev --> uc4
    dev --> uc5
    uc1 -.->|includes| uc2
```

| Use Case | Description | Preconditions | Postconditions |
|----------|-------------|---------------|----------------|
| Login via GitHub OAuth | User authenticates using GitHub account | User has GitHub account | User receives JWT tokens |
| Refresh Access Token | System refreshes expired access token | Valid refresh token exists | New access token issued |
| Logout | User ends session | User is logged in | Tokens invalidated |
| Install GitHub App | User installs app on repositories | User is logged in, has repos | App can access selected repos |

### Repository Use Cases

```mermaid
flowchart LR
    dev((Developer))
    gh((GitHub))

    subgraph "Repository Management"
        uc1[Browse Repositories]
        uc2[View Repository Details]
        uc3[Analyze Repository]
        uc4[Deep Scan for Services]
        uc5[Configure Auto-Deploy]
        uc6[Create Repository Group]
    end

    dev --> uc1
    dev --> uc2
    dev --> uc3
    dev --> uc4
    dev --> uc5
    dev --> uc6

    gh -.->|provides data| uc1
    uc3 -.->|extends| uc4
```

| Use Case | Description | Preconditions | Postconditions |
|----------|-------------|---------------|----------------|
| Browse Repositories | View list of accessible repos | GitHub App installed | Repos displayed with metadata |
| Analyze Repository | Detect project type and env vars | Repo selected | Analysis results available |
| Deep Scan for Services | Detect services in monorepo | Repo is monorepo | Service list with configs |
| Configure Auto-Deploy | Enable automatic deployment on push | Deployment exists | Webhook triggers redeploy |

### Deployment Use Cases

```mermaid
flowchart TB
    dev((Developer))
    gh((GitHub))

    subgraph "Deployment Operations"
        uc1[Preview Deployment]
        uc2[Create Deployment]
        uc3[View Deployment Status]
        uc4[Stream Deployment Logs]
        uc5[Cancel In-Progress Deployment]
        uc6[Redeploy Existing]
        uc7[Rollback to Previous Version]
        uc8[Teardown Deployment]
        uc9[Batch Deploy Multiple Repos]
        uc10[Multi-Service Deploy]
    end

    dev --> uc1
    dev --> uc2
    dev --> uc3
    dev --> uc4
    dev --> uc5
    dev --> uc6
    dev --> uc7
    dev --> uc8
    dev --> uc9
    dev --> uc10

    gh -.->|triggers| uc6

    uc1 -.->|precedes| uc2
    uc3 -.->|includes| uc4
    uc9 -.->|extends| uc2
    uc10 -.->|extends| uc2
```

| Use Case | Description | Preconditions | Postconditions |
|----------|-------------|---------------|----------------|
| Preview Deployment | See intent, diagram, and cost before deploying | Repo analyzed | Preview displayed |
| Create Deployment | Deploy repository to cloud | Credentials configured | Live URL returned |
| Stream Deployment Logs | View real-time deployment progress | Deployment in progress | Logs displayed |
| Cancel Deployment | Stop in-progress deployment | Status is not LIVE/FAILED | Deployment cancelled |
| Rollback Deployment | Restore previous deployment version | History available | Previous version restored |
| Teardown Deployment | Destroy deployed infrastructure | Deployment is LIVE | Resources destroyed |
| Batch Deploy | Deploy multiple repos at once | Multiple repos selected | All deployments created |

### GitOps Use Cases

```mermaid
flowchart LR
    dev((Developer))
    gh((GitHub))
    at((Atlantis))

    subgraph "GitOps Workflow"
        uc1[Enable GitOps Mode]
        uc2[Create GitOps PR]
        uc3[View Terraform Plan]
        uc4[Review Plan Output]
        uc5[Approve & Merge PR]
        uc6[Auto-Correct Failed Plan]
    end

    dev --> uc1
    dev --> uc2
    dev --> uc4
    dev --> uc5

    at --> uc3
    at --> uc6
    gh -.->|hosts| uc2
    gh -.->|triggers| uc3

    uc1 -.->|precedes| uc2
    uc2 -.->|triggers| uc3
    uc3 -.->|includes| uc4
    uc5 -.->|triggers apply| at
```

| Use Case | Description | Preconditions | Postconditions |
|----------|-------------|---------------|----------------|
| Enable GitOps Mode | Switch to PR-based workflow | Atlantis configured | GitOps enabled for deployment |
| Create GitOps PR | Create PR with Terraform code | GitOps enabled | PR created with IaC |
| View Terraform Plan | See planned infrastructure changes | PR created | Plan output visible |
| Approve & Merge PR | Merge PR to trigger apply | Plan reviewed | Infrastructure deployed |
| Auto-Correct Failed Plan | AI fixes plan errors automatically | Plan failed | Corrected plan pushed |

### Infrastructure Use Cases

```mermaid
flowchart LR
    dev((Developer))

    subgraph "Infrastructure Management"
        uc1[View Infrastructure Dashboard]
        uc2[View Resource Details]
        uc3[Sync Infrastructure State]
        uc4[Check for Configuration Drift]
        uc5[Export Infrastructure]
        uc6[Download Export File]
    end

    dev --> uc1
    dev --> uc2
    dev --> uc3
    dev --> uc4
    dev --> uc5

    uc1 -.->|includes| uc2
    uc5 -.->|includes| uc6
```

| Use Case | Description | Preconditions | Postconditions |
|----------|-------------|---------------|----------------|
| View Infrastructure Dashboard | See all deployed resources | Has deployments | Dashboard displayed |
| Sync Infrastructure State | Refresh state from cloud | Has LIVE deployments | State updated |
| Check for Drift | Compare actual vs desired state | State synced | Drift status shown |
| Export Infrastructure | Download infrastructure as file | Has infrastructure | Export file generated |

### Provider Use Cases

```mermaid
flowchart LR
    dev((Developer))

    subgraph "Provider Management"
        uc1[Add Cloud Credentials]
        uc2[Verify Credentials]
        uc3[View Provider Health]
        uc4[Update Credentials]
        uc5[Remove Credentials]
    end

    dev --> uc1
    dev --> uc2
    dev --> uc3
    dev --> uc4
    dev --> uc5

    uc1 -.->|includes| uc2
```

| Use Case | Description | Preconditions | Postconditions |
|----------|-------------|---------------|----------------|
| Add Cloud Credentials | Store encrypted provider token | User logged in | Credentials stored |
| Verify Credentials | Test credentials against provider API | Credentials exist | Validity confirmed |
| View Provider Health | Check provider API status | Credentials exist | Health status shown |
| Remove Credentials | Delete stored credentials | Credentials exist | Credentials removed |

### AI Assistant Use Cases

```mermaid
flowchart LR
    dev((Developer))

    subgraph "AI Assistant"
        uc1[Start Chat Session]
        uc2[Ask Code Questions]
        uc3[Get Deployment Recommendations]
        uc4[Generate Infrastructure Proposal]
        uc5[View Chat History]
    end

    dev --> uc1
    dev --> uc2
    dev --> uc3
    dev --> uc4
    dev --> uc5

    uc1 -.->|precedes| uc2
    uc1 -.->|precedes| uc3
    uc3 -.->|extends| uc4
```

| Use Case | Description | Preconditions | Postconditions |
|----------|-------------|---------------|----------------|
| Start Chat Session | Begin conversation with AI | Repo selected (optional) | Session created |
| Ask Code Questions | Get help understanding code | Session active | AI response received |
| Get Deployment Recommendations | AI suggests deployment config | Repo analyzed | Recommendations shown |
| Generate Infrastructure Proposal | AI creates full IaC proposal | Requirements provided | Proposal generated |

## Use Case Relationships

### Include Relationships

```mermaid
flowchart TB
    subgraph "Includes"
        A[Create Deployment] -->|includes| B[Analyze Repository]
        A -->|includes| C[Generate Intent]
        A -->|includes| D[Run Security Scan]
        A -->|includes| E[Execute Terraform]

        F[GitOps Deploy] -->|includes| G[Create PR]
        F -->|includes| H[Run Atlantis Plan]
    end
```

### Extend Relationships

```mermaid
flowchart TB
    subgraph "Extends"
        A[Batch Deploy] -->|extends| B[Create Deployment]
        C[Multi-Service Deploy] -->|extends| B
        D[Auto-Deploy on Push] -->|extends| E[Redeploy]
        F[Self-Correct Plan] -->|extends| G[GitOps Deploy]
    end
```

## Related Documentation

- [Sequence Diagrams](./sequence-diagrams.md) - Detailed workflow interactions
- [Class Diagrams](./class-diagrams.md) - System structure
- [API Reference](./api-reference.md) - Endpoint mapping to use cases
