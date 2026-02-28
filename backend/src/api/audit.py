"""Audit API router for compliance reports and audit trails.

T210 [GitOps Phase 7] - Endpoints for audit dashboard.
"""

import csv
import io
import json
import logging
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from src.api.middleware.auth import AuthenticatedUser, get_current_user
from src.services.audit_service import audit_service

router = APIRouter(prefix="/audit", tags=["audit"])
logger = logging.getLogger(__name__)


class AuditEntryResponse(BaseModel):
    """Single audit entry response."""

    timestamp: datetime
    action: str
    actor: str
    resource_type: str
    resource_name: str
    commit_sha: str
    pr_number: int | None
    details: dict


class ComplianceReportResponse(BaseModel):
    """Compliance report response."""

    generated_at: datetime
    period_start: datetime
    period_end: datetime
    entries: list[AuditEntryResponse]
    summary: dict[str, int]


class AuditTrailResponse(BaseModel):
    """Deployment audit trail response."""

    deployment_id: str
    entries: list[AuditEntryResponse]


@router.get("/report", response_model=ComplianceReportResponse)
async def get_compliance_report(
    repo_full_name: str = Query(..., description="Repository in owner/repo format"),
    start_date: datetime = Query(..., description="Report start date"),
    end_date: datetime = Query(..., description="Report end date"),
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> ComplianceReportResponse:
    """Generate a compliance report for a time period.

    Args:
        repo_full_name: Repository in owner/repo format
        start_date: Report start date
        end_date: Report end date
        current_user: Authenticated user

    Returns:
        Compliance report with entries and summary
    """
    if not current_user.github_token:
        raise HTTPException(
            status_code=400,
            detail="GitHub token required for audit reports",
        )

    report = await audit_service.generate_compliance_report(
        repo_full_name=repo_full_name,
        start_date=start_date,
        end_date=end_date,
        access_token=current_user.github_token,
    )

    return ComplianceReportResponse(
        generated_at=report.generated_at,
        period_start=report.period_start,
        period_end=report.period_end,
        entries=[
            AuditEntryResponse(
                timestamp=e.timestamp,
                action=e.action,
                actor=e.actor,
                resource_type=e.resource_type,
                resource_name=e.resource_name,
                commit_sha=e.commit_sha,
                pr_number=e.pr_number,
                details=e.details,
            )
            for e in report.entries
        ],
        summary=report.summary,
    )


@router.get("/report/export")
async def export_compliance_report(
    repo_full_name: str = Query(..., description="Repository in owner/repo format"),
    start_date: datetime = Query(..., description="Report start date"),
    end_date: datetime = Query(..., description="Report end date"),
    format: str = Query("csv", description="Export format (csv or json)"),
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> StreamingResponse:
    """Export compliance report as CSV or JSON.

    Args:
        repo_full_name: Repository in owner/repo format
        start_date: Report start date
        end_date: Report end date
        format: Export format (csv or json)
        current_user: Authenticated user

    Returns:
        Streaming response with exported data
    """
    if not current_user.github_token:
        raise HTTPException(
            status_code=400,
            detail="GitHub token required for audit reports",
        )

    report = await audit_service.generate_compliance_report(
        repo_full_name=repo_full_name,
        start_date=start_date,
        end_date=end_date,
        access_token=current_user.github_token,
    )

    if format == "json":
        content = json.dumps(
            {
                "generated_at": report.generated_at.isoformat(),
                "period_start": report.period_start.isoformat(),
                "period_end": report.period_end.isoformat(),
                "summary": report.summary,
                "entries": [
                    {
                        "timestamp": e.timestamp.isoformat(),
                        "action": e.action,
                        "actor": e.actor,
                        "resource_type": e.resource_type,
                        "resource_name": e.resource_name,
                        "commit_sha": e.commit_sha,
                        "pr_number": e.pr_number,
                    }
                    for e in report.entries
                ],
            },
            indent=2,
        )
        return StreamingResponse(
            iter([content]),
            media_type="application/json",
            headers={
                "Content-Disposition": f'attachment; filename="audit-report-{start_date.date()}-to-{end_date.date()}.json"'
            },
        )

    # Default to CSV
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "Timestamp",
            "Action",
            "Actor",
            "Resource Type",
            "Resource Name",
            "Commit SHA",
            "PR Number",
        ]
    )
    for entry in report.entries:
        writer.writerow(
            [
                entry.timestamp.isoformat(),
                entry.action,
                entry.actor,
                entry.resource_type,
                entry.resource_name,
                entry.commit_sha,
                entry.pr_number or "",
            ]
        )

    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={
            "Content-Disposition": f'attachment; filename="audit-report-{start_date.date()}-to-{end_date.date()}.csv"'
        },
    )


@router.get("/deployments/{deployment_id}", response_model=AuditTrailResponse)
async def get_deployment_audit_trail(
    deployment_id: str,
    repo_full_name: str = Query(..., description="Repository in owner/repo format"),
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> AuditTrailResponse:
    """Get audit trail for a specific deployment.

    Args:
        deployment_id: Deployment ID
        repo_full_name: Repository in owner/repo format
        current_user: Authenticated user

    Returns:
        Audit trail with entries
    """
    if not current_user.github_token:
        raise HTTPException(
            status_code=400,
            detail="GitHub token required for audit trails",
        )

    entries = await audit_service.get_deployment_audit_trail(
        repo_full_name=repo_full_name,
        deployment_id=deployment_id,
        access_token=current_user.github_token,
    )

    return AuditTrailResponse(
        deployment_id=deployment_id,
        entries=[
            AuditEntryResponse(
                timestamp=e.timestamp,
                action=e.action,
                actor=e.actor,
                resource_type=e.resource_type,
                resource_name=e.resource_name,
                commit_sha=e.commit_sha,
                pr_number=e.pr_number,
                details=e.details,
            )
            for e in entries
        ],
    )
