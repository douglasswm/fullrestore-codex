# Configuration Reference

This document provides a comprehensive reference for all environment variables used by FullRestore.

## Overview

FullRestore uses environment variables for configuration, loaded via Pydantic Settings. Configuration can be provided via:
1. Environment variables (highest priority)
2. `.env` file in the backend directory
3. Default values (lowest priority)

## Backend Environment Variables

### Application Settings

| Variable | Type | Default | Required | Description |
|----------|------|---------|----------|-------------|
| `ENVIRONMENT` | string | `development` | No | Application environment: `development`, `staging`, `production` |
| `DEBUG` | boolean | `false` | No | Enable debug mode. Shows detailed error messages and enables dev tools |
| `LOG_LEVEL` | string | `INFO` | No | Logging level: `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL` |
| `API_HOST` | string | `0.0.0.0` | No | Host address for the API server |
| `API_PORT` | integer | `8000` | No | Port for the API server |
| `FRONTEND_URL` | string | `http://localhost:3000` | No | Frontend URL for OAuth redirects and CORS |

### Codex App Server

| Variable | Type | Default | Required | Description |
|----------|------|---------|----------|-------------|
| `CODEX_APPSERVER_ENABLED` | boolean | `false` | No | Enables registration of `/api/codex/appserver/rpc` |
| `CODEX_APPSERVER_CANARY_USER_IDS` | string | `""` | No | Comma-separated database user UUID allowlist; when non-empty, only listed users can access Codex App Server |

**Rollout Guidance:**
- Set `CODEX_APPSERVER_ENABLED=true` for dark launch.
- Keep `CODEX_APPSERVER_CANARY_USER_IDS` populated during canary rollout.
- Clear `CODEX_APPSERVER_CANARY_USER_IDS` after canary to allow all authenticated users.

### Database (PostgreSQL)

| Variable | Type | Default | Required | Description |
|----------|------|---------|----------|-------------|
| `DATABASE_URL` | string | `postgresql+asyncpg://fullrestore:fullrestore_dev@localhost:5432/fullrestore` | **Yes** (production) | PostgreSQL connection URL. Must use `asyncpg` driver |

**Connection URL Format:**
```
postgresql+asyncpg://<user>:<password>@<host>:<port>/<database>
```

**Examples:**
- Local: `postgresql+asyncpg://fullrestore:fullrestore_dev@localhost:5432/fullrestore`
- Docker: `postgresql+asyncpg://fullrestore:fullrestore_dev@postgres:5432/fullrestore`
- Production: `postgresql+asyncpg://user:password@db.example.com:5432/fullrestore?sslmode=require`

### Redis

| Variable | Type | Default | Required | Description |
|----------|------|---------|----------|-------------|
| `REDIS_URL` | string | `redis://localhost:6379/0` | **Yes** (production) | Redis connection URL for Celery and caching |

**Connection URL Format:**
```
redis://[:<password>@]<host>:<port>/<db>
```

**Examples:**
- Local: `redis://localhost:6379/0`
- Docker: `redis://redis:6379/0`
- With password: `redis://:mypassword@redis.example.com:6379/0`

### AWS S3 / MinIO (Object Storage)

| Variable | Type | Default | Required | Description |
|----------|------|---------|----------|-------------|
| `S3_ENDPOINT_URL` | string | `null` | No | S3-compatible endpoint URL (for MinIO/LocalStack). Leave empty for AWS S3 |
| `S3_ACCESS_KEY` | string | `minioadmin` | **Yes** (production) | AWS access key or MinIO access key |
| `S3_SECRET_KEY` | string | `minioadmin` | **Yes** (production) | AWS secret key or MinIO secret key |
| `S3_REGION` | string | `us-east-1` | No | AWS region |
| `S3_BUCKET_TFSTATE` | string | `fullrestore-tfstate` | No | Bucket for Terraform state files |
| `S3_BUCKET_SBOMS` | string | `fullrestore-sboms` | No | Bucket for SBOM (Software Bill of Materials) storage |
| `S3_BUCKET_EXPORTS` | string | `fullrestore-exports` | No | Bucket for infrastructure export files |

**Local Development (MinIO):**
```bash
S3_ENDPOINT_URL=http://localhost:9000
S3_ACCESS_KEY=minioadmin
S3_SECRET_KEY=minioadmin
```

**AWS S3:**
```bash
# S3_ENDPOINT_URL is not set (defaults to AWS)
S3_ACCESS_KEY=AKIAIOSFODNN7EXAMPLE
S3_SECRET_KEY=wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY
S3_REGION=us-west-2
```

### Authentication (JWT)

| Variable | Type | Default | Required | Description |
|----------|------|---------|----------|-------------|
| `JWT_SECRET_KEY` | string | `dev-secret-key-change-in-production` | **Yes** (production) | Secret key for signing JWT tokens. Must be at least 32 characters |
| `JWT_ALGORITHM` | string | `HS256` | No | JWT signing algorithm |
| `JWT_ACCESS_TOKEN_EXPIRE_MINUTES` | integer | `1440` (24h) | No | Access token expiration time in minutes |
| `JWT_REFRESH_TOKEN_EXPIRE_DAYS` | integer | `7` | No | Refresh token expiration time in days |

**Generating a Secure Secret:**
```bash
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

### GitHub OAuth

| Variable | Type | Default | Required | Description |
|----------|------|---------|----------|-------------|
| `GITHUB_CLIENT_ID` | string | `""` | **Yes** | GitHub OAuth App client ID |
| `GITHUB_CLIENT_SECRET` | string | `""` | **Yes** | GitHub OAuth App client secret |

**Setup Instructions:**
1. Go to [GitHub Developer Settings > OAuth Apps](https://github.com/settings/developers)
2. Click "New OAuth App"
3. Fill in:
   - Application name: `FullRestore`
   - Homepage URL: `http://localhost:3000` (or your domain)
   - Authorization callback URL: `http://localhost:3000/auth/callback`

### GitHub App

| Variable | Type | Default | Required | Description |
|----------|------|---------|----------|-------------|
| `GITHUB_APP_ID` | string | `""` | **Yes** | GitHub App ID |
| `GITHUB_APP_SLUG` | string | `fullrestore-dev` | No | GitHub App URL slug (`github.com/apps/<slug>`) |
| `GITHUB_APP_PRIVATE_KEY` | string | `""` | **Yes** | GitHub App private key in PEM format |
| `GITHUB_WEBHOOK_SECRET` | string | `""` | **Yes** (for webhooks) | Secret for verifying GitHub webhook signatures |

**Private Key Format:**
The private key must be in PEM format. You can provide it in two ways:

Option 1 - Inline with escaped newlines:
```bash
GITHUB_APP_PRIVATE_KEY="-----BEGIN RSA PRIVATE KEY-----\nMIIEo...\n-----END RSA PRIVATE KEY-----"
```

Option 2 - Base64 encoded (recommended for .env files):
```bash
# Encode:
cat private-key.pem | base64 | tr -d '\n'
# Then in .env:
GITHUB_APP_PRIVATE_KEY_BASE64=LS0tLS1CRUdJTi...
```

**Required Permissions:**
- Repository permissions:
  - Contents: Read & Write
  - Metadata: Read-only
  - Pull requests: Read & Write
- Subscribe to events:
  - Push

### Anthropic (Claude AI)

| Variable | Type | Default | Required | Description |
|----------|------|---------|----------|-------------|
| `ANTHROPIC_API_KEY` | string | `""` | **Yes** (for AI features) | Anthropic API key for Claude |
| `ANTHROPIC_MODEL` | string | `claude-sonnet-4-5-20250929` | No | Claude model ID to use |

**Get an API Key:**
1. Go to [Anthropic Console](https://console.anthropic.com/)
2. Navigate to API Keys
3. Create a new key

### Provider Credential Encryption

| Variable | Type | Default | Required | Description |
|----------|------|---------|----------|-------------|
| `CREDENTIAL_ENCRYPTION_KEY` | string | `dev-encryption-key-32-bytes-!!!` | **Yes** (production) | Exactly 32-character key for AES-256 encryption of provider credentials |

**Generating a Secure Key:**
```bash
python -c "import secrets; print(secrets.token_urlsafe(24)[:32])"
```

**Important:** This key must be exactly 32 characters long for AES-256 encryption.

### Rate Limiting

| Variable | Type | Default | Required | Description |
|----------|------|---------|----------|-------------|
| `RATE_LIMIT_GENERAL` | integer | `100` | No | General API rate limit (requests per minute) |
| `RATE_LIMIT_DEPLOYMENTS` | integer | `10` | No | Deployment trigger rate limit (per minute) |
| `RATE_LIMIT_ANALYSIS` | integer | `5` | No | Repository analysis rate limit (per minute) |

### Sandbox Configuration

| Variable | Type | Default | Required | Description |
|----------|------|---------|----------|-------------|
| `SANDBOX_RUNTIME` | string | `docker` | No | Sandbox runtime: `docker` (development) or `firecracker` (production) |
| `SANDBOX_TIMEOUT_SECONDS` | integer | `600` | No | Maximum execution time for sandbox operations (10 minutes default) |
| `SANDBOX_MEMORY_LIMIT_MB` | integer | `512` | No | Memory limit for sandbox containers in MB |

## Frontend Environment Variables

Frontend environment variables are prefixed with `NEXT_PUBLIC_` to be accessible in the browser.

| Variable | Type | Default | Required | Description |
|----------|------|---------|----------|-------------|
| `NEXT_PUBLIC_API_URL` | string | - | **Yes** | Backend API URL (e.g., `http://localhost:8000`) |
| `NEXT_PUBLIC_WS_URL` | string | - | **Yes** | WebSocket URL (e.g., `ws://localhost:8000`) |
| `NEXT_PUBLIC_GITHUB_CLIENT_ID` | string | - | **Yes** | GitHub OAuth client ID (must match backend) |

**Example `frontend/.env.local`:**
```bash
NEXT_PUBLIC_API_URL=http://localhost:8000
NEXT_PUBLIC_WS_URL=ws://localhost:8000
NEXT_PUBLIC_GITHUB_CLIENT_ID=Iv1.abc123def456
```

## Environment-Specific Configurations

### Development

```bash
ENVIRONMENT=development
DEBUG=true
LOG_LEVEL=DEBUG
DATABASE_URL=postgresql+asyncpg://fullrestore:fullrestore_dev@localhost:5432/fullrestore
REDIS_URL=redis://localhost:6379/0
S3_ENDPOINT_URL=http://localhost:9000
SANDBOX_RUNTIME=docker
```

### Staging

```bash
ENVIRONMENT=staging
DEBUG=false
LOG_LEVEL=INFO
# Use proper secrets and cloud services
```

### Production

```bash
ENVIRONMENT=production
DEBUG=false
LOG_LEVEL=WARNING
SANDBOX_RUNTIME=firecracker
# All secrets must be properly generated
# Use managed services (RDS, ElastiCache, S3)
```

## Security Checklist

Before deploying to production, ensure:

- [ ] `JWT_SECRET_KEY` is a random 32+ character string
- [ ] `CREDENTIAL_ENCRYPTION_KEY` is exactly 32 random characters
- [ ] `GITHUB_CLIENT_SECRET` is kept confidential
- [ ] `GITHUB_APP_PRIVATE_KEY` is stored securely
- [ ] `GITHUB_WEBHOOK_SECRET` is a random string
- [ ] `ANTHROPIC_API_KEY` is kept confidential
- [ ] `S3_ACCESS_KEY` and `S3_SECRET_KEY` use IAM credentials with minimal permissions
- [ ] `DATABASE_URL` uses SSL in production (`?sslmode=require`)
- [ ] All default values are replaced with production values
- [ ] Debug mode is disabled (`DEBUG=false`)
- [ ] Appropriate rate limits are configured

## Docker Compose Configuration

When using Docker Compose, service names can be used as hostnames:

```bash
# For services running in Docker
DATABASE_URL=postgresql+asyncpg://fullrestore:fullrestore_dev@postgres:5432/fullrestore
REDIS_URL=redis://redis:6379/0
S3_ENDPOINT_URL=http://minio:9000
```

## Loading Configuration

Configuration is loaded automatically by Pydantic Settings:

```python
from src.config.settings import get_settings

settings = get_settings()

# Access configuration
print(settings.database_url)
print(settings.is_production)
```

The `get_settings()` function is cached, so the configuration is loaded once and reused.

## Validating Configuration

To validate your configuration before starting the application:

```bash
cd backend
source .venv/bin/activate
python -c "from src.config.settings import get_settings; print(get_settings())"
```

This will show all loaded settings (with sensitive values shown) and raise validation errors if any required settings are missing or invalid.
