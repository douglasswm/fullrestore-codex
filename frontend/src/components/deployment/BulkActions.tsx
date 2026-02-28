/**
 * Bulk actions component for selecting and managing multiple deployments.
 * T169 [US6] - Provides bulk selection and teardown functionality.
 */

"use client";

import { useState } from "react";

import { TrashIcon, WarningBox } from "@/components/ui/ConfirmationDialog";
import { deploymentsService } from "@/services/deployments";

interface BulkActionsProps {
  selectedIds: string[];
  onClearSelection: () => void;
  onSuccess?: () => void;
}

interface BulkTeardownResult {
  accepted: string[];
  rejected: { id: string; reason: string }[];
}

export function BulkActions({
  selectedIds,
  onClearSelection,
  onSuccess,
}: Readonly<BulkActionsProps>): JSX.Element | null {
  const [showTeardownDialog, setShowTeardownDialog] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<BulkTeardownResult | null>(null);

  async function handleBulkTeardown(): Promise<void> {
    try {
      setIsLoading(true);
      setError(null);
      const response = await deploymentsService.bulkTeardown(selectedIds);
      setResult(response);

      if (response.rejected.length === 0) {
        setShowTeardownDialog(false);
        onClearSelection();
        onSuccess?.();
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete deployments");
    } finally {
      setIsLoading(false);
    }
  }

  function handleCloseDialog(): void {
    setShowTeardownDialog(false);
    setError(null);
    setResult(null);
  }

  if (selectedIds.length === 0) {
    return null;
  }

  return (
    <>
      <BulkActionsBar
        selectedCount={selectedIds.length}
        onDeleteClick={() => setShowTeardownDialog(true)}
        onClearSelection={onClearSelection}
      />

      <BulkTeardownDialog
        isOpen={showTeardownDialog}
        selectedCount={selectedIds.length}
        onConfirm={handleBulkTeardown}
        onCancel={handleCloseDialog}
        isLoading={isLoading}
        error={error}
        result={result}
      />
    </>
  );
}

interface BulkActionsBarProps {
  selectedCount: number;
  onDeleteClick: () => void;
  onClearSelection: () => void;
}

function BulkActionsBar({
  selectedCount,
  onDeleteClick,
  onClearSelection,
}: Readonly<BulkActionsBarProps>): JSX.Element {
  return (
    <div className="fixed bottom-4 left-1/2 z-40 flex -translate-x-1/2 transform items-center gap-4 rounded-lg bg-gray-900 px-4 py-3 text-white shadow-lg">
      <span className="text-sm">
        <span className="font-semibold">{selectedCount}</span> selected
      </span>
      <div className="h-4 w-px bg-gray-700" />
      <button
        onClick={onDeleteClick}
        className="flex items-center gap-2 rounded bg-red-600 px-3 py-1.5 text-sm hover:bg-red-700"
      >
        <TrashIcon className="h-4 w-4" />
        Delete Selected
      </button>
      <button
        onClick={onClearSelection}
        className="rounded p-1.5 hover:bg-gray-800"
        aria-label="Clear selection"
      >
        <CloseIcon />
      </button>
    </div>
  );
}

function CloseIcon(): JSX.Element {
  return (
    <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
    </svg>
  );
}

interface BulkTeardownDialogProps {
  isOpen: boolean;
  selectedCount: number;
  onConfirm: () => void;
  onCancel: () => void;
  isLoading?: boolean;
  error?: string | null;
  result?: BulkTeardownResult | null;
}

function BulkTeardownDialog({
  isOpen,
  selectedCount,
  onConfirm,
  onCancel,
  isLoading = false,
  error = null,
  result = null,
}: Readonly<BulkTeardownDialogProps>): JSX.Element | null {
  if (!isOpen) return null;

  const hasPartialFailure = result !== null && result.rejected.length > 0;
  const pluralSuffix = selectedCount === 1 ? "" : "s";

  const handleBackdropClick = () => {
    if (!isLoading && !hasPartialFailure) {
      onCancel();
    }
  };

  const handleBackdropKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Escape" && !isLoading && !hasPartialFailure) {
      onCancel();
    }
  };

  return (
    <dialog
      className="fixed inset-0 z-50 flex items-center justify-center bg-transparent"
      open
      aria-modal="true"
      aria-labelledby="bulk-teardown-dialog-title"
    >
      {/* Backdrop */}
      <button
        type="button"
        className="absolute inset-0 bg-black bg-opacity-50"
        onClick={handleBackdropClick}
        onKeyDown={handleBackdropKeyDown}
        aria-label="Close dialog"
      />

      {/* Dialog */}
      <div className="relative mx-4 w-full max-w-md rounded-xl bg-white shadow-xl">
        {/* Header */}
        <div className="border-b border-gray-200 px-6 py-4">
          <h2
            id="bulk-teardown-dialog-title"
            className="flex items-center gap-2 text-xl font-bold text-gray-900"
          >
            <TrashIcon />
            Delete {selectedCount} Deployment{pluralSuffix}
          </h2>
        </div>

        {/* Content */}
        <div className="px-6 py-4">
          {hasPartialFailure && result ? (
            <PartialFailureContent result={result} />
          ) : (
            <ConfirmationContent selectedCount={selectedCount} pluralSuffix={pluralSuffix} />
          )}

          {error && (
            <div className="mb-4 rounded-lg border border-red-200 bg-red-50 p-3">
              <p className="text-sm text-red-700">{error}</p>
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="flex justify-end gap-3 rounded-b-xl border-t border-gray-200 bg-gray-50 px-6 py-4">
          <button
            onClick={onCancel}
            disabled={isLoading}
            className="px-4 py-2 text-gray-600 hover:text-gray-900 disabled:opacity-50"
          >
            {hasPartialFailure ? "Close" : "Cancel"}
          </button>
          {!hasPartialFailure && (
            <button
              onClick={onConfirm}
              disabled={isLoading}
              className="flex items-center gap-2 rounded-lg bg-red-600 px-4 py-2 text-white hover:bg-red-700 disabled:opacity-50"
            >
              {isLoading ? (
                <>
                  <LoadingSpinner />
                  Deleting...
                </>
              ) : (
                <>
                  <TrashIcon className="h-4 w-4" />
                  Confirm Delete All
                </>
              )}
            </button>
          )}
        </div>
      </div>
    </dialog>
  );
}

function PartialFailureContent({
  result,
}: Readonly<{
  result: BulkTeardownResult;
}>): JSX.Element {
  return (
    <>
      <div className="mb-4">
        <p className="mb-2 text-green-700">
          {result.accepted.length} deployment(s) queued for deletion.
        </p>
        <p className="text-red-700">{result.rejected.length} deployment(s) could not be deleted:</p>
      </div>
      <ul className="mb-4 space-y-2">
        {result.rejected.map((item) => (
          <li key={item.id} className="rounded bg-red-50 p-2 text-sm text-red-600">
            <code className="font-mono">{item.id.substring(0, 8)}...</code>: {item.reason}
          </li>
        ))}
      </ul>
    </>
  );
}

function ConfirmationContent({
  selectedCount,
  pluralSuffix,
}: Readonly<{
  selectedCount: number;
  pluralSuffix: string;
}>): JSX.Element {
  return (
    <>
      <p className="mb-4 text-gray-600">
        Are you sure you want to delete{" "}
        <span className="font-semibold text-gray-900">
          {selectedCount} deployment{pluralSuffix}
        </span>
        ?
      </p>

      <WarningBox
        title="This action is permanent"
        variant="danger"
        items={[
          "All selected infrastructure will be destroyed",
          "Live URLs will stop working immediately",
          "This action cannot be undone",
        ]}
      />
    </>
  );
}

function LoadingSpinner(): JSX.Element {
  return (
    <svg className="h-4 w-4 animate-spin" fill="none" viewBox="0 0 24 24">
      <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
      <path
        className="opacity-75"
        fill="currentColor"
        d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"
      />
    </svg>
  );
}
