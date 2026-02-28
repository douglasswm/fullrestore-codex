/**
 * Deployment card component.
 * T088 [US1] - Displays deployment summary in list.
 * T149 [US4] - Auto-deploy indicator for webhook-triggered deployments.
 * Updated for Greptile-inspired aesthetic: sharp corners, forest accents.
 */

import Link from "next/link";

import { formatRelativeTime } from "@/lib/utils";
import { Deployment, TriggerType } from "@/stores/deploymentStore";

import { DeploymentStatusBadge } from "./DeploymentStatus";

interface DeploymentCardProps {
  deployment: Deployment;
}

/**
 * Icon for auto-deploy enabled indicator.
 */
function AutoDeployIcon({ enabled }: { enabled: boolean }) {
  if (!enabled) return null;

  return (
    <span
      data-testid="auto-deploy-indicator"
      className="inline-flex items-center gap-1 bg-forest-100 px-2 py-0.5 text-xs font-medium text-forest-700"
      title="Auto-deploy enabled - deploys automatically on push to default branch"
    >
      <svg className="h-3 w-3" fill="none" viewBox="0 0 24 24" stroke="currentColor">
        <path
          strokeLinecap="round"
          strokeLinejoin="round"
          strokeWidth={2}
          d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15"
        />
      </svg>
      Auto-deploy
    </span>
  );
}

/**
 * Display trigger type badge (manual vs push).
 */
function TriggerTypeBadge({ triggeredBy }: { triggeredBy?: TriggerType }) {
  if (!triggeredBy || triggeredBy === "manual") return null;

  const badges: Record<TriggerType, { label: string; className: string }> = {
    push: {
      label: "Push",
      className: "bg-blue-100 text-blue-700",
    },
    webhook: {
      label: "Webhook",
      className: "bg-purple-100 text-purple-700",
    },
    rollback: {
      label: "Rollback",
      className: "bg-amber-100 text-amber-700",
    },
    manual: {
      label: "Manual",
      className: "bg-gray-100 text-gray-700",
    },
  };

  const badge = badges[triggeredBy];

  return (
    <span
      data-trigger-type={triggeredBy}
      className={`inline-flex items-center px-2 py-0.5 text-xs font-medium ${badge.className}`}
      title={`Triggered by ${triggeredBy}`}
    >
      {badge.label}
    </span>
  );
}

/**
 * Display commit info (SHA and message) for deployments.
 * Implements FR-037: Display commit SHA and message.
 */
function CommitInfo({ commitSha, commitMessage }: { commitSha?: string; commitMessage?: string }) {
  if (!commitSha) return null;

  // Abbreviate SHA to first 7 characters
  const shortSha = commitSha.substring(0, 7);
  // Truncate message to 50 characters
  const shortMessage = commitMessage
    ? commitMessage.length > 50
      ? `${commitMessage.substring(0, 50)}...`
      : commitMessage
    : null;

  return (
    <div className="mt-1 flex items-center gap-2 text-xs text-gray-500">
      <svg className="h-3 w-3" fill="none" viewBox="0 0 24 24" stroke="currentColor">
        <path
          strokeLinecap="round"
          strokeLinejoin="round"
          strokeWidth={2}
          d="M10 20l4-16m4 4l4 4-4 4M6 16l-4-4 4-4"
        />
      </svg>
      <code className="bg-gray-100 px-1 font-mono">{shortSha}</code>
      {shortMessage && <span className="truncate">{shortMessage}</span>}
    </div>
  );
}

export function DeploymentCard({ deployment }: DeploymentCardProps) {
  return (
    <Link
      href={`/deployments/${deployment.id}`}
      className="block border border-gray-200 bg-white p-4 transition-shadow hover:shadow-md"
    >
      <div className="flex items-center justify-between">
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-3">
            <h3 className="truncate font-semibold text-gray-900">{deployment.repository_url}</h3>
            <DeploymentStatusBadge status={deployment.status} />
            <AutoDeployIcon enabled={deployment.auto_deploy_enabled ?? false} />
            <TriggerTypeBadge triggeredBy={deployment.triggered_by} />
          </div>

          <div className="mt-1 flex items-center gap-4 text-sm text-gray-500">
            <span>{deployment.provider}</span>
            <span>•</span>
            <span>{deployment.branch}</span>
            {deployment.version && deployment.version > 1 && (
              <>
                <span>•</span>
                <span>v{deployment.version}</span>
              </>
            )}
            <span>•</span>
            <span>{formatRelativeTime(deployment.created_at)}</span>
          </div>

          {/* Commit info for auto-deployed versions (FR-037) */}
          <CommitInfo commitSha={deployment.commit_sha} commitMessage={deployment.commit_message} />

          {/* GitOps PR link (T200) */}
          {deployment.status === "pending_review" && deployment.pull_request_url && (
            <div className="mt-2">
              <a
                href={deployment.pull_request_url}
                target="_blank"
                rel="noopener noreferrer"
                className="flex items-center gap-1 text-sm text-purple-600 hover:text-purple-700"
                onClick={(e) => e.stopPropagation()}
              >
                <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    strokeWidth={2}
                    d="M8 9l3 3-3 3m5 0h3M5 20h14a2 2 0 002-2V6a2 2 0 00-2-2H5a2 2 0 00-2 2v12a2 2 0 002 2z"
                  />
                </svg>
                Review PR #{deployment.pull_request_number}
              </a>
            </div>
          )}

          {deployment.live_url && (
            <div className="mt-2">
              <a
                href={deployment.live_url}
                target="_blank"
                rel="noopener noreferrer"
                className="text-sm text-forest-600 hover:text-forest-700"
                onClick={(e) => e.stopPropagation()}
              >
                {deployment.live_url}
              </a>
            </div>
          )}

          {deployment.error_message && (
            <div className="mt-2">
              <p className="truncate text-sm text-red-600">{deployment.error_message}</p>
            </div>
          )}
        </div>

        <div className="ml-4">
          <svg
            className="h-5 w-5 text-gray-400"
            fill="none"
            viewBox="0 0 24 24"
            stroke="currentColor"
          >
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 5l7 7-7 7" />
          </svg>
        </div>
      </div>
    </Link>
  );
}
