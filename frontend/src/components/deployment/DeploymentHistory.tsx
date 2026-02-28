/**
 * Deployment history component with rollback functionality.
 * T158 [US5] - Displays version history and rollback buttons.
 */

"use client";

import { useEffect, useState } from "react";

import { RollbackIcon } from "@/components/ui/ConfirmationDialog";
import { formatRelativeTime } from "@/lib/utils";
import { deploymentsService, HistoryVersion } from "@/services/deployments";

interface DeploymentHistoryProps {
  deploymentId: string;
  currentStatus: string;
  onRollback: (version: number) => void;
  isRollingBack?: boolean;
}

export function DeploymentHistory({
  deploymentId,
  currentStatus,
  onRollback,
  isRollingBack = false,
}: Readonly<DeploymentHistoryProps>) {
  const [versions, setVersions] = useState<HistoryVersion[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    async function fetchHistory() {
      try {
        setIsLoading(true);
        setError(null);
        const response = await deploymentsService.getHistory(deploymentId);
        setVersions(response.versions);
      } catch (err) {
        setError("Failed to load deployment history");
        console.error("Error fetching history:", err);
      } finally {
        setIsLoading(false);
      }
    }

    fetchHistory();
  }, [deploymentId]);

  const canRollback = currentStatus === "live" || currentStatus === "failed";
  const isOperationInProgress =
    isRollingBack || currentStatus === "rolling_back" || currentStatus === "destroying";

  if (isLoading) {
    return (
      <div className="rounded-lg border border-gray-200 bg-white p-6">
        <h2 className="mb-4 text-lg font-semibold text-gray-900">Deployment History</h2>
        <div className="flex items-center justify-center py-8">
          <div className="h-6 w-6 animate-spin rounded-full border-2 border-blue-500 border-t-transparent"></div>
          <span className="ml-2 text-gray-600">Loading history...</span>
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="rounded-lg border border-gray-200 bg-white p-6">
        <h2 className="mb-4 text-lg font-semibold text-gray-900">Deployment History</h2>
        <div className="text-sm text-red-600">{error}</div>
      </div>
    );
  }

  if (versions.length === 0) {
    return (
      <div className="rounded-lg border border-gray-200 bg-white p-6">
        <h2 className="mb-4 text-lg font-semibold text-gray-900">Deployment History</h2>
        <p className="text-sm text-gray-500">
          No previous versions available. Deploy changes to build history.
        </p>
      </div>
    );
  }

  // Current version is the first one (highest version number)
  const currentVersion = versions[0];
  const previousVersions = versions.slice(1);

  return (
    <div className="rounded-lg border border-gray-200 bg-white p-6">
      <h2 className="mb-4 text-lg font-semibold text-gray-900">Deployment History</h2>

      <div className="space-y-3">
        {/* Current version */}
        <div className="flex items-center justify-between border border-forest-200 bg-forest-50 p-3">
          <div>
            <div className="flex items-center gap-2">
              <span className="text-forest-900 font-medium">Version {currentVersion.version}</span>
              <span className="rounded-full bg-forest-200 px-2 py-0.5 text-xs text-forest-700">
                Current
              </span>
            </div>
            <div className="mt-1 text-sm text-forest-700">
              {currentVersion.commit_sha && (
                <code className="rounded bg-forest-100 px-1 font-mono">
                  {currentVersion.commit_sha.substring(0, 7)}
                </code>
              )}
              <span className="mx-1">•</span>
              {formatRelativeTime(currentVersion.created_at)}
            </div>
          </div>
        </div>

        {/* Previous versions with rollback buttons */}
        {previousVersions.length > 0 ? (
          previousVersions.map((version) => (
            <div
              key={version.version}
              className="flex items-center justify-between rounded-lg border border-gray-200 p-3 hover:bg-gray-50"
            >
              <div>
                <span className="font-medium text-gray-900">Version {version.version}</span>
                <div className="mt-1 text-sm text-gray-500">
                  {version.commit_sha && (
                    <code className="rounded bg-gray-100 px-1 font-mono">
                      {version.commit_sha.substring(0, 7)}
                    </code>
                  )}
                  <span className="mx-1">•</span>
                  {formatRelativeTime(version.created_at)}
                </div>
              </div>
              <button
                onClick={() => onRollback(version.version)}
                disabled={!canRollback || isOperationInProgress}
                className="flex items-center gap-1 rounded-lg border border-orange-300 px-3 py-1.5 text-sm text-orange-700 hover:bg-orange-50 disabled:cursor-not-allowed disabled:opacity-50"
                aria-label={`Rollback to version ${version.version}`}
              >
                <RollbackIcon className="h-4 w-4 text-orange-700" />
                Rollback
              </button>
            </div>
          ))
        ) : (
          <p className="py-2 text-sm text-gray-500">No previous versions to rollback to.</p>
        )}
      </div>

      {!canRollback && currentStatus !== "destroyed" && (
        <p className="mt-4 text-sm text-gray-500">
          Rollback is only available for live or failed deployments.
        </p>
      )}
    </div>
  );
}
