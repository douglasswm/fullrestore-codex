/**
 * Deployment timeline component.
 * T150 [US4] - Displays deployment version history with commit tracking.
 *
 * Implements FR-037: Display commit SHA and message that triggered deployment.
 */

import { formatRelativeTime } from "@/lib/utils";
import { TriggerType } from "@/stores/deploymentStore";

export interface DeploymentHistoryEntry {
  version: number;
  commit_sha?: string;
  commit_message?: string;
  triggered_by: TriggerType;
  deployed_at: string;
  status: "live" | "superseded" | "failed" | "rolled_back";
  live_url?: string;
}

interface DeploymentTimelineProps {
  history: DeploymentHistoryEntry[];
  currentVersion: number;
}

/**
 * Icon for trigger type in timeline.
 */
function TriggerIcon({ triggeredBy }: { triggeredBy: TriggerType }) {
  // Different icons for different trigger types
  switch (triggeredBy) {
    case "push":
      return (
        <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
          <path
            strokeLinecap="round"
            strokeLinejoin="round"
            strokeWidth={2}
            d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-8l-4-4m0 0L8 8m4-4v12"
          />
        </svg>
      );
    case "rollback":
      return (
        <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
          <path
            strokeLinecap="round"
            strokeLinejoin="round"
            strokeWidth={2}
            d="M3 10h10a8 8 0 018 8v2M3 10l6 6m-6-6l6-6"
          />
        </svg>
      );
    case "webhook":
      return (
        <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
          <path
            strokeLinecap="round"
            strokeLinejoin="round"
            strokeWidth={2}
            d="M13.828 10.172a4 4 0 00-5.656 0l-4 4a4 4 0 105.656 5.656l1.102-1.101m-.758-4.899a4 4 0 005.656 0l4-4a4 4 0 00-5.656-5.656l-1.1 1.1"
          />
        </svg>
      );
    default:
      // Manual
      return (
        <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
          <path
            strokeLinecap="round"
            strokeLinejoin="round"
            strokeWidth={2}
            d="M15 15l-2 5L9 9l11 4-5 2zm0 0l5 5M7.188 2.239l.777 2.897M5.136 7.965l-2.898-.777M13.95 4.05l-2.122 2.122m-5.657 5.656l-2.12 2.122"
          />
        </svg>
      );
  }
}

/**
 * Get color classes for status indicators.
 */
function getStatusColors(status: DeploymentHistoryEntry["status"]): {
  dot: string;
  line: string;
  badge: string;
} {
  switch (status) {
    case "live":
      return {
        dot: "bg-green-500",
        line: "bg-green-200",
        badge: "bg-green-100 text-green-700",
      };
    case "superseded":
      return {
        dot: "bg-gray-400",
        line: "bg-gray-200",
        badge: "bg-gray-100 text-gray-600",
      };
    case "failed":
      return {
        dot: "bg-red-500",
        line: "bg-red-200",
        badge: "bg-red-100 text-red-700",
      };
    case "rolled_back":
      return {
        dot: "bg-orange-500",
        line: "bg-orange-200",
        badge: "bg-orange-100 text-orange-700",
      };
  }
}

/**
 * Format trigger type for display.
 */
function formatTriggerType(triggeredBy: TriggerType): string {
  const labels: Record<TriggerType, string> = {
    manual: "Manually triggered",
    push: "Triggered by push",
    webhook: "Triggered by webhook",
    rollback: "Rolled back",
  };
  return labels[triggeredBy];
}

/**
 * Single timeline entry component.
 */
function TimelineEntry({
  entry,
  isFirst,
  isLast,
  isCurrent,
}: {
  entry: DeploymentHistoryEntry;
  isFirst: boolean;
  isLast: boolean;
  isCurrent: boolean;
}) {
  const colors = getStatusColors(entry.status);
  const shortSha = entry.commit_sha?.substring(0, 7);

  return (
    <div className="relative flex gap-4">
      {/* Timeline line and dot */}
      <div className="flex flex-col items-center">
        {/* Top line */}
        {!isFirst && <div className={`h-4 w-0.5 ${colors.line}`} />}
        {/* Dot */}
        <div
          className={`h-3 w-3 rounded-full ${colors.dot} ${
            isCurrent ? "ring-2 ring-green-500 ring-offset-2" : ""
          }`}
        />
        {/* Bottom line */}
        {!isLast && <div className={`min-h-[2rem] w-0.5 flex-1 ${colors.line}`} />}
      </div>

      {/* Entry content */}
      <div className="flex-1 pb-4">
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-semibold text-gray-900">v{entry.version}</span>
          <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${colors.badge}`}>
            {entry.status === "live" ? "Current" : entry.status}
          </span>
          <span
            data-trigger-type={entry.triggered_by}
            className="inline-flex items-center gap-1 text-xs text-gray-500"
          >
            <TriggerIcon triggeredBy={entry.triggered_by} />
            {formatTriggerType(entry.triggered_by)}
          </span>
        </div>

        {/* Commit info (FR-037) */}
        {entry.commit_sha && (
          <div className="mt-1 flex items-center gap-2 text-sm">
            <code className="rounded bg-gray-100 px-1.5 py-0.5 font-mono text-xs">{shortSha}</code>
            {entry.commit_message && (
              <span className="max-w-md truncate text-gray-600">
                {entry.commit_message.length > 60
                  ? `${entry.commit_message.substring(0, 60)}...`
                  : entry.commit_message}
              </span>
            )}
          </div>
        )}

        {/* Timestamp */}
        <div className="mt-1 text-xs text-gray-500">{formatRelativeTime(entry.deployed_at)}</div>

        {/* Live URL for current version */}
        {entry.status === "live" && entry.live_url && (
          <div className="mt-2">
            <a
              href={entry.live_url}
              target="_blank"
              rel="noopener noreferrer"
              className="text-sm text-forest-600 hover:text-forest-700"
            >
              {entry.live_url}
            </a>
          </div>
        )}
      </div>
    </div>
  );
}

/**
 * Deployment timeline showing version history.
 */
export function DeploymentTimeline({ history, currentVersion }: DeploymentTimelineProps) {
  if (!history || history.length === 0) {
    return <div className="py-8 text-center text-gray-500">No deployment history available</div>;
  }

  // Sort by version descending (newest first)
  const sortedHistory = [...history].sort((a, b) => b.version - a.version);

  return (
    <div className="flow-root">
      <div className="relative">
        {sortedHistory.map((entry, index) => (
          <TimelineEntry
            key={entry.version}
            entry={entry}
            isFirst={index === 0}
            isLast={index === sortedHistory.length - 1}
            isCurrent={entry.version === currentVersion}
          />
        ))}
      </div>
    </div>
  );
}

/**
 * Compact version of timeline for card views.
 */
export function DeploymentTimelineCompact({
  history,
  maxItems = 3,
}: {
  history: DeploymentHistoryEntry[];
  maxItems?: number;
}) {
  if (!history || history.length === 0) {
    return null;
  }

  const sortedHistory = [...history].sort((a, b) => b.version - a.version).slice(0, maxItems);

  const hasMore = history.length > maxItems;

  return (
    <div className="space-y-2">
      {sortedHistory.map((entry) => {
        const shortSha = entry.commit_sha?.substring(0, 7);
        const colors = getStatusColors(entry.status);

        return (
          <div key={entry.version} className="flex items-center gap-2 text-sm">
            <div className={`h-2 w-2 rounded-full ${colors.dot}`} />
            <span className="font-medium">v{entry.version}</span>
            {shortSha && (
              <code className="rounded bg-gray-100 px-1 font-mono text-xs">{shortSha}</code>
            )}
            <span className="text-xs text-gray-500">{formatRelativeTime(entry.deployed_at)}</span>
          </div>
        );
      })}
      {hasMore && (
        <div className="text-xs text-gray-500">+{history.length - maxItems} more versions</div>
      )}
    </div>
  );
}
