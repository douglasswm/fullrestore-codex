"""Tests for Retry-After header on rate limit responses (NFR-002)."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.api.middleware.errors import setup_error_handlers
from src.exceptions import RateLimitError


@pytest.mark.unit
def test_rate_limit_error_includes_retry_after_header():
    """NFR-002: Rate limit responses must include Retry-After header."""
    app = FastAPI()
    setup_error_handlers(app)

    @app.get("/test")
    async def trigger_rate_limit():
        raise RateLimitError(retry_after=60)

    client = TestClient(app)
    response = client.get("/test")

    assert response.status_code == 429
    assert "Retry-After" in response.headers
    assert response.headers["Retry-After"] == "60"


@pytest.mark.unit
def test_rate_limit_error_with_different_retry_values():
    """NFR-002: Retry-After header should reflect the specified retry value."""
    app = FastAPI()
    setup_error_handlers(app)

    @app.get("/test-30")
    async def trigger_rate_limit_30():
        raise RateLimitError(retry_after=30)

    @app.get("/test-120")
    async def trigger_rate_limit_120():
        raise RateLimitError(retry_after=120)

    client = TestClient(app)

    response = client.get("/test-30")
    assert response.status_code == 429
    assert response.headers["Retry-After"] == "30"

    response = client.get("/test-120")
    assert response.status_code == 429
    assert response.headers["Retry-After"] == "120"


@pytest.mark.unit
def test_rate_limit_error_response_body():
    """NFR-002: Rate limit response body should include retry_after in details."""
    app = FastAPI()
    setup_error_handlers(app)

    @app.get("/test")
    async def trigger_rate_limit():
        raise RateLimitError(retry_after=60)

    client = TestClient(app)
    response = client.get("/test")

    assert response.status_code == 429
    body = response.json()
    assert body["error"] == "rate_limit_exceeded"
    assert body["details"]["retry_after"] == 60
    assert "Please retry after 60 seconds" in body["message"]
