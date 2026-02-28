/**
 * State Storage step - configure S3-compatible storage for Terraform state.
 */

"use client";

import { useState } from "react";

import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { stateStorageService, S3StateStorageRequest } from "@/services/stateStorage";
import { toast } from "@/stores/notificationStore";

interface StateStorageStepProps {
  onNext: () => void;
  onBack: () => void;
}

export function StateStorageStep({ onNext, onBack }: StateStorageStepProps) {
  const [provider, setProvider] = useState<"s3" | "minio">("s3");
  const [bucket, setBucket] = useState("");
  const [region, setRegion] = useState("us-east-1");
  const [endpointUrl, setEndpointUrl] = useState("");
  const [accessKeyId, setAccessKeyId] = useState("");
  const [secretAccessKey, setSecretAccessKey] = useState("");

  const [isValidating, setIsValidating] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const [validationStatus, setValidationStatus] = useState<"idle" | "success" | "error">("idle");
  const [validationMessage, setValidationMessage] = useState("");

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

  const handleSaveAndContinue = async () => {
    if (validationStatus !== "success") {
      toast.error("Please validate your storage configuration first");
      return;
    }

    setIsSaving(true);
    try {
      await stateStorageService.saveConfig(buildRequest());
      toast.success("State storage configured");
      onNext();
    } catch {
      toast.error("Failed to save storage configuration");
    } finally {
      setIsSaving(false);
    }
  };

  const handleSkip = () => {
    // Allow skipping for users who want to use platform default
    onNext();
  };

  return (
    <div className="border border-gray-200 bg-white p-8 shadow-lg">
      <div className="mb-6">
        <h1 className="mb-2 font-display text-2xl font-bold text-gray-900">
          Configure State Storage
        </h1>
        <p className="text-gray-600">
          Set up S3-compatible storage to securely store your infrastructure state.
        </p>
      </div>

      <div className="mb-6 border border-blue-200 bg-blue-50 p-4">
        <h3 className="mb-1 font-semibold text-blue-800">Why is this needed?</h3>
        <p className="text-sm text-blue-700">
          Terraform state tracks your deployed resources. Storing it in your own bucket ensures you
          maintain full control and can access it even outside of FullRestore.
        </p>
      </div>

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

        {/* Validate Button */}
        <div>
          <button
            onClick={handleValidate}
            disabled={isValidating}
            className="w-full bg-gray-100 px-4 py-2 font-medium text-gray-700 transition hover:bg-gray-200 disabled:opacity-50"
          >
            {isValidating ? (
              <span className="flex items-center justify-center">
                <LoadingSpinner size="sm" className="mr-2" />
                Validating...
              </span>
            ) : (
              "Validate Configuration"
            )}
          </button>
          {validationStatus === "success" && (
            <p className="mt-2 text-sm text-green-600">{validationMessage}</p>
          )}
          {validationStatus === "error" && (
            <p className="mt-2 text-sm text-red-600">{validationMessage}</p>
          )}
        </div>
      </div>

      <div className="mt-8 flex justify-between">
        <button
          onClick={onBack}
          className="border border-gray-300 bg-white px-4 py-2 font-medium text-gray-700 transition hover:bg-gray-50"
        >
          Back
        </button>
        <div className="flex space-x-2">
          <button
            onClick={handleSkip}
            className="border border-gray-300 bg-white px-4 py-2 font-medium text-gray-500 transition hover:bg-gray-50"
          >
            Skip for Now
          </button>
          <button
            onClick={handleSaveAndContinue}
            disabled={validationStatus !== "success" || isSaving}
            className="bg-forest-500 px-6 py-2 font-semibold text-white transition hover:bg-forest-600 disabled:opacity-50"
          >
            {isSaving ? <LoadingSpinner size="sm" /> : "Save & Continue"}
          </button>
        </div>
      </div>
    </div>
  );
}
