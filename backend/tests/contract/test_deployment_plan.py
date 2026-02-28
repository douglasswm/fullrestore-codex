"""
Contract tests for DeploymentPlan schema.
Tests the Phase 1 plan output model used by PlanAgent.
"""

from src.models.deployment_plan import DeploymentPlan


class TestDeploymentPlan:
    """Test DeploymentPlan Pydantic schema validation."""

    def test_valid_deployment_plan_creation(self) -> None:
        """Valid DeploymentPlan should pass validation."""
        plan = DeploymentPlan(
            provider="digitalocean",
            region="nyc1",
            project_type="nextjs",
            resources_planned=["digitalocean_app", "digitalocean_database_cluster"],
            assumptions=["Node.js 20 detected from package.json"],
            risks=["No health check endpoint detected"],
            estimated_monthly_cost=12.0,
            reasoning="Using App Platform for managed deployment",
            user_requirements="Deploy my Next.js app",
        )

        assert plan.provider == "digitalocean"
        assert plan.region == "nyc1"
        assert plan.project_type == "nextjs"
        assert len(plan.resources_planned) == 2
        assert plan.estimated_monthly_cost == 12.0

    def test_deployment_plan_defaults(self) -> None:
        """DeploymentPlan should have sensible defaults for optional fields."""
        plan = DeploymentPlan(
            provider="aws",
            region="us-east-1",
            project_type="python_api",
        )

        assert plan.resources_planned == []
        assert plan.assumptions == []
        assert plan.risks == []
        assert plan.estimated_monthly_cost == 0.0
        assert plan.reasoning == ""
        assert plan.user_requirements == ""

    def test_deployment_plan_serialization(self) -> None:
        """DeploymentPlan should serialize and deserialize correctly."""
        plan = DeploymentPlan(
            provider="digitalocean",
            region="sfo1",
            project_type="react",
            resources_planned=["digitalocean_app"],
            estimated_monthly_cost=5.0,
        )

        data = plan.model_dump()
        restored = DeploymentPlan.model_validate(data)

        assert restored.provider == plan.provider
        assert restored.region == plan.region
        assert restored.resources_planned == plan.resources_planned
        assert restored.estimated_monthly_cost == plan.estimated_monthly_cost

    def test_deployment_plan_with_all_fields(self) -> None:
        """DeploymentPlan with all fields populated should validate."""
        plan = DeploymentPlan(
            provider="gcp",
            region="us-central1",
            project_type="go_api",
            resources_planned=["google_cloud_run_service", "google_sql_database_instance"],
            assumptions=[
                "Go 1.22 detected",
                "PostgreSQL database required",
                "HTTP port 8080",
            ],
            risks=[
                "No Dockerfile found - will use buildpack",
                "Database password must be provided",
            ],
            estimated_monthly_cost=45.0,
            reasoning="Cloud Run for serverless Go API with Cloud SQL for persistence",
            user_requirements="Deploy my Go API with a database to GCP",
        )

        assert len(plan.assumptions) == 3
        assert len(plan.risks) == 2
        assert plan.estimated_monthly_cost == 45.0

    def test_deployment_plan_empty_lists_default(self) -> None:
        """Empty list defaults should not share state between instances."""
        plan1 = DeploymentPlan(provider="aws", region="us-east-1", project_type="node")
        plan2 = DeploymentPlan(provider="gcp", region="us-central1", project_type="python")

        plan1.resources_planned.append("test_resource")

        assert plan2.resources_planned == []
        assert len(plan1.resources_planned) == 1
