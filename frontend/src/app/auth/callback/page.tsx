/**
 * GitHub OAuth callback page.
 * T073 [US1] - Handles OAuth redirect and token exchange.
 * Updated for Greptile-inspired aesthetic: sharp corners, forest accents.
 */

"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useRef, useState } from "react";

import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { authService } from "@/services/auth";
import { useAuthStore } from "@/stores/authStore";

interface GitHubAppPromptState {
  show: boolean;
  installUrl?: string;
}

function AuthCallbackContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { setUser, setTokens, setGitHubApp } = useAuthStore();
  const [error, setError] = useState<string | null>(null);
  const [_isLoading, setIsLoading] = useState(true);
  const [githubAppPrompt, setGithubAppPrompt] = useState<GitHubAppPromptState>({
    show: false,
  });

  // Prevent double execution in React Strict Mode
  const hasProcessed = useRef(false);

  useEffect(() => {
    const handleCallback = async () => {
      // Skip if already processed (React Strict Mode protection)
      if (hasProcessed.current) {
        return;
      }

      const code = searchParams.get("code");
      const state = searchParams.get("state");
      const errorParam = searchParams.get("error");
      const errorDescription = searchParams.get("error_description");

      if (errorParam) {
        setError(errorDescription || "Authentication failed");
        setIsLoading(false);
        return;
      }

      if (!code) {
        setError("No authorization code received");
        setIsLoading(false);
        return;
      }

      if (!state) {
        setError("No state parameter received - possible CSRF attack");
        setIsLoading(false);
        return;
      }

      // Mark as processed before making the API call
      hasProcessed.current = true;

      try {
        const result = await authService.handleCallback(code, state);

        // Store tokens and user info
        setTokens(result.tokens.access_token, result.tokens.refresh_token);
        setUser({
          id: result.user.id,
          github_username: result.user.github_username,
          avatar_url: result.user.avatar_url,
          email: result.user.email,
        });

        // Store GitHub App state
        setGitHubApp({
          installed: result.github_app_installed,
          installationUrl: result.github_app_installation_url,
        });

        // Check if GitHub App needs to be installed (now required, no skip)
        if (result.requires_installation && result.github_app_installation_url) {
          setIsLoading(false);
          setGithubAppPrompt({
            show: true,
            installUrl: result.github_app_installation_url,
          });
          return;
        }

        // Check if onboarding is required
        if (result.onboarding_required) {
          router.push("/onboarding");
          return;
        }

        // Redirect to chat (command center)
        router.push("/chat");
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to complete authentication");
        setIsLoading(false);
      }
    };

    handleCallback();
  }, [searchParams, setUser, setTokens, setGitHubApp, router]);

  const handleInstallApp = () => {
    if (githubAppPrompt.installUrl) {
      window.location.href = githubAppPrompt.installUrl;
    }
  };

  if (error) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-cream">
        <div className="mx-auto max-w-md border border-red-200 bg-red-50 p-6 text-center">
          <h1 className="mb-2 font-display text-xl font-semibold text-red-800">
            Authentication Error
          </h1>
          <p className="mb-4 text-red-600">{error}</p>
          <button
            onClick={() => router.push("/")}
            className="bg-red-600 px-4 py-2 text-white hover:bg-red-700"
          >
            Return Home
          </button>
        </div>
      </div>
    );
  }

  if (githubAppPrompt.show) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-cream">
        <div className="mx-auto max-w-lg border border-gray-200 bg-white p-8 shadow-lg">
          <div className="mb-6 text-center">
            <div className="mx-auto mb-4 flex h-16 w-16 items-center justify-center bg-forest-100">
              <svg className="h-8 w-8 text-forest-600" fill="currentColor" viewBox="0 0 24 24">
                <path d="M12 0c-6.626 0-12 5.373-12 12 0 5.302 3.438 9.8 8.207 11.387.599.111.793-.261.793-.577v-2.234c-3.338.726-4.033-1.416-4.033-1.416-.546-1.387-1.333-1.756-1.333-1.756-1.089-.745.083-.729.083-.729 1.205.084 1.839 1.237 1.839 1.237 1.07 1.834 2.807 1.304 3.492.997.107-.775.418-1.305.762-1.604-2.665-.305-5.467-1.334-5.467-5.931 0-1.311.469-2.381 1.236-3.221-.124-.303-.535-1.524.117-3.176 0 0 1.008-.322 3.301 1.23.957-.266 1.983-.399 3.003-.404 1.02.005 2.047.138 3.006.404 2.291-1.552 3.297-1.23 3.297-1.23.653 1.653.242 2.874.118 3.176.77.84 1.235 1.911 1.235 3.221 0 4.609-2.807 5.624-5.479 5.921.43.372.823 1.102.823 2.222v3.293c0 .319.192.694.801.576 4.765-1.589 8.199-6.086 8.199-11.386 0-6.627-5.373-12-12-12z" />
              </svg>
            </div>
            <h1 className="mb-2 font-display text-2xl font-bold text-gray-900">
              Install FullRestore GitHub App
            </h1>
            <p className="text-gray-600">
              To deploy your repositories, FullRestore needs access to your GitHub account. Install
              our GitHub App to grant repository access.
            </p>
          </div>

          <div className="mb-6 bg-gray-50 p-4">
            <h2 className="mb-2 font-semibold text-gray-800">What the app can access:</h2>
            <ul className="space-y-2 text-sm text-gray-600">
              <li className="flex items-start">
                <svg
                  className="mr-2 mt-0.5 h-4 w-4 text-forest-500"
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
                Read repository contents and metadata
              </li>
              <li className="flex items-start">
                <svg
                  className="mr-2 mt-0.5 h-4 w-4 text-forest-500"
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
                Receive webhook events for deployments
              </li>
              <li className="flex items-start">
                <svg
                  className="mr-2 mt-0.5 h-4 w-4 text-forest-500"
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
                You choose which repositories to grant access
              </li>
            </ul>
          </div>

          <div className="space-y-3">
            <button
              onClick={handleInstallApp}
              className="w-full bg-forest-500 px-4 py-3 font-semibold text-white transition hover:bg-forest-600"
            >
              Install GitHub App
            </button>
          </div>

          <p className="mt-4 text-center text-xs text-gray-500">
            GitHub App installation is required to deploy your repositories.
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-cream">
      <div className="text-center">
        <LoadingSpinner size="lg" className="mx-auto mb-4 text-forest-500" />
        <p className="text-gray-600">Completing authentication...</p>
      </div>
    </div>
  );
}

function AuthCallbackFallback() {
  return (
    <div className="flex min-h-screen items-center justify-center bg-cream">
      <div className="text-center">
        <LoadingSpinner size="lg" className="mx-auto mb-4 text-forest-500" />
        <p className="text-gray-600">Loading...</p>
      </div>
    </div>
  );
}

export default function AuthCallbackPage() {
  return (
    <Suspense fallback={<AuthCallbackFallback />}>
      <AuthCallbackContent />
    </Suspense>
  );
}
