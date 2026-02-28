import { type ReactNode } from "react";

import { cn } from "@/lib/utils";

export interface AlertProps {
  variant: "info" | "success" | "warning" | "error";
  title?: string;
  children: ReactNode;
  className?: string;
}

const variants = {
  info: {
    container: "border-blue-200 bg-blue-50",
    icon: "text-blue-500",
    title: "text-blue-900",
    content: "text-blue-800",
  },
  success: {
    container: "border-forest-200 bg-forest-50",
    icon: "text-forest-500",
    title: "text-forest-900",
    content: "text-forest-800",
  },
  warning: {
    container: "border-amber-200 bg-amber-50",
    icon: "text-amber-500",
    title: "text-amber-900",
    content: "text-amber-800",
  },
  error: {
    container: "border-red-200 bg-red-50",
    icon: "text-red-500",
    title: "text-red-900",
    content: "text-red-800",
  },
};

const icons = {
  info: (
    <svg className="h-5 w-5" fill="currentColor" viewBox="0 0 20 20">
      <path
        fillRule="evenodd"
        d="M18 10a8 8 0 11-16 0 8 8 0 0116 0zm-7-4a1 1 0 11-2 0 1 1 0 012 0zM9 9a1 1 0 000 2v3a1 1 0 001 1h1a1 1 0 100-2v-3a1 1 0 00-1-1H9z"
        clipRule="evenodd"
      />
    </svg>
  ),
  success: (
    <svg className="h-5 w-5" fill="currentColor" viewBox="0 0 20 20">
      <path
        fillRule="evenodd"
        d="M10 18a8 8 0 100-16 8 8 0 000 16zm3.707-9.293a1 1 0 00-1.414-1.414L9 10.586 7.707 9.293a1 1 0 00-1.414 1.414l2 2a1 1 0 001.414 0l4-4z"
        clipRule="evenodd"
      />
    </svg>
  ),
  warning: (
    <svg className="h-5 w-5" fill="currentColor" viewBox="0 0 20 20">
      <path
        fillRule="evenodd"
        d="M8.257 3.099c.765-1.36 2.722-1.36 3.486 0l5.58 9.92c.75 1.334-.213 2.98-1.742 2.98H4.42c-1.53 0-2.493-1.646-1.743-2.98l5.58-9.92zM11 13a1 1 0 11-2 0 1 1 0 012 0zm-1-8a1 1 0 00-1 1v3a1 1 0 002 0V6a1 1 0 00-1-1z"
        clipRule="evenodd"
      />
    </svg>
  ),
  error: (
    <svg className="h-5 w-5" fill="currentColor" viewBox="0 0 20 20">
      <path
        fillRule="evenodd"
        d="M10 18a8 8 0 100-16 8 8 0 000 16zM8.707 7.293a1 1 0 00-1.414 1.414L8.586 10l-1.293 1.293a1 1 0 101.414 1.414L10 11.414l1.293 1.293a1 1 0 001.414-1.414L11.414 10l1.293-1.293a1 1 0 00-1.414-1.414L10 8.586 8.707 7.293z"
        clipRule="evenodd"
      />
    </svg>
  ),
};

export function Alert({ variant, title, children, className }: AlertProps) {
  const styles = variants[variant];

  return (
    <div className={cn("flex gap-3 border p-4", styles.container, className)}>
      <div className={cn("flex-shrink-0", styles.icon)}>{icons[variant]}</div>
      <div>
        {title && <h4 className={cn("font-medium", styles.title)}>{title}</h4>}
        <div className={cn("text-sm", title && "mt-1", styles.content)}>{children}</div>
      </div>
    </div>
  );
}
