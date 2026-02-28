/**
 * Group card component.
 * T112 [US2] - Displays group summary in list.
 */

import Link from "next/link";

import { formatRelativeTime } from "@/lib/utils";
import { Group } from "@/services/groups";

interface GroupCardProps {
  group: Group;
  onDelete?: () => void;
}

export function GroupCard({ group, onDelete }: GroupCardProps) {
  return (
    <div className="rounded-lg border border-gray-200 bg-white p-6 transition-shadow hover:shadow-md">
      <div className="flex items-start justify-between">
        <div className="min-w-0 flex-1">
          <Link href={`/groups/${group.id}`} className="block">
            <h3 className="truncate font-semibold text-gray-900 hover:text-forest-600">
              {group.name}
            </h3>
          </Link>

          {group.description && (
            <p className="mt-1 line-clamp-2 text-sm text-gray-600">{group.description}</p>
          )}

          <div className="mt-3 flex items-center gap-4 text-sm text-gray-500">
            <span className="flex items-center gap-1">
              <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth={2}
                  d="M3 7v10a2 2 0 002 2h14a2 2 0 002-2V9a2 2 0 00-2-2h-6l-2-2H5a2 2 0 00-2 2z"
                />
              </svg>
              {group.member_count} {group.member_count === 1 ? "repo" : "repos"}
            </span>
            <span>•</span>
            <span>{formatRelativeTime(group.created_at)}</span>
          </div>
        </div>

        <div className="ml-4 flex items-center gap-2">
          <Link
            href={`/groups/${group.id}/deploy`}
            className="text-sm font-medium text-forest-600 hover:text-forest-700"
          >
            Deploy
          </Link>
          {onDelete && (
            <button
              onClick={(e) => {
                e.preventDefault();
                onDelete();
              }}
              className="text-gray-400 hover:text-red-600"
              title="Delete group"
            >
              <svg className="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth={2}
                  d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16"
                />
              </svg>
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
