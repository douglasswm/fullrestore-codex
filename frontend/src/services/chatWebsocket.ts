/**
 * WebSocket service for real-time chat streaming.
 * Handles connection, reconnection, and message handling.
 * Supports SDK Agent deployment events.
 */

import { ActionHistoryItem } from "@/types/tool";

type MessageHandler = (data: ChatWebSocketMessage) => void;
type ConnectionHandler = () => void;
type ErrorHandler = (error: Event) => void;

/**
 * Deployment phases for SDK Agent workflow.
 */
export type DeploymentPhase =
  | "idle"
  | "planning"
  | "validating"
  | "applying"
  | "verifying"
  | "completed"
  | "failed";

/**
 * Deployment result from SDK Agent.
 */
export interface DeploymentResult {
  phase: DeploymentPhase;
  live_url?: string;
  error_message?: string;
  resources_created?: number;
  resources_updated?: number;
  resources_destroyed?: number;
}

/**
 * Base chat message types.
 */
interface ChatBaseMessage {
  type: "token" | "complete" | "error" | "heartbeat" | "pong";
  content?: string;
  message_id?: string;
  error?: string;
  /** Neo-style rich components attached to complete messages */
  components?: Array<Record<string, unknown>>;
  timestamp?: string;
}

/**
 * Agent status update message.
 */
interface AgentStatusMessage {
  type: "agent_status";
  status: string;
  phase?: string | null;
  message?: string | null;
  timestamp?: string;
}

/**
 * Deployment started message.
 */
interface DeploymentStartedMessage {
  type: "deployment_started";
  deployment_id: string;
  total_resources: number;
  timestamp?: string;
}

/**
 * Deployment progress message.
 */
interface DeploymentProgressMessage {
  type: "deployment_progress";
  deployment_id: string;
  current_resource: string;
  completed: number;
  total: number;
  message: string;
  timestamp?: string;
}

/**
 * Deployment complete message.
 */
interface DeploymentCompleteMessage {
  type: "deployment_complete";
  deployment_id: string;
  live_urls: Record<string, string>;
  timestamp?: string;
}

/**
 * Deployment failed message.
 */
interface DeploymentFailedMessage {
  type: "deployment_failed";
  deployment_id: string;
  error: string;
  failed_resource?: string | null;
  timestamp?: string;
}

/**
 * Deployment update message.
 */
interface DeploymentUpdateMessage {
  type: "deployment_update";
  deployment_id: string;
  total_monthly_cost_usd: number;
  resource_count: number;
  status: string;
  timestamp?: string;
}

/**
 * Session title update message.
 */
interface SessionTitleUpdateMessage {
  type: "session_title_update";
  session_id: string;
  title: string;
  timestamp?: string;
}

/**
 * PR created message (GitOps workflow).
 */
interface PRCreatedMessage {
  type: "pr_created";
  pull_request_url: string;
  pull_request_number: number;
  timestamp?: string;
}

/**
 * PR merged message (GitOps workflow).
 */
interface PRMergedMessage {
  type: "pr_merged";
  deployment_url?: string;
  timestamp?: string;
}

/**
 * Deployment success with outputs (Neo-inspired).
 */
interface DeploymentSuccessMessage {
  type: "deployment_success";
  outputs: Record<string, string>;
  next_steps: string[];
  timestamp?: string;
}

/**
 * Credential request message (Neo-inspired).
 */
interface CredentialRequestMessage {
  type: "credential_request";
  provider: string;
  required_fields: string[];
  message: string;
  timestamp?: string;
}

/**
 * Deployment error with recovery suggestions.
 */
interface DeploymentErrorMessage {
  type: "deployment_error";
  error: string;
  recovery?: {
    error_type: string;
    message: string;
    suggestions: string[];
    actions: Array<{ label: string; action: string }>;
  };
  timestamp?: string;
}

/**
 * Intent generated message (Neo-inspired plan approval).
 */
interface IntentGeneratedMessage {
  type: "intent_generated";
  intent: Record<string, unknown>;
  assumptions: string[];
  risks: string[];
  estimated_cost?: number;
  timestamp?: string;
}

/**
 * Terraform preview ready message.
 */
interface PreviewReadyMessage {
  type: "preview_ready";
  resources_to_create: string[];
  changes_summary: string;
  estimated_cost?: number;
  timestamp?: string;
}

/**
 * Deployment proposal message.
 */
interface ProposalMessage {
  type: "proposal";
  proposal: {
    id: string;
    session_id: string;
    resources: Array<{
      id: string;
      name: string;
      type: string;
      monthly_cost_usd: number;
    }>;
    total_monthly_cost_usd: number;
    status: string;
  };
  timestamp?: string;
}

/**
 * Terraform generation completed message.
 */
interface TerraformGeneratedMessage {
  type: "terraform_generated";
  terraform_files: Record<string, string>;
  estimated_cost: number;
  resources: string[];
  warnings: string[];
  timestamp?: string;
}

/**
 * Task plan generated message (Agent Interactive UX).
 */
interface TaskPlanGeneratedMessage {
  type: "task_plan_generated";
  plan: {
    request_summary: string;
    steps: Array<{
      id: string;
      action: string;
      description?: string;
      tool_name?: string;
      status: "pending" | "running" | "completed" | "failed";
    }>;
    estimated_duration_minutes?: number;
    risks: string[];
    requires_user_approval: boolean;
  };
  timestamp?: string;
}

/**
 * Task step update message (Agent Interactive UX).
 */
interface TaskStepUpdateMessage {
  type: "task_step_update";
  step_id: string;
  status: "pending" | "running" | "completed" | "failed";
  message?: string;
  timestamp?: string;
}

/**
 * User question requested message (Agent Interactive UX).
 */
interface UserQuestionRequestedMessage {
  type: "user_question_requested";
  question_id: string;
  question: string;
  options?: string[];
  allow_freeform?: boolean;
  timestamp?: string;
}

/**
 * Render component message (Generative UI).
 * AI orchestrator sends this to dynamically render rich UI components in chat.
 */
interface RenderComponentMessage {
  type: "render_component";
  component_id: string;
  props: Record<string, unknown>;
  placement: "inline" | "panel";
  timestamp?: string;
}

/**
 * Tool approval required message (Agent Interactive UX).
 */
interface ToolApprovalRequiredMessage {
  type: "tool_approval_required";
  approval_id: string;
  tool_name: string;
  inputs: Record<string, unknown>;
  reason?: string;
  timestamp?: string;
}

/**
 * Decision requested message for approval gates (plan, terraform).
 */
interface DecisionRequestedMessage {
  type: "decision_requested";
  decision_id: string;
  decision_type: string;
  title: string;
  description: string;
  options: Array<{
    id: string;
    label: string;
    description: string;
    variant: "primary" | "secondary" | "danger";
  }>;
  context?: Record<string, unknown>;
  timestamp?: string;
}

/**
 * Deployment phase update message from SDK Agent.
 */
interface DeploymentPhaseMessage {
  type: "deployment_phase";
  phase: DeploymentPhase;
  timestamp?: string;
}

/**
 * Tool execution message from SDK Agent.
 */
interface ToolExecutionMessage {
  type: "tool_execution";
  tool: ActionHistoryItem;
  timestamp?: string;
}

/**
 * Deployment result message from SDK Agent.
 */
interface DeploymentResultMessage {
  type: "deployment_result";
  result: DeploymentResult;
  timestamp?: string;
}

/**
 * WebSocket message union type.
 */
export type ChatWebSocketMessage =
  | ChatBaseMessage
  | DeploymentPhaseMessage
  | ToolExecutionMessage
  | DeploymentResultMessage
  | AgentStatusMessage
  | DeploymentStartedMessage
  | DeploymentProgressMessage
  | DeploymentCompleteMessage
  | DeploymentFailedMessage
  | DeploymentUpdateMessage
  | SessionTitleUpdateMessage
  // Context Lake / GitOps messages
  | PRCreatedMessage
  | PRMergedMessage
  | DeploymentSuccessMessage
  | CredentialRequestMessage
  | DeploymentErrorMessage
  | ProposalMessage
  | IntentGeneratedMessage
  | PreviewReadyMessage
  | TerraformGeneratedMessage
  // Agent Interactive UX messages
  | TaskPlanGeneratedMessage
  | TaskStepUpdateMessage
  | UserQuestionRequestedMessage
  | ToolApprovalRequiredMessage
  // Decision Gate messages
  | DecisionRequestedMessage
  // Generative UI messages
  | RenderComponentMessage;

interface WebSocketOptions {
  onMessage?: MessageHandler;
  onOpen?: ConnectionHandler;
  onClose?: ConnectionHandler;
  onError?: ErrorHandler;
  reconnect?: boolean;
  reconnectInterval?: number;
  maxReconnectAttempts?: number;
}

const WS_BASE_URL = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000")
  .replace("http://", "ws://")
  .replace("https://", "wss://");

// Server heartbeat timeout
const SERVER_HEARTBEAT_TIMEOUT = 90000; // 90 seconds

export class ChatWebSocket {
  private ws: WebSocket | null = null;
  private readonly sessionId: string;
  private readonly token: string;
  private readonly options: WebSocketOptions;
  private reconnectAttempts = 0;
  private isClosedIntentionally = false;
  private reconnectTimeout: NodeJS.Timeout | null = null;
  private heartbeatInterval: NodeJS.Timeout | null = null;
  private lastServerActivity: number = Date.now();
  private serverTimeoutCheck: NodeJS.Timeout | null = null;

  constructor(sessionId: string, token: string, options: WebSocketOptions = {}) {
    this.sessionId = sessionId;
    this.token = token;
    this.options = {
      reconnect: true,
      reconnectInterval: 3000,
      maxReconnectAttempts: 5,
      ...options,
    };
  }

  connect(): void {
    if (this.isClosedIntentionally) {
      return;
    }

    if (this.reconnectTimeout) {
      clearTimeout(this.reconnectTimeout);
      this.reconnectTimeout = null;
    }

    if (this.ws?.readyState === WebSocket.OPEN || this.ws?.readyState === WebSocket.CONNECTING) {
      return;
    }

    this.isClosedIntentionally = false;
    // SECURITY FIX: Don't pass token in URL query parameter as it can leak
    // through server logs, browser history, and referrer headers.
    // Instead, connect without token and send auth message after connection.
    const url = `${WS_BASE_URL}/api/chat/sessions/${this.sessionId}/ws`;

    this.ws = new WebSocket(url);

    this.ws.onopen = () => {
      // Send authentication token as first message after connection
      // This keeps the token out of URLs and server access logs
      if (this.ws?.readyState === WebSocket.OPEN) {
        this.ws.send(JSON.stringify({ type: "auth", token: this.token }));
      }
      this.reconnectAttempts = 0;
      if (this.reconnectTimeout) {
        clearTimeout(this.reconnectTimeout);
        this.reconnectTimeout = null;
      }
      this.lastServerActivity = Date.now();
      this.startHeartbeat();
      this.startServerTimeoutCheck();
      this.options.onOpen?.();
    };

    this.ws.onmessage = (event) => {
      // Update server activity timestamp
      this.lastServerActivity = Date.now();

      try {
        const data: ChatWebSocketMessage = JSON.parse(event.data);

        // Heartbeat and pong messages are just for keepalive
        if (data.type === "heartbeat" || data.type === "pong") {
          return;
        }

        this.options.onMessage?.(data);
      } catch (error) {
        console.error("Failed to parse WebSocket message:", error);
      }
    };

    this.ws.onclose = () => {
      this.stopHeartbeat();
      this.stopServerTimeoutCheck();
      this.ws = null;
      this.options.onClose?.();

      if (!this.isClosedIntentionally && this.options.reconnect) {
        this.attemptReconnect();
      }
    };

    this.ws.onerror = (error) => {
      this.options.onError?.(error);
    };
  }

  private attemptReconnect(): void {
    if (this.reconnectAttempts >= (this.options.maxReconnectAttempts ?? 5)) {
      console.error("Max reconnect attempts reached for chat WebSocket");
      return;
    }

    if (this.reconnectTimeout) {
      return;
    }

    this.reconnectAttempts++;
    // eslint-disable-next-line no-console
    console.log(
      `Attempting to reconnect chat WebSocket (${this.reconnectAttempts}/${this.options.maxReconnectAttempts})`
    );

    this.reconnectTimeout = setTimeout(() => {
      this.reconnectTimeout = null;
      if (this.isClosedIntentionally) {
        return;
      }
      this.connect();
    }, this.options.reconnectInterval);
  }

  private startHeartbeat(): void {
    // Send ping every 30 seconds to keep connection alive
    this.heartbeatInterval = setInterval(() => {
      if (this.ws?.readyState === WebSocket.OPEN) {
        this.ws.send(JSON.stringify({ type: "ping" }));
      }
    }, 30000);
  }

  private stopHeartbeat(): void {
    if (this.heartbeatInterval) {
      clearInterval(this.heartbeatInterval);
      this.heartbeatInterval = null;
    }
  }

  private startServerTimeoutCheck(): void {
    this.serverTimeoutCheck = setInterval(() => {
      const silentDuration = Date.now() - this.lastServerActivity;
      if (silentDuration > SERVER_HEARTBEAT_TIMEOUT) {
        // eslint-disable-next-line no-console
        console.warn("Chat WebSocket server timeout - no heartbeat received");
        if (this.ws?.readyState === WebSocket.OPEN) {
          this.ws.close(4008, "Server timeout");
        }
      }
    }, 10000); // Check every 10 seconds
  }

  private stopServerTimeoutCheck(): void {
    if (this.serverTimeoutCheck) {
      clearInterval(this.serverTimeoutCheck);
      this.serverTimeoutCheck = null;
    }
  }

  disconnect(): void {
    this.isClosedIntentionally = true;
    if (this.reconnectTimeout) {
      clearTimeout(this.reconnectTimeout);
      this.reconnectTimeout = null;
    }
    this.stopHeartbeat();
    this.stopServerTimeoutCheck();

    if (this.ws) {
      this.ws.close();
      this.ws = null;
    }
  }

  isConnected(): boolean {
    return this.ws?.readyState === WebSocket.OPEN;
  }
}

export function createChatWebSocket(
  sessionId: string,
  token: string,
  options?: WebSocketOptions
): ChatWebSocket {
  return new ChatWebSocket(sessionId, token, options);
}
