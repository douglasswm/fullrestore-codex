# Fix Chat UI: Tool Display, Persistence, and Approval Button

**Date**: 2026-02-05
**Issues**:
1. React error when clicking tool calls (objects rendered as children)
2. Tool calls disappear when streaming completes
3. No "Approve" button shown despite prompt asking user to approve

---

## Issue 1: Fix React Error in ToolExecutionInline

### Root Cause
`ToolExecutionInline.tsx:129-131` assumes `item.output` is a string, but the backend sends objects (structured tool results like `{workload_type, compute, ...}`).

### Fix
**File**: `frontend/src/components/chat/ToolExecutionInline.tsx`

Convert output to string before rendering:
```tsx
// Lines 125-134 - Update output rendering section
{item.status === "success" && item.output && (
  <div>
    <span className="text-xs font-medium text-gray-500">Output:</span>
    <pre className="mt-1 max-h-32 overflow-auto rounded bg-white p-2 text-xs text-gray-700 dark:bg-gray-900 dark:text-gray-300">
      {(() => {
        const outputStr = typeof item.output === "string"
          ? item.output
          : JSON.stringify(item.output, null, 2);
        return outputStr.length > 500
          ? outputStr.slice(0, 500) + "..."
          : outputStr;
      })()}
    </pre>
  </div>
)}
```

---

## Issue 2: Tool Calls Disappear After Streaming

### Root Cause
`ChatMessageList.tsx` only shows `streamingToolExecutions` inside `StreamingMessage`, which is only rendered when `isStreaming === true`. Once streaming ends, tools vanish.

### Fix Options

**Option A (Recommended)**: Persist tool executions with the message
- Add `toolExecutions` field to `ChatMessage` type
- When `finalizeMessage()` is called, attach `streamingToolExecutions` to the message
- Render tool executions as part of `ChatMessage` component

**Option B**: Keep tools in actionHistory and show separately
- Add a collapsible "Actions" section below messages
- Less integrated but simpler

### Implementation (Option A)

**File**: `frontend/src/services/chat.ts`
- Add `tool_executions?: ActionHistoryItem[]` to `ChatMessage` type

**File**: `frontend/src/stores/chatStore.ts`
- In `finalizeMessage()`, attach current `streamingToolExecutions` to the message
- Clear `streamingToolExecutions` after attaching

**File**: `frontend/src/components/chat/ChatMessage.tsx`
- In `ChatMessage` component, render `message.tool_executions` if present (for assistant messages)

---

## Issue 3: No Approve Button

### Root Cause
The backend sends markdown text saying "Click Approve" but doesn't send WebSocket events to set `pendingIntent` or `previewResources`, which are required to show `PlanSummary` or `TerraformPreview` components.

### Fix Options

**Option A (Recommended)**: Backend sends `agent_status` event with proposal data
- After generating proposal, send WebSocket event to set `pendingIntent`
- Frontend's existing `PlanSummary` component will render

**Option B**: Add inline approve/reject buttons in message
- Parse message content to detect proposal
- Show inline buttons when proposal text detected
- Less clean but frontend-only fix

### Implementation (Option A)

**File**: `backend/src/api/chat.py`
- After storing proposal, send WebSocket `agent_status` event with:
  - `type: "proposal_ready"`
  - `proposal_id`
  - `assumptions` (from proposal)
  - `risks` (security recommendations)
  - `estimated_cost` (total_monthly_cost_usd)

**File**: `frontend/src/stores/chatStore.ts`
- Ensure `agent_status` handler sets `pendingIntent` state

---

## Implementation Order

1. ✅ **Fix Issue 1** (quick fix, unblocks testing) - Convert output to string in ToolExecutionInline
2. ✅ **Fix Issue 3** (enables approval flow) - Send `intent_generated` WebSocket event
3. ✅ **Fix Issue 2** (polish - tool persistence) - Persist tool executions with messages

---

## Files Modified

- `frontend/src/components/chat/ToolExecutionInline.tsx` - Handle object outputs
- `frontend/src/services/chat.ts` - Add `tool_executions` to ChatMessage type
- `frontend/src/stores/chatStore.ts` - Persist tools when finalizing message
- `frontend/src/components/chat/ChatMessage.tsx` - Render tool executions in completed messages
- `backend/src/api/chat.py` - Publish `intent_generated` event after proposal

---

## Verification

1. Start dev server
2. Send deployment request
3. Verify:
   - [x] Clicking tool call expands without error
   - [x] Tool output shows JSON-formatted data
   - [x] Approve/Modify buttons appear after proposal
   - [ ] Clicking Approve triggers proposal approval (manual test)
   - [x] Tool calls remain visible after response completes
