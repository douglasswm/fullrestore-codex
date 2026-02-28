/**
 * DiffViewer component for displaying file diffs.
 * Shows added/removed lines with line numbers and syntax highlighting hints.
 */

"use client";

import { useMemo } from "react";

import { cn } from "@/lib/utils";

interface DiffLine {
  type: "add" | "remove" | "context";
  content: string;
  oldLineNumber?: number;
  newLineNumber?: number;
}

interface DiffViewerProps {
  /** File patch content (unified diff format) */
  patch?: string;
  /** Alternative: old content for comparison */
  oldContent?: string;
  /** Alternative: new content for comparison */
  newContent?: string;
  /** Filename to display */
  filename: string;
  /** File status */
  status?: "added" | "modified" | "removed";
  /** Number of additions */
  additions?: number;
  /** Number of deletions */
  deletions?: number;
}

export function DiffViewer({
  patch,
  oldContent,
  newContent,
  filename,
  status = "modified",
  additions = 0,
  deletions = 0,
}: DiffViewerProps): JSX.Element {
  const diffLines = useMemo(() => {
    if (patch) {
      return parsePatch(patch);
    }
    if (oldContent !== undefined && newContent !== undefined) {
      return computeSimpleDiff(oldContent, newContent);
    }
    return [];
  }, [patch, oldContent, newContent]);

  const stats = useMemo(() => {
    if (additions > 0 || deletions > 0) {
      return { added: additions, removed: deletions };
    }
    return {
      added: diffLines.filter((l) => l.type === "add").length,
      removed: diffLines.filter((l) => l.type === "remove").length,
    };
  }, [diffLines, additions, deletions]);

  const statusColors = {
    added: "text-forest-600 bg-forest-50",
    modified: "text-amber-600 bg-amber-50",
    removed: "text-red-600 bg-red-50",
  };

  return (
    <div className="border border-gray-200 bg-white">
      {/* Header */}
      <div className="flex items-center justify-between border-b border-gray-200 bg-gray-50 px-4 py-2">
        <div className="flex items-center gap-2">
          <FileIcon className="h-4 w-4 text-gray-500" />
          <span className="font-mono text-sm text-gray-900">{filename}</span>
          <span className={cn("px-1.5 py-0.5 text-xs font-medium", statusColors[status])}>
            {status}
          </span>
        </div>
        <div className="flex items-center gap-3 text-sm">
          {stats.added > 0 && <span className="font-mono text-forest-600">+{stats.added}</span>}
          {stats.removed > 0 && <span className="font-mono text-red-600">-{stats.removed}</span>}
        </div>
      </div>

      {/* Diff content */}
      {diffLines.length > 0 ? (
        <div className="overflow-x-auto">
          <table className="w-full font-mono text-sm">
            <tbody>
              {diffLines.map((line, i) => (
                <tr
                  key={i}
                  className={cn(
                    "border-b border-gray-100 last:border-0",
                    line.type === "add" && "bg-forest-50",
                    line.type === "remove" && "bg-red-50"
                  )}
                >
                  {/* Old line number */}
                  <td className="w-12 select-none border-r border-gray-200 px-2 py-0.5 text-right text-gray-400">
                    {line.oldLineNumber || ""}
                  </td>
                  {/* New line number */}
                  <td className="w-12 select-none border-r border-gray-200 px-2 py-0.5 text-right text-gray-400">
                    {line.newLineNumber || ""}
                  </td>

                  {/* Prefix */}
                  <td className="w-6 select-none px-1 py-0.5 text-center">
                    {line.type === "add" && <span className="text-forest-600">+</span>}
                    {line.type === "remove" && <span className="text-red-600">-</span>}
                    {line.type === "context" && <span className="text-gray-400"> </span>}
                  </td>

                  {/* Content */}
                  <td
                    className={cn(
                      "whitespace-pre px-2 py-0.5",
                      line.type === "add" && "text-forest-800",
                      line.type === "remove" && "text-red-800",
                      line.type === "context" && "text-gray-700"
                    )}
                  >
                    {line.content}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="px-4 py-8 text-center text-gray-500">
          {status === "added"
            ? "New file"
            : status === "removed"
              ? "File deleted"
              : "No changes to display"}
        </div>
      )}
    </div>
  );
}

/**
 * Parse a unified diff patch into diff lines.
 */
function parsePatch(patch: string): DiffLine[] {
  const lines = patch.split("\n");
  const result: DiffLine[] = [];

  let oldLineNum = 0;
  let newLineNum = 0;

  for (const line of lines) {
    // Skip diff headers
    if (line.startsWith("@@")) {
      // Parse hunk header: @@ -old,count +new,count @@
      const match = line.match(/@@ -(\d+),?\d* \+(\d+),?\d* @@/);
      if (match) {
        oldLineNum = parseInt(match[1], 10);
        newLineNum = parseInt(match[2], 10);
      }
      continue;
    }

    if (line.startsWith("+")) {
      result.push({
        type: "add",
        content: line.slice(1),
        newLineNumber: newLineNum++,
      });
    } else if (line.startsWith("-")) {
      result.push({
        type: "remove",
        content: line.slice(1),
        oldLineNumber: oldLineNum++,
      });
    } else if (line.startsWith(" ") || line === "") {
      result.push({
        type: "context",
        content: line.slice(1) || "",
        oldLineNumber: oldLineNum++,
        newLineNumber: newLineNum++,
      });
    }
  }

  return result;
}

/**
 * Compute a simple diff between two strings.
 * This is a basic line-by-line comparison, not a proper diff algorithm.
 */
function computeSimpleDiff(oldContent: string, newContent: string): DiffLine[] {
  const oldLines = oldContent.split("\n");
  const newLines = newContent.split("\n");
  const result: DiffLine[] = [];

  // Simple approach: show all old as removed, all new as added
  // For proper diff, we'd use a Myers diff algorithm

  let oldIdx = 0;
  let newIdx = 0;

  // Find common prefix
  while (
    oldIdx < oldLines.length &&
    newIdx < newLines.length &&
    oldLines[oldIdx] === newLines[newIdx]
  ) {
    result.push({
      type: "context",
      content: oldLines[oldIdx],
      oldLineNumber: oldIdx + 1,
      newLineNumber: newIdx + 1,
    });
    oldIdx++;
    newIdx++;
  }

  // Show remaining old as removed
  while (oldIdx < oldLines.length) {
    result.push({
      type: "remove",
      content: oldLines[oldIdx],
      oldLineNumber: oldIdx + 1,
    });
    oldIdx++;
  }

  // Show remaining new as added
  while (newIdx < newLines.length) {
    result.push({
      type: "add",
      content: newLines[newIdx],
      newLineNumber: newIdx + 1,
    });
    newIdx++;
  }

  return result;
}

function FileIcon({ className }: { className?: string }): JSX.Element {
  return (
    <svg
      className={className}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={2}
    >
      <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
      <polyline points="14 2 14 8 20 8" />
    </svg>
  );
}

export default DiffViewer;
