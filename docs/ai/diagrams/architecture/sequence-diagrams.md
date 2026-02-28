# Sequence Diagrams

Detailed interaction flows for FullRestore's key workflows.

## 1. Standard Deployment Flow

Complete flow from user request to live URL:

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
sequenceDiagram
    autonumber
    participant U as 👤 User
    participant FE as Frontend
    participant API as FastAPI
    participant W as Celery Worker
    participant AS as AnalysisService
    participant CS as CognitiveService
    participant SY as Synthesizer
    participant SP as SecurityPipeline
    participant SB as Sandbox
    participant S3 as S3/MinIO
    participant DO as DigitalOcean

    rect rgb(36, 40, 59)
        Note over U,API: Control Plane
        U->>FE: Click "Deploy"
        FE->>API: POST /api/deployments
        API->>API: Validate JWT
        API->>API: Check quotas
        API->>API: Create deployment record
        API->>W: Queue deploy_task
        API-->>FE: 202 {task_id, deployment_id}
        FE->>API: WebSocket connect
        API-->>FE: Connection established
    end

    rect rgb(36, 40, 59)
        Note over W,CS: Cognitive Plane
        W->>AS: analyze_repository(repo_url, branch)
        AS->>AS: Clone/fetch repository
        AS->>AS: Detect project type
        AS->>AS: Extract env vars
        AS-->>W: AnalysisResult
        W-->>API: status: ANALYZING
        API-->>FE: WebSocket: status_update

        W->>CS: generate_intent(analysis, provider)
        CS->>CS: Load BAML template
        CS->>CS: Call Claude API
        CS->>CS: Parse to Pydantic
        CS-->>W: DeploymentIntent
        W-->>API: status: GENERATING
        API-->>FE: WebSocket: status_update
    end

    rect rgb(36, 40, 59)
        Note over W,SY: Synthesis Plane
        W->>SY: generate_terraform(intent)
        SY->>SY: Select provider synthesizer
        SY->>SY: Generate main.tf
        SY->>SY: Generate variables.tf
        SY->>SY: Generate outputs.tf
        SY-->>W: TerraformOutput
        W-->>API: status: PROVISIONING
        API-->>FE: WebSocket: status_update
    end

    rect rgb(36, 40, 59)
        Note over W,DO: Execution Plane
        W->>SP: run_full_scan(terraform)
        SP->>SP: Gitleaks scan
        SP->>SP: Trivy scan
        SP->>SP: Checkov scan
        SP->>SP: OPA policy check
        SP->>SP: Generate SBOM
        SP-->>W: SecurityResult

        alt Security Failed
            W-->>API: status: FAILED
            API-->>FE: WebSocket: failed
            FE-->>U: Show security errors
        end

        W->>SB: execute(terraform, credentials)
        SB->>SB: Create container
        SB->>SB: tofu init
        SB->>SB: tofu plan

        loop Stream logs
            SB-->>W: Log line
            W-->>API: Log entry
            API-->>FE: WebSocket: log
            FE-->>U: Display log
        end

        SB->>SB: tofu apply
        SB->>DO: Create resources
        DO-->>SB: Resources created
        SB->>SB: tofu output
        SB->>S3: Upload state
        SB-->>W: {live_url, outputs}

        W-->>API: status: LIVE, live_url
        API-->>FE: WebSocket: completed
        FE-->>U: Show live URL 🎉
    end
```

## 2. Preview Deployment Flow

Preview without actual deployment:

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
sequenceDiagram
    autonumber
    participant U as 👤 User
    participant FE as Frontend
    participant API as FastAPI
    participant AS as AnalysisService
    participant CS as CognitiveService
    participant SY as Synthesizer

    U->>FE: Select repository
    U->>FE: Choose provider & tier
    FE->>API: POST /api/deployments/preview

    API->>API: Validate JWT

    API->>AS: analyze_repository(repo_url, branch)
    AS-->>API: AnalysisResult

    API->>CS: generate_intent(analysis, provider)
    CS-->>API: DeploymentIntent

    API->>SY: synthesize(intent)
    SY->>SY: Generate Terraform
    SY->>SY: Calculate cost
    SY-->>API: SynthesisResult

    API-->>FE: DeploymentPreview
    FE-->>U: Show intent + ASCII diagram + cost

    alt User Confirms
        U->>FE: Click "Confirm Deploy"
        FE->>API: POST /api/deployments
        Note over API: Standard deployment flow begins
    else User Modifies
        U->>FE: Adjust settings
        FE->>API: POST /api/deployments/preview
        Note over API: Re-generate preview
    else User Cancels
        U->>FE: Click "Cancel"
        FE-->>U: Return to selection
    end
```

## 3. GitOps/Atlantis Deployment Flow

PR-based GitOps workflow:

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
sequenceDiagram
    autonumber
    participant U as 👤 User
    participant FE as Frontend
    participant API as FastAPI
    participant GH as GitHub
    participant AT as Atlantis
    participant W as Worker

    rect rgb(36, 40, 59)
        Note over U,GH: PR Creation
        U->>FE: Enable GitOps mode
        U->>FE: Click "Deploy"
        FE->>API: POST /api/deployments (use_gitops=true)

        API->>API: Generate DeploymentIntent
        API->>API: Synthesize Terraform

        API->>GH: Create branch (fullrestore/deploy-xxx)
        API->>GH: Commit terraform files
        API->>GH: Create Pull Request
        GH-->>API: PR #123 created

        API-->>FE: {pr_url, status: PENDING}
        FE-->>U: Show PR link
    end

    rect rgb(36, 40, 59)
        Note over GH,AT: Atlantis Plan
        GH->>AT: PR opened webhook
        AT->>AT: Clone repository
        AT->>AT: tofu init
        AT->>AT: tofu plan
        AT->>GH: Comment with plan output
        AT->>API: POST /api/webhooks/atlantis (plan_complete)

        API-->>FE: WebSocket: plan_complete
        FE-->>U: Show plan output
    end

    alt Plan Failed
        rect rgb(36, 40, 59)
            Note over API,W: Self-Correction Loop
            API->>W: Queue correction task
            W->>W: Analyze error
            W->>W: Generate fix with AI
            W->>GH: Push corrected files
            Note over GH,AT: Atlantis re-plans
        end
    end

    rect rgb(36, 40, 59)
        Note over U,AT: Approval & Apply
        U->>FE: Review plan
        U->>FE: Click "Approve & Merge"
        FE->>API: POST /api/deployments/{id}/pr/approve
        API->>GH: Merge PR

        GH->>AT: PR merged webhook
        AT->>AT: tofu apply
        AT->>GH: Comment with apply output
        AT->>API: POST /api/webhooks/atlantis (apply_complete)

        API-->>FE: WebSocket: apply_complete
        FE-->>U: Deployment LIVE 🎉
    end
```

## 4. GitHub OAuth Authentication Flow

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
sequenceDiagram
    autonumber
    participant U as 👤 User
    participant FE as Frontend
    participant API as FastAPI
    participant Redis as Redis
    participant GH as GitHub
    participant DB as PostgreSQL

    U->>FE: Click "Login with GitHub"
    FE->>API: GET /api/auth/github

    API->>API: Generate state token
    API->>Redis: Store state (5 min TTL)
    API-->>FE: {oauth_url}

    FE->>GH: Redirect to OAuth
    U->>GH: Authorize application
    GH->>FE: Redirect to /auth/callback?code=xxx&state=yyy

    FE->>API: GET /api/auth/github/callback?code=xxx&state=yyy

    API->>Redis: Validate state token
    Redis-->>API: State valid

    API->>GH: POST /oauth/access_token
    GH-->>API: {access_token}

    API->>GH: GET /user
    GH-->>API: User profile

    API->>DB: Find or create user
    DB-->>API: User record

    API->>API: Generate JWT tokens

    API->>GH: GET /user/installations
    GH-->>API: GitHub App status

    API-->>FE: {access_token, refresh_token, user, github_app}

    FE->>FE: Store tokens (Zustand)
    FE->>FE: Redirect to dashboard
    FE-->>U: Welcome! 🎉
```

## 5. Token Refresh Flow

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
sequenceDiagram
    autonumber
    participant FE as Frontend
    participant API as FastAPI
    participant Redis as Redis

    FE->>API: Request with expired access_token
    API-->>FE: 401 Unauthorized

    FE->>FE: Check refresh_token exists

    FE->>API: POST /api/auth/refresh {refresh_token}

    API->>API: Decode refresh_token
    API->>Redis: Check if blacklisted

    alt Token blacklisted
        API-->>FE: 401 Invalid token
        FE->>FE: Clear tokens
        FE->>FE: Redirect to login
    else Token valid
        API->>API: Generate new access_token
        API-->>FE: {access_token}

        FE->>FE: Update stored token
        FE->>API: Retry original request
        API-->>FE: Success response
    end
```

## 6. Auto-Deploy (Webhook) Flow

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
sequenceDiagram
    autonumber
    participant Dev as 👤 Developer
    participant GH as GitHub
    participant API as FastAPI
    participant Redis as Redis
    participant DB as PostgreSQL
    participant W as Worker

    Dev->>GH: git push origin main
    GH->>API: POST /api/webhooks/github (push event)

    API->>API: Verify webhook signature (HMAC)

    API->>Redis: Check idempotency key
    alt Duplicate delivery
        API-->>GH: 200 OK (already processed)
    end

    API->>Redis: Mark delivery processed (1hr TTL)

    API->>DB: Find deployments WHERE auto_deploy=true AND branch=main
    DB-->>API: List of deployments

    loop For each deployment
        API->>API: Verify branch matches
        API->>W: Queue webhook_redeploy_task
    end

    API-->>GH: 200 OK

    Note over W: Standard deployment flow
    W->>W: deploy()
    W->>DB: Update commit_sha
```

## 7. Rollback Flow

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
sequenceDiagram
    autonumber
    participant U as 👤 User
    participant FE as Frontend
    participant API as FastAPI
    participant W as Worker
    participant DB as PostgreSQL
    participant S3 as S3
    participant SB as Sandbox

    U->>FE: View deployment history
    FE->>API: GET /api/deployments/{id}/history
    API->>DB: Get deployment history
    DB-->>API: List of versions
    API-->>FE: History with versions
    FE-->>U: Display version list

    U->>FE: Click "Rollback to v2"
    FE->>API: POST /api/deployments/{id}/rollback {target_version: 2}

    API->>DB: Get history entry for v2
    DB-->>API: History entry (intent + state)

    API->>W: Queue rollback_task
    API-->>FE: 202 Accepted

    W->>DB: Update status: ROLLING_BACK
    W-->>API: Status update
    API-->>FE: WebSocket: status_update

    W->>S3: Get state snapshot for v2
    S3-->>W: Terraform state

    W->>SB: execute(restored_terraform, credentials)
    SB->>SB: tofu init
    SB->>SB: tofu apply (with old state)
    SB-->>W: Success

    W->>DB: Save new history entry (v4)
    W->>DB: Update status: LIVE
    W-->>API: Complete

    API-->>FE: WebSocket: completed
    FE-->>U: Rollback successful 🎉
```

## 8. Infrastructure State Sync Flow

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
sequenceDiagram
    autonumber
    participant Beat as ⏰ Celery Beat
    participant W as Worker
    participant DB as PostgreSQL
    participant S3 as S3
    participant DO as DigitalOcean
    participant API as FastAPI
    participant FE as Frontend

    Note over Beat: Every 5 minutes
    Beat->>W: sync_all_states task

    W->>DB: Get all LIVE deployments
    DB-->>W: List of deployments

    loop For each deployment
        W->>S3: Download terraform state
        S3-->>W: State file

        W->>W: Parse state resources
        W->>DO: GET /v2/apps/{id}
        DO-->>W: Current resource state

        W->>W: Compare states

        alt Drift detected
            W->>DB: Update drift_detected=true
            W->>DB: Create notification
            W-->>API: Drift event
            API-->>FE: WebSocket: drift_detected
            FE-->>FE: Show notification
        end

        W->>DB: Update infrastructure_state
    end
```

## 9. AI Chat Streaming Flow

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
sequenceDiagram
    autonumber
    participant U as 👤 User
    participant FE as Frontend
    participant WS as WebSocket
    participant API as FastAPI
    participant CS as CognitiveService
    participant Claude as Claude API

    U->>FE: Type message
    U->>FE: Press Enter

    FE->>FE: Add user message (optimistic)
    FE->>FE: Show typing indicator

    FE->>WS: Send message
    WS->>API: {type: "message", content: "..."}

    API->>API: Create message record
    API->>CS: stream_chat_response(messages)

    CS->>Claude: Stream request

    loop For each token
        Claude-->>CS: Token
        CS-->>API: Token
        API-->>WS: {type: "token", content: "..."}
        WS-->>FE: Token
        FE->>FE: Append to streaming content
        FE-->>U: Update display
    end

    Claude-->>CS: Stream complete
    CS-->>API: Final content
    API->>API: Save assistant message
    API-->>WS: {type: "complete", message_id: "..."}
    WS-->>FE: Complete
    FE->>FE: Finalize message
    FE->>FE: Hide typing indicator
```

## 10. SBOM Download Flow

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
sequenceDiagram
    autonumber
    participant U as 👤 User
    participant FE as Frontend
    participant API as FastAPI
    participant SVC as SBOMService
    participant DB as PostgreSQL
    participant S3 as S3/MinIO

    U->>FE: Click "Download SBOM"
    FE->>API: GET /api/deployments/{id}/sbom

    API->>API: Validate JWT
    API->>API: Check user owns deployment

    API->>SVC: get_sbom(deployment_id)
    SVC->>DB: Get sbom_record
    DB-->>SVC: {sbom_s3_key, package_count, vuln_summary}

    SVC->>S3: Generate presigned URL (1hr TTL)
    S3-->>SVC: Signed URL

    SVC-->>API: SBOMDownloadResponse
    API-->>FE: {download_url, package_count, vulnerabilities}

    FE->>FE: Open download URL
    FE->>S3: GET presigned URL
    S3-->>FE: SBOM JSON file

    FE-->>U: File downloaded 📄
```

## 11. Destroy Deployment Flow

```mermaid
%%{init: {'theme': 'dark', 'themeVariables': { 'primaryColor': '#7aa2f7', 'primaryTextColor': '#c0caf5', 'primaryBorderColor': '#414868', 'lineColor': '#565f89', 'secondaryColor': '#24283b', 'tertiaryColor': '#1a1b26'}}}%%
sequenceDiagram
    autonumber
    participant U as 👤 User
    participant FE as Frontend
    participant API as FastAPI
    participant W as Worker
    participant DB as PostgreSQL
    participant S3 as S3
    participant SB as Sandbox
    participant DO as DigitalOcean

    U->>FE: Click "Destroy"
    FE->>FE: Show confirmation modal
    U->>FE: Confirm destruction

    FE->>API: DELETE /api/deployments/{id}

    API->>API: Validate JWT
    API->>DB: Update status: DESTROYING
    API->>W: Queue destroy_task
    API-->>FE: 202 Accepted

    FE->>API: WebSocket connect

    W->>S3: Download terraform state
    S3-->>W: State file

    W->>SB: destroy(terraform, credentials)
    SB->>SB: tofu init
    SB->>SB: tofu destroy

    loop Stream logs
        SB-->>W: Log line
        W-->>API: Log entry
        API-->>FE: WebSocket: log
        FE-->>U: Display log
    end

    SB->>DO: Delete resources
    DO-->>SB: Resources deleted

    SB-->>W: Destroy complete

    W->>S3: Delete terraform state
    W->>S3: Delete SBOM
    W->>DB: Update status: DESTROYED
    W->>DB: Delete sbom_record

    W-->>API: Complete
    API-->>FE: WebSocket: destroyed
    FE-->>U: Deployment destroyed 🗑️
```

## Sequence Diagram Legend

| Symbol | Meaning |
|--------|---------|
| `-->>` | Async response |
| `->>` | Sync request |
| `rect` | Grouped operations |
| `loop` | Repeated operations |
| `alt` | Alternative paths |
| `Note` | Explanatory note |

## Related Diagrams

- [Use Case Diagrams](./use-case-diagrams.md) - Actor interactions
- [Data Flow](./data-flow.md) - Data transformations
- [Component Overview](./component-overview.md) - System architecture
- [Security Pipeline](../security/security-pipeline.md) - Security flow
