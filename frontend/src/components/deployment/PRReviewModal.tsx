/**
 * PR Review Modal for GitOps deployments.
 * Shows PR diffs, Atlantis plan output, and allows approval without leaving the app.
 */

"use client";

import { useState } from "react";

import { Badge } from "@/components/ui/Badge";
import { DiffViewer } from "@/components/ui/DiffViewer";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";

interface PRFile {
  filename: string;
  status: string; // added, modified, removed
  additions: number;
  deletions: number;
  patch?: string;
}

interface PlanOutput {
  add: number;
  change: number;
  destroy: number;
  raw: string;
}

interface PRReviewModalProps {
  isOpen: boolean;
  onClose: () => void;
  prNumber: number;
  prUrl: string;
  prTitle: string;
  prStatus: string;
  files: PRFile[];
  planOutput?: PlanOutput;
  onApprove: () => Promise<void>;
  isApproving?: boolean;
}

type TabType = "files" | "plan";

export function PRReviewModal({
  isOpen,
  onClose,
  prNumber,
  prUrl,
  prTitle,
  prStatus,
  files,
  planOutput,
  onApprove,
  isApproving = false,
}: PRReviewModalProps): JSX.Element | null {
  const [activeTab, setActiveTab] = useState<TabType>("files");
  const [error, setError] = useState<string | null>(null);

  if (!isOpen) return null;

  const handleApprove = async () => {
    setError(null);
    try {
      await onApprove();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to approve PR");
    }
  };

  const statusBadgeVariant =
    prStatus === "open" ? "success" : prStatus === "merged" ? "info" : "default";

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center"
      role="dialog"
      aria-modal="true"
      aria-labelledby="pr-review-title"
    >
      {/* Backdrop */}
      <div
        className="absolute inset-0 bg-black bg-opacity-50"
        onClick={!isApproving ? onClose : undefined}
      />

      {/* Modal */}
      <div className="relative mx-4 flex max-h-[90vh] w-full max-w-4xl flex-col overflow-hidden bg-white shadow-xl">
        {/* Header */}
        <div className="border-b border-gray-200 px-6 py-4">
          <div className="flex items-center gap-3">
            <GitPullRequestIcon className="h-5 w-5 text-purple-500" />
            <h2 id="pr-review-title" className="text-xl font-bold text-gray-900">
              Review Deployment PR #{prNumber}
            </h2>
          </div>
        </div>

        {/* PR Info */}
        <div className="flex items-center justify-between border-b border-gray-200 px-6 py-3">
          <div>
            <h3 className="font-medium text-gray-900">{prTitle}</h3>
            <a
              href={prUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="flex items-center gap-1 text-sm text-gray-500 hover:text-forest-600"
            >
              View on GitHub
              <ExternalLinkIcon className="h-3 w-3" />
            </a>
          </div>
          <Badge variant={statusBadgeVariant}>{prStatus}</Badge>
        </div>

        {/* Tabs */}
        <div className="border-b border-gray-200 px-6">
          <div className="flex gap-4">
            <button
              onClick={() => setActiveTab("files")}
              className={`flex items-center gap-2 border-b-2 px-1 py-3 text-sm font-medium transition-colors ${
                activeTab === "files"
                  ? "border-forest-500 text-forest-600"
                  : "border-transparent text-gray-500 hover:text-gray-700"
              }`}
            >
              <FileCodeIcon className="h-4 w-4" />
              Files ({files.length})
            </button>
            <button
              onClick={() => setActiveTab("plan")}
              disabled={!planOutput}
              className={`flex items-center gap-2 border-b-2 px-1 py-3 text-sm font-medium transition-colors ${
                activeTab === "plan"
                  ? "border-forest-500 text-forest-600"
                  : "border-transparent text-gray-500 hover:text-gray-700"
              } ${!planOutput ? "cursor-not-allowed opacity-50" : ""}`}
            >
              <TerminalIcon className="h-4 w-4" />
              Plan Output
            </button>
          </div>
        </div>

        {/* Content */}
        <div className="flex-1 overflow-y-auto p-6">
          {activeTab === "files" && (
            <div className="space-y-4">
              {files.map((file) => (
                <DiffViewer
                  key={file.filename}
                  filename={file.filename}
                  patch={file.patch}
                  status={file.status as "added" | "modified" | "removed"}
                  additions={file.additions}
                  deletions={file.deletions}
                />
              ))}
              {files.length === 0 && (
                <div className="py-8 text-center text-gray-500">No files changed</div>
              )}
            </div>
          )}

          {activeTab === "plan" && planOutput && (
            <div className="space-y-4">
              {/* Plan summary */}
              <div className="flex gap-4 bg-gray-50 p-4">
                <div className="text-center">
                  <div className="text-2xl font-bold text-forest-600">{planOutput.add}</div>
                  <div className="text-xs text-gray-500">to add</div>
                </div>
                <div className="text-center">
                  <div className="text-2xl font-bold text-amber-600">{planOutput.change}</div>
                  <div className="text-xs text-gray-500">to change</div>
                </div>
                <div className="text-center">
                  <div className="text-2xl font-bold text-red-600">{planOutput.destroy}</div>
                  <div className="text-xs text-gray-500">to destroy</div>
                </div>
              </div>

              {/* Raw plan output */}
              <div className="overflow-auto bg-gray-900 p-4">
                <pre className="whitespace-pre-wrap font-mono text-sm text-gray-100">
                  {planOutput.raw}
                </pre>
              </div>
            </div>
          )}
        </div>

        {/* Error message */}
        {error && (
          <div className="border-t border-red-200 bg-red-50 px-6 py-3">
            <p className="text-sm text-red-700">{error}</p>
          </div>
        )}

        {/* Footer */}
        <div className="flex items-center justify-end gap-3 border-t border-gray-200 bg-gray-50 px-6 py-4">
          <button
            onClick={onClose}
            disabled={isApproving}
            className="px-4 py-2 text-gray-600 hover:text-gray-900 disabled:opacity-50"
          >
            Close
          </button>
          {prStatus === "open" && (
            <button
              onClick={handleApprove}
              disabled={isApproving}
              className="flex items-center gap-2 bg-forest-500 px-4 py-2 text-white hover:bg-forest-600 disabled:opacity-50"
            >
              {isApproving ? (
                <>
                  <LoadingSpinner size="sm" />
                  Approving...
                </>
              ) : (
                <>
                  <CheckIcon className="h-4 w-4" />
                  Approve & Merge
                </>
              )}
            </button>
          )}
        </div>
      </div>
    </div>
  );
}

function GitPullRequestIcon({ className }: { className?: string }): JSX.Element {
  return (
    <svg
      className={className}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={2}
    >
      <circle cx="18" cy="18" r="3" />
      <circle cx="6" cy="6" r="3" />
      <path d="M13 6h3a2 2 0 0 1 2 2v7" />
      <line x1="6" y1="9" x2="6" y2="21" />
    </svg>
  );
}

function ExternalLinkIcon({ className }: { className?: string }): JSX.Element {
  return (
    <svg
      className={className}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={2}
    >
      <path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6" />
      <polyline points="15 3 21 3 21 9" />
      <line x1="10" y1="14" x2="21" y2="3" />
    </svg>
  );
}

function FileCodeIcon({ className }: { className?: string }): JSX.Element {
  return (
    <svg
      className={className}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={2}
    >
      <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
      <polyline points="14 2 14 8 20 8" />
      <line x1="12" y1="18" x2="12" y2="12" />
      <line x1="9" y1="15" x2="15" y2="15" />
    </svg>
  );
}

function TerminalIcon({ className }: { className?: string }): JSX.Element {
  return (
    <svg
      className={className}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={2}
    >
      <polyline points="4 17 10 11 4 5" />
      <line x1="12" y1="19" x2="20" y2="19" />
    </svg>
  );
}

function CheckIcon({ className }: { className?: string }): JSX.Element {
  return (
    <svg
      className={className}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={2}
    >
      <polyline points="20 6 9 17 4 12" />
    </svg>
  );
}

export default PRReviewModal;
