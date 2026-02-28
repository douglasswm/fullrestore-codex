/**
 * Deployment status component.
 * T084 [US1] - Shows current deployment status with progress.
 * Updated for Greptile-inspired aesthetic: sharp corners, forest accents.
 * Enhanced with live infrastructure outputs (Context Lake UX Phase 6).
 */

"use client";

import {
  AlertCircle,
  AlertTriangle,
  CheckCircle,
  Clock,
  Copy,
  ExternalLink,
  Globe,
  HeartPulse,
  Loader2,
  RefreshCw,
  Server,
  XCircle,
} from "lucide-react";
import { useState } from "react";

import type {
  HealthCheckResult,
  HealthStatus,
  InfrastructureOutput,
} from "@/stores/deploymentStore";
import { DeploymentStatus as Status } from "@/stores/deploymentStore";

interface DeploymentStatusProps {
  status: Status;
  liveUrl?: string;
  errorMessage?: string;
  securityScanStatus?: "passed" | "warning" | "error" | "unavailable";
  securityIssuesCount?: number;
  // Context Lake UX additions (Phase 6)
  outputs?: InfrastructureOutput[];
  // Phase 9: Health checks
  healthStatus?: HealthStatus | null;
  healthChecks?: HealthCheckResult[];
  onRetryHealthCheck?: () => void;
}

const STATUS_CONFIG: Record<
  Status,
  { label: string; color: string; icon: string; pulse?: boolean }
> = {
  pending: {
    label: "Pending",
    color: "text-gray-500 bg-gray-100",
    icon: "⏳",
  },
  pending_review: {
    label: "Awaiting Approval",
    color: "text-purple-600 bg-purple-100",
    icon: "👀",
  },
  analyzing: {
    label: "Analyzing",
    color: "text-blue-600 bg-blue-100",
    icon: "🔍",
    pulse: true,
  },
  generating: {
    label: "Generating Configuration",
    color: "text-purple-600 bg-purple-100",
    icon: "⚙️",
    pulse: true,
  },
  provisioning: {
    label: "Provisioning Infrastructure",
    color: "text-amber-600 bg-amber-100",
    icon: "🚀",
    pulse: true,
  },
  live: {
    label: "Live",
    color: "text-forest-600 bg-forest-100",
    icon: "✅",
  },
  completed: {
    label: "Deployed",
    color: "text-forest-600 bg-forest-100",
    icon: "✅",
  },
  failed: {
    label: "Failed",
    color: "text-red-600 bg-red-100",
    icon: "❌",
  },
  cancelled: {
    label: "Cancelled",
    color: "text-gray-600 bg-gray-100",
    icon: "🚫",
  },
  destroying: {
    label: "Destroying",
    color: "text-red-600 bg-red-100",
    icon: "🗑️",
    pulse: true,
  },
  destroyed: {
    label: "Destroyed",
    color: "text-gray-600 bg-gray-100",
    icon: "🗑️",
  },
  unhealthy: {
    label: "Unhealthy",
    color: "text-amber-600 bg-amber-100",
    icon: "⚠️",
  },
};

export function DeploymentStatusBadge({ status }: { status: Status }) {
  const config = STATUS_CONFIG[status];

  return (
    <span
      role="status"
      aria-live="polite"
      aria-atomic="true"
      className={`inline-flex items-center gap-1 px-2 py-1 text-xs font-medium ${config.color} ${
        config.pulse ? "animate-pulse" : ""
      }`}
    >
      <span aria-hidden="true">{config.icon}</span>
      <span>{config.label}</span>
    </span>
  );
}

const PROGRESS_STEPS: Status[] = ["analyzing", "generating", "provisioning"];

function getStepStyle(step: Status, currentStatus: Status, stepIndex: number): string {
  const currentIndex = PROGRESS_STEPS.indexOf(currentStatus);

  if (step === currentStatus) {
    return "bg-blue-500 animate-pulse";
  }
  if (stepIndex < currentIndex) {
    return "bg-forest-500";
  }
  return "bg-gray-300";
}

function getConnectorStyle(stepIndex: number, currentStatus: Status): string {
  const currentIndex = PROGRESS_STEPS.indexOf(currentStatus);
  return stepIndex < currentIndex ? "bg-forest-500" : "bg-gray-300";
}

function ProgressSteps({ currentStatus }: { currentStatus: Status }): JSX.Element {
  return (
    <div className="mt-6 flex items-center gap-2">
      {PROGRESS_STEPS.map((step, i) => (
        <div key={step} className="flex items-center">
          <div className={`h-3 w-3 ${getStepStyle(step, currentStatus, i)}`} />
          {i < PROGRESS_STEPS.length - 1 && (
            <div className={`h-0.5 w-16 ${getConnectorStyle(i, currentStatus)}`} />
          )}
        </div>
      ))}
    </div>
  );
}

function getStatusCardStyles(status: Status, isLive: boolean): string {
  if (isLive) {
    return "border-forest-200 bg-forest-50";
  }
  if (status === "failed") {
    return "border-red-200 bg-red-50";
  }
  return "border-gray-200 bg-white";
}

interface SecurityScanBadgeProps {
  status: "passed" | "warning" | "error" | "unavailable";
  issuesCount?: number;
}

/**
 * Single output row with copy-to-clipboard functionality (Phase 6).
 */
function OutputRow({ output }: { output: InfrastructureOutput }): JSX.Element {
  const [copied, setCopied] = useState(false);

  const handleCopy = () => {
    navigator.clipboard.writeText(output.value);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div className="flex items-center justify-between py-1">
      <div className="flex items-center gap-2">
        {output.type === "ip" && <Server className="h-4 w-4 text-gray-400" />}
        {output.type === "text" && <span className="h-4 w-4 text-gray-400">📋</span>}
        <span className="text-sm text-gray-600">{output.name}:</span>
        <span className="font-mono text-sm text-gray-900">{output.value}</span>
      </div>
      <button
        onClick={handleCopy}
        className="text-gray-400 transition-colors hover:text-gray-600"
        aria-label="Copy to clipboard"
      >
        {copied ? <CheckCircle className="h-4 w-4 text-green-500" /> : <Copy className="h-4 w-4" />}
      </button>
    </div>
  );
}

/**
 * Live infrastructure outputs section (Phase 6).
 */
function LiveOutputsSection({ outputs }: { outputs: InfrastructureOutput[] }): JSX.Element {
  const primaryUrl = outputs.find((o) => o.type === "url");
  const otherOutputs = outputs.filter((o) => o.type !== "url");

  return (
    <div className="mt-4 border border-forest-200 bg-forest-50 p-4">
      <div className="mb-3 flex items-center gap-2">
        <Globe className="h-5 w-5 text-forest-600" />
        <h4 className="text-forest-900 font-medium">Live Infrastructure</h4>
      </div>

      {/* Primary URL - Prominent */}
      {primaryUrl && (
        <div className="mb-3">
          <a
            href={primaryUrl.value}
            target="_blank"
            rel="noopener noreferrer"
            className="hover:text-forest-900 inline-flex items-center gap-2 text-lg font-medium text-forest-700 transition-colors"
          >
            {primaryUrl.value}
            <ExternalLink className="h-4 w-4" />
          </a>
        </div>
      )}

      {/* Other Outputs */}
      {otherOutputs.length > 0 && (
        <div className="space-y-2">
          {otherOutputs.map((output) => (
            <OutputRow key={output.name} output={output} />
          ))}
        </div>
      )}
    </div>
  );
}

/** Health status styling constants (Phase 9). */
const healthStatusStyles: Record<HealthStatus, { container: string }> = {
  pending: { container: "bg-gray-50 border-gray-200" },
  checking: { container: "bg-blue-50 border-blue-200" },
  healthy: { container: "bg-green-50 border-green-200" },
  unhealthy: { container: "bg-red-50 border-red-200" },
  timeout: { container: "bg-amber-50 border-amber-200" },
};

const healthStatusLabels: Record<HealthStatus, string> = {
  pending: "Health Checks Pending",
  checking: "Verifying Application Health...",
  healthy: "Application Healthy",
  unhealthy: "Application Unhealthy",
  timeout: "Health Check Timeout",
};

/**
 * Format relative time for health check display.
 */
function formatRelativeTime(isoString: string): string {
  try {
    const date = new Date(isoString);
    const now = new Date();
    const diffMs = now.getTime() - date.getTime();
    const diffSec = Math.floor(diffMs / 1000);

    if (diffSec < 60) return `${diffSec}s ago`;
    if (diffSec < 3600) return `${Math.floor(diffSec / 60)}m ago`;
    return date.toLocaleTimeString();
  } catch {
    return isoString;
  }
}

/**
 * Single health check row component (Phase 9).
 */
function HealthCheckRow({ check }: { check: HealthCheckResult }): JSX.Element {
  const statusConfig = {
    pending: { Icon: Clock, color: "text-gray-400", bg: "bg-gray-100" },
    passing: { Icon: CheckCircle, color: "text-green-600", bg: "bg-green-100" },
    failing: { Icon: XCircle, color: "text-red-600", bg: "bg-red-100" },
    timeout: { Icon: AlertCircle, color: "text-amber-600", bg: "bg-amber-100" },
  };

  const { Icon, color, bg } = statusConfig[check.status];

  return (
    <div className={`flex items-center justify-between px-3 py-2 ${bg}`}>
      <div className="flex items-center gap-3">
        <Icon className={`h-4 w-4 ${color}`} />
        <div>
          <span className="text-sm font-medium text-gray-900">{check.name}</span>
          <span className="ml-2 text-xs text-gray-500">({check.type})</span>
        </div>
      </div>

      <div className="flex items-center gap-4 text-sm">
        {/* Latency */}
        {check.status === "passing" && check.latencyMs !== undefined && (
          <span className="text-gray-600">{check.latencyMs}ms</span>
        )}

        {/* HTTP Status Code */}
        {check.type === "http" && check.statusCode && (
          <span
            className={`font-mono ${check.statusCode < 400 ? "text-green-600" : "text-red-600"}`}
          >
            {check.statusCode}
          </span>
        )}

        {/* Error message */}
        {check.status === "failing" && check.errorMessage && (
          <span className="max-w-[200px] truncate text-xs text-red-600" title={check.errorMessage}>
            {check.errorMessage}
          </span>
        )}

        {/* Last checked */}
        <span className="text-xs text-gray-400">{formatRelativeTime(check.lastChecked)}</span>
      </div>
    </div>
  );
}

/**
 * Health check section component (Phase 9).
 */
function HealthCheckSection({
  healthStatus,
  healthChecks,
  onRetryHealthCheck,
  outputs,
}: {
  healthStatus: HealthStatus;
  healthChecks?: HealthCheckResult[];
  onRetryHealthCheck?: () => void;
  outputs?: InfrastructureOutput[];
}): JSX.Element {
  const styles = healthStatusStyles[healthStatus];

  return (
    <div className={`mt-4 border p-4 ${styles.container}`}>
      <div className="mb-3 flex items-center justify-between">
        <div className="flex items-center gap-2">
          {healthStatus === "checking" ? (
            <Loader2 className="h-5 w-5 animate-spin text-blue-600" />
          ) : healthStatus === "healthy" ? (
            <HeartPulse className="h-5 w-5 text-green-600" />
          ) : (
            <AlertTriangle className="h-5 w-5 text-red-600" />
          )}
          <h4 className="font-medium">{healthStatusLabels[healthStatus]}</h4>
        </div>

        {/* Retry button for unhealthy/timeout */}
        {(healthStatus === "unhealthy" || healthStatus === "timeout") && onRetryHealthCheck && (
          <button
            onClick={onRetryHealthCheck}
            className="flex items-center gap-1 border border-gray-300 px-3 py-1.5 text-sm font-medium text-gray-700 hover:bg-gray-100"
          >
            <RefreshCw className="h-4 w-4" />
            Retry
          </button>
        )}
      </div>

      {/* Health Check Details */}
      {healthChecks && healthChecks.length > 0 && (
        <div className="space-y-2">
          {healthChecks.map((check) => (
            <HealthCheckRow key={check.id} check={check} />
          ))}
        </div>
      )}

      {/* Warning for unhealthy but provisioned infrastructure */}
      {healthStatus === "unhealthy" && (
        <div className="mt-4 border border-amber-200 bg-amber-50 p-4">
          <div className="flex items-start gap-3">
            <AlertTriangle className="mt-0.5 h-5 w-5 text-amber-600" />
            <div>
              <h4 className="font-medium text-amber-900">
                Infrastructure Provisioned, App Not Responding
              </h4>
              <p className="mt-1 text-sm text-amber-700">
                The infrastructure was created successfully, but the application is not responding
                to health checks. This could mean the application is still starting up, or there may
                be a configuration issue.
              </p>
              <div className="mt-3 flex gap-2">
                {onRetryHealthCheck && (
                  <button
                    onClick={onRetryHealthCheck}
                    className="flex items-center gap-1 border border-amber-300 px-3 py-1.5 text-sm font-medium text-amber-700 hover:bg-amber-100"
                  >
                    <RefreshCw className="h-4 w-4" />
                    Retry Health Check
                  </button>
                )}
                {outputs?.find((o) => o.type === "url") && (
                  <button
                    onClick={() =>
                      window.open(outputs?.find((o) => o.type === "url")?.value, "_blank")
                    }
                    className="flex items-center gap-1 px-3 py-1.5 text-sm font-medium text-gray-700 hover:bg-gray-100"
                  >
                    <ExternalLink className="h-4 w-4" />
                    Open App Manually
                  </button>
                )}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function SecurityScanBadge({ status, issuesCount }: SecurityScanBadgeProps): JSX.Element {
  const count = issuesCount ?? 0;

  switch (status) {
    case "passed":
      return <span className="text-sm text-forest-600">✓ Passed</span>;
    case "warning":
      return <span className="text-sm text-amber-600">⚠ {count} issue(s) found (see PR)</span>;
    case "error":
      return <span className="text-sm text-red-600">✗ {count} blocking issue(s)</span>;
    case "unavailable":
    default:
      return <span className="text-sm text-gray-500">Unavailable</span>;
  }
}

export function DeploymentStatusCard({
  status,
  liveUrl,
  errorMessage,
  securityScanStatus,
  securityIssuesCount,
  outputs,
  healthStatus,
  healthChecks,
  onRetryHealthCheck,
}: DeploymentStatusProps) {
  const config = STATUS_CONFIG[status];
  const isInProgress = ["analyzing", "generating", "provisioning"].includes(status);
  const isLive = status === "live" || status === "completed";

  return (
    <div
      className={`border p-6 ${getStatusCardStyles(status, isLive)}`}
      role="region"
      aria-label="Deployment status"
    >
      {/* Status announcement for screen readers (NFR-007) */}
      <div aria-live="polite" aria-atomic="true" className="sr-only">
        Deployment status: {config.label}
        {isLive && liveUrl && `. Live at ${liveUrl}`}
        {status === "failed" && errorMessage && `. Error: ${errorMessage}`}
      </div>

      <div className="flex items-center gap-4">
        <div
          className={`flex h-16 w-16 items-center justify-center text-3xl ${
            isInProgress ? "animate-pulse" : ""
          }`}
          aria-hidden="true"
        >
          {config.icon}
        </div>

        <div className="flex-1">
          <h3 className="text-lg font-semibold text-gray-900">{config.label}</h3>

          {isInProgress && <p className="text-sm text-gray-600">This may take a few minutes...</p>}

          {isLive && liveUrl && (
            <div className="mt-2">
              <a
                href={liveUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-2 text-forest-600 hover:text-forest-700"
              >
                <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    strokeWidth={2}
                    d="M10 6H6a2 2 0 00-2 2v10a2 2 0 002 2h10a2 2 0 002-2v-4M14 4h6m0 0v6m0-6L10 14"
                  />
                </svg>
                {liveUrl}
              </a>
            </div>
          )}

          {status === "failed" && errorMessage && (
            <div className="mt-2">
              <p className="text-sm text-red-600">{errorMessage}</p>
            </div>
          )}

          {/* Security Scan Status */}
          {securityScanStatus && (
            <div className="mt-2">
              <span className="text-sm font-medium text-gray-700">Security Scan: </span>
              <SecurityScanBadge status={securityScanStatus} issuesCount={securityIssuesCount} />
            </div>
          )}
        </div>

        {isInProgress && (
          <div className="h-8 w-8 animate-spin border-4 border-blue-500 border-t-transparent"></div>
        )}
      </div>

      {/* Progress Steps */}
      {isInProgress && <ProgressSteps currentStatus={status} />}

      {/* Live Infrastructure Outputs (Phase 6) */}
      {isLive && outputs && outputs.length > 0 && <LiveOutputsSection outputs={outputs} />}

      {/* Health Check Section (Phase 9) */}
      {isLive && healthStatus && (
        <HealthCheckSection
          healthStatus={healthStatus}
          healthChecks={healthChecks}
          onRetryHealthCheck={onRetryHealthCheck}
          outputs={outputs}
        />
      )}
    </div>
  );
}
