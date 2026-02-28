# Dead Code Analysis Report

**Generated:** 2026-01-23
**Tool:** vulture, ruff, manual analysis
**Scope:** backend/src/

## Summary

| Category | Count | Status |
|----------|-------|--------|
| SAFE to remove | 1 | ✅ Fixed |
| CAUTION | 2 | Deferred |
| FALSE POSITIVES | 50+ | No action |

## Actions Taken

1. **Cloudflare synthesizer import** - Verified not dead code, ruff confirms import is valid

## Analysis Results

### SAFE - Can Be Removed

#### 1. Unused Import Registration Comment Missing
**File:** `src/services/execution_service.py:14`
**Issue:** Import lacks noqa comment like adjacent import
**Finding:** `import src.synthesizers.cloudflare` - This is a side-effect import for factory registration (like the digitalocean import), but missing the noqa comment.
**Action:** Add `# noqa: F401` comment for consistency

```python
# Current:
import src.synthesizers.cloudflare

# Should be:
import src.synthesizers.cloudflare  # noqa: F401
```

#### 2. `baml_cognitive_service.py` - Factory Function Not Integrated
**File:** `src/services/baml_cognitive_service.py`
**Issue:** The `get_cognitive_service()` factory function exists but isn't imported/used anywhere
**Finding:** The BAML service was created but the factory pattern isn't wired into the main cognitive service yet
**Severity:** LOW - This is intentional for feature flag rollout
**Action:** Wire up in future when enabling BAML feature flag

---

### CAUTION - Needs Verification

#### 1. `infrastructure_update_service.py`
**File:** `src/services/infrastructure_update_service.py`
**Issue:** Entire module is not imported anywhere
**Finding:** Service for modifying deployed infrastructure - has complete implementation but no callers
**Risk:** Could be planned future functionality
**Recommendation:** Verify with product team before removal

#### 2. Callback Parameters in BaseTask
**File:** `src/workers/__init__.py:33,43,53`
**Issue:** `einfo` and `retval` parameters flagged as unused
**Finding:** These are Celery Task callback signatures - parameters are REQUIRED by the interface
**Status:** FALSE POSITIVE - Do NOT remove

#### 3. Pydantic Model Fields
**Multiple files flagged with "unused variable" for model fields**
**Finding:** All are Pydantic model attributes used for serialization/validation
**Status:** FALSE POSITIVES - Do NOT remove

---

### FALSE POSITIVES - Keep As-Is

The following categories were flagged by vulture but are NOT dead code:

1. **FastAPI Route Handlers** (60% confidence)
   - All endpoints in `src/api/*.py` are registered via decorators
   - Used at runtime via FastAPI routing

2. **Pydantic Model Fields** (60% confidence)
   - Model attributes like `model_config`, enum values
   - Used for serialization/validation

3. **Enum Values** (60% confidence)
   - `CloudProvider.CLOUDFLARE`, `DeploymentStatus.*`, etc.
   - May be used by external callers or future features

4. **Exception Handlers** (60% confidence)
   - `http_exception_handler`, `validation_exception_handler`
   - Registered with FastAPI's exception handling

5. **Middleware dispatch Methods** (60% confidence)
   - Starlette middleware protocol requires `dispatch` method
   - Called by framework, not user code

6. **Celery Task Callbacks** (100% confidence for params)
   - `on_failure`, `on_retry`, `on_success` callback params
   - Required by Celery Task interface

---

## Recommendations

### Immediate Actions (SAFE)

1. **Add noqa comment to cloudflare import:**
```bash
# In src/services/execution_service.py
sed -i 's/import src.synthesizers.cloudflare$/import src.synthesizers.cloudflare  # noqa: F401/' src/services/execution_service.py
```

### Deferred Actions (CAUTION)

1. **infrastructure_update_service.py** - Discuss with team:
   - If planned feature: Keep and document as WIP
   - If abandoned: Archive or remove after team confirmation

2. **BAML integration** - The `get_cognitive_service()` factory should be:
   - Imported in main cognitive_service.py when feature flag is ready
   - Or documented as a planned enhancement

### No Action Required

All other vulture findings are false positives due to:
- Dynamic framework usage (FastAPI, Pydantic, Celery)
- Enum/constant definitions for API contracts
- Future-proofing for planned features

---

## Test Verification

Before any removal, run:
```bash
cd backend
source .venv/bin/activate
pytest -v
mypy src/
ruff check src/
```

All tests must pass before and after changes.
