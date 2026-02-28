/**
 * WebSocket service for real-time deployment updates.
 * Authenticates via JWT token in query parameter.
 */

type MessageHandler = (data: WebSocketMessage) => void;
type ConnectionHandler = () => void;
type ErrorHandler = (error: Event) => void;

export interface WebSocketMessage {
  type:
    | "status_update"
    | "log"
    | "completed"
    | "failed"
    | "heartbeat"
    | "error"
    // Context Lake UX event types (Phases 1-11)
    | "agent_status" // AI thought/tool execution (Phase 1)
    | "health_check" // Health check status (Phase 9)
    | "credential_required" // Missing/invalid credentials (Phase 10)
    | "provider_suggestions"; // Provider recommendations (Phase 11)
  status?: string;
  message?: string;
  line?: string;
  log_type?: "stdout" | "stderr" | "system" | "do_build";
  timestamp?: string;
  live_url?: string;
  error?: string;
  service_name?: string; // For multi-service deployments
}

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

// Server heartbeat timeout (NFR-011)
const SERVER_HEARTBEAT_TIMEOUT = 90000; // 90 seconds - should receive heartbeat every 30s

export class DeploymentWebSocket {
  private ws: WebSocket | null = null;
  private readonly deploymentId: string;
  private readonly token: string;
  private readonly options: WebSocketOptions;
  private reconnectAttempts = 0;
  private isClosedIntentionally = false;
  private heartbeatInterval: NodeJS.Timeout | null = null;
  private lastServerActivity: number = Date.now();
  private serverTimeoutCheck: NodeJS.Timeout | null = null;

  constructor(deploymentId: string, token: string, options: WebSocketOptions = {}) {
    this.deploymentId = deploymentId;
    this.token = token;
    this.options = {
      reconnect: true,
      reconnectInterval: 3000,
      maxReconnectAttempts: 5,
      ...options,
    };
  }

  connect(): void {
    if (this.ws?.readyState === WebSocket.OPEN) {
      return;
    }

    this.isClosedIntentionally = false;
    // SECURITY FIX: Don't pass token in URL query parameter as it can leak
    // through server logs, browser history, and referrer headers.
    // Instead, connect without token and send auth message after connection.
    const url = `${WS_BASE_URL}/api/deployments/${this.deploymentId}/ws`;

    this.ws = new WebSocket(url);

    this.ws.onopen = () => {
      // Send authentication token as first message after connection
      // This keeps the token out of URLs and server access logs
      if (this.ws?.readyState === WebSocket.OPEN) {
        this.ws.send(JSON.stringify({ type: "auth", token: this.token }));
      }
      this.reconnectAttempts = 0;
      this.lastServerActivity = Date.now();
      this.startHeartbeat();
      this.startServerTimeoutCheck();
      this.options.onOpen?.();
    };

    this.ws.onmessage = (event) => {
      // Update server activity timestamp on any message (NFR-011)
      this.lastServerActivity = Date.now();

      try {
        const data: WebSocketMessage = JSON.parse(event.data);

        // Heartbeat messages are just for keepalive, don't forward to handler
        if (data.type === "heartbeat") {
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
      console.error("Max reconnect attempts reached");
      return;
    }

    this.reconnectAttempts++;
    // eslint-disable-next-line no-console
    console.log(
      `Attempting to reconnect (${this.reconnectAttempts}/${this.options.maxReconnectAttempts})`
    );

    setTimeout(() => {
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

  /**
   * Start checking for server heartbeat timeout (NFR-011).
   * If no server activity for 90 seconds, close and reconnect.
   */
  private startServerTimeoutCheck(): void {
    this.serverTimeoutCheck = setInterval(() => {
      const silentDuration = Date.now() - this.lastServerActivity;
      if (silentDuration > SERVER_HEARTBEAT_TIMEOUT) {
        // eslint-disable-next-line no-console
        console.warn("Server timeout - no heartbeat received");
        // Close and let reconnect logic handle it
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

// Hook for using WebSocket in React components
export function createDeploymentWebSocket(
  deploymentId: string,
  token: string,
  options?: WebSocketOptions
): DeploymentWebSocket {
  return new DeploymentWebSocket(deploymentId, token, options);
}
