// BAML type definitions for DeploymentIntent
// This enables type-safe LLM outputs for infrastructure planning

// Scaling tier enum matching Python model
enum ScalingTier {
  FREE
  STARTER
  PROFESSIONAL
  ENTERPRISE
}

// Cloud provider enum
enum CloudProvider {
  DIGITALOCEAN
  CLOUDFLARE
}

// Resource specification
class ResourceSpec {
  cpu string @description("CPU allocation, e.g. '1 vCPU' or '2 vCPU'")
  memory string @description("Memory allocation, e.g. '512 MB' or '2 GB'")
  storage string @description("Storage allocation, e.g. '10 GB' or '50 GB'")
}

// Scaling configuration
class ScalingConfig {
  min_instances int @description("Minimum number of instances")
  max_instances int @description("Maximum number of instances")
  auto_scale bool @description("Whether auto-scaling is enabled")
}

// Build settings
class BuildSettings {
  build_command string @description("Command to build the project")
  output_directory string @description("Output directory for build artifacts")
  node_version string? @description("Node.js version if applicable")
}

// Environment variable
class EnvVarSpec {
  key string @description("Environment variable name")
  is_secret bool @description("Whether this is a secret value")
  is_required bool @description("Whether this variable is required")
  description string? @description("Description of the variable")
}

// Full deployment intent structure
class DeploymentIntentOutput {
  region string @description("Deployment region, e.g. 'nyc1' or 'sfo1'")
  scaling_tier ScalingTier @description("Scaling tier for the deployment")
  resources ResourceSpec @description("Resource specifications")
  scaling ScalingConfig @description("Scaling configuration")
  build_settings BuildSettings @description("Build settings")
  environment_variables EnvVarSpec[] @description("Required environment variables")
  estimated_monthly_cost_usd float @description("Estimated monthly cost in USD")
}

// Input class for the function
class GenerateDeploymentIntentInput {
  project_type string
  package_manager string
  node_version string?
  has_database bool
  has_docker bool
  detected_env_vars string[]
  dependencies string[]
  target_provider string
  target_tier string
}

// Function to generate deployment intent from analysis
function GenerateDeploymentIntent(input: GenerateDeploymentIntentInput) -> DeploymentIntentOutput {
  client Anthropic
  prompt #"
    You are a cloud infrastructure expert. Analyze the following project and generate a deployment configuration.

    Project Analysis:
    - Project Type: {{ input.project_type }}
    - Package Manager: {{ input.package_manager }}
    - Node Version: {{ input.node_version | default("Not specified") }}
    - Has Database: {{ input.has_database }}
    - Has Docker: {{ input.has_docker }}
    - Detected Env Vars: {{ input.detected_env_vars }}
    - Key Dependencies: {{ input.dependencies }}

    Target Configuration:
    - Cloud Provider: {{ input.target_provider }}
    - Target Tier: {{ input.target_tier }}

    Generate a deployment intent JSON with appropriate resources, scaling, and build settings.
    Consider the project requirements and optimize for the target tier.

    {{ ctx.output_format }}
  "#
}
