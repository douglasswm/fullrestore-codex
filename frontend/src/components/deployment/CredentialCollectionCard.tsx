/**
 * CredentialCollectionCard component for Context Lake UX (Phase 10).
 * In-conversation credential collection for missing/invalid provider credentials.
 * Allows users to provide credentials directly in the conversation instead of redirecting to Settings.
 */

"use client";

import {
  AlertCircle,
  CheckCircle,
  Cloud,
  Eye,
  EyeOff,
  ExternalLink,
  Key,
  Loader2,
  Settings,
} from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/Button";
import { cn } from "@/lib/utils";
import type { CredentialField } from "@/stores/deploymentStore";

interface CredentialCollectionCardProps {
  provider: string;
  reason: "missing" | "invalid" | "expired";
  requiredFields: CredentialField[];
  existingHint?: string;
  onSubmit: (credentials: Record<string, string>) => Promise<void>;
  onCancel: () => void;
  onGoToSettings: () => void;
}

/**
 * Provider configuration for branding and docs.
 */
const PROVIDER_CONFIG: Record<string, { name: string; docsUrl: string; color: string }> = {
  digitalocean: {
    name: "DigitalOcean",
    docsUrl: "https://cloud.digitalocean.com/account/api/tokens",
    color: "text-blue-600",
  },
  aws: {
    name: "AWS",
    docsUrl: "https://console.aws.amazon.com/iam/home#/security_credentials",
    color: "text-amber-600",
  },
  google: {
    name: "Google Cloud",
    docsUrl: "https://console.cloud.google.com/iam-admin/serviceaccounts",
    color: "text-blue-500",
  },
  azurerm: {
    name: "Azure",
    docsUrl:
      "https://portal.azure.com/#blade/Microsoft_AAD_IAM/ActiveDirectoryMenuBlade/RegisteredApps",
    color: "text-blue-700",
  },
  cloudflare: {
    name: "Cloudflare",
    docsUrl: "https://dash.cloudflare.com/profile/api-tokens",
    color: "text-orange-500",
  },
};

/**
 * Provider icon component.
 */
function ProviderIcon({
  provider,
  className,
}: {
  provider: string;
  className?: string;
}): React.ReactElement {
  const config = PROVIDER_CONFIG[provider];
  const colorClass = config?.color || "text-gray-500";

  switch (provider.toLowerCase()) {
    case "digitalocean":
      return (
        <svg
          className={cn("h-6 w-6", colorClass, className)}
          viewBox="0 0 24 24"
          fill="currentColor"
        >
          <path d="M12 0C5.37 0 0 5.37 0 12c0 5.02 3.11 9.32 7.5 11.1v-3.56c-2.94-.56-5-3.18-5-6.04v-1h4v1c0 1.66.84 3 2 3v-4h-4V9.5c0-1.66.84-3 2-3v4h4v-4c1.16 0 2 1.34 2 3v3h-4v4c1.16 0 2-1.34 2-3v-1h4v1c0 2.86-2.06 5.48-5 6.04v3.56c4.39-1.78 7.5-6.08 7.5-11.1C24 5.37 18.63 0 12 0z" />
        </svg>
      );
    case "aws":
      return (
        <svg
          className={cn("h-6 w-6", colorClass, className)}
          viewBox="0 0 24 24"
          fill="currentColor"
        >
          <path d="M6.763 10.036c0 .296.032.535.088.71.064.176.144.368.256.576.04.063.056.127.056.183 0 .08-.048.16-.152.24l-.503.335a.383.383 0 0 1-.208.072c-.08 0-.16-.04-.239-.112a2.47 2.47 0 0 1-.287-.375 6.18 6.18 0 0 1-.248-.471c-.622.734-1.405 1.101-2.347 1.101-.67 0-1.205-.191-1.596-.574-.391-.384-.59-.894-.59-1.533 0-.678.239-1.23.726-1.644.487-.415 1.133-.623 1.955-.623.272 0 .551.024.846.064.296.04.6.104.918.176v-.583c0-.607-.127-1.03-.375-1.277-.255-.248-.686-.367-1.3-.367-.28 0-.568.031-.863.103-.296.072-.583.16-.862.272a2.287 2.287 0 0 1-.28.104.488.488 0 0 1-.127.023c-.112 0-.168-.08-.168-.247v-.391c0-.128.016-.224.056-.28a.597.597 0 0 1 .224-.167c.279-.144.614-.264 1.005-.36a4.84 4.84 0 0 1 1.246-.151c.95 0 1.644.216 2.091.647.439.43.662 1.085.662 1.963v2.586zm-3.24 1.214c.263 0 .534-.048.822-.144.287-.096.543-.271.758-.51.128-.152.224-.32.272-.512.047-.191.08-.423.08-.694v-.335a6.66 6.66 0 0 0-.735-.136 6.02 6.02 0 0 0-.75-.048c-.535 0-.926.104-1.19.32-.263.215-.39.518-.39.917 0 .375.095.655.295.846.191.2.47.296.838.296zm6.41.862c-.144 0-.24-.024-.304-.08-.064-.048-.12-.16-.168-.311L7.586 5.55a1.398 1.398 0 0 1-.072-.32c0-.128.064-.2.191-.2h.783c.151 0 .255.025.31.08.065.048.113.16.16.312l1.342 5.284 1.245-5.284c.04-.16.088-.264.151-.312a.549.549 0 0 1 .32-.08h.638c.152 0 .256.025.32.08.063.048.12.16.151.312l1.261 5.348 1.381-5.348c.048-.16.104-.264.16-.312a.52.52 0 0 1 .311-.08h.743c.127 0 .2.065.2.2 0 .04-.009.08-.017.128a1.137 1.137 0 0 1-.056.2l-1.923 6.17c-.048.16-.104.264-.168.32a.492.492 0 0 1-.303.08h-.687c-.151 0-.255-.024-.32-.08-.063-.056-.119-.16-.15-.32l-1.238-5.148-1.23 5.14c-.04.16-.087.264-.15.32-.065.056-.177.08-.32.08zm10.256.215c-.415 0-.83-.048-1.229-.143-.399-.096-.71-.2-.918-.32-.128-.071-.216-.151-.248-.223a.563.563 0 0 1-.048-.224v-.407c0-.167.064-.247.183-.247.048 0 .096.008.144.024.048.016.12.048.2.08.271.12.566.215.878.279.319.064.63.096.95.096.502 0 .894-.088 1.165-.264a.86.86 0 0 0 .415-.758.777.777 0 0 0-.215-.559c-.144-.151-.416-.287-.807-.415l-1.157-.36c-.583-.183-1.014-.454-1.277-.813a1.902 1.902 0 0 1-.4-1.158c0-.335.073-.63.216-.886.144-.255.335-.479.575-.654.24-.184.51-.32.83-.415.32-.096.655-.136 1.006-.136.175 0 .359.008.535.032.183.024.35.056.518.088.16.04.32.08.463.128.144.048.256.096.336.144a.69.69 0 0 1 .24.2.43.43 0 0 1 .071.263v.375c0 .168-.064.256-.184.256a.83.83 0 0 1-.303-.096 3.652 3.652 0 0 0-1.532-.311c-.455 0-.815.071-1.062.223-.248.152-.375.383-.375.71 0 .224.08.416.24.567.159.152.454.304.877.44l1.134.358c.574.184.99.44 1.237.767.247.327.367.702.367 1.117 0 .343-.072.655-.207.926a2.08 2.08 0 0 1-.59.703 2.79 2.79 0 0 1-.894.447c-.351.112-.727.168-1.141.168z" />
        </svg>
      );
    case "cloudflare":
      return (
        <svg
          className={cn("h-6 w-6", colorClass, className)}
          viewBox="0 0 24 24"
          fill="currentColor"
        >
          <path d="M16.5 5.5c1.93 0 3.5 1.57 3.5 3.5 0 .28-.03.55-.1.82l.2.02c2.21 0 4 1.79 4 4s-1.79 4-4 4H6c-2.76 0-5-2.24-5-5 0-2.64 2.05-4.78 4.65-4.96C6.61 5.71 9.11 4 12 4c2.56 0 4.8 1.38 6.02 3.44.15-.04.31-.06.48-.06z" />
        </svg>
      );
    default:
      return <Cloud className={cn("h-6 w-6", colorClass, className)} />;
  }
}

/**
 * Validates basic credential format (not security validation - backend does that).
 */
function validateCredentialFormat(key: string, value: string): string | null {
  if (key.includes("aws_access_key_id") && !/^AK[A-Z0-9]{18}$/.test(value)) {
    return 'AWS Access Key ID should start with "AK" followed by 18 characters';
  }
  if (key.includes("do_token") && !/^dop_v1_[a-f0-9]{64}$/.test(value)) {
    return 'DigitalOcean token should start with "dop_v1_"';
  }
  return null;
}

/**
 * CredentialCollectionCard allows in-conversation credential collection.
 */
export function CredentialCollectionCard({
  provider,
  reason,
  requiredFields,
  existingHint,
  onSubmit,
  onCancel,
  onGoToSettings,
}: CredentialCollectionCardProps): React.ReactElement {
  const [credentials, setCredentials] = useState<Record<string, string>>({});
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [showValues, setShowValues] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});

  const config = PROVIDER_CONFIG[provider] || {
    name: provider,
    docsUrl: "",
    color: "text-gray-500",
  };

  const reasonMessages: Record<"missing" | "invalid" | "expired", string> = {
    missing: `To deploy to ${config.name}, I need your API credentials.`,
    invalid: `Your ${config.name} credentials appear to be invalid. Please provide updated credentials.`,
    expired: `Your ${config.name} credentials have expired. Please provide new credentials.`,
  };

  const allFieldsFilled = requiredFields.every((f) => credentials[f.key]?.trim());

  const handleFieldChange = (key: string, value: string) => {
    setCredentials((prev) => ({ ...prev, [key]: value }));
    // Clear field error when user starts typing
    if (fieldErrors[key]) {
      setFieldErrors((prev) => {
        const next = { ...prev };
        delete next[key];
        return next;
      });
    }
  };

  const handleSubmit = async () => {
    setError(null);
    setFieldErrors({});

    // Validate field formats
    const newFieldErrors: Record<string, string> = {};
    for (const field of requiredFields) {
      const value = credentials[field.key] || "";
      const formatError = validateCredentialFormat(field.key, value);
      if (formatError) {
        newFieldErrors[field.key] = formatError;
      }
    }

    if (Object.keys(newFieldErrors).length > 0) {
      setFieldErrors(newFieldErrors);
      return;
    }

    setIsSubmitting(true);
    try {
      await onSubmit(credentials);
      // Clear credentials from state immediately after successful submission
      setCredentials({});
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to validate credentials");
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="my-4 border border-amber-200 bg-amber-50 p-4 dark:border-amber-800 dark:bg-amber-950">
      {/* Header */}
      <div className="mb-3 flex items-center gap-3">
        <div className="bg-amber-100 p-2 dark:bg-amber-900/50">
          <ProviderIcon provider={provider} />
        </div>
        <div className="flex-1">
          <h4 className="flex items-center gap-2 font-semibold text-amber-900 dark:text-amber-100">
            <Key className="h-4 w-4" />
            Credentials Required
          </h4>
          <p className="text-sm text-amber-700 dark:text-amber-300">{reasonMessages[reason]}</p>
        </div>
      </div>

      {/* Existing hint */}
      {existingHint && (
        <div className="mb-3 text-sm text-amber-600 dark:text-amber-400">
          <AlertCircle className="mr-1 inline h-4 w-4" />
          Existing credential ending in: <span className="font-mono">***{existingHint}</span>
        </div>
      )}

      {/* Credential fields */}
      <div className="mb-4 space-y-3">
        {requiredFields.map((field) => (
          <div key={field.key}>
            <label className="mb-1 block text-sm font-medium text-gray-700 dark:text-gray-300">
              {field.label}
              {field.helpUrl && (
                <a
                  href={field.helpUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="ml-2 inline-flex items-center gap-1 text-amber-600 hover:text-amber-700 dark:text-amber-400 dark:hover:text-amber-300"
                >
                  <span className="text-xs">Where do I find this?</span>
                  <ExternalLink className="h-3 w-3" />
                </a>
              )}
            </label>

            <div className="relative">
              {field.type === "textarea" ? (
                <textarea
                  value={credentials[field.key] || ""}
                  onChange={(e) => handleFieldChange(field.key, e.target.value)}
                  placeholder={field.placeholder}
                  rows={4}
                  autoComplete="off"
                  autoCorrect="off"
                  autoCapitalize="off"
                  spellCheck="false"
                  data-lpignore="true"
                  data-1p-ignore="true"
                  className={cn(
                    "w-full border px-3 py-2 font-mono text-sm",
                    fieldErrors[field.key]
                      ? "border-red-300 bg-red-50 dark:border-red-700 dark:bg-red-950"
                      : "border-gray-300 bg-white dark:border-gray-600 dark:bg-gray-800 dark:text-gray-100"
                  )}
                />
              ) : (
                <input
                  type={field.type === "password" && !showValues ? "password" : "text"}
                  value={credentials[field.key] || ""}
                  onChange={(e) => handleFieldChange(field.key, e.target.value)}
                  placeholder={field.placeholder}
                  autoComplete="off"
                  autoCorrect="off"
                  autoCapitalize="off"
                  spellCheck="false"
                  data-lpignore="true"
                  data-1p-ignore="true"
                  className={cn(
                    "w-full border px-3 py-2 pr-10 font-mono text-sm",
                    fieldErrors[field.key]
                      ? "border-red-300 bg-red-50 dark:border-red-700 dark:bg-red-950"
                      : "border-gray-300 bg-white dark:border-gray-600 dark:bg-gray-800 dark:text-gray-100"
                  )}
                />
              )}

              {/* Toggle visibility for password fields */}
              {field.type === "password" && (
                <button
                  type="button"
                  onClick={() => setShowValues(!showValues)}
                  className="absolute right-2 top-1/2 -translate-y-1/2 text-gray-400 hover:text-gray-600 dark:text-gray-500 dark:hover:text-gray-300"
                  aria-label={showValues ? "Hide value" : "Show value"}
                >
                  {showValues ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              )}
            </div>

            {/* Field error */}
            {fieldErrors[field.key] && (
              <p className="mt-1 text-xs text-red-600 dark:text-red-400">
                {fieldErrors[field.key]}
              </p>
            )}
          </div>
        ))}
      </div>

      {/* Error message */}
      {error && (
        <div className="mb-4 flex items-start gap-2 border border-red-200 bg-red-50 p-3 text-sm text-red-700 dark:border-red-800 dark:bg-red-950 dark:text-red-300">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
          {error}
        </div>
      )}

      {/* Actions */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Button
            onClick={handleSubmit}
            disabled={!allFieldsFilled || isSubmitting}
            className="bg-forest-600 text-white hover:bg-forest-700"
          >
            {isSubmitting ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" />
                Validating...
              </>
            ) : (
              <>
                <CheckCircle className="h-4 w-4" />
                Validate & Continue
              </>
            )}
          </Button>

          <Button variant="outline" onClick={onCancel} disabled={isSubmitting}>
            Cancel
          </Button>
        </div>

        {/* Link to settings */}
        <button
          onClick={onGoToSettings}
          className="flex items-center gap-1 text-sm text-gray-500 hover:text-gray-700 dark:text-gray-400 dark:hover:text-gray-200"
        >
          <Settings className="h-4 w-4" />
          Manage in Settings
        </button>
      </div>

      {/* Docs link */}
      {config.docsUrl && (
        <div className="mt-3 border-t border-amber-200 pt-3 dark:border-amber-800">
          <a
            href={config.docsUrl}
            target="_blank"
            rel="noopener noreferrer"
            className="flex items-center gap-1 text-xs text-amber-600 hover:text-amber-700 dark:text-amber-400 dark:hover:text-amber-300"
          >
            <ExternalLink className="h-3 w-3" />
            Get credentials from {config.name}
          </a>
        </div>
      )}
    </div>
  );
}

export default CredentialCollectionCard;
