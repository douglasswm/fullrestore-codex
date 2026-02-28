/**
 * Repository detail page with Greptile-inspired sidebar layout.
 */

"use client";

import { ExternalLink, Rocket } from "lucide-react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { ToastContainer } from "@/components/notifications/NotificationToast";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { PageHeader } from "@/components/ui/PageHeader";
import { SectionLabel } from "@/components/ui/SectionLabel";
import { repositoriesService, Repository } from "@/services/repositories";
import { useAuthStore } from "@/stores/authStore";

export default function RepositoryDetailPage() {
  const router = useRouter();
  const params = useParams();
  const { isAuthenticated } = useAuthStore();
  const [repository, setRepository] = useState<Repository | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const owner = params.owner as string;
  const repo = params.repo as string;

  const fetchRepository = useCallback(async () => {
    setIsLoading(true);
    setError(null);

    try {
      const data = await repositoriesService.get(owner, repo);
      setRepository(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load repository");
    } finally {
      setIsLoading(false);
    }
  }, [owner, repo]);

  useEffect(() => {
    if (!isAuthenticated) {
      router.push("/");
      return;
    }

    fetchRepository();
  }, [isAuthenticated, router, fetchRepository]);

  if (!isAuthenticated) {
    return null;
  }

  if (isLoading) {
    return (
      <div className="flex items-center justify-center py-16">
        <div className="text-center">
          <LoadingSpinner size="lg" className="mx-auto mb-4 text-forest-500" />
          <p className="text-gray-600">Loading repository...</p>
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <Alert variant="error" className="text-center">
        <p className="mb-4">{error}</p>
        <button
          onClick={fetchRepository}
          className="bg-red-600 px-4 py-2 text-white hover:bg-red-700"
        >
          Retry
        </button>
      </Alert>
    );
  }

  if (!repository) {
    return null;
  }

  return (
    <>
      {/* Page Header */}
      <PageHeader
        title={repository.full_name}
        badge={repository.private ? "Private" : undefined}
        action={
          <div className="flex items-center gap-3">
            <a href={repository.html_url} target="_blank" rel="noopener noreferrer">
              <Button variant="secondary">
                <ExternalLink className="mr-2 h-4 w-4" />
                View on GitHub
              </Button>
            </a>
            <Link href="/chat">
              <Button variant="cta">
                <Rocket className="mr-2 h-4 w-4" />
                Deploy
              </Button>
            </Link>
          </div>
        }
      />

      <div className="grid grid-cols-1 gap-8 lg:grid-cols-3">
        {/* Repository Info */}
        <div className="space-y-6 lg:col-span-2">
          {/* Description Card */}
          <div className="border border-gray-200 bg-white p-6">
            <SectionLabel className="mb-4">About</SectionLabel>
            {repository.description ? (
              <p className="text-gray-600">{repository.description}</p>
            ) : (
              <p className="italic text-gray-400">No description provided</p>
            )}
          </div>

          {/* Quick Actions */}
          <div className="border border-gray-200 bg-white p-6">
            <SectionLabel className="mb-4">Quick Actions</SectionLabel>
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <Link
                href="/chat"
                className="flex items-center gap-3 border border-gray-200 p-4 transition-colors hover:border-forest-500 hover:bg-forest-50"
              >
                <div className="flex h-10 w-10 items-center justify-center bg-forest-100">
                  <Rocket className="h-5 w-5 text-forest-600" />
                </div>
                <div>
                  <p className="font-medium text-gray-900">Deploy</p>
                  <p className="text-sm text-gray-500">Deploy this repository</p>
                </div>
              </Link>

              <a
                href={repository.html_url}
                target="_blank"
                rel="noopener noreferrer"
                className="flex items-center gap-3 border border-gray-200 p-4 transition-colors hover:border-gray-400 hover:bg-gray-50"
              >
                <div className="flex h-10 w-10 items-center justify-center bg-gray-100">
                  <ExternalLink className="h-5 w-5 text-gray-600" />
                </div>
                <div>
                  <p className="font-medium text-gray-900">View Source</p>
                  <p className="text-sm text-gray-500">Open on GitHub</p>
                </div>
              </a>
            </div>
          </div>
        </div>

        {/* Sidebar Details */}
        <div className="space-y-6">
          <div className="border border-gray-200 bg-white p-6">
            <SectionLabel className="mb-4">Details</SectionLabel>
            <dl className="space-y-4">
              <div>
                <dt className="text-sm text-gray-500">Owner</dt>
                <dd className="font-medium text-gray-900">{repository.owner}</dd>
              </div>
              <div>
                <dt className="text-sm text-gray-500">Default Branch</dt>
                <dd className="font-medium text-gray-900">{repository.default_branch}</dd>
              </div>
              <div>
                <dt className="text-sm text-gray-500">Visibility</dt>
                <dd className="font-medium text-gray-900">
                  {repository.private ? "Private" : "Public"}
                </dd>
              </div>
            </dl>
          </div>
        </div>
      </div>

      <ToastContainer />
    </>
  );
}
