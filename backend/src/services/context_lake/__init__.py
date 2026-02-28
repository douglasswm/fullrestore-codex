"""Context Lake - Grounded context for AI-assisted infrastructure generation.

The Context Lake aggregates all context needed for Terraform generation:
- Provider schemas from OpenTofu Registry
- Repository analysis (project type, dependencies, env vars)
- Deployment history (what worked before)
- Security policies (org compliance rules)

This replaces the DeploymentIntent + Synthesizer pattern with direct
Terraform generation grounded by real provider schemas.
"""

from .base import (
    ContextLake,
    ContextLakeResult,
    DeploymentHistoryEntry,
    DetectedEnvVar,
    SecurityPolicy,
)
from .deployment_history import DeploymentHistoryProvider
from .provider_schemas import (
    AttributeSchema,
    BlockSchema,
    ProviderSchema,
    ProviderSchemaFetcher,
    ResourceSchema,
)
from .repository_context import RepositoryContext, RepositoryContextProvider
from .schema_cache import SchemaCache
from .security_policies import SecurityPolicyProvider

__all__ = [
    "AttributeSchema",
    "BlockSchema",
    "ContextLake",
    "ContextLakeResult",
    "DeploymentHistoryEntry",
    "DeploymentHistoryProvider",
    "DetectedEnvVar",
    "ProviderSchema",
    "ProviderSchemaFetcher",
    "RepositoryContext",
    "RepositoryContextProvider",
    "ResourceSchema",
    "SchemaCache",
    "SecurityPolicy",
    "SecurityPolicyProvider",
]
