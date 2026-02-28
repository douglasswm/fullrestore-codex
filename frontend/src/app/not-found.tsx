/**
 * Custom 404 Not Found page with Greptile-inspired aesthetic.
 */

import { Home, Search } from "lucide-react";
import Link from "next/link";

export default function NotFound() {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-gray-50 px-6 py-24">
      <div className="text-center">
        {/* 404 Badge */}
        <span className="mb-4 inline-block bg-red-100 px-3 py-1 font-mono text-sm font-medium text-red-600">
          404
        </span>

        {/* Heading */}
        <h1 className="font-display text-4xl font-bold text-gray-900 sm:text-5xl">
          Page not found
        </h1>

        {/* Description */}
        <p className="mx-auto mt-4 max-w-md text-gray-600">
          The page you&apos;re looking for doesn&apos;t exist or has been moved. Check the URL or
          head back to the dashboard.
        </p>

        {/* Actions */}
        <div className="mt-8 flex flex-col items-center gap-4 sm:flex-row sm:justify-center">
          <Link
            href="/chat"
            className="inline-flex items-center gap-2 bg-forest-500 px-6 py-3 font-medium text-white transition-colors hover:bg-forest-600"
          >
            <Home className="h-4 w-4" />
            Go to Dashboard
          </Link>

          <Link
            href="/repositories"
            className="inline-flex items-center gap-2 border border-gray-300 bg-white px-6 py-3 font-medium text-gray-700 transition-colors hover:bg-gray-50"
          >
            <Search className="h-4 w-4" />
            Browse Repositories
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
