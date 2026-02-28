"use client";

import { AlertTriangle, CheckCircle, GitBranch, Loader2 } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";

export interface DecisionOption {
  id: string;
  label: string;
  description: string;
  variant: "primary" | "secondary" | "danger";
}

export interface DecisionContext {
  provider?: string;
  region?: string;
  project_type?: string;
  estimated_cost?: { monthly: number; hourly?: number };
  resource_count?: number;
  resources?: string[];
  assumptions?: string[];
  warnings?: string[];
  reasoning?: string;
}

export interface PendingDecision {
  decision_id: string;
  decision_type: string;
  title: string;
  description: string;
  options: DecisionOption[];
  context: DecisionContext;
}

interface DecisionGateCardProps {
  decision: PendingDecision;
  onDecide: (decisionId: string, optionId: string, decisionType: string) => Promise<void>;
  isSubmitting?: boolean;
}

/** Extract monthly cost from estimated_cost (may be a plain number or {monthly: number}). */
function getMonthly(cost: unknown): number | null {
  if (typeof cost === "number") return cost;
  if (cost != null && typeof cost === "object" && "monthly" in cost) {
    const { monthly } = cost as { monthly: unknown };
    return typeof monthly === "number" ? monthly : null;
  }
  return null;
}

export function DecisionGateCard({
  decision,
  onDecide,
  isSubmitting = false,
}: DecisionGateCardProps) {
  const [selectedOption, setSelectedOption] = useState<string | null>(null);
  const ctx = decision.context;
  const monthlyCost = getMonthly(ctx?.estimated_cost);

  const handleDecide = async (optionId: string) => {
    setSelectedOption(optionId);
    await onDecide(decision.decision_id, optionId, decision.decision_type);
  };

  return (
    <Card className="border-amber-200 bg-amber-50 !p-4 dark:border-amber-800 dark:bg-amber-950">
      <div className="flex items-center gap-2">
        <GitBranch className="h-5 w-5 text-amber-600" />
        <span className="font-semibold text-gray-900 dark:text-gray-100">{decision.title}</span>
      </div>

      {decision.description && (
        <p className="mt-1 text-sm text-gray-600 dark:text-gray-400">{decision.description}</p>
      )}

      {ctx && (
        <div className="mt-4 space-y-3">
          {(ctx.provider || ctx.resource_count != null || monthlyCost != null) && (
            <div className="grid grid-cols-3 gap-4 text-sm">
              {ctx.provider && (
                <div>
                  <span className="text-gray-500 dark:text-gray-400">Provider</span>
                  <p className="font-medium capitalize text-gray-900 dark:text-gray-100">
                    {ctx.provider}
                  </p>
                </div>
              )}
              {ctx.resource_count != null && (
                <div>
                  <span className="text-gray-500 dark:text-gray-400">Resources</span>
                  <p className="font-medium text-gray-900 dark:text-gray-100">
                    {ctx.resource_count}
                  </p>
                </div>
              )}
              {monthlyCost != null && (
                <div>
                  <span className="text-gray-500 dark:text-gray-400">Est. Cost</span>
                  <p className="font-medium text-gray-900 dark:text-gray-100">
                    ${monthlyCost.toFixed(2)}/mo
                  </p>
                </div>
              )}
            </div>
          )}

          {ctx.assumptions && ctx.assumptions.length > 0 && (
            <div>
              <h4 className="flex items-center gap-1 text-sm font-medium text-gray-700 dark:text-gray-300">
                <CheckCircle className="h-4 w-4 text-green-600" />
                Assumptions
              </h4>
              <ul className="mt-1 list-inside list-disc text-sm text-gray-600 dark:text-gray-400">
                {ctx.assumptions.map((a, i) => (
                  <li key={i}>{a}</li>
                ))}
              </ul>
            </div>
          )}

          {ctx.warnings && ctx.warnings.length > 0 && (
            <div>
              <h4 className="flex items-center gap-1 text-sm font-medium text-amber-700 dark:text-amber-300">
                <AlertTriangle className="h-4 w-4 text-amber-600" />
                Risks & Requirements
              </h4>
              <ul className="mt-1 list-inside list-disc text-sm text-amber-600 dark:text-amber-400">
                {ctx.warnings.map((w, i) => (
                  <li key={i}>{w}</li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}

      <div className="mt-4 flex gap-2">
        {decision.options.map((option) => {
          const isSelected = selectedOption === option.id;
          const isPrimary = option.variant === "primary";

          return (
            <Button
              key={option.id}
              onClick={() => handleDecide(option.id)}
              disabled={isSubmitting}
              variant={isPrimary ? "primary" : "outline"}
              className={isPrimary ? "bg-forest-500 hover:bg-forest-600" : ""}
              title={option.description}
            >
              {isSubmitting && isSelected ? (
                <>
                  <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                  Processing...
                </>
              ) : (
                option.label
              )}
            </Button>
          );
        })}
      </div>
    </Card>
  );
}
