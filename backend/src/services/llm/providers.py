"""LLM provider factory for Pydantic AI agents (pydantic-ai >= 1.56.0).

Supports:
- anthropic: Direct Anthropic API
- bedrock: AWS Bedrock (Claude via BedrockProvider)
- vertexai: Google Vertex AI (Claude via AnthropicModel + AsyncAnthropicVertex)
- ollama: Local LLMs via LiteLLM bridge
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from pydantic_ai.models import Model

    from src.config.settings import Settings

logger = logging.getLogger(__name__)

# Type alias for provider names
ProviderType = Literal["anthropic", "bedrock", "vertexai", "ollama"]


class LLMProviderError(Exception):
    """Error from LLM provider configuration or initialization."""


def get_model(settings: Settings) -> Model:
    """Factory for LLM models based on provider setting.

    Args:
        settings: Application settings with provider configuration

    Returns:
        Configured Pydantic AI model instance

    Raises:
        LLMProviderError: If provider is not supported or misconfigured
    """
    provider = settings.llm_provider

    match provider:
        case "anthropic":
            return _get_anthropic_model(settings)
        case "bedrock":
            return _get_bedrock_model(settings)
        case "vertexai":
            return _get_vertexai_model(settings)
        case "ollama":
            return _get_ollama_model(settings)
        case _:
            raise LLMProviderError(f"Unsupported LLM provider: {provider}")


def get_model_name(settings: Settings) -> str:
    """Get human-readable model name for logging/display.

    Args:
        settings: Application settings

    Returns:
        Model name string like "anthropic/<model-id>"
    """
    provider = settings.llm_provider

    match provider:
        case "anthropic":
            return f"anthropic/{settings.anthropic_model}"
        case "bedrock":
            return f"bedrock/{settings.bedrock_model_id}"
        case "vertexai":
            return f"vertexai/{settings.vertexai_model}"
        case "ollama":
            return f"ollama/{settings.ollama_model}"
        case _:
            return f"unknown/{provider}"


def _get_anthropic_model(settings: Settings) -> Model:
    """Create Anthropic model via direct API.

    Requires: ANTHROPIC_API_KEY environment variable
    """
    try:
        from pydantic_ai.models.anthropic import AnthropicModel
        from pydantic_ai.providers.anthropic import AnthropicProvider
    except ImportError as e:
        raise LLMProviderError(
            "pydantic-ai-slim[anthropic] not installed. Install with: pip install pydantic-ai-slim[anthropic]"
        ) from e

    if not settings.anthropic_api_key:
        raise LLMProviderError("ANTHROPIC_API_KEY not set. Required for anthropic provider.")

    logger.info("Creating Anthropic model: %s", settings.anthropic_model)
    return AnthropicModel(
        settings.anthropic_model,
        provider=AnthropicProvider(api_key=settings.anthropic_api_key),
    )


def _get_bedrock_model(settings: Settings) -> Model:
    """Create AWS Bedrock model for Claude.

    Requires: AWS credentials (via env vars, IAM role, or credentials file)
    - AWS_ACCESS_KEY_ID
    - AWS_SECRET_ACCESS_KEY
    - AWS_DEFAULT_REGION (or bedrock_region setting)
    """
    try:
        from pydantic_ai.models.bedrock import BedrockConverseModel
        from pydantic_ai.providers.bedrock import BedrockProvider
    except ImportError as e:
        raise LLMProviderError("pydantic-ai bedrock support requires boto3. Install with: pip install boto3") from e

    logger.info(
        "Creating Bedrock model: %s (region=%s)",
        settings.bedrock_model_id,
        settings.bedrock_region,
    )

    return BedrockConverseModel(
        settings.bedrock_model_id,
        provider=BedrockProvider(region_name=settings.bedrock_region),
    )


def _get_vertexai_model(settings: Settings) -> Model:
    """Create Google Vertex AI model for Claude.

    Uses AnthropicModel with AsyncAnthropicVertex client for Claude-on-Vertex.

    Requires:
    - GOOGLE_APPLICATION_CREDENTIALS or gcloud auth
    - vertexai_project setting
    """
    try:
        from anthropic import AsyncAnthropicVertex
        from pydantic_ai.models.anthropic import AnthropicModel
        from pydantic_ai.providers.anthropic import AnthropicProvider
    except ImportError as e:
        raise LLMProviderError(
            "pydantic-ai anthropic + anthropic[vertex] not installed. "
            "Install with: pip install pydantic-ai-slim[anthropic] anthropic[vertex]"
        ) from e

    if not settings.vertexai_project:
        raise LLMProviderError("VERTEXAI_PROJECT not set. Required for vertexai provider.")

    logger.info(
        "Creating Vertex AI model: %s (project=%s, location=%s)",
        settings.vertexai_model,
        settings.vertexai_project,
        settings.vertexai_location,
    )

    vertex_client = AsyncAnthropicVertex(
        region=settings.vertexai_location,
        project_id=settings.vertexai_project,
    )

    return AnthropicModel(
        settings.vertexai_model,
        provider=AnthropicProvider(anthropic_client=vertex_client),
    )


def _get_ollama_model(settings: Settings) -> Model:
    """Create Ollama model via LiteLLM bridge.

    Requires:
    - ollama_host setting (defaults to http://localhost:11434)
    - pydantic-ai-litellm optional dependency
    """
    try:
        from pydantic_ai_litellm import LiteLLMModel
    except ImportError as e:
        raise LLMProviderError(
            "pydantic-ai-litellm not installed. Install with: pip install pydantic-ai-litellm"
        ) from e

    model_name = f"ollama/{settings.ollama_model}"
    logger.info(
        "Creating Ollama model: %s (host=%s)",
        model_name,
        settings.ollama_host,
    )

    return LiteLLMModel(
        model_name,
        api_base=settings.ollama_host,
    )
