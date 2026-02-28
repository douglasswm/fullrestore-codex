/**
 * Rollback confirmation dialog.
 * T159 [US5] - Confirms rollback action before execution.
 */

"use client";

import {
  CheckIcon,
  ConfirmationDialog,
  RollbackIcon,
  WarningBox,
} from "@/components/ui/ConfirmationDialog";

interface RollbackDialogProps {
  isOpen: boolean;
  targetVersion: number;
  onConfirm: () => void;
  onCancel: () => void;
  isLoading?: boolean;
  error?: string | null;
}

export function RollbackDialog({
  isOpen,
  targetVersion,
  onConfirm,
  onCancel,
  isLoading = false,
  error = null,
}: Readonly<RollbackDialogProps>): JSX.Element | null {
  return (
    <ConfirmationDialog
      isOpen={isOpen}
      title="Confirm Rollback"
      titleIcon={<RollbackIcon />}
      onConfirm={onConfirm}
      onCancel={onCancel}
      isLoading={isLoading}
      error={error}
      confirmLabel="Confirm Rollback"
      confirmLoadingLabel="Rolling back..."
      confirmIcon={<CheckIcon />}
      confirmButtonClass="bg-orange-600 hover:bg-orange-700"
      dialogId="rollback-dialog"
    >
      <p className="mb-4 text-gray-600">
        Are you sure you want to rollback to{" "}
        <span className="font-semibold text-gray-900">Version {targetVersion}</span>?
      </p>

      <WarningBox
        title="What will happen"
        variant="warning"
        items={[
          `Your deployment will be redeployed with the configuration from version ${targetVersion}`,
          "The current live version will be replaced",
          "This action can be reversed with another rollback",
        ]}
      />
    </ConfirmationDialog>
  );
}
