"""
Cognitive service for LLM-based chat functionality.

This service provides:
- Chat title generation via Claude API
- User message sanitization for prompt injection defense
- Rate limiting and circuit breaker for API calls

Note: Intent generation, refinement, and cost estimation have been removed.
The orchestrator agent (via Context Lake architecture) is now the sole entry
point for deployment workflows. See:
- backend/src/services/agents/orchestrator_agent.py
- backend/src/services/agents/plan_agent.py
- backend/src/services/agents/terraform_agent.py
"""

import asyncio
import logging
import re
import time
import unicodedata
from typing import ClassVar

import httpx

from src.config.settings import get_settings
from src.exceptions import RateLimitError
from src.services.circuit_breaker import CircuitBreakerError, ai_circuit_breaker

logger = logging.getLogger(__name__)


class CognitiveServiceError(Exception):
    """Error from cognitive service."""


class CognitiveService:
    """Service for LLM-based chat functionality.

    Provides chat title generation and message sanitization.
    Deployment workflows are handled by the orchestrator agent.
    """

    # Rate limiting configuration
    MAX_RETRIES: ClassVar[int] = 3
    RETRY_DELAYS: ClassVar[list[float]] = [1.0, 5.0, 30.0]  # Exponential backoff delays in seconds
    MIN_REQUEST_INTERVAL: ClassVar[float] = 0.1  # Minimum 100ms between requests

    # Patterns that indicate potential prompt injection attempts
    INJECTION_PATTERNS: ClassVar[list[tuple[str, str]]] = [
        # Instruction override attempts
        (r"(?i)ignore\s+(all\s+)?(previous|prior|above)\s+(instructions?|prompts?|rules?)", "[filtered]"),
        (r"(?i)disregard\s+(all\s+)?(previous|prior|above)", "[filtered]"),
        (r"(?i)forget\s+(everything|all|what)\s+(you|i)\s+(said|told|know)", "[filtered]"),
        (r"(?i)new\s+instructions?:?\s*", "[filtered]"),
        (r"(?i)system\s*:?\s*prompt", "[filtered]"),
        (r"(?i)you\s+are\s+now\s+", "[filtered]"),
        (r"(?i)act\s+as\s+if\s+", "[filtered]"),
        (r"(?i)pretend\s+(you\s+are|to\s+be)", "[filtered]"),
        # Role manipulation
        (r"(?i)\[system\]", "[filtered]"),
        (r"(?i)\[assistant\]", "[filtered]"),
        (r"(?i)\[user\]", "[filtered]"),
        (r"(?i)<<SYS>>", "[filtered]"),
        (r"(?i)<\|system\|>", "[filtered]"),
        # Delimiter injection
        (r"```\s*system", "[filtered]"),
        (r"---\s*system", "[filtered]"),
    ]

    def __init__(self) -> None:
        settings = get_settings()
        self.api_key = settings.anthropic_api_key
        self.api_url = "https://api.anthropic.com/v1/messages"
        self.model = settings.anthropic_model

        # Request tracking for throttling
        self._last_request_time: float = 0.0
        self._request_count: int = 0

    async def _throttle(self) -> None:
        """Ensure minimum interval between requests to prevent burst traffic."""
        elapsed = time.time() - self._last_request_time
        if elapsed < self.MIN_REQUEST_INTERVAL:
            await asyncio.sleep(self.MIN_REQUEST_INTERVAL - elapsed)
        self._last_request_time = time.time()
        self._request_count += 1

    async def _call_claude_with_retry(self, prompt: str) -> str:
        """Call Claude API with rate limiting, circuit breaker, and retry logic.

        This method wraps _call_claude with:
        1. Circuit breaker to prevent cascading failures
        2. Rate limit (429) retry with exponential backoff
        3. Request throttling to prevent burst traffic

        Args:
            prompt: The prompt to send

        Returns:
            Response text from Claude

        Raises:
            RateLimitError: If rate limit exceeded after all retries
            CircuitBreakerError: If circuit breaker is open
            CognitiveServiceError: For other failures
        """
        await self._throttle()

        for attempt in range(self.MAX_RETRIES):
            try:
                # Use circuit breaker to protect against cascading failures
                return await ai_circuit_breaker.call(self._call_claude, prompt)

            except CircuitBreakerError:
                # Circuit is open, don't retry
                logger.error("Circuit breaker open for Claude API")
                raise

            except httpx.HTTPStatusError as e:
                if e.response.status_code == 429:
                    # Rate limited - get retry-after header or use default backoff
                    retry_after = int(e.response.headers.get("retry-after", self.RETRY_DELAYS[attempt]))
                    logger.warning(
                        f"Claude API rate limited, attempt {attempt + 1}/{self.MAX_RETRIES}, retrying in {retry_after}s"
                    )

                    if attempt < self.MAX_RETRIES - 1:
                        await asyncio.sleep(retry_after)
                        continue

                    # Max retries exceeded
                    raise RateLimitError(retry_after=retry_after) from e

                # Other HTTP errors - let circuit breaker track them
                raise

            except httpx.TimeoutException as e:
                logger.warning(f"Claude API timeout, attempt {attempt + 1}/{self.MAX_RETRIES}")
                if attempt < self.MAX_RETRIES - 1:
                    await asyncio.sleep(self.RETRY_DELAYS[attempt])
                    continue
                raise CognitiveServiceError(f"Claude API timeout after {self.MAX_RETRIES} retries") from e

        # Should not reach here, but just in case
        raise CognitiveServiceError("Max retries exceeded")

    async def _call_claude(self, prompt: str) -> str:
        """Call Claude API.

        Note: Use _call_claude_with_retry() for production calls.
        This method is the low-level API call without retry logic.

        Args:
            prompt: The prompt to send

        Returns:
            Response text from Claude
        """
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(
                self.api_url,
                headers={
                    "x-api-key": self.api_key,
                    "anthropic-version": "2023-06-01",
                    "content-type": "application/json",
                },
                json={
                    "model": self.model,
                    "max_tokens": 2048,
                    "messages": [
                        {
                            "role": "user",
                            "content": prompt,
                        }
                    ],
                },
            )

            response.raise_for_status()
            data = response.json()

            # Extract text from response
            content = data.get("content", [])
            if content:
                return content[0].get("text", "")

            raise CognitiveServiceError("Empty response from Claude")

    async def generate_chat_title(
        self,
        user_message: str,
        assistant_response: str,
    ) -> str:
        """Generate a short title for a chat session.

        Args:
            user_message: First user message
            assistant_response: First assistant response

        Returns:
            Short title (3-5 words)
        """
        prompt = f"""Generate a very short title (3-5 words) for a chat conversation that started with:

User: {user_message[:500]}
Assistant: {assistant_response[:500]}

Respond with ONLY the title, no quotes or explanation. The title should capture the main topic discussed."""

        try:
            response = await self._call_claude_with_retry(prompt)
            # Clean up the response - remove quotes and extra whitespace
            title = response.strip().strip("\"'")
            # Limit length
            if len(title) > 50:
                title = title[:47] + "..."
            return title
        except Exception:
            return "New Chat"

    def _sanitize_user_message(self, message: str) -> str:
        """Sanitize user input to prevent prompt injection.

        Implements defense-in-depth against prompt injection:
        1. Remove code blocks that could contain hidden instructions
        2. Remove HTML/XML-like tags
        3. Filter known injection patterns
        4. Normalize Unicode to prevent obfuscation
        5. Limit length to prevent context overflow

        Args:
            message: Raw user message

        Returns:
            Sanitized message safe for inclusion in prompts
        """
        # Normalize Unicode to prevent homoglyph and invisible character attacks
        sanitized = unicodedata.normalize("NFKC", message)

        # Remove invisible/control characters except newlines and spaces
        sanitized = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]", "", sanitized)

        # Remove code blocks that could contain hidden instructions
        sanitized = re.sub(r"```.*?```", "[code block removed]", sanitized, flags=re.DOTALL)

        # Remove HTML/XML-like tags
        sanitized = re.sub(r"<[^>]+>", "", sanitized)

        # Filter known injection patterns
        for pattern, replacement in self.INJECTION_PATTERNS:
            sanitized = re.sub(pattern, replacement, sanitized)

        # Remove excessive repeated characters (potential DoS/confusion)
        sanitized = re.sub(r"(.)\1{20,}", r"\1\1\1", sanitized)

        # Normalize whitespace
        sanitized = re.sub(r"\s+", " ", sanitized).strip()

        # Length limit to prevent context overflow attacks
        return sanitized[:2000]


# Singleton instance
cognitive_service = CognitiveService()
