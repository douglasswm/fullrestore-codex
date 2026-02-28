"use client";

import { CheckCircle2, Circle, AlertTriangle, Loader2, ListChecks } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/Button";
import { cn } from "@/lib/utils";

export interface TaskStep {
  id: string;
  action: string;
  description?: string;
  tool_name?: string;
  status: "pending" | "running" | "completed" | "failed";
}

export interface TaskPlan {
  request_summary: string;
  steps: TaskStep[];
  estimated_duration_minutes?: number;
  risks: string[];
  requires_user_approval: boolean;
}

interface TaskPlanCardProps {
  plan: TaskPlan;
  onApprove?: () => Promise<void>;
  onReject?: () => void;
  isApproving?: boolean;
}

function StepStatusIcon({ status }: { status: TaskStep["status"] }) {
  switch (status) {
    case "completed":
      return <CheckCircle2 className="h-4 w-4 text-green-500" />;
    case "running":
      return <Loader2 className="h-4 w-4 animate-spin text-blue-500" />;
    case "failed":
      return <AlertTriangle className="h-4 w-4 text-red-500" />;
    default:
      return <Circle className="h-4 w-4 text-gray-400" />;
  }
}

export function TaskPlanCard({
  plan,
  onApprove,
  onReject,
  isApproving = false,
}: TaskPlanCardProps) {
  const [isExpanded, setIsExpanded] = useState(true);
  const completedCount = plan.steps.filter((s) => s.status === "completed").length;
  const totalCount = plan.steps.length;

  return (
    <div className="my-3 overflow-hidden border border-gray-200 bg-white dark:border-gray-700 dark:bg-gray-800">
      {/* Header */}
      <button
        onClick={() => setIsExpanded(!isExpanded)}
        className="flex w-full items-center justify-between p-3 text-left hover:bg-gray-50 dark:hover:bg-gray-700/50"
      >
        <div className="flex items-center gap-2">
          <ListChecks className="h-5 w-5 text-blue-500" />
          <span className="font-semibold text-gray-900 dark:text-gray-100">Task Plan</span>
          <span className="text-sm text-gray-500">
            ({completedCount}/{totalCount} steps)
          </span>
        </div>
        <svg
          className={cn("h-4 w-4 text-gray-500 transition-transform", isExpanded && "rotate-180")}
          fill="none"
          viewBox="0 0 24 24"
          stroke="currentColor"
        >
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" />
        </svg>
      </button>

      {/* Expanded content */}
      {isExpanded && (
        <div className="border-t border-gray-200 dark:border-gray-700">
          {/* Summary */}
          <div className="bg-gray-50 p-3 dark:bg-gray-800/50">
            <p className="text-sm text-gray-600 dark:text-gray-400">{plan.request_summary}</p>
          </div>

          {/* Steps */}
          <div className="p-3">
            <ol className="space-y-2">
              {plan.steps.map((step, index) => (
                <li
                  key={step.id}
                  className={cn(
                    "flex items-start gap-3 rounded-md p-2",
                    step.status === "running" && "bg-blue-50 dark:bg-blue-900/20",
                    step.status === "failed" && "bg-red-50 dark:bg-red-900/20"
                  )}
                >
                  <div className="flex h-6 w-6 flex-shrink-0 items-center justify-center">
                    <StepStatusIcon status={step.status} />
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2">
                      <span className="text-sm font-medium text-gray-500">{index + 1}.</span>
                      <span
                        className={cn(
                          "text-sm",
                          step.status === "completed"
                            ? "text-gray-500 line-through"
                            : "text-gray-900 dark:text-gray-100"
                        )}
                      >
                        {step.action}
                      </span>
                    </div>
                    {step.description && (
                      <p className="mt-1 text-xs text-gray-500">{step.description}</p>
                    )}
                    {step.tool_name && (
                      <span className="mt-1 inline-block rounded bg-gray-100 px-1.5 py-0.5 font-mono text-xs text-gray-600 dark:bg-gray-700 dark:text-gray-400">
                        {step.tool_name}
                      </span>
                    )}
                  </div>
                </li>
              ))}
            </ol>
          </div>

          {/* Risks */}
          {plan.risks.length > 0 && (
            <div className="border-t border-gray-200 p-3 dark:border-gray-700">
              <div className="flex items-center gap-2 text-amber-600">
                <AlertTriangle className="h-4 w-4" />
                <span className="text-sm font-medium">Risks & Notes</span>
              </div>
              <ul className="mt-2 space-y-1">
                {plan.risks.map((risk, index) => (
                  <li key={index} className="text-sm text-gray-600 dark:text-gray-400">
                    • {risk}
                  </li>
                ))}
              </ul>
            </div>
          )}

          {/* Approval buttons */}
          {plan.requires_user_approval && onApprove && (
            <div className="flex items-center gap-3 border-t border-gray-200 bg-gray-50 p-3 dark:border-gray-700 dark:bg-gray-800/50">
              <Button
                onClick={onApprove}
                disabled={isApproving}
                className="bg-forest-500 text-white hover:bg-forest-600"
              >
                {isApproving ? (
                  <>
                    <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                    Executing...
                  </>
                ) : (
                  "Approve & Execute"
                )}
              </Button>
              {onReject && (
                <Button variant="outline" onClick={onReject} disabled={isApproving}>
                  Modify Plan
                </Button>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
