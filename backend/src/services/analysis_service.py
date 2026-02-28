"""
Repository analysis service.
T058 [US1] - Project type detection and environment variable extraction.
"""

import json
import re
from enum import Enum
from typing import Any

import httpx
from pydantic import BaseModel

from src.models.deployment_intent import (
    DeploymentMode,
    DetectedEnvVar,
    DetectedService,
    EnvVarClassification,
    MonorepoAnalysis,
)
from src.models.project_type import ProjectType
from src.services.github_service import github_service


class PackageManager(str, Enum):
    """Supported package managers."""

    NPM = "npm"
    YARN = "yarn"
    PNPM = "pnpm"
    BUN = "bun"


class AnalysisResult(BaseModel):
    """Result of repository analysis."""

    project_type: ProjectType
    detected_env_vars: list[str]
    package_manager: PackageManager
    node_version: str | None = None
    framework_version: str | None = None
    build_command: str | None = None
    output_directory: str | None = None
    has_database: bool = False
    has_docker: bool = False
    has_typescript: bool = False
    dependencies: dict[str, str] = {}
    dev_dependencies: dict[str, str] = {}


class AnalysisService:
    """Service for analyzing repository structure and configuration."""

    # Files to check for project type detection
    PROJECT_DETECTION_FILES = {
        "next.config.js": ProjectType.NEXTJS,
        "next.config.mjs": ProjectType.NEXTJS,
        "next.config.ts": ProjectType.NEXTJS,
        "nuxt.config.js": ProjectType.NUXT,
        "nuxt.config.ts": ProjectType.NUXT,
        "remix.config.js": ProjectType.REMIX,
        "astro.config.mjs": ProjectType.ASTRO,
        "astro.config.js": ProjectType.ASTRO,
        "astro.config.ts": ProjectType.ASTRO,
        "svelte.config.js": ProjectType.SVELTEKIT,
        "gatsby-config.js": ProjectType.GATSBY,
        "vite.config.js": ProjectType.REACT,
        "vite.config.ts": ProjectType.REACT,
    }

    # Package.json dependencies that indicate project type
    DEPENDENCY_INDICATORS = {
        "next": ProjectType.NEXTJS,
        "nuxt": ProjectType.NUXT,
        "@remix-run/react": ProjectType.REMIX,
        "astro": ProjectType.ASTRO,
        "@sveltejs/kit": ProjectType.SVELTEKIT,
        "gatsby": ProjectType.GATSBY,
        "react": ProjectType.REACT,
        "vue": ProjectType.VUE,
        "express": ProjectType.NODE,
        "fastify": ProjectType.NODE,
        "koa": ProjectType.NODE,
        "hono": ProjectType.NODE,
    }

    # Output directory defaults by framework
    OUTPUT_DIRECTORIES = {
        ProjectType.NEXTJS: ".next",
        ProjectType.NUXT: ".nuxt",
        ProjectType.REMIX: "build",
        ProjectType.ASTRO: "dist",
        ProjectType.SVELTEKIT: ".svelte-kit",
        ProjectType.GATSBY: "public",
        ProjectType.REACT: "dist",
        ProjectType.VUE: "dist",
    }

    async def analyze_repository(
        self,
        repo_full_name: str,
        branch: str,
        access_token: str,
        source_dir: str | None = None,
    ) -> AnalysisResult:
        """Analyze a repository to determine project configuration.

        Args:
            repo_full_name: Full repository name (owner/repo)
            branch: Branch to analyze
            access_token: GitHub access token
            source_dir: Optional subdirectory to analyze (for multi-service repos)

        Returns:
            Analysis result with project type and configuration
        """
        # Get file list
        try:
            all_files = await github_service.list_files(repo_full_name, branch, access_token)
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 404:
                raise ValueError(
                    f"Repository '{repo_full_name}' or branch '{branch}' not found. "
                    "Verify the repository exists and the branch name is correct."
                ) from e
            elif e.response.status_code == 403:
                raise ValueError(
                    f"Access denied to '{repo_full_name}'. Ensure the GitHub App is installed on this repository."
                ) from e
            raise

        # If source_dir is specified, filter files to that subdirectory
        if source_dir and source_dir != ".":
            prefix = source_dir.rstrip("/") + "/"
            # Get files in the source_dir, stripping the prefix for relative paths
            files = [
                f[len(prefix) :] if f.startswith(prefix) else f
                for f in all_files
                if f.startswith(prefix) or f == source_dir
            ]
            # Also include root-relative files for package.json lookup
            self._current_source_dir = source_dir
        else:
            files = all_files
            self._current_source_dir = None

        # Detect project type
        project_type = await self._detect_project_type(repo_full_name, branch, access_token, files)

        # Get package.json for detailed analysis
        package_json = await self._get_package_json(repo_full_name, branch, access_token, files)

        # Detect package manager
        package_manager = self._detect_package_manager(files)

        # Extract environment variables
        env_vars = await self._extract_env_vars(repo_full_name, branch, access_token, files)

        # Determine build configuration
        build_command = self._get_build_command(project_type, package_json)
        output_directory = self.OUTPUT_DIRECTORIES.get(project_type)

        # Check for optional features
        has_database = self._check_for_database(package_json, env_vars)
        has_docker = "Dockerfile" in files or "docker-compose.yml" in files
        has_typescript = "tsconfig.json" in files

        # Extract versions
        node_version = self._extract_node_version(package_json)
        framework_version = self._extract_framework_version(project_type, package_json)

        return AnalysisResult(
            project_type=project_type,
            detected_env_vars=list(set(env_vars)),
            package_manager=package_manager,
            node_version=node_version,
            framework_version=framework_version,
            build_command=build_command,
            output_directory=output_directory,
            has_database=has_database,
            has_docker=has_docker,
            has_typescript=has_typescript,
            dependencies=package_json.get("dependencies", {}),
            dev_dependencies=package_json.get("devDependencies", {}),
        )

    # =========================================================================
    # Multi-Service Detection (Phase 2: Smart Scan)
    # =========================================================================

    async def detect_all_services(
        self,
        repo_full_name: str,
        branch: str,
        access_token: str,
    ) -> MonorepoAnalysis:
        """Scan repository for all deployable services.

        This method performs a deep scan of the repository to detect:
        - Workspace type (npm-workspaces, pnpm, turborepo, nx, lerna)
        - All deployable services with their configurations
        - Environment variables from .env.example files

        Args:
            repo_full_name: Full repository name (owner/repo)
            branch: Branch to analyze
            access_token: GitHub access token

        Returns:
            MonorepoAnalysis with detected services and configuration
        """
        # Get file list
        files = await github_service.list_files(repo_full_name, branch, access_token)

        # Step 1: Detect workspace type and package paths
        workspace_type, package_paths = await self._detect_workspace_type(repo_full_name, branch, access_token, files)

        # Step 2: Find all service roots
        service_roots = self._find_service_roots(files, package_paths)

        # Step 3: Analyze each service
        services: list[DetectedService] = []
        for root in service_roots:
            service = await self._analyze_service_at_path(repo_full_name, branch, access_token, files, root)
            if service:
                services.append(service)

        # Step 4: Extract shared env vars from root .env.example
        shared_env_vars = await self._extract_root_env_vars(repo_full_name, branch, access_token, files)

        return MonorepoAnalysis(
            is_monorepo=len(services) > 1 or workspace_type is not None,
            workspace_type=workspace_type,
            services=services,
            shared_env_vars=shared_env_vars,
        )

    def _find_service_roots(
        self,
        files: list[str],
        workspace_package_paths: list[str] | None = None,
    ) -> list[str]:
        """Find all directories containing deployable projects.

        Args:
            files: List of files in the repository
            workspace_package_paths: Optional list of package globs from workspace config

        Returns:
            List of directory paths containing deployable services
        """
        service_markers = {
            "package.json",
            "requirements.txt",
            "pyproject.toml",
            "go.mod",
            "Cargo.toml",
            "Dockerfile",
        }

        roots: set[str] = set()

        for file_path in files:
            filename = file_path.split("/")[-1]
            if filename in service_markers:
                # Get directory (or "." for root)
                dir_path = "/".join(file_path.split("/")[:-1]) or "."

                # Skip node_modules, vendor, etc.
                skip_dirs = ["node_modules", "vendor", ".git", "__pycache__", "dist", "build"]
                if any(skip in dir_path for skip in skip_dirs):
                    continue

                roots.add(dir_path)

        # Filter workspace roots (root with just a workspace manager, not deployable)
        return self._filter_workspace_roots(list(roots), files, workspace_package_paths)

    def _filter_workspace_roots(
        self,
        roots: list[str],
        files: list[str],
        workspace_package_paths: list[str] | None,
    ) -> list[str]:
        """Filter out workspace manager roots that aren't directly deployable.

        If root "." has package.json with workspaces, it's likely just a
        workspace manager. Check if it has its own deployable content.

        Args:
            roots: List of potential service roots
            files: All files in repository
            workspace_package_paths: Package paths from workspace config

        Returns:
            Filtered list of deployable roots
        """
        if workspace_package_paths and "." in roots:
            # Check if root package.json is just a workspace manager
            # by looking for common deployment markers
            root_files = [f for f in files if "/" not in f]
            deployment_markers = [
                "next.config.js",
                "next.config.mjs",
                "next.config.ts",
                "nuxt.config.js",
                "nuxt.config.ts",
                "astro.config.mjs",
                "vite.config.js",
                "vite.config.ts",
                "svelte.config.js",
                "Dockerfile",
                "requirements.txt",
                "pyproject.toml",
                "go.mod",
            ]

            has_deployment_marker = any(f in root_files for f in deployment_markers)

            if not has_deployment_marker:
                # Root is just workspace manager, remove it
                roots = [r for r in roots if r != "."]

        return roots

    async def _detect_workspace_type(
        self,
        repo_full_name: str,
        branch: str,
        access_token: str,
        files: list[str],
    ) -> tuple[str | None, list[str]]:
        """Detect monorepo workspace tooling and extract package paths.

        Returns:
            (workspace_type, package_paths) - type and list of package directories
        """
        # 1. pnpm workspaces
        if "pnpm-workspace.yaml" in files:
            content = await github_service.get_file_content(repo_full_name, "pnpm-workspace.yaml", branch, access_token)
            packages = self._parse_pnpm_workspace(content)
            return ("pnpm", packages)

        # 2. Turborepo
        if "turbo.json" in files:
            # Turbo uses package.json workspaces, but we detect turbo.json for type
            packages = await self._get_npm_workspace_packages(repo_full_name, branch, access_token, files)
            return ("turborepo", packages)

        # 3. Nx
        if "nx.json" in files:
            # Nx projects are in project.json files or nx.json projects field
            packages = self._find_nx_projects(files)
            return ("nx", packages)

        # 4. Lerna
        if "lerna.json" in files:
            content = await github_service.get_file_content(repo_full_name, "lerna.json", branch, access_token)
            packages = self._parse_lerna_config(content)
            return ("lerna", packages)

        # 5. npm/yarn workspaces (check package.json)
        if "package.json" in files:
            packages = await self._get_npm_workspace_packages(repo_full_name, branch, access_token, files)
            if packages:
                return ("npm-workspaces", packages)

        return (None, [])

    def _parse_pnpm_workspace(self, content: str) -> list[str]:
        """Parse pnpm-workspace.yaml to extract package globs."""
        try:
            import yaml

            data = yaml.safe_load(content)
            packages = data.get("packages", [])
            # Returns globs like ["packages/*", "apps/*"]
            return packages if isinstance(packages, list) else []
        except Exception:
            return []

    async def _get_npm_workspace_packages(
        self,
        repo_full_name: str,
        branch: str,
        access_token: str,
        files: list[str],
    ) -> list[str]:
        """Extract workspaces from package.json."""
        if "package.json" not in files:
            return []

        try:
            content = await github_service.get_file_content(repo_full_name, "package.json", branch, access_token)
            data = json.loads(content)
            workspaces = data.get("workspaces", [])

            # Can be array or object with "packages" key
            if isinstance(workspaces, dict):
                workspaces = workspaces.get("packages", [])

            return workspaces if isinstance(workspaces, list) else []
        except Exception:
            return []

    def _find_nx_projects(self, files: list[str]) -> list[str]:
        """Find Nx project directories by looking for project.json files."""
        projects = []
        for f in files:
            if f.endswith("/project.json") or f == "project.json":
                # Extract directory path
                dir_path = "/".join(f.split("/")[:-1]) or "."
                projects.append(dir_path)
        return projects

    def _parse_lerna_config(self, content: str) -> list[str]:
        """Parse lerna.json to extract package paths."""
        try:
            data = json.loads(content)
            packages = data.get("packages", ["packages/*"])
            return packages if isinstance(packages, list) else []
        except Exception:
            return ["packages/*"]

    async def _analyze_service_at_path(
        self,
        repo_full_name: str,
        branch: str,
        access_token: str,
        files: list[str],
        source_dir: str,
    ) -> DetectedService | None:
        """Analyze a service directory, handling Dockerfile presence.

        Args:
            repo_full_name: Full repository name
            branch: Branch name
            access_token: GitHub access token
            files: All files in repository
            source_dir: Directory to analyze

        Returns:
            DetectedService or None if not deployable
        """
        prefix = f"{source_dir}/" if source_dir != "." else ""

        # Check for Dockerfile first (takes precedence)
        dockerfile_path = f"{prefix}Dockerfile"
        dockerfile_lower = f"{prefix}dockerfile"

        if dockerfile_path in files or dockerfile_lower in files:
            actual_path = dockerfile_path if dockerfile_path in files else dockerfile_lower
            return await self._analyze_dockerfile_service(
                repo_full_name, branch, access_token, files, source_dir, actual_path
            )

        # Fall back to buildpack detection
        return await self._analyze_buildpack_service(repo_full_name, branch, access_token, files, source_dir)

    async def _analyze_dockerfile_service(
        self,
        repo_full_name: str,
        branch: str,
        access_token: str,
        files: list[str],
        source_dir: str,
        dockerfile_path: str,
    ) -> DetectedService:
        """Analyze a Dockerfile-based service."""
        try:
            content = await github_service.get_file_content(repo_full_name, dockerfile_path, branch, access_token)
        except Exception:
            content = ""

        # Parse Dockerfile for insights
        exposed_port = self._parse_dockerfile_expose(content)
        base_image = self._parse_dockerfile_from(content)

        # Infer project type from base image
        project_type = self._infer_type_from_base_image(base_image)

        # Extract env vars from Dockerfile
        detected_env_vars = self._parse_dockerfile_env_vars(content, dockerfile_path)

        return DetectedService(
            name=self._derive_service_name(source_dir),
            source_dir=source_dir,
            project_type=project_type,
            deployment_mode=DeploymentMode.DOCKERFILE,
            dockerfile_path=dockerfile_path,
            docker_context=source_dir,
            exposed_port=exposed_port or 8080,
            detected_env_vars=detected_env_vars,
        )

    async def _analyze_buildpack_service(
        self,
        repo_full_name: str,
        branch: str,
        access_token: str,
        files: list[str],
        source_dir: str,
    ) -> DetectedService | None:
        """Analyze a buildpack-based service (Node.js, Python, Go, etc.)."""
        prefix = f"{source_dir}/" if source_dir != "." else ""

        # Detect project type at this path
        project_type = await self._detect_project_type_at_path(repo_full_name, branch, access_token, files, source_dir)

        if project_type == ProjectType.UNKNOWN:
            return None

        # Get framework and build configuration
        framework = None
        build_command = None
        start_command = None
        output_directory = None
        is_static = False

        # Check for package.json at this path
        package_json_path = f"{prefix}package.json"
        if package_json_path in files:
            try:
                content = await github_service.get_file_content(repo_full_name, package_json_path, branch, access_token)
                pkg = json.loads(content)

                # Detect framework version
                all_deps = {**pkg.get("dependencies", {}), **pkg.get("devDependencies", {})}
                framework = self._detect_framework(project_type, all_deps)

                # Get build/start commands
                scripts = pkg.get("scripts", {})
                if "build" in scripts:
                    build_command = "npm run build"
                if "start" in scripts:
                    start_command = "npm start"

            except Exception:
                pass

        # Set output directory based on project type
        output_directory = self.OUTPUT_DIRECTORIES.get(project_type)

        # Determine if static
        is_static = project_type in [
            ProjectType.STATIC,
            ProjectType.ASTRO,
            ProjectType.REACT,
            ProjectType.VUE,
        ]

        # Extract environment variables
        detected_env_vars = await self._extract_service_env_vars(
            repo_full_name, branch, access_token, files, source_dir
        )

        return DetectedService(
            name=self._derive_service_name(source_dir),
            source_dir=source_dir,
            project_type=project_type,
            framework=framework,
            build_command=build_command,
            start_command=start_command,
            output_directory=output_directory,
            deployment_mode=DeploymentMode.BUILDPACK,
            detected_env_vars=detected_env_vars,
            is_static=is_static,
        )

    async def _detect_project_type_at_path(
        self,
        repo_full_name: str,
        branch: str,
        access_token: str,
        files: list[str],
        source_dir: str,
    ) -> ProjectType:
        """Detect project type for a specific directory."""
        prefix = f"{source_dir}/" if source_dir != "." else ""

        # Check config files relative to source_dir
        for config_file, project_type in self.PROJECT_DETECTION_FILES.items():
            if f"{prefix}{config_file}" in files:
                return project_type

        # Check package.json at this path
        package_json_path = f"{prefix}package.json"
        if package_json_path in files:
            try:
                content = await github_service.get_file_content(repo_full_name, package_json_path, branch, access_token)
                package_json = json.loads(content)
                all_deps = {
                    **package_json.get("dependencies", {}),
                    **package_json.get("devDependencies", {}),
                }

                for dep, project_type in self.DEPENDENCY_INDICATORS.items():
                    if dep in all_deps:
                        return project_type

                # Default to NODE if has package.json but no known framework
                return ProjectType.NODE
            except Exception:
                pass

        # Check for Python projects
        if f"{prefix}requirements.txt" in files or f"{prefix}pyproject.toml" in files:
            return ProjectType.PYTHON

        # Check for Go projects
        if f"{prefix}go.mod" in files:
            return ProjectType.GO

        # Check for Rust projects
        if f"{prefix}Cargo.toml" in files:
            return ProjectType.RUST

        # Check for static site
        if f"{prefix}index.html" in files:
            return ProjectType.STATIC

        return ProjectType.UNKNOWN

    def _detect_framework(
        self,
        project_type: ProjectType,
        deps: dict[str, str],
    ) -> str | None:
        """Detect framework name with version."""
        framework_packages = {
            ProjectType.NEXTJS: "next",
            ProjectType.NUXT: "nuxt",
            ProjectType.REMIX: "@remix-run/react",
            ProjectType.ASTRO: "astro",
            ProjectType.SVELTEKIT: "@sveltejs/kit",
            ProjectType.GATSBY: "gatsby",
            ProjectType.REACT: "react",
            ProjectType.VUE: "vue",
        }

        package_name = framework_packages.get(project_type)
        if not package_name or package_name not in deps:
            return None

        version = deps[package_name].lstrip("^~")

        framework_names = {
            "next": "Next.js",
            "nuxt": "Nuxt",
            "@remix-run/react": "Remix",
            "astro": "Astro",
            "@sveltejs/kit": "SvelteKit",
            "gatsby": "Gatsby",
            "react": "React",
            "vue": "Vue",
        }

        name = framework_names.get(package_name, package_name)
        return f"{name} {version}"

    def _derive_service_name(self, source_dir: str) -> str:
        """Derive a service name from the source directory."""
        if source_dir == ".":
            return "main"

        # Get last part of path
        name = source_dir.split("/")[-1]

        # Clean up common prefixes
        if name.startswith("app-"):
            name = name[4:]
        elif name.startswith("@"):
            # Handle scoped packages like @org/app-name
            name = name.split("/")[-1] if "/" in name else name[1:]

        return name or "service"

    def _parse_dockerfile_expose(self, content: str) -> int | None:
        """Extract EXPOSE port from Dockerfile."""
        match = re.search(r"^EXPOSE\s+(\d+)", content, re.MULTILINE)
        return int(match.group(1)) if match else None

    def _parse_dockerfile_from(self, content: str) -> str:
        """Extract base image from Dockerfile FROM instruction."""
        match = re.search(r"^FROM\s+([^\s]+)", content, re.MULTILINE)
        return match.group(1) if match else ""

    def _infer_type_from_base_image(self, base_image: str) -> ProjectType:
        """Infer project type from Docker base image."""
        base_lower = base_image.lower()

        if "node" in base_lower:
            return ProjectType.NODE
        elif "python" in base_lower:
            return ProjectType.PYTHON
        elif "golang" in base_lower or "go:" in base_lower:
            return ProjectType.GO
        elif "rust" in base_lower:
            return ProjectType.RUST
        else:
            return ProjectType.DOCKER

    def _parse_dockerfile_env_vars(
        self,
        content: str,
        dockerfile_path: str,
    ) -> list[DetectedEnvVar]:
        """Extract ENV and ARG from Dockerfile, deduplicating by key.

        If a variable is defined both as ARG and ENV, we keep the ENV version
        since that's the runtime-relevant declaration.
        """
        # Use dict to deduplicate by key, ENV takes precedence over ARG
        env_vars_dict: dict[str, DetectedEnvVar] = {}

        for line_num, line in enumerate(content.splitlines(), 1):
            stripped = line.strip()

            # ENV VAR_NAME=value or ENV VAR_NAME value
            if stripped.startswith("ENV "):
                parts = stripped[4:].split("=", 1)
                key = parts[0].strip()
                default = parts[1].strip().strip("\"'") if len(parts) > 1 else None

                # ENV always overwrites ARG (runtime takes precedence)
                env_vars_dict[key] = DetectedEnvVar(
                    key=key,
                    default_value=default,
                    source_file=dockerfile_path,
                    source_line=line_num,
                    classification=EnvVarClassification.CONFIG,
                )

            # ARG VAR_NAME=default
            elif stripped.startswith("ARG "):
                parts = stripped[4:].split("=", 1)
                key = parts[0].strip()
                default = parts[1].strip().strip("\"'") if len(parts) > 1 else None

                # Only add ARG if not already defined (ENV takes precedence)
                if key not in env_vars_dict:
                    env_vars_dict[key] = DetectedEnvVar(
                        key=key,
                        default_value=default,
                        source_file=dockerfile_path,
                        source_line=line_num,
                        classification=EnvVarClassification.CONFIG,  # ARGs are build-time
                        is_required=default is None,
                    )

        return list(env_vars_dict.values())

    async def _extract_service_env_vars(
        self,
        repo_full_name: str,
        branch: str,
        access_token: str,
        files: list[str],
        source_dir: str,
    ) -> list[DetectedEnvVar]:
        """Extract environment variables for a specific service directory.

        Only reads documented env files (.env.example, .env.template, etc.)
        Does NOT scan source code - user provides actual values.

        Args:
            repo_full_name: Full repository name
            branch: Branch name
            access_token: GitHub access token
            files: All files in repository
            source_dir: Service directory to check

        Returns:
            List of DetectedEnvVar objects from .env.example files
        """
        prefix = f"{source_dir}/" if source_dir != "." else ""
        env_vars: list[DetectedEnvVar] = []

        # Only check example/template files (the documented contract)
        example_files = [
            ".env.example",
            ".env.template",
            ".env.sample",
        ]

        for env_pattern in example_files:
            env_file = f"{prefix}{env_pattern}"
            if env_file in files:
                try:
                    content = await github_service.get_file_content(repo_full_name, env_file, branch, access_token)
                    env_vars = self._parse_env_file_with_details(content, env_file)
                    break  # Found one, that's enough
                except Exception:
                    pass

        return env_vars

    def _parse_env_file_with_details(
        self,
        content: str,
        source_file: str,
    ) -> list[DetectedEnvVar]:
        """Parse a .env file and return DetectedEnvVar objects with source info.

        Args:
            content: The .env file content
            source_file: Path to the source file for tracking

        Returns:
            List of DetectedEnvVar objects
        """
        env_vars: list[DetectedEnvVar] = []

        for line_num, line in enumerate(content.split("\n"), 1):
            line = line.strip()

            # Skip empty lines and comments
            if not line or line.startswith("#"):
                continue

            # Handle 'export VAR=value' style
            if line.startswith("export "):
                line = line[7:].strip()

            # Must have = sign
            if "=" not in line:
                continue

            # Extract variable name and default value
            parts = line.split("=", 1)
            key = parts[0].strip()
            default = parts[1].strip().strip("\"'") if len(parts) > 1 and parts[1].strip() else None

            # Validate it looks like an env var name
            if key and self._looks_like_env_var(key):
                env_vars.append(
                    DetectedEnvVar(
                        key=key,
                        default_value=default,
                        source_file=source_file,
                        source_line=line_num,
                        classification=EnvVarClassification.CONFIG,
                        is_required=default is None or default == "",
                    )
                )

        return env_vars

    async def _extract_root_env_vars(
        self,
        repo_full_name: str,
        branch: str,
        access_token: str,
        files: list[str],
    ) -> list[DetectedEnvVar]:
        """Extract shared environment variables from root .env.example."""
        return await self._extract_service_env_vars(repo_full_name, branch, access_token, files, ".")

    async def _detect_project_type(
        self,
        repo_full_name: str,
        branch: str,
        access_token: str,
        files: list[str],
    ) -> ProjectType:
        """Detect the project type from repository files.

        Args:
            repo_full_name: Full repository name
            branch: Branch name
            access_token: GitHub access token
            files: List of files in repository

        Returns:
            Detected project type
        """
        # Check for config files first
        for config_file, project_type in self.PROJECT_DETECTION_FILES.items():
            if config_file in files:
                return project_type

        # Fall back to package.json dependencies
        if "package.json" in files:
            try:
                content = await github_service.get_file_content(repo_full_name, "package.json", branch, access_token)
                package_json = json.loads(content)
                all_deps = {
                    **package_json.get("dependencies", {}),
                    **package_json.get("devDependencies", {}),
                }

                for dep, project_type in self.DEPENDENCY_INDICATORS.items():
                    if dep in all_deps:
                        return project_type
            except Exception:
                pass

        # Check for Python projects
        if "requirements.txt" in files or "pyproject.toml" in files:
            return ProjectType.PYTHON

        # Check for Go projects
        if "go.mod" in files:
            return ProjectType.GO

        # Check for Rust projects
        if "Cargo.toml" in files:
            return ProjectType.RUST

        # Default to static site
        if "index.html" in files:
            return ProjectType.STATIC

        return ProjectType.UNKNOWN

    async def _get_package_json(
        self,
        repo_full_name: str,
        branch: str,
        access_token: str,
        files: list[str],
    ) -> dict[str, Any]:
        """Get and parse package.json.

        Args:
            repo_full_name: Full repository name
            branch: Branch name
            access_token: GitHub access token
            files: List of files in repository

        Returns:
            Parsed package.json or empty dict
        """
        if "package.json" not in files:
            return {}

        try:
            content = await github_service.get_file_content(repo_full_name, "package.json", branch, access_token)
            return json.loads(content)
        except Exception:
            return {}

    def _detect_package_manager(self, files: list[str]) -> PackageManager:
        """Detect package manager from lock files.

        Args:
            files: List of files in repository

        Returns:
            Detected package manager
        """
        if "bun.lockb" in files or "bun.lock" in files:
            return PackageManager.BUN
        elif "pnpm-lock.yaml" in files:
            return PackageManager.PNPM
        elif "yarn.lock" in files:
            return PackageManager.YARN
        else:
            return PackageManager.NPM

    async def _extract_env_vars(
        self,
        repo_full_name: str,
        branch: str,
        access_token: str,
        files: list[str],
    ) -> list[str]:
        """Extract environment variable names from .env.example files.

        Only reads documented env files (.env.example, .env.template, etc.)
        Does NOT scan source code - user provides actual values.

        Args:
            repo_full_name: Full repository name
            branch: Branch name
            access_token: GitHub access token
            files: List of files in repository

        Returns:
            List of detected environment variable names
        """
        env_vars: set[str] = set()

        # Only check example/template files (the documented contract)
        example_files = [
            ".env.example",
            ".env.template",
            ".env.sample",
        ]

        for env_file in example_files:
            if env_file in files:
                try:
                    content = await github_service.get_file_content(repo_full_name, env_file, branch, access_token)
                    parsed_vars = self._parse_env_file(content)
                    env_vars.update(parsed_vars)
                    break  # Found one, that's enough
                except Exception:
                    pass

        return sorted(env_vars)

    def _parse_env_file(self, content: str) -> set[str]:
        """Parse a .env file and extract variable names.

        Handles standard .env format:
        - VAR_NAME=value
        - VAR_NAME="quoted value"
        - VAR_NAME='single quoted'
        - # comments are ignored
        - Empty lines are ignored
        - export VAR_NAME=value (bash style)

        Args:
            content: The .env file content

        Returns:
            Set of environment variable names found
        """
        env_vars: set[str] = set()

        for line in content.split("\n"):
            line = line.strip()

            # Skip empty lines and comments
            if not line or line.startswith("#"):
                continue

            # Handle 'export VAR=value' style
            if line.startswith("export "):
                line = line[7:].strip()

            # Must have = sign
            if "=" not in line:
                continue

            # Extract variable name (before the =)
            var_name = line.split("=", 1)[0].strip()

            # Validate it looks like an env var name
            if var_name and self._looks_like_env_var(var_name):
                env_vars.add(var_name)

        return env_vars

    def _looks_like_env_var(self, name: str) -> bool:
        """Check if a name looks like an environment variable.

        Environment variables MUST follow UPPER_SNAKE_CASE convention.
        This filters out camelCase, lowercase, mixed-case, and other patterns
        that are likely code variables or function arguments.

        Valid examples: DATABASE_URL, API_KEY, NEXT_PUBLIC_API_URL, VITE_APP_TITLE
        Invalid examples: databaseUrl, apiKey, Database_Url, token, callback

        Args:
            name: The variable name to check

        Returns:
            True if it looks like an env var, False otherwise
        """
        # Must be at least 2 characters
        if len(name) < 2:
            return False

        # Check for camelCase pattern (lowercase followed by uppercase)
        # e.g., getUserById, apiKey, databaseUrl
        if re.search(r"[a-z][A-Z]", name):
            return False

        # All lowercase (with or without underscores) is likely a code variable
        # e.g., apikey, database, config, api_key, database_url
        if name.islower():
            return False

        # Environment variables should be UPPER_SNAKE_CASE
        # Reject mixed-case patterns like Database_URL, Api_Key
        # The only valid patterns are:
        # 1. All uppercase with underscores: DATABASE_URL, API_KEY
        # 2. All uppercase without underscores: TOKEN, DEBUG
        return name.isupper()

    def _get_build_command(
        self,
        project_type: ProjectType,
        package_json: dict[str, Any],
    ) -> str | None:
        """Get the build command for the project.

        Args:
            project_type: Detected project type
            package_json: Parsed package.json

        Returns:
            Build command or None
        """
        scripts = package_json.get("scripts", {})

        # Check for common build script names
        if "build" in scripts:
            return "npm run build"
        elif "build:production" in scripts:
            return "npm run build:production"

        # Default build commands by framework
        default_commands = {
            ProjectType.NEXTJS: "npm run build",
            ProjectType.NUXT: "npm run build",
            ProjectType.REMIX: "npm run build",
            ProjectType.ASTRO: "npm run build",
            ProjectType.SVELTEKIT: "npm run build",
            ProjectType.GATSBY: "npm run build",
            ProjectType.REACT: "npm run build",
            ProjectType.VUE: "npm run build",
        }

        return default_commands.get(project_type)

    def _check_for_database(
        self,
        package_json: dict[str, Any],
        env_vars: list[str],
    ) -> bool:
        """Check if project uses a database.

        Args:
            package_json: Parsed package.json
            env_vars: List of detected environment variables

        Returns:
            True if database usage is detected
        """
        # Check dependencies
        db_packages = [
            "prisma",
            "@prisma/client",
            "drizzle-orm",
            "pg",
            "mysql2",
            "mongoose",
            "mongodb",
            "typeorm",
            "knex",
            "sequelize",
            "redis",
            "@vercel/postgres",
            "@planetscale/database",
        ]

        all_deps = {
            **package_json.get("dependencies", {}),
            **package_json.get("devDependencies", {}),
        }

        for pkg in db_packages:
            if pkg in all_deps:
                return True

        # Check environment variables
        db_env_patterns = [
            "DATABASE_URL",
            "DB_HOST",
            "POSTGRES_",
            "MYSQL_",
            "MONGODB_",
            "REDIS_",
        ]

        for var in env_vars:
            for pattern in db_env_patterns:
                if pattern in var.upper():
                    return True

        return False

    def _extract_node_version(self, package_json: dict[str, Any]) -> str | None:
        """Extract Node.js version requirement.

        Args:
            package_json: Parsed package.json

        Returns:
            Node version or None
        """
        engines = package_json.get("engines", {})
        node_version = engines.get("node")

        if node_version:
            # Extract major version from range
            match = re.search(r"(\d+)", node_version)
            if match:
                return match.group(1)

        # Default to LTS
        return "20"

    def _extract_framework_version(
        self,
        project_type: ProjectType,
        package_json: dict[str, Any],
    ) -> str | None:
        """Extract framework version.

        Args:
            project_type: Detected project type
            package_json: Parsed package.json

        Returns:
            Framework version or None
        """
        framework_packages = {
            ProjectType.NEXTJS: "next",
            ProjectType.NUXT: "nuxt",
            ProjectType.REMIX: "@remix-run/react",
            ProjectType.ASTRO: "astro",
            ProjectType.SVELTEKIT: "@sveltejs/kit",
            ProjectType.GATSBY: "gatsby",
            ProjectType.REACT: "react",
            ProjectType.VUE: "vue",
        }

        package_name = framework_packages.get(project_type)
        if not package_name:
            return None

        all_deps = {
            **package_json.get("dependencies", {}),
            **package_json.get("devDependencies", {}),
        }

        version = all_deps.get(package_name)
        if version:
            # Remove version prefixes
            return version.lstrip("^~")

        return None


# Singleton instance
analysis_service = AnalysisService()
