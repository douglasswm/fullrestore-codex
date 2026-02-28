/**
 * Error boundary page with Greptile-inspired aesthetic.
 * Client component that catches errors and provides reset option.
 */

"use client";

import { AlertTriangle, Home, RotateCcw } from "lucide-react";
import Link from "next/link";
import { useEffect } from "react";

interface ErrorProps {
  error: Error & { digest?: string };
  reset: () => void;
}

export default function ErrorPage({ error, reset }: Readonly<ErrorProps>) {
  useEffect(() => {
    // Log the error to an error reporting service
    console.error("Application error:", error);
  }, [error]);

  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-gray-50 px-6 py-24">
      <div className="text-center">
        {/* Error Badge */}
        <span className="mb-4 inline-block bg-red-100 px-3 py-1 font-mono text-sm font-medium text-red-600">
          ERROR
        </span>

        {/* Icon */}
        <div className="mx-auto mb-6 flex h-16 w-16 items-center justify-center bg-red-100">
          <AlertTriangle className="h-8 w-8 text-red-600" />
        </div>

        {/* Heading */}
        <h1 className="font-display text-4xl font-bold text-gray-900 sm:text-5xl">
          Something went wrong
        </h1>

        {/* Description */}
        <p className="mx-auto mt-4 max-w-md text-gray-600">
          An unexpected error occurred. Our team has been notified. You can try again or return to
          the dashboard.
        </p>

        {/* Error details (in development) */}
        {process.env.NODE_ENV === "development" && error.message && (
          <div className="mx-auto mt-6 max-w-lg overflow-auto border border-red-200 bg-red-50 p-4 text-left">
            <p className="font-mono text-sm text-red-800">{error.message}</p>
            {error.digest && (
              <p className="mt-2 font-mono text-xs text-red-600">Digest: {error.digest}</p>
            )}
          </div>
        )}

        {/* Actions */}
        <div className="mt-8 flex flex-col items-center gap-4 sm:flex-row sm:justify-center">
          <button
            onClick={reset}
            className="inline-flex items-center gap-2 bg-forest-500 px-6 py-3 font-medium text-white transition-colors hover:bg-forest-600"
          >
            <RotateCcw className="h-4 w-4" />
            Try Again
          </button>

          <Link
            href="/chat"
            className="inline-flex items-center gap-2 border border-gray-300 bg-white px-6 py-3 font-medium text-gray-700 transition-colors hover:bg-gray-50"
          >
            <Home className="h-4 w-4" />
            Go to Dashboard
          </Link>
        </div>

        {/* Logo */}
        <div className="mt-12">
          <span className="text-lg font-bold text-gray-400">
            <span className="text-forest-500">Full</span>Restore
          </span>
        </div>
      </div>
    </div>
  );
}
