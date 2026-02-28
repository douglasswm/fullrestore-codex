#!/bin/bash
set -e

# Sandbox entrypoint script
# This script is executed when the sandbox container starts

echo "FullRestore Sandbox Container"
echo "OpenTofu version: $(tofu version | head -1)"
echo "Workspace: /workspace"

# Execute the provided command
exec "$@"
