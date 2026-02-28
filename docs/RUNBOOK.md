# Operations Runbook

Deployment procedures, monitoring, common issues, and rollback procedures for FullRestore.

## Table of Contents

1. [Architecture Overview](#architecture-overview)
2. [Deployment Procedures](#deployment-procedures)
3. [Monitoring & Alerts](#monitoring--alerts)
4. [Common Issues & Fixes](#common-issues--fixes)
5. [Rollback Procedures](#rollback-procedures)

---

## Architecture Overview

### Four-Plane Model

```
Code → Ingestion → Cognitive → Synthesis → Execution
         (API)       (LLM)     (Compilers)  (Sandbox)
```

| Plane | Component | Technology |
|-------|-----------|------------|
| Ingestion/Control | FastAPI | Python, Pydantic |
| Cognitive | LangChain + Claude | Anthropic API |
| Synthesis | Compilers | OpenTofu JSON generation |
| Execution | Sandbox | Docker (dev) / Firecracker (prod) |

### Services

| Service | Purpose | Dependencies |
|---------|---------|--------------|
| API | HTTP endpoints, WebSocket | PostgreSQL, Redis |
| Celery Worker | Async tasks | PostgreSQL, Redis, S3 |
| PostgreSQL | Primary database | - |
| Redis | Task queue, caching | - |
| MinIO/S3 | Object storage | - |
| Sandbox | Infrastructure execution | Docker socket |

### Celery Queues

| Queue | Purpose |
|-------|---------|
| `default` | General tasks |
| `analysis` | Repository analysis |
| `deployment` | Infrastructure provisioning |
| `state_sync` | Terraform state sync |
| `cleanup` | Resource cleanup |

---

## Deployment Procedures

### Pre-Deployment Checklist

- [ ] All tests passing (`pytest`, `npm test`)
- [ ] Type checks passing (`mypy src`, `npm run typecheck`)
- [ ] Linting clean (`ruff check`, `npm run lint`)
- [ ] Database migrations prepared
- [ ] Environment variables configured
- [ ] Secrets rotated if needed

### Development Deployment

```bash
# Full stack with hot reload
./start-dev.sh

# Or manual startup:
cd infrastructure/docker
docker compose up -d postgres redis minio

cd ../../backend
source .venv/bin/activate
alembic upgrade head
uvicorn src.api:app --reload --port 8000 &
celery -A celery_config worker --loglevel=info &

cd ../frontend
npm run dev
```

### Docker Compose Deployment

```bash
cd infrastructure/docker
cp .env.example .env
# Edit .env with production values

docker compose up -d --build
docker compose logs -f
```

### Database Migrations

```bash
# Apply migrations
cd backend
source .venv/bin/activate
alembic upgrade head

# Create new migration
alembic revision --autogenerate -m "description"

# Rollback one migration
alembic downgrade -1

# Rollback to specific revision
alembic downgrade <revision_id>
```

### Codex App Server Canary Rollout

1. Apply latest migrations (includes `codex_turns` durable turn table):
```bash
cd backend
source .venv/bin/activate
alembic upgrade head
```
2. Enable endpoint with a canary allowlist:
```bash
CODEX_APPSERVER_ENABLED=true
CODEX_APPSERVER_CANARY_USER_IDS=<uuid1>,<uuid2>
```
3. Restart API and worker:
```bash
docker compose restart api worker
```
4. Validate gating:
- Disabled flag: `POST /api/codex/appserver/rpc` returns `404`.
- Enabled + non-canary user: returns `403`.
- Enabled + canary user: returns JSON-RPC response.
5. Expand canary list gradually, then clear allowlist for full rollout.

### Codex App Server Smoke Checks

Use an authenticated bearer token for a canary user.

```bash
# 1) Method surface / capabilities
curl -s -X POST http://localhost:8000/api/codex/appserver/rpc \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}'

# 2) Repository listing
curl -s -X POST http://localhost:8000/api/codex/appserver/rpc \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{"jsonrpc":"2.0","id":2,"method":"repository/list","params":{"page":1,"per_page":20}}'

# 3) Turn lifecycle (plan)
# thread/new -> turn/new -> turn/get polling -> item/list

# 4) Deployment orchestration
# plan/approve -> deployment/create_pr -> deployment/get polling
# deployment/pr/get -> deployment/pr/approve
```

---

## Monitoring & Alerts

### Health Endpoints

| Endpoint | Purpose |
|----------|---------|
| `GET /health` | API liveness check |
| `GET /health/ready` | API readiness (includes DB) |

### Key Metrics to Monitor

| Metric | Warning | Critical |
|--------|---------|----------|
| API response time (p95) | > 500ms | > 2s |
| Worker queue depth | > 100 | > 500 |
| Database connections | > 80% | > 95% |
| Memory usage | > 80% | > 95% |
| Deployment failure rate | > 5% | > 20% |

Codex App Server-specific metrics:
- `fullrestore_codex_appserver_rpc_total{method,status}`
- `fullrestore_codex_appserver_rpc_duration_seconds{method}`
- `fullrestore_codex_appserver_turn_total{status}`

### Log Locations

| Component | Location |
|-----------|----------|
| API | stdout/stderr, Docker logs |
| Celery Worker | stdout/stderr, Docker logs |
| PostgreSQL | Docker logs, pg_log |
| Redis | Docker logs |

### Log Viewing

```bash
# Docker Compose
docker compose logs -f api worker

# Specific service
docker compose logs -f api --tail=100

# All services
docker compose logs -f
```

### Database Monitoring

```sql
-- Active connections
SELECT count(*) FROM pg_stat_activity WHERE state = 'active';

-- Long-running queries
SELECT pid, now() - pg_stat_activity.query_start AS duration, query
FROM pg_stat_activity
WHERE state != 'idle' AND now() - pg_stat_activity.query_start > interval '5 minutes';

-- Table sizes
SELECT relname, pg_size_pretty(pg_total_relation_size(relid))
FROM pg_catalog.pg_statio_user_tables
ORDER BY pg_total_relation_size(relid) DESC;
```

### Redis Monitoring

```bash
# Redis CLI
docker compose exec redis redis-cli

# Commands
INFO stats
INFO memory
DBSIZE
CLIENT LIST
```

### Celery Monitoring

```bash
# Active workers
celery -A celery_config inspect active

# Scheduled tasks
celery -A celery_config inspect scheduled

# Queue lengths
celery -A celery_config inspect active_queues
```

---

## Common Issues & Fixes

### Issue: API returns 500 errors

**Symptoms**: HTTP 500 responses, error logs showing exceptions

**Diagnosis**:
```bash
docker compose logs api --tail=50
```

**Common causes**:
1. Database connection failed
2. Missing environment variables
3. Migration not applied

**Fix**:
```bash
# Check database
docker compose exec postgres pg_isready -U fullrestore

# Check env vars
docker compose exec api env | grep -E "(DATABASE|REDIS)"

# Apply migrations
docker compose exec api alembic upgrade head
```

---

### Issue: Celery tasks stuck in queue

**Symptoms**: Tasks not processing, queue depth increasing

**Diagnosis**:
```bash
celery -A celery_config inspect active
docker compose logs worker --tail=50
```

**Common causes**:
1. Worker crashed or not running
2. Redis connection lost
3. Task timeout

**Fix**:
```bash
# Restart worker
docker compose restart worker

# Check Redis
docker compose exec redis redis-cli ping

# Purge stuck tasks (use carefully)
celery -A celery_config purge -Q <queue_name>
```

---

### Issue: Database connection pool exhausted

**Symptoms**: "too many connections" errors

**Diagnosis**:
```sql
SELECT count(*) FROM pg_stat_activity;
SELECT max_connections FROM pg_settings WHERE name = 'max_connections';
```

**Fix**:
```bash
# Restart services to reset connections
docker compose restart api worker

# Or increase max_connections in PostgreSQL config
# (requires container restart)
```

---

### Issue: MinIO/S3 access denied

**Symptoms**: 403 errors when accessing buckets

**Diagnosis**:
```bash
# Check MinIO health
curl -f http://localhost:9000/minio/health/live

# Test with mc client
docker run --rm --network host minio/mc:latest \
  mc alias set local http://localhost:9000 minioadmin minioadmin
  mc ls local/
```

**Fix**:
```bash
# Verify credentials in .env
# Recreate buckets if needed
docker run --rm --network host minio/mc:latest \
  mc mb local/fullrestore-tfstate --ignore-existing
```

---

### Issue: GitHub webhook not triggering

**Symptoms**: Pushes don't trigger deployments

**Diagnosis**:
1. Check GitHub App webhook settings
2. Check webhook delivery history in GitHub
3. Check API logs for incoming webhook requests

**Fix**:
```bash
# Verify webhook secret matches
docker compose exec api env | grep GITHUB_WEBHOOK_SECRET

# Check recent webhook logs
docker compose logs api | grep -i webhook
```

---

### Issue: Sandbox execution timeout

**Symptoms**: Deployments timeout during Terraform execution

**Diagnosis**:
```bash
docker compose logs worker | grep -i timeout
docker compose logs sandbox
```

**Fix**:
```bash
# Increase timeout in environment
SANDBOX_TIMEOUT_SECONDS=900

# Check sandbox resources
docker stats fullrestore-sandbox

# Restart sandbox
docker compose restart sandbox
```

---

### Issue: Out of memory (OOM)

**Symptoms**: Container killed, OOM errors in logs

**Diagnosis**:
```bash
docker stats
dmesg | grep -i oom
```

**Fix**:
```bash
# Increase container memory limits in docker-compose.yml
# Or reduce concurrent operations

# Clear caches
docker system prune
```

---

## Rollback Procedures

### Application Rollback

```bash
# Stop current deployment
docker compose down

# Checkout previous version
git checkout <previous-tag>

# Rebuild and start
docker compose up -d --build
```

### Database Rollback

```bash
# List migrations
alembic history

# Rollback one step
alembic downgrade -1

# Rollback to specific revision
alembic downgrade <revision_id>

# Rollback all (dangerous!)
alembic downgrade base
```

**Note**: Always backup before rollback:
```bash
docker compose exec postgres pg_dump -U fullrestore fullrestore > backup.sql
```

### Emergency Procedures

#### Complete Service Restart

```bash
docker compose down
docker compose up -d
```

#### Database Recovery from Backup

```bash
# Stop services
docker compose down

# Remove old data
docker volume rm fullrestore_postgres_data

# Start PostgreSQL only
docker compose up -d postgres

# Restore backup
docker compose exec -T postgres psql -U fullrestore fullrestore < backup.sql

# Start remaining services
docker compose up -d
```

#### Clear All Queues

```bash
# Warning: This will lose pending tasks
celery -A celery_config purge -f
```

#### Reset Redis

```bash
docker compose exec redis redis-cli FLUSHALL
```

---

## Security Notes

### Secrets Management

| Secret | Rotation | Storage |
|--------|----------|---------|
| JWT_SECRET_KEY | 90 days | Environment variable |
| CREDENTIAL_ENCRYPTION_KEY | 1 year | Environment variable |
| GITHUB_CLIENT_SECRET | 90 days | Environment variable |
| GITHUB_APP_PRIVATE_KEY | 1 year | Environment variable |
| ANTHROPIC_API_KEY | 90 days | Environment variable |

### Production Hardening

- [ ] Set `ENVIRONMENT=production`
- [ ] Set `DEBUG=false`
- [ ] Use SSL for database (`?sslmode=require`)
- [ ] Configure rate limiting
- [ ] Enable `SANDBOX_RUNTIME=firecracker` (if available)
- [ ] Use managed services (RDS, ElastiCache)
- [ ] Enable log aggregation
- [ ] Set up alerting

---

## Contact

For issues not covered here, check:
1. Project documentation: `docs/`
2. CLAUDE.md for architecture overview
3. `specs/` for feature specifications
