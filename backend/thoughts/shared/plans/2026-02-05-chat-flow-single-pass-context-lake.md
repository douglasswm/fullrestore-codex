# Chat Flow Single-Pass Context Lake Migration

## Overview

Migrate the chat deployment flow from the current two-stage architecture (IntentAgent → TerraformAgent) to a single-pass grounded architecture (Context Lake → TerraformAgent only). This eliminates the un-grounded `DeploymentIntent` generation step and aligns fully with Constitution v2.0.

**Key Addition**: Implement Pulumi Neo-style UX where **proposed file changes and PR cards are persisted in the chat conversation** as rich interactive components.

## Pulumi Neo UX Patterns to Adopt

Based on analysis of https://app.pulumi.com/douglasswm-org/neo/tasks/a3bb98a3-9b4d-4adb-a1b1-cc5201a6eee1

| Component | Description | Persistence |
|-----------|-------------|-------------|
| **Plan Summary Card** | Shows steps, assumptions, risks | Stored in message |
| **Task Checklist Card** | Numbered steps with completion status | Stored in message |
| **Proposed File Changes Card** | Expandable file list with +/- line counts | Stored in message |
| **Resource Preview Card** | Terraform resources to create + outputs | Stored in message |
| **Approval Gates** | "May I create a PR?" with [Yes] button | Interactive component |
| **PR Created Card** | Embedded GitHub PR info with link | Stored in message |
| **Thought Trail** | Expandable tool calls during work | Stored in message |

### Chat Message Structure (Neo-aligned)

Each assistant message can contain **rich components** that persist in chat history:

```typescript
interface ChatMessageContent {
  text?: string;
  components?: ChatComponent[];
}

type ChatComponent =
  | PlanSummaryComponent      // Plan steps + assumptions + risks
  | FileChangesComponent      // Proposed Terraform files
  | ResourcePreviewComponent  // Resources to create
  | ApprovalGateComponent     // Interactive Yes/No
  | PRCreatedComponent        // GitHub PR card
  | ThoughtTrailComponent;    // Tool calls (expandable)
```

## Current State Analysis

### Problem: Two AI Calls, First is Ungrounded

```
CURRENT FLOW (broken):
1. User: "deploy to digitalocean in india"
2. chat.py:524 → cognitive_service.generate_intent() → IntentAgent (NO Context Lake)
3. Store DeploymentIntent in session.current_intent
4. User approves
5. deploy_from_chat_task → deploy_task → execution_service.generate_configuration()
6. execution_service IGNORES stored intent, rebuilds Context Lake, runs TerraformAgent
7. Terraform generated (grounded, but user refinements lost)
```

**Issues:**
- IntentAgent (`intent_agent.py`) is NOT grounded by Context Lake
- Can hallucinate invalid regions, sizes, resource attributes
- Stored intent is discarded on approval - redundant AI call
- User refinements during chat are lost

### Key Files Affected

| File | Current Role | Change |
|------|--------------|--------|
| `backend/src/api/chat.py:467-652` | Calls `cognitive_service.generate_intent()` | Call Context Lake + TerraformAgent directly |
| `backend/src/services/cognitive_service.py:181-235` | `generate_intent()` with IntentAgent | Deprecate (keep for backward compat) |
| `backend/src/services/agents/intent_agent.py` | Un-grounded intent generation | Deprecate |
| `backend/src/services/chat_service.py:589-627` | Stores `current_intent` (dict) | Store `TerraformGenerationResult` |
| `backend/src/models/chat.py:114-127` | `current_intent: dict` field | Add `terraform_result` field |
| `backend/src/workers/chat_deployment_task.py` | Passes intent_json (ignored) | Use stored Terraform files directly |

## Desired End State

```
PROPOSED FLOW (grounded):
1. User: "deploy to digitalocean in india"
2. chat.py → Build Context Lake (schemas, repo, history, policies)
3. chat.py → run_terraform_agent(context) → TerraformAgentResult
4. Store TerraformAgentResult in session (HCL + metadata)
5. Show user preview: resources, cost, warnings (extracted from result)
6. User approves
7. deploy_from_chat_task → Use stored Terraform files directly (NO regeneration)
8. Create PR with stored files
```

**Benefits:**
- Single AI call, fully grounded by Context Lake
- No hallucination of invalid attributes (schema-validated)
- User refinements preserved (stored result used on approval)
- Faster (no redundant generation)
- Constitution v2.0 compliant

### Verification Checklist

- [ ] Chat message triggers Context Lake + TerraformAgent (not IntentAgent)
- [ ] Terraform files stored in session after generation
- [ ] Approval uses stored files (no regeneration)
- [ ] Preview shows resources, cost, warnings from grounded result
- [ ] IntentAgent not called from chat path
- [ ] Tests pass: `pytest tests/unit/test_chat*.py -v`

## What We're NOT Doing

1. **NOT removing IntentAgent entirely** - May be used elsewhere, separate cleanup
2. **NOT changing wizard flow** - Already uses Context Lake correctly
3. **NOT changing DeploymentIntent model** - Just not using it in chat flow
4. **NOT adding new UX components** - Reuse existing preview components

---

## Phase 1: Add Terraform Result Storage to Chat Session

### Overview
Add fields to store `TerraformGenerationResult` in the chat session, replacing the un-grounded `current_intent`.

### Changes Required

#### 1. Add terraform_result field to ChatSession model

**File**: `backend/src/models/chat.py`

```python
class ChatSession(BaseModel):
    # ... existing fields ...

    # DEPRECATED: current_intent - kept for backward compatibility
    current_intent: dict | None = Field(
        default=None,
        description="DEPRECATED: Use terraform_result instead"
    )

    # NEW: Store grounded Terraform generation result
    terraform_result: dict | None = Field(
        default=None,
        description="TerraformGenerationResult from Context Lake + TerraformAgent"
    )
    terraform_files: dict | None = Field(
        default=None,
        description="Generated Terraform files: {main_tf, variables_tf, outputs_tf, provider_tf}"
    )
```

#### 2. Add storage method to chat_service

**File**: `backend/src/services/chat_service.py`

Add new method after `set_current_intent()`:

```python
async def set_terraform_result(
    self,
    session_id: UUID,
    result: dict,
    terraform_files: dict,
    target_repository: str | None,
    user_id: UUID,
) -> ChatSession | None:
    """Store grounded Terraform generation result for a session.

    This replaces set_current_intent() for the Context Lake architecture.
    The result contains metadata (resources, cost, warnings) and the
    terraform_files contain the actual HCL code.
    """
    async with get_db() as conn:
        row = await conn.fetchrow(
            f"""
            UPDATE chat_sessions
            SET terraform_result = $1::jsonb,
                terraform_files = $2::jsonb,
                target_repository = $3,
                plan_approved = FALSE,
                plan_approved_at = NULL,
                updated_at = NOW()
            WHERE id = $4 AND user_id = $5
            RETURNING {_SESSION_COLUMNS}
            """,
            result,
            terraform_files,
            target_repository,
            session_id,
            user_id,
        )
        return self._row_to_session(row) if row else None
```

#### 3. Database migration

**File**: `backend/alembic/versions/20260205_000004_add_terraform_result_to_chat_sessions.py`

```python
def upgrade() -> None:
    op.add_column(
        "chat_sessions",
        sa.Column("terraform_result", postgresql.JSONB, nullable=True),
    )
    op.add_column(
        "chat_sessions",
        sa.Column("terraform_files", postgresql.JSONB, nullable=True),
    )

def downgrade() -> None:
    op.drop_column("chat_sessions", "terraform_files")
    op.drop_column("chat_sessions", "terraform_result")
```

### Success Criteria

#### Automated:
- [ ] Migration applies: `alembic upgrade head`
- [ ] Model validates: `python -c "from src.models.chat import ChatSession"`
- [ ] Lint passes: `ruff check backend/src/models/chat.py backend/src/services/chat_service.py`

#### Manual:
- [ ] New columns exist in database

---

## Phase 2: Replace Intent Generation with Context Lake + TerraformAgent

### Overview
Modify `_handle_deployment_request()` in chat.py to use Context Lake + TerraformAgent instead of `cognitive_service.generate_intent()`.

### Changes Required

#### 1. Update _handle_deployment_request

**File**: `backend/src/api/chat.py`

Replace lines ~512-540 (intent generation section):

```python
# BEFORE (un-grounded):
# intent = await cognitive_service.generate_intent(
#     analysis=analysis,
#     user_preferences={"natural_language_input": user_message_content},
#     target_provider=CloudProvider.DIGITALOCEAN,
#     target_tier=ScalingTier.STARTER,
# )
# await chat_service.set_current_intent(...)

# AFTER (grounded via Context Lake):
from src.services.context_lake import (
    ContextLake,
    ProviderSchemaFetcher,
    RepositoryContextProvider,
    DeploymentHistoryProvider,
    SecurityPolicyProvider,
    SchemaCache,
)
from src.services.agents.terraform_agent import (
    TerraformAgentDeps,
    run_terraform_agent,
)

# Build Context Lake for grounding
schema_cache = SchemaCache()
schema_fetcher = ProviderSchemaFetcher(cache=schema_cache)
repo_provider = RepositoryContextProvider(analysis_service=analysis_service)
history_provider = DeploymentHistoryProvider()
policy_provider = SecurityPolicyProvider()

context_lake = ContextLake(
    schema_fetcher=schema_fetcher,
    repo_provider=repo_provider,
    history_provider=history_provider,
    policy_provider=policy_provider,
)

# Publish status to WebSocket
await chat_websocket_manager.publish_tool_execution(
    str(session_id),
    "context_lake",
    {"action": "building_context"},
    "Gathering provider schemas, analyzing repository...",
)

context = await context_lake.build_context(
    provider="digitalocean",  # TODO: detect from user message
    repo_full_name=repo_full_name,
    branch=default_branch,
    access_token=access_token,
    user_id=str(user_uuid),
    organization_id=None,
)

# Generate grounded Terraform
await chat_websocket_manager.publish_tool_execution(
    str(session_id),
    "terraform_agent",
    {"action": "generating"},
    "Generating Terraform configuration...",
)

deps = TerraformAgentDeps(
    context=context,
    model_choice="sonnet",
    scaling_tier="starter",
    user_requirements=user_message_content,
    mode="PLAN",
)

terraform_result = await run_terraform_agent(deps)

if not terraform_result.success or not terraform_result.terraform:
    # Handle generation failure
    await chat_websocket_manager.publish_deployment_failed(
        str(session_id),
        "",
        terraform_result.errors[0].message if terraform_result.errors else "Generation failed",
    )
    return

# Store grounded result (terraform_result.terraform is TerraformOutput)
tf = terraform_result.terraform
terraform_files = {
    "main_tf": tf.main_tf,
    "variables_tf": tf.variables_tf,
    "outputs_tf": tf.outputs_tf,
    "provider_tf": tf.provider_tf,
}

result_metadata = {
    "reasoning": tf.reasoning,
    "estimated_cost": tf.estimated_cost,  # dict[str, float] breakdown
    "total_monthly_cost": tf.total_monthly_cost,  # property - sum
    "resources_created": tf.resources_created,  # list[str]
    "warnings": tf.warnings,  # list[str]
    "model_used": terraform_result.model_used,
    "generation_time_ms": terraform_result.generation_time_ms,
}

await chat_service.set_terraform_result(
    session_id=session_id,
    result=result_metadata,
    terraform_files=terraform_files,
    target_repository=repo_full_name,
    user_id=user_uuid,
)

# Publish preview to user (reuse existing event type)
await chat_websocket_manager.publish_intent_generated(
    str(session_id),
    {
        "resources": tf.resources_created,
        "estimated_cost": tf.total_monthly_cost,
        "warnings": tf.warnings,
        "reasoning": tf.reasoning,
    },
)
```

### Success Criteria

#### Automated:
- [ ] No import errors: `python -c "from src.api.chat import router"`
- [ ] Lint passes: `ruff check backend/src/api/chat.py`
- [ ] Type check: `mypy backend/src/api/chat.py --ignore-missing-imports`

#### Manual:
- [ ] Send "deploy to digitalocean" in chat
- [ ] WebSocket shows Context Lake and TerraformAgent tool calls
- [ ] Session has `terraform_result` and `terraform_files` populated
- [ ] Preview shows resources, cost, warnings

---

## Phase 3: Update Approval to Use Stored Terraform Files

### Overview
Modify the approval flow to use the stored Terraform files instead of regenerating.

### Changes Required

#### 1. Update deploy_from_chat_task

**File**: `backend/src/workers/chat_deployment_task.py`

Modify to pass stored Terraform files:

```python
@shared_task(bind=True, base=BaseTask, name="deploy_from_chat")
def deploy_from_chat_task(
    self: BaseTask,
    session_id: str,
    user_id: str,
    repository_url: str,
    branch: str,
    provider: str,
    provider_credentials: str,
    terraform_files: dict,  # NEW: Pre-generated files from Context Lake
    target_repository: str | None = None,
) -> dict[str, Any]:
    """Deploy using pre-generated Terraform files from Context Lake.

    Unlike the old flow, this does NOT regenerate Terraform.
    The files were already generated (grounded) during chat message handling.
    """
    # ... existing setup code ...

    # Use stored files instead of regenerating
    # Pass to gitops_service to create PR with these files
    pr_result = run_async(
        gitops_service.create_deployment_pr(
            repository_url=target_repository or repository_url,
            branch=branch,
            terraform_files=terraform_files,
            access_token=access_token,
            deployment_id=self.request.id,
        )
    )

    # ... rest of existing code ...
```

#### 2. Update approve_proposal endpoint

**File**: `backend/src/api/chat.py`

In `approve_proposal()` (around line 824-938), use stored files:

```python
# Get stored Terraform files from session
if not session.terraform_files:
    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="No Terraform configuration available. Send a deployment request first.",
    )

# Queue deployment with stored files (no regeneration)
task = deploy_from_chat_task.delay(
    session_id=str(session_id),
    user_id=str(user_uuid),
    repository_url=repo_full_name,
    branch=default_branch,
    provider=provider,
    provider_credentials=encrypted_credentials,
    terraform_files=session.terraform_files,  # Use stored files
    target_repository=session.target_repository or repo_full_name,
)
```

### Success Criteria

#### Automated:
- [ ] Task signature matches: `python -c "from src.workers.chat_deployment_task import deploy_from_chat_task"`
- [ ] Lint passes: `ruff check backend/src/workers/chat_deployment_task.py backend/src/api/chat.py`

#### Manual:
- [ ] Approve chat deployment
- [ ] PR created with Terraform files from session (verify files match)
- [ ] No additional AI call during approval (check logs)

---

## Phase 4: Update _row_to_session to Parse New Fields

### Overview
Ensure the new fields are properly parsed when reading from database.

### Changes Required

#### 1. Update _row_to_session

**File**: `backend/src/services/chat_service.py`

Add parsing for new fields in `_row_to_session()`:

```python
def _row_to_session(self, data: dict) -> ChatSession:
    # ... existing code ...

    # Handle current_intent - may be string if double-encoded
    current_intent = data.get("current_intent")
    if isinstance(current_intent, str):
        current_intent = json.loads(current_intent)

    # Handle terraform_result
    terraform_result = data.get("terraform_result")
    if isinstance(terraform_result, str):
        terraform_result = json.loads(terraform_result)

    # Handle terraform_files
    terraform_files = data.get("terraform_files")
    if isinstance(terraform_files, str):
        terraform_files = json.loads(terraform_files)

    return ChatSession(
        # ... existing fields ...
        current_intent=current_intent,
        terraform_result=terraform_result,
        terraform_files=terraform_files,
        # ... rest ...
    )
```

#### 2. Update _SESSION_COLUMNS

**File**: `backend/src/services/chat_service.py`

Add new columns to the SELECT:

```python
_SESSION_COLUMNS = """
    id, user_id, repository_id, title, created_at, updated_at,
    selected_repository_ids, active_deployment_id, agent_mode,
    current_intent, target_repository, plan_approved, plan_approved_at,
    terraform_result, terraform_files
"""
```

### Success Criteria

#### Automated:
- [ ] Unit tests pass: `pytest tests/unit/test_chat_service.py -v`

---

## Phase 5: Add User Refinement Support

### Overview
When user sends follow-up messages to refine the deployment, regenerate with Context Lake + TerraformAgent using their feedback.

### Changes Required

#### 1. Detect refinement vs new request

**File**: `backend/src/api/chat.py`

In `_handle_deployment_request()`, check if session already has terraform_result:

```python
# If session already has a result, this is a refinement
if session.terraform_result:
    # Include previous result in context for refinement
    user_requirements = f"""
Previous configuration:
{json.dumps(session.terraform_result, indent=2)}

User refinement request:
{user_message_content}
"""
else:
    user_requirements = user_message_content

deps = TerraformAgentDeps(
    context=context,
    model_choice="sonnet",
    scaling_tier="starter",
    user_requirements=user_requirements,
    mode="PLAN",
)
```

### Success Criteria

#### Manual:
- [ ] Send "deploy to digitalocean"
- [ ] Send "use a larger droplet" as follow-up
- [ ] New terraform_result reflects the change
- [ ] Previous context (region, etc.) preserved

---

---

## Phase 6: Add Neo-Style Rich Chat Components

### Overview
Implement Pulumi Neo-style UX where proposed file changes, resource previews, and PR cards are **persisted as rich components in chat messages** rather than ephemeral WebSocket events.

### Changes Required

#### 1. Add ChatComponent models

**File**: `backend/src/models/chat_components.py` (NEW FILE)

```python
"""Rich chat components for Neo-style UX.

These components are stored in chat messages and rendered as interactive cards.
"""

from enum import Enum
from pydantic import BaseModel, Field


class ComponentType(str, Enum):
    """Types of rich components in chat messages."""
    PLAN_SUMMARY = "plan_summary"
    FILE_CHANGES = "file_changes"
    RESOURCE_PREVIEW = "resource_preview"
    APPROVAL_GATE = "approval_gate"
    PR_CREATED = "pr_created"
    THOUGHT_TRAIL = "thought_trail"


class PlanSummaryComponent(BaseModel):
    """Plan summary with steps, assumptions, and risks."""
    type: ComponentType = ComponentType.PLAN_SUMMARY
    title: str = "Deployment Plan"
    description: str
    steps: list[str]
    assumptions: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    estimated_cost: float | None = None


class FileChange(BaseModel):
    """Single file change."""
    path: str
    additions: int = 0
    deletions: int = 0
    content: str | None = None  # Optional: full content for expansion


class FileChangesComponent(BaseModel):
    """Proposed file changes card."""
    type: ComponentType = ComponentType.FILE_CHANGES
    title: str = "Proposed file changes"
    files: list[FileChange]
    total_additions: int = 0
    total_deletions: int = 0


class ResourceToCreate(BaseModel):
    """Terraform resource to create."""
    resource_type: str  # e.g., "digitalocean_droplet"
    name: str  # e.g., "app"
    plan: str = "create"  # create, update, delete


class ResourcePreviewComponent(BaseModel):
    """Resource preview card (terraform plan output)."""
    type: ComponentType = ComponentType.RESOURCE_PREVIEW
    title: str = "Resources to create"
    resources: list[ResourceToCreate]
    outputs: dict[str, str] = Field(default_factory=dict)


class ApprovalGateComponent(BaseModel):
    """Interactive approval gate."""
    type: ComponentType = ComponentType.APPROVAL_GATE
    gate_id: str  # Unique ID for this gate
    gate_type: str  # "plan", "preview", "pr"
    prompt: str  # "May I create a Pull Request?"
    approved: bool | None = None  # None = pending, True = approved, False = rejected


class PRCreatedComponent(BaseModel):
    """GitHub PR created card."""
    type: ComponentType = ComponentType.PR_CREATED
    pr_number: int
    pr_url: str
    pr_title: str
    pr_description: str
    repository: str
    created_at: str


class ToolCall(BaseModel):
    """Single tool call in thought trail."""
    tool: str
    status: str  # "running", "completed", "failed"
    summary: str


class ThoughtTrailComponent(BaseModel):
    """Expandable thought trail showing tool calls."""
    type: ComponentType = ComponentType.THOUGHT_TRAIL
    title: str = "Thought trail"
    tool_calls: list[ToolCall]
    thoughts: list[str] = Field(default_factory=list)
```

#### 2. Update ChatMessage model to support components

**File**: `backend/src/models/chat.py`

Add components field to ChatMessage:

```python
class ChatMessage(ChatMessageBase):
    """Full chat message model with all fields."""

    id: UUID = Field(..., description="Unique message identifier")
    session_id: UUID = Field(..., description="Parent session ID")
    content: str = Field(..., description="Text content of the message")

    # NEW: Rich components (Neo-style)
    components: list[dict] | None = Field(
        default=None,
        description="Rich components (plan summary, file changes, PR card, etc.)"
    )

    context: list[FileContext] | None = Field(default=None)
    tool_executions: list[ToolExecution] | None = Field(default=None)
    created_at: datetime = Field(...)
```

#### 3. Database migration for components

**File**: `backend/alembic/versions/20260205_000005_add_components_to_chat_messages.py`

```python
def upgrade() -> None:
    op.add_column(
        "chat_messages",
        sa.Column("components", postgresql.JSONB, nullable=True),
    )

def downgrade() -> None:
    op.drop_column("chat_messages", "components")
```

#### 4. Update chat_service to save components

**File**: `backend/src/services/chat_service.py`

Update `add_message()` to accept and store components:

```python
async def add_message(
    self,
    session_id: UUID,
    role: MessageRole,
    content: str,
    context: list[FileContext] | None = None,
    tool_executions: list[dict] | None = None,
    components: list[dict] | None = None,  # NEW
) -> ChatMessage:
    """Add a message to a chat session with optional rich components."""
    # ... existing code ...

    row = await conn.fetchrow(
        f"""
        INSERT INTO chat_messages (session_id, role, content, context, tool_executions, components)
        VALUES ($1, $2, $3, $4::jsonb, $5::jsonb, $6::jsonb)
        RETURNING {_MESSAGE_COLUMNS}
        """,
        session_id,
        role.value,
        content,
        context_data,
        tool_executions_data,
        components,  # NEW
    )
```

#### 5. Update _handle_deployment_request to create rich components

**File**: `backend/src/api/chat.py`

After generating Terraform, create Neo-style components:

```python
# Create Plan Summary component
plan_summary = {
    "type": "plan_summary",
    "title": "Deployment Plan",
    "description": f"Deploy {analysis.project_type} app to DigitalOcean",
    "steps": [
        f"Create {len(tf.resources_created)} infrastructure resources",
        "Generate Terraform configuration files",
        "Create Pull Request for review",
    ],
    "assumptions": tf.warnings,  # Reuse warnings as assumptions
    "risks": [],
    "estimated_cost": tf.total_monthly_cost,
}

# Create File Changes component
file_changes = {
    "type": "file_changes",
    "title": f"Proposed file changes ({len(terraform_files)})",
    "files": [
        {"path": "main.tf", "additions": len(tf.main_tf.splitlines()), "deletions": 0},
        {"path": "variables.tf", "additions": len(tf.variables_tf.splitlines()), "deletions": 0},
        {"path": "outputs.tf", "additions": len(tf.outputs_tf.splitlines()), "deletions": 0},
        {"path": "provider.tf", "additions": len(tf.provider_tf.splitlines()), "deletions": 0},
    ],
    "total_additions": sum(len(f.splitlines()) for f in terraform_files.values()),
    "total_deletions": 0,
}

# Create Resource Preview component
resource_preview = {
    "type": "resource_preview",
    "title": f"Resources: + {len(tf.resources_created)} to create",
    "resources": [
        {"resource_type": r.split(".")[0], "name": r.split(".")[-1], "plan": "create"}
        for r in tf.resources_created
    ],
    "outputs": {},  # Will be populated after terraform plan
}

# Create Approval Gate component
approval_gate = {
    "type": "approval_gate",
    "gate_id": str(uuid4()),
    "gate_type": "pr",
    "prompt": "May I create a Pull Request with these changes?",
    "approved": None,  # Pending
}

# Save message with all components
await chat_service.add_message(
    session_id=session_id,
    role=MessageRole.ASSISTANT,
    content=tf.reasoning,
    components=[plan_summary, file_changes, resource_preview, approval_gate],
)
```

#### 6. Frontend: Add component renderers

**File**: `frontend/src/components/chat/ChatComponents.tsx` (NEW FILE)

```tsx
import { PlanSummaryCard } from './PlanSummaryCard';
import { FileChangesCard } from './FileChangesCard';
import { ResourcePreviewCard } from './ResourcePreviewCard';
import { ApprovalGateCard } from './ApprovalGateCard';
import { PRCreatedCard } from './PRCreatedCard';

interface ChatComponentProps {
  component: ChatComponent;
  onApprove?: (gateId: string) => void;
}

export function ChatComponentRenderer({ component, onApprove }: ChatComponentProps) {
  switch (component.type) {
    case 'plan_summary':
      return <PlanSummaryCard {...component} />;
    case 'file_changes':
      return <FileChangesCard {...component} />;
    case 'resource_preview':
      return <ResourcePreviewCard {...component} />;
    case 'approval_gate':
      return <ApprovalGateCard {...component} onApprove={onApprove} />;
    case 'pr_created':
      return <PRCreatedCard {...component} />;
    default:
      return null;
  }
}
```

**File**: `frontend/src/components/chat/FileChangesCard.tsx` (NEW FILE)

```tsx
interface FileChangesCardProps {
  title: string;
  files: Array<{ path: string; additions: number; deletions: number }>;
  total_additions: number;
  total_deletions: number;
}

export function FileChangesCard({ title, files, total_additions, total_deletions }: FileChangesCardProps) {
  const [expanded, setExpanded] = useState(false);

  return (
    <Card className="border-green-200 bg-green-50">
      <CardHeader
        className="cursor-pointer"
        onClick={() => setExpanded(!expanded)}
      >
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <CheckCircle className="h-5 w-5 text-green-600" />
            <CardTitle className="text-sm">{title}</CardTitle>
          </div>
          <div className="flex items-center gap-2 text-sm">
            <span className="text-green-600">+{total_additions}</span>
            {total_deletions > 0 && (
              <span className="text-red-600">-{total_deletions}</span>
            )}
            <ChevronDown className={cn("h-4 w-4", expanded && "rotate-180")} />
          </div>
        </div>
      </CardHeader>

      {expanded && (
        <CardContent>
          <div className="space-y-1">
            {files.map((file) => (
              <div key={file.path} className="flex justify-between text-sm font-mono">
                <span className="text-gray-700">{file.path}</span>
                <span className="text-green-600">+{file.additions}</span>
              </div>
            ))}
          </div>
        </CardContent>
      )}
    </Card>
  );
}
```

### Success Criteria

#### Automated:
- [ ] Component models validate: `python -c "from src.models.chat_components import *"`
- [ ] Migration applies: `alembic upgrade head`
- [ ] TypeScript compiles: `npm run typecheck`

#### Manual:
- [ ] Chat shows Plan Summary card with assumptions
- [ ] Chat shows File Changes card (expandable)
- [ ] Chat shows Resource Preview card
- [ ] Approval gate is interactive
- [ ] Components persist across page refresh (stored in DB)

---

## Phase 7: PR Created Card on Approval

### Overview
When user approves via the approval gate, create the PR and add a PR Created card to the chat.

### Changes Required

#### 1. Update approve endpoint to create PR card message

**File**: `backend/src/api/chat.py`

```python
@router.post("/sessions/{session_id}/approve")
async def approve_proposal(...):
    # ... existing approval logic ...

    # Queue deployment task
    task = deploy_from_chat_task.delay(...)

    # Wait for PR creation (or poll)
    # Once PR is created, add PR card message

    pr_created_component = {
        "type": "pr_created",
        "pr_number": pr_result["pr_number"],
        "pr_url": pr_result["pr_url"],
        "pr_title": f"Add {analysis.project_type} deployment infrastructure",
        "pr_description": f"This PR adds Terraform infrastructure to deploy the app to DigitalOcean.",
        "repository": repo_full_name,
        "created_at": datetime.utcnow().isoformat(),
    }

    # Add assistant message with PR card
    await chat_service.add_message(
        session_id=session_id,
        role=MessageRole.ASSISTANT,
        content=f"I've created PR #{pr_result['pr_number']} with all the infrastructure to deploy your app.",
        components=[pr_created_component],
    )

    # Also add summary of what was created
    summary_text = f"""
**What was created:**
- Terraform configuration for DigitalOcean
- {len(terraform_files)} infrastructure files

**To deploy after merging:**
1. Merge the PR on GitHub
2. Return here and click "Run terraform apply"
"""

    await chat_service.add_message(
        session_id=session_id,
        role=MessageRole.ASSISTANT,
        content=summary_text,
    )
```

#### 2. Frontend: PRCreatedCard component

**File**: `frontend/src/components/chat/PRCreatedCard.tsx` (NEW FILE)

```tsx
interface PRCreatedCardProps {
  pr_number: number;
  pr_url: string;
  pr_title: string;
  pr_description: string;
  repository: string;
  created_at: string;
}

export function PRCreatedCard({
  pr_number,
  pr_url,
  pr_title,
  pr_description,
  repository,
  created_at,
}: PRCreatedCardProps) {
  return (
    <Card className="border-purple-200 bg-purple-50">
      <CardHeader>
        <div className="flex items-center gap-2">
          <GitPullRequest className="h-5 w-5 text-purple-600" />
          <CardTitle className="text-sm">Pull Request Created</CardTitle>
        </div>
      </CardHeader>
      <CardContent>
        <a
          href={pr_url}
          target="_blank"
          rel="noopener noreferrer"
          className="block p-3 bg-white rounded border hover:border-purple-300 transition-colors"
        >
          <div className="flex items-start gap-3">
            <GitPullRequest className="h-5 w-5 text-green-600 mt-0.5" />
            <div className="flex-1">
              <p className="font-medium text-gray-900">
                #{pr_number} {pr_title}
              </p>
              <p className="text-sm text-gray-600 mt-1">{pr_description}</p>
              <div className="flex items-center gap-2 mt-2 text-xs text-gray-500">
                <GitBranch className="h-3 w-3" />
                <span>{repository}</span>
                <span>·</span>
                <span>{new Date(created_at).toLocaleDateString()}</span>
              </div>
            </div>
            <ExternalLink className="h-4 w-4 text-gray-400" />
          </div>
        </a>
      </CardContent>
    </Card>
  );
}
```

### Success Criteria

#### Manual:
- [ ] Approve deployment → PR card appears in chat
- [ ] PR card shows correct PR number, title, description
- [ ] Clicking PR card opens GitHub PR in new tab
- [ ] Summary message shows what was created
- [ ] All cards persist after page refresh

---

## Testing Strategy

### Unit Tests

**New tests to add:**

```python
# tests/unit/test_chat_service.py
async def test_set_terraform_result():
    """Test storing TerraformGenerationResult in session."""
    result = {"resources": ["droplet"], "estimated_cost": 6.0}
    files = {"main_tf": "resource ...", "variables_tf": "..."}

    session = await chat_service.set_terraform_result(
        session_id=session_id,
        result=result,
        terraform_files=files,
        target_repository="owner/repo",
        user_id=user_id,
    )

    assert session.terraform_result == result
    assert session.terraform_files == files

async def test_row_to_session_parses_terraform_fields():
    """Test that terraform_result and terraform_files are parsed from JSONB."""
    # ...
```

### Integration Tests

```python
# tests/integration/test_chat_context_lake.py
async def test_chat_uses_context_lake_not_intent_agent():
    """Verify chat flow calls TerraformAgent, not IntentAgent."""
    # Send message
    # Assert terraform_result populated
    # Assert IntentAgent not called (mock/spy)

async def test_approval_uses_stored_terraform_files():
    """Verify approval doesn't regenerate Terraform."""
    # Generate via chat
    # Store terraform_files
    # Approve
    # Assert PR contains exact same files (no regeneration)
```

### Manual Testing Steps

1. Start dev: `./start-dev.sh`
2. Create chat session
3. Send: "Deploy this to DigitalOcean in India region"
4. Verify WebSocket shows "Building context lake..." then "Generating Terraform..."
5. Verify session has `terraform_result` and `terraform_files`
6. Verify preview shows resources, cost, warnings
7. Send refinement: "Use a larger droplet"
8. Verify new result incorporates change
9. Approve deployment
10. Verify PR contains Terraform files from session
11. Check logs: no `cognitive_service.generate_intent()` calls

---

## Migration Notes

### Backward Compatibility

- `current_intent` field kept but deprecated
- Old sessions without `terraform_files` will fail on approval (expected - they need to regenerate)
- `cognitive_service.generate_intent()` kept for other callers (wizard flow)

### Rollback Plan

1. Revert this PR
2. Migration is additive - no data loss
3. Old sessions continue to work

---

## Complete User Flow (Neo-aligned)

```
1. USER: "deploy this to digitalocean in india"
   └── [User message card]

2. ASSISTANT: Building context...
   └── [Thought Trail: "Building Context Lake...", "Querying provider schema...", "Analyzing repository..."]

3. ASSISTANT: Here's my deployment plan
   └── [Plan Summary Card]
       ├── Steps: Create droplet, firewall, DNS
       ├── Assumptions: Using blr1 region, s-1vcpu-1gb size
       ├── Risks: Requires DO API token
       └── Estimated cost: $6/mo

   └── [File Changes Card] (expandable)
       ├── main.tf +45
       ├── variables.tf +12
       ├── outputs.tf +8
       └── provider.tf +6

   └── [Resource Preview Card]
       ├── digitalocean_droplet.app (create)
       ├── digitalocean_firewall.app (create)
       └── Resources: + 2 to create

   └── [Approval Gate Card]
       └── "May I create a Pull Request?" [Yes]

4. USER: clicks [Yes]

5. ASSISTANT: PR created!
   └── [PR Created Card]
       └── #1 Add DigitalOcean deployment infrastructure
           douglasswm/myapp · Feb 5, 2026

   └── [Summary Text]
       What was created:
       - Terraform configuration
       - 4 infrastructure files

       To deploy after merging:
       1. Merge PR on GitHub
       2. Return here to apply
```

All cards persist in chat history and survive page refresh.

---

## References

- Constitution v2.0: `.specify/memory/constitution.md`
- Existing Context Lake: `backend/src/services/context_lake/`
- TerraformAgent: `backend/src/services/agents/terraform_agent.py`
- Current chat flow: `backend/src/api/chat.py:467-652`
- Existing migration plan: `thoughts/shared/plans/2026-02-05-chat-flow-context-lake-migration.md`
- Pulumi Neo reference: `https://app.pulumi.com/douglasswm-org/neo/tasks/a3bb98a3-9b4d-4adb-a1b1-cc5201a6eee1`
