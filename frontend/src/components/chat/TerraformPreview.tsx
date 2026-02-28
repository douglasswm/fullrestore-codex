"use client";

import { Eye, Plus } from "lucide-react";

import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";

interface TerraformPreviewProps {
  resources: string[];
  changesSummary: string;
  estimatedCost?: number | null;
  onCreatePR: () => void;
  onModify: () => void;
  isCreating?: boolean;
}

export function TerraformPreview({
  resources,
  changesSummary,
  estimatedCost,
  onCreatePR,
  onModify,
  isCreating = false,
}: TerraformPreviewProps) {
  return (
    <Card className="border-blue-200 bg-blue-50 !p-4 dark:border-blue-800 dark:bg-blue-950">
      <div className="flex items-center gap-2">
        <Eye className="h-5 w-5 text-blue-600" />
        <span className="font-semibold text-gray-900 dark:text-gray-100">Preview of Changes</span>
      </div>

      <p className="mt-2 text-sm text-gray-600 dark:text-gray-400">
        The following resources will be created:
      </p>

      <div className="mt-3 rounded bg-gray-900 p-4 font-mono text-sm text-green-400">
        {resources.map((resource, i) => (
          <div key={i} className="flex items-center gap-1">
            <Plus className="h-4 w-4" />
            {resource}
          </div>
        ))}
      </div>

      <div className="mt-2 flex items-center justify-between text-sm text-gray-600 dark:text-gray-400">
        <span>Resources: {resources.length} to create</span>
        {estimatedCost !== null && estimatedCost !== undefined && (
          <span>Est. ${estimatedCost.toFixed(2)}/month</span>
        )}
      </div>

      {changesSummary && (
        <p className="mt-2 text-sm text-gray-600 dark:text-gray-400">{changesSummary}</p>
      )}

      <div className="mt-4 flex gap-2">
        <Button
          onClick={onCreatePR}
          disabled={isCreating}
          className="bg-blue-600 hover:bg-blue-700"
        >
          {isCreating ? "Creating PR..." : "Create Pull Request"}
        </Button>
        <Button onClick={onModify} variant="outline" disabled={isCreating}>
          Modify Configuration
        </Button>
      </div>
    </Card>
  );
}
