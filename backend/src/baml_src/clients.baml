// BAML client configuration

client<llm> Anthropic {
  provider anthropic
  options {
    model claude-sonnet-4-5-20250929
    max_tokens 2048
    api_key env.ANTHROPIC_API_KEY
  }
}

// Fallback client with smaller model for cost optimization
client<llm> AnthropicHaiku {
  provider anthropic
  options {
    model claude-3-5-haiku-latest
    max_tokens 1024
    api_key env.ANTHROPIC_API_KEY
  }
}
