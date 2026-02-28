"use client";

import { AlertTriangle, RefreshCw } from "lucide-react";
import Link from "next/link";

interface GenerativeDriftAlertProps {
  deployment_id: string;
  drifted_resources?: string[];
  message?: string;
}

export function GenerativeDriftAlert({
  deployment_id,
  drifted_resources = [],
  message,
}: GenerativeDriftAlertProps) {
  return (
    <div className="border border-amber-200 bg-amber-50 p-4 dark:border-amber-800 dark:bg-amber-950">
      <div className="flex items-center gap-2">
        <AlertTriangle className="h-5 w-5 text-amber-600" />
        <h3 className="text-sm font-medium text-amber-800 dark:text-amber-200">
          Infrastructure Drift Detected
        </h3>
      </div>

      {message && <p className="mt-2 text-sm text-amber-700 dark:text-amber-300">{message}</p>}

      {drifted_resources.length > 0 && (
        <div className="mt-3">
          <p className="text-xs font-medium text-amber-700 dark:text-amber-300">
            Affected resources:
          </p>
          <ul className="mt-1 space-y-1">
            {drifted_resources.map((resource) => (
              <li
                key={resource}
                className="flex items-center gap-2 text-xs text-amber-600 dark:text-amber-400"
              >
                <RefreshCw className="h-3 w-3" />
                {resource}
              </li>
            ))}
          </ul>
        </div>
      )}

      <div className="mt-3">
        <Link
          href={`/deployments/${deployment_id}`}
          className="text-xs text-amber-700 hover:underline dark:text-amber-300"
        >
          View deployment details
        </Link>
      </div>
    </div>
  );
}
