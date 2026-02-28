/**
 * Approval card component for infrastructure proposals.
 * Provides human-in-the-loop approval workflow with risk-tiered confirmation.
 * Enhanced with AI reasoning, security badges, and cost breakdown (Context Lake UX).
 */

"use client";

import {
  AlertTriangle,
  Brain,
  DollarSign,
  ExternalLink,
  Eye,
  GitBranch,
  GitMerge,
  GitPullRequest,
  Loader2,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  ShieldX,
} from "lucide-react";
import { useEffect, useState } from "react";

import { Button } from "@/components/ui/Button";
import type { PRStatus, ValidationResult } from "@/stores/deploymentStore";

export type RiskLevel = "low" | "medium" | "high" | "critical";

interface Resource {
  id: string;
  name: string;
  type: string;
  monthly_cost_usd: number;
}

interface ApprovalCardProps {
  deploymentId: string;
  sessionId: string;
  resources: Resource[];
  totalMonthlyCost: number;
  riskLevel?: RiskLevel;
  environment?: string;
  planOutput?: string;
  onApprove: () => Promise<void>;
  onReject: (feedback: string) => Promise<void>;
  isLoading?: boolean;
  // Context Lake UX additions (Phases 3-5)
  aiReasoning?: string;
  warnings?: string[];
  validationResult?: ValidationResult;
  costBreakdown?: Record<string, number>;
  // Phase 7: Rejection/regeneration workflow
  isRegenerating?: boolean;
  regenerationAttempt?: number;
  // Phase 8: GitOps PR workflow
  gitOpsEnabled?: boolean;
  prStatus?: PRStatus | null;
  onCreatePR?: () => Promise<void>;
  onMergeAndDeploy?: () => Promise<void>;
}

/**
 * Risk level badge component.
 */
function RiskBadge({ level }: { level: RiskLevel }) {
  const styles: Record<RiskLevel, string> = {
    low: "bg-green-100 text-green-700 dark:bg-green-900/50 dark:text-green-300",
    medium: "bg-yellow-100 text-yellow-700 dark:bg-yellow-900/50 dark:text-yellow-300",
    high: "bg-orange-100 text-orange-700 dark:bg-orange-900/50 dark:text-orange-300",
    critical: "bg-red-100 text-red-700 dark:bg-red-900/50 dark:text-red-300",
  };

  const labels: Record<RiskLevel, string> = {
    low: "Low Risk",
    medium: "Medium Risk",
    high: "High Risk",
    critical: "Critical",
  };

  return (
    <span
      className={`inline-flex items-center px-2 py-0.5 text-xs font-medium ${styles[level]}`}
      data-testid="risk-badge"
    >
      {labels[level]}
    </span>
  );
}

/**
 * Resource list item.
 */
function ResourceItem({ resource }: { resource: Resource }) {
  const typeIcons: Record<string, string> = {
    droplet: "💧",
    database: "🗄️",
    load_balancer: "⚖️",
    kubernetes: "☸️",
    spaces_bucket: "📦",
    container_registry: "📋",
  };

  return (
    <div className="flex items-center justify-between py-2">
      <div className="flex items-center gap-2">
        <span>{typeIcons[resource.type] || "📌"}</span>
        <div>
          <p className="text-sm font-medium text-gray-900 dark:text-gray-100">{resource.name}</p>
          <p className="text-xs text-gray-500 dark:text-gray-400">{resource.type}</p>
        </div>
      </div>
      <span className="text-sm font-medium text-gray-700 dark:text-gray-300">
        ${resource.monthly_cost_usd.toFixed(2)}/mo
      </span>
    </div>
  );
}

/**
 * Confirmation modal for high-risk actions.
 */
function ConfirmationModal({
  riskLevel,
  onConfirm,
  onCancel,
}: {
  riskLevel: RiskLevel;
  onConfirm: () => void;
  onCancel: () => void;
}) {
  const [confirmText, setConfirmText] = useState("");
  const [countdown, setCountdown] = useState(riskLevel === "critical" ? 5 : 0);

  const isCritical = riskLevel === "critical";
  const requiresText = isCritical;
  const expectedText = "deploy";
  const canConfirm =
    (!requiresText || confirmText.toLowerCase() === expectedText) && countdown === 0;

  // Start countdown on mount for critical actions
  useEffect(() => {
    if (!isCritical || countdown === 0) {
      return;
    }

    const timer = setInterval(() => {
      setCountdown((c) => Math.max(0, c - 1));
    }, 1000);

    return () => clearInterval(timer);
  }, [isCritical, countdown]);

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50"
      data-testid="confirmation-modal"
    >
      <div className="w-full max-w-md bg-white p-6 shadow-xl dark:bg-gray-800">
        <h3 className="text-lg font-semibold text-gray-900 dark:text-gray-100">
          Confirm Deployment
        </h3>
        <p className="mt-2 text-sm text-gray-600 dark:text-gray-400">
          {riskLevel === "high" && (
            <>
              You are about to deploy to a <strong>production</strong> environment. This action will
              affect live services.
            </>
          )}
          {riskLevel === "critical" && (
            <>
              <strong className="text-red-600">Warning:</strong> This is a critical deployment.
              Please type &quot;{expectedText}&quot; to confirm.
            </>
          )}
          {riskLevel === "medium" && (
            <>Are you sure you want to deploy these infrastructure changes?</>
          )}
        </p>

        {requiresText && (
          <input
            type="text"
            value={confirmText}
            onChange={(e) => setConfirmText(e.target.value)}
            placeholder={`Type "${expectedText}" to confirm`}
            className="mt-4 w-full border border-gray-300 px-3 py-2 text-sm focus:border-forest-500 focus:outline-none focus:ring-1 focus:ring-forest-500 dark:border-gray-600 dark:bg-gray-700 dark:text-gray-100"
            data-testid="confirm-input"
          />
        )}

        <div className="mt-6 flex justify-end gap-3">
          <Button variant="ghost" onClick={onCancel}>
            Cancel
          </Button>
          <Button
            onClick={onConfirm}
            disabled={!canConfirm}
            className="bg-forest-600 text-white hover:bg-forest-700"
            data-testid="confirm-button"
          >
            {countdown > 0 ? `Wait ${countdown}s...` : "Confirm Deployment"}
          </Button>
        </div>
      </div>
    </div>
  );
}

/**
 * AI Reasoning section component (Phase 3).
 */
function AIReasoningSection({
  reasoning,
  warnings,
}: {
  reasoning: string;
  warnings?: string[];
}): React.ReactElement {
  return (
    <div className="mb-4 border border-purple-200 bg-purple-50 p-4 dark:border-purple-800 dark:bg-purple-950">
      <div className="mb-2 flex items-center gap-2">
        <Brain className="h-5 w-5 text-purple-600 dark:text-purple-400" />
        <h4 className="font-semibold text-purple-900 dark:text-purple-100">AI Reasoning</h4>
      </div>
      <blockquote className="border-l-2 border-purple-300 pl-3 text-sm italic text-purple-800 dark:border-purple-600 dark:text-purple-200">
        {reasoning}
      </blockquote>

      {warnings && warnings.length > 0 && (
        <div className="mt-3">
          <div className="flex items-center gap-1 text-sm font-medium text-amber-700 dark:text-amber-300">
            <AlertTriangle className="h-4 w-4" />
            Warnings
          </div>
          <ul className="mt-1 space-y-1">
            {warnings.map((warning, i) => (
              <li
                key={i}
                className="flex items-start gap-2 text-sm text-amber-600 dark:text-amber-400"
              >
                <span className="text-amber-400">•</span>
                {warning}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

/**
 * Security status badge component (Phase 4).
 */
function SecurityStatusBadge({ validation }: { validation: ValidationResult }): React.ReactElement {
  const status = validation.shouldBlock ? "failed" : validation.hasWarnings ? "warning" : "passed";

  const config = {
    passed: {
      Icon: ShieldCheck,
      label: "Security Passed",
      bg: "bg-green-50 dark:bg-green-950",
      border: "border-green-200 dark:border-green-800",
      iconColor: "text-green-600 dark:text-green-400",
      labelColor: "text-green-700 dark:text-green-300",
    },
    warning: {
      Icon: ShieldAlert,
      label: `${validation.highCount} Warning${validation.highCount !== 1 ? "s" : ""}`,
      bg: "bg-amber-50 dark:bg-amber-950",
      border: "border-amber-200 dark:border-amber-800",
      iconColor: "text-amber-600 dark:text-amber-400",
      labelColor: "text-amber-700 dark:text-amber-300",
    },
    failed: {
      Icon: ShieldX,
      label: `${validation.criticalCount} Critical`,
      bg: "bg-red-50 dark:bg-red-950",
      border: "border-red-200 dark:border-red-800",
      iconColor: "text-red-600 dark:text-red-400",
      labelColor: "text-red-700 dark:text-red-300",
    },
  };

  const { Icon, label, bg, border, iconColor, labelColor } = config[status];

  return (
    <div className={`${bg} ${border} mb-4 border p-3`} data-testid="security-status-badge">
      <div className="flex items-center gap-2">
        <Icon className={`h-5 w-5 ${iconColor}`} />
        <span className={`text-sm font-medium ${labelColor}`}>{label}</span>
      </div>
      {validation.findings.length > 0 && (
        <div className="mt-2 space-y-1">
          {validation.findings.slice(0, 3).map((finding, i) => (
            <div key={i} className="text-xs text-gray-600 dark:text-gray-400">
              <span className="font-mono">{finding.checkId}</span>: {finding.description}
            </div>
          ))}
          {validation.findings.length > 3 && (
            <div className="text-xs text-gray-400 dark:text-gray-500">
              +{validation.findings.length - 3} more findings
            </div>
          )}
        </div>
      )}
    </div>
  );
}

/**
 * Cost breakdown table component (Phase 5).
 */
function CostBreakdownSection({
  costBreakdown,
}: {
  costBreakdown: Record<string, number>;
}): React.ReactElement {
  const total = Object.values(costBreakdown).reduce((sum, cost) => sum + cost, 0);
  const sortedEntries = Object.entries(costBreakdown).sort((a, b) => b[1] - a[1]);

  // Format resource name from snake_case to Title Case
  const formatResourceName = (resource: string): string => {
    return resource
      .split("_")
      .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
      .join(" ");
  };

  return (
    <div className="mb-4 border border-gray-200 bg-white p-4 dark:border-gray-700 dark:bg-gray-800">
      <div className="mb-3 flex items-center gap-2">
        <DollarSign className="h-5 w-5 text-green-600 dark:text-green-400" />
        <h4 className="font-semibold text-gray-900 dark:text-gray-100">Estimated Monthly Cost</h4>
      </div>

      {/* Total */}
      <div className="mb-3 text-2xl font-bold text-gray-900 dark:text-gray-100">
        ${total.toFixed(2)}/month
      </div>

      {/* Breakdown Table */}
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b text-gray-500 dark:border-gray-600 dark:text-gray-400">
            <th className="py-1 text-left">Resource</th>
            <th className="py-1 text-right">Cost</th>
          </tr>
        </thead>
        <tbody>
          {sortedEntries.map(([resource, cost]) => (
            <tr key={resource} className="border-b border-gray-100 dark:border-gray-700">
              <td className="py-2 text-gray-700 dark:text-gray-300">
                {formatResourceName(resource)}
              </td>
              <td className="py-2 text-right text-gray-900 dark:text-gray-100">
                ${cost.toFixed(2)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/**
 * GitOps PR section component (Phase 8).
 * Shows PR creation, status, and merge options.
 */
function GitOpsPRSection({
  prStatus,
  onCreatePR,
  onMergeAndDeploy,
  isLoading,
  validationBlocked,
}: {
  prStatus: PRStatus | null;
  onCreatePR?: () => Promise<void>;
  onMergeAndDeploy?: () => Promise<void>;
  isLoading?: boolean;
  validationBlocked?: boolean;
}): React.ReactElement | null {
  const [isCreating, setIsCreating] = useState(false);
  const [isMerging, setIsMerging] = useState(false);

  const handleCreatePR = async () => {
    if (!onCreatePR) return;
    setIsCreating(true);
    try {
      await onCreatePR();
    } finally {
      setIsCreating(false);
    }
  };

  const handleMergeAndDeploy = async () => {
    if (!onMergeAndDeploy) return;
    setIsMerging(true);
    try {
      await onMergeAndDeploy();
    } finally {
      setIsMerging(false);
    }
  };

  // Don't show if PR is already merged
  if (prStatus?.state === "merged") {
    return (
      <div className="mb-4 border border-green-200 bg-green-50 p-3 dark:border-green-800 dark:bg-green-950">
        <div className="flex items-center gap-2 text-green-700 dark:text-green-300">
          <GitMerge className="h-5 w-5" />
          <span className="font-medium">PR #{prStatus.prNumber} merged</span>
        </div>
        <p className="mt-1 text-sm text-green-600 dark:text-green-400">
          Infrastructure changes committed. Ready to deploy.
        </p>
      </div>
    );
  }

  return (
    <div className="mb-4 border border-gray-200 bg-gray-50 p-4 dark:border-gray-700 dark:bg-gray-800">
      <div className="mb-3 flex items-center gap-2">
        <GitPullRequest className="h-5 w-5 text-purple-600 dark:text-purple-400" />
        <h4 className="font-semibold text-gray-900 dark:text-gray-100">Infrastructure Changes</h4>
      </div>

      {/* PR not yet created */}
      {(!prStatus || prStatus.state === "none") && (
        <div>
          <p className="mb-3 text-sm text-gray-600 dark:text-gray-400">
            This deployment will create infrastructure changes that need to be reviewed.
          </p>
          <Button variant="outline" onClick={handleCreatePR} disabled={isLoading || isCreating}>
            {isCreating ? (
              <span className="flex items-center gap-2">
                <Loader2 className="h-4 w-4 animate-spin" />
                Creating...
              </span>
            ) : (
              <span className="flex items-center gap-2">
                <GitBranch className="h-4 w-4" />
                Create Pull Request
              </span>
            )}
          </Button>
        </div>
      )}

      {/* PR being created */}
      {prStatus?.state === "creating" && (
        <div className="flex items-center gap-2 text-blue-600 dark:text-blue-400">
          <Loader2 className="h-4 w-4 animate-spin" />
          <span className="text-sm">Creating pull request...</span>
        </div>
      )}

      {/* PR created and open */}
      {prStatus?.state === "open" && (
        <div>
          <div className="mb-3 flex items-center justify-between">
            <a
              href={prStatus.prUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="flex items-center gap-2 text-blue-600 hover:text-blue-800 dark:text-blue-400 dark:hover:text-blue-300"
            >
              <GitPullRequest className="h-4 w-4" />
              PR #{prStatus.prNumber}
              <ExternalLink className="h-3 w-3" />
            </a>
            <span className="bg-blue-100 px-2 py-0.5 text-xs font-medium text-blue-700 dark:bg-blue-900/50 dark:text-blue-300">
              Open
            </span>
          </div>

          {/* File changes summary */}
          <div className="mb-3 flex items-center gap-4 text-sm text-gray-600 dark:text-gray-400">
            <span>{prStatus.filesChanged} files changed</span>
            <span className="text-green-600">+{prStatus.linesAdded}</span>
            <span className="text-red-600">-{prStatus.linesRemoved}</span>
          </div>

          {/* Branch info */}
          <div className="mb-4 flex items-center gap-2 text-xs text-gray-500 dark:text-gray-400">
            <GitBranch className="h-3 w-3" />
            <code className="bg-gray-100 px-1 dark:bg-gray-700">{prStatus.branchName}</code>→ main
          </div>

          {/* Actions */}
          <div className="flex gap-3">
            <Button variant="outline" onClick={() => window.open(prStatus.prUrl, "_blank")}>
              <Eye className="h-4 w-4" />
              Review in GitHub
            </Button>
            <Button
              onClick={handleMergeAndDeploy}
              disabled={isLoading || isMerging || validationBlocked}
              className="bg-forest-600 text-white hover:bg-forest-700"
            >
              {isMerging ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Merging...
                </>
              ) : (
                <>
                  <GitMerge className="h-4 w-4" />
                  Merge & Deploy
                </>
              )}
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}

/**
 * Iteration history badge (Phase 7).
 * Shows when this is a regenerated plan.
 */
function IterationBadge({ attempt }: { attempt: number }): React.ReactElement | null {
  if (attempt <= 1) return null;

  return (
    <div className="mb-4 border border-blue-200 bg-blue-50 p-3 dark:border-blue-800 dark:bg-blue-950">
      <div className="flex items-center gap-2 text-sm font-medium text-blue-700 dark:text-blue-300">
        <RefreshCw className="h-4 w-4" />
        Iteration {attempt}
      </div>
      <p className="mt-1 text-xs text-blue-600 dark:text-blue-400">
        This plan was regenerated based on your feedback.
      </p>
    </div>
  );
}

/**
 * Regeneration indicator (Phase 7).
 * Shows while the plan is being regenerated.
 */
function RegenerationIndicator({ attempt }: { attempt: number }): React.ReactElement {
  return (
    <div className="mt-3 flex items-center gap-2 text-sm text-blue-600 dark:text-blue-400">
      <Loader2 className="h-4 w-4 animate-spin" />
      <span>Regenerating deployment plan (attempt {attempt})...</span>
    </div>
  );
}

/** Quick suggestion chips for feedback (Phase 7). */
const QUICK_SUGGESTIONS = ["Reduce costs", "Add more resources", "Change region", "Simplify setup"];

/**
 * Feedback modal for rejecting proposals with quick suggestion chips (Phase 7).
 */
function FeedbackModal({
  onSubmit,
  onCancel,
  isLoading,
}: {
  onSubmit: (feedback: string) => void;
  onCancel: () => void;
  isLoading?: boolean;
}) {
  const [feedback, setFeedback] = useState("");

  const handleChipClick = (suggestion: string) => {
    setFeedback((prev) => (prev ? `${prev}. ${suggestion}` : suggestion));
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50"
      data-testid="feedback-modal"
    >
      <div className="mx-4 w-full max-w-md bg-white p-6 shadow-xl dark:bg-gray-800">
        <h3 className="text-lg font-semibold text-gray-900 dark:text-gray-100">Request Changes</h3>
        <p className="mt-2 text-sm text-gray-600 dark:text-gray-400">
          Describe what changes you&apos;d like to see in the deployment plan. The AI will
          regenerate the plan based on your feedback.
        </p>

        <textarea
          value={feedback}
          onChange={(e) => setFeedback(e.target.value)}
          placeholder="e.g., Use a smaller instance size, add Redis caching, use a different region..."
          rows={4}
          className="mt-4 w-full border border-gray-300 px-3 py-2 text-sm focus:border-forest-500 focus:outline-none focus:ring-1 focus:ring-forest-500 dark:border-gray-600 dark:bg-gray-700 dark:text-gray-100"
          data-testid="feedback-input"
          autoFocus
        />

        {/* Quick suggestion chips (Phase 7) */}
        <div className="mt-3 flex flex-wrap gap-2">
          {QUICK_SUGGESTIONS.map((suggestion) => (
            <button
              key={suggestion}
              type="button"
              onClick={() => handleChipClick(suggestion)}
              className="bg-gray-100 px-2 py-1 text-xs text-gray-700 hover:bg-gray-200 dark:bg-gray-700 dark:text-gray-300 dark:hover:bg-gray-600"
            >
              + {suggestion}
            </button>
          ))}
        </div>

        <div className="mt-6 flex justify-end gap-3">
          <Button variant="ghost" onClick={onCancel} disabled={isLoading}>
            Cancel
          </Button>
          <Button
            onClick={() => onSubmit(feedback)}
            disabled={!feedback.trim() || isLoading}
            className="bg-forest-600 text-white hover:bg-forest-700"
            data-testid="submit-feedback-button"
          >
            {isLoading ? (
              <span className="flex items-center gap-2">
                <Loader2 className="h-4 w-4 animate-spin" />
                Submitting...
              </span>
            ) : (
              "Submit & Regenerate"
            )}
          </Button>
        </div>
      </div>
    </div>
  );
}

/**
 * Main approval card component.
 */
export function ApprovalCard({
  deploymentId: _deploymentId,
  sessionId: _sessionId,
  resources,
  totalMonthlyCost,
  riskLevel = "low",
  environment = "staging",
  planOutput,
  onApprove,
  onReject,
  isLoading,
  // Context Lake UX additions
  aiReasoning,
  warnings,
  validationResult,
  costBreakdown,
  // Phase 7: Rejection/regeneration workflow
  isRegenerating = false,
  regenerationAttempt = 1,
  // Phase 8: GitOps PR workflow
  gitOpsEnabled = false,
  prStatus = null,
  onCreatePR,
  onMergeAndDeploy,
}: ApprovalCardProps) {
  const [showConfirmation, setShowConfirmation] = useState(false);
  const [showFeedback, setShowFeedback] = useState(false);
  const [isApproving, setIsApproving] = useState(false);
  const [isRejecting, setIsRejecting] = useState(false);

  // Determine if we need a confirmation modal based on risk level
  const needsConfirmation = riskLevel !== "low";

  const handleApproveClick = () => {
    if (needsConfirmation) {
      setShowConfirmation(true);
    } else {
      handleApprove();
    }
  };

  const handleApprove = async () => {
    setIsApproving(true);
    setShowConfirmation(false);
    try {
      await onApprove();
    } finally {
      setIsApproving(false);
    }
  };

  const handleReject = async (feedback: string) => {
    setIsRejecting(true);
    try {
      await onReject(feedback);
    } finally {
      setIsRejecting(false);
      setShowFeedback(false);
    }
  };

  return (
    <>
      <div
        className="border border-gray-200 bg-white p-6 dark:border-gray-700 dark:bg-gray-800"
        data-testid="approval-card"
      >
        {/* Header */}
        <div className="flex items-center justify-between border-b border-gray-100 pb-4 dark:border-gray-700">
          <div>
            <h3 className="text-lg font-semibold text-gray-900 dark:text-gray-100">
              Infrastructure Proposal
            </h3>
            <p className="mt-1 text-sm text-gray-500 dark:text-gray-400">
              Review and approve the proposed changes
            </p>
          </div>
          <div className="flex items-center gap-2">
            <RiskBadge level={riskLevel} />
            <span className="text-xs text-gray-500 dark:text-gray-400">{environment}</span>
          </div>
        </div>

        {/* Iteration Badge (Phase 7) */}
        {regenerationAttempt > 1 && (
          <div className="mt-4">
            <IterationBadge attempt={regenerationAttempt} />
          </div>
        )}

        {/* AI Reasoning Section (Phase 3) */}
        {aiReasoning && (
          <div className="mt-4">
            <AIReasoningSection reasoning={aiReasoning} warnings={warnings} />
          </div>
        )}

        {/* Security Status Badge (Phase 4) */}
        {validationResult && <SecurityStatusBadge validation={validationResult} />}

        {/* GitOps PR Section (Phase 8) */}
        {gitOpsEnabled && (
          <GitOpsPRSection
            prStatus={prStatus}
            onCreatePR={onCreatePR}
            onMergeAndDeploy={onMergeAndDeploy}
            isLoading={isLoading}
            validationBlocked={validationResult?.shouldBlock}
          />
        )}

        {/* Cost Breakdown (Phase 5) - replaces simple cost summary when available */}
        {costBreakdown && Object.keys(costBreakdown).length > 0 ? (
          <CostBreakdownSection costBreakdown={costBreakdown} />
        ) : (
          /* Original Cost Summary - shown when no breakdown available */
          <div className="mt-4 border-t border-gray-100 pt-4 dark:border-gray-700">
            <div className="flex items-center justify-between">
              <span className="text-sm font-medium text-gray-700 dark:text-gray-300">
                Estimated Monthly Cost
              </span>
              <span className="text-lg font-semibold text-gray-900 dark:text-gray-100">
                ${totalMonthlyCost.toFixed(2)}/mo
              </span>
            </div>
          </div>
        )}

        {/* Resources List */}
        <div className="mt-4 divide-y divide-gray-100 dark:divide-gray-700">
          <h4 className="pb-2 text-sm font-medium text-gray-700 dark:text-gray-300">
            Resources ({resources.length})
          </h4>
          {resources.map((resource) => (
            <ResourceItem key={resource.id} resource={resource} />
          ))}
        </div>

        {/* Plan Output (collapsed by default) */}
        {planOutput && (
          <details className="mt-4">
            <summary className="cursor-pointer text-sm font-medium text-gray-700 hover:text-gray-900 dark:text-gray-300 dark:hover:text-gray-100">
              View Terraform Plan
            </summary>
            <pre className="mt-2 max-h-48 overflow-auto bg-gray-50 p-3 text-xs text-gray-600 dark:bg-gray-900 dark:text-gray-400">
              {planOutput}
            </pre>
          </details>
        )}

        {/* Action Buttons */}
        <div className="mt-6 flex items-center justify-end gap-3">
          <Button
            variant="ghost"
            onClick={() => setShowFeedback(true)}
            disabled={isLoading || isApproving || isRejecting || isRegenerating}
            data-testid="request-changes-button"
          >
            Request Changes
          </Button>
          <Button
            onClick={handleApproveClick}
            disabled={
              isLoading ||
              isApproving ||
              isRejecting ||
              isRegenerating ||
              validationResult?.shouldBlock
            }
            className="bg-forest-600 text-white hover:bg-forest-700"
            data-testid="deploy-button"
          >
            {isApproving ? (
              <span className="flex items-center gap-2">
                <Loader2 className="h-4 w-4 animate-spin" />
                Deploying...
              </span>
            ) : validationResult?.shouldBlock ? (
              "Blocked by Security"
            ) : (
              "Deploy"
            )}
          </Button>
        </div>

        {/* Regeneration Indicator (Phase 7) */}
        {isRegenerating && <RegenerationIndicator attempt={regenerationAttempt} />}
      </div>

      {/* Confirmation Modal */}
      {showConfirmation && (
        <ConfirmationModal
          riskLevel={riskLevel}
          onConfirm={handleApprove}
          onCancel={() => setShowConfirmation(false)}
        />
      )}

      {/* Feedback Modal */}
      {showFeedback && (
        <FeedbackModal
          onSubmit={handleReject}
          onCancel={() => setShowFeedback(false)}
          isLoading={isRejecting}
        />
      )}
    </>
  );
}
