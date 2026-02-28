// BAML function for parsing existing infrastructure configurations
// This enables structured extraction from Terraform state and Docker Compose files

// Detected cloud provider
enum DetectedProvider {
  DIGITALOCEAN
  AWS
  GCP
  AZURE
  CLOUDFLARE
  UNKNOWN
}

// Type of infrastructure resource
enum ResourceType {
  COMPUTE @description("VMs, droplets, EC2 instances")
  DATABASE @description("Managed databases (RDS, DO Managed DB)")
  CACHE @description("Redis, Memcached")
  STORAGE @description("S3, Spaces, Block storage")
  LOAD_BALANCER @description("Load balancers, CDN")
  KUBERNETES @description("K8s clusters")
  CONTAINER @description("Docker containers, App Platform")
  NETWORK @description("VPCs, firewalls, DNS")
  OTHER @description("Other resource types")
}

// Parsed resource from infrastructure config
class ParsedResource {
  name string @description("Resource name or identifier")
  type ResourceType @description("Type of resource")
  provider DetectedProvider @description("Cloud provider")
  configuration map<string, string> @description("Key configuration values")
  estimated_monthly_cost_usd float @description("Estimated monthly cost in USD")
  dependencies string[] @description("Other resources this depends on")
}

// Detected service from infrastructure
class DetectedService {
  name string @description("Service name (e.g., PostgreSQL, Redis)")
  type string @description("Specific type (e.g., 'postgres', 'redis')")
  version string? @description("Version if detected")
  managed bool @description("Whether it's a managed service vs self-hosted")
}

// Full infrastructure analysis result
class ExistingInfrastructure {
  provider DetectedProvider @description("Primary cloud provider detected")
  resources ParsedResource[] @description("All parsed resources")
  detected_services DetectedService[] @description("Detected backing services")
  total_monthly_cost_usd float @description("Total estimated monthly cost")
  notes string[] @description("Important notes or warnings about the configuration")
}

// Input for infrastructure parsing
class ParseInfrastructureInput {
  terraform_files string[] @description("Terraform/OpenTofu file contents")
  docker_compose string? @description("docker-compose.yml content if available")
  terraform_state string? @description("terraform.tfstate content for existing resources")
}

// Function to parse existing infrastructure
function ParseExistingInfrastructure(input: ParseInfrastructureInput) -> ExistingInfrastructure {
  client Anthropic
  prompt #"
    You are an expert infrastructure engineer. Analyze the provided infrastructure configuration files.

    {% if input.terraform_files %}
    Terraform Files:
    {% for tf in input.terraform_files %}
    ---
    {{ tf }}
    ---
    {% endfor %}
    {% endif %}

    {% if input.docker_compose %}
    Docker Compose:
    ---
    {{ input.docker_compose }}
    ---
    {% endif %}

    {% if input.terraform_state %}
    Terraform State (existing resources):
    ---
    {{ input.terraform_state }}
    ---
    {% endif %}

    Analyze and extract:
    1. All infrastructure resources with their configurations
    2. Backing services (databases, caches, queues)
    3. Resource dependencies
    4. Cost estimates based on typical pricing
    5. Any important notes or warnings

    For cost estimates, use DigitalOcean pricing as baseline:
    - Basic droplet (1 vCPU, 1GB): $6/month
    - Standard droplet (2 vCPU, 2GB): $12/month
    - Managed DB (1 vCPU, 1GB): $15/month
    - Load balancer: $12/month

    {{ ctx.output_format }}
  "#
}

// Test for development
test ParseTerraformTest {
  functions [ParseExistingInfrastructure]
  args {
    input {
      terraform_files ["resource \"digitalocean_droplet\" \"web\" { name = \"web-1\" size = \"s-1vcpu-1gb\" }"]
      docker_compose null
      terraform_state null
    }
  }
}
