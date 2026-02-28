"""Prometheus metrics for FullRestore observability."""

from prometheus_client import (
    CONTENT_TYPE_LATEST,
    Counter,
    Histogram,
    generate_latest,
)

# GitOps task metrics
GITOPS_TASK_TOTAL = Counter(
    "fullrestore_gitops_task_total",
    "Total number of GitOps tasks executed",
    ["task_type", "status"],  # task_type: plan/apply/destroy, status: success/failure
)

GITOPS_TASK_DURATION = Histogram(
    "fullrestore_gitops_task_duration_seconds",
    "Duration of GitOps task execution",
    ["task_type"],
    buckets=[5, 10, 30, 60, 120, 300, 600],  # 5s to 10min
)

# Webhook metrics
WEBHOOK_REQUESTS_TOTAL = Counter(
    "fullrestore_webhook_requests_total",
    "Total webhook requests received",
    ["event_type", "status"],  # event_type: push/pull_request/etc, status: success/failure
)

# Codex App Server metrics
CODEX_APPSERVER_RPC_TOTAL = Counter(
    "fullrestore_codex_appserver_rpc_total",
    "Total Codex App Server RPC calls",
    ["method", "status"],  # status: success/error
)

CODEX_APPSERVER_RPC_DURATION = Histogram(
    "fullrestore_codex_appserver_rpc_duration_seconds",
    "Duration of Codex App Server RPC calls",
    ["method"],
    buckets=[0.01, 0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10],
)

CODEX_APPSERVER_TURN_TOTAL = Counter(
    "fullrestore_codex_appserver_turn_total",
    "Total Codex App Server turns by lifecycle status",
    ["status"],  # running/completed/failed/cancelled
)


def get_metrics() -> bytes:
    """Generate Prometheus metrics output."""
    return generate_latest()


def get_metrics_content_type() -> str:
    """Get content type for metrics response."""
    return CONTENT_TYPE_LATEST
