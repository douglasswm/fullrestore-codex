import Link from "next/link";
import { type ReactNode } from "react";

import { Button } from "@/components/ui/Button";
import { cn } from "@/lib/utils";

export interface EmptyStateProps {
  icon: ReactNode;
  title: string;
  description: string;
  action?: { label: string; onClick?: () => void; href?: string };
  className?: string;
}

export function EmptyState({ icon, title, description, action, className }: EmptyStateProps) {
  return (
    <div
      className={cn(
        "flex flex-col items-center justify-center border border-dashed border-gray-300 bg-white px-6 py-16 text-center",
        className
      )}
    >
      <div className="mb-4 text-gray-400">{icon}</div>
      <h3 className="font-display text-lg font-semibold text-gray-900">{title}</h3>
      <p className="mt-2 max-w-sm text-sm text-gray-500">{description}</p>
      {action && action.href && (
        <Link href={action.href}>
          <Button variant="primary" className="mt-6">
            {action.label}
          </Button>
        </Link>
      )}
      {action && !action.href && (
        <Button variant="primary" className="mt-6" onClick={action.onClick}>
          {action.label}
        </Button>
      )}
    </div>
  );
}
