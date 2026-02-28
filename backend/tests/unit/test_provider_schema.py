"""Tests for the provider schema API endpoint."""

import pytest

from src.api.providers import get_provider_schemas
from src.models.provider_schema import (
    CredentialFieldSchema,
    FieldValidation,
    ProviderSchemaResponse,
    SelectOption,
)

EXPECTED_PROVIDERS = {"digitalocean", "aws", "gcp", "azure", "cloudflare"}


@pytest.fixture
async def schemas():
    """Get provider schemas from the endpoint handler (no DB needed)."""
    return await get_provider_schemas()


class TestProviderSchemaEndpoint:
    """Tests for GET /api/providers/schema."""

    def test_returns_list(self, schemas):
        assert isinstance(schemas, list)
        assert len(schemas) > 0

    def test_all_five_providers_present(self, schemas):
        provider_ids = {s.provider for s in schemas}
        assert provider_ids == EXPECTED_PROVIDERS

    def test_each_schema_validates_as_model(self, schemas):
        for schema in schemas:
            assert isinstance(schema, ProviderSchemaResponse)

    def test_all_schemas_have_required_fields(self, schemas):
        for schema in schemas:
            assert schema.provider
            assert schema.display_name
            assert schema.description
            assert schema.icon
            assert schema.docs_url
            assert schema.status in ("available", "coming_soon", "beta")
            assert len(schema.credential_fields) > 0
            assert schema.default_region

    def test_digitalocean_is_available(self, schemas):
        do = next(s for s in schemas if s.provider == "digitalocean")
        assert do.status == "available"

    def test_coming_soon_providers(self, schemas):
        for provider_id in ("aws", "gcp", "azure", "cloudflare"):
            schema = next(s for s in schemas if s.provider == provider_id)
            assert schema.status == "coming_soon"

    def test_digitalocean_token_field(self, schemas):
        do = next(s for s in schemas if s.provider == "digitalocean")
        assert len(do.credential_fields) == 1
        field = do.credential_fields[0]
        assert field.key == "do_token"
        assert field.type == "password"
        assert field.required is True
        assert field.validation is not None
        assert field.validation.pattern is not None
        assert "dop_v1" in field.validation.pattern

    def test_aws_has_three_fields(self, schemas):
        aws = next(s for s in schemas if s.provider == "aws")
        assert len(aws.credential_fields) == 3
        keys = [f.key for f in aws.credential_fields]
        assert "aws_access_key_id" in keys
        assert "aws_secret_access_key" in keys
        assert "aws_region" in keys

    def test_aws_region_is_select_type(self, schemas):
        aws = next(s for s in schemas if s.provider == "aws")
        region_field = next(f for f in aws.credential_fields if f.key == "aws_region")
        assert region_field.type == "select"
        assert region_field.options is not None
        assert len(region_field.options) > 0
        assert all(isinstance(o, SelectOption) for o in region_field.options)

    def test_aws_access_key_validation(self, schemas):
        aws = next(s for s in schemas if s.provider == "aws")
        key_field = next(f for f in aws.credential_fields if f.key == "aws_access_key_id")
        assert key_field.validation is not None
        assert key_field.validation.pattern is not None
        assert "AKIA" in key_field.validation.pattern

    def test_gcp_has_textarea_field(self, schemas):
        gcp = next(s for s in schemas if s.provider == "gcp")
        json_field = next(f for f in gcp.credential_fields if f.key == "gcp_service_account_json")
        assert json_field.type == "textarea"

    def test_azure_has_five_fields(self, schemas):
        azure = next(s for s in schemas if s.provider == "azure")
        assert len(azure.credential_fields) == 5

    def test_cloudflare_has_two_fields(self, schemas):
        cf = next(s for s in schemas if s.provider == "cloudflare")
        assert len(cf.credential_fields) == 2
        keys = [f.key for f in cf.credential_fields]
        assert "cloudflare_api_token" in keys
        assert "cloudflare_account_id" in keys

    def test_default_region_in_supported_regions(self, schemas):
        for schema in schemas:
            if schema.supported_regions:
                assert schema.default_region in schema.supported_regions, (
                    f"{schema.provider}: default_region '{schema.default_region}' not in supported_regions"
                )


class TestProviderSchemaModels:
    """Tests for Pydantic schema models."""

    def test_field_validation_optional_fields(self):
        v = FieldValidation()
        assert v.pattern is None
        assert v.min_length is None
        assert v.max_length is None
        assert v.error_message is None

    def test_field_validation_with_pattern(self):
        v = FieldValidation(pattern=r"^test$", error_message="Must match")
        assert v.pattern == r"^test$"
        assert v.error_message == "Must match"

    def test_select_option(self):
        opt = SelectOption(value="us-east-1", label="US East")
        assert opt.value == "us-east-1"
        assert opt.label == "US East"

    def test_credential_field_schema_defaults(self):
        field = CredentialFieldSchema(key="test", label="Test", type="text")
        assert field.required is True
        assert field.placeholder is None
        assert field.help_url is None
        assert field.options is None
        assert field.validation is None

    def test_credential_field_with_options(self):
        field = CredentialFieldSchema(
            key="region",
            label="Region",
            type="select",
            options=[
                SelectOption(value="us-east-1", label="US East"),
                SelectOption(value="eu-west-1", label="EU West"),
            ],
        )
        assert len(field.options) == 2

    def test_provider_schema_response_roundtrip(self):
        schema = ProviderSchemaResponse(
            provider="test",
            display_name="Test Provider",
            description="A test",
            icon="test",
            docs_url="https://test.example.com",
            status="beta",
            credential_fields=[
                CredentialFieldSchema(key="token", label="Token", type="password"),
            ],
            supported_regions=["us-1"],
            default_region="us-1",
        )
        data = schema.model_dump()
        restored = ProviderSchemaResponse.model_validate(data)
        assert restored == schema
