"""
Infrastructure state export service.
T130 [US3] - State export for compliance and backup.
"""

import csv
import io
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import yaml


@dataclass
class ExportResult:
    """Result of an export operation."""

    id: str
    format: str
    content_type: str
    data: str | bytes
    created_at: datetime
    size_bytes: int
    download_url: str | None = None
    s3_url: str | None = None


class ExportService:
    """Service for exporting infrastructure state."""

    SUPPORTED_FORMATS = {"json", "yaml", "csv", "terraform"}

    def __init__(self, db: Any) -> None:
        """Initialize export service.

        Args:
            db: Database session
        """
        self._db = db

    async def export_state(
        self,
        user_id: str,
        format: str = "json",
        provider: str | None = None,
        deployment_id: str | None = None,
        store: bool = False,
        generate_url: bool = False,
    ) -> ExportResult:
        """Export infrastructure state in specified format.

        Args:
            user_id: User identifier
            format: Export format (json, yaml, csv, terraform)
            provider: Optional provider filter
            deployment_id: Optional deployment filter
            store: Whether to store in S3
            generate_url: Whether to generate presigned URL

        Returns:
            Export result with data and metadata

        Raises:
            ValueError: If format is not supported
        """
        if format not in self.SUPPORTED_FORMATS:
            raise ValueError(f"Unsupported format: {format}. Supported formats: {', '.join(self.SUPPORTED_FORMATS)}")

        # Get states to export
        if deployment_id:
            states = [await self._get_deployment_state(user_id, deployment_id)]
            states = [s for s in states if s is not None]
        else:
            states = await self._get_user_states(user_id, provider=provider)

        # Convert to export format
        if format == "json":
            data, content_type = self._to_json(states)
        elif format == "yaml":
            data, content_type = self._to_yaml(states)
        elif format == "csv":
            data, content_type = self._to_csv(states)
        elif format == "terraform":
            data, content_type = self._to_terraform(states)
        else:
            raise ValueError(f"Unsupported format: {format}")

        export_id = str(uuid4())
        result = ExportResult(
            id=export_id,
            format=format,
            content_type=content_type,
            data=data,
            created_at=datetime.now(UTC),
            size_bytes=len(data.encode() if isinstance(data, str) else data),
        )

        # Store in S3 if requested
        if store:
            from src.config import s3_client

            s3_key = f"exports/{user_id}/{export_id}.{format}"
            result.s3_url = await s3_client.upload_file(
                data.encode() if isinstance(data, str) else data,
                s3_key,
                content_type=content_type,
            )

            # Store export record in database
            await self._store_export_record(user_id, export_id, format, s3_key, result.size_bytes)

            # Generate presigned URL if requested
            if generate_url:
                result.download_url = s3_client.generate_presigned_url(s3_key)

        return result

    async def list_exports(self, user_id: str, limit: int = 50) -> list[dict[str, Any]]:
        """List previous exports for a user.

        Args:
            user_id: User identifier
            limit: Maximum results

        Returns:
            List of export records
        """
        from sqlalchemy import select

        # Assuming ExportRecord model exists
        try:
            from src.models.export_record import ExportRecord

            result = await self._db.execute(
                select(ExportRecord)
                .where(ExportRecord.user_id == user_id)
                .order_by(ExportRecord.created_at.desc())
                .limit(limit)
            )
            return list(result.scalars().all())
        except ImportError:
            # Return empty list if model doesn't exist yet
            return []

    async def download_export(self, user_id: str, export_id: str) -> bytes | None:
        """Download a previously stored export.

        Args:
            user_id: User identifier
            export_id: Export identifier

        Returns:
            Export data as bytes
        """
        from sqlalchemy import select

        try:
            from src.models.export_record import ExportRecord

            result = await self._db.execute(
                select(ExportRecord).where(
                    ExportRecord.id == export_id,
                    ExportRecord.user_id == user_id,
                )
            )
            export = result.scalars().first()

            if export and export.s3_key:
                from src.config import s3_client

                return await s3_client.download_file(export.s3_key)
        except ImportError:
            pass

        return None

    async def delete_export(self, user_id: str, export_id: str) -> None:
        """Delete an export from S3 and database.

        Args:
            user_id: User identifier
            export_id: Export identifier
        """
        from sqlalchemy import delete, select

        try:
            from src.models.export_record import ExportRecord

            result = await self._db.execute(
                select(ExportRecord).where(
                    ExportRecord.id == export_id,
                    ExportRecord.user_id == user_id,
                )
            )
            export = result.scalars().first()

            if export:
                # Delete from S3
                if export.s3_key:
                    from src.config import s3_client

                    await s3_client.delete_file(export.s3_key)

                # Delete from database
                await self._db.execute(delete(ExportRecord).where(ExportRecord.id == export_id))
                await self._db.commit()
        except ImportError:
            pass

    async def export_compliance_report(
        self,
        user_id: str,
        include_audit_trail: bool = False,
        include_sbom_refs: bool = False,
    ) -> ExportResult:
        """Export comprehensive compliance report.

        Args:
            user_id: User identifier
            include_audit_trail: Whether to include audit logs
            include_sbom_refs: Whether to include SBOM references

        Returns:
            Compliance report export
        """
        states = await self._get_user_states(user_id)

        report = {
            "generated_at": datetime.now(UTC).isoformat(),
            "user_id": user_id,
            "infrastructure_states": states,
        }

        if include_audit_trail:
            report["audit_trail"] = await self._get_audit_logs(user_id)

        if include_sbom_refs:
            report["sbom_references"] = await self._get_sbom_references(user_id)

        data = json.dumps(report, indent=2, default=str)

        return ExportResult(
            id=str(uuid4()),
            format="json",
            content_type="application/json",
            data=data,
            created_at=datetime.now(UTC),
            size_bytes=len(data.encode()),
        )

    # Private methods

    async def _get_user_states(self, user_id: str, provider: str | None = None) -> list[dict[str, Any]]:
        """Get user infrastructure states.

        Args:
            user_id: User identifier
            provider: Optional provider filter

        Returns:
            List of state dictionaries
        """
        from sqlalchemy import select

        from src.models.infrastructure_state import InfrastructureState

        query = select(InfrastructureState).where(InfrastructureState.user_id == user_id)

        if provider:
            query = query.where(InfrastructureState.provider == provider)

        result = await self._db.execute(query)
        states = result.scalars().all()

        return [self._state_to_dict(s) for s in states]

    async def _get_deployment_state(self, user_id: str, deployment_id: str) -> dict[str, Any] | None:
        """Get state for a specific deployment.

        Args:
            user_id: User identifier
            deployment_id: Deployment identifier

        Returns:
            State dictionary or None
        """
        from sqlalchemy import select

        from src.models.infrastructure_state import InfrastructureState

        result = await self._db.execute(
            select(InfrastructureState).where(
                InfrastructureState.user_id == user_id,
                InfrastructureState.deployment_id == deployment_id,
            )
        )
        state = result.scalars().first()

        if state:
            return self._state_to_dict(state)
        return None

    def _state_to_dict(self, state: Any) -> dict[str, Any]:
        """Convert state object to dictionary.

        Args:
            state: Infrastructure state object

        Returns:
            State as dictionary
        """
        return {
            "id": str(state.id),
            "deployment_id": str(state.deployment_id),
            "provider": state.provider,
            "resource_type": state.resource_type,
            "resource_id": state.resource_id,
            "state_data": state.state_data,
            "last_synced_at": state.last_synced_at.isoformat(),
            "created_at": state.created_at.isoformat(),
        }

    def _to_json(self, states: list[dict[str, Any]]) -> tuple[str, str]:
        """Convert states to JSON format.

        Args:
            states: List of state dictionaries

        Returns:
            Tuple of (data, content_type)
        """
        data = json.dumps(
            {"infrastructure_states": states, "exported_at": datetime.now(UTC).isoformat()},
            indent=2,
            default=str,
        )
        return data, "application/json"

    def _to_yaml(self, states: list[dict[str, Any]]) -> tuple[str, str]:
        """Convert states to YAML format.

        Args:
            states: List of state dictionaries

        Returns:
            Tuple of (data, content_type)
        """
        data = yaml.dump(
            {"infrastructure_states": states, "exported_at": datetime.now(UTC).isoformat()},
            default_flow_style=False,
        )
        return data, "application/x-yaml"

    def _to_csv(self, states: list[dict[str, Any]]) -> tuple[str, str]:
        """Convert states to CSV format.

        Args:
            states: List of state dictionaries

        Returns:
            Tuple of (data, content_type)
        """
        output = io.StringIO()
        writer = csv.writer(output)

        # Header
        writer.writerow(
            ["id", "deployment_id", "provider", "resource_type", "resource_id", "last_synced_at", "created_at"]
        )

        # Data rows
        for state in states:
            writer.writerow(
                [
                    state.get("id"),
                    state.get("deployment_id"),
                    state.get("provider"),
                    state.get("resource_type"),
                    state.get("resource_id"),
                    state.get("last_synced_at"),
                    state.get("created_at"),
                ]
            )

        return output.getvalue(), "text/csv"

    def _to_terraform(self, states: list[dict[str, Any]]) -> tuple[str, str]:
        """Convert states to Terraform import format.

        Args:
            states: List of state dictionaries

        Returns:
            Tuple of (data, content_type)
        """
        lines = [
            "# Terraform Import Commands",
            f"# Generated at: {datetime.now(UTC).isoformat()}",
            "",
        ]

        for state in states:
            provider = state.get("provider", "unknown")
            resource_id = state.get("resource_id", "unknown")
            resource_type = state.get("resource_type", "resource")

            if provider == "digitalocean":
                lines.append(f"# terraform import digitalocean_app.{resource_type}_{resource_id} {resource_id}")
            elif provider == "cloudflare":
                lines.append(f"# terraform import cloudflare_pages_project.{resource_type}_{resource_id} {resource_id}")

        return "\n".join(lines), "text/plain"

    async def _store_export_record(
        self,
        user_id: str,
        export_id: str,
        format: str,
        s3_key: str,
        size_bytes: int,
    ) -> None:
        """Store export record in database.

        Args:
            user_id: User identifier
            export_id: Export identifier
            format: Export format
            s3_key: S3 object key
            size_bytes: Size in bytes
        """
        try:
            from src.models.export_record import ExportRecord

            record = ExportRecord(
                id=export_id,
                user_id=user_id,
                format=format,
                s3_key=s3_key,
                size_bytes=size_bytes,
                created_at=datetime.now(UTC),
            )
            self._db.add(record)
            await self._db.commit()
        except ImportError:
            # Model doesn't exist yet
            pass

    async def _get_audit_logs(self, user_id: str) -> list[dict[str, Any]]:
        """Get audit logs for user.

        Args:
            user_id: User identifier

        Returns:
            List of audit log entries
        """
        # Would query audit logs in production
        return []

    async def _get_sbom_references(self, user_id: str) -> list[dict[str, Any]]:
        """Get SBOM references for user's deployments.

        Args:
            user_id: User identifier

        Returns:
            List of SBOM references
        """
        # Would query SBOM records in production
        return []


# Singleton instance
export_service: ExportService | None = None
