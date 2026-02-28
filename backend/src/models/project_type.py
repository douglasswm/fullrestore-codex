"""
Project type enum.

Extracted from deployment_intent.py to avoid triggering deprecation warnings
when importing ProjectType in new architecture code.
"""

from enum import Enum


class ProjectType(str, Enum):
    """Detected project type."""

    # Frontend frameworks
    NEXTJS = "nextjs"
    NUXT = "nuxt"
    REMIX = "remix"
    ASTRO = "astro"
    SVELTEKIT = "sveltekit"
    GATSBY = "gatsby"
    REACT = "react"
    VUE = "vue"
    STATIC = "static"

    # Backend frameworks
    NODE = "node"
    NODE_API = "node_api"
    PYTHON = "python"
    PYTHON_API = "python_api"
    GO = "go"
    GO_API = "go_api"
    RUST = "rust"

    # Container
    DOCKER = "docker"

    # Unknown
    UNKNOWN = "unknown"
