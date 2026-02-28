#!/usr/bin/env bash
set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PID_DIR="$PROJECT_ROOT/.pids"
LOG_DIR="$PROJECT_ROOT/.logs"

# Health check timeout in seconds
HEALTH_CHECK_TIMEOUT=60

# Parse arguments
REINSTALL_DEPS=false
CLEAN_VENV=false

while [[ $# -gt 0 ]]; do
    case $1 in
        --reinstall)
            REINSTALL_DEPS=true
            shift
            ;;
        --clean-venv)
            CLEAN_VENV=true
            REINSTALL_DEPS=true
            shift
            ;;
        -h|--help)
            echo "Usage: $0 [OPTIONS]"
            echo ""
            echo "Start FullRestore development services"
            echo ""
            echo "Options:"
            echo "  --reinstall         Force reinstall Python dependencies"
            echo "  --clean-venv        Remove and recreate the virtual environment"
            echo "  -h, --help          Show this help message"
            exit 0
            ;;
        *)
            echo -e "${RED}Unknown option: $1${NC}"
            exit 1
            ;;
    esac
done

echo -e "${BLUE}=== FullRestore Development Startup ===${NC}"

# Check prerequisites
check_prereqs() {
    local missing=()
    command -v docker >/dev/null 2>&1 || missing+=("docker")
    command -v python3 >/dev/null 2>&1 || missing+=("python3")
    command -v npm >/dev/null 2>&1 || missing+=("npm")

    if [ ${#missing[@]} -ne 0 ]; then
        echo -e "${RED}Missing required tools: ${missing[*]}${NC}"
        exit 1
    fi

    if ! docker info >/dev/null 2>&1; then
        echo -e "${RED}Docker daemon is not running${NC}"
        exit 1
    fi
}

# Create required directories
setup_dirs() {
    mkdir -p "$PID_DIR" "$LOG_DIR"
}

# Setup environment files if they don't exist
setup_env_files() {
    local docker_env="$PROJECT_ROOT/infrastructure/docker/.env"
    local docker_env_example="$PROJECT_ROOT/infrastructure/docker/.env.example"
    local backend_env="$PROJECT_ROOT/backend/.env"

    # Create Docker .env from example if it doesn't exist
    if [ ! -f "$docker_env" ]; then
        if [ -f "$docker_env_example" ]; then
            echo -e "${YELLOW}Creating Docker .env from .env.example...${NC}"
            cp "$docker_env_example" "$docker_env"
            echo -e "${YELLOW}WARNING: Update $docker_env with secure values before production use${NC}"
        else
            echo -e "${RED}Missing $docker_env_example - cannot create Docker environment${NC}"
            exit 1
        fi
    fi

    # Create backend .env if it doesn't exist
    if [ ! -f "$backend_env" ]; then
        echo -e "${YELLOW}Creating backend .env with default development values...${NC}"
        cat > "$backend_env" << 'EOF'
# Database
DATABASE_URL=postgresql+asyncpg://fullrestore:fullrestore_dev@localhost:5432/fullrestore

# Redis
REDIS_URL=redis://localhost:6379/0

# S3/MinIO
S3_ENDPOINT_URL=http://localhost:9000
S3_ACCESS_KEY=minioadmin
S3_SECRET_KEY=minioadmin
S3_BUCKET_TFSTATE=fullrestore-tfstate
S3_BUCKET_SBOMS=fullrestore-sboms
S3_BUCKET_EXPORTS=fullrestore-exports

# Security
CREDENTIAL_ENCRYPTION_KEY=dev_key_32_chars_exactly_here!!!
JWT_SECRET_KEY=dev_jwt_secret_key_change_in_prod
JWT_ALGORITHM=HS256
JWT_ACCESS_TOKEN_EXPIRE_MINUTES=30

# Environment
ENVIRONMENT=development
LOG_LEVEL=DEBUG

# GitHub (optional for development)
GITHUB_WEBHOOK_SECRET=dev_webhook_secret

# GitOps (Required for Deployments)
# Native GitOps handles PR-based plan/apply directly
GITOPS_ENABLED=true
GITOPS_DEFAULT_BRANCH=main

# Codex App Server
CODEX_APPSERVER_ENABLED=true
# Leave empty to allow all authenticated users when enabled
CODEX_APPSERVER_CANARY_USER_IDS=
EOF
        echo -e "${YELLOW}WARNING: Update $backend_env with secure values before production use${NC}"
    fi
}

# Save PID to file
save_pid() {
    local name=$1
    local pid=$2
    echo "$pid" > "$PID_DIR/$name.pid"
}

# Wait for service with timeout
wait_for_service() {
    local name=$1
    local check_cmd=$2
    local start_time=$(date +%s)

    echo -n "Waiting for $name"
    while ! eval "$check_cmd" > /dev/null 2>&1; do
        local elapsed=$(($(date +%s) - start_time))
        if [ $elapsed -ge $HEALTH_CHECK_TIMEOUT ]; then
            echo -e "\n${RED}Timeout waiting for $name after ${HEALTH_CHECK_TIMEOUT}s${NC}"
            return 1
        fi
        echo -n "."
        sleep 1
    done
    echo -e " ${GREEN}ready${NC}"
    return 0
}

# Cleanup function
cleanup() {
    echo -e "\n${YELLOW}Shutting down application processes...${NC}"

    # Kill application processes
    for pidfile in "$PID_DIR"/*.pid; do
        if [ -f "$pidfile" ]; then
            local pid=$(cat "$pidfile")
            local name=$(basename "$pidfile" .pid)
            if kill -0 "$pid" 2>/dev/null; then
                echo -e "  Stopping $name (PID: $pid)..."
                kill "$pid" 2>/dev/null || true
            fi
            rm -f "$pidfile"
        fi
    done

    echo -e "${YELLOW}Note: Docker services (postgres, redis, minio) are still running.${NC}"
    echo -e "${YELLOW}Run ./stop-dev.sh to stop everything including Docker services.${NC}"
    echo -e "${GREEN}Done.${NC}"
    exit 0
}
trap cleanup SIGINT SIGTERM

echo -e "\n${BLUE}Checking prerequisites...${NC}"
check_prereqs
echo -e "${GREEN}All prerequisites satisfied${NC}"

setup_dirs
setup_env_files

# Start Docker services (PostgreSQL, Redis, MinIO)
echo -e "\n${BLUE}[1/5] Starting Docker services (PostgreSQL, Redis, MinIO)...${NC}"
cd "$PROJECT_ROOT/infrastructure/docker"

# Source the docker .env for compose
set -a
source .env
set +a

docker compose up -d postgres redis minio

# Wait for services to be healthy
echo -e "${YELLOW}Waiting for Docker services to be healthy...${NC}"

wait_for_service "PostgreSQL" "docker compose exec -T postgres pg_isready -U fullrestore -d fullrestore" || exit 1
wait_for_service "Redis" "docker compose exec -T redis redis-cli ping" || exit 1
wait_for_service "MinIO" "curl -sf http://localhost:9000/minio/health/live" || exit 1

# Create MinIO buckets using mc (MinIO Client)
echo -e "${YELLOW}Creating MinIO buckets...${NC}"
MINIO_NETWORK=$(docker inspect fullrestore-minio --format '{{range $k, $v := .NetworkSettings.Networks}}{{$k}}{{end}}' 2>/dev/null || true)

if [ -z "$MINIO_NETWORK" ]; then
    echo -e "${YELLOW}Could not detect Docker network, skipping bucket creation${NC}"
else
    docker run --rm --entrypoint sh --network "$MINIO_NETWORK" minio/mc:latest -c '
        mc alias set local http://fullrestore-minio:9000 minioadmin minioadmin --api s3v4
        mc mb --ignore-existing local/fullrestore-tfstate
        mc mb --ignore-existing local/fullrestore-sboms
        mc mb --ignore-existing local/fullrestore-exports
    ' 2>/dev/null && echo -e "${GREEN}Buckets created/verified${NC}" || echo -e "${YELLOW}Bucket creation skipped (may already exist)${NC}"
fi

# Start Backend
echo -e "\n${BLUE}[2/5] Starting Backend (FastAPI)...${NC}"
cd "$PROJECT_ROOT/backend"

# Clean virtual environment if requested
if [ "$CLEAN_VENV" = true ] && [ -d ".venv" ]; then
    echo -e "${YELLOW}Removing existing virtual environment...${NC}"
    rm -rf .venv
fi

if [ ! -d ".venv" ]; then
    echo -e "${YELLOW}Creating virtual environment...${NC}"
    python3 -m venv .venv
fi

source .venv/bin/activate

# Force reinstall if requested
if [ "$REINSTALL_DEPS" = true ]; then
    rm -f .venv/.installed
fi

# Check if dependencies need to be installed
NEEDS_INSTALL=false
if [ ! -f ".venv/.installed" ]; then
    NEEDS_INSTALL=true
elif [ ! -f ".venv/bin/uvicorn" ] || [ ! -f ".venv/bin/celery" ]; then
    # Validate that key executables exist even if .installed marker exists
    echo -e "${YELLOW}Missing required executables, reinstalling dependencies...${NC}"
    rm -f .venv/.installed
    NEEDS_INSTALL=true
fi

if [ "$NEEDS_INSTALL" = true ]; then
    echo -e "${YELLOW}Installing backend dependencies...${NC}"
    pip install -e ".[dev]"
    if [ $? -eq 0 ]; then
        touch .venv/.installed
    else
        echo -e "${RED}Failed to install dependencies${NC}"
        exit 1
    fi
fi

# Load backend environment variables
if [ -f ".env" ]; then
    echo -e "${YELLOW}Loading backend environment variables...${NC}"
    set -a
    source .env
    set +a
fi

# Run migrations
echo -e "${YELLOW}Running database migrations...${NC}"
alembic upgrade head 2>/dev/null || echo -e "${YELLOW}Migrations skipped (may already be current or no migrations exist)${NC}"

# Start uvicorn in background
echo -e "${GREEN}Starting API server on http://localhost:8000${NC}"
uvicorn src.api:app --reload --port 8000 > "$LOG_DIR/backend.log" 2>&1 &
BACKEND_PID=$!
save_pid "backend" $BACKEND_PID

# Wait for backend to be ready
wait_for_service "Backend API" "curl -sf http://localhost:8000/health" || {
    echo -e "${RED}Backend API failed to start!${NC}"
    echo -e "${YELLOW}Check logs: tail -f $LOG_DIR/backend.log${NC}"
    echo -e "${YELLOW}Common fixes:${NC}"
    echo -e "${YELLOW}  - Run with --reinstall to reinstall dependencies${NC}"
    echo -e "${YELLOW}  - Run with --clean-venv to recreate virtual environment${NC}"
    # Show last few lines of error log
    if [ -f "$LOG_DIR/backend.log" ]; then
        echo -e "\n${RED}Last 10 lines of backend.log:${NC}"
        tail -10 "$LOG_DIR/backend.log"
    fi
    exit 1
}

# Start Celery worker
echo -e "\n${BLUE}[3/5] Starting Celery worker...${NC}"
celery -A celery_config worker --loglevel=info -Q default,analysis,deployment,state_sync,cleanup > "$LOG_DIR/celery-worker.log" 2>&1 &
CELERY_WORKER_PID=$!
save_pid "celery-worker" $CELERY_WORKER_PID
sleep 2
if ! kill -0 "$CELERY_WORKER_PID" 2>/dev/null; then
    echo -e "${RED}Celery worker failed to start.${NC}"
    echo -e "${YELLOW}Check logs: tail -f $LOG_DIR/celery-worker.log${NC}"
    if [ -f "$LOG_DIR/celery-worker.log" ]; then
        echo -e "\n${RED}Last 20 lines of celery-worker.log:${NC}"
        tail -20 "$LOG_DIR/celery-worker.log"
    fi
    exit 1
fi
echo -e "${GREEN}Celery worker started (PID: $CELERY_WORKER_PID)${NC}"

# Start Celery Beat scheduler for periodic tasks
echo -e "\n${BLUE}[4/5] Starting Celery Beat scheduler...${NC}"
celery -A celery_config beat --loglevel=info > "$LOG_DIR/celery-beat.log" 2>&1 &
CELERY_BEAT_PID=$!
save_pid "celery-beat" $CELERY_BEAT_PID
echo -e "${GREEN}Celery Beat started (PID: $CELERY_BEAT_PID)${NC}"
echo -e "${YELLOW}  Scheduled tasks: state sync (5min), session cleanup (1hr), history cleanup (daily)${NC}"

# Start Frontend
echo -e "\n${BLUE}[5/5] Starting Frontend (Next.js)...${NC}"
cd "$PROJECT_ROOT/frontend"

if [ ! -d "node_modules" ]; then
    echo -e "${YELLOW}Installing frontend dependencies...${NC}"
    npm install
fi

echo -e "${GREEN}Starting frontend on http://localhost:3000${NC}"
npm run dev > "$LOG_DIR/frontend.log" 2>&1 &
FRONTEND_PID=$!
save_pid "frontend" $FRONTEND_PID

# Wait for frontend to be ready
wait_for_service "Frontend" "curl -sf http://localhost:3000" || {
    echo -e "${YELLOW}Frontend may still be compiling... check logs: tail -f $LOG_DIR/frontend.log${NC}"
}

# Return to project root
cd "$PROJECT_ROOT"

# Print summary
echo -e "\n${GREEN}=== All services started ===${NC}"
echo -e ""
echo -e "  ${BLUE}Services:${NC}"
echo -e "    Frontend:      http://localhost:3000"
echo -e "    Backend API:   http://localhost:8000"
echo -e "    API Docs:      http://localhost:8000/docs"
echo -e "    MinIO Console: http://localhost:9001 (minioadmin/minioadmin)"
echo -e ""
echo -e "  ${BLUE}Logs:${NC}"
echo -e "    Backend:       $LOG_DIR/backend.log"
echo -e "    Celery Worker: $LOG_DIR/celery-worker.log"
echo -e "    Celery Beat:   $LOG_DIR/celery-beat.log"
echo -e "    Frontend:      $LOG_DIR/frontend.log"
echo -e ""
echo -e "  ${BLUE}Commands:${NC}"
echo -e "    View logs:     tail -f $LOG_DIR/*.log"
echo -e "    Stop all:      ./stop-dev.sh"
echo -e "    Stop apps:     Press Ctrl+C"
echo -e ""
echo -e "${YELLOW}Press Ctrl+C to stop application processes (Docker services will keep running)${NC}\n"

# Wait for any process to exit
wait
