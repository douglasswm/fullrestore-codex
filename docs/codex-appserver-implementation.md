# Codex App Server Augmentation Plan

Last updated: 2026-02-28

## Objective

Augment FullRestore with a Codex App Server-compatible surface while reusing
the existing chat/orchestrator architecture:

- `chat_sessions` as threads
- message persistence as items
- orchestrator background execution as turns
- existing MCP tools as passthrough capabilities

## Current Architecture Mapping

### Existing Building Blocks

- Thread-like persistence already exists in `chat_sessions`
- Item-like persistence already exists in `chat_messages`
- Turn execution path already exists via background `_generate_response(...)`
- Real-time event stream already exists through `ChatWebSocketManager`

### Added in Phase 1 (Scaffold)

- New adapter service:
  - `backend/src/codex_appserver/service.py`
- New authenticated JSON-RPC endpoint:
  - `POST /api/codex/appserver/rpc`
  - Router: `backend/src/api/codex_appserver.py`
- Router registration in FastAPI app:
  - `backend/src/api/__init__.py`
- New local stdio entrypoint:
  - `backend/codex_appserver.py`

## Phase 1 RPC Surface (Implemented)

- `initialize`
- `thread/new`
- `thread/get`
- `thread/list`
- `turn/new`
- `turn/get`
- `turn/cancel`
- `item/list`
- `mcp/list_tools`
- `mcp/call_tool`

## Method Semantics (Phase 1)

### `thread/new`

Creates a chat session for the authenticated user.

Required params:
- `repository_id` (UUID)

Optional params:
- `title`

### `turn/new`

Adds a user message and schedules orchestrator execution in background.
Turn status is tracked in-memory (`running/completed/failed/cancelled`).

Required params:
- `thread_id` (UUID)
- `content` (string)

### `item/list`

Returns chat messages for a thread as appserver items.

Required params:
- `thread_id` (UUID)

Optional params:
- `limit` (default: 100, max: 200)
- `offset` (default: 0)

### `mcp/*`

Passthrough to existing MCP tool registry/handlers in `src/mcp/tools.py`.

## Phase 1 Limitations

- Turn records are in-memory only:
  - not shared across processes
  - not durable across restarts
- No dedicated `turn_events` or `items` table for full lifecycle replay
- No websocket/SSE appserver event subscription endpoint yet
- Tool approval resume path in chat remains incomplete (`TODO` in `chat.py`)

## Phase 2 (Production Core)

### 1) Persist Turns and Events

Add tables:
- `codex_turns`
- `codex_turn_events`

Migration file (new):
- `backend/alembic/versions/<timestamp>_add_codex_turn_tables.py`

Service changes:
- Replace in-memory turn map with DB-backed state
- Keep in-memory task handle map only for cancellation

### 2) Durable Item Projection

Add mapping table (optional but recommended):
- `codex_items` (`item_id` -> source message/tool event)

Benefits:
- stable IDs across replay
- ordering guarantees
- easy event pagination

### 3) Approval Workflow Completion

Complete pending path:
- `backend/src/api/chat.py` (`approve_tool` currently TODO)

Required:
- persist pending approvals with correlation to turn/tool call
- resume exact paused execution (not a synthetic “Yes, proceed” user message)

### 4) Event Subscription API

Add endpoint:
- `GET /api/codex/appserver/events` (SSE) or websocket variant

Project existing events from `ChatWebSocketManager` into:
- `item.started`
- `item.delta`
- `item.completed`
- `turn.completed`
- `turn.failed`

## Phase 3 (Protocol Completeness)

- Add method families required by broader Codex integrations:
  - thread/item retrieval by ID
  - event replay from cursor
  - richer MCP session scoping
- Add contract tests for:
  - method responses
  - event ordering
  - cancellation semantics
  - approval handshake semantics

## Security and Auth Model

### HTTP mode (implemented)

- Uses existing JWT auth middleware
- User context comes from `CurrentUser.get_db_user_id()`
- Thread access checks reuse `chat_service.get_session(..., user_id)`

### stdio mode (local only)

- Entry point: `python -m codex_appserver`
- Expects `params.user_id` (UUID) for user-scoped methods
- Should not be used as an exposed multi-tenant transport

## Quick Test Commands

Run from `backend/`:

```bash
python -m compileall src/codex_appserver src/api/codex_appserver.py codex_appserver.py
ruff check src/codex_appserver src/api/codex_appserver.py
```

Example authenticated RPC call:

```bash
curl -X POST "http://localhost:8000/api/codex/appserver/rpc" \
  -H "Authorization: Bearer <access-token>" \
  -H "Content-Type: application/json" \
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}'
```

