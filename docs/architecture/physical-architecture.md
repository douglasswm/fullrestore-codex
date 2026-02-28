# Physical Architecture

This document describes the physical deployment topology of FullRestore for both development and production environments.

## Development Environment

The development environment uses Docker Compose to orchestrate all services locally:

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                        DEVELOPER WORKSTATION                                │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│  ┌─────────────┐    ┌─────────────┐    ┌─────────────┐    ┌─────────────┐  │
│  │  Frontend   │    │   Backend   │    │   Worker    │    │   Sandbox   │  │
│  │  (Next.js)  │    │  (FastAPI)  │    │  (Celery)   │    │  (Docker)   │  │
│  │   :3000     │    │   :8000     │    │             │    │             │  │
│  └──────┬──────┘    └──────┬──────┘    └──────┬──────┘    └──────┬──────┘  │
│         │                  │                  │                  │          │
│         │                  │                  │                  │          │
│         └──────────────────┼──────────────────┼──────────────────┘          │
│                            │                  │                             │
│                   ┌────────┴──────────────────┴────────┐                    │
│                   │         Docker Network             │                    │
│                   │       (fullrestore-network)        │                    │
│                   └────────┬──────────┬────────┬───────┘                    │
│                            │          │        │                            │
│  ┌─────────────┐    ┌──────┴────┐ ┌───┴────┐ ┌─┴───────┐    ┌───────────┐  │
│  │  Atlantis   │    │PostgreSQL │ │ Redis  │ │  MinIO  │    │  Browser  │  │
│  │  (GitOps)   │    │   :5432   │ │ :6379  │ │  :9000  │    │           │  │
│  │   :4141     │    │           │ │        │ │  :9001  │    │           │  │
│  └─────────────┘    └───────────┘ └────────┘ └─────────┘    └───────────┘  │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

### Docker Compose Services

| Service | Image | Ports | Purpose |
|---------|-------|-------|---------|
| `postgres` | `postgres:16-alpine` | 5432 | Primary database |
| `redis` | `redis:7-alpine` | 6379 | Task queue & caching |
| `minio` | `minio/minio:latest` | 9000, 9001 | S3-compatible storage |
| `api` | Custom Dockerfile | 8000 | FastAPI backend |
| `worker` | Custom Dockerfile | - | Celery worker |
| `sandbox` | Custom Dockerfile | - | OpenTofu execution |
| `frontend` | `node:20-alpine` | 3000 | Next.js frontend |
| `atlantis` | `runatlantis/atlantis:v0.28.0` | 4141 | GitOps workflow |

### Volume Mounts

```yaml
volumes:
  postgres_data:      # PostgreSQL persistent data
  redis_data:         # Redis AOF persistence
  minio_data:         # MinIO object storage
  sandbox_workspace:  # Temporary sandbox work area
```

### Network Configuration

All services communicate via a single Docker bridge network:

```yaml
networks:
  fullrestore-network:
    driver: bridge
```

### Local URLs

| Service | URL | Credentials |
|---------|-----|-------------|
| Frontend | http://localhost:3000 | - |
| Backend API | http://localhost:8000 | - |
| API Docs | http://localhost:8000/docs | - |
| MinIO Console | http://localhost:9001 | minioadmin/minioadmin |
| Atlantis | http://localhost:4141 | - |

## Production Environment

The production environment is designed for high availability and scalability:

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                              INTERNET                                       │
└────────────────────────────────┬────────────────────────────────────────────┘
                                 │
                    ┌────────────┴────────────┐
                    │                         │
           ┌────────▼────────┐     ┌──────────▼──────────┐
           │   CDN / Vercel  │     │   Load Balancer     │
           │    (Frontend)   │     │    (API Gateway)    │
           │                 │     │                     │
           └────────┬────────┘     └──────────┬──────────┘
                    │                         │
                    │         ┌───────────────┼───────────────┐
                    │         │               │               │
                    │    ┌────▼────┐    ┌─────▼─────┐   ┌─────▼─────┐
                    │    │   API   │    │    API    │   │    API    │
                    │    │  Pod 1  │    │   Pod 2   │   │   Pod 3   │
                    │    └────┬────┘    └─────┬─────┘   └─────┬─────┘
                    │         │               │               │
┌───────────────────┼─────────┴───────────────┴───────────────┴───────────────┐
│                   │                 KUBERNETES CLUSTER                       │
│                   │                                                          │
│   ┌───────────────┴───────────────┐    ┌─────────────────────────────────┐  │
│   │        Worker Pods            │    │       Sandbox Pods              │  │
│   │  ┌───────┐ ┌───────┐ ┌───────┐│    │  ┌───────────┐ ┌───────────┐   │  │
│   │  │Worker │ │Worker │ │Worker ││    │  │Firecracker│ │Firecracker│   │  │
│   │  │  1    │ │  2    │ │  3    ││    │  │   VM 1    │ │   VM 2    │   │  │
│   │  └───────┘ └───────┘ └───────┘│    │  └───────────┘ └───────────┘   │  │
│   └───────────────────────────────┘    └─────────────────────────────────┘  │
│                                                                              │
└──────────────────────────────────────────────────────────────────────────────┘
                    │
      ┌─────────────┼─────────────┬─────────────────┐
      │             │             │                 │
┌─────▼─────┐ ┌─────▼─────┐ ┌─────▼─────┐   ┌──────▼──────┐
│    RDS    │ │ElastiCache│ │    S3     │   │   Secrets   │
│PostgreSQL │ │  (Redis)  │ │  Buckets  │   │   Manager   │
│  Cluster  │ │  Cluster  │ │           │   │             │
└───────────┘ └───────────┘ └───────────┘   └─────────────┘
```

### Kubernetes Resources

```mermaid
flowchart TB
    subgraph Ingress
        ingress[Ingress Controller<br/>nginx/traefik]
    end

    subgraph Services
        api-svc[api-service<br/>ClusterIP]
        worker-svc[worker-service<br/>ClusterIP]
    end

    subgraph Deployments
        api-deploy[api-deployment<br/>replicas: 3]
        worker-deploy[worker-deployment<br/>replicas: 3]
        sandbox-deploy[sandbox-deployment<br/>replicas: 2]
    end

    subgraph ConfigMaps
        config[app-config]
        prompts[prompt-templates]
    end

    subgraph Secrets
        db-secret[database-credentials]
        api-secret[api-keys]
        provider-secret[provider-credentials]
    end

    ingress --> api-svc
    api-svc --> api-deploy
    worker-svc --> worker-deploy

    api-deploy --> config
    api-deploy --> Secrets
    worker-deploy --> config
    worker-deploy --> Secrets
    sandbox-deploy --> Secrets
```

### Production Services

| Component | Service | Configuration |
|-----------|---------|---------------|
| Database | AWS RDS PostgreSQL | Multi-AZ, db.r6g.large |
| Cache | AWS ElastiCache Redis | Cluster mode, cache.r6g.large |
| Storage | AWS S3 | Standard storage class |
| Secrets | AWS Secrets Manager | Rotation enabled |
| Container Registry | AWS ECR | Private repositories |
| Logging | AWS CloudWatch | Log groups per service |
| Monitoring | Prometheus + Grafana | Custom dashboards |

### Scaling Configuration

```yaml
# API Deployment
apiVersion: apps/v1
kind: Deployment
spec:
  replicas: 3
  strategy:
    type: RollingUpdate
    rollingUpdate:
      maxSurge: 1
      maxUnavailable: 0

---
# Horizontal Pod Autoscaler
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: api
  minReplicas: 3
  maxReplicas: 10
  metrics:
  - type: Resource
    resource:
      name: cpu
      target:
        type: Utilization
        averageUtilization: 70
```

### Sandbox Isolation (Production)

In production, sandboxes use Firecracker microVMs instead of Docker:

```
┌─────────────────────────────────────────────────────────────────┐
│                      SANDBOX HOST                               │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  ┌─────────────────┐  ┌─────────────────┐  ┌─────────────────┐ │
│  │  Firecracker    │  │  Firecracker    │  │  Firecracker    │ │
│  │     microVM     │  │     microVM     │  │     microVM     │ │
│  │  ┌───────────┐  │  │  ┌───────────┐  │  │  ┌───────────┐  │ │
│  │  │  rootfs   │  │  │  │  rootfs   │  │  │  │  rootfs   │  │ │
│  │  │ (read-only)│  │  │ (read-only)│  │  │ (read-only)│  │ │
│  │  └───────────┘  │  │  └───────────┘  │  │  └───────────┘  │ │
│  │  ┌───────────┐  │  │  ┌───────────┐  │  │  ┌───────────┐  │ │
│  │  │ workspace │  │  │  │ workspace │  │  │  │ workspace │  │ │
│  │  │ (ephemeral)│  │  │ (ephemeral)│  │  │ (ephemeral)│  │ │
│  │  └───────────┘  │  │  └───────────┘  │  │  └───────────┘  │ │
│  └─────────────────┘  └─────────────────┘  └─────────────────┘ │
│                                                                 │
│  Resource Limits:                                               │
│  • 1 vCPU per VM                                                │
│  • 512MB RAM per VM                                             │
│  • 10GB ephemeral storage                                       │
│  • Network isolated                                             │
│  • 10 minute timeout                                            │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

## Network Security

### Development

```mermaid
flowchart LR
    subgraph External
        Browser
        GitHub
    end

    subgraph DockerNetwork["Docker Network (bridge)"]
        Frontend
        API
        Worker
        Sandbox
        PostgreSQL
        Redis
        MinIO
    end

    Browser --> Frontend
    Browser --> API
    GitHub --> API

    Frontend --> API
    API --> PostgreSQL
    API --> Redis
    Worker --> PostgreSQL
    Worker --> Redis
    Sandbox --> MinIO
```

### Production

```mermaid
flowchart TB
    subgraph Public["Public Subnet"]
        ALB[Application Load Balancer]
        NAT[NAT Gateway]
    end

    subgraph Private["Private Subnet"]
        subgraph EKS["EKS Cluster"]
            API[API Pods]
            Worker[Worker Pods]
            Sandbox[Sandbox Pods]
        end
    end

    subgraph Data["Data Subnet"]
        RDS[(RDS)]
        Redis[(ElastiCache)]
    end

    subgraph AWS["AWS Services"]
        S3[(S3)]
        SM[Secrets Manager]
    end

    Internet --> ALB
    ALB --> API
    API --> RDS
    API --> Redis
    Worker --> RDS
    Worker --> Redis
    Sandbox --> NAT
    NAT --> Internet
    API --> S3
    Worker --> S3
    Sandbox --> S3
    API --> SM
    Worker --> SM
```

## Backup & Disaster Recovery

### Database Backups

```mermaid
flowchart LR
    subgraph Primary["Primary Region"]
        RDS1[(RDS Primary)]
        S3_1[(S3 Bucket)]
    end

    subgraph DR["DR Region"]
        RDS2[(RDS Replica)]
        S3_2[(S3 Replica)]
    end

    RDS1 -->|Async Replication| RDS2
    S3_1 -->|Cross-Region Replication| S3_2
    RDS1 -->|Automated Snapshots| S3_1
```

### Recovery Objectives

| Component | RPO | RTO |
|-----------|-----|-----|
| PostgreSQL | 5 minutes | 30 minutes |
| Terraform State (S3) | 0 (versioned) | 5 minutes |
| User Uploads | 24 hours | 1 hour |

## Related Documentation

- [Logical Architecture](./logical-architecture.md) - Component relationships
- [Data Flow](./data-flow.md) - How data moves through the system
- [Tech Stack](./tech-stack.md) - Technology details
