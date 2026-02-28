/**
 * LinkedPRsSidebar component for GitOps workflow (Phase 8).
 * Displays linked PRs for a deployment and link to infrastructure repo.
 */

"use client";

import { ExternalLink, Folder, GitPullRequest } from "lucide-react";

import type { LinkedPR } from "@/stores/deploymentStore";

interface LinkedPRsSidebarProps {
  prs: LinkedPR[];
  infraRepoUrl?: string | null;
}

/**
 * Badge variant based on PR state.
 */
function PRStateBadge({ state }: { state: LinkedPR["state"] }): React.ReactElement {
  const styles = {
    open: "bg-green-100 text-green-700",
    merged: "bg-purple-100 text-purple-700",
    closed: "bg-red-100 text-red-700",
  };

  return <span className={`px-1.5 py-0.5 text-xs font-medium ${styles[state]}`}>{state}</span>;
}

/**
 * Icon color based on PR state.
 */
function getPRIconColor(state: LinkedPR["state"]): string {
  switch (state) {
    case "merged":
      return "text-purple-600";
    case "open":
      return "text-green-600";
    case "closed":
      return "text-red-600";
  }
}

/**
 * LinkedPRsSidebar displays linked PRs for GitOps deployments.
 */
export function LinkedPRsSidebar({
  prs,
  infraRepoUrl,
}: LinkedPRsSidebarProps): React.ReactElement | null {
  if (prs.length === 0 && !infraRepoUrl) return null;

  return (
    <div className="border border-gray-200 bg-white p-4">
      <h4 className="mb-3 flex items-center gap-2 font-medium text-gray-900">
        <GitPullRequest className="h-4 w-4" />
        Linked PRs
      </h4>

      {prs.length > 0 ? (
        <ul className="space-y-2">
          {prs.map((pr) => (
            <li key={pr.number}>
              <a
                href={pr.url}
                target="_blank"
                rel="noopener noreferrer"
                className="flex items-center gap-2 text-sm hover:text-blue-600"
              >
                <GitPullRequest className={`h-4 w-4 ${getPRIconColor(pr.state)}`} />
                <span className="flex-1 truncate">{pr.title}</span>
                <PRStateBadge state={pr.state} />
              </a>
              <span className="ml-6 text-xs text-gray-400">{pr.repo}</span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-sm text-gray-500">No PRs created yet</p>
      )}

      {infraRepoUrl && (
        <div className="mt-3 border-t border-gray-100 pt-3">
          <a
            href={infraRepoUrl}
            target="_blank"
            rel="noopener noreferrer"
            className="flex items-center gap-1 text-xs text-gray-500 hover:text-blue-600"
          >
            <Folder className="h-3 w-3" />
            View infrastructure repo
            <ExternalLink className="h-3 w-3" />
          </a>
        </div>
      )}
    </div>
  );
}

export default LinkedPRsSidebar;
