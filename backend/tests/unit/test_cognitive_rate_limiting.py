"""Tests for cognitive service rate limiting and circuit breaker integration.

Phase 1 of Claude Agent SDK migration plan.
"""

from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from src.exceptions import RateLimitError
from src.services.circuit_breaker import CircuitBreakerError, CircuitState, ai_circuit_breaker
from src.services.cognitive_service import CognitiveService, CognitiveServiceError


@pytest.fixture
def cognitive_service():
    """Create a cognitive service instance for testing."""
    with patch.object(CognitiveService, "__init__", lambda self: None):
        service = CognitiveService()
        service.api_key = "test-api-key"
        service.api_url = "https://api.anthropic.com/v1/messages"
        service.model = "claude-sonnet-4-5-20250929"
        service._last_request_time = 0.0
        service._request_count = 0
        return service


@pytest.fixture(autouse=True)
def reset_circuit_breaker():
    """Reset the circuit breaker before each test."""
    ai_circuit_breaker.reset()
    yield
    ai_circuit_breaker.reset()


class TestRequestThrottling:
    """Tests for request throttling."""

    @pytest.mark.asyncio
    async def test_throttle_enforces_minimum_interval(self, cognitive_service):
        """Test that throttle enforces minimum interval between requests."""

        # First request
        await cognitive_service._throttle()
        first_time = cognitive_service._last_request_time

        # Second request immediately after
        await cognitive_service._throttle()
        second_time = cognitive_service._last_request_time

        # Should have at least MIN_REQUEST_INTERVAL between requests
        assert second_time - first_time >= CognitiveService.MIN_REQUEST_INTERVAL

    @pytest.mark.asyncio
    async def test_throttle_increments_request_count(self, cognitive_service):
        """Test that throttle increments request count."""
        initial_count = cognitive_service._request_count

        await cognitive_service._throttle()
        assert cognitive_service._request_count == initial_count + 1

        await cognitive_service._throttle()
        assert cognitive_service._request_count == initial_count + 2


class TestRateLimitRetry:
    """Tests for 429 rate limit retry behavior."""

    @pytest.mark.asyncio
    async def test_retries_on_429_response(self, cognitive_service):
        """Test that 429 responses trigger retry with backoff."""
        call_count = 0

        async def mock_call_claude(prompt):
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                # Simulate 429 response
                response = MagicMock()
                response.status_code = 429
                response.headers = {"retry-after": "1"}
                raise httpx.HTTPStatusError(
                    "Rate limited",
                    request=MagicMock(),
                    response=response,
                )
            return "Success after retries"

        cognitive_service._call_claude = mock_call_claude

        # Should succeed after retries
        result = await cognitive_service._call_claude_with_retry("test prompt")
        assert result == "Success after retries"
        assert call_count == 3

    @pytest.mark.asyncio
    async def test_raises_rate_limit_error_after_max_retries(self, cognitive_service):
        """Test that RateLimitError is raised after max retries exhausted."""

        async def mock_call_claude(prompt):
            response = MagicMock()
            response.status_code = 429
            response.headers = {"retry-after": "1"}
            raise httpx.HTTPStatusError(
                "Rate limited",
                request=MagicMock(),
                response=response,
            )

        cognitive_service._call_claude = mock_call_claude

        with pytest.raises(RateLimitError) as exc_info:
            await cognitive_service._call_claude_with_retry("test prompt")

        assert exc_info.value.status_code == 429
        assert "retry" in exc_info.value.message.lower()

    @pytest.mark.asyncio
    async def test_uses_retry_after_header(self, cognitive_service):
        """Test that retry-after header is respected."""
        retry_delays = []

        async def mock_call_claude(prompt):
            response = MagicMock()
            response.status_code = 429
            response.headers = {"retry-after": "2"}
            raise httpx.HTTPStatusError(
                "Rate limited",
                request=MagicMock(),
                response=response,
            )

        cognitive_service._call_claude = mock_call_claude

        async def mock_sleep(delay):
            retry_delays.append(delay)
            # Don't actually sleep in tests
            pass

        with patch("asyncio.sleep", mock_sleep), pytest.raises(RateLimitError):
            await cognitive_service._call_claude_with_retry("test prompt")

        # Should use retry-after value of 2
        assert 2 in retry_delays


class TestCircuitBreakerIntegration:
    """Tests for circuit breaker integration."""

    @pytest.mark.asyncio
    async def test_uses_circuit_breaker(self, cognitive_service):
        """Test that calls go through circuit breaker."""
        call_through_breaker = False

        original_call = ai_circuit_breaker.call

        async def mock_breaker_call(func, *args, **kwargs):
            nonlocal call_through_breaker
            call_through_breaker = True
            return await original_call(func, *args, **kwargs)

        ai_circuit_breaker.call = mock_breaker_call

        async def mock_call_claude(prompt):
            return "Success"

        cognitive_service._call_claude = mock_call_claude

        try:
            await cognitive_service._call_claude_with_retry("test prompt")
            assert call_through_breaker
        finally:
            ai_circuit_breaker.call = original_call

    @pytest.mark.asyncio
    async def test_circuit_breaker_opens_on_failures(self, cognitive_service):
        """Test that circuit breaker opens after threshold failures."""

        async def mock_call_claude(prompt):
            raise httpx.HTTPStatusError(
                "Server error",
                request=MagicMock(),
                response=MagicMock(status_code=500),
            )

        cognitive_service._call_claude = mock_call_claude

        # Fail 3 times (ai_circuit_breaker threshold)
        for _ in range(3):
            with pytest.raises(httpx.HTTPStatusError):
                await cognitive_service._call_claude_with_retry("test prompt")

        # Circuit should be open now
        assert ai_circuit_breaker.state == CircuitState.OPEN

    @pytest.mark.asyncio
    async def test_raises_circuit_breaker_error_when_open(self, cognitive_service):
        """Test that CircuitBreakerError is raised when circuit is open."""
        import time

        # Open the circuit manually with recent failure time to prevent recovery
        ai_circuit_breaker._state = CircuitState.OPEN
        ai_circuit_breaker._last_failure_time = time.time()  # Recent failure prevents recovery

        async def mock_call_claude(prompt):
            return "Should not be called"

        cognitive_service._call_claude = mock_call_claude

        with pytest.raises(CircuitBreakerError):
            await cognitive_service._call_claude_with_retry("test prompt")


class TestTimeoutRetry:
    """Tests for timeout retry behavior."""

    @pytest.mark.asyncio
    async def test_retries_on_timeout(self, cognitive_service):
        """Test that timeouts trigger retry."""
        call_count = 0

        async def mock_call_claude(prompt):
            nonlocal call_count
            call_count += 1
            if call_count < 2:
                raise httpx.TimeoutException("Connection timed out")
            return "Success after timeout retry"

        cognitive_service._call_claude = mock_call_claude

        with patch("asyncio.sleep", AsyncMock()):
            result = await cognitive_service._call_claude_with_retry("test prompt")

        assert result == "Success after timeout retry"
        assert call_count == 2

    @pytest.mark.asyncio
    async def test_raises_error_after_max_timeout_retries(self, cognitive_service):
        """Test that CognitiveServiceError is raised after max timeout retries."""

        async def mock_call_claude(prompt):
            raise httpx.TimeoutException("Connection timed out")

        cognitive_service._call_claude = mock_call_claude

        with patch("asyncio.sleep", AsyncMock()), pytest.raises(CognitiveServiceError) as exc_info:
            await cognitive_service._call_claude_with_retry("test prompt")

        assert "timeout" in str(exc_info.value).lower()


class TestOtherHTTPErrors:
    """Tests for non-429 HTTP error handling."""

    @pytest.mark.asyncio
    async def test_propagates_non_retryable_errors(self, cognitive_service):
        """Test that non-retryable HTTP errors are propagated."""

        async def mock_call_claude(prompt):
            response = MagicMock()
            response.status_code = 400
            raise httpx.HTTPStatusError(
                "Bad request",
                request=MagicMock(),
                response=response,
            )

        cognitive_service._call_claude = mock_call_claude

        with pytest.raises(httpx.HTTPStatusError) as exc_info:
            await cognitive_service._call_claude_with_retry("test prompt")

        assert exc_info.value.response.status_code == 400


class TestSuccessPath:
    """Tests for successful request handling."""

    @pytest.mark.asyncio
    async def test_successful_request(self, cognitive_service):
        """Test successful request without retries."""

        async def mock_call_claude(prompt):
            return "Success response"

        cognitive_service._call_claude = mock_call_claude

        result = await cognitive_service._call_claude_with_retry("test prompt")
        assert result == "Success response"

    @pytest.mark.asyncio
    async def test_throttle_called_before_request(self, cognitive_service):
        """Test that throttle is called before making request."""
        throttle_called = False
        original_throttle = cognitive_service._throttle

        async def mock_throttle():
            nonlocal throttle_called
            throttle_called = True
            await original_throttle()

        cognitive_service._throttle = mock_throttle

        async def mock_call_claude(prompt):
            # Verify throttle was called before we got here
            assert throttle_called
            return "Success"

        cognitive_service._call_claude = mock_call_claude

        await cognitive_service._call_claude_with_retry("test prompt")
        assert throttle_called
