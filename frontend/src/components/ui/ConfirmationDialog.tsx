/**
 * Reusable confirmation dialog component.
 * Provides consistent modal structure for destructive or important actions.
 * Updated for Greptile-inspired aesthetic: sharp corners, forest accents.
 */

"use client";

import { LoadingSpinner } from "@/components/ui/LoadingSpinner";

interface ConfirmationDialogProps {
  isOpen: boolean;
  title: string;
  titleIcon: React.ReactNode;
  onConfirm: () => void;
  onCancel: () => void;
  isLoading?: boolean;
  error?: string | null;
  confirmLabel: string;
  confirmLoadingLabel: string;
  confirmIcon: React.ReactNode;
  confirmButtonClass: string;
  children: React.ReactNode;
  dialogId: string;
}

export function ConfirmationDialog({
  isOpen,
  title,
  titleIcon,
  onConfirm,
  onCancel,
  isLoading = false,
  error = null,
  confirmLabel,
  confirmLoadingLabel,
  confirmIcon,
  confirmButtonClass,
  children,
  dialogId,
}: Readonly<ConfirmationDialogProps>): JSX.Element | null {
  if (!isOpen) return null;

  const handleBackdropClick = () => {
    if (!isLoading) {
      onCancel();
    }
  };

  const handleBackdropKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Escape" && !isLoading) {
      onCancel();
    }
  };

  return (
    <dialog
      className="fixed inset-0 z-50 flex items-center justify-center bg-transparent"
      open
      aria-modal="true"
      aria-labelledby={`${dialogId}-title`}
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
      <div className="relative mx-4 w-full max-w-md bg-white shadow-xl">
        {/* Header */}
        <div className="border-b border-gray-200 px-6 py-4">
          <h2
            id={`${dialogId}-title`}
            className="flex items-center gap-2 text-xl font-bold text-gray-900"
          >
            {titleIcon}
            {title}
          </h2>
        </div>

        {/* Content */}
        <div className="px-6 py-4">
          {children}

          {error && (
            <div className="mb-4 border border-red-200 bg-red-50 p-3">
              <p className="text-sm text-red-700">{error}</p>
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="flex justify-end gap-3 border-t border-gray-200 bg-gray-50 px-6 py-4">
          <button
            onClick={onCancel}
            disabled={isLoading}
            className="px-4 py-2 text-gray-600 hover:text-gray-900 disabled:opacity-50"
          >
            Cancel
          </button>
          <button
            onClick={onConfirm}
            disabled={isLoading}
            className={`flex items-center gap-2 px-4 py-2 text-white disabled:opacity-50 ${confirmButtonClass}`}
          >
            {isLoading ? (
              <>
                <LoadingSpinner size="sm" />
                {confirmLoadingLabel}
              </>
            ) : (
              <>
                {confirmIcon}
                {confirmLabel}
              </>
            )}
          </button>
        </div>
      </div>
    </dialog>
  );
}

export function WarningBox({
  title,
  items,
  variant = "warning",
}: Readonly<{
  title: string;
  items: string[];
  variant?: "warning" | "danger";
}>): JSX.Element {
  const colorClasses =
    variant === "danger"
      ? "bg-red-50 border-red-200 text-red-900"
      : "bg-amber-50 border-amber-200 text-amber-900";

  const iconColorClass = variant === "danger" ? "text-red-500" : "text-amber-500";
  const textColorClass = variant === "danger" ? "text-red-800" : "text-amber-800";

  return (
    <div className={`mb-4 border p-4 ${colorClasses}`}>
      <div className="flex items-start gap-3">
        {variant === "danger" ? (
          <DangerIcon className={iconColorClass} />
        ) : (
          <WarningIcon className={iconColorClass} />
        )}
        <div>
          <h3 className="font-medium">{title}</h3>
          <ul className={`mt-1 space-y-1 text-sm ${textColorClass}`}>
            {items.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </div>
      </div>
    </div>
  );
}

function WarningIcon({ className }: Readonly<{ className: string }>): JSX.Element {
  return (
    <svg
      className={`mt-0.5 h-5 w-5 flex-shrink-0 ${className}`}
      fill="currentColor"
      viewBox="0 0 20 20"
    >
      <path
        fillRule="evenodd"
        d="M8.257 3.099c.765-1.36 2.722-1.36 3.486 0l5.58 9.92c.75 1.334-.213 2.98-1.742 2.98H4.42c-1.53 0-2.493-1.646-1.743-2.98l5.58-9.92zM11 13a1 1 0 11-2 0 1 1 0 012 0zm-1-8a1 1 0 00-1 1v3a1 1 0 002 0V6a1 1 0 00-1-1z"
        clipRule="evenodd"
      />
    </svg>
  );
}

function DangerIcon({ className }: Readonly<{ className: string }>): JSX.Element {
  return (
    <svg
      className={`mt-0.5 h-5 w-5 flex-shrink-0 ${className}`}
      fill="currentColor"
      viewBox="0 0 20 20"
    >
      <path
        fillRule="evenodd"
        d="M10 18a8 8 0 100-16 8 8 0 000 16zM8.707 7.293a1 1 0 00-1.414 1.414L8.586 10l-1.293 1.293a1 1 0 101.414 1.414L10 11.414l1.293 1.293a1 1 0 001.414-1.414L11.414 10l1.293-1.293a1 1 0 00-1.414-1.414L10 8.586 8.707 7.293z"
        clipRule="evenodd"
      />
    </svg>
  );
}

// Common icons used in dialogs
export function RollbackIcon({ className }: Readonly<{ className?: string }>): JSX.Element {
  return (
    <svg
      className={className || "h-6 w-6 text-amber-500"}
      fill="none"
      viewBox="0 0 24 24"
      stroke="currentColor"
    >
      <path
        strokeLinecap="round"
        strokeLinejoin="round"
        strokeWidth={2}
        d="M3 10h10a8 8 0 018 8v2M3 10l6 6m-6-6l6-6"
      />
    </svg>
  );
}

export function TrashIcon({ className }: Readonly<{ className?: string }>): JSX.Element {
  return (
    <svg
      className={className || "h-6 w-6 text-red-500"}
      fill="none"
      viewBox="0 0 24 24"
      stroke="currentColor"
    >
      <path
        strokeLinecap="round"
        strokeLinejoin="round"
        strokeWidth={2}
        d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16"
      />
    </svg>
  );
}

export function CheckIcon({ className }: Readonly<{ className?: string }>): JSX.Element {
  return (
    <svg className={className || "h-4 w-4"} fill="none" viewBox="0 0 24 24" stroke="currentColor">
      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
    </svg>
  );
}
