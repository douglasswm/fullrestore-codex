import { TrendingDown, TrendingUp } from "lucide-react";
import { type ReactNode } from "react";

import { cn } from "@/lib/utils";

export interface StatCardProps {
  value: string | number;
  label: string;
  icon?: ReactNode;
  trend?: { value: string; positive: boolean };
  /** @deprecated Use trend instead */
  change?: { value: number; positive: boolean };
  valueClassName?: string;
  className?: string;
}

export function StatCard({
  value,
  label,
  icon,
  trend,
  change,
  valueClassName,
  className,
}: StatCardProps) {
  // Normalize change to trend format for backwards compatibility
  const displayTrend =
    trend ||
    (change ? { value: `${Math.abs(change.value)}%`, positive: change.positive } : undefined);

  return (
    <div
      className={cn(
        "border border-gray-200 bg-white p-5 transition-colors hover:border-gray-300",
        className
      )}
    >
      <div className="flex items-start justify-between">
        <div>
          {/* Uppercase monospace label - Greptile style */}
          <div className="font-mono text-[10px] font-medium uppercase tracking-wider text-gray-500">
            {label}
          </div>
          {/* Large value */}
          <div className="mt-1 flex items-baseline gap-2">
            <div className={cn("font-mono text-3xl font-bold text-gray-900", valueClassName)}>
              {value}
            </div>
            {displayTrend && (
              <span
                className={cn(
                  "flex items-center gap-0.5 text-xs font-medium",
                  displayTrend.positive ? "text-green-600" : "text-red-600"
                )}
              >
                {displayTrend.positive ? (
                  <TrendingUp className="h-3 w-3" />
                ) : (
                  <TrendingDown className="h-3 w-3" />
                )}
                {displayTrend.value}
              </span>
            )}
          </div>
        </div>
        {icon && (
          <div className="flex h-12 w-12 items-center justify-center bg-gray-100">{icon}</div>
        )}
      </div>
    </div>
  );
}
