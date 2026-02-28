/**
 * Batch deployment status view.
 * T116 [US2] - Parallel deployment status tracking.
 */

import Link from "next/link";

import { formatRelativeTime } from "@/lib/utils";
import { DeploymentStatus } from "@/stores/deploymentStore";

export interface BatchDeploymentItem {
  id: string;
  repositoryName: string;
  provider: string;
  status: DeploymentStatus;
  liveUrl?: string;
  error?: string;
  startedAt: string;
  completedAt?: string;
}

interface BatchDeploymentStatusProps {
  deployments: BatchDeploymentItem[];
  title?: string;
  onCancel?: (id: string) => void;
  onRetry?: (id: string) => void;
}

export function BatchDeploymentStatus({
  deployments,
  title = "Batch Deployment",
  onCancel,
  onRetry,
}: BatchDeploymentStatusProps) {
  const completedCount = deployments.filter(
    (d) => d.status === "live" || d.status === "completed"
  ).length;
  const failedCount = deployments.filter((d) => d.status === "failed").length;
  const inProgressCount = deployments.filter(
    (d) => d.status === "pending" || d.status === "analyzing" || d.status === "provisioning"
  ).length;

  const overallProgress = (completedCount / deployments.length) * 100;

  const getStatusIcon = (status: DeploymentStatus) => {
    switch (status) {
      case "live":
      case "completed":
        return (
          <svg className="h-5 w-5 text-green-500" fill="currentColor" viewBox="0 0 20 20">
            <path
              fillRule="evenodd"
              d="M10 18a8 8 0 100-16 8 8 0 000 16zm3.707-9.293a1 1 0 00-1.414-1.414L9 10.586 7.707 9.293a1 1 0 00-1.414 1.414l2 2a1 1 0 001.414 0l4-4z"
              clipRule="evenodd"
            />
          </svg>
        );
      case "failed":
        return (
          <svg className="h-5 w-5 text-red-500" fill="currentColor" viewBox="0 0 20 20">
            <path
              fillRule="evenodd"
              d="M10 18a8 8 0 100-16 8 8 0 000 16zM8.707 7.293a1 1 0 00-1.414 1.414L8.586 10l-1.293 1.293a1 1 0 101.414 1.414L10 11.414l1.293 1.293a1 1 0 001.414-1.414L11.414 10l1.293-1.293a1 1 0 00-1.414-1.414L10 8.586 8.707 7.293z"
              clipRule="evenodd"
            />
          </svg>
        );
      case "cancelled":
        return (
          <svg className="h-5 w-5 text-gray-500" fill="currentColor" viewBox="0 0 20 20">
            <path
              fillRule="evenodd"
              d="M10 18a8 8 0 100-16 8 8 0 000 16zM8.707 7.293a1 1 0 00-1.414 1.414L8.586 10l-1.293 1.293a1 1 0 101.414 1.414L10 11.414l1.293 1.293a1 1 0 001.414-1.414L11.414 10l1.293-1.293a1 1 0 00-1.414-1.414L10 8.586 8.707 7.293z"
              clipRule="evenodd"
            />
          </svg>
        );
      default:
        return (
          <svg className="h-5 w-5 animate-spin text-blue-500" fill="none" viewBox="0 0 24 24">
            <circle
              className="opacity-25"
              cx="12"
              cy="12"
              r="10"
              stroke="currentColor"
              strokeWidth="4"
            />
            <path
              className="opacity-75"
              fill="currentColor"
              d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"
            />
          </svg>
        );
    }
  };

  const getStatusText = (status: DeploymentStatus) => {
    switch (status) {
      case "pending":
        return "Pending";
      case "analyzing":
        return "Analyzing";
      case "generating":
        return "Generating";
      case "provisioning":
        return "Provisioning";
      case "live":
      case "completed":
        return "Live";
      case "failed":
        return "Failed";
      case "cancelled":
        return "Cancelled";
      case "destroyed":
        return "Destroyed";
      default:
        return status;
    }
  };

  return (
    <div className="rounded-lg border border-gray-200 bg-white">
      {/* Header */}
      <div className="border-b border-gray-200 p-4">
        <div className="mb-3 flex items-center justify-between">
          <h3 className="text-lg font-semibold text-gray-900">{title}</h3>
          <div className="flex items-center gap-4 text-sm">
            <span className="text-green-600">{completedCount} completed</span>
            {failedCount > 0 && <span className="text-red-600">{failedCount} failed</span>}
            {inProgressCount > 0 && (
              <span className="text-blue-600">{inProgressCount} in progress</span>
            )}
          </div>
        </div>

        {/* Progress Bar */}
        <div className="h-2 w-full rounded-full bg-gray-200">
          <div
            className="h-2 rounded-full bg-forest-500 transition-all duration-500"
            style={{ width: `${overallProgress}%` }}
          />
        </div>
        <p className="mt-1 text-xs text-gray-500">
          {completedCount} of {deployments.length} deployments complete
        </p>
      </div>

      {/* Deployment List */}
      <div className="max-h-96 divide-y divide-gray-200 overflow-y-auto">
        {deployments.map((deployment) => (
          <div key={deployment.id} className="flex items-center gap-4 p-4 hover:bg-gray-50">
            <div className="flex-shrink-0">{getStatusIcon(deployment.status)}</div>

            <div className="min-w-0 flex-1">
              <div className="flex items-center gap-2">
                <Link
                  href={`/deployments/${deployment.id}`}
                  className="truncate font-medium text-gray-900 hover:text-forest-600"
                >
                  {deployment.repositoryName}
                </Link>
                <span className="rounded bg-gray-100 px-2 py-0.5 text-xs text-gray-600">
                  {deployment.provider}
                </span>
              </div>

              <div className="mt-1 flex items-center gap-3 text-sm">
                <span
                  className={`${
                    deployment.status === "failed"
                      ? "text-red-600"
                      : deployment.status === "live"
                        ? "text-green-600"
                        : "text-gray-500"
                  }`}
                >
                  {getStatusText(deployment.status)}
                </span>

                {deployment.liveUrl && (
                  <>
                    <span className="text-gray-300">•</span>
                    <a
                      href={deployment.liveUrl}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="truncate text-forest-600 hover:text-forest-700"
                    >
                      {deployment.liveUrl}
                    </a>
                  </>
                )}

                {deployment.error && (
                  <>
                    <span className="text-gray-300">•</span>
                    <span className="truncate text-red-600">{deployment.error}</span>
                  </>
                )}

                <span className="text-gray-300">•</span>
                <span className="text-gray-500">{formatRelativeTime(deployment.startedAt)}</span>
              </div>
            </div>

            <div className="flex flex-shrink-0 items-center gap-2">
              {deployment.status === "failed" && onRetry && (
                <button
                  onClick={() => onRetry(deployment.id)}
                  className="text-sm text-forest-600 hover:text-forest-700"
                >
                  Retry
                </button>
              )}
              {(deployment.status === "pending" ||
                deployment.status === "analyzing" ||
                deployment.status === "provisioning") &&
                onCancel && (
                  <button
                    onClick={() => onCancel(deployment.id)}
                    className="text-sm text-red-600 hover:text-red-700"
                  >
                    Cancel
                  </button>
                )}
              <Link
                href={`/deployments/${deployment.id}`}
                className="text-gray-400 hover:text-gray-600"
              >
                <svg className="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    strokeWidth={2}
                    d="M9 5l7 7-7 7"
                  />
                </svg>
              </Link>
            </div>
          </div>
        ))}

        {deployments.length === 0 && (
          <div className="p-8 text-center text-gray-500">No deployments in this batch</div>
        )}
      </div>
    </div>
  );
}
