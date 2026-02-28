/**
 * Batch deployment selection UI.
 * T114 [US2] - Multi-repository deployment selection.
 */

import { useState } from "react";

export interface Repository {
  id: string;
  full_name: string;
  default_branch: string;
  description?: string;
}

interface BatchDeploymentProps {
  repositories: Repository[];
  onDeploy: (repositoryIds: string[], provider: string) => Promise<void>;
  isDeploying?: boolean;
}

export function BatchDeployment({
  repositories,
  onDeploy,
  isDeploying = false,
}: BatchDeploymentProps) {
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());
  const [selectedProvider, setSelectedProvider] = useState<string>("digitalocean");

  const handleToggle = (id: string) => {
    const newSelected = new Set(selectedIds);
    if (newSelected.has(id)) {
      newSelected.delete(id);
    } else {
      newSelected.add(id);
    }
    setSelectedIds(newSelected);
  };

  const handleSelectAll = () => {
    if (selectedIds.size === repositories.length) {
      setSelectedIds(new Set());
    } else {
      setSelectedIds(new Set(repositories.map((r) => r.id)));
    }
  };

  const handleDeploy = async () => {
    if (selectedIds.size === 0) return;
    await onDeploy(Array.from(selectedIds), selectedProvider);
  };

  const allSelected = selectedIds.size === repositories.length && repositories.length > 0;
  const someSelected = selectedIds.size > 0 && selectedIds.size < repositories.length;

  return (
    <div className="rounded-lg border border-gray-200 bg-white">
      {/* Header */}
      <div className="border-b border-gray-200 p-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-3">
            <input
              type="checkbox"
              checked={allSelected}
              ref={(el) => {
                if (el) el.indeterminate = someSelected;
              }}
              onChange={handleSelectAll}
              className="h-4 w-4 rounded border-gray-300 text-forest-600 focus:ring-forest-500"
            />
            <span className="text-sm text-gray-700">
              {selectedIds.size > 0 ? `${selectedIds.size} selected` : "Select repositories"}
            </span>
          </div>

          <div className="flex items-center gap-3">
            <select
              value={selectedProvider}
              onChange={(e) => setSelectedProvider(e.target.value)}
              className="border border-gray-300 px-3 py-2 text-sm focus:border-forest-500 focus:ring-2 focus:ring-forest-500"
            >
              <option value="digitalocean">DigitalOcean</option>
              <option value="cloudflare">Cloudflare</option>
            </select>

            <button
              onClick={handleDeploy}
              disabled={selectedIds.size === 0 || isDeploying}
              className="flex items-center gap-2 bg-forest-500 px-4 py-2 text-white hover:bg-forest-600 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {isDeploying ? (
                <>
                  <svg className="h-4 w-4 animate-spin" fill="none" viewBox="0 0 24 24">
                    <circle
                      className="opacity-25"
                      cx="12"
                      cy="12"
                      r="10"
                      stroke="currentColor"
                      strokeWidth="4"
                    />
                    <path
                      className="opacity-75"
                      fill="currentColor"
                      d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"
                    />
                  </svg>
                  Deploying...
                </>
              ) : (
                <>
                  <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                    <path
                      strokeLinecap="round"
                      strokeLinejoin="round"
                      strokeWidth={2}
                      d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15"
                    />
                  </svg>
                  Deploy Selected ({selectedIds.size})
                </>
              )}
            </button>
          </div>
        </div>
      </div>

      {/* Repository List */}
      <div className="divide-y divide-gray-200">
        {repositories.map((repo) => (
          <div
            key={repo.id}
            className={`flex cursor-pointer items-center gap-4 p-4 hover:bg-gray-50 ${
              selectedIds.has(repo.id) ? "bg-forest-50" : ""
            }`}
            onClick={() => handleToggle(repo.id)}
          >
            <input
              type="checkbox"
              checked={selectedIds.has(repo.id)}
              onChange={() => handleToggle(repo.id)}
              onClick={(e) => e.stopPropagation()}
              className="h-4 w-4 rounded border-gray-300 text-forest-600 focus:ring-forest-500"
            />

            <div className="min-w-0 flex-1">
              <h4 className="truncate font-medium text-gray-900">{repo.full_name}</h4>
              {repo.description && (
                <p className="truncate text-sm text-gray-600">{repo.description}</p>
              )}
              <p className="mt-1 text-xs text-gray-500">Branch: {repo.default_branch}</p>
            </div>

            <div className="text-gray-400">
              <svg className="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth={2}
                  d="M9 5l7 7-7 7"
                />
              </svg>
            </div>
          </div>
        ))}

        {repositories.length === 0 && (
          <div className="p-8 text-center text-gray-500">
            No repositories available for deployment
          </div>
        )}
      </div>
    </div>
  );
}
