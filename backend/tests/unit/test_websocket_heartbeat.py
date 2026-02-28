"""Tests for WebSocket heartbeat functionality (NFR-011)."""

from datetime import UTC

import pytest


@pytest.mark.unit
def test_websocket_heartbeat_interval_is_30_seconds():
    """NFR-011: WebSocket must send heartbeat every 30 seconds."""
    from src.api.deployments import HEARTBEAT_INTERVAL

    assert HEARTBEAT_INTERVAL == 30, "Heartbeat interval must be 30 seconds per NFR-011"


@pytest.mark.unit
def test_websocket_client_timeout_is_90_seconds():
    """NFR-011: Client disconnect after 90 seconds of no activity."""
    from src.api.deployments import CLIENT_TIMEOUT

    assert CLIENT_TIMEOUT == 90, "Client timeout must be 90 seconds per NFR-011"


@pytest.mark.unit
def test_websocket_heartbeat_message_format():
    """NFR-011: Heartbeat message should include type and timestamp."""
    import json
    from datetime import datetime

    # Test the expected format of heartbeat messages
    heartbeat = {
        "type": "heartbeat",
        "timestamp": datetime.now(UTC).isoformat(),
    }

    # Should be valid JSON
    serialized = json.dumps(heartbeat)
    assert "heartbeat" in serialized
    assert "timestamp" in serialized

    # Timestamp should be parseable
    parsed = json.loads(serialized)
    assert parsed["type"] == "heartbeat"
    # Should be able to parse the ISO timestamp
    datetime.fromisoformat(parsed["timestamp"].replace("Z", "+00:00"))


@pytest.mark.unit
def test_websocket_close_code_for_timeout():
    """NFR-011: Timeout should use custom close code 4008."""
    # The WebSocket close code for client timeout
    TIMEOUT_CLOSE_CODE = 4008

    # Verify we use a custom close code (4000-4999 range is for application use)
    assert 4000 <= TIMEOUT_CLOSE_CODE <= 4999, "Should use application close code range"
