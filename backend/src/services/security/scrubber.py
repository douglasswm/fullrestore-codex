"""Secret scrubber for sanitizing text before LLM/logging."""

import re
from typing import Any, ClassVar


class SecretScrubber:
    """Sanitizes text to prevent secret leakage in logs/traces."""

    # Maximum input length to prevent ReDoS attacks
    MAX_SCRUB_LENGTH: ClassVar[int] = 100_000  # 100KB

    # Maximum recursion depth to prevent stack overflow on deeply nested structures
    MAX_RECURSION_DEPTH: ClassVar[int] = 10

    PATTERNS: ClassVar[list[tuple[str, str]]] = [
        # API Keys
        (r"sk-[a-zA-Z0-9]{20,}", "sk-[REDACTED]"),  # OpenAI/Anthropic
        (r"ghp_[a-zA-Z0-9]{36,}", "ghp_[REDACTED]"),  # GitHub PAT
        (r"gho_[a-zA-Z0-9]{36,}", "gho_[REDACTED]"),  # GitHub OAuth
        (r"ghu_[a-zA-Z0-9]{36,}", "ghu_[REDACTED]"),  # GitHub User
        (r"ghs_[a-zA-Z0-9]{36,}", "ghs_[REDACTED]"),  # GitHub Server
        (r"dop_v1_[a-zA-Z0-9]{64}", "dop_v1_[REDACTED]"),  # DigitalOcean
        (r"doo_v1_[a-zA-Z0-9]{64}", "doo_v1_[REDACTED]"),  # DigitalOcean OAuth
        # Slack tokens
        (r"xox[bpars]-[a-zA-Z0-9-]+", "xox[REDACTED]"),
        # Stripe keys
        (r"sk_live_[a-zA-Z0-9]+", "sk_live_[REDACTED]"),
        (r"rk_live_[a-zA-Z0-9]+", "rk_live_[REDACTED]"),
        (r"pk_live_[a-zA-Z0-9]+", "pk_live_[REDACTED]"),
        # Generic secrets
        (r"(?i)(api[_-]?key|apikey)\s*[:=]\s*['\"]?([a-zA-Z0-9_\-]{16,})['\"]?", r"\1=[REDACTED]"),
        (r"(?i)(password|passwd|pwd)\s*[:=]\s*['\"]?([^\s'\"]{4,})['\"]?", r"\1=[REDACTED]"),
        (r"(?i)(secret|token)\s*[:=]\s*['\"]?([a-zA-Z0-9_\-]{16,})['\"]?", r"\1=[REDACTED]"),
        (r"(?i)(access[_-]?token)\s*[:=]\s*['\"]?([a-zA-Z0-9_\-]{16,})['\"]?", r"\1=[REDACTED]"),
        # Connection strings
        (r"(?i)(postgres|mysql|mongodb)://[^\s]+", r"\1://[REDACTED]"),
        (r"(?i)redis://[^\s]+", "redis://[REDACTED]"),
        # AWS
        (r"AKIA[0-9A-Z]{16}", "AKIA[REDACTED]"),
        (r"(?i)(aws[_-]?secret[_-]?access[_-]?key)\s*[:=]\s*['\"]?([a-zA-Z0-9/+=]{40})['\"]?", r"\1=[REDACTED]"),
        # Bearer tokens in headers
        (r"Bearer\s+[a-zA-Z0-9._\-]+", "Bearer [REDACTED]"),
        # PEM private keys
        (r"-----BEGIN [A-Z ]+ PRIVATE KEY-----", "[PRIVATE KEY REDACTED]"),
        (r"-----BEGIN RSA PRIVATE KEY-----", "[PRIVATE KEY REDACTED]"),
        (r"-----BEGIN EC PRIVATE KEY-----", "[PRIVATE KEY REDACTED]"),
    ]

    _compiled_patterns: ClassVar[list[tuple[re.Pattern[str], str]] | None] = None

    @classmethod
    def _get_compiled_patterns(cls) -> list[tuple[re.Pattern[str], str]]:
        """Lazy compile patterns for performance."""
        if cls._compiled_patterns is None:
            cls._compiled_patterns = [(re.compile(pattern), replacement) for pattern, replacement in cls.PATTERNS]
        return cls._compiled_patterns

    @classmethod
    def scrub(cls, text: str) -> str:
        """Scrub all secrets from text.

        Args:
            text: Input text potentially containing secrets

        Returns:
            Text with all detected secrets redacted.
            Returns truncation message if text exceeds MAX_SCRUB_LENGTH
            to prevent ReDoS attacks.
        """
        if not text:
            return text

        # Prevent ReDoS attacks on very large inputs
        if len(text) > cls.MAX_SCRUB_LENGTH:
            return f"[CONTENT TRUNCATED: {len(text)} bytes exceeds max scrub length]"

        result = text
        for pattern, replacement in cls._get_compiled_patterns():
            result = pattern.sub(replacement, result)
        return result

    @classmethod
    def scrub_dict(
        cls,
        data: dict[str, Any],
        depth: int = 0,
        max_depth: int | None = None,
    ) -> dict[str, Any]:
        """Recursively scrub secrets from a dictionary.

        Args:
            data: Dictionary potentially containing secrets in values
            depth: Current recursion depth (internal use)
            max_depth: Maximum recursion depth to prevent stack overflow.
                       Defaults to MAX_RECURSION_DEPTH.

        Returns:
            Dictionary with all string values scrubbed
        """
        if max_depth is None:
            max_depth = cls.MAX_RECURSION_DEPTH

        if depth > max_depth:
            return data

        result: dict[str, Any] = {}
        for key, value in data.items():
            if isinstance(value, str):
                result[key] = cls.scrub(value)
            elif isinstance(value, dict):
                result[key] = cls.scrub_dict(value, depth + 1, max_depth)
            elif isinstance(value, list):
                # Apply depth check for lists too
                if depth < max_depth:
                    result[key] = cls._scrub_list(value, depth + 1, max_depth)
                else:
                    result[key] = value
            else:
                result[key] = value
        return result

    @classmethod
    def scrub_list(
        cls,
        items: list[Any],
        max_depth: int | None = None,
    ) -> list[Any]:
        """Recursively scrub secrets from a list.

        Public interface for list scrubbing.

        Args:
            items: List potentially containing secrets
            max_depth: Maximum recursion depth. Defaults to MAX_RECURSION_DEPTH.

        Returns:
            List with all string values scrubbed
        """
        if max_depth is None:
            max_depth = cls.MAX_RECURSION_DEPTH
        return cls._scrub_list(items, depth=0, max_depth=max_depth)

    @classmethod
    def _scrub_list(cls, items: list[Any], depth: int, max_depth: int) -> list[Any]:
        """Recursively scrub secrets from a list.

        Args:
            items: List potentially containing secrets
            depth: Current recursion depth
            max_depth: Maximum recursion depth

        Returns:
            List with all string values scrubbed
        """
        result: list[Any] = []
        for item in items:
            if isinstance(item, str):
                result.append(cls.scrub(item))
            elif isinstance(item, dict):
                result.append(cls.scrub_dict(item, depth, max_depth))
            elif isinstance(item, list):
                if depth < max_depth:
                    result.append(cls._scrub_list(item, depth + 1, max_depth))
                else:
                    result.append(item)
            else:
                result.append(item)
        return result
