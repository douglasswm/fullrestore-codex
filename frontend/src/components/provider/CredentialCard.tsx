/**
 * Credential card component for displaying saved provider credentials.
 * Shows token hint, timestamps, validation status, and action buttons.
 */

"use client";

import { Button } from "@/components/ui/Button";
import { cn, formatRelativeTime, formatTokenHint, getHealthStatusColor } from "@/lib/utils";
import { ProviderCredential, ProviderHealth } from "@/services/providers";

interface CredentialCardProps {
  credential: ProviderCredential;
  health?: ProviderHealth;
  onUpdate: () => void;
  onRemove: (credentialId: string) => void;
}

function ValidationBadge({ isValid }: { isValid: boolean }): React.ReactElement {
  return (
    <span
      className={cn(
        "px-2 py-0.5 text-xs font-medium",
        isValid ? "bg-forest-100 text-forest-700" : "bg-red-100 text-red-700"
      )}
    >
      {isValid ? "Valid" : "Invalid"}
    </span>
  );
}

export function CredentialCard({
  credential,
  health,
  onUpdate,
  onRemove,
}: CredentialCardProps): React.ReactElement {
  return (
    <div className="mt-4 border-t border-gray-200 pt-4">
      <div className="space-y-3">
        {/* Token Hint Row */}
        <div className="flex items-center justify-between">
          <span className="text-sm text-gray-500">API Token</span>
          <span className="font-mono text-sm text-gray-900">
            {formatTokenHint(credential.token_hint)}
          </span>
        </div>

        {/* Added Date Row */}
        <div className="flex items-center justify-between">
          <span className="text-sm text-gray-500">Added</span>
          <span className="text-sm text-gray-900">{formatRelativeTime(credential.created_at)}</span>
        </div>

        {/* Last Verified Row */}
        <div className="flex items-center justify-between">
          <span className="text-sm text-gray-500">Last Verified</span>
          <div className="flex items-center gap-2">
            <span className="text-sm text-gray-900">
              {credential.validated_at ? formatRelativeTime(credential.validated_at) : "Never"}
            </span>
            <ValidationBadge isValid={credential.is_valid} />
          </div>
        </div>

        {/* Health Status (if available) */}
        {health && (
          <div className="flex items-center justify-between">
            <span className="text-sm text-gray-500">Provider Status</span>
            <span
              className={cn("px-2 py-0.5 text-xs font-medium", getHealthStatusColor(health.status))}
            >
              {health.status}
              {health.message && ` - ${health.message}`}
            </span>
          </div>
        )}
      </div>

      {/* Action Buttons */}
      <div className="mt-4 flex gap-3">
        <Button variant="secondary" size="sm" onClick={onUpdate}>
          Update
        </Button>
        <Button
          variant="ghost"
          size="sm"
          onClick={() => onRemove(credential.id)}
          className="text-red-600 hover:bg-red-50 hover:text-red-700"
        >
          Remove
        </Button>
      </div>
    </div>
  );
}
