"use client";

import { Activity, AlertTriangle, CheckCircle, Server } from "lucide-react";
import { useEffect } from "react";

import { useDeploymentStore } from "@/stores/deploymentStore";

export function GenerativeInfraOverview() {
  const { deployments, fetchDeployments, isLoading } = useDeploymentStore();

  useEffect(() => {
    fetchDeployments();
  }, [fetchDeployments]);

  if (isLoading) {
    return <div className="h-40 animate-pulse rounded bg-gray-100 dark:bg-gray-800" />;
  }

  const live = deployments.filter((d) => d.status === "live");
  const failed = deployments.filter((d) => d.status === "failed");
  const provisioning = deployments.filter((d) =>
    ["pending", "analyzing", "generating", "provisioning"].includes(d.status)
  );

  const stats = [
    {
      label: "Live",
      value: live.length,
      icon: CheckCircle,
      color: "text-green-600",
      bg: "bg-green-50 dark:bg-green-950",
    },
    {
      label: "In Progress",
      value: provisioning.length,
      icon: Activity,
      color: "text-blue-600",
      bg: "bg-blue-50 dark:bg-blue-950",
    },
    {
      label: "Failed",
      value: failed.length,
      icon: AlertTriangle,
      color: "text-red-600",
      bg: "bg-red-50 dark:bg-red-950",
    },
    {
      label: "Total",
      value: deployments.length,
      icon: Server,
      color: "text-gray-600 dark:text-gray-300",
      bg: "bg-gray-50 dark:bg-gray-800",
    },
  ];

  return (
    <div className="space-y-3">
      <h3 className="text-sm font-medium text-gray-500 dark:text-gray-400">
        Infrastructure Overview
      </h3>

      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        {stats.map((stat) => (
          <div
            key={stat.label}
            className={`${stat.bg} flex items-center gap-3 border border-gray-200 px-3 py-3 dark:border-gray-700`}
          >
            <stat.icon className={`h-5 w-5 ${stat.color}`} />
            <div>
              <div className="text-lg font-bold text-gray-900 dark:text-white">{stat.value}</div>
              <div className="text-xs text-gray-500">{stat.label}</div>
            </div>
          </div>
        ))}
      </div>

      {live.length > 0 && (
        <div className="space-y-1">
          <h4 className="text-xs font-medium uppercase tracking-wider text-gray-400">
            Live Resources
          </h4>
          {live.map((d) => (
            <div
              key={d.id}
              className="flex items-center justify-between border border-gray-200 bg-white px-3 py-2 text-sm dark:border-gray-700 dark:bg-gray-900"
            >
              <div className="flex items-center gap-2">
                <span className="h-2 w-2 rounded-full bg-green-500" />
                <span className="font-medium text-gray-900 dark:text-white">
                  {d.repository_url}
                </span>
              </div>
              <span className="text-xs text-gray-500">{d.provider}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
