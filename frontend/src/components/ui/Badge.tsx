import { type HTMLAttributes, forwardRef, type ReactNode } from "react";

import { cn } from "@/lib/utils";

export interface BadgeProps extends HTMLAttributes<HTMLSpanElement> {
  variant?: "default" | "success" | "warning" | "danger" | "info" | "terminal" | "section";
  children?: ReactNode;
}

const Badge = forwardRef<HTMLSpanElement, BadgeProps>(
  ({ className, variant = "default", children, ...props }, ref) => {
    const baseStyles =
      "inline-flex items-center px-2.5 py-0.5 text-xs font-medium transition-colors";

    const variants = {
      default: "bg-gray-100 text-gray-700",
      success: "bg-forest-100 text-forest-700",
      warning: "bg-amber-100 text-amber-800",
      danger: "bg-red-100 text-red-800",
      info: "bg-blue-100 text-blue-800",
      terminal:
        "bg-forest-50 border border-forest-200 text-forest-700 font-mono uppercase tracking-wider",
      section:
        "bg-transparent px-0 py-0 font-mono text-forest-500 uppercase tracking-[0.2em] text-xs font-semibold",
    };

    // Section variant renders with brackets: [ LABEL ]
    const content = variant === "section" ? `[ ${children} ]` : children;

    return (
      <span ref={ref} className={cn(baseStyles, variants[variant], className)} {...props}>
        {content}
      </span>
    );
  }
);

Badge.displayName = "Badge";

export { Badge };
