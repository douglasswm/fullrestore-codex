"use client";

import { ExternalLink, Eye, EyeOff } from "lucide-react";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { ToastContainer } from "@/components/notifications/NotificationToast";
import { CredentialCard } from "@/components/provider/CredentialCard";
import { ProviderIcon } from "@/components/provider/ProviderIcon";
import { Button } from "@/components/ui/Button";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { PageHeader } from "@/components/ui/PageHeader";
import {
  CredentialFieldSchema,
  providersService,
  ProviderCredential,
  ProviderHealth,
  ProviderSchema,
} from "@/services/providers";
import { useAuthStore } from "@/stores/authStore";
import { toast } from "@/stores/notificationStore";

export default function ProviderSettingsPage() {
  const router = useRouter();
  const { isAuthenticated } = useAuthStore();

  const [schemas, setSchemas] = useState<ProviderSchema[]>([]);
  const [credentials, setCredentials] = useState<ProviderCredential[]>([]);
  const [health, setHealth] = useState<Record<string, ProviderHealth>>({});
  const [isLoading, setIsLoading] = useState(true);
  const [editingProvider, setEditingProvider] = useState<string | null>(null);
  const [formValues, setFormValues] = useState<Record<string, string>>({});
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [isSaving, setIsSaving] = useState(false);
  const [isVerifying, setIsVerifying] = useState(false);

  const handleFieldChange = useCallback((fieldKey: string, value: string) => {
    setFormValues((prev) => ({ ...prev, [fieldKey]: value }));
    setFieldErrors((prev) => {
      const next = { ...prev };
      delete next[fieldKey];
      return next;
    });
  }, []);

  const fetchData = useCallback(async () => {
    try {
      const [providerSchemas, creds, healthData] = await Promise.all([
        providersService.getProviderSchemas(),
        providersService.list(),
        providersService.getHealth(),
      ]);
      setSchemas(providerSchemas);
      setCredentials(creds);
      setHealth(healthData);
    } catch (error) {
      console.error("Failed to fetch provider data:", error);
      toast.error("Failed to load provider settings");
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!isAuthenticated) {
      router.push("/");
      return;
    }
    fetchData();
  }, [isAuthenticated, router, fetchData]);

  if (!isAuthenticated) {
    return null;
  }

  const getProviderCredential = (providerId: string) =>
    credentials.find((c) => c.provider === providerId);

  const getProviderHealth = (providerId: string) => health[providerId];

  const handleEdit = (providerId: string) => {
    setEditingProvider(providerId);
    setFormValues({});
    setFieldErrors({});
  };

  const handleCancel = () => {
    setEditingProvider(null);
    setFormValues({});
    setFieldErrors({});
  };

  const validateFields = (fields: CredentialFieldSchema[]): boolean => {
    const errors: Record<string, string> = {};
    for (const field of fields) {
      const value = formValues[field.key] || "";
      if (field.required && !value.trim()) {
        errors[field.key] = `${field.label} is required`;
        continue;
      }
      if (field.validation?.pattern && value.trim()) {
        const regex = new RegExp(field.validation.pattern);
        if (!regex.test(value)) {
          errors[field.key] = field.validation.error_message || `Invalid ${field.label} format`;
        }
      }
    }
    setFieldErrors(errors);
    return Object.keys(errors).length === 0;
  };

  const handleVerify = async () => {
    if (!editingProvider) return;
    const schema = schemas.find((s) => s.provider === editingProvider);
    if (!schema || !validateFields(schema.credential_fields)) return;

    setIsVerifying(true);
    try {
      const result = await providersService.verifyCredential(editingProvider, formValues);
      if (result.valid) {
        toast.success("Credentials verified successfully");
      } else {
        toast.error(result.message || "Invalid credentials");
      }
    } catch {
      toast.error("Verification failed");
    } finally {
      setIsVerifying(false);
    }
  };

  const handleSave = async () => {
    if (!editingProvider) return;
    const schema = schemas.find((s) => s.provider === editingProvider);
    if (!schema || !validateFields(schema.credential_fields)) return;

    setIsSaving(true);
    try {
      await providersService.addCredential(editingProvider, formValues);
      toast.success("Provider credentials saved");
      setEditingProvider(null);
      setFormValues({});
      setFieldErrors({});
      fetchData();
    } catch {
      toast.error("Failed to save credentials");
    } finally {
      setIsSaving(false);
    }
  };

  const handleDelete = async (credentialId: string) => {
    if (!confirm("Are you sure you want to remove this provider?")) return;

    try {
      await providersService.deleteCredential(credentialId);
      toast.success("Provider removed");
      fetchData();
    } catch {
      toast.error("Failed to remove provider");
    }
  };

  const availableProviders = schemas.filter((s) => s.status === "available");
  const otherProviders = schemas.filter((s) => s.status !== "available");

  return (
    <>
      <PageHeader
        title="Provider Settings"
        subtitle="Configure cloud provider credentials for deployments"
      />

      {isLoading ? (
        <div className="border border-gray-200 bg-white p-8 text-center dark:border-gray-700 dark:bg-gray-900">
          <LoadingSpinner size="lg" className="mx-auto mb-4 text-forest-500" />
          <p className="text-gray-600 dark:text-gray-400">Loading providers...</p>
        </div>
      ) : (
        <div className="space-y-8">
          {/* Available Providers */}
          {availableProviders.length > 0 && (
            <div className="space-y-6">
              {availableProviders.map((schema) => (
                <ProviderCard
                  key={schema.provider}
                  schema={schema}
                  credential={getProviderCredential(schema.provider)}
                  health={getProviderHealth(schema.provider)}
                  isEditing={editingProvider === schema.provider}
                  formValues={formValues}
                  fieldErrors={fieldErrors}
                  isSaving={isSaving}
                  isVerifying={isVerifying}
                  onEdit={() => handleEdit(schema.provider)}
                  onCancel={handleCancel}
                  onFieldChange={handleFieldChange}
                  onVerify={handleVerify}
                  onSave={handleSave}
                  onDelete={handleDelete}
                />
              ))}
            </div>
          )}

          {/* Coming Soon / Beta Providers */}
          {otherProviders.length > 0 && (
            <div>
              <h2 className="mb-4 text-sm font-medium uppercase tracking-wider text-gray-500">
                {otherProviders.some((p) => p.status === "beta")
                  ? "Beta & Coming Soon"
                  : "Coming Soon"}
              </h2>
              <div className="space-y-6">
                {otherProviders.map((schema) => (
                  <ProviderCard
                    key={schema.provider}
                    schema={schema}
                    credential={getProviderCredential(schema.provider)}
                    health={getProviderHealth(schema.provider)}
                    isEditing={editingProvider === schema.provider}
                    formValues={formValues}
                    fieldErrors={fieldErrors}
                    isSaving={isSaving}
                    isVerifying={isVerifying}
                    onEdit={() => handleEdit(schema.provider)}
                    onCancel={handleCancel}
                    onFieldChange={handleFieldChange}
                    onVerify={handleVerify}
                    onSave={handleSave}
                    onDelete={handleDelete}
                    disabled={schema.status === "coming_soon"}
                  />
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      <ToastContainer />
    </>
  );
}

// ─── Provider Card ──────────────────────────────────────────────────────────

interface ProviderCardProps {
  schema: ProviderSchema;
  credential?: ProviderCredential;
  health?: ProviderHealth;
  isEditing: boolean;
  formValues: Record<string, string>;
  fieldErrors: Record<string, string>;
  isSaving: boolean;
  isVerifying: boolean;
  onEdit: () => void;
  onCancel: () => void;
  onFieldChange: (key: string, value: string) => void;
  onVerify: () => void;
  onSave: () => void;
  onDelete: (credentialId: string) => void;
  disabled?: boolean;
}

function ProviderCard({
  schema,
  credential,
  health,
  isEditing,
  formValues,
  fieldErrors,
  isSaving,
  isVerifying,
  onEdit,
  onCancel,
  onFieldChange,
  onVerify,
  onSave,
  onDelete,
  disabled = false,
}: ProviderCardProps) {
  const statusBadge =
    schema.status === "beta" ? (
      <span className="bg-purple-100 px-2 py-1 text-xs font-medium text-purple-700 dark:bg-purple-900 dark:text-purple-300">
        Beta
      </span>
    ) : schema.status === "coming_soon" ? (
      <span className="bg-gray-200 px-2 py-1 text-xs font-medium text-gray-500 dark:bg-gray-700 dark:text-gray-400">
        Coming Soon
      </span>
    ) : null;

  return (
    <div
      className={`border bg-white p-6 dark:bg-gray-900 ${
        disabled
          ? "border-gray-200 opacity-60 dark:border-gray-700"
          : "border-gray-200 dark:border-gray-700"
      }`}
    >
      <div className="flex items-start justify-between">
        <div className="flex items-start gap-4">
          <div className="flex h-12 w-12 items-center justify-center bg-gray-100 dark:bg-gray-800">
            <ProviderIcon provider={schema.provider} />
          </div>
          <div>
            <h3 className="font-display text-lg font-semibold text-gray-900 dark:text-white">
              {schema.display_name}
            </h3>
            <p className="text-gray-600 dark:text-gray-400">{schema.description}</p>
            {schema.docs_url && (
              <a
                href={schema.docs_url}
                target="_blank"
                rel="noopener noreferrer"
                className="mt-1 inline-flex items-center gap-1 text-xs text-gray-500 hover:text-gray-700 dark:hover:text-gray-300"
              >
                <ExternalLink className="h-3 w-3" />
                Documentation
              </a>
            )}
          </div>
        </div>

        <div>
          {statusBadge ||
            (credential ? (
              <span className="dark:bg-forest-900 bg-forest-100 px-2 py-1 text-sm text-forest-700 dark:text-forest-300">
                Configured
              </span>
            ) : (
              <Button variant="cta" onClick={onEdit} disabled={disabled}>
                Configure
              </Button>
            ))}
        </div>
      </div>

      {/* Credential card when configured and not editing */}
      {credential && !isEditing && (
        <CredentialCard
          credential={credential}
          health={health}
          onUpdate={onEdit}
          onRemove={onDelete}
        />
      )}

      {/* Dynamic credential form */}
      {isEditing && (
        <div className="mt-6 border-t border-gray-200 pt-6 dark:border-gray-700">
          <div className="space-y-4">
            {schema.credential_fields.map((field) => (
              <DynamicCredentialField
                key={field.key}
                field={field}
                value={formValues[field.key] || ""}
                error={fieldErrors[field.key]}
                onChange={(value) => onFieldChange(field.key, value)}
              />
            ))}
          </div>

          <div className="mt-4 flex gap-3">
            <Button variant="secondary" onClick={onVerify} disabled={isVerifying}>
              {isVerifying ? "Verifying..." : "Verify"}
            </Button>
            <Button variant="cta" onClick={onSave} disabled={isSaving}>
              {isSaving ? "Saving..." : "Save"}
            </Button>
            <Button variant="ghost" onClick={onCancel}>
              Cancel
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}

// ─── Dynamic Credential Field ───────────────────────────────────────────────

interface DynamicCredentialFieldProps {
  field: CredentialFieldSchema;
  value: string;
  error?: string;
  onChange: (value: string) => void;
}

function DynamicCredentialField({ field, value, error, onChange }: DynamicCredentialFieldProps) {
  const [showPassword, setShowPassword] = useState(false);
  const inputId = `credential-${field.key}`;

  const baseInputClass = `w-full border px-3 py-2 focus:border-forest-500 focus:ring-2 focus:ring-forest-500 dark:bg-gray-800 dark:text-white ${
    error
      ? "border-red-300 bg-red-50 dark:border-red-700 dark:bg-red-950"
      : "border-gray-300 dark:border-gray-600"
  }`;

  return (
    <div>
      <div className="mb-1 flex items-center gap-2">
        <label
          htmlFor={inputId}
          className="block text-sm font-medium text-gray-700 dark:text-gray-300"
        >
          {field.label}
          {field.required && <span className="ml-1 text-red-500">*</span>}
        </label>
        {field.help_url && (
          <a
            href={field.help_url}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1 text-xs text-forest-600 hover:text-forest-700"
          >
            <ExternalLink className="h-3 w-3" />
            Help
          </a>
        )}
      </div>

      {field.type === "select" && field.options ? (
        <select
          id={inputId}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          className={baseInputClass}
        >
          <option value="">Select {field.label}...</option>
          {field.options.map((opt) => (
            <option key={opt.value} value={opt.value}>
              {opt.label}
            </option>
          ))}
        </select>
      ) : field.type === "textarea" ? (
        <textarea
          id={inputId}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          placeholder={field.placeholder}
          rows={4}
          className={`${baseInputClass} font-mono text-sm`}
          autoComplete="off"
        />
      ) : (
        <div className="relative">
          <input
            id={inputId}
            type={field.type === "password" && !showPassword ? "password" : "text"}
            value={value}
            onChange={(e) => onChange(e.target.value)}
            placeholder={field.placeholder}
            className={`${baseInputClass} ${field.type === "password" ? "pr-10" : ""}`}
            autoComplete="off"
          />
          {field.type === "password" && (
            <button
              type="button"
              onClick={() => setShowPassword(!showPassword)}
              className="absolute right-2 top-1/2 -translate-y-1/2 text-gray-400 hover:text-gray-600 dark:hover:text-gray-300"
              aria-label={showPassword ? "Hide" : "Show"}
            >
              {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
            </button>
          )}
        </div>
      )}

      {error && <p className="mt-1 text-xs text-red-600 dark:text-red-400">{error}</p>}
    </div>
  );
}
