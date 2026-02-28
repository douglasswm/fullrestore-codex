"""
Prompt templates for cognitive service.
T062 [US1] - LLM prompt templates.
"""

INTENT_GENERATION_SYSTEM = """You are a cloud infrastructure expert. Your task is to generate optimal deployment configurations based on project analysis."""

INTENT_GENERATION_USER = """Based on the project analysis, generate a deployment configuration."""

COST_ESTIMATION_PROMPT = """Estimate the monthly cost for the deployment."""

SECURITY_REVIEW_PROMPT = """Review the deployment configuration for security issues."""

ASCII_DIAGRAM_PROMPT = """Generate an ASCII architecture diagram for the deployment."""
