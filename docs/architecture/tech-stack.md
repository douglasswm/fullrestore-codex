# Tech Stack

This document provides a comprehensive overview of all technologies used in FullRestore.

## Stack Overview

```mermaid
flowchart TB
    subgraph Frontend["Frontend Layer"]
        Next[Next.js 14]
        React[React 18]
        TS[TypeScript 5.x]
        Tailwind[TailwindCSS 3.x]
        Zustand[Zustand 4.x]
        RQ[React Query 5.x]
    end

    subgraph Backend["Backend Layer"]
        FastAPI[FastAPI]
        Python[Python 3.12]
        Pydantic[Pydantic v2]
        SQLAlchemy[SQLAlchemy 2.0]
        Celery[Celery 5.x]
    end

    subgraph Data["Data Layer"]
        PostgreSQL[(PostgreSQL 16)]
        Redis[(Redis 7.x)]
        S3[(S3/MinIO)]
    end

    subgraph Infrastructure["Infrastructure Layer"]
        Docker[Docker]
        K8s[Kubernetes]
        Tofu[OpenTofu 1.6]
        Firecracker[Firecracker]
    end

    subgraph External["External Services"]
        GitHub[GitHub API]
        Claude[Claude API]
        DO[DigitalOcean]
        CF[Cloudflare]
    end

    Frontend --> Backend
    Backend --> Data
    Backend --> Infrastructure
    Backend --> External
```

## Frontend Stack

### Core Framework

| Technology | Version | Purpose |
|------------|---------|---------|
| **Next.js** | 14.x | React meta-framework with App Router |
| **React** | 18.x | UI component library |
| **TypeScript** | 5.x | Type-safe JavaScript |

**Why Next.js 14?**
- App Router for modern routing patterns
- Server components support (though we use client-only)
- Excellent developer experience
- Built-in optimization (images, fonts, scripts)

### State Management

| Technology | Version | Purpose |
|------------|---------|---------|
| **Zustand** | 4.x | Client-side state management |
| **React Query** | 5.x | Server state and caching |

**State Architecture:**
```
┌─────────────────────────────────────────────────────┐
│                    Components                        │
├─────────────────────────────────────────────────────┤
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐ │
│  │   Zustand   │  │ React Query │  │   Local     │ │
│  │   Stores    │  │   Queries   │  │   State     │ │
│  │             │  │             │  │             │ │
│  │ • Auth      │  │ • API Data  │  │ • Form      │ │
│  │ • UI        │  │ • Caching   │  │ • Temp      │ │
│  │ • WebSocket │  │ • Mutations │  │             │ │
│  └─────────────┘  └─────────────┘  └─────────────┘ │
└─────────────────────────────────────────────────────┘
```

### Styling

| Technology | Version | Purpose |
|------------|---------|---------|
| **TailwindCSS** | 3.x | Utility-first CSS |
| **Geist Font** | Latest | Typography (Sans + Mono) |

**Design System:**
- Colors: `cream` (backgrounds), `forest` (primary)
- Sharp corners (no border-radius)
- Monospace headings for technical aesthetic

### Testing

| Technology | Version | Purpose |
|------------|---------|---------|
| **Playwright** | Latest | End-to-end testing |
| **ESLint** | 8.x | Linting |
| **Prettier** | 3.x | Code formatting |

## Backend Stack

### Core Framework

| Technology | Version | Purpose |
|------------|---------|---------|
| **Python** | 3.12 | Primary language |
| **FastAPI** | Latest | Async REST API framework |
| **Pydantic** | v2 | Data validation & serialization |
| **uvicorn** | Latest | ASGI server |

**Why FastAPI?**
- Native async/await support
- Automatic OpenAPI documentation
- Pydantic integration for validation
- High performance
- WebSocket support

### Database & ORM

| Technology | Version | Purpose |
|------------|---------|---------|
| **PostgreSQL** | 16 | Primary database |
| **SQLAlchemy** | 2.0 | ORM with async support |
| **asyncpg** | Latest | Async PostgreSQL driver |
| **Alembic** | Latest | Database migrations |

**Database Features:**
- Row Level Security (RLS) for multi-tenancy
- JSONB for flexible schema (deployment_intent)
- UUID primary keys
- Async connection pooling

### Task Queue

| Technology | Version | Purpose |
|------------|---------|---------|
| **Celery** | 5.x | Distributed task queue |
| **Redis** | 7.x | Message broker & result backend |
| **Celery Beat** | 5.x | Scheduled tasks |

**Queue Architecture:**
```
┌─────────────────────────────────────────────────────┐
│                    Task Queues                       │
├─────────────┬─────────────┬───────────┬─────────────┤
│  analysis   │ deployment  │state_sync │   cleanup   │
│             │             │           │             │
│ • analyze   │ • deploy    │ • sync    │ • cleanup   │
│   repo      │ • destroy   │   state   │   history   │
│             │ • rollback  │ • check   │ • sessions  │
│             │             │   drift   │             │
└─────────────┴─────────────┴───────────┴─────────────┘
```

### Security & Auth

| Technology | Version | Purpose |
|------------|---------|---------|
| **PyJWT** | Latest | JWT token handling |
| **cryptography** | Latest | AES-256 credential encryption |
| **python-multipart** | Latest | Form data parsing |

### Code Quality

| Technology | Version | Purpose |
|------------|---------|---------|
| **Ruff** | Latest | Linting & formatting |
| **mypy** | Latest | Static type checking |
| **pytest** | Latest | Testing framework |
| **pytest-asyncio** | Latest | Async test support |

## Infrastructure Stack

### Containerization

| Technology | Version | Purpose |
|------------|---------|---------|
| **Docker** | Latest | Container runtime |
| **Docker Compose** | v2 | Local orchestration |
| **Kubernetes** | 1.28+ | Production orchestration |

### Infrastructure as Code

| Technology | Version | Purpose |
|------------|---------|---------|
| **OpenTofu** | 1.6.0 | Terraform-compatible IaC |
| **Atlantis** | 0.28.0 | GitOps PR automation |

**Why OpenTofu?**
- Open-source Terraform fork
- BSL-free licensing
- Full Terraform compatibility
- Active community development

### Sandbox Execution

| Technology | Environment | Purpose |
|------------|-------------|---------|
| **Docker** | Development | Container-based isolation |
| **Firecracker** | Production | microVM isolation |

**Sandbox Security:**
- CAP_DROP=ALL
- Read-only filesystem
- Resource limits (CPU, memory, PIDs)
- Network isolation
- 10-minute timeout

### Storage

| Technology | Version | Purpose |
|------------|---------|---------|
| **AWS S3** | N/A | Production object storage |
| **MinIO** | Latest | Local S3-compatible storage |

**Bucket Structure:**
```
fullrestore-tfstate/
├── states/{deployment_id}/terraform.tfstate
└── plans/{deployment_id}/terraform.tfplan

fullrestore-sboms/
└── {deployment_id}/sbom.json

fullrestore-exports/
└── {export_id}.{format}
```

## Security Stack

### Scanning Tools

| Tool | Version | Purpose |
|------|---------|---------|
| **Gitleaks** | 8.18.1 | Secret detection |
| **Trivy** | Latest | Vulnerability scanning |
| **Checkov** | Latest | IaC security scanning |
| **OPA** | Latest | Policy enforcement |
| **Syft** | Latest | SBOM generation |

**Security Pipeline:**
```
Repository → Gitleaks → Trivy → Terraform → Checkov → OPA → Deploy
                ↓          ↓                    ↓        ↓
            BLOCK if   BLOCK if            BLOCK if  BLOCK if
            secrets    critical            violations policy
            found      CVEs                found      failure
```

## AI/ML Stack

| Technology | Version | Purpose |
|------------|---------|---------|
| **Claude API** | claude-sonnet-4-5 | Code analysis & intent generation |
| **LangChain** | Latest | LLM orchestration |

**AI Integration Points:**
1. Repository analysis and project detection
2. DeploymentIntent generation
3. Infrastructure proposals
4. Chat assistant for code help
5. Self-correction for failed plans

## External Integrations

### GitHub

| Integration | Purpose |
|-------------|---------|
| **OAuth App** | User authentication |
| **GitHub App** | Repository access, webhooks |
| **Webhooks** | Push events for auto-deploy |

### Cloud Providers

| Provider | Services Used |
|----------|---------------|
| **DigitalOcean** | App Platform, Droplets, Kubernetes, Databases |
| **Cloudflare** | Pages, Workers |

## Development Tools

### Required Tools

| Tool | Version | Purpose |
|------|---------|---------|
| **Git** | 2.x | Version control |
| **Node.js** | 20.x | Frontend runtime |
| **Python** | 3.12 | Backend runtime |
| **Docker** | Latest | Containers |
| **Docker Compose** | v2 | Local orchestration |

### Recommended Tools

| Tool | Purpose |
|------|---------|
| **VS Code** | IDE with extensions |
| **Postman/Insomnia** | API testing |
| **TablePlus/DBeaver** | Database management |
| **Redis Insight** | Redis management |

### VS Code Extensions

```json
{
  "recommendations": [
    "ms-python.python",
    "ms-python.vscode-pylance",
    "charliermarsh.ruff",
    "bradlc.vscode-tailwindcss",
    "esbenp.prettier-vscode",
    "dbaeumer.vscode-eslint",
    "ms-playwright.playwright",
    "bierner.markdown-mermaid"
  ]
}
```

## Version Compatibility Matrix

| Component | Minimum | Recommended | Maximum |
|-----------|---------|-------------|---------|
| Node.js | 18.x | 20.x | 22.x |
| Python | 3.11 | 3.12 | 3.12 |
| PostgreSQL | 14 | 16 | 16 |
| Redis | 6.x | 7.x | 7.x |
| Docker | 20.x | 24.x | Latest |

## Performance Characteristics

### Backend

| Metric | Target | Notes |
|--------|--------|-------|
| API Response Time | < 200ms | p95 for simple queries |
| WebSocket Latency | < 100ms | Real-time updates |
| Analysis Time | < 30s | Repository analysis |
| Intent Generation | < 10s | Claude API call |
| Terraform Apply | < 5min | Depends on provider |

### Frontend

| Metric | Target | Notes |
|--------|--------|-------|
| First Contentful Paint | < 1.5s | Initial page load |
| Time to Interactive | < 3s | Full interactivity |
| Bundle Size | < 500KB | Initial JS |

## Related Documentation

- [Physical Architecture](./physical-architecture.md) - How these technologies are deployed
- [Logical Architecture](./logical-architecture.md) - How components interact
- [API Reference](./api-reference.md) - API implementation details
