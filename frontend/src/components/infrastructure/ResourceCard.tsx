/**
 * Resource card component.
 * T135 [US3] - Displays infrastructure resource state.
 * Updated for Greptile-inspired aesthetic: sharp corners, forest accents.
 */

import { formatRelativeTime } from "@/lib/utils";
import { InfrastructureState } from "@/services/infrastructure";

interface ResourceCardProps {
  resource: InfrastructureState;
  onCheckDrift?: (deploymentId: string) => void;
}

export function ResourceCard({ resource, onCheckDrift }: ResourceCardProps) {
  // Get display name from state_data if available, otherwise use resource_id
  const displayName =
    ((resource.state_data as Record<string, unknown>)?.name as string) || resource.resource_id;

  const getStatusColor = (isHealthy: boolean, hasDrift: boolean) => {
    if (!isHealthy) return "text-red-600 bg-red-100";
    if (hasDrift) return "text-amber-600 bg-amber-100";
    return "text-forest-600 bg-forest-100";
  };

  const getStatusText = (isHealthy: boolean, hasDrift: boolean) => {
    if (!isHealthy) return "Unhealthy";
    if (hasDrift) return "Drift Detected";
    return "Healthy";
  };

  const getProviderIcon = (provider: string) => {
    switch (provider.toLowerCase()) {
      case "digitalocean":
        return (
          <svg className="h-5 w-5" viewBox="0 0 24 24" fill="currentColor">
            <path d="M12 0C5.37 0 0 5.37 0 12c0 5.02 3.11 9.32 7.5 11.1v-3.56c-2.94-.56-5-3.18-5-6.04v-1h4v1c0 1.66.84 3 2 3v-4h-4V9.5c0-1.66.84-3 2-3v4h4v-4c1.16 0 2 1.34 2 3v3h-4v4c1.16 0 2-1.34 2-3v-1h4v1c0 2.86-2.06 5.48-5 6.04v3.56c4.39-1.78 7.5-6.08 7.5-11.1C24 5.37 18.63 0 12 0z" />
          </svg>
        );
      case "cloudflare":
        return (
          <svg className="h-5 w-5" viewBox="0 0 24 24" fill="currentColor">
            <path d="M16.5 5.5c1.93 0 3.5 1.57 3.5 3.5 0 .28-.03.55-.1.82l.2.02c2.21 0 4 1.79 4 4s-1.79 4-4 4H6c-2.76 0-5-2.24-5-5 0-2.64 2.05-4.78 4.65-4.96C6.61 5.71 9.11 4 12 4c2.56 0 4.8 1.38 6.02 3.44.15-.04.31-.06.48-.06z" />
          </svg>
        );
      default:
        return (
          <svg className="h-5 w-5" viewBox="0 0 24 24" fill="currentColor">
            <path d="M19 3H5c-1.1 0-2 .9-2 2v14c0 1.1.9 2 2 2h14c1.1 0 2-.9 2-2V5c0-1.1-.9-2-2-2zm0 16H5V5h14v14z" />
          </svg>
        );
    }
  };

  return (
    <div className="border border-gray-200 bg-white p-4 transition-shadow hover:shadow-md">
      <div className="flex items-start justify-between">
        <div className="flex items-center gap-3">
          <div className="text-gray-600">{getProviderIcon(resource.provider)}</div>
          <div>
            <h3 className="font-semibold text-gray-900">{displayName}</h3>
            <p className="text-sm text-gray-500">
              {resource.provider} / {resource.resource_type}
            </p>
          </div>
        </div>

        <span
          className={`px-2.5 py-0.5 text-xs font-medium ${getStatusColor(
            resource.is_healthy,
            resource.has_drift
          )}`}
        >
          {getStatusText(resource.is_healthy, resource.has_drift)}
        </span>
      </div>

      <div className="mt-4 grid grid-cols-2 gap-4 text-sm">
        <div>
          <span className="text-gray-500">Deployment</span>
          <p className="truncate font-mono text-xs text-gray-900">{resource.deployment_id}</p>
        </div>
        <div>
          <span className="text-gray-500">Last Synced</span>
          <p className="text-gray-900">{formatRelativeTime(resource.last_synced_at)}</p>
        </div>
      </div>

      {resource.has_drift && (
        <div className="mt-4 bg-amber-50 p-3" data-testid="drift-indicator">
          <div className="flex items-center gap-2 text-amber-800">
            <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth={2}
                d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z"
              />
            </svg>
            <span className="text-sm font-medium">
              Configuration has drifted from expected state
            </span>
          </div>
        </div>
      )}

      <div className="mt-4 flex gap-2">
        {onCheckDrift && (
          <button
            onClick={() => onCheckDrift(resource.deployment_id)}
            className="text-sm text-forest-600 hover:text-forest-700"
          >
            Check Drift
          </button>
        )}
        <button className="text-sm text-gray-600 hover:text-gray-700">View Details</button>
      </div>
    </div>
  );
}
