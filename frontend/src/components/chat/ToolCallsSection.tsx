"use client";

import { ChevronDown, ChevronRight, Wrench, Brain } from "lucide-react";
import { useState, useMemo } from "react";

import { ActionHistoryItem } from "@/types/tool";

import { ToolExecutionInline } from "./ToolExecutionInline";

interface ToolCallsSectionProps {
  toolExecutions: ActionHistoryItem[];
  defaultExpanded?: boolean;
}

/**
 * Collapsible section showing tool calls in Pulumi Neo style.
 * Displays summary "X tool calls, Y thoughts" with expand/collapse toggle.
 */
export function ToolCallsSection({
  toolExecutions,
  defaultExpanded = false,
}: ToolCallsSectionProps) {
  const [isExpanded, setIsExpanded] = useState(defaultExpanded);

  // Count tool calls vs thoughts (reasoning/analysis)
  const { toolCount, thoughtCount } = useMemo(() => {
    const thoughtTools = new Set([
      "analyze",
      "think",
      "reason",
      "plan",
      "reasoning",
      "analysis",
      "thinking",
    ]);
    let tools = 0;
    let thoughts = 0;

    toolExecutions.forEach((item) => {
      const name = item.tool_name.toLowerCase();
      if (thoughtTools.has(name) || name.includes("think") || name.includes("reason")) {
        thoughts++;
      } else {
        tools++;
      }
    });

    return { toolCount: tools, thoughtCount: thoughts };
  }, [toolExecutions]);

  if (toolExecutions.length === 0) {
    return null;
  }

  // Build summary text
  const summaryParts: string[] = [];
  if (toolCount > 0) {
    summaryParts.push(`${toolCount} tool call${toolCount !== 1 ? "s" : ""}`);
  }
  if (thoughtCount > 0) {
    summaryParts.push(`${thoughtCount} thought${thoughtCount !== 1 ? "s" : ""}`);
  }
  const summary = summaryParts.join(", ");

  return (
    <div className="mb-3 border border-gray-200 bg-gray-50 dark:border-gray-700 dark:bg-gray-800/50">
      {/* Collapsible header */}
      <button
        onClick={() => setIsExpanded(!isExpanded)}
        className="flex w-full items-center gap-2 px-3 py-2 text-left hover:bg-gray-100 dark:hover:bg-gray-700/50"
      >
        {isExpanded ? (
          <ChevronDown className="h-4 w-4 text-gray-500" />
        ) : (
          <ChevronRight className="h-4 w-4 text-gray-500" />
        )}

        <div className="flex items-center gap-2">
          {toolCount > 0 && (
            <div className="flex items-center gap-1">
              <Wrench className="h-3.5 w-3.5 text-blue-500" />
              <span className="text-xs text-gray-500">{toolCount}</span>
            </div>
          )}
          {thoughtCount > 0 && (
            <div className="flex items-center gap-1">
              <Brain className="h-3.5 w-3.5 text-purple-500" />
              <span className="text-xs text-gray-500">{thoughtCount}</span>
            </div>
          )}
        </div>

        <span className="text-sm text-gray-600 dark:text-gray-400">{summary}</span>
      </button>

      {/* Expanded content */}
      {isExpanded && (
        <div className="border-t border-gray-200 px-2 py-2 dark:border-gray-700">
          {toolExecutions.map((tool) => (
            <ToolExecutionInline key={tool.id} item={tool} />
          ))}
        </div>
      )}
    </div>
  );
}
