import { ChevronRight } from "lucide-react";
import { type HTMLAttributes, forwardRef } from "react";

import { cn } from "@/lib/utils";

export interface CardProps extends HTMLAttributes<HTMLDivElement> {
  variant?: "default" | "terminal" | "feature";
  clickable?: boolean;
}

const Card = forwardRef<HTMLDivElement, CardProps>(
  ({ className, variant = "default", clickable = false, children, ...props }, ref) => {
    const variants = {
      default: "border border-gray-200 bg-white p-6 transition-colors hover:border-gray-300",
      terminal: "terminal-window",
      feature:
        "group relative border border-gray-100 bg-white p-6 transition-all hover:border-forest-200 hover:shadow-sm",
    };

    const clickableStyles = clickable
      ? "cursor-pointer hover:border-forest-300 hover:shadow-sm"
      : "";

    return (
      <div ref={ref} className={cn(variants[variant], clickableStyles, className)} {...props}>
        {children}
        {(variant === "feature" || clickable) && (
          <span
            className="absolute right-4 top-4 text-gray-300 transition-all group-hover:translate-x-0.5 group-hover:text-forest-500"
            aria-hidden="true"
          >
            {clickable ? <ChevronRight className="h-5 w-5" /> : "→"}
          </span>
        )}
      </div>
    );
  }
);

Card.displayName = "Card";

export { Card };
