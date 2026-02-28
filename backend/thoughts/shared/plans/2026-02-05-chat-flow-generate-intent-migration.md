# Chat Flow Migration: Replace Deprecated `generate_infrastructure_proposal_with_tools()`

**Date**: 2026-02-05
**Status**: Ready for Implementation

## Summary

The chat flow migration to Context Lake architecture is 95% complete. One critical gap remains:

**`_handle_deployment_request()` in `chat.py:557` still calls the deprecated `generate_infrastructure_proposal_with_tools()` instead of the new `generate_intent()` method.**

Everything else is already migrated (approval endpoint, GitOps task, WebSocket events, session model).

## The Problem

Current code path (DEPRECATED):
```
User message → generate_infrastructure_proposal_with_tools() → InfrastructureProposal → infrastructure_proposals table → current_proposal_id
```

Should be (Context Lake):
```
User message → generate_intent() → DeploymentIntent → set_current_intent() → current_intent (JSONB)
```

## Files to Modify

| File | Change |
|------|--------|
| `backend/src/api/chat.py` | Replace deprecated call in `_handle_deployment_request()` (lines 467-709) |

## Implementation Steps

### Step 1: Add Imports (top of chat.py)

```python
from src.models.deployment_intent import CloudProvider, ScalingTier, DeploymentIntent
```

### Step 2: Replace Intent Generation (lines 525-564)

**Remove:**
```python
# Lines 531-555: Tool execution callback (not needed with Pydantic AI agents)
collected_tool_records: list[dict[str, Any]] = []
async def publish_tool_callback(record: dict[str, Any]) -> None:
    # ... callback code ...

# Lines 557-564: Deprecated call
proposal, _tool_records = await cognitive_service.generate_infrastructure_proposal_with_tools(...)
```

**Replace with:**
```python
# Generate deployment intent using Context Lake architecture
intent = await cognitive_service.generate_intent(
    analysis=analysis,
    user_preferences={"natural_language_input": user_message_content},
    target_provider=CloudProvider.DIGITALOCEAN,
    target_tier=ScalingTier.STARTER,
)
```

### Step 3: Replace Storage (lines 568-598)

**Remove:**
```python
# Insert into infrastructure_proposals table
await conn.execute("""
    INSERT INTO infrastructure_proposals (...)
    VALUES (...)
""", ...)

# Update session with proposal_id
await conn.execute("""
    UPDATE chat_sessions
    SET current_proposal_id = $1, mode = 'deployment', ...
""", ...)
```

**Replace with:**
```python
# Store intent in session using existing service method
await chat_service.set_current_intent(
    session_id=session_id,
    intent=intent.model_dump(),
    target_repository=repo_full_name,
    user_id=user_uuid,
)
```

### Step 4: Update Response Message (lines 600-630)

**Replace** the response building to use `DeploymentIntent` fields:
```python
response_lines = [
    "## Deployment Plan\n\n",
    f"**Provider:** {intent.cloud_provider.value}\n",
    f"**Region:** {intent.region}\n",
    f"**Scaling Tier:** {intent.scaling_tier.value}\n",
    f"**Estimated Cost:** ${intent.estimated_monthly_cost_usd or 0:.2f}/mo\n\n",
]

if intent.assumptions:
    response_lines.append("### Assumptions\n")
    for assumption in intent.assumptions:
        response_lines.append(f"- {assumption}\n")

if intent.risks:
    response_lines.append("\n### Risks & Requirements\n")
    for risk in intent.risks:
        response_lines.append(f"- {risk}\n")

response_lines.append("\n---\n**Ready to deploy?** Click **Approve** to create a PR.\n")
response_content = "".join(response_lines)
```

### Step 5: Update WebSocket Publishing (lines 632-659)

**Remove:**
```python
await chat_websocket_manager.publish_proposal(...)
```

**Keep/Update:**
```python
await chat_websocket_manager.publish_intent_generated(
    session_id=str(session_id),
    intent=intent.model_dump(),
    assumptions=intent.assumptions or [],
    risks=intent.risks or [],
    estimated_cost=intent.estimated_monthly_cost_usd,
)
```

## What NOT to Change

1. **Approval endpoint** (`approve_proposal`) - Already uses GitOps via `deploy_from_chat_task`
2. **ChatSession model** - Already has `current_intent` field
3. **chat_service methods** - `set_current_intent()` already exists
4. **WebSocket events** - `publish_intent_generated()` already exists
5. **deploy_from_chat_task** - Already wraps the GitOps `deploy_task`

## Backwards Compatibility

The approval endpoint (line 912-917) already handles both paths:
```python
if not session.current_intent and not session.current_proposal_id:
    raise HTTPException(...)
```

Old sessions with `current_proposal_id` continue to work. New sessions use `current_intent`.

## Verification

### Manual Test
1. Start dev: `./start-dev.sh`
2. Open http://localhost:3000/chat
3. Connect a repository
4. Send: "deploy to digitalocean droplet in singapore region"
5. Verify:
   - No JSON parse errors
   - Intent generated with assumptions/risks displayed
   - Approve button works → PR created (GitOps)

### Automated Tests
```bash
cd backend
source .venv/bin/activate
pytest tests/unit/test_chat*.py -v
pytest tests/integration/test_chat*.py -v
```

## Risk Assessment

**Low risk** - This change:
- Uses existing, tested methods (`generate_intent()`, `set_current_intent()`)
- Follows the same pattern as the wizard flow (`/deployments/new`)
- Has backwards compatibility for existing sessions
- Only touches one function in one file
