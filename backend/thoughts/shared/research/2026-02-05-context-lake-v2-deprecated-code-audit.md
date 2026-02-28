---
date: 2026-02-05T12:00:00-08:00
researcher: Claude
git_commit: 80ed3f83e66933aacfb2a0490a4daed824cc4d17
branch: develop
repository: fullrestore
topic: "Context Lake v2.0 Deprecated Code Audit"
tags: [research, codebase, context-lake, deprecated-code, migration]
status: complete
last_updated: 2026-02-05
last_updated_by: Claude
---

# Research: Context Lake v2.0 Deprecated Code Audit

**Date**: 2026-02-05T12:00:00-08:00
**Researcher**: Claude
**Git Commit**: 80ed3f83e66933aacfb2a0490a4daed824cc4d17
**Branch**: develop
**Repository**: fullrestore

## Research Question

Investigate deeply for deprecated code that violates the new Context Lake v2.0 architecture. According to MEMORY.md, the following patterns are DEPRECATED and should be removed:

1. `cognitive_service.generate_infrastructure_proposal_with_tools()` - DEPRECATED
2. `_extract_json_from_response()` - DEPRECATED (part of synthesizer flow)
3. `InfrastructureProposal` model - DEPRECATED (use `DeploymentIntent`)
4. `DOInfrastructureSynthesizer` - DEPRECATED
5. `deploy_infrastructure_task` - DEPRECATED

## Summary

| Deprecated Item | Status | Action Required |
|-----------------|--------|-----------------|
| `generate_infrastructure_proposal_with_tools()` | **REMOVED** | None |
| `InfrastructureProposal` model | **REMOVED** | None |
| `DOInfrastructureSynthesizer` | **REMOVED** | Clean mypy_cache |
| `deploy_infrastructure_task` | **REMOVED** | Clean celery_config.py |
| `_extract_json_from_response()` | **STILL EXISTS** | Remove from cognitive_service.py |
| Legacy intent generation methods | **STILL EXISTS** | Remove from cognitive_service.py |
| JSON enforcement prompts | **STILL EXISTS** | Update prompt templates |

## Detailed Findings

### 1. Successfully Removed Code

#### InfrastructureProposal Model
The `InfrastructureProposal` Pydantic model class has been **removed** from the codebase. No Python class definitions, imports, or type hints using this model exist in source code.

#### generate_infrastructure_proposal_with_tools()
This method has been **removed** from `cognitive_service.py`. Only historical references exist in planning documents.

#### DOInfrastructureSynthesizer and Synthesizers
All synthesizer code has been **removed** from the source tree. The `src/synthesizers/` directory no longer exists.

**Cleanup needed:**
- `.mypy_cache/3.12/src/synthesizers/` - Contains 38 stale cached JSON files

### 2. Stale Configuration References

#### celery_config.py (Lines 21, 57)
The `deploy_infrastructure_task` was removed but stale references remain:

```python
# Line 21 - STALE IMPORT
"src.workers.infrastructure_tasks",

# Line 57 - STALE ROUTING RULE
"src.workers.infrastructure_tasks.*": {"queue": "deployment"},
```

**File**: `backend/celery_config.py`
**Action**: Remove lines 21 and 57

### 3. Active Deprecated Code (Must Remove)

#### _extract_json_from_response() - cognitive_service.py:126-145

This function extracts JSON from markdown code blocks in Claude responses. It's part of the old "Determinism Over AI Guessing" architecture.

**Definition**: `backend/src/services/cognitive_service.py:126-145`
**Internal calls**: Lines 536, 976
**External call**: `backend/src/services/self_correction_service.py:218`

```python
def _extract_json_from_response(self, response: str) -> str:
    """Extract JSON string from Claude response."""
    if "```json" in response:
        json_start = response.find("```json") + 7
        json_end = response.find("```", json_start)
        return response[json_start:json_end].strip()
    # ...
```

#### Legacy Intent Generation Methods - cognitive_service.py

| Method | Lines | Description |
|--------|-------|-------------|
| `_generate_intent_legacy()` | 283-315 | Direct Claude API calls for intent |
| `_parse_intent_response()` | 517-600 | Parses JSON from Claude response |
| `_refine_deployment_legacy()` | 879-900 | Direct Claude API calls for refinement |
| `_parse_refinement_response()` | 963-993 | Parses JSON from refinement response |

These methods are called as fallbacks when the agent factory is unavailable (lines 227-235, 819-829).

#### self_correction_service.py:218

Uses `cognitive_service._extract_json_from_response()`:
```python
json_str = cognitive_service._extract_json_from_response(response)
intent_data = json.loads(json_str)
```

**File**: `backend/src/services/self_correction_service.py:218-219`

### 4. JSON Enforcement Prompts

#### intent_generation.md (Lines 59-90)

Enforces JSON output from Claude:
```markdown
Generate a JSON deployment configuration...
Respond with ONLY the JSON configuration
```

**File**: `backend/src/services/prompts/intent_generation.md`

#### infrastructure_planning.md (Line 76)

```markdown
Return ONLY valid JSON matching this schema. No markdown code blocks, no explanation text.
```

**File**: `backend/src/services/prompts/infrastructure_planning.md`

### 5. Proposal Terminology (Low Priority)

Many files still reference "proposal" terminology in function names, comments, and docstrings. These are cosmetic and don't affect functionality:

**API Layer:**
- `chat.py`: `approve_proposal()`, `reject_proposal()` endpoint names
- `deployments.py`: `calculate_proposal_total_cost_live` import

**WebSocket Manager:**
- `chat_websocket.py`: `publish_proposal_update()`, `publish_proposal()`, etc.

**Pricing Module:**
- `do_pricing.py`: `calculate_proposal_total_cost()`, `calculate_proposal_total_cost_live()`

### 6. BAML Integration Note

The BAML cognitive service (`baml_cognitive_service.py`) still converts BAML output to `DeploymentIntent`. This is a **separate** code path from the legacy JSON extraction but still follows the two-stage pattern (intent → terraform).

For Context Lake v2.0, the TerraformAgent should generate Terraform directly without going through DeploymentIntent.

## Code References

### Files to Modify

| File | Lines | Action |
|------|-------|--------|
| `backend/celery_config.py` | 21, 57 | Remove stale infrastructure_tasks references |
| `backend/src/services/cognitive_service.py` | 126-145, 283-315, 517-600, 879-900, 963-993 | Remove deprecated methods |
| `backend/src/services/self_correction_service.py` | 218 | Remove _extract_json_from_response usage |
| `backend/src/services/prompts/intent_generation.md` | 59-90 | Update to not enforce JSON |
| `backend/src/services/prompts/infrastructure_planning.md` | 76 | Update to not enforce JSON |

### Files for Cleanup (Cache/Artifacts)

| Path | Action |
|------|--------|
| `backend/.mypy_cache/3.12/src/synthesizers/` | Delete entire directory |
| `backend/.reports/dead-code-analysis.md` | Regenerate after cleanup |

## Architecture Insights

### Current Architecture (Context Lake v2.0)
```
User Request → Context Lake (grounding) → TerraformAgent → Terraform HCL → GitOps PR
```

### Deprecated Architecture (Two-Stage)
```
User Request → Claude (JSON) → _extract_json_from_response → DeploymentIntent → Synthesizer → Terraform
```

### Key Differences
1. **Grounding**: Context Lake provides provider schemas, repo analysis, history
2. **Direct Generation**: AI generates Terraform HCL directly, not JSON intermediate
3. **No Synthesizers**: Synthesizer layer completely removed
4. **GitOps Workflow**: All changes via PR approval, not direct apply

## Historical Context (from thoughts/)

- `thoughts/shared/plans/2026-02-05-chat-flow-context-lake-migration.md` - Main migration plan
- `thoughts/shared/plans/2026-02-05-context-lake-deprecated-code-removal.md` - Code removal plan
- `thoughts/shared/research/2026-02-05-context-lake-deprecated-code-audit.md` - Previous audit
- `thoughts/shared/research/2026-02-05-deployment-flow-comparison.md` - Flow comparison

## Open Questions

1. **Self-Correction Service**: Should this be migrated to use TerraformAgent or removed entirely?
2. **BAML Integration**: Does BAML flow need migration to Context Lake v2.0?
3. **MCP Server**: The `src/mcp/` directory has proposal references - does this need update?
4. **Pricing Functions**: Should `calculate_proposal_total_cost` be renamed to `calculate_deployment_cost`?

## Recommended Cleanup Order

1. **Immediate** (Breaks/Errors):
   - Remove `celery_config.py` stale references (lines 21, 57)

2. **High Priority** (Active Legacy Code):
   - Remove `_extract_json_from_response()` and all its usages
   - Remove legacy intent generation methods from cognitive_service.py
   - Update self_correction_service.py to not use JSON extraction

3. **Medium Priority** (Prompts):
   - Update prompt templates to not enforce JSON output

4. **Low Priority** (Cleanup/Cosmetic):
   - Delete .mypy_cache/3.12/src/synthesizers/
   - Rename "proposal" terminology to "deployment" (optional)
   - Update documentation files
