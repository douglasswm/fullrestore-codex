"""
ASCII diagram renderer.
T072 [US1] - Renders infrastructure diagrams in ASCII format.
"""

from __future__ import annotations

from enum import Enum
from typing import Any, ClassVar

from src.models.cloud_provider import CloudProvider
from src.models.deployment_intent import DeploymentIntent, DeploymentTarget
from src.models.project_type import ProjectType


class DiagramStyle(str, Enum):
    """Diagram rendering styles."""

    MINIMAL = "minimal"
    STANDARD = "standard"
    DETAILED = "detailed"


# Default build commands by project type
DEFAULT_BUILD_COMMANDS: dict[ProjectType, str] = {
    ProjectType.NEXTJS: "npm run build",
    ProjectType.NUXT: "npm run build",
    ProjectType.REMIX: "npm run build",
    ProjectType.ASTRO: "npm run build",
    ProjectType.SVELTEKIT: "npm run build",
    ProjectType.GATSBY: "npm run build",
    ProjectType.REACT: "npm run build",
    ProjectType.VUE: "npm run build",
    ProjectType.STATIC: "npm run build",
    ProjectType.NODE: "npm run build",
    ProjectType.NODE_API: "npm run build",
    ProjectType.PYTHON: "pip install -r requirements.txt",
    ProjectType.PYTHON_API: "pip install -r requirements.txt",
    ProjectType.GO: "go build -o app",
    ProjectType.GO_API: "go build -o app",
    ProjectType.RUST: "cargo build --release",
    ProjectType.DOCKER: "docker build .",
    ProjectType.UNKNOWN: "npm run build",
}


class ASCIIRenderer:
    """Renders infrastructure diagrams in ASCII format."""

    # Box drawing characters
    BOX_CHARS: ClassVar[dict[str, str]] = {
        "tl": "┌",  # top-left
        "tr": "┐",  # top-right
        "bl": "└",  # bottom-left
        "br": "┘",  # bottom-right
        "h": "─",  # horizontal
        "v": "│",  # vertical
        "arrow_r": "▶",
        "arrow_l": "◀",
        "arrow_d": "▼",
        "arrow_u": "▲",
    }

    # Provider-specific components
    PROVIDER_COMPONENTS: ClassVar[dict[CloudProvider, dict[str, str]]] = {
        CloudProvider.DIGITALOCEAN: {
            "edge": "DO CDN",
            "compute": "App Platform",
            "database": "Managed DB",
            "storage": "Spaces",
            "loadbalancer": "Load Balancer",
            "cache": "Redis/Valkey",
        },
        CloudProvider.CLOUDFLARE: {
            "edge": "Cloudflare CDN",
            "compute": "Workers/Pages",
            "database": "D1/KV",
            "storage": "R2",
            "loadbalancer": "Load Balancer",
            "cache": "KV Store",
        },
        CloudProvider.AWS: {
            "edge": "CloudFront",
            "compute": "App Runner",
            "database": "RDS",
            "storage": "S3",
            "loadbalancer": "ALB",
            "cache": "ElastiCache",
        },
    }

    # Target-specific compute display names
    TARGET_COMPUTE_NAMES: ClassVar[dict[tuple[CloudProvider, DeploymentTarget], str]] = {
        (CloudProvider.DIGITALOCEAN, DeploymentTarget.APP_PLATFORM): "App Platform (managed PaaS)",
        (CloudProvider.DIGITALOCEAN, DeploymentTarget.DROPLET): "Droplet + Docker",
        (CloudProvider.DIGITALOCEAN, DeploymentTarget.KUBERNETES): "DOKS Kubernetes",
        (CloudProvider.CLOUDFLARE, DeploymentTarget.APP_PLATFORM): "Workers/Pages",
        (CloudProvider.AWS, DeploymentTarget.APP_PLATFORM): "App Runner",
    }

    # Database engine display names
    DATABASE_ENGINES: ClassVar[dict[str, str]] = {
        "pg": "PostgreSQL",
        "mysql": "MySQL",
        "redis": "Redis",
        "mongodb": "MongoDB",
        "kafka": "Kafka",
        "opensearch": "OpenSearch",
        "valkey": "Valkey",
    }

    def render(
        self,
        intent: DeploymentIntent,
        resources: list[dict[str, Any]] | None = None,
        style: DiagramStyle = DiagramStyle.STANDARD,
        width: int = 60,
    ) -> str:
        """Render deployment intent as ASCII diagram.

        Args:
            intent: Deployment intent
            resources: Optional list of infrastructure resources (databases, LBs, etc.)
            style: Diagram style
            width: Diagram width

        Returns:
            ASCII diagram string
        """
        # Normalize resources to dicts for easier handling
        normalized_resources = self._normalize_resources(resources)

        if style == DiagramStyle.MINIMAL:
            return self._render_minimal(intent, width)
        elif style == DiagramStyle.DETAILED:
            return self._render_detailed(intent, normalized_resources, width)
        else:
            return self._render_standard(intent, normalized_resources, width)

    def _normalize_resources(self, resources: list[Any] | None) -> list[dict[str, Any]]:
        """Normalize resources to a list of dicts."""
        if not resources:
            return []

        normalized = []
        for r in resources:
            if hasattr(r, "model_dump"):
                normalized.append(r.model_dump())
            elif isinstance(r, dict):
                normalized.append(r)
        return normalized

    def _get_resources_by_type(self, resources: list[dict[str, Any]], *types: str) -> list[dict[str, Any]]:
        """Filter resources by type(s)."""
        return [r for r in resources if r.get("type") in types]

    def _render_minimal(self, intent: DeploymentIntent, _width: int) -> str:
        """Render minimal diagram."""
        provider = intent.cloud_provider.value.upper()
        project = intent.project_type.value

        return f"""
Users → CDN → [{project}] on {provider}
Region: {intent.region}
"""

    def _render_standard(
        self,
        intent: DeploymentIntent,
        resources: list[dict[str, Any]],
        width: int,
    ) -> str:
        """Render standard diagram with resource awareness."""
        provider = intent.cloud_provider.value.upper()
        project = intent.project_type.value.upper()
        region = intent.region

        components = self.PROVIDER_COMPONENTS.get(
            intent.cloud_provider,
            self.PROVIDER_COMPONENTS[CloudProvider.DIGITALOCEAN],
        )

        # Get target-specific compute name (deployment_target aware)
        compute_name = self.TARGET_COMPUTE_NAMES.get(
            (intent.cloud_provider, intent.deployment_target),
            components.get("compute", "Compute"),
        )

        # Check for resources
        databases = self._get_resources_by_type(resources, "database")
        load_balancers = self._get_resources_by_type(resources, "load_balancer")
        caches = self._get_resources_by_type(resources, "redis", "valkey", "cache")

        header = self._center_text(f"{provider} DEPLOYMENT", width - 4)

        diagram = f"""
{self._box_top(width)}
{self._box_text(header, width)}
{self._box_separator(width)}
{self._box_empty(width)}
{self._box_text("    ┌─────────┐         ┌──────────────────────────┐", width)}
{self._box_text("    │  Users  │────────▶│      " + components["edge"].ljust(20) + "│", width)}
{self._box_text("    └─────────┘         └──────────────────────────┘", width)}
{self._box_text("                                    │", width)}
{self._box_text("                                    ▼", width)}
"""

        # Add load balancer if present
        if load_balancers:
            lb = load_balancers[0]
            lb_name = lb.get("name", "Load Balancer")[:20]
            diagram += f"""
{self._box_text("                        ┌──────────────────────────┐", width)}
{self._box_text("                        │   " + lb_name.center(20) + "   │", width)}
{self._box_text("                        └──────────────────────────┘", width)}
{self._box_text("                                    │", width)}
{self._box_text("                                    ▼", width)}
"""

        # Compute layer
        diagram += f"""
{self._box_text("                        ┌──────────────────────────┐", width)}
{self._box_text("                        │   " + project.center(20) + "   │", width)}
{self._box_text("                        │   " + compute_name.center(20) + "   │", width)}
{self._box_text("                        │   Region: " + region.center(13) + " │", width)}
{self._box_text("                        └──────────────────────────┘", width)}
"""

        # Add database connections if present
        if databases or caches:
            diagram += f"""
{self._box_text("                                    │", width)}
"""
            # Show database(s)
            for db in databases[:2]:  # Max 2 for space
                db_spec = db.get("spec", {})
                engine = db_spec.get("engine", "database")
                engine_name = self.DATABASE_ENGINES.get(engine, engine.upper())[:15]
                db_name = db.get("name", "Database")[:15]
                diagram += f"""
{self._box_text("                                    ▼", width)}
{self._box_text("                        ┌──────────────────────────┐", width)}
{self._box_text("                        │   " + f"{db_name} ({engine_name})".center(20) + "   │", width)}
{self._box_text("                        └──────────────────────────┘", width)}
"""

            # Show cache(s)
            for cache in caches[:1]:  # Max 1 for space
                cache_name = cache.get("name", "Cache")[:20]
                diagram += f"""
{self._box_text("                                    ▼", width)}
{self._box_text("                        ┌──────────────────────────┐", width)}
{self._box_text("                        │   " + cache_name.center(20) + "   │", width)}
{self._box_text("                        └──────────────────────────┘", width)}
"""

        diagram += f"""
{self._box_empty(width)}
{self._box_bottom(width)}
"""
        return diagram.strip()

    def _render_detailed(
        self,
        intent: DeploymentIntent,
        resources: list[dict[str, Any]],
        width: int,
    ) -> str:
        """Render detailed diagram with all components."""
        provider = intent.cloud_provider.value.upper()
        project = intent.project_type.value.upper()
        region = intent.region
        tier = intent.scaling_tier.value.upper()

        components = self.PROVIDER_COMPONENTS.get(
            intent.cloud_provider,
            self.PROVIDER_COMPONENTS[CloudProvider.DIGITALOCEAN],
        )

        # Get scaling info
        instances = self._get_scaling_display(intent)
        cpu, memory = self._get_resource_display(intent)

        # Get resources by type
        databases = self._get_resources_by_type(resources, "database")
        load_balancers = self._get_resources_by_type(resources, "load_balancer")
        caches = self._get_resources_by_type(resources, "redis", "valkey", "cache")
        storage = self._get_resources_by_type(resources, "spaces_bucket", "block_volume")

        # Get build command (project-type aware)
        build_cmd = intent.build_command or DEFAULT_BUILD_COMMANDS.get(intent.project_type, "npm run build")

        # Build diagram sections
        diagram = self._render_detailed_header(provider, tier, components["edge"], width)
        diagram += self._render_load_balancer_section(load_balancers, width)
        diagram += self._render_compute_section(project, components["compute"], region, instances, cpu, memory, width)
        diagram += self._render_data_layer_section(databases, caches, width)
        diagram += self._render_storage_section(storage, width)
        diagram += self._render_detailed_footer(intent, build_cmd, width)

        return diagram.strip()

    def _get_scaling_display(self, intent: DeploymentIntent) -> str:
        """Get scaling display string."""
        scaling = intent.scaling
        if not scaling:
            return "1"
        if scaling.auto_scale:
            return f"{scaling.min_instances}-{scaling.max_instances} (auto)"
        return str(scaling.min_instances)

    def _get_resource_display(self, intent: DeploymentIntent) -> tuple[str, str]:
        """Get CPU and memory display strings."""
        res = intent.resources
        cpu = res.cpu if res else "1 vCPU"
        memory = res.memory if res else "512 MB"
        return cpu, memory

    def _render_detailed_header(self, provider: str, tier: str, edge: str, width: int) -> str:
        """Render detailed diagram header section."""
        header = self._center_text(f"{provider} DEPLOYMENT - {tier}", width - 4)
        return f"""
{self._box_top(width)}
{self._box_text(header, width)}
{self._box_separator(width)}
{self._box_empty(width)}
{self._box_text("    ┌──────────────────────────────────────────────────┐", width)}
{self._box_text("    │                   INTERNET                       │", width)}
{self._box_text("    └──────────────────────────────────────────────────┘", width)}
{self._box_text("                            │", width)}
{self._box_text("                            ▼", width)}
{self._box_text("    ┌──────────────────────────────────────────────────┐", width)}
{self._box_text("    │   " + edge.center(48) + "   │", width)}
{self._box_text("    │   HTTPS / SSL Termination / Caching             │", width)}
{self._box_text("    └──────────────────────────────────────────────────┘", width)}
{self._box_text("                            │", width)}
{self._box_text("                            ▼", width)}
"""

    def _render_load_balancer_section(self, load_balancers: list[dict[str, Any]], width: int) -> str:
        """Render load balancer section if present."""
        if not load_balancers:
            return ""
        lb = load_balancers[0]
        lb_spec = lb.get("spec", {})
        lb_size = lb_spec.get("size", "lb-small")
        return f"""
{self._box_text("    ┌──────────────────────────────────────────────────┐", width)}
{self._box_text("    │   " + "Load Balancer".center(48) + "   │", width)}
{self._box_text("    │   Size: " + lb_size.ljust(42) + " │", width)}
{self._box_text("    └──────────────────────────────────────────────────┘", width)}
{self._box_text("                            │", width)}
{self._box_text("                            ▼", width)}
"""

    def _render_compute_section(
        self, project: str, compute: str, region: str, instances: str, cpu: str, memory: str, width: int
    ) -> str:
        """Render compute layer section."""
        return f"""
{self._box_text("    ┌──────────────────────────────────────────────────┐", width)}
{self._box_text("    │   " + (project + " - " + compute).center(48) + "   │", width)}
{self._box_text("    │   ──────────────────────────────────────────── │", width)}
{self._box_text("    │   Region: " + region.ljust(10) + " │ Instances: " + instances.ljust(15) + " │", width)}
{self._box_text("    │   CPU: " + cpu.ljust(13) + " │ Memory: " + memory.ljust(15) + "    │", width)}
{self._box_text("    └──────────────────────────────────────────────────┘", width)}
"""

    def _render_data_layer_section(
        self, databases: list[dict[str, Any]], caches: list[dict[str, Any]], width: int
    ) -> str:
        """Render data layer section with databases and caches."""
        if not databases and not caches:
            return ""

        section = f"""
{self._box_text("                            │", width)}
{self._box_text("                            ▼", width)}
{self._box_text("    ┌──────────────────────────────────────────────────┐", width)}
{self._box_text("    │                   DATA LAYER                     │", width)}
{self._box_text("    │   ──────────────────────────────────────────── │", width)}
"""
        # Add databases
        for db in databases[:3]:
            db_spec = db.get("spec", {})
            engine = db_spec.get("engine", "pg")
            engine_name = self.DATABASE_ENGINES.get(engine, engine)
            size = db_spec.get("size", "db-s-1vcpu-1gb")
            db_name = db.get("name", "database")[:20]
            cost = db.get("monthly_cost_usd", 0)
            section += f"""
{self._box_text(f"    │   {db_name}: {engine_name} ({size}) ${cost:.0f}/mo".ljust(52) + " │", width)}
"""
        # Add caches
        for cache in caches[:2]:
            cache_spec = cache.get("spec", {})
            cache_type = cache_spec.get("engine", "redis")
            cache_name = cache.get("name", "cache")[:20]
            cost = cache.get("monthly_cost_usd", 0)
            section += f"""
{self._box_text(f"    │   {cache_name}: {cache_type.upper()} ${cost:.0f}/mo".ljust(52) + " │", width)}
"""
        section += f"""
{self._box_text("    └──────────────────────────────────────────────────┘", width)}
"""
        return section

    def _render_storage_section(self, storage: list[dict[str, Any]], width: int) -> str:
        """Render storage layer section."""
        if not storage:
            return ""

        section = f"""
{self._box_text("                            │", width)}
{self._box_text("                            ▼", width)}
{self._box_text("    ┌──────────────────────────────────────────────────┐", width)}
{self._box_text("    │                   STORAGE                        │", width)}
"""
        for s in storage[:2]:
            s_type = s.get("type", "storage")
            s_name = s.get("name", "storage")[:25]
            cost = s.get("monthly_cost_usd", 0)
            type_label = "Spaces" if s_type == "spaces_bucket" else "Volume"
            section += f"""
{self._box_text(f"    │   {s_name}: {type_label} ${cost:.0f}/mo".ljust(52) + " │", width)}
"""
        section += f"""
{self._box_text("    └──────────────────────────────────────────────────┘", width)}
"""
        return section

    def _render_detailed_footer(self, intent: DeploymentIntent, build_cmd: str, width: int) -> str:
        """Render detailed diagram footer."""
        return f"""
{self._box_empty(width)}
{self._box_separator(width)}
{self._box_text("  Environment Variables: " + str(len(intent.environment_variables or [])), width)}
{self._box_text("  Build: " + self._truncate_with_ellipsis(build_cmd, 45), width)}
{self._box_bottom(width)}
"""

    def _truncate_with_ellipsis(self, text: str, max_length: int) -> str:
        """Truncate text with ellipsis if too long."""
        if len(text) <= max_length:
            return text
        return text[: max_length - 3] + "..."

    def _box_top(self, width: int) -> str:
        """Generate box top line."""
        return self.BOX_CHARS["tl"] + self.BOX_CHARS["h"] * (width - 2) + self.BOX_CHARS["tr"]

    def _box_bottom(self, width: int) -> str:
        """Generate box bottom line."""
        return self.BOX_CHARS["bl"] + self.BOX_CHARS["h"] * (width - 2) + self.BOX_CHARS["br"]

    def _box_separator(self, width: int) -> str:
        """Generate box separator line."""
        return "├" + self.BOX_CHARS["h"] * (width - 2) + "┤"

    def _box_empty(self, width: int) -> str:
        """Generate empty box line."""
        return self.BOX_CHARS["v"] + " " * (width - 2) + self.BOX_CHARS["v"]

    def _box_text(self, text: str, width: int) -> str:
        """Generate box line with text."""
        text = text[: width - 4]  # Truncate if too long
        padding = width - 4 - len(text)
        return self.BOX_CHARS["v"] + " " + text + " " * padding + " " + self.BOX_CHARS["v"]

    def _center_text(self, text: str, width: int) -> str:
        """Center text within width."""
        return text.center(width)


# Singleton instance
ascii_renderer = ASCIIRenderer()
