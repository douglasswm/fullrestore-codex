/**
 * Repository card component.
 * T078 [US1] - Displays repository information.
 * Updated for Greptile-inspired aesthetic: sharp corners, forest accents.
 */

import Link from "next/link";

import { Repository } from "@/services/repositories";

interface RepositoryCardProps {
  repository: Repository;
  onSelect?: (repository: Repository) => void;
  selected?: boolean;
}

export function RepositoryCard({ repository, onSelect, selected = false }: RepositoryCardProps) {
  const handleClick = () => {
    if (onSelect) {
      onSelect(repository);
    }
  };

  return (
    <div
      className={`cursor-pointer border bg-white p-4 transition-shadow hover:shadow-md ${
        selected
          ? "border-forest-500 ring-2 ring-forest-200"
          : "border-gray-200 hover:border-gray-300"
      }`}
      onClick={handleClick}
    >
      <div className="flex items-start justify-between">
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2">
            <h3 className="truncate font-semibold text-gray-900">{repository.full_name}</h3>
            {repository.private && (
              <span className="bg-gray-100 px-2 py-0.5 text-xs text-gray-600">Private</span>
            )}
          </div>

          {repository.description && (
            <p className="mt-1 line-clamp-2 text-sm text-gray-600">{repository.description}</p>
          )}

          <div className="mt-3 flex items-center gap-4 text-sm text-gray-500">
            <span className="flex items-center gap-1">
              <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth={2}
                  d="M10 20l4-16m4 4l4 4-4 4M6 16l-4-4 4-4"
                />
              </svg>
              {repository.default_branch}
            </span>
          </div>
        </div>

        <div className="ml-4 flex items-center gap-2">
          <Link
            href={`/repositories/${repository.owner}/${repository.name}`}
            className="text-sm text-forest-600 hover:text-forest-700"
            onClick={(e) => e.stopPropagation()}
          >
            Details
          </Link>
          <Link
            href="/chat"
            className="bg-forest-500 px-3 py-1 text-sm text-white hover:bg-forest-600"
            onClick={(e) => e.stopPropagation()}
          >
            Deploy
          </Link>
        </div>
      </div>
    </div>
  );
}
