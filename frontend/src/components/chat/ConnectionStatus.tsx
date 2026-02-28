/**
 * ConnectionStatus component for displaying WebSocket connection state.
 * Shows reconnecting/disconnected status with retry option.
 */

"use client";

import { Loader2, WifiOff, RefreshCw } from "lucide-react";

import { cn } from "@/lib/utils";

export type ConnectionState = "disconnected" | "connecting" | "connected" | "reconnecting";

interface ConnectionStatusProps {
  /** Current connection state */
  state: ConnectionState;
  /** Callback to retry connection */
  onRetry?: () => void;
  /** Additional CSS classes */
  className?: string;
}

/**
 * ConnectionStatus displays the current WebSocket connection state.
 * Shows warning/error bars for non-connected states.
 */
export function ConnectionStatus({
  state,
  onRetry,
  className,
}: ConnectionStatusProps): React.ReactElement | null {
  // Don't show anything when connected
  if (state === "connected") {
    return null;
  }

  // Connecting state (initial connection)
  if (state === "connecting") {
    return (
      <div
        className={cn(
          "flex items-center justify-center gap-2 bg-blue-50 px-4 py-2 text-sm text-blue-700 dark:bg-blue-950 dark:text-blue-300",
          className
        )}
        role="status"
        aria-live="polite"
      >
        <Loader2 className="h-4 w-4 animate-spin" />
        <span>Connecting...</span>
      </div>
    );
  }

  // Reconnecting state
  if (state === "reconnecting") {
    return (
      <div
        className={cn(
          "flex items-center justify-center gap-2 bg-amber-50 px-4 py-2 text-sm text-amber-700 dark:bg-amber-950 dark:text-amber-300",
          className
        )}
        role="alert"
        aria-live="assertive"
      >
        <Loader2 className="h-4 w-4 animate-spin" />
        <span>Reconnecting...</span>
      </div>
    );
  }

  // Disconnected state
  return (
    <div
      className={cn(
        "flex items-center justify-center gap-2 bg-red-50 px-4 py-2 text-sm text-red-700 dark:bg-red-950 dark:text-red-300",
        className
      )}
      role="alert"
      aria-live="assertive"
    >
      <WifiOff className="h-4 w-4" />
      <span>Connection lost</span>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="ml-2 inline-flex items-center gap-1 bg-red-100 px-2 py-1 text-xs font-medium hover:bg-red-200 focus:outline-none focus:ring-2 focus:ring-red-500 focus:ring-offset-1 dark:bg-red-900 dark:text-red-200 dark:hover:bg-red-800"
        >
          <RefreshCw className="h-3 w-3" />
          Retry
        </button>
      )}
    </div>
  );
}

/**
 * Compact connection indicator (dot only).
 */
export function ConnectionIndicator({
  state,
  className,
}: {
  state: ConnectionState;
  className?: string;
}): React.ReactElement {
  const colors: Record<ConnectionState, string> = {
    connected: "bg-forest-500",
    connecting: "bg-blue-500 animate-pulse",
    reconnecting: "bg-amber-500 animate-pulse",
    disconnected: "bg-red-500",
  };

  const labels: Record<ConnectionState, string> = {
    connected: "Connected",
    connecting: "Connecting",
    reconnecting: "Reconnecting",
    disconnected: "Disconnected",
  };

  return (
    <span
      className={cn("flex items-center gap-1.5", className)}
      role="status"
      aria-label={`Connection status: ${labels[state]}`}
    >
      <span className={cn("h-2 w-2 rounded-full", colors[state])} />
      <span className="text-xs text-gray-500 dark:text-gray-400">{labels[state]}</span>
    </span>
  );
}

export default ConnectionStatus;
