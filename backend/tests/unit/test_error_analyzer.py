"""Unit tests for deployment error analyzer mappings."""

from src.services.error_analyzer import analyze_error


def test_github_403_uses_github_specific_recovery() -> None:
    """GitHub permission failures should return GitHub App guidance."""
    recovery = analyze_error("Client error '403 Forbidden' for url 'https://api.github.com/repos/org/repo/git/refs'")

    assert recovery is not None
    assert recovery.error_type == "authorization"
    assert "GitHub denied repository write access" in recovery.message
    assert any("Contents: Read and write" in suggestion for suggestion in recovery.suggestions)


def test_generic_403_uses_generic_authorization_recovery() -> None:
    """Non-GitHub authorization failures should retain generic guidance."""
    recovery = analyze_error("403 Forbidden from provider API")

    assert recovery is not None
    assert recovery.error_type == "authorization"
    assert recovery.message == "Insufficient permissions for this operation."
