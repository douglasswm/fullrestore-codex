# Entity-Relationship Diagram

This document contains the database schema for FullRestore, including all tables, relationships, and constraints.

## Overview

FullRestore uses PostgreSQL 16 with Row Level Security (RLS) for multi-tenant data isolation. The schema is managed via Alembic migrations.

## Complete ERD

```mermaid
erDiagram
    users ||--o{ deployments : "owns"
    users ||--o{ repositories : "owns"
    users ||--o{ provider_credentials : "owns"
    users ||--o{ repository_groups : "owns"
    users ||--o{ chat_sessions : "owns"
    users ||--o{ notifications : "receives"
    users ||--o{ agent_sessions : "owns"
    users ||--o{ infrastructure_proposals : "owns"

    repositories ||--o{ deployments : "deployed from"
    repositories ||--o{ repository_group_members : "belongs to"
    repositories ||--o{ chat_sessions : "context for"

    repository_groups ||--o{ repository_group_members : "contains"

    deployments ||--o{ deployment_logs : "has"
    deployments ||--o{ deployment_history : "has versions"
    deployments ||--o{ sbom_records : "has"
    deployments ||--o{ infrastructure_states : "has"

    chat_sessions ||--o{ chat_messages : "contains"

    infrastructure_proposals ||--o{ deployed_resources : "creates"

    users {
        uuid id PK "Primary key"
        int github_id UK "GitHub user ID"
        string github_username "Display name"
        string avatar_url "Profile image URL"
        string email "Contact email"
        int quota_deployments "Max deployments allowed"
        int quota_repositories "Max repos allowed"
        int quota_concurrent "Max concurrent deployments"
        timestamp created_at "Account creation time"
        timestamp updated_at "Last update time"
    }

    repositories {
        uuid id PK "Primary key"
        uuid user_id FK "Owner reference"
        int github_id UK "GitHub repo ID"
        string full_name "owner/repo format"
        string owner "Repository owner"
        string name "Repository name"
        string default_branch "Main branch"
        string description "Repo description"
        enum project_type "Detected project type"
        jsonb detected_env_vars "Extracted env vars"
        bool auto_deploy_enabled "Auto-deploy on push"
        timestamp last_analyzed "Last analysis time"
        timestamp created_at "Creation time"
        timestamp updated_at "Last update time"
    }

    deployments {
        uuid id PK "Primary key"
        uuid user_id FK "Owner reference"
        uuid repository_id FK "Source repository"
        string repository_url "Full repo URL"
        string branch "Deployed branch"
        string commit_sha "Deployed commit"
        enum status "Current status"
        jsonb deployment_intent "AI-generated intent"
        string terraform_state_key "S3 state path"
        string live_url "Deployed URL"
        string error_message "Failure reason"
        bool auto_deploy_enabled "Auto-deploy enabled"
        enum trigger_type "How deployment started"
        bool use_gitops "GitOps mode enabled"
        string gitops_branch "PR branch name"
        int pull_request_number "GitHub PR number"
        string pull_request_url "PR URL"
        enum pull_request_status "PR state"
        text last_plan_output "Terraform plan"
        enum last_plan_status "Plan result"
        int correction_attempts "Self-fix attempts"
        timestamp created_at "Creation time"
        timestamp updated_at "Last update time"
    }

    deployment_logs {
        uuid id PK "Primary key"
        uuid deployment_id FK "Parent deployment"
        enum log_type "stdout/stderr/system"
        text line "Log content"
        timestamp timestamp "Log time"
    }

    deployment_history {
        uuid id PK "Primary key"
        uuid deployment_id FK "Parent deployment"
        int version "Version number"
        jsonb deployment_intent "Intent at this version"
        string commit_sha "Commit at this version"
        text terraform_state_snapshot "State snapshot"
        timestamp created_at "Version creation time"
        timestamp expires_at "Auto-delete time (30 days)"
    }

    provider_credentials {
        uuid id PK "Primary key"
        uuid user_id FK "Owner reference"
        enum provider "Cloud provider type"
        string encrypted_token "AES-256 encrypted"
        string token_hint "Last 4 chars"
        jsonb metadata "Additional config"
        bool is_valid "Verification status"
        timestamp last_verified "Last check time"
        timestamp created_at "Creation time"
        timestamp updated_at "Last update time"
    }

    infrastructure_states {
        uuid id PK "Primary key"
        uuid deployment_id FK "Parent deployment"
        uuid user_id FK "Owner (for RLS)"
        enum provider "Cloud provider"
        jsonb resources "Resource list"
        jsonb outputs "Terraform outputs"
        bool drift_detected "Drift status"
        timestamp last_synced "Last sync time"
        timestamp created_at "Creation time"
    }

    repository_groups {
        uuid id PK "Primary key"
        uuid user_id FK "Owner reference"
        string name "Group name"
        string description "Group description"
        timestamp created_at "Creation time"
    }

    repository_group_members {
        uuid id PK "Primary key"
        uuid group_id FK "Parent group"
        uuid repository_id FK "Member repository"
        int display_order "Sort order"
        timestamp created_at "Addition time"
    }

    chat_sessions {
        uuid id PK "Primary key"
        uuid user_id FK "Owner reference"
        uuid repository_id FK "Optional repo context"
        string title "Session title"
        timestamp created_at "Creation time"
        timestamp updated_at "Last activity"
    }

    chat_messages {
        uuid id PK "Primary key"
        uuid session_id FK "Parent session"
        enum role "user/assistant/system"
        text content "Message content"
        jsonb metadata "Additional data"
        timestamp created_at "Message time"
    }

    notifications {
        uuid id PK "Primary key"
        uuid user_id FK "Recipient"
        uuid deployment_id FK "Related deployment"
        enum type "Notification type"
        string title "Short title"
        text message "Full message"
        jsonb metadata "Additional data"
        bool read "Read status"
        timestamp created_at "Creation time"
    }

    sbom_records {
        uuid id PK "Primary key"
        uuid deployment_id FK "Parent deployment"
        string sbom_s3_key "S3 storage path"
        string format "SPDX/CycloneDX"
        jsonb vulnerability_summary "Vuln counts"
        timestamp created_at "Generation time"
    }

    agent_sessions {
        uuid id PK "Primary key"
        uuid user_id FK "Owner reference"
        uuid deployment_id FK "Related deployment"
        enum mode "ADVISOR/COMMANDER"
        jsonb memory "Agent state"
        jsonb context "Conversation context"
        bool is_active "Session active"
        timestamp created_at "Creation time"
        timestamp updated_at "Last update"
        timestamp expires_at "Expiration time"
    }

    infrastructure_proposals {
        uuid id PK "Primary key"
        uuid user_id FK "Owner reference"
        string natural_language_request "User request"
        jsonb parsed_requirements "Extracted reqs"
        jsonb proposed_resources "Resource list"
        jsonb terraform_preview "Generated IaC"
        float estimated_monthly_cost "Cost estimate"
        enum status "draft/accepted/deployed"
        string rejection_reason "If rejected"
        timestamp created_at "Creation time"
        timestamp updated_at "Last update"
    }

    deployed_resources {
        uuid id PK "Primary key"
        uuid proposal_id FK "Source proposal"
        uuid user_id FK "Owner (for RLS)"
        enum provider "Cloud provider"
        string resource_type "droplet/database/etc"
        string resource_id "Provider resource ID"
        string name "Resource name"
        jsonb configuration "Resource config"
        jsonb current_state "Live state"
        float monthly_cost "Actual cost"
        enum status "provisioning/active/failed"
        timestamp created_at "Creation time"
        timestamp updated_at "Last update"
    }
```

## Table Details

### Core Tables

#### users
Primary user account table.

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| `id` | UUID | PK, DEFAULT uuid_generate_v4() | Primary key |
| `github_id` | INTEGER | UNIQUE, NOT NULL | GitHub user ID |
| `github_username` | VARCHAR(255) | NOT NULL | GitHub username |
| `avatar_url` | VARCHAR(500) | | Profile picture URL |
| `email` | VARCHAR(255) | | Email address |
| `quota_deployments` | INTEGER | DEFAULT 10 | Max deployments |
| `quota_repositories` | INTEGER | DEFAULT 50 | Max repositories |
| `quota_concurrent` | INTEGER | DEFAULT 3 | Max concurrent deploys |
| `created_at` | TIMESTAMP | DEFAULT NOW() | Creation timestamp |
| `updated_at` | TIMESTAMP | | Last update timestamp |

#### deployments
Deployment records tracking infrastructure provisioning.

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| `id` | UUID | PK | Primary key |
| `user_id` | UUID | FK → users.id, NOT NULL | Owner |
| `repository_id` | UUID | FK → repositories.id | Source repo |
| `repository_url` | VARCHAR(500) | NOT NULL | Full GitHub URL |
| `branch` | VARCHAR(255) | NOT NULL | Branch name |
| `commit_sha` | VARCHAR(40) | | Commit hash |
| `status` | ENUM | NOT NULL | DeploymentStatus |
| `deployment_intent` | JSONB | | AI-generated config |
| `terraform_state_key` | VARCHAR(500) | | S3 path to state |
| `live_url` | VARCHAR(500) | | Deployed application URL |
| `error_message` | TEXT | | Error details if failed |
| `auto_deploy_enabled` | BOOLEAN | DEFAULT false | Auto-deploy on push |
| `trigger_type` | ENUM | DEFAULT 'MANUAL' | How triggered |
| `use_gitops` | BOOLEAN | DEFAULT false | GitOps mode |
| `gitops_branch` | VARCHAR(255) | | PR branch name |
| `pull_request_number` | INTEGER | | GitHub PR number |
| `pull_request_url` | VARCHAR(500) | | PR URL |
| `pull_request_status` | ENUM | | PR state |
| `last_plan_output` | TEXT | | Terraform plan output |
| `last_plan_status` | ENUM | | Plan result |
| `correction_attempts` | INTEGER | DEFAULT 0 | Self-fix counter |
| `created_at` | TIMESTAMP | DEFAULT NOW() | Creation time |
| `updated_at` | TIMESTAMP | | Last update |

**Indexes:**
- `idx_deployments_user_id` on `user_id`
- `idx_deployments_status` on `status`
- `idx_deployments_repository_id` on `repository_id`
- `idx_deployments_auto_deploy` on `auto_deploy_enabled` WHERE `auto_deploy_enabled = true`

#### provider_credentials
Encrypted cloud provider credentials.

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| `id` | UUID | PK | Primary key |
| `user_id` | UUID | FK → users.id, NOT NULL | Owner |
| `provider` | ENUM | NOT NULL | CloudProvider enum |
| `encrypted_token` | TEXT | NOT NULL | AES-256 encrypted token |
| `token_hint` | VARCHAR(10) | | Last 4 characters |
| `metadata` | JSONB | | Additional config (account_id, etc.) |
| `is_valid` | BOOLEAN | DEFAULT true | Verification status |
| `last_verified` | TIMESTAMP | | Last verification time |
| `created_at` | TIMESTAMP | DEFAULT NOW() | Creation time |
| `updated_at` | TIMESTAMP | | Last update |

**Unique Constraint:** `(user_id, provider)`

### Enum Types

```sql
-- Deployment status lifecycle
CREATE TYPE deployment_status AS ENUM (
    'pending',
    'analyzing',
    'generating',
    'provisioning',
    'deploying',
    'live',
    'failed',
    'destroying',
    'destroyed',
    'rolling_back',
    'cancelled',
    'unknown'
);

-- Cloud providers
CREATE TYPE cloud_provider AS ENUM (
    'digitalocean',
    'cloudflare',
    'aws',
    'gcp',
    'azure'
);

-- Project types
CREATE TYPE project_type AS ENUM (
    'nextjs',
    'nuxt',
    'react',
    'vue',
    'angular',
    'svelte',
    'python',
    'django',
    'flask',
    'fastapi',
    'go',
    'rust',
    'nodejs',
    'express',
    'docker',
    'static',
    'unknown'
);

-- Deployment trigger types
CREATE TYPE trigger_type AS ENUM (
    'manual',
    'webhook',
    'scheduled',
    'rollback'
);

-- PR status
CREATE TYPE pull_request_status AS ENUM (
    'open',
    'merged',
    'closed'
);

-- Plan status
CREATE TYPE plan_status AS ENUM (
    'pending',
    'running',
    'success',
    'failed',
    'needs_correction'
);

-- Chat message roles
CREATE TYPE message_role AS ENUM (
    'user',
    'assistant',
    'system'
);

-- Agent modes
CREATE TYPE agent_mode AS ENUM (
    'advisor',
    'commander'
);

-- Notification types
CREATE TYPE notification_type AS ENUM (
    'deployment_started',
    'deployment_completed',
    'deployment_failed',
    'drift_detected',
    'quota_warning',
    'security_alert'
);

-- Proposal status
CREATE TYPE proposal_status AS ENUM (
    'draft',
    'accepted',
    'rejected',
    'deployed',
    'failed'
);

-- Resource status
CREATE TYPE resource_status AS ENUM (
    'provisioning',
    'active',
    'updating',
    'deleting',
    'failed'
);
```

## Row Level Security (RLS)

FullRestore uses PostgreSQL RLS for multi-tenant isolation. Each user can only access their own data.

### RLS Helper Function

```sql
CREATE OR REPLACE FUNCTION current_user_id()
RETURNS UUID AS $$
BEGIN
    BEGIN
        RETURN auth.uid();
    EXCEPTION WHEN undefined_function THEN
        RETURN NULLIF(current_setting('app.current_user_id', true), '')::UUID;
    END;
END;
$$ LANGUAGE plpgsql SECURITY DEFINER;
```

### RLS Policies

```sql
-- Enable RLS on all tables
ALTER TABLE users ENABLE ROW LEVEL SECURITY;
ALTER TABLE deployments ENABLE ROW LEVEL SECURITY;
ALTER TABLE repositories ENABLE ROW LEVEL SECURITY;
ALTER TABLE provider_credentials ENABLE ROW LEVEL SECURITY;
-- ... etc for all tables

-- Example policy for deployments
CREATE POLICY deployments_isolation ON deployments
    FOR ALL
    USING (user_id = current_user_id());

-- Policy for tables with indirect user relationship
CREATE POLICY logs_isolation ON deployment_logs
    FOR ALL
    USING (
        deployment_id IN (
            SELECT id FROM deployments
            WHERE user_id = current_user_id()
        )
    );
```

### Setting User Context

```python
# In application code
async with pool.acquire() as conn:
    await conn.execute(
        "SELECT set_config('app.current_user_id', $1, true)",
        str(user_id),
    )
    # All subsequent queries are filtered by RLS
```

## Migration History

| Migration | Date | Description |
|-----------|------|-------------|
| `20251220_000001` | 2025-12-20 | Initial schema (users, deployments, repos, etc.) |
| `20251220_000002` | 2025-12-20 | Row Level Security policies |
| `20251220_000003` | 2025-12-20 | Auto-deploy fields |
| `20260121_000001` | 2026-01-21 | Chat tables (sessions, messages) |
| `20260122_000001` | 2026-01-22 | Infrastructure proposals |
| `20260123_000001` | 2026-01-23 | Agent sessions |
| `20260125_000001` | 2026-01-25 | GitOps fields (Atlantis support) |

## Related Documentation

- [Class Diagrams](./class-diagrams.md) - Pydantic models that map to these tables
- [Data Flow](./data-flow.md) - How data moves through the system
- [Physical Architecture](./physical-architecture.md) - Database deployment
