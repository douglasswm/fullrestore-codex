# Codex App Server Implementation

Last updated: 2026-02-28

## Objective

Integrate Codex App Server deployment orchestration into the existing authenticated FullRestore workflow without breaking existing `/api/chat` and `/api/deployments` behavior.

The Codex path reuses existing GitOps behavior:

1. proposal generation
2. Terraform generation
3. PR creation
4. deployment after PR merge/approval

## Rollout Controls

Environment variables:

- `CODEX_APPSERVER_ENABLED` (default `false`)
- `CODEX_APPSERVER_CANARY_USER_IDS` (default empty CSV)

Behavior:

- Router `/api/codex/appserver/rpc` is registered only when `CODEX_APPSERVER_ENABLED=true`.
- If `CODEX_APPSERVER_CANARY_USER_IDS` is set, only listed authenticated database user UUIDs can access the endpoint.

## JSON-RPC Method Surface

Implemented methods:

- `initialize`
- `repository/list`
- `thread/new`
- `thread/get`
- `thread/list`
- `turn/new`
- `turn/get`
- `turn/cancel`
- `plan/approve`
- `deployment/create_pr`
- `deployment/get`
- `deployment/logs`
- `deployment/pr/get`
- `deployment/pr/approve`
- `item/list`
- `mcp/list_tools`
- `mcp/call_tool`

## Execution Model

### Durable turns

`turn/new` and `plan/approve` now use durable turn records and Celery-backed execution:

- `codex_turns` table persists turn state across process restarts.
- `turn/new` writes user message + durable turn row, then queues worker task.
- `plan/approve` validates plan phase and queues a special Terraform-generation turn.
- `turn/get` reads durable state.
- `turn/cancel` revokes Celery task (`revoke(..., terminate=True)`) and marks turn cancelled.

### Shared deployment orchestration

Chat REST and Codex RPC share orchestration logic in:

- `src/services/chat_deployment_orchestration_service.py`

Shared responsibilities:

- plan-approval precondition validation
- provider credential resolution
- deployment record creation
- queueing `deploy_from_chat_task`
- WebSocket phase notifications

### Idempotency / race protection

Atomic claim added in `chat_service`:

- `mark_plan_approved_if_unset(session_id, user_id)`

Flow:

- claim `plan_approved=true` before queueing deployment
- on enqueue failure, clear approval and mark deployment failed when applicable

This closes duplicate PR creation on retries/races for both chat and Codex flows.

### PR review / merge reuse

PR review/approval is centralized in:

- `src/services/deployment_pr_service.py`

Used by both:

- REST endpoints (`/api/deployments/{id}/pr*`)
- Codex RPC methods (`deployment/pr/get`, `deployment/pr/approve`)

## Data Model

Migration:

- `backend/alembic/versions/20260228_000001_add_codex_turns_table.py`

Table:

- `codex_turns` (`id`, `thread_id`, `user_id`, `status`, `celery_task_id`, `user_message_id`, `assistant_message_id`, `error`, `started_at`, `completed_at`)

## Observability

Metrics:

- `fullrestore_codex_appserver_rpc_total{method,status}`
- `fullrestore_codex_appserver_rpc_duration_seconds{method}`
- `fullrestore_codex_appserver_turn_total{status}`

Structured logging fields added along Codex service/worker paths:

- `method`
- `thread_id`
- `turn_id`
- `deployment_id`
- `status`

## Compatibility Guarantees

This integration is strict-additive:

- existing `/api/chat` and `/api/deployments` paths remain available
- existing response contracts remain intact
- Codex app server methods are additive and feature-gated
- rollout is dark-launch + canary-first by default

## Minimal Smoke Checks

1. Endpoint gating:
   - `CODEX_APPSERVER_ENABLED=false` => RPC endpoint not exposed.
   - Canary allowlist set + non-listed user => `403`.
2. Turn lifecycle:
   - `turn/new` => `running` then `completed/failed` via `turn/get`.
3. Deployment flow:
   - `plan/approve` -> `deployment/create_pr` -> `deployment/pr/get` -> `deployment/pr/approve` -> `deployment/get` polling.
4. Non-regression:
   - existing chat approval + deployment PR REST endpoints still work.
