"""
Unit tests for OPA policy evaluation.
T175 [US - Security Pipeline] - TDD: Write FIRST, ensure FAIL before implementation.
"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest


class TestOPAEvaluator:
    """Tests for Open Policy Agent evaluation wrapper."""

    @pytest.fixture
    def sample_input(self):
        """Create sample input data for policy evaluation."""
        return {
            "deployment": {
                "provider": "digitalocean",
                "region": "nyc3",
                "resources": [{"type": "app_platform", "name": "my-app"}],
            }
        }

    @pytest.fixture
    def sample_policy(self):
        """Create a sample Rego policy."""
        return """
        package deployment

        default allow = false

        allow {
            input.deployment.provider == "digitalocean"
        }
        """

    @pytest.mark.asyncio
    async def test_opa_evaluator_exists(self):
        """Verify OPAEvaluator class exists."""
        from src.security.opa import OPAEvaluator

        evaluator = OPAEvaluator()
        assert evaluator is not None

    @pytest.mark.asyncio
    async def test_evaluate_returns_security_result(self, sample_input):
        """Evaluate should return a SecurityResult object."""
        from src.security.base import SecurityResult
        from src.security.opa import OPAEvaluator

        evaluator = OPAEvaluator()

        with patch("asyncio.create_subprocess_exec") as mock_exec:
            mock_output = b'{"result": [{"expressions": [{"value": true}]}]}'
            mock_process = MagicMock()
            mock_process.communicate = AsyncMock(return_value=(mock_output, b""))
            mock_process.returncode = 0
            mock_exec.return_value = mock_process

            result = await evaluator.evaluate(sample_input)

            assert isinstance(result, SecurityResult)
            assert result.passed is True

    @pytest.mark.asyncio
    async def test_evaluate_detects_policy_violations(self, sample_input):
        """Evaluate should detect policy violations."""
        from src.security.opa import OPAEvaluator

        evaluator = OPAEvaluator()

        # Mock OPA output indicating policy violation
        mock_output = b"""{
            "result": [{
                "expressions": [{
                    "value": {
                        "allow": false,
                        "violations": [
                            {"message": "Deployment to eu-west region not allowed"}
                        ]
                    }
                }]
            }]
        }"""

        with patch("asyncio.create_subprocess_exec") as mock_exec:
            mock_process = MagicMock()
            mock_process.communicate = AsyncMock(return_value=(mock_output, b""))
            mock_process.returncode = 0
            mock_exec.return_value = mock_process

            result = await evaluator.evaluate(sample_input)

            assert result.passed is False
            assert len(result.violations) >= 1

    @pytest.mark.asyncio
    async def test_violations_block_deployment(self, sample_input):
        """Policy violations should block deployment."""
        from src.security.opa import OPAEvaluator

        evaluator = OPAEvaluator()

        mock_output = b'{"result": [{"expressions": [{"value": {"allow": false}}]}]}'

        with patch("asyncio.create_subprocess_exec") as mock_exec:
            mock_process = MagicMock()
            mock_process.communicate = AsyncMock(return_value=(mock_output, b""))
            mock_process.returncode = 0
            mock_exec.return_value = mock_process

            result = await evaluator.evaluate(sample_input)

            assert result.should_block is True

    @pytest.mark.asyncio
    async def test_evaluate_with_custom_policy(self, sample_input, sample_policy):
        """Evaluate should use custom policy when provided."""
        from src.security.base import SecurityResult
        from src.security.opa import OPAEvaluator

        evaluator = OPAEvaluator()

        with patch("asyncio.create_subprocess_exec") as mock_exec:
            mock_output = b'{"result": [{"expressions": [{"value": true}]}]}'
            mock_process = MagicMock()
            mock_process.communicate = AsyncMock(return_value=(mock_output, b""))
            mock_process.returncode = 0
            mock_exec.return_value = mock_process

            result = await evaluator.evaluate(sample_input, policy=sample_policy)

            assert isinstance(result, SecurityResult)

    @pytest.mark.asyncio
    async def test_handles_opa_error(self, sample_input):
        """Should handle OPA evaluation errors gracefully."""
        from src.security.opa import OPAEvaluator

        evaluator = OPAEvaluator()

        with patch("asyncio.create_subprocess_exec") as mock_exec:
            mock_process = MagicMock()
            mock_process.communicate = AsyncMock(return_value=(b"", b"OPA error"))
            mock_process.returncode = 1
            mock_exec.return_value = mock_process

            result = await evaluator.evaluate(sample_input)

            assert result.passed is False
            assert result.error is not None or "error" in result.message.lower()
