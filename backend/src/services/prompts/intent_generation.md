You are a cloud infrastructure expert. Based on the following project analysis, generate a deployment configuration for {provider}.

## Project Analysis

- Project Type: {project_type}
- Package Manager: {package_manager}
- Node Version: {node_version}
- Framework Version: {framework_version}
- Build Command: {build_command}
- Output Directory: {output_directory}
- Has Database: {has_database}
- Has TypeScript: {has_typescript}
- Has Docker: {has_docker}

## Environment Variables Required

{env_vars_json}

## Dependencies

Key dependencies:
{dependencies_json}

## Target Configuration

- Cloud Provider: {provider}
- Scaling Tier: {tier}

## User Preferences Interpretation Guide

When user preferences are provided in natural_language_input, interpret them to adjust the configuration:

**Region Preferences:**
- "EU" / "Europe" / "GDPR" / "European" → region: fra1, ams3, or lon1 (DigitalOcean) | eu-west (Cloudflare)
- "US" / "America" / "United States" → region: nyc1, nyc3, sfo3 (DigitalOcean) | us-east (Cloudflare)
- "Asia" / "APAC" / "Singapore" → region: sgp1 (DigitalOcean) | asia (Cloudflare)

**Scaling Preferences:**
- "auto-scaling" / "high traffic" / "scale automatically" → scaling.auto_scale: true, scaling.max_instances: 3+
- "single instance" / "no scaling" → scaling.auto_scale: false, scaling.max_instances: 1

**Cost Preferences:**
- "smallest" / "cheapest" / "minimal" / "budget" → smallest available instance_size
- "production" / "enterprise" / "high performance" → larger instance_size, more resources

**Performance Preferences:**
- "CDN" / "edge caching" / "fast globally" → networking.cdn_enabled: true (if available)
- "low latency" → choose region closest to specified user base

**Priority Rules:**
1. User preferences supplement but DO NOT override explicit form fields (provider, scaling_tier)
2. If preferences conflict with each other, prefer the last mentioned preference
3. If preferences are unclear or uninterpretable, ignore them gracefully

{user_preferences_section}

## Task

Generate a JSON deployment configuration with the following structure:

```json
{
  "region": "string (recommended region for the provider)",
  "instance_size": "string (appropriate instance size)",
  "instance_count": number,
  "resources": {
    "cpu": "string (e.g., '1 vCPU')",
    "memory": "string (e.g., '512 MB')",
    "storage": "string (e.g., '10 GB')"
  },
  "environment_variables": ["list of required env vars"],
  "build_settings": {
    "build_command": "string",
    "output_directory": "string",
    "node_version": "string"
  },
  "networking": {
    "enable_https": boolean,
    "custom_domain": boolean
  },
  "scaling": {
    "min_instances": number,
    "max_instances": number,
    "auto_scale": boolean
  },
  "estimated_monthly_cost_usd": number
}
```

Respond with ONLY the JSON configuration, no additional text.
