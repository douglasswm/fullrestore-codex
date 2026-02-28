# Fix AI Agent Interactive UX: Task Planning & User Clarification

**Date**: 2026-02-05
**Status**: Planning
**Scope**: Add missing agent interactivity - task planning and user clarification tools

---

## Problem Statement

The AI agent lacks key interactive capabilities:

1. **No approval button appears** after proposals
2. **No step-by-step task list** shown to users before execution
3. **No clarification tool** for the agent to ask questions
4. **`requires_approval` flag is ignored** on tools that need it

---

## Root Cause Analysis (Detailed)

### Issue 1: Approval Button Not Appearing

**5 contributing factors identified:**

| Factor | Location | Problem |
|--------|----------|---------|
| Magic string detection | `ChatMessage.tsx:89-96` | Checks for exact strings `"## Infrastructure Proposal"` and `"Ready to deploy?"` - fragile |
| Dual approval mechanisms | `page.tsx:263` + `ChatMessage.tsx` | Both PlanSummary AND inline buttons compete - unclear which is primary |
| Event timing | `chat.py:660` | `intent_generated` publishes AFTER `complete` - state update timing may race |
| hasPendingProposal flag | `ChatMessageList.tsx:43` | Only shows buttons on last message if `hasPendingProposal && isLastMessage && !isStreaming` |
| PlanSummary condition | `page.tsx:263` | `pendingIntent && !previewResources.length` - hides when preview arrives |

### Issue 2: No Step-by-Step Task List

- Agent immediately executes tools without publishing a plan
- `generate_infrastructure_proposal_with_tools()` loops through Claude's tool calls directly
- No "planning phase" where agent lists intended actions
- Tool executions published individually but no consolidated task list

### Issue 3: No Clarification Tool

- No `ask_user_question` tool registered in `tools/` directory
- Closest mechanism is `credential_request` WebSocket event (backend-triggered, not agent-controlled)
- No pause/resume mechanism in the agentic loop

### Issue 4: `requires_approval` Flag Ignored

- Flag exists on `terraform_apply` and `rollback` tools
- `ToolExecutor` sets `result.requires_approval` from definition (line 129)
- But no code actually blocks execution - it's metadata only
- Frontend must implement approval UI based on this flag (not done)

---

## Proposed Solutions

### Phase 1: Fix Approval Button Display (Quick Win)

**Goal**: Make approval buttons reliably appear after proposals.

**1.1 Remove fragile magic string detection**
- File: `frontend/src/components/chat/ChatMessage.tsx`
- Instead of checking message content for magic strings, use `hasPendingProposal` prop directly
- The last assistant message should show approval buttons when `hasPendingProposal=true`

**1.2 Simplify to single approval mechanism**
- Keep inline `ApprovalButtons` in ChatMessage (integrated UX)
- Remove or repurpose PlanSummary card (redundant with inline buttons)

**1.3 Ensure correct event ordering**
- File: `backend/src/api/chat.py`
- Publish `intent_generated` BEFORE `complete` so frontend has state ready

### Phase 2: Add Task Planning Phase

**Goal**: Agent generates and displays a task list before executing.

**2.1 Create `generate_task_plan` tool**
- File: `backend/src/services/tools/cognitive.py`
- Returns structured list of steps the agent intends to take
- Schema: `{steps: [{id, action, description, tool_name}], estimated_duration, risks}`

**2.2 Add "planning" phase WebSocket event**
- File: `backend/src/services/chat_websocket.py`
- New event `task_plan_generated` with step list

**2.3 Update system prompt to require planning first**
- File: `backend/src/services/agents/base.py`
- Add instruction: "Before executing any tools, first call generate_task_plan to outline your approach"

**2.4 Create TaskPlanCard frontend component**
- File: `frontend/src/components/chat/TaskPlanCard.tsx`
- Numbered steps with status indicators (pending, running, complete)

### Phase 3: Add User Clarification Tool

**Goal**: Agent can pause and ask user questions.

**3.1 Create `ask_user_question` tool**
- File: `backend/src/services/tools/interactive.py` (new file)
- Category: COGNITIVE (available in PLAN mode)
- Returns: `{requires_response: true, question, question_id, options?}`

**3.2 Add WebSocket event for questions**
- File: `backend/src/services/chat_websocket.py`
- Event: `user_question_requested` with question data

**3.3 Pause agentic loop when question asked**
- File: `backend/src/services/cognitive_service.py`
- Detect `requires_response` in tool result
- Store state and wait for user response via new endpoint

**3.4 Add answer endpoint**
- File: `backend/src/api/chat.py`
- `POST /sessions/{id}/answer` - Resumes the agentic loop with user's answer

**3.5 Create QuestionCard frontend component**
- File: `frontend/src/components/chat/QuestionCard.tsx`
- Displays question with optional buttons or text input

### Phase 4: Implement Approval Gating

**Goal**: Tools with `requires_approval=True` pause for confirmation.

**4.1 Add approval queue in ToolExecutor**
- File: `backend/src/services/tools/tool_executor.py`
- Check `requires_approval` before execution
- Return `{pending_approval: true, tool_name, inputs}` instead of executing

**4.2 Add WebSocket event for approval requests**
- Event: `tool_approval_requested` with tool details

**4.3 Add approval endpoint**
- `POST /sessions/{id}/approve-tool` - Approves pending tool execution

---

## Files to Modify

### Backend
| File | Changes |
|------|---------|
| `src/api/chat.py` | Reorder events, add `/answer` and `/approve-tool` endpoints |
| `src/services/chat_websocket.py` | Add `task_plan_generated`, `user_question_requested`, `tool_approval_requested` events |
| `src/services/cognitive_service.py` | Add pause/resume logic for questions and approvals |
| `src/services/tools/cognitive.py` | Add `generate_task_plan` tool |
| `src/services/tools/interactive.py` | NEW: Add `ask_user_question` tool |
| `src/services/tools/tool_executor.py` | Add approval gating logic |
| `src/services/agents/base.py` | Update system prompt to require planning |

### Frontend
| File | Changes |
|------|---------|
| `src/components/chat/ChatMessage.tsx` | Remove magic string detection, use prop directly |
| `src/components/chat/TaskPlanCard.tsx` | NEW: Display task plan steps |
| `src/components/chat/QuestionCard.tsx` | NEW: Display agent questions |
| `src/stores/chatStore.ts` | Add handlers for new WebSocket events |
| `src/app/(authenticated)/chat/page.tsx` | Wire up new components |

---

## Verification

1. Send deployment request → Agent shows task plan before executing
2. Task plan has numbered steps with "Approve" button
3. Click Approve → Agent executes and shows progress on each step
4. If agent needs clarification → QuestionCard appears with input
5. Answer question → Agent continues
6. Proposal completes → Inline approval buttons appear in message
7. Click "Yes, deploy" → Approval flow triggers

---

## Risks & Mitigations

| Risk | Mitigation |
|------|------------|
| State complexity for pause/resume | Store state in Redis with session_id key |
| Race conditions with WebSocket events | Use sequence numbers or debouncing |
| Breaking existing flow | Feature flag to enable new interactive mode |

---

## Implementation Order

**Approved Scope**: All 4 phases

### Step 1: Fix Approval Button (Phase 1)
1. Edit `ChatMessage.tsx` - Remove magic string check, use `showApprovalButtons` prop directly
2. Edit `chat.py` - Reorder WebSocket events so `intent_generated` fires before `complete`
3. Test: Approval buttons should now appear reliably

### Step 2: Add Task Planning (Phase 2)
1. Create `generate_task_plan` tool in `cognitive.py`
2. Add `task_plan_generated` WebSocket event in `chat_websocket.py`
3. Update system prompt in `base.py` to require planning
4. Create `TaskPlanCard.tsx` component
5. Wire up in `chatStore.ts` and `page.tsx`
6. Test: Agent should display steps before executing

### Step 3: Add User Clarification (Phase 3)
1. Create `interactive.py` with `ask_user_question` tool
2. Add `user_question_requested` WebSocket event
3. Modify `cognitive_service.py` to pause on `requires_response`
4. Add `/answer` endpoint in `chat.py`
5. Create `QuestionCard.tsx` component
6. Test: Agent should be able to ask questions and wait

### Step 4: Approval Gating (Phase 4)
1. Modify `tool_executor.py` to check `requires_approval` before execution
2. Add `tool_approval_requested` WebSocket event
3. Add `/approve-tool` endpoint
4. Update `chatStore.ts` to handle approval requests
5. Test: `terraform_apply` should require approval before executing

---

## Success Criteria

- [x] Approval buttons appear on every proposal message
- [x] Agent shows numbered task list before executing
- [x] Agent can ask clarifying questions and wait for response
- [x] Dangerous tools (terraform_apply, rollback) require explicit approval

---

## Implementation Complete (2026-02-05)

All 4 phases have been implemented:

### Phase 1: Fix Approval Button Display ✅
- Removed fragile magic string detection in `ChatMessage.tsx`
- Now uses `showApprovalButtons` prop directly from parent
- `hasPendingProposal` state added to chatStore

### Phase 2: Add Task Planning Phase ✅
- Created `generate_task_plan` tool in `cognitive.py`
- Added `task_plan_generated` WebSocket event
- Created `TaskPlanCard.tsx` frontend component
- Store handlers in `chatStore.ts`

### Phase 3: Add User Clarification Tool ✅
- Created `interactive.py` with `ask_user_question`, `present_options`, `request_confirmation` tools
- Added `user_question_requested` WebSocket event
- Created `QuestionCard.tsx` frontend component
- Added `/answer` API endpoint

### Phase 4: Approval Gating ✅
- Modified `tool_executor.py` to check `requires_approval` before execution
- Added `ApprovalCallback` mechanism for interactive approval
- Added `tool_approval_required` WebSocket event
- Added `/approve-tool` API endpoint

