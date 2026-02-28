"""Service Dependency Resolver for Multi-Service Deployments.

Resolves deployment order for services in a monorepo based on
inter-service dependencies. Uses topological sort to determine
which services should be deployed first.

Example:
    - postgres (database) - no dependencies, deploy first
    - api (backend) - depends on postgres, deploy second
    - web (frontend) - depends on api, deploy third

Usage:
    resolver = ServiceDependencyResolver()
    ordered_tiers = resolver.resolve_deployment_order(services)
    # Returns: [["postgres"], ["api"], ["web"]]
    # Each tier can be deployed in parallel
"""

from typing import Any

from pydantic import BaseModel, Field

from src.models.deployment_intent import DetectedService
from src.models.project_type import ProjectType


class CircularDependencyError(Exception):
    """Raised when circular dependencies are detected between services."""

    def __init__(self, cycle: list[str]):
        self.cycle = cycle
        super().__init__(f"Circular dependency detected: {' -> '.join(cycle)}")


class ServiceDependency(BaseModel):
    """Represents a dependency between services."""

    from_service: str = Field(..., description="Service that has the dependency")
    to_service: str = Field(..., description="Service being depended on")
    dependency_type: str = Field(
        default="env_ref",
        description="Type of dependency (env_ref, port_ref, explicit)",
    )


class DependencyResolution(BaseModel):
    """Result of dependency resolution."""

    tiers: list[list[str]] = Field(
        default_factory=list,
        description="Services grouped by deployment tier (tier 0 first)",
    )
    dependencies: list[ServiceDependency] = Field(
        default_factory=list,
        description="All detected dependencies",
    )
    has_cycles: bool = Field(
        default=False,
        description="Whether circular dependencies were detected",
    )
    cycle_info: str | None = Field(
        default=None,
        description="Information about detected cycle",
    )


class ServiceDependencyResolver:
    """Resolves deployment order for multi-service deployments.

    Analyzes services to detect dependencies based on:
    1. Explicit depends_on declarations
    2. Environment variable references (DATABASE_URL, API_URL, etc.)
    3. Project type heuristics (databases before backends, backends before frontends)
    """

    # Common patterns that indicate service dependencies
    SERVICE_DEPENDENCY_PATTERNS = {
        # Patterns in env var names -> what they depend on
        "DATABASE_URL": ["database", "db", "postgres", "mysql", "mongodb"],
        "REDIS_URL": ["redis", "cache"],
        "API_URL": ["api", "backend", "server"],
        "BACKEND_URL": ["api", "backend", "server"],
        "SERVICE_URL": ["api", "backend", "server", "service"],
    }

    # Project type priority (lower = deploy first)
    TYPE_PRIORITY = {
        # Databases first
        ProjectType.UNKNOWN: 1,  # Often databases
        # Backends second
        ProjectType.PYTHON_API: 10,
        ProjectType.NODE_API: 10,
        ProjectType.GO_API: 10,
        ProjectType.PYTHON: 10,
        ProjectType.NODE: 10,
        ProjectType.GO: 10,
        ProjectType.RUST: 10,
        # Frontends last
        ProjectType.NEXTJS: 20,
        ProjectType.NUXT: 20,
        ProjectType.REMIX: 20,
        ProjectType.ASTRO: 20,
        ProjectType.SVELTEKIT: 20,
        ProjectType.GATSBY: 20,
        ProjectType.REACT: 20,
        ProjectType.VUE: 20,
        ProjectType.STATIC: 20,
        ProjectType.DOCKER: 15,  # Container - could be anything
    }

    def resolve_deployment_order(
        self,
        services: list[DetectedService],
    ) -> list[list[str]]:
        """Resolve services into deployment tiers.

        Returns services grouped by deployment order. Services in the same
        tier can be deployed in parallel. Tier 0 deploys first.

        Args:
            services: List of detected services from monorepo analysis

        Returns:
            List of tiers, each containing service names that can be
            deployed in parallel

        Raises:
            CircularDependencyError: If circular dependencies detected
        """
        if not services:
            return []

        resolution = self.resolve(services)
        if resolution.has_cycles:
            raise CircularDependencyError(resolution.cycle_info.split(" -> ") if resolution.cycle_info else [])

        return resolution.tiers

    def resolve(
        self,
        services: list[DetectedService],
    ) -> DependencyResolution:
        """Full dependency resolution with detailed results.

        Args:
            services: List of detected services

        Returns:
            DependencyResolution with tiers and dependency info
        """
        if not services:
            return DependencyResolution(tiers=[], dependencies=[])

        # Build service lookup
        service_map = {s.name: s for s in services}
        service_names = set(service_map.keys())

        # Detect dependencies
        dependencies = self._detect_dependencies(services, service_names)

        # Build dependency graph
        graph = self._build_graph(service_names, dependencies)

        # Check for cycles
        cycle = self._detect_cycle(graph, service_names)
        if cycle:
            return DependencyResolution(
                tiers=[],
                dependencies=dependencies,
                has_cycles=True,
                cycle_info=" -> ".join(cycle),
            )

        # Topological sort into tiers
        tiers = self._topological_sort_by_tier(graph, service_map)

        return DependencyResolution(
            tiers=tiers,
            dependencies=dependencies,
            has_cycles=False,
        )

    def _detect_dependencies(
        self,
        services: list[DetectedService],
        service_names: set[str],
    ) -> list[ServiceDependency]:
        """Detect dependencies between services.

        Args:
            services: List of services
            service_names: Set of all service names

        Returns:
            List of detected dependencies
        """
        dependencies: list[ServiceDependency] = []

        for service in services:
            # Check environment variables for references to other services
            for env_var in service.detected_env_vars:
                # Check if env var key matches known patterns
                for pattern_key, target_names in self.SERVICE_DEPENDENCY_PATTERNS.items():
                    if pattern_key in env_var.key.upper():
                        # Look for a service that matches the target names
                        for target_name in target_names:
                            matching_services = [
                                s for s in service_names if target_name in s.lower() and s != service.name
                            ]
                            for match in matching_services:
                                dependencies.append(
                                    ServiceDependency(
                                        from_service=service.name,
                                        to_service=match,
                                        dependency_type="env_ref",
                                    )
                                )

                # Check if env var references another service by name
                if env_var.key.endswith("_SERVICE") or env_var.key.endswith("_URL"):
                    prefix = env_var.key.replace("_SERVICE", "").replace("_URL", "").lower()
                    for other_name in service_names:
                        if other_name != service.name and prefix in other_name.lower():
                            dependencies.append(
                                ServiceDependency(
                                    from_service=service.name,
                                    to_service=other_name,
                                    dependency_type="env_ref",
                                )
                            )

        # Remove duplicates
        seen = set()
        unique_deps = []
        for dep in dependencies:
            key = (dep.from_service, dep.to_service)
            if key not in seen:
                seen.add(key)
                unique_deps.append(dep)

        return unique_deps

    def _build_graph(
        self,
        service_names: set[str],
        dependencies: list[ServiceDependency],
    ) -> dict[str, set[str]]:
        """Build adjacency list graph from dependencies.

        Graph edges go from dependency -> dependent
        (if A depends on B, edge is B -> A)

        Args:
            service_names: All service names
            dependencies: List of dependencies

        Returns:
            Adjacency list where graph[a] contains services that depend on a
        """
        graph: dict[str, set[str]] = {name: set() for name in service_names}

        for dep in dependencies:
            # dep.from_service depends on dep.to_service
            # So edge is: to_service -> from_service
            if dep.to_service in graph:
                graph[dep.to_service].add(dep.from_service)

        return graph

    def _detect_cycle(
        self,
        graph: dict[str, set[str]],
        service_names: set[str],
    ) -> list[str] | None:
        """Detect if graph has a cycle using iterative DFS.

        Uses an iterative approach to avoid Python's recursion limit
        for very large service graphs.

        Args:
            graph: Adjacency list
            service_names: All service names

        Returns:
            List of nodes in the cycle, or None if no cycle
        """
        WHITE, GRAY, BLACK = 0, 1, 2
        color = dict.fromkeys(service_names, WHITE)
        parent: dict[str, str | None] = dict.fromkeys(service_names)

        for start_node in service_names:
            if color[start_node] != WHITE:
                continue

            # Iterative DFS using explicit stack
            # Stack contains (node, iterator over neighbors)
            stack: list[tuple[str, Any]] = [(start_node, iter(graph[start_node]))]
            color[start_node] = GRAY

            while stack:
                node, neighbors_iter = stack[-1]

                try:
                    neighbor = next(neighbors_iter)

                    if color[neighbor] == GRAY:
                        # Found cycle - reconstruct it
                        cycle = [neighbor, node]
                        current = parent[node]
                        while current and current != neighbor:
                            cycle.append(current)
                            current = parent[current]
                        cycle.reverse()
                        return cycle
                    elif color[neighbor] == WHITE:
                        parent[neighbor] = node
                        color[neighbor] = GRAY
                        stack.append((neighbor, iter(graph[neighbor])))

                except StopIteration:
                    # All neighbors processed
                    color[node] = BLACK
                    stack.pop()

        return None

    def _topological_sort_by_tier(
        self,
        graph: dict[str, set[str]],
        service_map: dict[str, DetectedService],
    ) -> list[list[str]]:
        """Topological sort returning tiers for parallel deployment.

        Args:
            graph: Adjacency list (dependency -> dependent)
            service_map: Service name -> DetectedService

        Returns:
            List of tiers where each tier can be deployed in parallel
        """
        # Calculate in-degree (number of dependencies each service has)
        in_degree = dict.fromkeys(graph, 0)
        for _node, dependents in graph.items():
            for dependent in dependents:
                in_degree[dependent] += 1

        # Sort function for tie-breaking within tiers
        def sort_key(name: str) -> tuple[int, str]:
            service = service_map.get(name)
            priority = self.TYPE_PRIORITY.get(
                service.project_type if service else ProjectType.UNKNOWN,
                50,
            )
            return (priority, name)

        # Kahn's algorithm with tier grouping
        tiers: list[list[str]] = []
        queue = sorted(
            [name for name, degree in in_degree.items() if degree == 0],
            key=sort_key,
        )

        while queue:
            # Current queue is one tier
            tiers.append(queue)

            # Find next tier
            next_queue = []
            for node in queue:
                for dependent in graph[node]:
                    in_degree[dependent] -= 1
                    if in_degree[dependent] == 0:
                        next_queue.append(dependent)

            queue = sorted(next_queue, key=sort_key)

        return tiers

    def get_deployment_plan(
        self,
        services: list[DetectedService],
    ) -> dict[str, Any]:
        """Get a detailed deployment plan for services.

        Args:
            services: List of detected services

        Returns:
            Dict with deployment order and explanations
        """
        resolution = self.resolve(services)

        return {
            "tiers": resolution.tiers,
            "total_tiers": len(resolution.tiers),
            "dependencies": [
                {
                    "from": d.from_service,
                    "to": d.to_service,
                    "type": d.dependency_type,
                }
                for d in resolution.dependencies
            ],
            "parallel_groups": [
                {
                    "tier": i,
                    "services": tier,
                    "can_deploy_in_parallel": True,
                }
                for i, tier in enumerate(resolution.tiers)
            ],
            "has_cycles": resolution.has_cycles,
            "cycle_info": resolution.cycle_info,
        }


# Singleton instance
service_dependency_resolver = ServiceDependencyResolver()
