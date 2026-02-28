/**
 * Teardown confirmation dialog.
 * T168 [US6] - Confirms teardown/deletion action before execution.
 */

"use client";

import { ConfirmationDialog, TrashIcon, WarningBox } from "@/components/ui/ConfirmationDialog";

interface TeardownDialogProps {
  isOpen: boolean;
  deploymentName?: string;
  onConfirm: () => void;
  onCancel: () => void;
  isLoading?: boolean;
  error?: string | null;
}

export function TeardownDialog({
  isOpen,
  deploymentName = "this deployment",
  onConfirm,
  onCancel,
  isLoading = false,
  error = null,
}: Readonly<TeardownDialogProps>): JSX.Element | null {
  return (
    <ConfirmationDialog
      isOpen={isOpen}
      title="Delete Deployment"
      titleIcon={<TrashIcon />}
      onConfirm={onConfirm}
      onCancel={onCancel}
      isLoading={isLoading}
      error={error}
      confirmLabel="Confirm Delete"
      confirmLoadingLabel="Destroying..."
      confirmIcon={<TrashIcon className="h-4 w-4" />}
      confirmButtonClass="bg-red-600 hover:bg-red-700"
      dialogId="teardown-dialog"
    >
      <p className="mb-4 text-gray-600">
        Are you sure you want to delete{" "}
        <span className="font-semibold text-gray-900">{deploymentName}</span>?
      </p>

      <WarningBox
        title="This action is permanent"
        variant="danger"
        items={[
          "All infrastructure will be destroyed",
          "The live URL will stop working immediately",
          "Deployment history will be deleted",
          "This action cannot be undone",
        ]}
      />
    </ConfirmationDialog>
  );
}
