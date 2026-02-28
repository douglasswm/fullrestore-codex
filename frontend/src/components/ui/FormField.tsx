"use client";

import { useId, type ReactNode, cloneElement, isValidElement, type ReactElement } from "react";

import { Label } from "@/components/ui/Label";
import { cn } from "@/lib/utils";

interface FormFieldProps {
  label: string;
  error?: string;
  description?: string;
  required?: boolean;
  optional?: boolean;
  className?: string;
  children: ReactNode;
}

export function FormField({
  label,
  error,
  description,
  required,
  optional,
  className,
  children,
}: FormFieldProps) {
  const generatedId = useId();
  const inputId = `field-${generatedId}`;
  const errorId = error ? `${inputId}-error` : undefined;
  const descriptionId = description ? `${inputId}-desc` : undefined;
  const describedBy = [errorId, descriptionId].filter(Boolean).join(" ") || undefined;

  // Clone child element to inject accessibility props
  const enhancedChild = isValidElement(children)
    ? cloneElement(children as ReactElement<Record<string, unknown>>, {
        id: inputId,
        "aria-invalid": error ? true : undefined,
        "aria-describedby": describedBy,
      })
    : children;

  return (
    <div className={cn("space-y-1.5", className)}>
      <Label htmlFor={inputId}>
        {label}
        {required && <span className="ml-1 text-red-500">*</span>}
        {optional && <span className="ml-1 text-xs font-normal text-gray-400">(optional)</span>}
      </Label>

      {enhancedChild}

      {description && !error && (
        <p id={descriptionId} className="text-xs text-gray-500">
          {description}
        </p>
      )}

      {error && (
        <p id={errorId} className="text-xs text-red-500">
          {error}
        </p>
      )}
    </div>
  );
}
