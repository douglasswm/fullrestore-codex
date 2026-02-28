/**
 * SectionLabel component - uppercase monospace label for card sections.
 * Greptile-style section headers.
 */

import { type ReactNode } from "react";

import { cn } from "@/lib/utils";

interface SectionLabelProps {
  children: ReactNode;
  className?: string;
}

export function SectionLabel({ children, className }: SectionLabelProps) {
  return (
    <h3
      className={cn(
        "font-mono text-[10px] font-medium uppercase tracking-wider text-gray-500",
        className
      )}
    >
      {children}
    </h3>
  );
}
