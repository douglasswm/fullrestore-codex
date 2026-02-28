"use client";

import { forwardRef, type ButtonHTMLAttributes, type ReactNode } from "react";

import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { cn } from "@/lib/utils";

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: "primary" | "secondary" | "ghost" | "danger" | "terminal" | "outline" | "cta";
  size?: "sm" | "md" | "lg";
  isLoading?: boolean;
  showArrow?: boolean;
  children: ReactNode;
}

const Button = forwardRef<HTMLButtonElement, ButtonProps>(
  (
    {
      className,
      variant = "primary",
      size = "md",
      isLoading,
      showArrow,
      disabled,
      children,
      ...props
    },
    ref
  ) => {
    const baseStyles =
      "group inline-flex items-center justify-center font-medium transition-all duration-200 focus:outline-none focus:ring-2 focus:ring-offset-2 disabled:opacity-50 disabled:cursor-not-allowed";

    const variants = {
      primary: "bg-forest-500 text-white hover:bg-forest-600 focus:ring-forest-500",
      secondary:
        "bg-white text-gray-700 border border-gray-300 hover:bg-gray-50 hover:border-gray-400 focus:ring-forest-500",
      ghost: "text-gray-600 hover:text-gray-900 hover:bg-gray-100 focus:ring-forest-500",
      danger: "bg-red-500 text-white hover:bg-red-600 focus:ring-red-500",
      terminal:
        "bg-transparent border border-forest-500 text-forest-500 hover:bg-forest-500 hover:text-white font-mono focus:ring-forest-500",
      outline:
        "bg-transparent border border-forest-500 text-forest-500 hover:bg-forest-50 focus:ring-forest-500",
      cta: "bg-forest-500 text-white font-mono text-xs uppercase tracking-[0.1em] hover:bg-forest-600 focus:ring-forest-500",
    };

    const sizes = {
      sm: "px-3 py-1.5 text-sm gap-1.5",
      md: "px-4 py-2 text-sm gap-2",
      lg: "px-6 py-3 text-base gap-2",
    };

    return (
      <button
        ref={ref}
        className={cn(baseStyles, variants[variant], sizes[size], className)}
        disabled={disabled || isLoading}
        {...props}
      >
        {isLoading && <LoadingSpinner size="sm" />}
        {children}
        {showArrow && (
          <span className="ml-1 transition-transform group-hover:translate-x-0.5">→</span>
        )}
      </button>
    );
  }
);

Button.displayName = "Button";

export { Button };
