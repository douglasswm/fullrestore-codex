/**
 * GitHub App installation callback page.
 * Handles redirect after user installs the GitHub App.
 * Updated for Greptile-inspired aesthetic: sharp corners, forest accents.
 */

"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";

import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { useAuthStore } from "@/stores/authStore";

function GitHubInstallCallbackContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { setGitHubApp } = useAuthStore();
  const [status, setStatus] = useState<"loading" | "success" | "error">("loading");
  const [message, setMessage] = useState("");

  useEffect(() => {
    const handleInstallCallback = () => {
      // GitHub sends these parameters after installation:
      // - installation_id: The ID of the installation
      // - setup_action: "install" for new installations, "update" for permission updates
      const installationId = searchParams.get("installation_id");
      const setupAction = searchParams.get("setup_action");

      if (installationId) {
        // Installation successful
        setStatus("success");
        setMessage(
          setupAction === "update"
            ? "GitHub App permissions updated successfully!"
            : "GitHub App installed successfully!"
        );

        // Update the auth store to reflect installation
        setGitHubApp({
          installed: true,
          installationUrl: undefined, // No longer needed
        });

        // Redirect to dashboard after a short delay
        setTimeout(() => {
          router.push("/chat");
        }, 2000);
      } else {
        // No installation_id means something went wrong or user cancelled
        setStatus("error");
        setMessage("Installation was cancelled or failed. Please try again.");
      }
    };

    handleInstallCallback();
  }, [searchParams, router, setGitHubApp]);

  const handleRetry = () => {
    // Get the installation URL from the store and redirect
    const { githubApp } = useAuthStore.getState();
    if (githubApp?.installationUrl) {
      window.location.href = githubApp.installationUrl;
    } else {
      router.push("/chat");
    }
  };

  if (status === "loading") {
    return (
      <div className="flex min-h-screen items-center justify-center bg-cream">
        <div className="text-center">
          <LoadingSpinner size="lg" className="mx-auto mb-4 text-forest-500" />
          <p className="text-gray-600">Processing GitHub App installation...</p>
        </div>
      </div>
    );
  }

  if (status === "success") {
    return (
      <div className="flex min-h-screen items-center justify-center bg-cream">
        <div className="mx-auto max-w-md border border-forest-200 bg-white p-8 text-center shadow-lg">
          <div className="mx-auto mb-4 flex h-16 w-16 items-center justify-center bg-forest-100">
            <svg
              className="h-8 w-8 text-forest-600"
              fill="none"
              viewBox="0 0 24 24"
              stroke="currentColor"
            >
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth={2}
                d="M5 13l4 4L19 7"
              />
            </svg>
          </div>
          <h1 className="mb-2 font-display text-2xl font-bold text-gray-900">Success!</h1>
          <p className="mb-4 text-gray-600">{message}</p>
          <p className="text-sm text-gray-500">Redirecting to dashboard...</p>
        </div>
      </div>
    );
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-cream">
      <div className="mx-auto max-w-md border border-red-200 bg-white p-8 text-center shadow-lg">
        <div className="mx-auto mb-4 flex h-16 w-16 items-center justify-center bg-red-100">
          <svg
            className="h-8 w-8 text-red-600"
            fill="none"
            viewBox="0 0 24 24"
            stroke="currentColor"
          >
            <path
              strokeLinecap="round"
              strokeLinejoin="round"
              strokeWidth={2}
              d="M6 18L18 6M6 6l12 12"
            />
          </svg>
        </div>
        <h1 className="mb-2 font-display text-2xl font-bold text-gray-900">Installation Issue</h1>
        <p className="mb-6 text-gray-600">{message}</p>
        <div className="space-y-3">
          <button
            onClick={handleRetry}
            className="w-full bg-forest-500 px-4 py-3 font-semibold text-white transition hover:bg-forest-600"
          >
            Try Again
          </button>
          <button
            onClick={() => router.push("/chat")}
            className="w-full border border-gray-300 bg-white px-4 py-3 font-medium text-gray-700 transition hover:bg-gray-50"
          >
            Go to Dashboard
          </button>
        </div>
      </div>
    </div>
  );
}

function GitHubInstallFallback() {
  return (
    <div className="flex min-h-screen items-center justify-center bg-cream">
      <div className="text-center">
        <LoadingSpinner size="lg" className="mx-auto mb-4 text-forest-500" />
        <p className="text-gray-600">Loading...</p>
      </div>
    </div>
  );
}

export default function GitHubInstallCallbackPage() {
  return (
    <Suspense fallback={<GitHubInstallFallback />}>
      <GitHubInstallCallbackContent />
    </Suspense>
  );
}
