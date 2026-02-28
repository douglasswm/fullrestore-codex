# API Reference

This document provides a summary of all REST API endpoints in FullRestore.

## Base URL

- **Development**: `http://localhost:8000`
- **Production**: `https://api.fullrestore.io`

## Authentication

All endpoints except `/auth/*` and `/webhooks/*` require JWT authentication.

```http
Authorization: Bearer <access_token>
```

## Endpoints Overview

```mermaid
flowchart LR
    subgraph Auth["/auth"]
        A1[GET /github]
        A2[GET /github/callback]
        A3[POST /refresh]
        A4[POST /logout]
    end

    subgraph Deployments["/deployments"]
        D1[POST /]
        D2[GET /]
        D3[GET /:id]
        D4[DELETE /:id]
        D5[POST /:id/cancel]
        D6[POST /:id/redeploy]
        D7[POST /:id/rollback]
        D8[GET /:id/logs]
        D9[GET /:id/history]
        D10[WS /:id/ws]
    end

    subgraph Repos["/repositories"]
        R1[GET /]
        R2[GET /:owner/:repo]
        R3[GET /:owner/:repo/branches]
        R4[POST /:owner/:repo/analyze]
        R5[POST /:owner/:repo/scan]
    end

    subgraph Providers["/providers"]
        P1[GET /]
        P2[POST /]
        P3[DELETE /:id]
        P4[POST /:provider/verify]
        P5[GET /health]
    end

    subgraph Infra["/infrastructure"]
        I1[GET /]
        I2[GET /summary]
        I3[POST /sync]
        I4[GET /drift/:id]
        I5[POST /export]
    end
```

## Authentication Endpoints

### `GET /auth/github`
Get GitHub OAuth authorization URL.

**Response:**
```json
{
  "oauth_url": "https://github.com/login/oauth/authorize?..."
}
```

### `GET /auth/github/callback`
Handle OAuth callback and exchange code for tokens.

**Query Parameters:**
| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `code` | string | Yes | OAuth authorization code |
| `state` | string | Yes | CSRF state token |

**Response:**
```json
{
  "access_token": "eyJ...",
  "refresh_token": "eyJ...",
  "token_type": "Bearer",
  "expires_in": 86400,
  "user": {
    "id": "uuid",
    "github_username": "octocat",
    "avatar_url": "https://..."
  },
  "github_app_installed": true,
  "github_app_installation_url": "https://github.com/apps/..."
}
```

### `POST /auth/refresh`
Refresh access token using refresh token.

**Request Body:**
```json
{
  "refresh_token": "eyJ..."
}
```

**Response:**
```json
{
  "access_token": "eyJ...",
  "token_type": "Bearer",
  "expires_in": 86400
}
```

### `POST /auth/logout`
Invalidate current session tokens.

**Response:** `204 No Content`

---

## Deployment Endpoints

### `POST /deployments`
Create a new deployment.

**Request Body:**
```json
{
  "repository_url": "https://github.com/owner/repo",
  "branch": "main",
  "provider": "digitalocean",
  "credentials": {
    "token": "dop_v1_..."
  },
  "env_values": {
    "DATABASE_URL": "postgres://...",
    "API_KEY": "secret123"
  },
  "scaling_tier": "starter",
  "use_gitops": false
}
```

**Response:**
```json
{
  "task_id": "celery-task-uuid",
  "deployment_id": "deployment-uuid",
  "status": "pending"
}
```

### `POST /deployments/preview`
Preview deployment without executing.

**Request Body:** Same as `POST /deployments`

**Response:**
```json
{
  "deployment_intent": {
    "version": "1.0",
    "project_type": "nextjs",
    "cloud_provider": "digitalocean",
    "deployment_target": "app_platform",
    "region": "nyc1",
    "scaling_tier": "starter",
    "resources": {
      "instance_size": "basic-xs",
      "cpu_count": 1,
      "memory_mb": 512
    },
    "environment_variables": ["DATABASE_URL", "API_KEY"],
    "build_command": "npm run build",
    "start_command": "npm start",
    "ascii_diagram": "..."
  },
  "estimated_cost": {
    "monthly_cost_usd": 12.00,
    "breakdown": {
      "compute": 10.00,
      "storage": 2.00
    }
  },
  "warnings": []
}
```

### `GET /deployments`
List user's deployments.

**Query Parameters:**
| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `page` | int | 1 | Page number |
| `per_page` | int | 20 | Items per page |
| `status` | string | - | Filter by status |

**Response:**
```json
{
  "items": [
    {
      "id": "uuid",
      "repository_url": "https://github.com/owner/repo",
      "branch": "main",
      "status": "live",
      "live_url": "https://app.example.com",
      "trigger_type": "manual",
      "created_at": "2026-01-25T10:00:00Z"
    }
  ],
  "total": 42,
  "page": 1,
  "per_page": 20
}
```

### `GET /deployments/:id`
Get deployment details.

**Response:**
```json
{
  "id": "uuid",
  "repository_url": "https://github.com/owner/repo",
  "branch": "main",
  "commit_sha": "abc123",
  "status": "live",
  "deployment_intent": {...},
  "live_url": "https://app.example.com",
  "created_at": "2026-01-25T10:00:00Z",
  "updated_at": "2026-01-25T10:05:00Z"
}
```

### `DELETE /deployments/:id`
Teardown deployment and destroy infrastructure.

**Response:**
```json
{
  "task_id": "celery-task-uuid",
  "status": "destroying"
}
```

### `POST /deployments/:id/cancel`
Cancel in-progress deployment.

**Response:**
```json
{
  "id": "uuid",
  "status": "cancelled"
}
```

### `POST /deployments/:id/redeploy`
Redeploy with current configuration.

**Response:**
```json
{
  "task_id": "celery-task-uuid",
  "deployment_id": "uuid",
  "status": "pending"
}
```

### `GET /deployments/:id/history`
Get deployment version history.

**Response:**
```json
{
  "items": [
    {
      "version": 3,
      "commit_sha": "abc123",
      "created_at": "2026-01-25T10:00:00Z",
      "deployment_intent": {...}
    },
    {
      "version": 2,
      "commit_sha": "def456",
      "created_at": "2026-01-24T10:00:00Z"
    }
  ]
}
```

### `POST /deployments/:id/rollback`
Rollback to previous version.

**Request Body:**
```json
{
  "target_version": 2
}
```

**Response:**
```json
{
  "task_id": "celery-task-uuid",
  "status": "rolling_back"
}
```

### `GET /deployments/:id/logs`
Get deployment logs.

**Query Parameters:**
| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `limit` | int | 100 | Max lines |
| `offset` | int | 0 | Starting line |

**Response:**
```json
{
  "logs": [
    {
      "line": "Building application...",
      "timestamp": "2026-01-25T10:00:00Z",
      "log_type": "stdout"
    }
  ],
  "total": 250
}
```

### `WebSocket /deployments/:id/ws`
Real-time deployment updates.

**Connection:**
```javascript
const ws = new WebSocket('ws://localhost:8000/deployments/{id}/ws');
ws.onopen = () => {
  ws.send(JSON.stringify({ type: 'auth', token: accessToken }));
};
```

**Incoming Messages:**
```json
{"type": "status_update", "status": "deploying"}
{"type": "log", "line": "Installing dependencies...", "timestamp": "..."}
{"type": "completed", "live_url": "https://..."}
{"type": "failed", "error": "Build failed"}
{"type": "heartbeat"}
```

---

## Repository Endpoints

### `GET /repositories`
List user's accessible repositories.

**Query Parameters:**
| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `page` | int | 1 | Page number |
| `per_page` | int | 20 | Items per page |

**Response:**
```json
{
  "items": [
    {
      "id": "uuid",
      "full_name": "owner/repo",
      "default_branch": "main",
      "project_type": "nextjs",
      "last_analyzed": "2026-01-25T10:00:00Z"
    }
  ],
  "total": 15
}
```

### `GET /repositories/:owner/:repo`
Get repository details.

### `GET /repositories/:owner/:repo/branches`
List repository branches.

**Response:**
```json
{
  "branches": [
    {"name": "main", "is_default": true},
    {"name": "develop", "is_default": false}
  ]
}
```

### `POST /repositories/:owner/:repo/analyze`
Analyze repository for deployment.

**Request Body:**
```json
{
  "branch": "main"
}
```

**Response:**
```json
{
  "project_type": "nextjs",
  "detected_env_vars": [
    {
      "name": "DATABASE_URL",
      "classification": "database_url",
      "is_required": true
    }
  ],
  "dockerfile_path": null,
  "build_command": "npm run build",
  "start_command": "npm start"
}
```

### `POST /repositories/:owner/:repo/scan`
Deep scan for multi-service/monorepo detection.

**Response:**
```json
{
  "is_monorepo": true,
  "workspace_type": "turborepo",
  "services": [
    {
      "name": "web",
      "path": "apps/web",
      "project_type": "nextjs",
      "deployment_mode": "buildpack",
      "env_vars": [...]
    },
    {
      "name": "api",
      "path": "apps/api",
      "project_type": "fastapi",
      "deployment_mode": "dockerfile",
      "dockerfile_path": "apps/api/Dockerfile"
    }
  ],
  "shared_env_vars": [...]
}
```

---

## Provider Endpoints

### `GET /providers`
List user's cloud provider credentials.

**Response:**
```json
{
  "items": [
    {
      "id": "uuid",
      "provider": "digitalocean",
      "token_hint": "...abc1",
      "is_valid": true,
      "last_verified": "2026-01-25T10:00:00Z"
    }
  ]
}
```

### `POST /providers`
Add or update cloud provider credentials.

**Request Body:**
```json
{
  "provider": "digitalocean",
  "token": "dop_v1_...",
  "metadata": {
    "account_id": "12345"
  }
}
```

**Response:**
```json
{
  "id": "uuid",
  "provider": "digitalocean",
  "token_hint": "...xyz9",
  "is_valid": true
}
```

### `DELETE /providers/:id`
Remove provider credentials.

**Response:** `204 No Content`

### `POST /providers/:provider/verify`
Verify credentials against provider API.

**Response:**
```json
{
  "valid": true,
  "account_info": {
    "email": "user@example.com",
    "droplet_limit": 25
  }
}
```

### `GET /providers/health`
Check health of all configured providers.

**Response:**
```json
{
  "digitalocean": {
    "status": "healthy",
    "latency_ms": 145
  },
  "cloudflare": {
    "status": "degraded",
    "message": "API slow"
  }
}
```

---

## Infrastructure Endpoints

### `GET /infrastructure`
List infrastructure states.

**Query Parameters:**
| Parameter | Type | Description |
|-----------|------|-------------|
| `provider` | string | Filter by provider |

**Response:**
```json
{
  "items": [
    {
      "deployment_id": "uuid",
      "provider": "digitalocean",
      "resources": [
        {
          "type": "digitalocean_app",
          "name": "my-app",
          "id": "app-uuid"
        }
      ],
      "drift_detected": false,
      "last_synced": "2026-01-25T10:00:00Z"
    }
  ]
}
```

### `GET /infrastructure/summary`
Get infrastructure dashboard summary.

**Response:**
```json
{
  "total_deployments": 12,
  "total_resources": 45,
  "by_provider": {
    "digitalocean": 8,
    "cloudflare": 4
  },
  "by_status": {
    "live": 10,
    "failed": 2
  },
  "estimated_monthly_cost": 156.00,
  "drift_count": 1
}
```

### `POST /infrastructure/sync`
Trigger infrastructure state sync.

**Request Body:**
```json
{
  "deployment_ids": ["uuid1", "uuid2"],
  "force": false
}
```

**Response:**
```json
{
  "synced_count": 2,
  "results": [
    {"deployment_id": "uuid1", "status": "synced"},
    {"deployment_id": "uuid2", "status": "synced"}
  ]
}
```

### `GET /infrastructure/drift/:deployment_id`
Check for configuration drift.

**Response:**
```json
{
  "deployment_id": "uuid",
  "drift_detected": true,
  "differences": [
    {
      "resource": "digitalocean_app.main",
      "attribute": "instance_count",
      "expected": 2,
      "actual": 1
    }
  ]
}
```

### `POST /infrastructure/export`
Export infrastructure configuration.

**Request Body:**
```json
{
  "format": "terraform",
  "deployment_ids": ["uuid1", "uuid2"]
}
```

**Response:**
```json
{
  "export_id": "uuid",
  "download_url": "https://s3.../exports/export-uuid.tf",
  "expires_at": "2026-01-26T10:00:00Z"
}
```

---

## Webhook Endpoints

### `POST /webhooks/github`
Handle GitHub webhook events.

**Headers:**
| Header | Description |
|--------|-------------|
| `X-GitHub-Event` | Event type (push, installation, etc.) |
| `X-GitHub-Delivery` | Delivery UUID |
| `X-Hub-Signature-256` | HMAC signature |

**Response:** `200 OK`

### `POST /webhooks/atlantis`
Handle Atlantis plan/apply events.

**Request Body:**
```json
{
  "event": "plan_complete",
  "deployment_id": "uuid",
  "status": "success",
  "output": "Plan: 2 to add, 0 to change, 0 to destroy."
}
```

**Response:** `200 OK`

---

## Error Responses

All errors follow this format:

```json
{
  "detail": "Error message",
  "code": "ERROR_CODE",
  "status_code": 400
}
```

### Common Error Codes

| Code | Status | Description |
|------|--------|-------------|
| `UNAUTHORIZED` | 401 | Invalid or expired token |
| `FORBIDDEN` | 403 | Insufficient permissions |
| `NOT_FOUND` | 404 | Resource not found |
| `QUOTA_EXCEEDED` | 429 | Rate limit or quota exceeded |
| `VALIDATION_ERROR` | 422 | Invalid request data |
| `PROVIDER_ERROR` | 502 | Cloud provider API error |

---

## Rate Limits

| Endpoint Category | Limit | Window |
|-------------------|-------|--------|
| General | 100 requests | 1 minute |
| Deployments | 10 requests | 1 minute |
| Analysis | 5 requests | 1 minute |

Rate limit headers:
```http
X-RateLimit-Limit: 100
X-RateLimit-Remaining: 95
X-RateLimit-Reset: 1706180400
```

## Related Documentation

- [Sequence Diagrams](./sequence-diagrams.md) - API workflow diagrams
- [Use Case Diagrams](./use-case-diagrams.md) - What each endpoint enables
- [Data Flow](./data-flow.md) - How API data is processed
