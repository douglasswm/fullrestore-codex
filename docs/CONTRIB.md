# Contributing Guide

Development workflow, available scripts, environment setup, and testing procedures for FullRestore.

## Prerequisites

| Tool | Version | Purpose |
|------|---------|---------|
| Docker | Latest | PostgreSQL, Redis, MinIO containers |
| Python | >= 3.11 | Backend runtime |
| Node.js | >= 20.0.0 | Frontend runtime |
| npm | Latest | Package management |

## Quick Start

```bash
./start-dev.sh    # Starts all services (Docker + Backend + Frontend)
```

This script:
1. Starts PostgreSQL, Redis, MinIO containers
2. Creates MinIO buckets (tfstate, sboms, exports)
3. Sets up Python virtualenv and installs dependencies
4. Runs database migrations
5. Starts FastAPI server (port 8000)
6. Starts Celery worker
7. Starts Next.js dev server (port 3000)

Press `Ctrl+C` to stop all services.

## Local URLs

| Service | URL |
|---------|-----|
| Frontend | http://localhost:3000 |
| Backend API | http://localhost:8000 |
| API Docs (Swagger) | http://localhost:8000/docs |
| MinIO Console | http://localhost:9001 |

---

## Backend Scripts

### Development

| Command | Description |
|---------|-------------|
| `uvicorn src.api:app --reload --port 8000` | Run API server with hot reload |
| `celery -A celery_config worker --loglevel=info` | Run Celery worker |
| `alembic upgrade head` | Apply database migrations |
| `alembic revision --autogenerate -m "description"` | Create new migration |

### Installation

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"    # Install with dev dependencies
```

### Testing

| Command | Description |
|---------|-------------|
| `pytest` | Run all tests |
| `pytest -m unit` | Unit tests only (fast, no external deps) |
| `pytest -m integration` | Integration tests (uses testcontainers) |
| `pytest -m contract` | Contract/schema validation tests |
| `pytest tests/unit/test_file.py -v` | Run single test file |
| `pytest -k "test_name"` | Run single test by name |
| `pytest --cov=src --cov-report=html` | Run with coverage report |

### Code Quality

| Command | Description |
|---------|-------------|
| `ruff check src tests` | Lint Python code |
| `ruff format src tests` | Format Python code |
| `mypy src` | Type check |

### pytest Markers

| Marker | Description |
|--------|-------------|
| `unit` | Fast tests with no external dependencies |
| `integration` | Tests that may use testcontainers |
| `contract` | Schema validation tests |
| `slow` | Slow tests (e.g., LLM calls) |

---

## Frontend Scripts

### Development

| Command | Description |
|---------|-------------|
| `npm run dev` | Dev server with hot reload (port 3000) |
| `npm run build` | Production build |
| `npm run start` | Start production server |

### Testing (Playwright E2E)

| Command | Description |
|---------|-------------|
| `npm test` | Run all tests (chromium, firefox, webkit, mobile) |
| `npm run test:ui` | Interactive UI mode |
| `npm run test:debug` | Debug with devtools |
| `npx playwright test tests/e2e/file.spec.ts` | Single test file |
| `npx playwright test -g "test name"` | Single test by name |

First-time setup:
```bash
npx playwright install    # Install browsers
```

### Code Quality

| Command | Description |
|---------|-------------|
| `npm run lint` | ESLint check |
| `npm run lint:fix` | Auto-fix lint issues |
| `npm run format` | Prettier format |
| `npm run format:check` | Check formatting |
| `npm run typecheck` | TypeScript type check |

---

## Infrastructure Scripts

### Docker Compose

| Command | Description |
|---------|-------------|
| `docker compose up -d postgres redis minio` | Start services only |
| `docker compose up --build` | Full stack with build |
| `docker compose logs -f api worker` | View logs |
| `docker compose down -v` | Stop and clean volumes |

### Services

| Service | Port | Container Name |
|---------|------|----------------|
| PostgreSQL | 5432 | fullrestore-postgres |
| Redis | 6379 | fullrestore-redis |
| MinIO API | 9000 | fullrestore-minio |
| MinIO Console | 9001 | fullrestore-minio |
| API | 8000 | fullrestore-api |
| Worker | - | fullrestore-worker |
| Frontend | 3000 | fullrestore-frontend |

---

## Environment Setup

### Backend (.env)

Create `backend/.env` from the configuration reference. Required variables:

```bash
# Database
DATABASE_URL=postgresql+asyncpg://fullrestore:fullrestore_dev@localhost:5432/fullrestore

# Redis
REDIS_URL=redis://localhost:6379/0

# MinIO (local S3)
S3_ENDPOINT_URL=http://localhost:9000
S3_ACCESS_KEY=minioadmin
S3_SECRET_KEY=minioadmin

# Authentication
JWT_SECRET_KEY=dev-secret-key-change-in-production
CREDENTIAL_ENCRYPTION_KEY=dev-encryption-key-32-bytes-!!!

# GitHub OAuth (required)
GITHUB_CLIENT_ID=<your-oauth-client-id>
GITHUB_CLIENT_SECRET=<your-oauth-secret>

# GitHub App (required)
GITHUB_APP_ID=<your-app-id>
GITHUB_APP_PRIVATE_KEY=<your-pem-key>
GITHUB_WEBHOOK_SECRET=<webhook-secret>

# AI (required)
ANTHROPIC_API_KEY=<your-api-key>
```

See `docs/configuration.md` for full reference.

### Frontend (.env.local)

Create `frontend/.env.local`:

```bash
NEXT_PUBLIC_API_URL=http://localhost:8000
NEXT_PUBLIC_GITHUB_CLIENT_ID=<same-as-backend>
```

---

## Testing Requirements

### Backend
- Tests run with pytest
- 80% coverage required (`fail_under = 80` in pyproject.toml)
- Use markers to categorize tests (`@pytest.mark.unit`, etc.)

### Frontend
- **All frontend changes require Playwright tests** (merge blocker)
- Tests run across chromium, firefox, webkit, and mobile viewports
- Use accessible selectors: `page.getByRole()`, `page.getByText()`
- Mock API with `page.route()`

---

## Code Style

### Backend (Python)
- Formatter: Ruff (black-compatible)
- Line length: 120
- Target: Python 3.12
- Type hints required (mypy strict mode)

### Frontend (TypeScript)
- Formatter: Prettier with Tailwind plugin
- Linter: ESLint with Next.js config
- Import order enforced (React/Next → external → internal `@/`)

---

## Workflow

1. **Create feature branch** from main
2. **Write tests first** (TDD required per constitution)
3. **Implement feature**
4. **Run tests**: `pytest` (backend), `npm test` (frontend)
5. **Run linters**: `ruff check` / `npm run lint`
6. **Run type checks**: `mypy src` / `npm run typecheck`
7. **Create PR** with test coverage

### Merge Blockers

- Technical details in spec.md (should be in plan.md)
- AI making direct API calls
- Infrastructure execution outside sandbox
- Implementation code before tests
- Frontend changes without Playwright tests
- Manual browser verification

---

## Specifications Workflow

Feature specs live in `specs/<feature-branch>/`:

```
specs/<feature>/
├── spec.md       # What/Why (no technical details)
├── plan.md       # How (technical implementation)
├── tasks.md      # Actionable tasks
└── contracts/    # API contracts, Pydantic schemas
```

Use speckit commands:
1. `/speckit.specify` - Create spec
2. `/speckit.plan` - Create plan
3. `/speckit.tasks` - Generate tasks
4. `/speckit.implement` - Execute implementation

---

## Troubleshooting

### Docker services won't start
```bash
docker compose down -v    # Clean volumes
docker compose up -d      # Restart
```

### Database connection refused
- Check PostgreSQL is running: `docker compose ps`
- Check DATABASE_URL uses correct host (localhost for local, postgres for Docker)

### MinIO bucket errors
```bash
# Manually create buckets
docker compose exec minio mc mb /data/fullrestore-tfstate
docker compose exec minio mc mb /data/fullrestore-sboms
docker compose exec minio mc mb /data/fullrestore-exports
```

### Frontend API errors
- Verify `NEXT_PUBLIC_API_URL` matches backend port
- Check CORS settings if seeing blocked requests
