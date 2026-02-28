"""
Unit tests for the circuit breaker pattern.
T200 Phase 2 - GitOps Service with Circuit Breaker.

Tests for:
- Circuit opens after failure threshold
- Half-open state after recovery timeout
- Circuit closes on success
"""

import asyncio
import time

import pytest

from src.services.circuit_breaker import CircuitBreaker, CircuitState


class TestCircuitOpensAfterThreshold:
    """Test circuit opens after reaching failure threshold."""

    @pytest.mark.asyncio
    async def test_opens_after_3_failures(self):
        """Circuit opens after 3 consecutive failures."""
        cb = CircuitBreaker(failure_threshold=3, recovery_timeout=60)

        async def failing_func():
            raise Exception("Service unavailable")

        # First 3 failures
        for _ in range(3):
            with pytest.raises(Exception):
                await cb.call(failing_func)

        # Circuit should now be open
        assert cb.state == CircuitState.OPEN

    @pytest.mark.asyncio
    async def test_resets_failure_count_on_success(self):
        """Success resets failure counter."""
        cb = CircuitBreaker(failure_threshold=3, recovery_timeout=60)

        async def failing_func():
            raise Exception("Fail")

        async def success_func():
            return "ok"

        # 2 failures
        for _ in range(2):
            with pytest.raises(Exception):
                await cb.call(failing_func)

        # 1 success - should reset
        result = await cb.call(success_func)
        assert result == "ok"

        # 2 more failures shouldn't open circuit
        for _ in range(2):
            with pytest.raises(Exception):
                await cb.call(failing_func)

        assert cb.state == CircuitState.CLOSED

    @pytest.mark.asyncio
    async def test_open_circuit_rejects_immediately(self):
        """Open circuit rejects calls without executing."""
        from src.services.circuit_breaker import CircuitBreakerError

        cb = CircuitBreaker(failure_threshold=1, recovery_timeout=60)

        call_count = 0

        async def tracked_func():
            nonlocal call_count
            call_count += 1
            raise Exception("Fail")

        # Open the circuit
        with pytest.raises(Exception):
            await cb.call(tracked_func)

        assert cb.state == CircuitState.OPEN

        # Next call should be rejected without execution
        with pytest.raises(CircuitBreakerError, match="is open"):
            await cb.call(tracked_func)

        # Function should only be called once (before circuit opened)
        assert call_count == 1


class TestHalfOpenStateAfterRecovery:
    """Test half-open state after recovery timeout."""

    @pytest.mark.asyncio
    async def test_transitions_to_half_open(self):
        """Circuit transitions to half-open after recovery timeout."""
        cb = CircuitBreaker(failure_threshold=1, recovery_timeout=0.1)

        async def failing_func():
            raise Exception("Fail")

        # Open the circuit
        with pytest.raises(Exception):
            await cb.call(failing_func)

        assert cb.state == CircuitState.OPEN

        # Wait for recovery timeout
        await asyncio.sleep(0.15)

        # State should transition to half-open on next check
        cb._check_recovery()
        assert cb.state == CircuitState.HALF_OPEN

    @pytest.mark.asyncio
    async def test_half_open_allows_limited_calls(self):
        """Half-open state allows limited test calls."""
        cb = CircuitBreaker(
            failure_threshold=1,
            recovery_timeout=0.1,
            half_open_max_calls=2,
        )

        async def failing_func():
            raise Exception("Fail")

        # Open the circuit
        with pytest.raises(Exception):
            await cb.call(failing_func)

        await asyncio.sleep(0.15)
        cb._check_recovery()

        call_count = 0

        async def tracked_func():
            nonlocal call_count
            call_count += 1
            raise Exception("Still failing")

        # First call in half-open is allowed and fails, reopening circuit
        with pytest.raises(Exception, match="Still failing"):
            await cb.call(tracked_func)

        # Circuit is now open again, verify we made one call
        assert call_count == 1
        assert cb.state == CircuitState.OPEN


class TestCircuitClosesOnSuccess:
    """Test circuit closes on successful call in half-open state."""

    @pytest.mark.asyncio
    async def test_closes_on_half_open_success(self):
        """Circuit closes when half-open call succeeds."""
        cb = CircuitBreaker(failure_threshold=1, recovery_timeout=0.1)

        async def failing_func():
            raise Exception("Fail")

        async def success_func():
            return "recovered"

        # Open the circuit
        with pytest.raises(Exception):
            await cb.call(failing_func)

        # Wait for recovery
        await asyncio.sleep(0.15)
        cb._check_recovery()
        assert cb.state == CircuitState.HALF_OPEN

        # Successful call should close circuit
        result = await cb.call(success_func)
        assert result == "recovered"
        assert cb.state == CircuitState.CLOSED

    @pytest.mark.asyncio
    async def test_reopens_on_half_open_failure(self):
        """Circuit reopens when half-open call fails."""
        cb = CircuitBreaker(failure_threshold=1, recovery_timeout=0.1)

        async def failing_func():
            raise Exception("Fail")

        # Open the circuit
        with pytest.raises(Exception):
            await cb.call(failing_func)

        # Wait for recovery
        await asyncio.sleep(0.15)
        cb._check_recovery()
        assert cb.state == CircuitState.HALF_OPEN

        # Failed call should reopen circuit
        with pytest.raises(Exception):
            await cb.call(failing_func)

        assert cb.state == CircuitState.OPEN


class TestCircuitBreakerConfiguration:
    """Test circuit breaker configuration options."""

    def test_default_configuration(self):
        """Default configuration values are set correctly."""
        cb = CircuitBreaker()

        assert cb.failure_threshold == 5
        assert cb.recovery_timeout == 60
        assert cb.half_open_max_calls == 1

    def test_custom_configuration(self):
        """Custom configuration values are respected."""
        cb = CircuitBreaker(
            failure_threshold=10,
            recovery_timeout=120,
            half_open_max_calls=3,
        )

        assert cb.failure_threshold == 10
        assert cb.recovery_timeout == 120
        assert cb.half_open_max_calls == 3

    def test_ai_circuit_breaker_preset(self):
        """AI service preset has appropriate limits."""
        from src.services.circuit_breaker import create_ai_circuit_breaker

        cb = create_ai_circuit_breaker()

        # AI calls are expensive - low threshold
        assert cb.failure_threshold == 3
        # Longer recovery for API quotas
        assert cb.recovery_timeout == 120

    def test_github_circuit_breaker_preset(self):
        """GitHub API preset has appropriate limits."""
        from src.services.circuit_breaker import create_github_circuit_breaker

        cb = create_github_circuit_breaker()

        # Higher threshold for GitHub
        assert cb.failure_threshold == 10
        # Faster recovery
        assert cb.recovery_timeout == 60


class TestCircuitBreakerStats:
    """Test circuit breaker statistics tracking."""

    @pytest.mark.asyncio
    async def test_tracks_failure_count(self):
        """Tracks number of consecutive failures."""
        cb = CircuitBreaker(failure_threshold=5)

        async def failing_func():
            raise Exception("Fail")

        for _i in range(3):
            with pytest.raises(Exception):
                await cb.call(failing_func)

        assert cb.failure_count == 3

    @pytest.mark.asyncio
    async def test_tracks_success_count(self):
        """Tracks number of successful calls."""
        cb = CircuitBreaker()

        async def success_func():
            return "ok"

        for _ in range(5):
            await cb.call(success_func)

        assert cb.success_count == 5

    def test_tracks_last_failure_time(self):
        """Tracks when last failure occurred."""
        cb = CircuitBreaker(failure_threshold=1)

        async def failing_func():
            raise Exception("Fail")

        async def run():
            before = time.time()
            with pytest.raises(Exception):
                await cb.call(failing_func)
            after = time.time()
            return before, after

        loop = asyncio.new_event_loop()
        before, after = loop.run_until_complete(run())
        loop.close()

        assert before <= cb.last_failure_time <= after
