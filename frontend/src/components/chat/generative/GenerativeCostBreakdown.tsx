"use client";

import { DollarSign } from "lucide-react";
import { useEffect } from "react";

import { useDeploymentStore } from "@/stores/deploymentStore";

export function GenerativeCostBreakdown() {
  const { deployments, fetchDeployments, isLoading } = useDeploymentStore();

  useEffect(() => {
    fetchDeployments();
  }, [fetchDeployments]);

  if (isLoading) {
    return <div className="h-32 animate-pulse rounded bg-gray-100 dark:bg-gray-800" />;
  }

  const liveDeployments = deployments.filter((d) => d.status === "live");

  if (liveDeployments.length === 0) {
    return (
      <div className="border border-dashed border-gray-300 p-6 text-center text-sm text-gray-500 dark:border-gray-600 dark:text-gray-400">
        No active deployments to show cost for.
      </div>
    );
  }

  const byProvider = liveDeployments.reduce(
    (acc, d) => {
      const key = d.provider || "unknown";
      if (!acc[key]) acc[key] = [];
      acc[key].push(d);
      return acc;
    },
    {} as Record<string, typeof liveDeployments>
  );

  const providerEntries = Object.entries(byProvider);
  const providerCount = providerEntries.length;

  return (
    <div className="space-y-3">
      <div className="flex items-center gap-2">
        <DollarSign className="h-4 w-4 text-forest-500" />
        <h3 className="text-sm font-medium text-gray-500 dark:text-gray-400">Cost Breakdown</h3>
      </div>

      <div className="divide-y divide-gray-200 border border-gray-200 bg-white dark:divide-gray-700 dark:border-gray-700 dark:bg-gray-900">
        <div className="grid grid-cols-3 px-4 py-2 text-xs font-medium uppercase tracking-wider text-gray-500">
          <div>Provider</div>
          <div className="text-center">Resources</div>
          <div className="text-right">Deployments</div>
        </div>

        {providerEntries.map(([provider, providerDeployments]) => (
          <div key={provider} className="grid grid-cols-3 px-4 py-3 text-sm">
            <div className="font-medium text-gray-900 dark:text-white">{provider}</div>
            <div className="text-center text-gray-600 dark:text-gray-300">
              {providerDeployments.length} active
            </div>
            <div className="text-right text-gray-500">
              {providerDeployments.map((d) => d.repository_url).join(", ")}
            </div>
          </div>
        ))}

        <div className="grid grid-cols-3 bg-gray-50 px-4 py-3 text-sm font-medium dark:bg-gray-800">
          <div className="text-gray-900 dark:text-white">Total</div>
          <div className="text-center text-gray-900 dark:text-white">
            {liveDeployments.length} active
          </div>
          <div className="text-right text-gray-500">
            across {providerCount} provider{providerCount !== 1 ? "s" : ""}
          </div>
        </div>
      </div>
    </div>
  );
}
