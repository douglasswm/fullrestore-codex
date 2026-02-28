/**
 * Tool execution types for agent interactions.
 * Used across chat, deployment, and WebSocket systems.
 */

/**
 * Individual action/tool execution item.
 */
export interface ActionHistoryItem {
  id: string;
  tool_name: string;
  inputs: Record<string, unknown>;
  output?: string;
  status: "pending" | "running" | "success" | "error";
  started_at: string;
  completed_at?: string;
  error_message?: string;
}

/**
 * Tool category for color-coding actions.
 */
export type ToolCategory = "read" | "write" | "other" | "thought";
