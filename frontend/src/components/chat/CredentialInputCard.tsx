"use client";

import { Settings } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { ProviderIcon } from "@/components/provider/ProviderIcon";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { Label } from "@/components/ui/Label";

interface CredentialInputProps {
  provider: string;
  requiredFields: string[];
  message: string;
  onSubmit: (credentials: Record<string, string>) => void;
  isSubmitting?: boolean;
}

function formatFieldName(field: string): string {
  return field.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

function getFieldPlaceholder(field: string): string {
  if (field.toLowerCase().includes("token")) {
    return "Enter your API token";
  }
  if (field.toLowerCase().includes("key")) {
    return "Enter your access key";
  }
  if (field.toLowerCase().includes("secret")) {
    return "Enter your secret";
  }
  return `Enter ${formatFieldName(field)}`;
}

export function CredentialInputCard({
  provider,
  requiredFields,
  message,
  onSubmit,
  isSubmitting = false,
}: CredentialInputProps) {
  const [credentials, setCredentials] = useState<Record<string, string>>({});

  const handleSubmit = () => {
    onSubmit(credentials);
  };

  const allFieldsFilled = requiredFields.every(
    (field) => credentials[field] && credentials[field].trim() !== ""
  );

  return (
    <Card className="border-yellow-200 bg-yellow-50 !p-4 dark:border-yellow-800 dark:bg-yellow-950">
      <div className="flex items-center gap-2">
        <ProviderIcon provider={provider} className="h-5 w-5 text-yellow-600" />
        <span className="font-semibold text-gray-900 dark:text-gray-100">Credentials Required</span>
      </div>

      <p className="mt-2 text-sm text-gray-600 dark:text-gray-400">{message}</p>

      <div className="mt-4 space-y-3">
        {requiredFields.map((field) => (
          <div key={field}>
            <Label htmlFor={field} className="text-sm font-medium">
              {formatFieldName(field)}
            </Label>
            <Input
              id={field}
              type="password"
              value={credentials[field] || ""}
              onChange={(e) => setCredentials({ ...credentials, [field]: e.target.value })}
              placeholder={getFieldPlaceholder(field)}
              className="mt-1"
              autoComplete="off"
            />
          </div>
        ))}
      </div>

      <div className="mt-4 flex gap-2">
        <Button
          onClick={handleSubmit}
          disabled={!allFieldsFilled || isSubmitting}
          className="bg-yellow-600 hover:bg-yellow-700"
        >
          {isSubmitting ? "Saving..." : "Save & Continue"}
        </Button>
        <Link
          href="/settings/providers"
          className="inline-flex items-center gap-1 rounded border border-gray-300 bg-transparent px-4 py-2 text-sm font-medium text-gray-700 transition-colors hover:bg-gray-50 dark:border-gray-600 dark:text-gray-300 dark:hover:bg-gray-800"
        >
          <Settings className="h-4 w-4" />
          Open Settings
        </Link>
      </div>

      <p className="mt-2 text-xs text-gray-500 dark:text-gray-500">
        Credentials are encrypted and stored securely.
      </p>
    </Card>
  );
}
