/**
 * Infrastructure overview component.
 * T134 [US3] - Displays infrastructure summary stats.
 * Updated for Greptile-inspired aesthetic: sharp corners, forest accents.
 */

import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { InfrastructureDashboard } from "@/services/infrastructure";

interface InfrastructureOverviewProps {
  dashboard: InfrastructureDashboard;
  onSync?: () => void;
  isSyncing?: boolean;
}

export function InfrastructureOverview({
  dashboard,
  onSync,
  isSyncing,
}: InfrastructureOverviewProps) {
  const formatLastSynced = (dateStr: string | null) => {
    if (!dateStr) return "Never";
    const date = new Date(dateStr);
    return date.toLocaleString();
  };

  return (
    <div className="space-y-6">
      {/* Summary Stats */}
      <div className="grid gap-6 md:grid-cols-4">
        <div className="border border-gray-200 bg-white p-6">
          <div className="font-display text-3xl font-bold text-gray-900">
            {dashboard.total_deployments}
          </div>
          <div className="text-gray-600">Total Deployments</div>
        </div>

        <div className="border border-gray-200 bg-white p-6">
          <div className="font-display text-3xl font-bold text-gray-900">
            {dashboard.total_resources}
          </div>
          <div className="text-gray-600">Total Resources</div>
        </div>

        <div className="border border-gray-200 bg-white p-6">
          <div className="font-display text-3xl font-bold text-forest-600">
            {dashboard.healthy_resources}
          </div>
          <div className="text-gray-600">Healthy</div>
        </div>

        <div className="border border-gray-200 bg-white p-6">
          <div className="font-display text-3xl font-bold text-amber-600">
            {dashboard.drift_count}
          </div>
          <div className="text-gray-600">Drift Detected</div>
        </div>
      </div>

      {/* Provider Breakdown */}
      <div className="border border-gray-200 bg-white p-6">
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-lg font-semibold text-gray-900">Providers</h2>
          <div className="flex items-center gap-4">
            <span className="text-sm text-gray-500">
              Last synced: {formatLastSynced(dashboard.last_synced_at)}
            </span>
            {onSync && (
              <button
                onClick={onSync}
                disabled={isSyncing}
                className="flex items-center gap-2 bg-forest-500 px-4 py-2 text-white hover:bg-forest-600 disabled:cursor-not-allowed disabled:opacity-50"
              >
                {isSyncing ? (
                  <>
                    <LoadingSpinner size="sm" />
                    Syncing...
                  </>
                ) : (
                  <>
                    <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                      <path
                        strokeLinecap="round"
                        strokeLinejoin="round"
                        strokeWidth={2}
                        d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15"
                      />
                    </svg>
                    Sync Now
                  </>
                )}
              </button>
            )}
          </div>
        </div>

        {dashboard.providers.length === 0 ? (
          <p className="py-8 text-center text-gray-500">No providers configured yet</p>
        ) : (
          <div className="grid gap-4 md:grid-cols-3">
            {dashboard.providers.map((provider) => (
              <div key={provider.provider} className="bg-gray-50 p-4">
                <div className="mb-3 flex items-center gap-3">
                  <div className="flex h-10 w-10 items-center justify-center border border-gray-200 bg-white">
                    <ProviderIcon provider={provider.provider} />
                  </div>
                  <div>
                    <h3 className="font-medium capitalize text-gray-900">{provider.provider}</h3>
                    <p className="text-sm text-gray-500">{provider.deployment_count} deployments</p>
                  </div>
                </div>

                <div className="flex items-center gap-4 text-sm">
                  <div>
                    <span className="text-gray-500">Resources</span>
                    <p className="font-semibold text-gray-900">{provider.resource_count}</p>
                  </div>
                  <div>
                    <span className="text-gray-500">Healthy</span>
                    <p className="font-semibold text-forest-600">{provider.healthy_count}</p>
                  </div>
                  <div>
                    <span className="text-gray-500">Issues</span>
                    <p className="font-semibold text-red-600">
                      {provider.resource_count - provider.healthy_count}
                    </p>
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

function ProviderIcon({ provider }: { provider: string }) {
  switch (provider.toLowerCase()) {
    case "digitalocean":
      return (
        <svg className="h-6 w-6 text-blue-600" viewBox="0 0 24 24" fill="currentColor">
          <path d="M12 0C5.37 0 0 5.37 0 12c0 5.02 3.11 9.32 7.5 11.1v-3.56c-2.94-.56-5-3.18-5-6.04v-1h4v1c0 1.66.84 3 2 3v-4h-4V9.5c0-1.66.84-3 2-3v4h4v-4c1.16 0 2 1.34 2 3v3h-4v4c1.16 0 2-1.34 2-3v-1h4v1c0 2.86-2.06 5.48-5 6.04v3.56c4.39-1.78 7.5-6.08 7.5-11.1C24 5.37 18.63 0 12 0z" />
        </svg>
      );
    case "cloudflare":
      return (
        <svg className="h-6 w-6 text-orange-500" viewBox="0 0 24 24" fill="currentColor">
          <path d="M16.5 5.5c1.93 0 3.5 1.57 3.5 3.5 0 .28-.03.55-.1.82l.2.02c2.21 0 4 1.79 4 4s-1.79 4-4 4H6c-2.76 0-5-2.24-5-5 0-2.64 2.05-4.78 4.65-4.96C6.61 5.71 9.11 4 12 4c2.56 0 4.8 1.38 6.02 3.44.15-.04.31-.06.48-.06z" />
        </svg>
      );
    default:
      return (
        <svg className="h-6 w-6 text-gray-500" viewBox="0 0 24 24" fill="currentColor">
          <path d="M19 3H5c-1.1 0-2 .9-2 2v14c0 1.1.9 2 2 2h14c1.1 0 2-.9 2-2V5c0-1.1-.9-2-2-2zm0 16H5V5h14v14z" />
        </svg>
      );
  }
}
