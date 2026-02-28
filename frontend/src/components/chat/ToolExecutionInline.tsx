"use client";

import { ChevronDown, ChevronRight, Loader2, CheckCircle, AlertCircle } from "lucide-react";
import { useState } from "react";

import { cn } from "@/lib/utils";
import { ActionHistoryItem } from "@/types/tool";

interface ToolExecutionInlineProps {
  item: ActionHistoryItem;
  isActive?: boolean;
}

/**
 * Inline tool execution display component.
 * Shows tool name, status, and expandable input/output.
 * Styled to match Claude Code CLI appearance.
 */
export function ToolExecutionInline({ item, isActive = false }: ToolExecutionInlineProps) {
  // Default collapsed for clean UI - user clicks to expand
  const [isExpanded, setIsExpanded] = useState(false);

  const getStatusIcon = () => {
    switch (item.status) {
      case "running":
        return <Loader2 className="h-3.5 w-3.5 animate-spin text-blue-500" />;
      case "success":
        return <CheckCircle className="h-3.5 w-3.5 text-green-500" />;
      case "error":
        return <AlertCircle className="h-3.5 w-3.5 text-red-500" />;
      default:
        return <div className="h-3.5 w-3.5 rounded-full bg-gray-300" />;
    }
  };

  const getStatusLabel = () => {
    switch (item.status) {
      case "running":
        return "Running...";
      case "success":
        return "Completed";
      case "error":
        return "Failed";
      default:
        return "Pending";
    }
  };

  // Format tool name for display (e.g., "read_file" -> "Read File")
  const formatToolName = (name: string) => {
    return name
      .split("_")
      .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
      .join(" ");
  };

  // Format inputs for display
  const formatInputs = (inputs: Record<string, unknown>) => {
    const entries = Object.entries(inputs);
    if (entries.length === 0) return null;

    return entries
      .map(([key, value]) => {
        const strValue = typeof value === "string" ? value : JSON.stringify(value);
        const truncated = strValue.length > 100 ? strValue.slice(0, 100) + "..." : strValue;
        return `${key}: ${truncated}`;
      })
      .join("\n");
  };

  // Format output for display, handling both string and object outputs
  const formatOutput = (output: unknown): string => {
    const outputStr = typeof output === "string" ? output : JSON.stringify(output, null, 2);
    return outputStr.length > 500 ? outputStr.slice(0, 500) + "..." : outputStr;
  };

  return (
    <div
      className={cn(
        "my-2 border text-sm",
        isActive
          ? "border-blue-200 bg-blue-50 dark:border-blue-800 dark:bg-blue-900/20"
          : "border-gray-200 bg-gray-50 dark:border-gray-700 dark:bg-gray-800/50"
      )}
    >
      {/* Header - always visible */}
      <button
        onClick={() => setIsExpanded(!isExpanded)}
        className="flex w-full items-center gap-2 px-3 py-2 text-left"
      >
        {isExpanded ? (
          <ChevronDown className="h-3.5 w-3.5 text-gray-500" />
        ) : (
          <ChevronRight className="h-3.5 w-3.5 text-gray-500" />
        )}

        {getStatusIcon()}

        <span className="font-medium text-gray-700 dark:text-gray-300">
          {formatToolName(item.tool_name)}
        </span>

        <span className="ml-auto text-xs text-gray-500">{getStatusLabel()}</span>
      </button>

      {/* Expanded content */}
      {isExpanded && (
        <div className="border-t border-gray-200 px-3 py-2 dark:border-gray-700">
          {/* Inputs */}
          {item.inputs && Object.keys(item.inputs).length > 0 && (
            <div className="mb-2">
              <span className="text-xs font-medium text-gray-500">Input:</span>
              <pre className="mt-1 overflow-x-auto rounded bg-white p-2 text-xs text-gray-700 dark:bg-gray-900 dark:text-gray-300">
                {formatInputs(item.inputs)}
              </pre>
            </div>
          )}

          {/* Output (if completed) */}
          {item.status === "success" && item.output && (
            <div>
              <span className="text-xs font-medium text-gray-500">Output:</span>
              <pre className="mt-1 max-h-32 overflow-auto rounded bg-white p-2 text-xs text-gray-700 dark:bg-gray-900 dark:text-gray-300">
                {formatOutput(item.output)}
              </pre>
            </div>
          )}

          {/* Error message */}
          {item.status === "error" && item.error_message && (
            <div className="rounded bg-red-50 p-2 text-xs text-red-600 dark:bg-red-900/20 dark:text-red-400">
              {item.error_message}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
