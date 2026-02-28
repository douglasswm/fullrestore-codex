"""Model configurations per LLM provider.

Defines supported models and their capabilities for each provider.
"""

from dataclasses import dataclass
from enum import Enum
from typing import Literal


class ModelCapability(str, Enum):
    """Capabilities that models may support."""

    VISION = "vision"  # Can process images
    TOOL_USE = "tool_use"  # Can use function calling
    STREAMING = "streaming"  # Supports streaming responses
    EXTENDED_CONTEXT = "extended_context"  # 100k+ context window


@dataclass(frozen=True)
class ModelConfig:
    """Configuration for a specific model."""

    provider: Literal["anthropic", "bedrock", "vertexai", "ollama"]
    model_id: str
    display_name: str
    max_tokens: int
    context_window: int
    capabilities: frozenset[ModelCapability]
    cost_per_1m_input_tokens: float  # USD
    cost_per_1m_output_tokens: float  # USD


# Anthropic Direct API Models
ANTHROPIC_MODELS = {
    "claude-sonnet-4-5-20250929": ModelConfig(
        provider="anthropic",
        model_id="claude-sonnet-4-5-20250929",
        display_name="Claude 4.5 Sonnet",
        max_tokens=8192,
        context_window=200000,
        capabilities=frozenset(
            {
                ModelCapability.VISION,
                ModelCapability.TOOL_USE,
                ModelCapability.STREAMING,
                ModelCapability.EXTENDED_CONTEXT,
            }
        ),
        cost_per_1m_input_tokens=3.00,
        cost_per_1m_output_tokens=15.00,
    ),
    "claude-3-5-haiku-latest": ModelConfig(
        provider="anthropic",
        model_id="claude-3-5-haiku-latest",
        display_name="Claude 3.5 Haiku (Latest)",
        max_tokens=8192,
        context_window=200000,
        capabilities=frozenset(
            {
                ModelCapability.VISION,
                ModelCapability.TOOL_USE,
                ModelCapability.STREAMING,
                ModelCapability.EXTENDED_CONTEXT,
            }
        ),
        cost_per_1m_input_tokens=0.80,
        cost_per_1m_output_tokens=4.00,
    ),
}

# AWS Bedrock Models (Claude via AWS)
BEDROCK_MODELS = {
    "anthropic.claude-sonnet-4-5-20250929-v1:0": ModelConfig(
        provider="bedrock",
        model_id="anthropic.claude-sonnet-4-5-20250929-v1:0",
        display_name="Claude 4.5 Sonnet (Bedrock)",
        max_tokens=8192,
        context_window=200000,
        capabilities=frozenset(
            {
                ModelCapability.VISION,
                ModelCapability.TOOL_USE,
                ModelCapability.STREAMING,
                ModelCapability.EXTENDED_CONTEXT,
            }
        ),
        cost_per_1m_input_tokens=3.00,  # AWS pricing may vary
        cost_per_1m_output_tokens=15.00,
    ),
    "anthropic.claude-3-5-haiku-20241022-v1:0": ModelConfig(
        provider="bedrock",
        model_id="anthropic.claude-3-5-haiku-20241022-v1:0",
        display_name="Claude 3.5 Haiku (Bedrock)",
        max_tokens=8192,
        context_window=200000,
        capabilities=frozenset(
            {
                ModelCapability.VISION,
                ModelCapability.TOOL_USE,
                ModelCapability.STREAMING,
                ModelCapability.EXTENDED_CONTEXT,
            }
        ),
        cost_per_1m_input_tokens=0.80,
        cost_per_1m_output_tokens=4.00,
    ),
}

# Google Vertex AI Models (Claude via GCP)
VERTEXAI_MODELS = {
    "claude-sonnet-4-5-20250929@20250929": ModelConfig(
        provider="vertexai",
        model_id="claude-sonnet-4-5-20250929@20250929",
        display_name="Claude 4.5 Sonnet (Vertex AI)",
        max_tokens=8192,
        context_window=200000,
        capabilities=frozenset(
            {
                ModelCapability.VISION,
                ModelCapability.TOOL_USE,
                ModelCapability.STREAMING,
                ModelCapability.EXTENDED_CONTEXT,
            }
        ),
        cost_per_1m_input_tokens=3.00,  # GCP pricing may vary
        cost_per_1m_output_tokens=15.00,
    ),
}

# Ollama Models (Local via LiteLLM)
OLLAMA_MODELS = {
    "llama3.1": ModelConfig(
        provider="ollama",
        model_id="llama3.1",
        display_name="Llama 3.1 (Local)",
        max_tokens=4096,
        context_window=128000,
        capabilities=frozenset(
            {
                ModelCapability.TOOL_USE,
                ModelCapability.STREAMING,
                ModelCapability.EXTENDED_CONTEXT,
            }
        ),
        cost_per_1m_input_tokens=0.0,  # Local, no API cost
        cost_per_1m_output_tokens=0.0,
    ),
    "qwen2.5-coder": ModelConfig(
        provider="ollama",
        model_id="qwen2.5-coder",
        display_name="Qwen 2.5 Coder (Local)",
        max_tokens=4096,
        context_window=32000,
        capabilities=frozenset(
            {
                ModelCapability.TOOL_USE,
                ModelCapability.STREAMING,
            }
        ),
        cost_per_1m_input_tokens=0.0,
        cost_per_1m_output_tokens=0.0,
    ),
}

# All models by provider
ALL_MODELS = {
    "anthropic": ANTHROPIC_MODELS,
    "bedrock": BEDROCK_MODELS,
    "vertexai": VERTEXAI_MODELS,
    "ollama": OLLAMA_MODELS,
}


def get_model_config(
    provider: Literal["anthropic", "bedrock", "vertexai", "ollama"],
    model_id: str,
) -> ModelConfig | None:
    """Get configuration for a specific model.

    Args:
        provider: LLM provider name
        model_id: Model identifier

    Returns:
        ModelConfig if found, None otherwise
    """
    provider_models = ALL_MODELS.get(provider, {})
    return provider_models.get(model_id)


def list_models_for_provider(
    provider: Literal["anthropic", "bedrock", "vertexai", "ollama"],
) -> list[ModelConfig]:
    """List all available models for a provider.

    Args:
        provider: LLM provider name

    Returns:
        List of ModelConfig objects
    """
    return list(ALL_MODELS.get(provider, {}).values())


def get_cheapest_model(
    provider: Literal["anthropic", "bedrock", "vertexai", "ollama"],
    required_capabilities: set[ModelCapability] | None = None,
) -> ModelConfig | None:
    """Get the cheapest model for a provider with optional capability requirements.

    Args:
        provider: LLM provider name
        required_capabilities: Optional set of required capabilities

    Returns:
        Cheapest ModelConfig that meets requirements, or None
    """
    models = list_models_for_provider(provider)

    if required_capabilities:
        models = [m for m in models if required_capabilities.issubset(m.capabilities)]

    if not models:
        return None

    # Sort by total cost (input + output weighted)
    return min(
        models,
        key=lambda m: m.cost_per_1m_input_tokens + m.cost_per_1m_output_tokens,
    )
