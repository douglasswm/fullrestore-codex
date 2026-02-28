# Sequence Diagrams

This document contains UML sequence diagrams for FullRestore's key workflows.

## Deployment Workflows

### Standard Deployment Flow

This diagram shows the complete flow from user request to live URL:

```mermaid
sequenceDiagram
    autonumber
    participant U as User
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

    U->>FE: Click "Deploy"
    FE->>API: POST /api/deployments
    API->>API: Validate JWT
    API->>API: Check quotas
    API->>API: Create deployment record
    API->>W: Queue deploy_task
    API-->>FE: 202 {task_id, deployment_id}

    FE->>API: WebSocket connect
    API-->>FE: Connection established

    Note over W: CONTROL PLANE COMPLETE

    W->>AS: analyze_repository(repo_url, branch)
    AS->>AS: Clone/fetch repository
    AS->>AS: Detect project type
    AS->>AS: Extract env vars
    AS-->>W: AnalysisResult
    W-->>API: status: ANALYZING
    API-->>FE: WebSocket: status_update

    Note over W: COGNITIVE PLANE

    W->>CS: generate_intent(analysis, provider)
    CS->>CS: Load prompt template
    CS->>CS: Build prompt with analysis
    CS->>CS: Call Claude API
    CS->>CS: Parse response to Pydantic
    CS-->>W: DeploymentIntent
    W-->>API: status: GENERATING
    API-->>FE: WebSocket: status_update

    Note over W: SYNTHESIS PLANE

    W->>SY: generate_terraform(intent)
    SY->>SY: Select provider synthesizer
    SY->>SY: Generate main.tf
    SY->>SY: Generate variables.tf
    SY->>SY: Generate outputs.tf
    SY-->>W: TerraformOutput
    W-->>API: status: PROVISIONING
    API-->>FE: WebSocket: status_update

    Note over W: EXECUTION PLANE

    W->>SP: run_iac_only(terraform)
    SP->>SP: Checkov scan
    SP->>SP: OPA policy check
    SP-->>W: SecurityResult

    alt Security Failed
        W-->>API: status: FAILED
        API-->>FE: WebSocket: failed
        FE-->>U: Show security errors
    end

    W->>SB: execute(terraform, credentials)
    SB->>SB: Create work directory
    SB->>SB: Start container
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
    FE-->>U: Show live URL
```

### Preview Deployment Flow

This diagram shows the preview flow (no actual deployment):

```mermaid
sequenceDiagram
    autonumber
    participant U as User
    participant FE as Frontend
    participant API as FastAPI
    participant AS as AnalysisService
    participant CS as CognitiveService
    participant SY as Synthesizer

    U->>FE: Select repository
    FE->>API: POST /api/deployments/preview
    API->>API: Validate JWT

    API->>AS: analyze_repository(repo_url, branch)
    AS-->>API: AnalysisResult

    API->>CS: generate_intent(analysis, provider)
    CS-->>API: DeploymentIntent

    API->>SY: synthesize(intent)
    SY-->>API: SynthesisResult with cost

    API-->>FE: DeploymentPreview
    FE-->>U: Show intent + ASCII diagram + cost

    alt User Confirms
        U->>FE: Click "Confirm Deploy"
        FE->>API: POST /api/deployments
        Note over API: Standard deployment flow begins
    else User Cancels
        U->>FE: Click "Cancel"
        FE-->>U: Return to selection
    end
```

### GitOps/Atlantis Deployment Flow

This diagram shows the PR-based GitOps workflow:

```mermaid
sequenceDiagram
    autonumber
    participant U as User
    participant FE as Frontend
    participant API as FastAPI
    participant GH as GitHub
    participant AT as Atlantis
    participant W as Worker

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

    Note over GH,AT: Atlantis webhook triggered

    GH->>AT: PR opened webhook
    AT->>AT: Clone repository
    AT->>AT: tofu init
    AT->>AT: tofu plan
    AT->>GH: Comment with plan output
    AT->>API: POST /api/webhooks/atlantis (plan complete)

    API-->>FE: WebSocket: plan_complete
    FE-->>U: Show plan output

    alt Plan Failed
        Note over AT,API: Self-correction loop
        API->>W: Queue correction task
        W->>W: Analyze error
        W->>W: Generate fix with AI
        W->>GH: Push corrected files
        Note over GH,AT: Atlantis re-plans
    end

    U->>FE: Review plan
    U->>FE: Click "Approve & Merge"
    FE->>API: POST /api/deployments/{id}/pr/approve
    API->>GH: Merge PR

    GH->>AT: PR merged webhook
    AT->>AT: tofu apply
    AT->>GH: Comment with apply output
    AT->>API: POST /api/webhooks/atlantis (apply complete)

    API-->>FE: WebSocket: apply_complete
    FE-->>U: Deployment LIVE
```

### Auto-Deploy (Webhook) Flow

This diagram shows automatic deployment triggered by git push:

```mermaid
sequenceDiagram
    autonumber
    participant Dev as Developer
    participant GH as GitHub
    participant API as FastAPI
    participant Redis as Redis
    participant DB as PostgreSQL
    participant W as Worker

    Dev->>GH: git push
    GH->>API: POST /api/webhooks/github (push event)

    API->>API: Verify webhook signature
    API->>Redis: Check idempotency key

    alt Duplicate delivery
        API-->>GH: 200 OK (already processed)
    end

    API->>Redis: Mark delivery processed

    API->>DB: Find deployments with auto_deploy=true
    DB-->>API: List of deployments

    loop For each deployment
        API->>API: Check branch matches
        API->>W: Queue webhook_redeploy_task
    end

    API-->>GH: 200 OK

    Note over W: Standard deployment flow
    W->>W: deploy()
    W->>W: Update commit_sha
```

## Authentication Workflows

### GitHub OAuth Flow

```mermaid
sequenceDiagram
    autonumber
    participant U as User
    participant FE as Frontend
    participant API as FastAPI
    participant GH as GitHub
    participant DB as PostgreSQL

    U->>FE: Click "Login with GitHub"
    FE->>API: GET /api/auth/github
    API->>API: Generate state token
    API->>API: Store state in Redis
    API-->>FE: {oauth_url}

    FE->>GH: Redirect to OAuth
    U->>GH: Authorize application
    GH->>FE: Redirect to /auth/callback?code=xxx&state=yyy

    FE->>API: GET /api/auth/github/callback?code=xxx&state=yyy
    API->>API: Validate state token
    API->>GH: Exchange code for token
    GH-->>API: {access_token}

    API->>GH: GET /user
    GH-->>API: User profile

    API->>DB: Find or create user
    API->>API: Generate JWT tokens

    API->>GH: Check GitHub App installation
    GH-->>API: Installation status

    API-->>FE: {access_token, refresh_token, user, github_app}
    FE->>FE: Store tokens in Zustand
    FE->>FE: Redirect to dashboard
```

### Token Refresh Flow

```mermaid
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
        FE->>FE: Redirect to login
    end

    API->>API: Generate new access_token
    API-->>FE: {access_token}

    FE->>FE: Update stored token
    FE->>API: Retry original request
    API-->>FE: Success response
```

## Infrastructure Workflows

### Infrastructure State Sync

```mermaid
sequenceDiagram
    autonumber
    participant Celery as Celery Beat
    participant W as Worker
    participant DB as PostgreSQL
    participant S3 as S3
    participant DO as DigitalOcean

    Note over Celery: Every 5 minutes
    Celery->>W: sync_all_states task

    W->>DB: Get all LIVE deployments
    DB-->>W: List of deployments

    loop For each deployment
        W->>S3: Download terraform state
        S3-->>W: State file

        W->>W: Parse state resources
        W->>DO: Get actual resource state
        DO-->>W: Current state

        W->>W: Compare states

        alt Drift detected
            W->>DB: Update drift_detected=true
            W->>W: Create notification
        end

        W->>DB: Update infrastructure_state
    end
```

### Infrastructure Export Flow

```mermaid
sequenceDiagram
    autonumber
    participant U as User
    participant FE as Frontend
    participant API as FastAPI
    participant DB as PostgreSQL
    participant S3 as S3

    U->>FE: Click "Export"
    U->>FE: Select format (JSON/YAML/CSV/Terraform)
    FE->>API: POST /api/infrastructure/export

    API->>DB: Get infrastructure states
    DB-->>API: States data

    API->>API: Transform to requested format
    API->>S3: Upload export file
    S3-->>API: Export URL

    API->>DB: Create export record
    API-->>FE: {export_id, download_url}

    FE->>FE: Trigger download
    FE->>S3: GET presigned URL
    S3-->>FE: File content
```

## Chat/AI Assistant Workflow

### AI Chat Streaming Flow

```mermaid
sequenceDiagram
    autonumber
    participant U as User
    participant FE as Frontend
    participant WS as WebSocket
    participant API as FastAPI
    participant CS as CognitiveService
    participant Claude as Claude API

    U->>FE: Type message
    U->>FE: Press Enter

    FE->>FE: Add user message (optimistic)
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
```

## Rollback Workflow

```mermaid
sequenceDiagram
    autonumber
    participant U as User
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
    DB-->>API: History entry with intent + state

    API->>W: Queue rollback_task
    API-->>FE: 202 Accepted

    W->>DB: Update status: ROLLING_BACK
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
    FE-->>U: Rollback successful
```

## Related Documentation

- [Class Diagrams](./class-diagrams.md) - Classes involved in these flows
- [Logical Architecture](./logical-architecture.md) - Component organization
- [API Reference](./api-reference.md) - Endpoint details
