/**
 * Provider step - configure cloud provider credentials.
 */

"use client";

import { useState } from "react";

import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { providersService } from "@/services/providers";
import { toast } from "@/stores/notificationStore";

interface ProviderStepProps {
  onNext: () => void;
  onBack: () => void;
}

export function ProviderStep({ onNext, onBack }: ProviderStepProps) {
  const [token, setToken] = useState("");
  const [isVerifying, setIsVerifying] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const [verificationStatus, setVerificationStatus] = useState<"idle" | "success" | "error">(
    "idle"
  );

  const handleVerify = async () => {
    if (!token.trim()) {
      toast.error("Please enter your DigitalOcean API token");
      return;
    }

    setIsVerifying(true);
    setVerificationStatus("idle");

    try {
      const result = await providersService.verifyCredential("digitalocean", { do_token: token });
      if (result.valid) {
        setVerificationStatus("success");
        toast.success("Token verified successfully");
      } else {
        setVerificationStatus("error");
        toast.error(result.message || "Token verification failed");
      }
    } catch {
      setVerificationStatus("error");
      toast.error("Failed to verify token");
    } finally {
      setIsVerifying(false);
    }
  };

  const handleSaveAndContinue = async () => {
    if (verificationStatus !== "success") {
      toast.error("Please verify your token first");
      return;
    }

    setIsSaving(true);
    try {
      await providersService.addCredential("digitalocean", { do_token: token });
      toast.success("Provider credentials saved");
      onNext();
    } catch {
      toast.error("Failed to save credentials");
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <div className="border border-gray-200 bg-white p-8 shadow-lg">
      <div className="mb-6">
        <h1 className="mb-2 font-display text-2xl font-bold text-gray-900">
          Connect Your Cloud Provider
        </h1>
        <p className="text-gray-600">Add your DigitalOcean API token to deploy applications.</p>
      </div>

      <div className="mb-6 bg-gray-50 p-4">
        <h3 className="mb-2 font-semibold text-gray-800">How to get your API Token</h3>
        <ol className="list-inside list-decimal space-y-1 text-sm text-gray-600">
          <li>
            Go to{" "}
            <a
              href="https://cloud.digitalocean.com/account/api/tokens"
              target="_blank"
              rel="noopener noreferrer"
              className="text-forest-600 hover:underline"
            >
              DigitalOcean API Tokens
            </a>
          </li>
          <li>Click &quot;Generate New Token&quot;</li>
          <li>Give it a name like &quot;FullRestore&quot;</li>
          <li>Select both Read and Write scopes</li>
          <li>Copy and paste the token below</li>
        </ol>
      </div>

      <div className="mb-6">
        <label className="mb-2 block text-sm font-medium text-gray-700">
          DigitalOcean API Token
        </label>
        <div className="flex space-x-2">
          <input
            type="password"
            value={token}
            onChange={(e) => {
              setToken(e.target.value);
              setVerificationStatus("idle");
            }}
            placeholder="dop_v1_xxxxxxxx"
            className="flex-1 border border-gray-300 px-3 py-2 focus:border-forest-500 focus:outline-none"
          />
          <button
            onClick={handleVerify}
            disabled={isVerifying || !token.trim()}
            className="bg-gray-100 px-4 py-2 font-medium text-gray-700 transition hover:bg-gray-200 disabled:opacity-50"
          >
            {isVerifying ? <LoadingSpinner size="sm" /> : "Verify"}
          </button>
        </div>
        {verificationStatus === "success" && (
          <p className="mt-2 text-sm text-green-600">Token verified successfully</p>
        )}
        {verificationStatus === "error" && (
          <p className="mt-2 text-sm text-red-600">Token verification failed</p>
        )}
      </div>

      <div className="flex justify-between">
        <button
          onClick={onBack}
          className="border border-gray-300 bg-white px-4 py-2 font-medium text-gray-700 transition hover:bg-gray-50"
        >
          Back
        </button>
        <button
          onClick={handleSaveAndContinue}
          disabled={verificationStatus !== "success" || isSaving}
          className="bg-forest-500 px-6 py-2 font-semibold text-white transition hover:bg-forest-600 disabled:opacity-50"
        >
          {isSaving ? <LoadingSpinner size="sm" /> : "Save & Continue"}
        </button>
      </div>
    </div>
  );
}
