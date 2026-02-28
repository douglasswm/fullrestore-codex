"use client";

import { useEffect } from "react";

import { DeploymentCard } from "@/components/deployment/DeploymentCard";
import { useDeploymentStore } from "@/stores/deploymentStore";

interface GenerativeDeploymentListProps {
  limit?: number;
  statusFilter?: string;
}

export function GenerativeDeploymentList({
  limit = 10,
  statusFilter,
}: GenerativeDeploymentListProps) {
  const { deployments, fetchDeployments, isLoading } = useDeploymentStore();

  useEffect(() => {
    fetchDeployments();
  }, [fetchDeployments]);

  const filtered = statusFilter
    ? deployments.filter((d) => d.status === statusFilter)
    : deployments;

  const display = filtered.slice(0, limit);

  if (isLoading) {
    return (
      <div className="space-y-2 p-4">
        {[1, 2, 3].map((i) => (
          <div key={i} className="h-20 animate-pulse rounded bg-gray-100 dark:bg-gray-800" />
        ))}
      </div>
    );
  }

  if (display.length === 0) {
    return (
      <div className="border border-dashed border-gray-300 p-6 text-center text-sm text-gray-500 dark:border-gray-600 dark:text-gray-400">
        No deployments found.
        {statusFilter && ` (filtered by: ${statusFilter})`}
      </div>
    );
  }

  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between px-1">
        <h3 className="text-sm font-medium text-gray-500 dark:text-gray-400">
          Deployments ({filtered.length})
        </h3>
        {filtered.length > limit && (
          <span className="text-xs text-gray-400">
            Showing {limit} of {filtered.length}
          </span>
        )}
      </div>
      <div className="space-y-2">
        {display.map((deployment) => (
          <DeploymentCard key={deployment.id} deployment={deployment} />
        ))}
      </div>
    </div>
  );
}
