/**
 * BYODB (Bring Your Own Database) dependency classifier.
 * Allows users to choose between deploying new databases or using existing ones.
 */
"use client";

import { Database, ExternalLink, SkipForward } from "lucide-react";
import { useState, useCallback } from "react";

import { Badge } from "@/components/ui/Badge";
import { Card } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";

export type DependencySource = "deploy_new" | "use_existing" | "skip";

export interface DependencyClassification {
  name: string;
  type: string; // "postgresql" | "mysql" | "redis" | "mongodb"
  source: DependencySource;
  connectionString?: string;
  envVarName: string;
}

export interface DetectedDependency {
  name: string;
  type: string;
  envVarName: string;
  required: boolean;
}

interface DependencyClassifierProps {
  dependencies: DetectedDependency[];
  onChange: (classifications: DependencyClassification[]) => void;
  disabled?: boolean;
}

export function DependencyClassifier({
  dependencies,
  onChange,
  disabled = false,
}: DependencyClassifierProps) {
  const [classifications, setClassifications] = useState<Map<string, DependencyClassification>>(
    () => {
      const initial = new Map<string, DependencyClassification>();
      dependencies.forEach((dep) => {
        initial.set(dep.name, {
          name: dep.name,
          type: dep.type,
          source: "deploy_new",
          envVarName: dep.envVarName,
        });
      });
      return initial;
    }
  );

  const updateClassification = useCallback(
    (name: string, updates: Partial<DependencyClassification>) => {
      setClassifications((prev) => {
        const newClassifications = new Map(prev);
        const existing = newClassifications.get(name);
        if (existing) {
          newClassifications.set(name, { ...existing, ...updates });
          onChange(Array.from(newClassifications.values()));
        }
        return newClassifications;
      });
    },
    [onChange]
  );

  if (dependencies.length === 0) {
    return null;
  }

  return (
    <Card className="bg-white">
      <div className="mb-4 flex items-center gap-2">
        <Database className="h-5 w-5 text-gray-600" />
        <h3 className="text-lg font-semibold text-gray-900">Database Dependencies</h3>
      </div>

      <div className="space-y-6">
        {dependencies.map((dep) => {
          const classification = classifications.get(dep.name);
          if (!classification) return null;

          return (
            <div
              key={dep.name}
              className="space-y-3 border-b border-gray-100 pb-4 last:border-0 last:pb-0"
            >
              {/* Dependency header */}
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <span className="font-medium text-gray-900">{dep.name}</span>
                  <Badge variant="info" className="text-xs">
                    {dep.type}
                  </Badge>
                  {dep.required && (
                    <Badge variant="danger" className="text-xs">
                      Required
                    </Badge>
                  )}
                </div>
                <code className="rounded bg-gray-50 px-2 py-1 text-xs text-gray-500">
                  {dep.envVarName}
                </code>
              </div>

              {/* Source selection */}
              <div
                className="grid grid-cols-3 gap-2"
                role="radiogroup"
                aria-label={`${dep.name} source selection`}
              >
                {/* Deploy New */}
                <label
                  htmlFor={`${dep.name}-deploy-new`}
                  className={`
                    flex cursor-pointer items-center gap-2 border p-3 transition-colors
                    ${disabled ? "cursor-not-allowed opacity-50" : "hover:bg-gray-50"}
                    ${
                      classification.source === "deploy_new"
                        ? "border-forest-500 bg-forest-50"
                        : "border-gray-200"
                    }
                  `}
                >
                  <input
                    id={`${dep.name}-deploy-new`}
                    type="radio"
                    name={`${dep.name}-source`}
                    value="deploy_new"
                    checked={classification.source === "deploy_new"}
                    onChange={() =>
                      updateClassification(dep.name, {
                        source: "deploy_new",
                        connectionString: undefined,
                      })
                    }
                    disabled={disabled}
                    className="sr-only"
                  />
                  <Database className="h-4 w-4 text-gray-600" aria-hidden="true" />
                  <span className="text-sm text-gray-700">Deploy New</span>
                </label>

                {/* Use Existing */}
                <label
                  htmlFor={`${dep.name}-use-existing`}
                  className={`
                    flex cursor-pointer items-center gap-2 border p-3 transition-colors
                    ${disabled ? "cursor-not-allowed opacity-50" : "hover:bg-gray-50"}
                    ${
                      classification.source === "use_existing"
                        ? "border-forest-500 bg-forest-50"
                        : "border-gray-200"
                    }
                  `}
                >
                  <input
                    id={`${dep.name}-use-existing`}
                    type="radio"
                    name={`${dep.name}-source`}
                    value="use_existing"
                    checked={classification.source === "use_existing"}
                    onChange={() =>
                      updateClassification(dep.name, {
                        source: "use_existing",
                      })
                    }
                    disabled={disabled}
                    className="sr-only"
                  />
                  <ExternalLink className="h-4 w-4 text-gray-600" aria-hidden="true" />
                  <span className="text-sm text-gray-700">Use Existing</span>
                </label>

                {/* Skip (only for non-required) */}
                {!dep.required && (
                  <label
                    htmlFor={`${dep.name}-skip`}
                    className={`
                      flex cursor-pointer items-center gap-2 border p-3 transition-colors
                      ${disabled ? "cursor-not-allowed opacity-50" : "hover:bg-gray-50"}
                      ${
                        classification.source === "skip"
                          ? "border-forest-500 bg-forest-50"
                          : "border-gray-200"
                      }
                    `}
                  >
                    <input
                      id={`${dep.name}-skip`}
                      type="radio"
                      name={`${dep.name}-source`}
                      value="skip"
                      checked={classification.source === "skip"}
                      onChange={() =>
                        updateClassification(dep.name, {
                          source: "skip",
                          connectionString: undefined,
                        })
                      }
                      disabled={disabled}
                      className="sr-only"
                    />
                    <SkipForward className="h-4 w-4 text-gray-600" aria-hidden="true" />
                    <span className="text-sm text-gray-700">Skip</span>
                  </label>
                )}
              </div>

              {/* Connection string input (when using existing) */}
              {classification.source === "use_existing" && (
                <div className="mt-3">
                  <label
                    htmlFor={`${dep.name}-connection`}
                    className="mb-1 block text-sm font-medium text-gray-700"
                  >
                    Connection String
                    {dep.required && <span className="ml-1 text-red-500">*</span>}
                  </label>
                  <Input
                    id={`${dep.name}-connection`}
                    type="password"
                    placeholder={getPlaceholder(dep.type)}
                    value={classification.connectionString || ""}
                    onChange={(e) =>
                      updateClassification(dep.name, {
                        connectionString: e.target.value,
                      })
                    }
                    disabled={disabled}
                    required={dep.required}
                    aria-required={dep.required}
                    className="font-mono text-sm"
                  />
                  <p className="mt-1 text-xs text-gray-500">
                    Will be injected as{" "}
                    <code className="rounded bg-gray-100 px-1">{dep.envVarName}</code>
                  </p>
                </div>
              )}
            </div>
          );
        })}
      </div>

      {/* Info box */}
      <div className="mt-4 border border-blue-200 bg-blue-50 p-3">
        <p className="text-sm text-blue-800">
          <strong>Deploy New:</strong> Creates a managed database on your cloud provider.{" "}
          <strong>Use Existing:</strong> Connects to your own database.
        </p>
      </div>
    </Card>
  );
}

function getPlaceholder(type: string): string {
  switch (type.toLowerCase()) {
    case "postgresql":
    case "postgres":
      return "postgres://user:pass@host:5432/db";
    case "mysql":
      return "mysql://user:pass@host:3306/db";
    case "redis":
      return "redis://user:pass@host:6379";
    case "mongodb":
      return "mongodb://user:pass@host:27017/db";
    default:
      return "connection://...";
  }
}
