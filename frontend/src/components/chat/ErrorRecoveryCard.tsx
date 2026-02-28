"use client";

import { AlertCircle } from "lucide-react";
import { useRouter } from "next/navigation";

import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";

interface ErrorRecoveryProps {
  error: string;
  recovery?: {
    error_type: string;
    message: string;
    suggestions: string[];
    actions: Array<{ label: string; action: string }>;
  };
  onRetry?: () => void;
}

export function ErrorRecoveryCard({ error, recovery, onRetry }: ErrorRecoveryProps) {
  const router = useRouter();

  const handleAction = (action: string) => {
    switch (action) {
      case "open_settings":
        router.push("/settings/providers");
        break;
      case "open_infrastructure":
        router.push("/infrastructure");
        break;
      case "retry_deployment":
        onRetry?.();
        break;
      case "retry_delayed":
        // Delay 60s then retry
        setTimeout(() => onRetry?.(), 60000);
        break;
      case "check_provider_status":
        window.open("https://status.digitalocean.com", "_blank");
        break;
      case "modify_plan":
        // User can type a modification in chat
        break;
      default:
        break;
    }
  };

  return (
    <Card className="border-red-200 bg-red-50 !p-4 dark:border-red-800 dark:bg-red-950">
      <div className="flex items-center gap-2">
        <AlertCircle className="h-5 w-5 text-red-600" />
        <span className="font-semibold text-red-700 dark:text-red-300">Deployment Failed</span>
      </div>

      <p className="mt-2 text-sm text-red-600 dark:text-red-400">{error}</p>

      {recovery && (
        <>
          <p className="mt-2 text-sm text-gray-700 dark:text-gray-300">{recovery.message}</p>

          {recovery.suggestions.length > 0 && (
            <div className="mt-3">
              <h4 className="text-sm font-medium text-gray-700 dark:text-gray-300">To fix this:</h4>
              <ol className="mt-1 list-inside list-decimal text-sm text-gray-600 dark:text-gray-400">
                {recovery.suggestions.map((suggestion, i) => (
                  <li key={i}>{suggestion}</li>
                ))}
              </ol>
            </div>
          )}

          {recovery.actions.length > 0 && (
            <div className="mt-4 flex flex-wrap gap-2">
              {recovery.actions.map((action, i) => (
                <Button
                  key={i}
                  onClick={() => handleAction(action.action)}
                  variant={i === 0 ? "primary" : "outline"}
                  size="sm"
                >
                  {action.label}
                </Button>
              ))}
            </div>
          )}
        </>
      )}
    </Card>
  );
}
