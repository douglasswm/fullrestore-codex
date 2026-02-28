"""LLM observability with Langfuse integration."""

import logging
import os
from collections.abc import Callable
from functools import wraps
from typing import Any, TypeVar

from src.services.security.scrubber import SecretScrubber

logger = logging.getLogger(__name__)

# Type variable for decorated functions
F = TypeVar("F", bound=Callable[..., Any])

# Initialize Langfuse client (lazy)
_langfuse: Any = None
_langfuse_enabled: bool | None = None


def _is_langfuse_enabled() -> bool:
    """Check if Langfuse is configured and available."""
    global _langfuse_enabled
    if _langfuse_enabled is None:
        _langfuse_enabled = bool(os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY"))
    return _langfuse_enabled


def get_langfuse() -> Any:
    """Get or create Langfuse client. Returns None if not configured."""
    global _langfuse

    if not _is_langfuse_enabled():
        return None

    if _langfuse is None:
        try:
            from langfuse import Langfuse

            _langfuse = Langfuse(
                public_key=os.getenv("LANGFUSE_PUBLIC_KEY"),
                secret_key=os.getenv("LANGFUSE_SECRET_KEY"),
                host=os.getenv("LANGFUSE_HOST", "https://cloud.langfuse.com"),
            )
        except Exception as e:
            # Log only exception type to avoid leaking configuration details
            logger.warning(f"Failed to initialize Langfuse: {type(e).__name__}")
            return None
    return _langfuse


def _scrub_value(value: Any) -> Any:
    """Scrub a single value of any type."""
    if isinstance(value, str):
        return SecretScrubber.scrub(value)
    elif isinstance(value, dict):
        return SecretScrubber.scrub_dict(value)
    elif isinstance(value, list):
        return SecretScrubber.scrub_list(value)
    return value


def traced(name: str | None = None) -> Callable[[F], F]:
    """Decorator to trace a function with secret scrubbing.

    Gracefully degrades if Langfuse is not configured or unavailable.

    Args:
        name: Optional trace name (defaults to function name)

    Usage:
        @traced("generate_intent")
        async def generate_intent(self, ...):
            ...
    """

    def decorator(func: F) -> F:
        trace_name = name or func.__name__

        @wraps(func)
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            # Scrub positional args (skip 'self' at index 0 for methods)
            scrubbed_args = []
            for i, arg in enumerate(args):
                if i == 0 and hasattr(arg, "__class__"):
                    # Likely 'self', don't scrub
                    scrubbed_args.append(arg)
                else:
                    scrubbed_args.append(_scrub_value(arg))

            # Scrub keyword arguments
            scrubbed_kwargs = {key: _scrub_value(value) for key, value in kwargs.items()}

            # Only apply Langfuse tracing if configured
            if _is_langfuse_enabled():
                try:
                    from langfuse.decorators import langfuse_context

                    # Add scrubbed metadata to trace
                    langfuse_context.update_current_trace(
                        metadata={
                            "scrubbed_kwargs": list(scrubbed_kwargs.keys()),
                            "scrubbed_args_count": len(scrubbed_args) - 1,  # Exclude self
                        }
                    )
                except Exception as e:
                    logger.debug(f"Langfuse tracing failed (non-fatal): {e}")

            # Execute the actual function
            return await func(*args, **kwargs)

        # Apply observe decorator only if Langfuse is enabled
        if _is_langfuse_enabled():
            try:
                from langfuse.decorators import observe

                decorated: F = observe(name=trace_name)(wrapper)
                return decorated
            except ImportError:
                pass

        return wrapper  # type: ignore[return-value]

    return decorator


def score_generation(
    trace_id: str,
    name: str,
    value: float,
    comment: str | None = None,
) -> None:
    """Score a generation for feedback loop.

    Gracefully fails if Langfuse is unavailable.

    Args:
        trace_id: Langfuse trace ID
        name: Score name (e.g., "user_approved")
        value: Score value (0.0 to 1.0)
        comment: Optional comment
    """
    langfuse = get_langfuse()
    if langfuse is None:
        logger.debug(f"Skipping score (Langfuse not configured): {name}={value}")
        return

    try:
        langfuse.score(
            trace_id=trace_id,
            name=name,
            value=value,
            comment=comment,
        )
    except Exception as e:
        logger.warning(f"Failed to score generation: {e}")


def get_current_trace_id() -> str | None:
    """Get the current Langfuse trace ID if available.

    Returns:
        Trace ID string or None if not in a trace context or Langfuse not configured
    """
    if not _is_langfuse_enabled():
        return None

    try:
        from langfuse.decorators import langfuse_context

        trace_id = langfuse_context.get_current_trace_id()
        return str(trace_id) if trace_id else None
    except Exception:
        return None


def flush() -> None:
    """Flush pending Langfuse events."""
    if _langfuse:
        try:
            _langfuse.flush()
        except Exception as e:
            logger.warning(f"Failed to flush Langfuse: {e}")
