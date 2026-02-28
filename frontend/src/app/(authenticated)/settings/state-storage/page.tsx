/**
 * State Storage Settings page - configure S3-compatible storage for Terraform state.
 */

"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { PageHeader } from "@/components/ui/PageHeader";
import {
  stateStorageService,
  S3StateStorageRequest,
  StateStorageConfig,
} from "@/services/stateStorage";
import { useAuthStore } from "@/stores/authStore";
import { toast } from "@/stores/notificationStore";

export default function StateStorageSettingsPage() {
  const router = useRouter();
  const { isAuthenticated } = useAuthStore();

  const [isLoading, setIsLoading] = useState(true);
  const [existingConfig, setExistingConfig] = useState<StateStorageConfig | null>(null);

  const [provider, setProvider] = useState<"s3" | "minio">("s3");
  const [bucket, setBucket] = useState("");
  const [region, setRegion] = useState("us-east-1");
  const [endpointUrl, setEndpointUrl] = useState("");
  const [accessKeyId, setAccessKeyId] = useState("");
  const [secretAccessKey, setSecretAccessKey] = useState("");

  const [isValidating, setIsValidating] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const [isDeleting, setIsDeleting] = useState(false);
  const [validationStatus, setValidationStatus] = useState<"idle" | "success" | "error">("idle");
  const [validationMessage, setValidationMessage] = useState("");

  const fetchConfig = useCallback(async () => {
    try {
      const config = await stateStorageService.getConfig();
      setExistingConfig(config);
      if (config) {
        // Pre-fill form with existing values (except secrets)
        setProvider(config.provider === "minio" ? "minio" : "s3");
        setBucket(config.bucket || "");
        setRegion(config.region || "us-east-1");
        setEndpointUrl(config.endpoint_url || "");
      }
    } catch {
      // No config exists or error fetching - that's OK
      setExistingConfig(null);
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!isAuthenticated) {
      router.push("/");
      return;
    }
    fetchConfig();
  }, [isAuthenticated, router, fetchConfig]);

  const buildRequest = (): S3StateStorageRequest => ({
    config: {
      provider,
      bucket,
      region,
      endpoint_url: provider === "minio" || endpointUrl ? endpointUrl : undefined,
      access_key_id: accessKeyId,
      secret_access_key: secretAccessKey,
      encrypt: provider === "s3",
      force_path_style: provider === "minio",
    },
  });

  const handleValidate = async () => {
    if (!bucket.trim() || !accessKeyId.trim() || !secretAccessKey.trim()) {
      toast.error("Please fill in all required fields");
      return;
    }

    setIsValidating(true);
    setValidationStatus("idle");
    setValidationMessage("");

    try {
      const result = await stateStorageService.validateConfig(buildRequest());
      if (result.is_valid) {
        setValidationStatus("success");
        setValidationMessage("Storage validated: bucket exists, read/write access confirmed");
        toast.success("Storage configuration validated");
      } else {
        setValidationStatus("error");
        setValidationMessage(result.error_message || "Validation failed");
        toast.error(result.error_message || "Validation failed");
      }
    } catch {
      setValidationStatus("error");
      setValidationMessage("Failed to validate storage configuration");
      toast.error("Failed to validate storage");
    } finally {
      setIsValidating(false);
    }
  };

  const handleSave = async () => {
    if (validationStatus !== "success") {
      toast.error("Please validate your storage configuration first");
      return;
    }

    setIsSaving(true);
    try {
      await stateStorageService.saveConfig(buildRequest());
      toast.success("State storage configuration saved");
      // Refresh the config display
      await fetchConfig();
      // Clear sensitive fields
      setAccessKeyId("");
      setSecretAccessKey("");
      setValidationStatus("idle");
    } catch {
      toast.error("Failed to save storage configuration");
    } finally {
      setIsSaving(false);
    }
  };

  const handleDelete = async () => {
    if (!confirm("Are you sure you want to delete your state storage configuration?")) {
      return;
    }

    setIsDeleting(true);
    try {
      await stateStorageService.deleteConfig();
      toast.success("State storage configuration deleted");
      setExistingConfig(null);
      // Reset form
      setProvider("s3");
      setBucket("");
      setRegion("us-east-1");
      setEndpointUrl("");
      setAccessKeyId("");
      setSecretAccessKey("");
      setValidationStatus("idle");
    } catch {
      toast.error("Failed to delete storage configuration");
    } finally {
      setIsDeleting(false);
    }
  };

  if (!isAuthenticated) {
    return null;
  }

  if (isLoading) {
    return (
      <div className="flex min-h-[400px] items-center justify-center">
        <LoadingSpinner size="lg" />
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-3xl">
      <PageHeader
        title="State Storage"
        subtitle="Configure S3-compatible storage for your Terraform state files"
      />

      {/* Current Configuration Status */}
      {existingConfig ? (
        <div className="mb-6 border border-green-200 bg-green-50 p-4">
          <div className="flex items-center justify-between">
            <div>
              <h3 className="font-semibold text-green-800">Storage Configured</h3>
              <p className="text-sm text-green-700">
                Provider: {existingConfig.provider?.toUpperCase() || "S3"} | Bucket:{" "}
                {existingConfig.bucket} | Region: {existingConfig.region}
                {existingConfig.endpoint_url && ` | Endpoint: ${existingConfig.endpoint_url}`}
              </p>
            </div>
            <button
              onClick={handleDelete}
              disabled={isDeleting}
              className="border border-red-300 bg-white px-3 py-1 text-sm font-medium text-red-600 transition hover:bg-red-50 disabled:opacity-50"
            >
              {isDeleting ? "Deleting..." : "Delete"}
            </button>
          </div>
        </div>
      ) : (
        <div className="mb-6 border border-yellow-200 bg-yellow-50 p-4">
          <h3 className="font-semibold text-yellow-800">No Storage Configured</h3>
          <p className="text-sm text-yellow-700">
            Configure your own S3-compatible storage to maintain full control of your Terraform
            state. Without this, the platform default storage will be used.
          </p>
        </div>
      )}

      {/* Info Box */}
      <div className="mb-6 border border-blue-200 bg-blue-50 p-4">
        <h3 className="mb-1 font-semibold text-blue-800">Why configure state storage?</h3>
        <p className="text-sm text-blue-700">
          Terraform state tracks your deployed resources. Storing it in your own bucket ensures you
          maintain full control and can access it even outside of FullRestore.
        </p>
      </div>

      {/* Configuration Form */}
      <div className="border border-gray-200 bg-white p-6">
        <h2 className="mb-4 text-lg font-semibold text-gray-900">
          {existingConfig ? "Update Configuration" : "New Configuration"}
        </h2>

        <div className="space-y-4">
          {/* Provider Selection */}
          <div>
            <label className="mb-2 block text-sm font-medium text-gray-700">Storage Provider</label>
            <div className="flex space-x-4">
              <label className="flex items-center">
                <input
                  type="radio"
                  name="provider"
                  value="s3"
                  checked={provider === "s3"}
                  onChange={() => setProvider("s3")}
                  className="mr-2"
                />
                AWS S3
              </label>
              <label className="flex items-center">
                <input
                  type="radio"
                  name="provider"
                  value="minio"
                  checked={provider === "minio"}
                  onChange={() => setProvider("minio")}
                  className="mr-2"
                />
                S3-Compatible (DO Spaces, MinIO)
              </label>
            </div>
          </div>

          {/* Bucket Name */}
          <div>
            <label className="mb-2 block text-sm font-medium text-gray-700">
              Bucket Name <span className="text-red-500">*</span>
            </label>
            <input
              type="text"
              value={bucket}
              onChange={(e) => {
                setBucket(e.target.value);
                setValidationStatus("idle");
              }}
              placeholder="my-terraform-state"
              className="w-full border border-gray-300 px-3 py-2 focus:border-forest-500 focus:outline-none"
            />
          </div>

          {/* Region */}
          <div>
            <label className="mb-2 block text-sm font-medium text-gray-700">Region</label>
            <input
              type="text"
              value={region}
              onChange={(e) => {
                setRegion(e.target.value);
                setValidationStatus("idle");
              }}
              placeholder="us-east-1"
              className="w-full border border-gray-300 px-3 py-2 focus:border-forest-500 focus:outline-none"
            />
          </div>

          {/* Endpoint URL (for S3-compatible) */}
          {provider === "minio" && (
            <div>
              <label className="mb-2 block text-sm font-medium text-gray-700">
                Endpoint URL <span className="text-red-500">*</span>
              </label>
              <input
                type="text"
                value={endpointUrl}
                onChange={(e) => {
                  setEndpointUrl(e.target.value);
                  setValidationStatus("idle");
                }}
                placeholder="https://nyc3.digitaloceanspaces.com"
                className="w-full border border-gray-300 px-3 py-2 focus:border-forest-500 focus:outline-none"
              />
            </div>
          )}

          {/* Access Key ID */}
          <div>
            <label className="mb-2 block text-sm font-medium text-gray-700">
              Access Key ID <span className="text-red-500">*</span>
              {existingConfig && (
                <span className="ml-2 text-xs text-gray-500">(enter new value to update)</span>
              )}
            </label>
            <input
              type="text"
              value={accessKeyId}
              onChange={(e) => {
                setAccessKeyId(e.target.value);
                setValidationStatus("idle");
              }}
              placeholder="AKIAIOSFODNN7EXAMPLE"
              className="w-full border border-gray-300 px-3 py-2 focus:border-forest-500 focus:outline-none"
            />
          </div>

          {/* Secret Access Key */}
          <div>
            <label className="mb-2 block text-sm font-medium text-gray-700">
              Secret Access Key <span className="text-red-500">*</span>
              {existingConfig && (
                <span className="ml-2 text-xs text-gray-500">(enter new value to update)</span>
              )}
            </label>
            <input
              type="password"
              value={secretAccessKey}
              onChange={(e) => {
                setSecretAccessKey(e.target.value);
                setValidationStatus("idle");
              }}
              placeholder="wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY"
              className="w-full border border-gray-300 px-3 py-2 focus:border-forest-500 focus:outline-none"
            />
          </div>

          {/* Validation Status */}
          {validationStatus === "success" && (
            <div className="border border-green-200 bg-green-50 p-3">
              <p className="text-sm text-green-700">{validationMessage}</p>
            </div>
          )}
          {validationStatus === "error" && (
            <div className="border border-red-200 bg-red-50 p-3">
              <p className="text-sm text-red-700">{validationMessage}</p>
            </div>
          )}

          {/* Action Buttons */}
          <div className="flex space-x-3 pt-4">
            <button
              onClick={handleValidate}
              disabled={isValidating}
              className="flex-1 border border-gray-300 bg-white px-4 py-2 font-medium text-gray-700 transition hover:bg-gray-50 disabled:opacity-50"
            >
              {isValidating ? (
                <span className="flex items-center justify-center">
                  <LoadingSpinner size="sm" className="mr-2" />
                  Validating...
                </span>
              ) : (
                "Validate"
              )}
            </button>
            <button
              onClick={handleSave}
              disabled={validationStatus !== "success" || isSaving}
              className="flex-1 bg-forest-500 px-4 py-2 font-medium text-white transition hover:bg-forest-600 disabled:opacity-50"
            >
              {isSaving ? (
                <span className="flex items-center justify-center">
                  <LoadingSpinner size="sm" className="mr-2" />
                  Saving...
                </span>
              ) : existingConfig ? (
                "Update Configuration"
              ) : (
                "Save Configuration"
              )}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
