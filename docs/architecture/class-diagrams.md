# Class Diagrams

This document contains UML class diagrams for FullRestore's core models and services.

## Core Domain Models

### Deployment Models

```mermaid
classDiagram
    class User {
        +UUID id
        +int github_id
        +str github_username
        +str avatar_url
        +str email
        +int quota_deployments
        +int quota_repositories
        +int quota_concurrent
        +datetime created_at
        +datetime updated_at
    }

    class Deployment {
        +UUID id
        +UUID user_id
        +UUID repository_id
        +str repository_url
        +str branch
        +str commit_sha
        +DeploymentStatus status
        +JSON deployment_intent
        +str terraform_state_key
        +str live_url
        +str error_message
        +bool auto_deploy_enabled
        +TriggerType trigger_type
        +bool use_gitops
        +str gitops_branch
        +int pull_request_number
        +str pull_request_url
        +PullRequestStatus pull_request_status
        +str last_plan_output
        +PlanStatus last_plan_status
        +int correction_attempts
        +datetime created_at
        +datetime updated_at
    }

    class DeploymentStatus {
        <<enumeration>>
        PENDING
        ANALYZING
        GENERATING
        PROVISIONING
        DEPLOYING
        LIVE
        FAILED
        DESTROYING
        DESTROYED
        ROLLING_BACK
        CANCELLED
        UNKNOWN
    }

    class TriggerType {
        <<enumeration>>
        MANUAL
        WEBHOOK
        SCHEDULED
        ROLLBACK
    }

    class Repository {
        +UUID id
        +UUID user_id
        +int github_id
        +str full_name
        +str owner
        +str name
        +str default_branch
        +str description
        +ProjectType project_type
        +JSON detected_env_vars
        +bool auto_deploy_enabled
        +datetime last_analyzed
        +datetime created_at
    }

    class ProviderCredential {
        +UUID id
        +UUID user_id
        +CloudProvider provider
        +str encrypted_token
        +str token_hint
        +JSON metadata
        +bool is_valid
        +datetime last_verified
        +datetime created_at
    }

    User "1" --> "*" Deployment : owns
    User "1" --> "*" Repository : owns
    User "1" --> "*" ProviderCredential : owns
    Deployment "1" --> "1" Repository : deploys
    Deployment "*" --> "1" DeploymentStatus : has
    Deployment "*" --> "1" TriggerType : triggered_by
```

### DeploymentIntent Schema

```mermaid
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
        +List~str~ environment_variables
        +str build_command
        +str start_command
        +str output_directory
        +str dockerfile_path
        +DeploymentMode deployment_mode
        +str ascii_diagram
        +validate()
    }

    class ProjectType {
        <<enumeration>>
        NEXTJS
        NUXT
        REACT
        VUE
        ANGULAR
        SVELTE
        PYTHON
        DJANGO
        FLASK
        FASTAPI
        GO
        RUST
        NODEJS
        EXPRESS
        DOCKER
        STATIC
        UNKNOWN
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
        SERVERLESS
    }

    class ScalingTier {
        <<enumeration>>
        FREE
        STARTER
        PROFESSIONAL
        ENTERPRISE
    }

    class DeploymentMode {
        <<enumeration>>
        BUILDPACK
        DOCKERFILE
        COMPOSE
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
        +int cpu_threshold
    }

    DeploymentIntent --> ProjectType
    DeploymentIntent --> CloudProvider
    DeploymentIntent --> DeploymentTarget
    DeploymentIntent --> ScalingTier
    DeploymentIntent --> DeploymentMode
    DeploymentIntent --> ResourceSpec
    DeploymentIntent --> ScalingConfig
```

### Multi-Service Models

```mermaid
classDiagram
    class MonorepoAnalysis {
        +bool is_monorepo
        +WorkspaceType workspace_type
        +List~DetectedService~ services
        +List~DetectedEnvVar~ shared_env_vars
    }

    class WorkspaceType {
        <<enumeration>>
        PNPM
        TURBOREPO
        NX
        LERNA
        NPM_WORKSPACES
        YARN_WORKSPACES
        NONE
    }

    class DetectedService {
        +str name
        +str path
        +ProjectType project_type
        +DeploymentMode deployment_mode
        +str dockerfile_path
        +int exposed_port
        +str build_command
        +str start_command
        +List~DetectedEnvVar~ env_vars
        +List~str~ dependencies
    }

    class DetectedEnvVar {
        +str name
        +str default_value
        +EnvVarClassification classification
        +bool is_required
        +str description
    }

    class EnvVarClassification {
        <<enumeration>>
        DATABASE_URL
        API_KEY
        SECRET
        PUBLIC_URL
        PORT
        FEATURE_FLAG
        UNKNOWN
    }

    class MultiServiceIntent {
        +str version
        +List~ServiceIntent~ services
        +List~SharedResource~ shared_resources
        +DependencyGraph dependency_graph
    }

    MonorepoAnalysis --> WorkspaceType
    MonorepoAnalysis "1" --> "*" DetectedService
    MonorepoAnalysis "1" --> "*" DetectedEnvVar
    DetectedService --> ProjectType
    DetectedService --> DeploymentMode
    DetectedService "1" --> "*" DetectedEnvVar
    DetectedEnvVar --> EnvVarClassification
    MultiServiceIntent "1" --> "*" DetectedService
```

## Services Layer

### Core Services

```mermaid
classDiagram
    class AnalysisService {
        -GitHubService github_service
        +analyze_repository(repo_url, branch) AnalysisResult
        +detect_all_services(repo_url, branch) MonorepoAnalysis
        -_detect_project_type(files) ProjectType
        -_detect_workspace_type(files) WorkspaceType
        -_find_service_roots(files) List~str~
        -_analyze_service_at_path(path, files) DetectedService
        -_extract_env_vars(files) List~DetectedEnvVar~
        -_analyze_dockerfile(content) DockerfileInfo
    }

    class CognitiveService {
        -str api_key
        -str model
        -Dict templates
        +generate_intent(analysis, credentials) DeploymentIntent
        +estimate_cost(intent) CostEstimate
        +stream_chat_response(messages) AsyncIterator
        +generate_infrastructure_proposal(request) InfrastructureProposal
        -_call_claude(prompt) str
        -_load_template(name) str
        -_substitute_template(template, vars) str
        -_sanitize_user_message(message) str
    }

    class ExecutionService {
        -CognitiveService cognitive_service
        -AnalysisService analysis_service
        -SecurityPipeline security_pipeline
        -DockerRuntime docker_runtime
        +deploy(deployment_id, credentials) DeploymentResult
        +destroy(deployment_id, credentials) void
        +batch_deploy(deployments) List~DeploymentResult~
        +bulk_destroy(deployment_ids) void
        -_run_security_pipeline(terraform) SecurityResult
        -_execute_in_sandbox(terraform, credentials) SandboxResult
    }

    class DeploymentService {
        -AsyncSession db
        +create_deployment(user_id, params) Deployment
        +get_deployment(deployment_id) Deployment
        +get_user_deployments(user_id, pagination) List~Deployment~
        +update_deployment_status(deployment_id, status, outputs) void
        +delete_deployment(deployment_id) void
        +update_gitops_fields(deployment_id, fields) void
        +get_by_pr_number(repo_url, pr_number) Deployment
        +increment_correction_attempts(deployment_id) int
    }

    class GitHubService {
        -str app_id
        -str private_key
        -Dict token_cache
        +list_installation_repos(installation_id) List~Repository~
        +get_repository(owner, repo) Repository
        +get_file_content(repo, path, branch) str
        +list_files(repo, path, branch) List~str~
        +create_branch(repo, branch, from_branch) void
        +create_or_update_file(repo, path, content, message) void
        +create_pull_request(repo, branch, title, body) PullRequest
        +merge_pull_request(repo, pr_number) void
        -_generate_app_jwt() str
        -_get_installation_token(installation_id) str
    }

    AnalysisService --> GitHubService
    CognitiveService --> AnalysisService
    ExecutionService --> CognitiveService
    ExecutionService --> AnalysisService
```

### Synthesizers

```mermaid
classDiagram
    class BaseSynthesizer {
        <<abstract>>
        +generate_terraform(intent)* TerraformOutput
        +validate_credentials(credentials)* bool
        +estimate_cost(intent)* CostEstimate
        +synthesize(intent) SynthesisResult
        #_generate_backend_config(deployment_id) str
        #_format_terraform(content) str
    }

    class TerraformOutput {
        +str main_tf
        +str variables_tf
        +str outputs_tf
        +str terraform_tfvars
        +str provider_tf
        +Dict~str,str~ additional_files
    }

    class SynthesisResult {
        +TerraformOutput terraform_code
        +CostEstimate estimated_cost
        +List~str~ warnings
    }

    class CostEstimate {
        +float monthly_cost_usd
        +Dict~str,float~ breakdown
        +str tier_name
    }

    class DigitalOceanSynthesizer {
        +generate_terraform(intent) TerraformOutput
        +validate_credentials(credentials) bool
        +estimate_cost(intent) CostEstimate
        -_generate_app_platform(intent) str
        -_generate_droplet(intent) str
        -_generate_database(intent) str
        -_generate_kubernetes(intent) str
        -_get_instance_size(tier) str
        -_get_region_slug(region) str
    }

    class CloudflareSynthesizer {
        +generate_terraform(intent) TerraformOutput
        +validate_credentials(credentials) bool
        +estimate_cost(intent) CostEstimate
        -_generate_pages(intent) str
        -_generate_workers(intent) str
    }

    class SynthesizerFactory {
        -Dict~str,Type~ _synthesizers
        +get_synthesizer(provider) BaseSynthesizer
        +register(provider, synthesizer_class) void
        +list_providers() List~str~
    }

    BaseSynthesizer <|-- DigitalOceanSynthesizer
    BaseSynthesizer <|-- CloudflareSynthesizer
    BaseSynthesizer --> TerraformOutput
    BaseSynthesizer --> SynthesisResult
    BaseSynthesizer --> CostEstimate
    SynthesizerFactory --> BaseSynthesizer : creates
```

### Security Pipeline

```mermaid
classDiagram
    class SecurityPipeline {
        -GitleaksScanner gitleaks
        -TrivyScanner trivy
        -CheckovScanner checkov
        -OPAScanner opa
        -SBOMGenerator sbom
        +run_full_scan(repo_path, terraform_path) SecurityPipelineResult
        +run_iac_only(terraform_path) SecurityPipelineResult
        -_aggregate_results(results) SecurityPipelineResult
    }

    class SecurityPipelineResult {
        +SecurityResult gitleaks_result
        +SecurityResult trivy_result
        +SecurityResult checkov_result
        +SecurityResult opa_result
        +SBOMResult sbom_result
        +bool passed
        +str message
        +get_blocking_issues() List~str~
    }

    class BaseSecurityScanner {
        <<abstract>>
        +str name
        +bool should_block
        +scan(path)* SecurityResult
        #_parse_output(output) List~Finding~
    }

    class SecurityResult {
        +bool passed
        +str message
        +bool should_block
        +str error
        +List~Finding~ findings
        +List~Vulnerability~ vulnerabilities
        +List~FailedCheck~ failed_checks
        +List~PolicyViolation~ violations
    }

    class GitleaksScanner {
        +scan(repo_path) SecurityResult
        -_run_gitleaks(path) str
    }

    class TrivyScanner {
        +scan(image_or_path) SecurityResult
        -_run_trivy(target) str
        -_parse_vulnerabilities(output) List~Vulnerability~
    }

    class CheckovScanner {
        +scan(terraform_path) SecurityResult
        -_run_checkov(path) str
        -_parse_failed_checks(output) List~FailedCheck~
    }

    class OPAScanner {
        +scan(terraform_path) SecurityResult
        -_run_opa(path, policy) str
        -_load_policies() List~Policy~
    }

    class SBOMGenerator {
        +generate(image_or_path) SBOMResult
        -_run_syft(target) str
        -_upload_to_s3(sbom) str
    }

    BaseSecurityScanner <|-- GitleaksScanner
    BaseSecurityScanner <|-- TrivyScanner
    BaseSecurityScanner <|-- CheckovScanner
    BaseSecurityScanner <|-- OPAScanner
    BaseSecurityScanner --> SecurityResult
    SecurityPipeline --> GitleaksScanner
    SecurityPipeline --> TrivyScanner
    SecurityPipeline --> CheckovScanner
    SecurityPipeline --> OPAScanner
    SecurityPipeline --> SBOMGenerator
    SecurityPipeline --> SecurityPipelineResult
```

### Sandbox Execution

```mermaid
classDiagram
    class DockerRuntime {
        -SandboxConfig config
        -S3Client s3_client
        +execute(terraform_files, credentials, deployment_id) SandboxResult
        +destroy(terraform_state_key, credentials) SandboxResult
        -_create_work_dir(terraform_files) str
        -_build_env_vars(credentials) Dict
        -_run_container(work_dir, env_vars, command) ContainerResult
        -_extract_outputs(work_dir) Dict
        -_upload_state(work_dir, deployment_id) str
        -_cleanup(work_dir, container_id) void
        -_validate_credentials(credentials) void
    }

    class SandboxConfig {
        +str image
        +int timeout_seconds
        +str memory_limit
        +str cpu_limit
        +str network
        +str storage_limit
        +str work_dir
    }

    class SandboxResult {
        +bool success
        +str output
        +str error
        +Dict outputs
        +str state_key
        +str live_url
    }

    class TofuExecutor {
        -str work_dir
        -Dict env_vars
        +init() CommandResult
        +validate() CommandResult
        +plan() PlanResult
        +apply() CommandResult
        +destroy() CommandResult
        +output() Dict
        +state_list() List~str~
        +refresh() CommandResult
        -_run_command(args) CommandResult
        -_parse_plan_changes(output) PlanChanges
    }

    class PlanResult {
        +bool success
        +str output
        +int resources_to_create
        +int resources_to_update
        +int resources_to_delete
        +int resources_to_replace
    }

    class CommandResult {
        +int return_code
        +str stdout
        +str stderr
        +bool success
    }

    DockerRuntime --> SandboxConfig
    DockerRuntime --> SandboxResult
    DockerRuntime --> TofuExecutor
    TofuExecutor --> PlanResult
    TofuExecutor --> CommandResult
```

## Frontend Classes

### Zustand Stores

```mermaid
classDiagram
    class AuthStore {
        +User user
        +str accessToken
        +str refreshToken
        +bool isAuthenticated
        +bool isLoading
        +GitHubAppState githubApp
        +setUser(user) void
        +setTokens(access, refresh) void
        +setGitHubApp(state) void
        +logout() void
        +refreshAccessToken() Promise
    }

    class DeploymentStore {
        +List~Deployment~ deployments
        +Deployment currentDeployment
        +DeploymentWebSocket currentWebSocket
        +DeploymentPreview preview
        +MonorepoAnalysis scanResult
        +List~str~ selectedServices
        +bool isLoading
        +str error
        +fetchDeployments() Promise
        +fetchDeployment(id) Promise
        +createDeployment(params) Promise
        +cancelDeployment(id) Promise
        +generatePreview(params) Promise
        +connectToDeployment(id, token) void
        +disconnectFromDeployment() void
        +addLog(log) void
        +updateStatus(status, liveUrl) void
    }

    class InfrastructureStore {
        +List~InfrastructureState~ states
        +InfrastructureDashboard dashboard
        +List~ExportRecord~ exports
        +Map~str,DriftCheckResult~ driftResults
        +bool isLoading
        +bool isSyncing
        +fetchStates(provider) Promise
        +fetchDashboard() Promise
        +syncInfrastructure(deploymentIds, force) Promise
        +checkDrift(deploymentId) Promise
        +exportInfrastructure(format, deploymentIds) Promise
        +downloadExport(exportId) void
    }

    class ChatStore {
        +List~ChatSession~ sessions
        +ChatSession currentSession
        +List~ChatMessage~ messages
        +bool isStreaming
        +str streamingContent
        +ChatWebSocket currentWebSocket
        +fetchSessions() Promise
        +createSession(repositoryId, title) Promise
        +selectSession(sessionId) Promise
        +sendMessage(content) Promise
        +appendStreamingContent(token) void
        +finalizeMessage(messageId, content) void
        +connectToSession(sessionId, token) void
    }

    class NotificationStore {
        +List~Notification~ notifications
        +int unreadCount
        +List~Toast~ toasts
        +setNotifications(notifications) void
        +addNotification(notification) void
        +markAsRead(notificationIds) void
        +showToast(toast) void
        +dismissToast(id) void
    }
```

### API Services

```mermaid
classDiagram
    class ApiClient {
        -str baseUrl
        -str token
        +setToken(token) void
        +getToken() str
        +get~T~(path, params) Promise~T~
        +post~T~(path, data) Promise~T~
        +put~T~(path, data) Promise~T~
        +patch~T~(path, data) Promise~T~
        +delete~T~(path) Promise~T~
        -_buildUrl(path, params) str
        -_request(method, url, data) Promise
    }

    class DeploymentWebSocket {
        -WebSocket socket
        -str deploymentId
        -WebSocketOptions options
        -Function onMessage
        +connect(deploymentId, token) void
        +disconnect() void
        +isConnected() bool
        -_handleMessage(event) void
        -_handleError(event) void
        -_handleClose(event) void
        -_reconnect() void
        -_startHeartbeat() void
        -_checkServerTimeout() void
    }

    class ChatWebSocket {
        -WebSocket socket
        -str sessionId
        -Function onToken
        -Function onComplete
        -Function onError
        +connect(sessionId, token) void
        +sendMessage(content) void
        +disconnect() void
        -_handleMessage(event) void
    }

    class WebSocketMessage {
        +str type
        +str content
        +str status
        +str live_url
        +str error
    }

    ApiClient --> DeploymentWebSocket
    ApiClient --> ChatWebSocket
    DeploymentWebSocket --> WebSocketMessage
    ChatWebSocket --> WebSocketMessage
```

## Related Documentation

- [Sequence Diagrams](./sequence-diagrams.md) - How these classes interact
- [ERD](./erd.md) - Database schema
- [Logical Architecture](./logical-architecture.md) - Component organization
