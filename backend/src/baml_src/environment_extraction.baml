// BAML function for extracting environment variables from code
// This provides 80% token savings over JSON Schema for structured extraction

// Source where the env var was found
enum EnvVarSource {
  CODE @description("Found in source code (e.g., process.env.VAR)")
  DOCKERFILE @description("Found in Dockerfile")
  CONFIG @description("Found in config files (.env.example, config.yml)")
  PACKAGE_JSON @description("Found in package.json scripts")
}

// Extracted environment variable
class EnvVarExtraction {
  key string @description("Environment variable name (e.g., DATABASE_URL)")
  source EnvVarSource @description("Where this env var was found")
  is_secret bool @description("Whether this appears to be a secret/sensitive value")
  suggested_value string? @description("Default or example value if found")
  description string? @description("Inferred description of what this variable does")
  required bool @description("Whether this variable appears to be required")
}

// Input for environment extraction
class ExtractEnvVarsInput {
  code_snippets string[] @description("Source code snippets to analyze")
  dockerfile_content string? @description("Dockerfile content if available")
  config_files string[] @description("Config file contents (.env.example, config.yml)")
}

// Function to extract environment variables from code
function ExtractEnvironmentVars(input: ExtractEnvVarsInput) -> EnvVarExtraction[] {
  client Anthropic
  prompt #"
    You are an expert at analyzing code to extract required environment variables.

    Analyze the provided code snippets and configuration files to identify all environment variables.

    Source Code Snippets:
    {% for snippet in input.code_snippets %}
    ---
    {{ snippet }}
    ---
    {% endfor %}

    {% if input.dockerfile_content %}
    Dockerfile:
    ---
    {{ input.dockerfile_content }}
    ---
    {% endif %}

    {% if input.config_files %}
    Config Files:
    {% for config in input.config_files %}
    ---
    {{ config }}
    ---
    {% endfor %}
    {% endif %}

    For each environment variable found:
    1. Identify where it was found (source)
    2. Determine if it's a secret (API keys, passwords, tokens)
    3. Extract any default/suggested values
    4. Infer what the variable is used for
    5. Determine if it appears required for the app to function

    {{ ctx.output_format }}
  "#
}

// Test for development
test ExtractEnvVarsTest {
  functions [ExtractEnvironmentVars]
  args {
    input {
      code_snippets ["const dbUrl = process.env.DATABASE_URL;", "const apiKey = process.env.STRIPE_API_KEY;"]
      dockerfile_content "ENV NODE_ENV=production"
      config_files []
    }
  }
}
