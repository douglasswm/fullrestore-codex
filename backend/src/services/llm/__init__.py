"""LLM provider abstraction layer.

Provides vendor-agnostic model configuration for Pydantic AI agents.
Supports: Anthropic (direct), AWS Bedrock, Google Vertex AI, Ollama (via LiteLLM).
"""

from src.services.llm.providers import (
    LLMProviderError,
    get_model,
    get_model_name,
)

__all__ = ["LLMProviderError", "get_model", "get_model_name"]
