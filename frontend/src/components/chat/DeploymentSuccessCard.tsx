"use client";

import { CheckCircle, ExternalLink, Copy, Check } from "lucide-react";
import { useState } from "react";

import { Card } from "@/components/ui/Card";

interface DeploymentSuccessProps {
  outputs: Record<string, string>;
  nextSteps: string[];
}

function isUrl(value: string): boolean {
  try {
    const url = new URL(value);
    return url.protocol === "http:" || url.protocol === "https:";
  } catch {
    return false;
  }
}

function formatOutputName(key: string): string {
  return key.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

function CopyButton({ value }: { value: string }) {
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    await navigator.clipboard.writeText(value);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <button
      onClick={handleCopy}
      className="ml-2 rounded p-1 hover:bg-gray-200 dark:hover:bg-gray-700"
      title="Copy to clipboard"
    >
      {copied ? (
        <Check className="h-4 w-4 text-green-600" />
      ) : (
        <Copy className="h-4 w-4 text-gray-500" />
      )}
    </button>
  );
}

export function DeploymentSuccessCard({ outputs, nextSteps }: DeploymentSuccessProps) {
  return (
    <Card className="border-green-200 bg-green-50 !p-4 dark:border-green-800 dark:bg-green-950">
      <div className="flex items-center gap-2">
        <CheckCircle className="h-5 w-5 text-green-600" />
        <span className="font-semibold text-green-700 dark:text-green-300">
          Deployment Complete!
        </span>
      </div>

      <div className="mt-4 space-y-2">
        {Object.entries(outputs).map(([key, value]) => (
          <div key={key} className="flex items-center gap-2">
            <span className="text-sm font-medium text-gray-700 dark:text-gray-300">
              {formatOutputName(key)}:
            </span>
            {isUrl(value) ? (
              <div className="flex items-center">
                <a
                  href={value}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="flex items-center gap-1 text-blue-600 hover:underline dark:text-blue-400"
                >
                  {value}
                  <ExternalLink className="h-3 w-3" />
                </a>
                <CopyButton value={value} />
              </div>
            ) : (
              <div className="flex items-center">
                <code className="rounded bg-gray-100 px-2 py-1 text-sm dark:bg-gray-800">
                  {value}
                </code>
                <CopyButton value={value} />
              </div>
            )}
          </div>
        ))}
      </div>

      {nextSteps.length > 0 && (
        <div className="mt-4 rounded border border-white/50 bg-white/50 p-3 dark:border-gray-700 dark:bg-gray-800/50">
          <h4 className="text-sm font-medium text-gray-700 dark:text-gray-300">Next Steps</h4>
          <ul className="mt-1 list-inside list-disc text-sm text-gray-600 dark:text-gray-400">
            {nextSteps.map((step, i) => (
              <li key={i}>{step}</li>
            ))}
          </ul>
        </div>
      )}
    </Card>
  );
}
