/**
 * Repository list component.
 * T079 [US1] - Displays list of repositories with pagination.
 * Updated for Greptile-inspired aesthetic: sharp corners, forest accents.
 */

import { Repository } from "@/services/repositories";

import { RepositoryCard } from "./RepositoryCard";

interface RepositoryListProps {
  repositories: Repository[];
  isLoading: boolean;
  hasMore: boolean;
  onLoadMore: () => void;
  onSelect?: (repository: Repository) => void;
  selectedId?: number;
}

export function RepositoryList({
  repositories,
  isLoading,
  hasMore,
  onLoadMore,
  onSelect,
  selectedId,
}: RepositoryListProps) {
  if (isLoading && repositories.length === 0) {
    return (
      <div className="space-y-4">
        {[...Array(5)].map((_, i) => (
          <div key={i} className="animate-pulse border border-gray-200 bg-white p-4">
            <div className="mb-2 h-5 w-1/3 bg-gray-200"></div>
            <div className="mb-3 h-4 w-2/3 bg-gray-200"></div>
            <div className="h-3 w-1/4 bg-gray-200"></div>
          </div>
        ))}
      </div>
    );
  }

  if (repositories.length === 0) {
    return (
      <div className="border border-gray-200 bg-white p-8 text-center">
        <div className="mx-auto mb-4 flex h-16 w-16 items-center justify-center bg-gray-100">
          <svg
            className="h-8 w-8 text-gray-400"
            fill="none"
            viewBox="0 0 24 24"
            stroke="currentColor"
          >
            <path
              strokeLinecap="round"
              strokeLinejoin="round"
              strokeWidth={2}
              d="M3 7v10a2 2 0 002 2h14a2 2 0 002-2V9a2 2 0 00-2-2h-6l-2-2H5a2 2 0 00-2 2z"
            />
          </svg>
        </div>
        <h3 className="mb-2 text-lg font-medium text-gray-900">No repositories found</h3>
        <p className="text-gray-600">
          We couldn&apos;t find any repositories matching your search.
        </p>
      </div>
    );
  }

  return (
    <div>
      <div className="space-y-4">
        {repositories.map((repo) => (
          <RepositoryCard
            key={repo.id}
            repository={repo}
            onSelect={onSelect}
            selected={repo.id === selectedId}
          />
        ))}
      </div>

      {hasMore && (
        <div className="mt-6 text-center">
          <button
            onClick={onLoadMore}
            disabled={isLoading}
            className="bg-gray-100 px-6 py-2 text-gray-700 hover:bg-gray-200 disabled:opacity-50"
          >
            {isLoading ? (
              <span className="flex items-center gap-2">
                <span className="h-4 w-4 animate-spin border-2 border-gray-500 border-t-transparent"></span>
                Loading...
              </span>
            ) : (
              "Load More"
            )}
          </button>
        </div>
      )}
    </div>
  );
}
