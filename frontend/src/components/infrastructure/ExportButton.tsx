/**
 * Export button component.
 * T136 [US3] - Export infrastructure state to various formats.
 */

import { useState } from "react";

type ExportFormat = "json" | "yaml" | "csv" | "terraform";

interface ExportButtonProps {
  onExport: (format: ExportFormat) => Promise<void>;
  isExporting?: boolean;
  deploymentIds?: string[];
}

export function ExportButton({ onExport, isExporting, deploymentIds }: ExportButtonProps) {
  const [isOpen, setIsOpen] = useState(false);

  const formats: { value: ExportFormat; label: string; description: string }[] = [
    { value: "json", label: "JSON", description: "Standard JSON format" },
    { value: "yaml", label: "YAML", description: "YAML configuration format" },
    { value: "csv", label: "CSV", description: "Spreadsheet compatible" },
    { value: "terraform", label: "Terraform", description: "Import commands" },
  ];

  const handleExport = async (format: ExportFormat) => {
    setIsOpen(false);
    await onExport(format);
  };

  return (
    <div className="relative">
      <button
        onClick={() => setIsOpen(!isOpen)}
        disabled={isExporting}
        className="flex items-center gap-2 rounded-lg bg-gray-100 px-4 py-2 text-gray-700 hover:bg-gray-200 disabled:cursor-not-allowed disabled:opacity-50"
      >
        {isExporting ? (
          <>
            <svg className="h-4 w-4 animate-spin" fill="none" viewBox="0 0 24 24">
              <circle
                className="opacity-25"
                cx="12"
                cy="12"
                r="10"
                stroke="currentColor"
                strokeWidth="4"
              />
              <path
                className="opacity-75"
                fill="currentColor"
                d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"
              />
            </svg>
            Exporting...
          </>
        ) : (
          <>
            <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth={2}
                d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-8l-4-4m0 0L8 8m4-4v12"
              />
            </svg>
            Export
            <svg
              className={`h-4 w-4 transition-transform ${isOpen ? "rotate-180" : ""}`}
              fill="none"
              viewBox="0 0 24 24"
              stroke="currentColor"
            >
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth={2}
                d="M19 9l-7 7-7-7"
              />
            </svg>
          </>
        )}
      </button>

      {isOpen && (
        <>
          {/* Backdrop */}
          <div className="fixed inset-0 z-10" onClick={() => setIsOpen(false)} />

          {/* Dropdown */}
          <div className="absolute right-0 z-20 mt-2 w-64 rounded-lg border border-gray-200 bg-white shadow-lg">
            <div className="p-2">
              <p className="px-3 py-2 text-xs text-gray-500">
                {deploymentIds?.length
                  ? `Export ${deploymentIds.length} deployment(s)`
                  : "Export all infrastructure"}
              </p>
              {formats.map((format) => (
                <button
                  key={format.value}
                  onClick={() => handleExport(format.value)}
                  className="w-full rounded-md px-3 py-2 text-left transition-colors hover:bg-gray-100"
                >
                  <div className="font-medium text-gray-900">{format.label}</div>
                  <div className="text-xs text-gray-500">{format.description}</div>
                </button>
              ))}
            </div>
          </div>
        </>
      )}
    </div>
  );
}
