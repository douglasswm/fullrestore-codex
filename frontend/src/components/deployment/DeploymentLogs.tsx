/**
 * Deployment logs component.
 * T085 [US1] - Real-time deployment log display.
 * Note: Terminal/log display keeps dark theme and rounded corners as per design spec.
 */

import { useEffect, useRef } from "react";

import { DeploymentLog } from "@/stores/deploymentStore";

interface DeploymentLogsProps {
  logs: DeploymentLog[];
  autoScroll?: boolean;
}

const LOG_TYPE_STYLES: Record<string, string> = {
  stdout: "text-gray-300",
  stderr: "text-red-400",
  system: "text-blue-400",
  do_build: "text-cyan-400",
};

export function DeploymentLogs({ logs, autoScroll = true }: DeploymentLogsProps) {
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (autoScroll && bottomRef.current) {
      bottomRef.current.scrollIntoView({ behavior: "smooth" });
    }
  }, [logs, autoScroll]);

  if (logs.length === 0) {
    return (
      <div className="rounded-lg bg-gray-900 p-6 text-center">
        <p className="text-gray-500">Waiting for logs...</p>
      </div>
    );
  }

  return (
    <div className="max-h-96 overflow-y-auto rounded-lg bg-gray-900 p-4 font-mono text-sm">
      {logs.map((log, i) => (
        <div key={i} className="flex gap-2 py-0.5">
          <span className="flex-shrink-0 text-gray-600">
            {new Date(log.timestamp).toLocaleTimeString()}
          </span>
          <span className={LOG_TYPE_STYLES[log.log_type] || "text-gray-300"}>{log.message}</span>
        </div>
      ))}
      <div ref={bottomRef} />
    </div>
  );
}
