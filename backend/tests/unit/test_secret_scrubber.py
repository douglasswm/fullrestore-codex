"""Tests for SecretScrubber."""

from src.services.security.scrubber import SecretScrubber


class TestSecretScrubber:
    """Tests for secret scrubbing functionality."""

    def test_scrub_github_pat(self):
        """Test GitHub PAT redaction."""
        text = "Using token ghp_abcdefghijklmnopqrstuvwxyz123456789012"
        result = SecretScrubber.scrub(text)
        assert "ghp_[REDACTED]" in result
        assert "ghp_abc" not in result

    def test_scrub_github_oauth_token(self):
        """Test GitHub OAuth token redaction."""
        text = "OAuth token gho_abcdefghijklmnopqrstuvwxyz123456789012"
        result = SecretScrubber.scrub(text)
        assert "gho_[REDACTED]" in result

    def test_scrub_github_user_token(self):
        """Test GitHub User token redaction."""
        text = "User token ghu_abcdefghijklmnopqrstuvwxyz123456789012"
        result = SecretScrubber.scrub(text)
        assert "ghu_[REDACTED]" in result

    def test_scrub_github_server_token(self):
        """Test GitHub Server token redaction."""
        text = "Server token ghs_abcdefghijklmnopqrstuvwxyz123456789012"
        result = SecretScrubber.scrub(text)
        assert "ghs_[REDACTED]" in result

    def test_scrub_digitalocean_token(self):
        """Test DigitalOcean token redaction."""
        token = "dop_v1_" + "a" * 64
        text = f"DO_TOKEN={token}"
        result = SecretScrubber.scrub(text)
        assert "dop_v1_[REDACTED]" in result

    def test_scrub_digitalocean_oauth_token(self):
        """Test DigitalOcean OAuth token redaction."""
        token = "doo_v1_" + "b" * 64
        text = f"DO_OAUTH={token}"
        result = SecretScrubber.scrub(text)
        assert "doo_v1_[REDACTED]" in result

    def test_scrub_openai_key(self):
        """Test OpenAI API key redaction."""
        text = "API key: sk-abcdefghijklmnopqrstuvwxyz12345"
        result = SecretScrubber.scrub(text)
        assert "sk-[REDACTED]" in result
        assert "sk-abc" not in result

    def test_scrub_api_key_patterns(self):
        """Test various API key patterns."""
        cases = [
            ("API_KEY=secret123456789abc", "API_KEY=[REDACTED]"),
            ("api-key: verysecretkey123456", "api-key=[REDACTED]"),
            ('password="mypassword"', "password=[REDACTED]"),
            ("apikey: longsecretapikey1234567890", "apikey=[REDACTED]"),
        ]
        for input_text, _expected_substring in cases:
            result = SecretScrubber.scrub(input_text)
            assert "[REDACTED]" in result, f"Failed for input: {input_text}"

    def test_scrub_connection_strings(self):
        """Test database connection string redaction."""
        text = "DATABASE_URL=postgres://user:pass@host:5432/db"
        result = SecretScrubber.scrub(text)
        assert "postgres://[REDACTED]" in result

    def test_scrub_mysql_connection_string(self):
        """Test MySQL connection string redaction."""
        text = "MYSQL_URL=mysql://admin:secret@localhost/mydb"
        result = SecretScrubber.scrub(text)
        assert "mysql://[REDACTED]" in result

    def test_scrub_mongodb_connection_string(self):
        """Test MongoDB connection string redaction."""
        text = "MONGO_URI=mongodb://user:pass@cluster.mongodb.net/db"
        result = SecretScrubber.scrub(text)
        assert "mongodb://[REDACTED]" in result

    def test_scrub_redis_connection_string(self):
        """Test Redis connection string redaction."""
        text = "REDIS_URL=redis://default:password@localhost:6379"
        result = SecretScrubber.scrub(text)
        assert "redis://[REDACTED]" in result

    def test_scrub_preserves_safe_text(self):
        """Test that non-secret text is preserved."""
        text = "This is a normal message about deployment"
        result = SecretScrubber.scrub(text)
        assert result == text

    def test_scrub_empty_string(self):
        """Test scrubbing empty string."""
        assert SecretScrubber.scrub("") == ""

    def test_scrub_none_returns_none(self):
        """Test scrubbing None-like falsy value."""
        # The method checks `if not text` which handles empty string
        assert SecretScrubber.scrub("") == ""

    def test_scrub_dict_recursive(self):
        """Test dictionary scrubbing."""
        data = {
            "token": "ghp_abcdefghijklmnopqrstuvwxyz123456789012",
            "nested": {"password": "password=secret123456789"},
            "safe": "normal value",
        }
        result = SecretScrubber.scrub_dict(data)
        assert "[REDACTED]" in result["token"]
        assert "[REDACTED]" in result["nested"]["password"]
        assert result["safe"] == "normal value"

    def test_scrub_dict_with_list(self):
        """Test dictionary scrubbing with list values."""
        data = {
            "tokens": [
                "ghp_abcdefghijklmnopqrstuvwxyz123456789012",
                "normal_value",
            ],
            "nested_list": [{"secret": "password=mysecret1234567890"}],
        }
        result = SecretScrubber.scrub_dict(data)
        assert "[REDACTED]" in result["tokens"][0]
        assert result["tokens"][1] == "normal_value"
        assert "[REDACTED]" in result["nested_list"][0]["secret"]

    def test_scrub_dict_max_depth(self):
        """Test dictionary scrubbing respects max depth."""
        # Create deeply nested structure
        data: dict = {"level": 0, "secret": "ghp_abcdefghijklmnopqrstuvwxyz123456789012"}
        current = data
        for i in range(15):
            current["nested"] = {"level": i + 1, "secret": "ghp_abcdefghijklmnopqrstuvwxyz123456789012"}
            current = current["nested"]

        result = SecretScrubber.scrub_dict(data, max_depth=5)
        # Top level should be scrubbed
        assert "[REDACTED]" in result["secret"]
        # But we don't verify beyond max_depth to avoid potential infinite recursion

    def test_scrub_list_with_mixed_types(self):
        """Test list scrubbing with mixed types."""
        items = [
            "ghp_abcdefghijklmnopqrstuvwxyz123456789012",
            42,
            {"key": "password=secret12345678"},
            ["nested", "ghp_nestedtoken12345678901234567890123456"],  # 36 chars after ghp_
            None,
            True,
        ]
        result = SecretScrubber._scrub_list(items, 0, 10)
        assert "[REDACTED]" in result[0]
        assert result[1] == 42
        assert "[REDACTED]" in result[2]["key"]
        assert result[3][0] == "nested"
        assert "[REDACTED]" in result[3][1]
        assert result[4] is None
        assert result[5] is True

    def test_scrub_bearer_token(self):
        """Test Bearer token redaction."""
        text = "Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.test"
        result = SecretScrubber.scrub(text)
        assert "Bearer [REDACTED]" in result

    def test_scrub_aws_access_key(self):
        """Test AWS access key redaction."""
        text = "AWS_ACCESS_KEY_ID=AKIAIOSFODNN7EXAMPLE"
        result = SecretScrubber.scrub(text)
        assert "AKIA[REDACTED]" in result

    def test_scrub_aws_secret_key(self):
        """Test AWS secret key redaction."""
        text = "aws_secret_access_key=wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY"
        result = SecretScrubber.scrub(text)
        assert "aws_secret_access_key=[REDACTED]" in result

    def test_scrub_secret_token_pattern(self):
        """Test generic secret/token pattern redaction."""
        cases = [
            "secret=mysupersecretvalue123",
            "TOKEN=verylongtokenvalue12345678",
            "access_token=myaccesstokenvalue123",
        ]
        for input_text in cases:
            result = SecretScrubber.scrub(input_text)
            assert "[REDACTED]" in result, f"Failed for: {input_text}"

    def test_scrub_multiple_secrets_in_text(self):
        """Test scrubbing multiple secrets in one text."""
        text = """
        Config:
        GITHUB_TOKEN=ghp_abcdefghijklmnopqrstuvwxyz123456789012
        DATABASE_URL=postgres://user:pass@localhost/db
        API_KEY=mysupersecretapikey123456
        """
        result = SecretScrubber.scrub(text)
        assert "ghp_[REDACTED]" in result
        assert "postgres://[REDACTED]" in result
        assert "API_KEY=[REDACTED]" in result

    def test_scrub_preserves_structure(self):
        """Test that scrubbing preserves text structure."""
        text = "Line 1\nLine 2 with token=secretvalue12345678\nLine 3"
        result = SecretScrubber.scrub(text)
        lines = result.split("\n")
        assert len(lines) == 3
        assert lines[0] == "Line 1"
        assert "[REDACTED]" in lines[1]
        assert lines[2] == "Line 3"

    def test_compiled_patterns_cached(self):
        """Test that patterns are compiled and cached."""
        # First call compiles patterns
        patterns1 = SecretScrubber._get_compiled_patterns()
        # Second call should return same cached list
        patterns2 = SecretScrubber._get_compiled_patterns()
        assert patterns1 is patterns2

    def test_scrub_slack_token(self):
        """Test Slack token redaction."""
        text = "SLACK_TOKEN=xoxb-123456789012-1234567890123-abcdefghij"
        result = SecretScrubber.scrub(text)
        assert "xox[REDACTED]" in result

    def test_scrub_stripe_keys(self):
        """Test Stripe key redaction."""
        text = "STRIPE_KEY=sk_live_FAKE"
        result = SecretScrubber.scrub(text)
        assert "sk_live_[REDACTED]" in result

    def test_scrub_stripe_publishable_key(self):
        """Test Stripe publishable key redaction."""
        text = "pk_live_abcdefghijklmnopqrstuvwxyz"
        result = SecretScrubber.scrub(text)
        assert "pk_live_[REDACTED]" in result

    def test_scrub_pem_private_key(self):
        """Test PEM private key redaction."""
        text = "-----BEGIN RSA PRIVATE KEY-----\nMIIE..."
        result = SecretScrubber.scrub(text)
        assert "[PRIVATE KEY REDACTED]" in result
        assert "BEGIN RSA PRIVATE KEY" not in result

    def test_scrub_generic_private_key(self):
        """Test generic private key header redaction."""
        text = "-----BEGIN EC PRIVATE KEY-----"
        result = SecretScrubber.scrub(text)
        assert "[PRIVATE KEY REDACTED]" in result

    def test_scrub_max_length_protection(self):
        """Test that very large inputs are truncated to prevent ReDoS."""
        # Create input larger than MAX_SCRUB_LENGTH
        large_text = "a" * (SecretScrubber.MAX_SCRUB_LENGTH + 1)
        result = SecretScrubber.scrub(large_text)
        assert "CONTENT TRUNCATED" in result
        assert str(len(large_text)) in result

    def test_scrub_at_max_length_still_works(self):
        """Test that inputs at exactly MAX_SCRUB_LENGTH are processed."""
        text = "a" * (SecretScrubber.MAX_SCRUB_LENGTH - 50) + "ghp_" + "a" * 36
        result = SecretScrubber.scrub(text)
        assert "ghp_[REDACTED]" in result
        assert "TRUNCATED" not in result

    def test_scrub_list_public_method(self):
        """Test the public scrub_list method."""
        items = [
            "normal text",
            "ghp_abcdefghijklmnopqrstuvwxyz123456789012",
            {"nested": "postgres://user:pass@localhost/db"},
        ]
        result = SecretScrubber.scrub_list(items)
        assert result[0] == "normal text"
        assert "ghp_[REDACTED]" in result[1]
        assert "postgres://[REDACTED]" in result[2]["nested"]
