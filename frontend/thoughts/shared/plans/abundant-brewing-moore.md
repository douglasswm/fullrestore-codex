# Remove Q&A Path - Make Chat Deployment-Focused

## Overview

Remove the Q&A code path from the chat flow, making all chat interactions deployment-focused. This simplifies the codebase, eliminates intent classification overhead, and sharpens the product's value proposition as a "Natural Language to Infrastructure" tool.

## Current State Analysis

The chat flow currently:

1. Classifies every user message via `classify_user_intent()` (extra Claude API call)
2. Routes to either `_handle_qa_request()` (Q&A) or `_handle_deployment_request()` (deployment)
3. Maintains `ChatMode` enum with `CODEBASE_QA` and `DEPLOYMENT` values
4. Has separate streaming logic for Q&A responses

### Key Discoveries:

- Intent classification: `backend/src/services/cognitive_service.py:662-707`
- Q&A handler: `backend/src/api/chat.py:480-536`
- Q&A streaming: `backend/src/services/cognitive_service.py:549-628`
- ChatMode enum: `backend/src/models/chat.py:12-17`
- Context service: `backend/src/services/chat_context_service.py` (entire file)
- Q&A prompt: `backend/src/services/prompts/chat_system.md` (entire file)

## Desired End State

All chat messages route directly to deployment proposal generation:

```
User: "deploy my app" → generate_infrastructure_proposal_with_tools() → Proposal
User: "what is this repo?" → generate_infrastructure_proposal_with_tools() → "Based on analysis, here's what I'd recommend for deployment..."
```

No intent classification, no Q&A code path, no ChatMode.CODEBASE_QA.

## What We're NOT Doing

- Removing the `mode` database column (keep for historical data, just not used)
- Removing AgentMode (ADVISOR/COMMANDER) - this is different and stays
- Changing the deployment proposal generation logic
- Modifying the approve/reject flow

---

## Phase 1: Remove Backend Q&A Code

### Overview

Remove Q&A-related code from the backend while keeping deployment flow intact.

### Changes Required:

#### 1. Remove Intent Classification and Q&A Handler

**File**: `backend/src/api/chat.py`

Remove:

- Import of `chat_context_service` (line 32)
- `_handle_qa_request()` function (lines 480-536)
- Intent classification logic in `_generate_response()` (lines 445-473)

Simplify `_generate_response()` to always call `_handle_deployment_request()`:

```python
async def _generate_response(
    session_id: UUID,
    user_uuid: UUID,
    repository_id: UUID | None,
    user_message_content: str,
) -> None:
    """Generate deployment proposal response."""
    try:
        if not repository_id:
            await chat_websocket_manager.publish_error(
                str(session_id),
                "No repository associated with this session",
            )
            return

        access_token, repo_full_name, default_branch = await get_repository_access_token(
            user_uuid, repository_id
        )
        history = await chat_service.get_recent_messages_for_context(session_id)

        # Always route to deployment handling
        await _handle_deployment_request(
            session_id=session_id,
            user_uuid=user_uuid,
            repository_id=repository_id,
            user_message_content=user_message_content,
            access_token=access_token,
            repo_full_name=repo_full_name,
            default_branch=default_branch,
            history=history,
        )

    except Exception as e:
        logger.exception(f"Error generating response for session {session_id}: {e}")
        await chat_websocket_manager.publish_error(str(session_id), str(e))
```

#### 2. Remove Q&A Methods from Cognitive Service

**File**: `backend/src/services/cognitive_service.py`

Remove these methods:

- `classify_user_intent()` (lines 662-712)
- `_build_chat_system_prompt()` (lines 549-578)
- `stream_chat_response()` (lines 580-628)

#### 3. Remove ChatMode Enum

**File**: `backend/src/models/chat.py`

Remove `ChatMode` enum (lines 12-17).

Remove `mode` field from `ChatSession` model (line 104):

```python
# REMOVE THIS LINE:
mode: ChatMode = Field(default=ChatMode.CODEBASE_QA, description="Chat session mode")
```

#### 4. Remove Chat Context Service

**Files to delete**:

- `backend/src/services/chat_context_service.py`
- `backend/src/services/prompts/chat_system.md`

#### 5. Update Chat Service

**File**: `backend/src/services/chat_service.py`

Remove:

- Import of `ChatMode` (line 15)
- `set_session_mode()` method (lines 383-423)
- Mode parsing in `_row_to_session()` (lines 582-584)
- `mode` assignment in `_row_to_session()` return (line 602)

Update `_SESSION_COLUMNS` to remove `mode`:

```python
_SESSION_COLUMNS = """id, user_id, repository_id, title, created_at, updated_at,
                      selected_repository_ids, current_proposal_id, active_deployment_id,
                      agent_mode"""
```

#### 6. Remove Intent Classification Tests

**File**: `backend/tests/unit/test_cognitive_service.py`

Remove `TestIntentClassification` class (lines 308-420).

### Success Criteria:

#### Automated:

- [ ] `ruff check backend/src` passes
- [ ] `pytest tests/unit/test_cognitive_service.py` passes (without intent tests)
- [ ] `pytest tests/unit/test_chat_service.py` passes

---

## Phase 2: Remove Frontend Q&A Code

### Overview

Remove Q&A-related types and state from the frontend.

### Changes Required:

#### 1. Remove ChatMode from Store

**File**: `frontend/src/stores/chatStore.ts`

Remove:

- `ChatMode` type (line 24)
- `mode` state field (line 71)
- `mode: "qa"` initial state (line 139)
- `setMode` action interface (line 106)
- `setMode` implementation (lines 557-565)

#### 2. Clean Up Store Interface

**File**: `frontend/src/stores/chatStore.ts`

Remove from interface:

```typescript
// REMOVE:
mode: ChatMode;
setMode: (mode: ChatMode) => void;
```

### Success Criteria:

#### Automated:

- [ ] `npm run typecheck` passes
- [ ] `npm run lint` passes

---

## Phase 3: Verify Deployment Handler UX

### Overview

Verify the deployment handler provides helpful responses for all message types.

### Changes Required:

No code changes needed - the tool-augmented generation already handles ambiguous requests gracefully via the agentic loop.

### Success Criteria:

#### Manual:

- [ ] Send "what is this repo?" → Get deployment-focused response with options
- [ ] Send "deploy to DO" → Get infrastructure proposal
- [ ] Send vague message → Get clarifying questions about deployment

---

## Verification

### Automated Tests:

```bash
# Backend
cd backend
ruff check src tests
pytest tests/unit/test_cognitive_service.py -v
pytest tests/unit/test_chat_service.py -v

# Frontend
cd frontend
npm run typecheck
npm run lint
```

### Manual Testing:

1. Start backend and frontend
2. Create new chat session
3. Send various messages and verify all get deployment-focused responses

---

## Files Summary

### Files to Modify:

| File                                           | Changes                              |
| ---------------------------------------------- | ------------------------------------ |
| `backend/src/api/chat.py`                      | Remove Q&A handler, simplify routing |
| `backend/src/services/cognitive_service.py`    | Remove 3 Q&A methods                 |
| `backend/src/models/chat.py`                   | Remove ChatMode enum and mode field  |
| `backend/src/services/chat_service.py`         | Remove mode-related code             |
| `backend/tests/unit/test_cognitive_service.py` | Remove intent tests                  |
| `frontend/src/stores/chatStore.ts`             | Remove ChatMode and setMode          |

### Files to Delete:

| File                                           | Reason                |
| ---------------------------------------------- | --------------------- |
| `backend/src/services/chat_context_service.py` | Q&A context gathering |
| `backend/src/services/prompts/chat_system.md`  | Q&A system prompt     |
