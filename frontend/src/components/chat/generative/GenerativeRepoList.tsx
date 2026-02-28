"use client";

import { GitBranch, Globe, Lock, Search } from "lucide-react";
import Link from "next/link";
import { useEffect, useMemo, useState } from "react";

import { Repository, repositoriesService } from "@/services/repositories";

interface GenerativeRepoListProps {
  limit?: number;
}

export function GenerativeRepoList({ limit = 10 }: GenerativeRepoListProps) {
  const [repositories, setRepositories] = useState<Repository[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState("");

  useEffect(() => {
    repositoriesService
      .list(1, 100)
      .then((res) => setRepositories(res.repositories))
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load repos"))
      .finally(() => setIsLoading(false));
  }, []);

  const filtered = useMemo(() => {
    if (!search.trim()) return repositories;
    const q = search.toLowerCase();
    return repositories.filter(
      (r) => r.full_name.toLowerCase().includes(q) || r.description?.toLowerCase().includes(q)
    );
  }, [repositories, search]);

  const display = filtered.slice(0, limit);

  if (isLoading) {
    return (
      <div className="grid grid-cols-2 gap-2">
        {[1, 2, 3, 4].map((i) => (
          <div key={i} className="h-20 animate-pulse rounded bg-gray-100 dark:bg-gray-800" />
        ))}
      </div>
    );
  }

  if (error) {
    return (
      <div className="border border-red-200 bg-red-50 p-4 text-sm text-red-600 dark:border-red-800 dark:bg-red-950 dark:text-red-400">
        {error}
      </div>
    );
  }

  if (repositories.length === 0) {
    return (
      <div className="border border-dashed border-gray-300 p-6 text-center text-sm text-gray-500 dark:border-gray-600 dark:text-gray-400">
        No repositories connected. Connect a GitHub repository to get started.
      </div>
    );
  }

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between px-1">
        <h3 className="text-sm font-medium text-gray-500 dark:text-gray-400">
          Connected Repositories ({repositories.length})
        </h3>
        {filtered.length > limit && (
          <span className="text-xs text-gray-400">
            Showing {limit} of {filtered.length}
          </span>
        )}
      </div>

      {repositories.length > 3 && (
        <div className="relative">
          <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-gray-400" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search repositories..."
            className="w-full border border-gray-200 bg-white py-2 pl-9 pr-3 text-sm text-gray-900 placeholder-gray-400 focus:border-forest-500 focus:outline-none focus:ring-1 focus:ring-forest-500 dark:border-gray-700 dark:bg-gray-900 dark:text-white"
          />
        </div>
      )}

      {display.length === 0 && search && (
        <div className="py-4 text-center text-sm text-gray-500">
          No repositories match &quot;{search}&quot;
        </div>
      )}

      <div className="grid grid-cols-2 gap-2">
        {display.map((repo) => {
          const [owner, name] = repo.full_name.split("/");
          return (
            <Link
              key={repo.id}
              href={`/repositories/${owner}/${name}`}
              className="dark:hover:bg-forest-950 flex items-start gap-3 border border-gray-200 bg-white px-4 py-3 transition-colors hover:border-forest-300 hover:bg-forest-50 dark:border-gray-700 dark:bg-gray-900 dark:hover:border-forest-700"
            >
              <div className="flex h-8 w-8 shrink-0 items-center justify-center bg-gray-100 dark:bg-gray-800">
                <GitBranch className="h-4 w-4 text-gray-500" />
              </div>
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-2">
                  <span className="truncate text-sm font-medium text-gray-900 dark:text-white">
                    {repo.full_name}
                  </span>
                  {repo.private ? (
                    <Lock className="h-3 w-3 shrink-0 text-gray-400" />
                  ) : (
                    <Globe className="h-3 w-3 shrink-0 text-gray-400" />
                  )}
                </div>
                {repo.description && (
                  <p className="truncate text-xs text-gray-500">{repo.description}</p>
                )}
                <div className="mt-1 text-xs text-gray-400">{repo.default_branch}</div>
              </div>
            </Link>
          );
        })}
      </div>
    </div>
  );
}
