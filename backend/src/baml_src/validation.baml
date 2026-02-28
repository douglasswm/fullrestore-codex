// BAML function for validating deployment specifications
// Uses Haiku for cost-effective validation (cheaper model)

// Severity level for issues
enum IssueSeverity {
  ERROR @description("Must be fixed before deployment")
  WARNING @description("Should be reviewed but not blocking")
  INFO @description("Informational suggestion")
}

// Validation issue
class ValidationIssue {
  severity IssueSeverity @description("Severity of the issue")
  field string @description("Field or resource with the issue")
  message string @description("Description of the issue")
  suggestion string? @description("Suggested fix if applicable")
}

// Validation result
class ValidationResult {
  is_valid bool @description("Whether the spec passes validation")
  errors ValidationIssue[] @description("Error-level issues that block deployment")
  warnings ValidationIssue[] @description("Warning-level issues to review")
  suggestions ValidationIssue[] @description("Informational suggestions")
  cost_within_budget bool @description("Whether estimated cost is within any specified limit")
  provider_compatible bool @description("Whether the spec is compatible with the target provider")
}

// Input for validation - matches the deployment intent structure
class ValidateDeploymentInput {
  // Deployment intent fields
  region string
  scaling_tier string
  resources_cpu string
  resources_memory string
  resources_storage string
  min_instances int
  max_instances int
  auto_scale bool
  build_command string
  output_directory string
  environment_variables string[] @description("List of env var keys")
  estimated_monthly_cost_usd float

  // Validation context
  target_provider string @description("Target cloud provider (DIGITALOCEAN, CLOUDFLARE)")
  max_monthly_budget_usd float? @description("Optional budget limit")
}

// Function to validate deployment spec using cheaper Haiku model
function ValidateDeploymentSpec(input: ValidateDeploymentInput) -> ValidationResult {
  client AnthropicHaiku
  prompt #"
    You are a cloud infrastructure validator. Validate the deployment specification.

    Deployment Specification:
    - Region: {{ input.region }}
    - Scaling Tier: {{ input.scaling_tier }}
    - Resources: CPU={{ input.resources_cpu }}, Memory={{ input.resources_memory }}, Storage={{ input.resources_storage }}
    - Scaling: Min={{ input.min_instances }}, Max={{ input.max_instances }}, AutoScale={{ input.auto_scale }}
    - Build Command: {{ input.build_command }}
    - Output Directory: {{ input.output_directory }}
    - Environment Variables: {{ input.environment_variables }}
    - Estimated Cost: ${{ input.estimated_monthly_cost_usd }}/month

    Target Provider: {{ input.target_provider }}
    {% if input.max_monthly_budget_usd %}
    Budget Limit: ${{ input.max_monthly_budget_usd }}/month
    {% endif %}

    Validate:
    1. Resource specifications are valid for the provider
    2. Region is available for the provider
    3. Scaling configuration is sensible
    4. Build command looks reasonable for the project type
    5. Cost is within budget (if specified)
    6. No missing required configuration

    Provider constraints (DigitalOcean):
    - Valid regions: nyc1, nyc3, sfo1, sfo2, sfo3, ams2, ams3, sgp1, lon1, fra1, tor1, blr1
    - Valid sizes: basic-xxs, basic-xs, basic-s, basic-m, professional-xs, professional-s
    - Max instances per app: 12
    - Min instances: 1 (0 for static sites)

    {{ ctx.output_format }}
  "#
}

// Function to validate provider credentials
class ValidateCredentialsInput {
  provider string
  has_api_key bool
  has_access_token bool
  has_project_id bool
  required_scopes string[]
}

class CredentialsValidationResult {
  is_valid bool
  missing_credentials string[]
  missing_scopes string[]
  message string
}

function ValidateProviderCredentials(input: ValidateCredentialsInput) -> CredentialsValidationResult {
  client AnthropicHaiku
  prompt #"
    Validate that the required credentials are present for the cloud provider.

    Provider: {{ input.provider }}
    Has API Key: {{ input.has_api_key }}
    Has Access Token: {{ input.has_access_token }}
    Has Project ID: {{ input.has_project_id }}
    Required Scopes: {{ input.required_scopes }}

    For each provider, check requirements:
    - DigitalOcean: API key with read/write scope
    - Cloudflare: API token with zone edit permission
    - AWS: Access key + secret key with required IAM permissions
    - GCP: Service account with required roles

    {{ ctx.output_format }}
  "#
}

// Test for development
test ValidateDeploymentTest {
  functions [ValidateDeploymentSpec]
  args {
    input {
      region "nyc1"
      scaling_tier "STARTER"
      resources_cpu "1 vCPU"
      resources_memory "512 MB"
      resources_storage "10 GB"
      min_instances 1
      max_instances 3
      auto_scale true
      build_command "npm run build"
      output_directory ".next"
      environment_variables ["DATABASE_URL", "NEXT_PUBLIC_API_URL"]
      estimated_monthly_cost_usd 25.0
      target_provider "DIGITALOCEAN"
      max_monthly_budget_usd 50.0
    }
  }
}
