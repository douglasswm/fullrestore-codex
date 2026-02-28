"use client";

import { ExternalLink, Loader2 } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";

import { deploymentsService } from "@/services/deployments";
import { Deployment } from "@/stores/deploymentStore";

interface GenerativeDeploymentDetailProps {
  deployment_id: string;
}

const STATUS_COLORS: Record<string, string> = {
  live: "bg-green-100 text-green-800 dark:bg-green-900 dark:text-green-200",
  failed: "bg-red-100 text-red-800 dark:bg-red-900 dark:text-red-200",
  pending: "bg-yellow-100 text-yellow-800 dark:bg-yellow-900 dark:text-yellow-200",
  destroyed: "bg-gray-100 text-gray-800 dark:bg-gray-800 dark:text-gray-300",
};

export function GenerativeDeploymentDetail({ deployment_id }: GenerativeDeploymentDetailProps) {
  const [deployment, setDeployment] = useState<Deployment | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    deploymentsService
      .get(deployment_id)
      .then((d) => setDeployment(d))
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load deployment"))
      .finally(() => setIsLoading(false));
  }, [deployment_id]);

  if (isLoading) {
    return (
      <div className="flex items-center gap-2 p-4 text-sm text-gray-500">
        <Loader2 className="h-4 w-4 animate-spin" />
        Loading deployment...
      </div>
    );
  }

  if (error || !deployment) {
    return (
      <div className="border border-red-200 bg-red-50 p-4 text-sm text-red-600 dark:border-red-800 dark:bg-red-950 dark:text-red-400">
        {error || "Deployment not found"}
      </div>
    );
  }

  const statusColor = STATUS_COLORS[deployment.status] || STATUS_COLORS.pending;

  return (
    <div className="border border-gray-200 bg-white p-4 dark:border-gray-700 dark:bg-gray-900">
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-medium text-gray-900 dark:text-white">
          {deployment.repository_url || deployment.id}
        </h3>
        <span
          className={`inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium ${statusColor}`}
        >
          {deployment.status}
        </span>
      </div>

      <div className="mt-3 grid grid-cols-2 gap-3 text-xs text-gray-500 dark:text-gray-400">
        {deployment.provider && (
          <div>
            <span className="font-medium">Provider:</span> {deployment.provider}
          </div>
        )}
        {deployment.region && (
          <div>
            <span className="font-medium">Region:</span> {deployment.region}
          </div>
        )}
        {deployment.created_at && (
          <div>
            <span className="font-medium">Created:</span>{" "}
            {new Date(deployment.created_at).toLocaleDateString()}
          </div>
        )}
        {deployment.live_url && (
          <div>
            <a
              href={deployment.live_url}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1 text-forest-600 hover:underline"
            >
              <ExternalLink className="h-3 w-3" />
              Live URL
            </a>
          </div>
        )}
      </div>

      <div className="mt-3">
        <Link
          href={`/deployments/${deployment.id}`}
          className="text-xs text-forest-600 hover:underline"
        >
          View full details
        </Link>
      </div>
    </div>
  );
}
