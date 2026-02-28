"""
Circuit breaker pattern for resilient service calls.
T200 Phase 2 - GitOps Service with Circuit Breaker.

Features:
- Opens after configurable failure threshold
- Half-open state for recovery testing
- Closes on successful recovery
- Preset configurations for AI and GitHub APIs
"""

import logging
import time
from collections.abc import Callable
from enum import Enum
from typing import Any, TypeVar

logger = logging.getLogger(__name__)

T = TypeVar("T")


class CircuitState(Enum):
    """Circuit breaker states."""

    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class CircuitBreakerError(Exception):
    """Error raised when circuit breaker is open."""


class CircuitBreaker:
    """Circuit breaker for protecting against cascading failures."""

    def __init__(
        self,
        failure_threshold: int = 5,
        recovery_timeout: float = 60.0,
        half_open_max_calls: int = 1,
        name: str = "default",
    ):
        """Initialize circuit breaker.

        Args:
            failure_threshold: Number of failures before opening
            recovery_timeout: Seconds before attempting recovery
            half_open_max_calls: Test calls allowed in half-open state
            name: Name for logging
        """
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.half_open_max_calls = half_open_max_calls
        self.name = name

        # State tracking
        self._state = CircuitState.CLOSED
        self._failure_count = 0
        self._success_count = 0
        self._last_failure_time: float | None = None
        self._half_open_calls = 0

    @property
    def state(self) -> CircuitState:
        """Get current circuit state."""
        self._check_recovery()
        return self._state

    @property
    def failure_count(self) -> int:
        """Get current failure count."""
        return self._failure_count

    @property
    def success_count(self) -> int:
        """Get total success count."""
        return self._success_count

    @property
    def last_failure_time(self) -> float | None:
        """Get timestamp of last failure."""
        return self._last_failure_time

    def _check_recovery(self) -> None:
        """Check if circuit should transition to half-open."""
        if self._state != CircuitState.OPEN:
            return

        if self._last_failure_time is None:
            return

        elapsed = time.time() - self._last_failure_time
        if elapsed >= self.recovery_timeout:
            logger.info(f"Circuit breaker '{self.name}' transitioning to half-open")
            self._state = CircuitState.HALF_OPEN
            self._half_open_calls = 0

    def _on_success(self) -> None:
        """Handle successful call."""
        self._success_count += 1

        if self._state == CircuitState.HALF_OPEN:
            logger.info(f"Circuit breaker '{self.name}' closing after successful recovery")
            self._state = CircuitState.CLOSED
            self._failure_count = 0
        elif self._state == CircuitState.CLOSED:
            # Reset failure count on success
            self._failure_count = 0

    def _on_failure(self, error: Exception) -> None:
        """Handle failed call.

        Args:
            error: The exception that was raised
        """
        self._failure_count += 1
        self._last_failure_time = time.time()

        if self._state == CircuitState.HALF_OPEN:
            logger.warning(f"Circuit breaker '{self.name}' reopening after half-open failure: {error}")
            self._state = CircuitState.OPEN
        elif self._state == CircuitState.CLOSED:
            if self._failure_count >= self.failure_threshold:
                logger.warning(f"Circuit breaker '{self.name}' opening after {self._failure_count} failures")
                self._state = CircuitState.OPEN

    async def call(self, func: Callable[..., Any], *args: Any, **kwargs: Any) -> T:
        """Execute a function through the circuit breaker.

        Args:
            func: Async function to call
            *args: Positional arguments
            **kwargs: Keyword arguments

        Returns:
            Result of the function

        Raises:
            CircuitBreakerError: If circuit is open
            Exception: If the function raises and circuit stays closed
        """
        self._check_recovery()

        # Check if circuit is open
        if self._state == CircuitState.OPEN:
            raise CircuitBreakerError(
                f"Circuit breaker '{self.name}' is open. Retry after {self.recovery_timeout} seconds."
            )

        # Track half-open calls
        if self._state == CircuitState.HALF_OPEN:
            if self._half_open_calls >= self.half_open_max_calls:
                raise CircuitBreakerError(f"Circuit breaker '{self.name}' half-open call limit reached")
            self._half_open_calls += 1

        try:
            result = await func(*args, **kwargs)
            self._on_success()
            return result
        except Exception as e:
            self._on_failure(e)
            raise

    def reset(self) -> None:
        """Manually reset the circuit breaker to closed state."""
        logger.info(f"Circuit breaker '{self.name}' manually reset")
        self._state = CircuitState.CLOSED
        self._failure_count = 0
        self._half_open_calls = 0


def create_ai_circuit_breaker() -> CircuitBreaker:
    """Create a circuit breaker preset for AI service calls.

    AI calls are expensive (LLM tokens) so we use:
    - Low failure threshold (3)
    - Longer recovery timeout (120s) for API quota recovery
    - Single test call in half-open state
    """
    return CircuitBreaker(
        failure_threshold=3,
        recovery_timeout=120,
        half_open_max_calls=1,
        name="ai_service",
    )


def create_github_circuit_breaker() -> CircuitBreaker:
    """Create a circuit breaker preset for GitHub API calls.

    GitHub has rate limits and occasional outages so we use:
    - Higher failure threshold (10) for transient errors
    - Faster recovery (60s)
    - Multiple test calls allowed (3)
    """
    return CircuitBreaker(
        failure_threshold=10,
        recovery_timeout=60,
        half_open_max_calls=3,
        name="github_api",
    )


# Singleton instances for common use cases
ai_circuit_breaker = create_ai_circuit_breaker()
github_circuit_breaker = create_github_circuit_breaker()
