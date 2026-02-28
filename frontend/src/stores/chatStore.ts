/**
 * Chat state store using Zustand.
 * Manages chat sessions, messages, and real-time streaming.
 * Supports SDK Agent deployment workflows.
 */

import { create } from "zustand";

import { PendingDecision } from "@/components/chat/DecisionGateCard";
import { RenderedComponent } from "@/components/chat/generative";
import {
  chatService,
  ApprovalGateComponent,
  ChatMessage,
  ChatSession,
  MessageComponent,
} from "@/services/chat";
import {
  createChatWebSocket,
  ChatWebSocket,
  ChatWebSocketMessage,
  DeploymentPhase,
  DeploymentResult,
} from "@/services/chatWebsocket";
import { ActionHistoryItem } from "@/types/tool";

// Maximum messages per session (from backend constraints)
const MAX_MESSAGES_PER_SESSION = 200;
const MESSAGE_WARNING_THRESHOLD = 180;

// Helper to process tool execution messages (reduces cognitive complexity)
function processToolExecution(
  tool: ActionHistoryItem,
  streamingToolExecutions: ActionHistoryItem[],
  updateStreamingToolExecution: (id: string, updates: Partial<ActionHistoryItem>) => void,
  addStreamingToolExecution: (item: ActionHistoryItem) => void,
  addActionHistory: (item: ActionHistoryItem) => void
): void {
  const existingTool = streamingToolExecutions.find((t) => t.id === tool.id);
  if (existingTool) {
    updateStreamingToolExecution(tool.id, tool);
  } else {
    addStreamingToolExecution(tool);
  }
  addActionHistory(tool);
}

function hasOpenOrMergedPRComponent(message: ChatMessage): boolean {
  if (!message.components || message.components.length === 0) {
    return false;
  }

  return message.components.some(
    (component) =>
      component.type === "pr_created" &&
      (component.status === "pending_review" || component.status === "merged")
  );
}

function markLatestTerraformApprovalGateApproved(messages: ChatMessage[]): ChatMessage[] {
  for (let index = messages.length - 1; index >= 0; index -= 1) {
    const message = messages[index];
    if (!message.components || message.components.length === 0) {
      continue;
    }

    let updated = false;
    const updatedComponents = message.components.map<MessageComponent>((component) => {
      if (updated || component.type !== "approval_gate") {
        return component;
      }

      const gateType = component.gate_type || "terraform";
      if (gateType !== "terraform" || component.status !== "pending") {
        return component;
      }

      updated = true;
      const nextComponent: ApprovalGateComponent = {
        ...component,
        status: "approved",
        approved_at: component.approved_at || new Date().toISOString(),
      };
      return nextComponent;
    });

    if (!updated) {
      continue;
    }

    const nextMessages = [...messages];
    nextMessages[index] = {
      ...message,
      components: updatedComponents,
    };
    return nextMessages;
  }

  return messages;
}

function normalizeApprovalGates(messages: ChatMessage[]): ChatMessage[] {
  const hasActivePR = messages.some(hasOpenOrMergedPRComponent);
  if (!hasActivePR) {
    return messages;
  }

  return markLatestTerraformApprovalGateApproved(messages);
}

function getSessionScopedResetState() {
  return {
    actionHistory: [] as ActionHistoryItem[],
    deploymentPhase: null as DeploymentPhase | null,
    deploymentResult: null as DeploymentResult | null,
    agentStatus: "idle" as AgentStatus,
    currentPlan: null as DeploymentPlan | null,
    streamingContent: "",
    isStreaming: false,
    wsConnectionState: "disconnected" as const,
    streamingToolExecutions: [] as ActionHistoryItem[],
    currentPrUrl: null as string | null,
    currentPrNumber: null as number | null,
    prStatus: "none" as const,
    deploymentOutputs: null as Record<string, string> | null,
    deploymentNextSteps: [] as string[],
    credentialRequest: null as CredentialRequest | null,
    errorRecovery: null as ErrorRecovery | null,
    pendingIntent: null as Record<string, unknown> | null,
    intentAssumptions: [] as string[],
    intentRisks: [] as string[],
    intentEstimatedCost: null as number | null,
    previewResources: [] as string[],
    previewSummary: null as string | null,
    currentTaskPlan: null as TaskPlan | null,
    pendingQuestion: null as AgentQuestion | null,
    isAnsweringQuestion: false,
    pendingDecision: null as PendingDecision | null,
    isResolvingDecision: false,
    renderedComponents: [] as RenderedComponent[],
  };
}

// SDK Agent mode types (kept for backward compatibility with session hydration)
export type AgentMode = "ADVISOR" | "COMMANDER";

// Agent status types
export type AgentStatus =
  | "idle"
  | "planning"
  | "validating"
  | "applying"
  | "verifying"
  | "completed"
  | "failed";

// Deployment plan type (simplified for UI)
export interface DeploymentPlan {
  id: string;
  session_id: string;
  resources: Array<{
    id: string;
    name: string;
    type: string;
    monthly_cost_usd: number;
  }>;
  total_monthly_cost_usd: number;
  status: "draft" | "pending" | "accepted" | "deploying" | "deployed" | "failed";
  plan_output?: string;
}

// Error recovery suggestion from backend
export interface ErrorRecovery {
  error_type: string;
  message: string;
  suggestions: string[];
  actions: Array<{ label: string; action: string }>;
}

// Credential request from backend
export interface CredentialRequest {
  provider: string;
  required_fields: string[];
  message: string;
}

// Task plan types (Agent Interactive UX)
export interface TaskStep {
  id: string;
  action: string;
  description?: string;
  tool_name?: string;
  status: "pending" | "running" | "completed" | "failed";
}

export interface TaskPlan {
  request_summary: string;
  steps: TaskStep[];
  estimated_duration_minutes?: number;
  risks: string[];
  requires_user_approval: boolean;
}

// Agent question types (Agent Interactive UX)
export interface AgentQuestion {
  question_id: string;
  question: string;
  options?: string[];
  allow_freeform: boolean;
  context?: string;
}

interface ChatState {
  // Sessions
  sessions: ChatSession[];
  currentSession: ChatSession | null;
  isLoadingSessions: boolean;

  // Messages
  messages: ChatMessage[];
  isLoadingMessages: boolean;
  messageCount: number;

  // Streaming
  isStreaming: boolean;
  streamingContent: string;
  currentWebSocket: ChatWebSocket | null;

  // Agent Status (for deployment assistant)
  agentStatus: AgentStatus;
  currentPlan: DeploymentPlan | null;
  selectedRepositoryIds: string[];

  // SDK Agent State (agentMode removed - no longer used in GitOps flow)
  actionHistory: ActionHistoryItem[];
  deploymentPhase: DeploymentPhase | null;
  deploymentResult: DeploymentResult | null;

  // WebSocket connection state
  wsConnectionState: "disconnected" | "connecting" | "connected" | "reconnecting";

  // Streaming tool executions (during response generation)
  streamingToolExecutions: ActionHistoryItem[];

  // GitOps / PR status (Context Lake migration)
  currentPrUrl: string | null;
  currentPrNumber: number | null;
  prStatus: "none" | "creating" | "open" | "merged" | "closed";

  // Neo-inspired UX state
  deploymentOutputs: Record<string, string> | null;
  deploymentNextSteps: string[];
  credentialRequest: CredentialRequest | null;
  errorRecovery: ErrorRecovery | null;
  pendingIntent: Record<string, unknown> | null;
  intentAssumptions: string[];
  intentRisks: string[];
  intentEstimatedCost: number | null;
  previewResources: string[];
  previewSummary: string | null;

  // Task Planning state (Agent Interactive UX)
  currentTaskPlan: TaskPlan | null;

  // Agent Question state (Agent Interactive UX)
  pendingQuestion: AgentQuestion | null;
  isAnsweringQuestion: boolean;

  // Decision Gate state
  pendingDecision: PendingDecision | null;
  isResolvingDecision: boolean;

  // Generative UI state
  renderedComponents: RenderedComponent[];

  // Errors
  error: string | null;

  // Actions - Sessions
  fetchSessions: () => Promise<void>;
  createSession: (repositoryId: string, title?: string) => Promise<string>;
  selectSession: (sessionId: string) => Promise<void>;
  deleteSession: (sessionId: string) => Promise<void>;
  updateSessionTitle: (sessionId: string, title: string) => Promise<void>;
  clearCurrentSession: () => void;

  // Actions - Messages
  sendMessage: (content: string) => Promise<void>;
  appendStreamingContent: (token: string) => void;
  finalizeMessage: (messageId: string, content: string, components?: MessageComponent[]) => void;

  // Actions - WebSocket
  connectToSession: (sessionId: string, token: string) => void;
  disconnectFromSession: () => void;

  // Actions - Deployment
  setSelectedRepositories: (ids: string[]) => void;
  setAgentStatus: (status: AgentStatus) => void;
  setCurrentPlan: (plan: DeploymentPlan | null) => void;
  approvePlan: () => Promise<void>;
  approvePlanForDeployment: () => Promise<void>;
  rejectPlan: (feedback: string) => Promise<void>;

  // Actions - SDK Agent (setAgentMode removed - no longer used in GitOps flow)
  addActionHistory: (item: ActionHistoryItem) => void;
  clearActionHistory: () => void;
  updateDeploymentPhase: (phase: DeploymentPhase) => void;
  setDeploymentResult: (result: DeploymentResult | null) => void;

  // Actions - Streaming Tool Executions
  addStreamingToolExecution: (item: ActionHistoryItem) => void;
  updateStreamingToolExecution: (id: string, updates: Partial<ActionHistoryItem>) => void;
  clearStreamingToolExecutions: () => void;

  // Actions - Session Title Update (from WebSocket)
  handleSessionTitleUpdate: (sessionId: string, title: string) => void;

  // Actions - GitOps / PR status
  setPrStatus: (url: string | null, number: number | null) => void;
  clearPrStatus: () => void;
  handlePrCreated: (url: string, number: number) => void;
  handlePrMerged: (deploymentUrl?: string) => void;

  // Actions - Neo-inspired UX
  setDeploymentOutputs: (outputs: Record<string, string>, nextSteps: string[]) => void;
  setCredentialRequest: (request: CredentialRequest | null) => void;
  setErrorRecovery: (recovery: ErrorRecovery | null) => void;
  setPendingIntent: (
    intent: Record<string, unknown> | null,
    assumptions: string[],
    risks: string[],
    estimatedCost: number | null
  ) => void;
  setPreviewReady: (resources: string[], summary: string, cost: number | null) => void;
  clearIntentAndPreview: () => void;

  // Actions - Task Planning (Agent Interactive UX)
  setTaskPlan: (plan: TaskPlan | null) => void;
  updateTaskStepStatus: (stepId: string, status: TaskStep["status"], message?: string) => void;
  clearTaskPlan: () => void;

  // Actions - Agent Questions (Agent Interactive UX)
  setPendingQuestion: (question: AgentQuestion | null) => void;
  answerQuestion: (questionId: string, answer: string) => Promise<void>;
  clearPendingQuestion: () => void;

  // Actions - Decision Gate
  setPendingDecision: (decision: PendingDecision | null) => void;
  resolveDecision: (decisionId: string, optionId: string, decisionType: string) => Promise<void>;
  clearPendingDecision: () => void;

  // Actions - Generative UI
  addRenderedComponent: (component: RenderedComponent) => void;
  dismissRenderedComponent: (id: string) => void;
  clearRenderedComponents: () => void;

  // Actions - Utility
  clearError: () => void;
}

export const useChatStore = create<ChatState>((set, get) => ({
  // Initial state
  sessions: [],
  currentSession: null,
  isLoadingSessions: false,

  messages: [],
  isLoadingMessages: false,
  messageCount: 0,

  isStreaming: false,
  streamingContent: "",
  currentWebSocket: null,

  // Agent state
  agentStatus: "idle",
  currentPlan: null,
  selectedRepositoryIds: [],

  // SDK Agent state (agentMode removed - no longer used in GitOps flow)
  actionHistory: [],
  deploymentPhase: null,
  deploymentResult: null,

  // WebSocket connection state
  wsConnectionState: "disconnected",

  // Streaming tool executions
  streamingToolExecutions: [],

  // GitOps / PR status
  currentPrUrl: null,
  currentPrNumber: null,
  prStatus: "none",

  // Neo-inspired UX state
  deploymentOutputs: null,
  deploymentNextSteps: [],
  credentialRequest: null,
  errorRecovery: null,
  pendingIntent: null,
  intentAssumptions: [],
  intentRisks: [],
  intentEstimatedCost: null,
  previewResources: [],
  previewSummary: null,

  // Task Planning state (Agent Interactive UX)
  currentTaskPlan: null,

  // Agent Question state (Agent Interactive UX)
  pendingQuestion: null,
  isAnsweringQuestion: false,

  // Decision Gate state
  pendingDecision: null,
  isResolvingDecision: false,

  // Generative UI state
  renderedComponents: [],

  error: null,

  // Fetch all sessions
  fetchSessions: async () => {
    set({ isLoadingSessions: true, error: null });

    try {
      const response = await chatService.listSessions(1, 50);
      set({ sessions: response.sessions, isLoadingSessions: false });
    } catch (error) {
      set({
        error: error instanceof Error ? error.message : "Failed to fetch sessions",
        isLoadingSessions: false,
      });
    }
  },

  // Create a new session
  createSession: async (repositoryId: string, title?: string) => {
    set({ error: null });

    try {
      const { currentWebSocket } = get();
      currentWebSocket?.disconnect();

      const session = await chatService.createSession(repositoryId, title);

      set((state) => ({
        sessions: [session, ...state.sessions],
        currentSession: session,
        messages: [],
        messageCount: 0,
        currentWebSocket: null,
        ...getSessionScopedResetState(),
      }));

      return session.id;
    } catch (error) {
      set({
        error: error instanceof Error ? error.message : "Failed to create session",
      });
      throw error;
    }
  },

  // Select and load a session
  selectSession: async (sessionId: string) => {
    const { currentWebSocket, currentSession } = get();

    // Already selected
    if (currentSession?.id === sessionId) {
      return;
    }

    // Disconnect from previous session
    if (currentWebSocket) {
      currentWebSocket.disconnect();
    }

    set({
      isLoadingMessages: true,
      error: null,
      currentWebSocket: null,
      ...getSessionScopedResetState(),
    });

    try {
      // Fetch session details
      const session = await chatService.getSession(sessionId);
      const messages = await chatService.getMessages(sessionId);
      const normalizedMessages = normalizeApprovalGates(messages);

      // Hydrate SDK Agent state from session (agentMode no longer used)
      const actionHistory = session.active_deployment?.action_history || [];
      const deploymentPhase = session.active_deployment?.phase || null;
      const deploymentResult = session.active_deployment?.result || null;

      set({
        currentSession: session,
        messages: normalizedMessages,
        messageCount: normalizedMessages.length,
        isLoadingMessages: false,
        ...getSessionScopedResetState(),
        // Hydrate SDK agent state
        actionHistory,
        deploymentPhase,
        deploymentResult,
        // Update agent status to match deployment phase
        agentStatus: deploymentPhase || "idle",
      });
    } catch (error) {
      set({
        error: error instanceof Error ? error.message : "Failed to load session",
        isLoadingMessages: false,
      });
    }
  },

  // Delete a session
  deleteSession: async (sessionId: string) => {
    try {
      await chatService.deleteSession(sessionId);

      const { currentSession, currentWebSocket } = get();

      // Disconnect if deleting current session
      if (currentSession?.id === sessionId) {
        currentWebSocket?.disconnect();
        set({
          currentSession: null,
          messages: [],
          messageCount: 0,
          currentWebSocket: null,
          ...getSessionScopedResetState(),
        });
      }

      set((state) => ({
        sessions: state.sessions.filter((s) => s.id !== sessionId),
      }));
    } catch (error) {
      set({
        error: error instanceof Error ? error.message : "Failed to delete session",
      });
    }
  },

  // Update session title
  updateSessionTitle: async (sessionId: string, title: string) => {
    try {
      await chatService.updateSession(sessionId, title);

      set((state) => ({
        sessions: state.sessions.map((s) => (s.id === sessionId ? { ...s, title } : s)),
        currentSession:
          state.currentSession?.id === sessionId
            ? { ...state.currentSession, title }
            : state.currentSession,
      }));
    } catch (error) {
      set({
        error: error instanceof Error ? error.message : "Failed to update session",
      });
    }
  },

  // Clear current session
  clearCurrentSession: () => {
    const { currentWebSocket } = get();
    currentWebSocket?.disconnect();

    set({
      currentSession: null,
      messages: [],
      messageCount: 0,
      currentWebSocket: null,
      ...getSessionScopedResetState(),
    });
  },

  // Send a message
  sendMessage: async (content: string) => {
    const { currentSession, isStreaming, messageCount } = get();

    // Block if already streaming
    if (isStreaming) {
      return;
    }

    if (!currentSession) {
      set({ error: "No session selected" });
      return;
    }

    // Check message limit
    if (messageCount >= MAX_MESSAGES_PER_SESSION) {
      set({ error: `Session has reached maximum message limit (${MAX_MESSAGES_PER_SESSION})` });
      return;
    }

    // Warn if approaching limit
    if (messageCount >= MESSAGE_WARNING_THRESHOLD) {
      console.warn(
        `Approaching session message limit: ${messageCount}/${MAX_MESSAGES_PER_SESSION}`
      );
    }

    set({ isStreaming: true, streamingContent: "", error: null });

    try {
      // Add optimistic user message
      const optimisticMessage: ChatMessage = {
        id: `temp-${Date.now()}`,
        session_id: currentSession.id,
        role: "user",
        content,
        created_at: new Date().toISOString(),
      };

      set((state) => ({
        messages: [...state.messages, optimisticMessage],
        messageCount: state.messageCount + 1,
      }));

      // Send to API
      const response = await chatService.sendMessage(currentSession.id, content);

      // Update optimistic message with real ID
      set((state) => ({
        messages: state.messages.map((m) =>
          m.id === optimisticMessage.id ? { ...m, id: response.message_id } : m
        ),
      }));
    } catch (error) {
      // Remove optimistic message on error
      set((state) => ({
        messages: state.messages.slice(0, -1),
        messageCount: state.messageCount - 1,
        isStreaming: false,
        error: error instanceof Error ? error.message : "Failed to send message",
      }));
    }
  },

  // Append streaming content
  appendStreamingContent: (token: string) => {
    set((state) => ({
      streamingContent: state.streamingContent + token,
    }));
  },

  // Finalize streamed message
  finalizeMessage: (messageId: string, content: string, components?: MessageComponent[]) => {
    // Deduplicate: check if message already exists
    if (get().messages.some((m) => m.id === messageId)) {
      set({ isStreaming: false, streamingContent: "", streamingToolExecutions: [] });
      return;
    }

    // Attach tool executions to the message before clearing them
    const toolExecutions = get().streamingToolExecutions;

    const assistantMessage: ChatMessage = {
      id: messageId,
      session_id: get().currentSession?.id || "",
      role: "assistant",
      content,
      created_at: new Date().toISOString(),
      tool_executions: toolExecutions.length > 0 ? toolExecutions : undefined,
      components: components && components.length > 0 ? components : undefined,
    };

    set((state) => {
      const nextMessagesRaw = [...state.messages, assistantMessage];
      const containsPRCreated = hasOpenOrMergedPRComponent(assistantMessage);
      const nextMessages = containsPRCreated
        ? markLatestTerraformApprovalGateApproved(nextMessagesRaw)
        : nextMessagesRaw;

      return {
        messages: nextMessages,
        messageCount: state.messageCount + 1,
        isStreaming: false,
        streamingContent: "",
        streamingToolExecutions: [], // Clear after attaching to message
      };
    });

    // Update session in list (it's been modified)
    const { currentSession, sessions } = get();
    if (currentSession) {
      const updatedSession = {
        ...currentSession,
        updated_at: new Date().toISOString(),
      };
      set({
        currentSession: updatedSession,
        sessions: sessions.map((s) => (s.id === currentSession.id ? updatedSession : s)),
      });
    }
  },

  // Connect WebSocket
  connectToSession: (sessionId: string, token: string) => {
    // Skip if already connected to the same session
    const { currentWebSocket, currentSession } = get();
    if (currentWebSocket?.isConnected() && currentSession?.id === sessionId) {
      return;
    }

    // Disconnect existing connection before replacing it
    if (currentWebSocket) {
      currentWebSocket.disconnect();
      set({ currentWebSocket: null });
    }

    set({ wsConnectionState: "connecting" });

    const ws = createChatWebSocket(sessionId, token, {
      onMessage: (data: ChatWebSocketMessage) => {
        const activeSessionId = get().currentSession?.id;
        if (activeSessionId !== sessionId) {
          return;
        }

        const state = get();

        // Handle different message types with switch statement
        switch (data.type) {
          case "token":
            if (data.content) {
              state.appendStreamingContent(data.content);
            }
            break;

          case "complete":
            if (data.message_id && data.content) {
              state.finalizeMessage(
                data.message_id,
                data.content,
                data.components as MessageComponent[] | undefined
              );
            }
            // Note: Don't clear streamingToolExecutions here - let them persist in actionHistory
            // Clearing caused race condition where tools published after 'complete' were lost
            break;

          case "error":
            set({
              error: data.error || "An error occurred",
              isStreaming: false,
              streamingContent: "",
            });
            break;

          case "deployment_phase":
            state.updateDeploymentPhase(data.phase);
            break;

          case "tool_execution":
            // Handle tool execution - add to both streaming display and permanent history
            if (data.tool) {
              processToolExecution(
                data.tool,
                state.streamingToolExecutions,
                state.updateStreamingToolExecution,
                state.addStreamingToolExecution,
                state.addActionHistory
              );
            }
            break;

          case "deployment_result":
            state.setDeploymentResult(data.result);
            state.updateDeploymentPhase(data.result.phase);
            break;

          case "agent_status":
            if (data.phase) {
              state.setAgentStatus(data.phase as AgentStatus);
            }
            break;

          case "deployment_started":
            state.setAgentStatus("applying");
            state.updateDeploymentPhase("applying");
            break;

          case "deployment_progress":
            state.addActionHistory({
              id: Date.now().toString(),
              tool_name: "deployment_progress",
              inputs: { resource: data.current_resource },
              output: data.message,
              status: "success",
              started_at: new Date().toISOString(),
              completed_at: new Date().toISOString(),
            });
            break;

          case "deployment_complete":
            state.setAgentStatus("completed");
            state.updateDeploymentPhase("completed");
            state.setDeploymentResult({
              phase: "completed",
              live_url: Object.values(data.live_urls)[0],
              resources_created: Object.keys(data.live_urls).length,
            });
            break;

          case "deployment_failed":
            state.setAgentStatus("failed");
            state.updateDeploymentPhase("failed");
            set({ error: data.error });
            break;

          case "proposal":
            set({
              currentPlan: {
                id: data.proposal.id,
                session_id: data.proposal.session_id,
                resources: data.proposal.resources,
                total_monthly_cost_usd: data.proposal.total_monthly_cost_usd,
                status: data.proposal.status as
                  | "draft"
                  | "pending"
                  | "accepted"
                  | "deploying"
                  | "deployed"
                  | "failed",
              },
              agentStatus: "planning",
            });
            break;

          case "session_title_update":
            // Update session title in sidebar (real-time after auto-generation)
            if (data.session_id && data.title) {
              state.handleSessionTitleUpdate(data.session_id, data.title);
            }
            break;

          // GitOps / Context Lake events
          case "pr_created":
            state.handlePrCreated(data.pull_request_url, data.pull_request_number);
            break;

          case "pr_merged":
            state.handlePrMerged(data.deployment_url);
            break;

          case "deployment_success":
            state.setDeploymentOutputs(data.outputs, data.next_steps);
            state.setAgentStatus("completed");
            state.updateDeploymentPhase("completed");
            break;

          case "credential_request":
            state.setCredentialRequest({
              provider: data.provider,
              required_fields: data.required_fields,
              message: data.message,
            });
            break;

          case "deployment_error":
            state.setAgentStatus("failed");
            state.updateDeploymentPhase("failed");
            if (data.recovery) {
              state.setErrorRecovery(data.recovery);
            }
            set({ error: data.error });
            break;

          case "intent_generated":
            // DEPRECATED: intent_generated no longer triggers UI.
            // DecisionGateCard is now triggered by decision_requested event.
            state.setPendingIntent(
              data.intent,
              data.assumptions,
              data.risks,
              data.estimated_cost || null
            );
            break;

          case "preview_ready":
            state.setPreviewReady(
              data.resources_to_create,
              data.changes_summary,
              data.estimated_cost || null
            );
            break;

          case "terraform_generated":
            state.setAgentStatus("validating");
            break;

          // Task Planning events (Agent Interactive UX)
          case "task_plan_generated":
            state.setTaskPlan(data.plan);
            break;

          case "task_step_update":
            state.updateTaskStepStatus(data.step_id, data.status, data.message);
            break;

          // Agent Question events (Agent Interactive UX)
          case "user_question_requested":
            state.setPendingQuestion({
              question_id: data.question_id,
              question: data.question,
              options: data.options,
              allow_freeform: data.allow_freeform ?? true,
            });
            break;

          case "decision_requested":
            state.setPendingDecision({
              decision_id: data.decision_id,
              decision_type: data.decision_type,
              title: data.title,
              description: data.description,
              options: data.options,
              context: data.context || {},
            });
            break;

          // Generative UI events
          case "render_component":
            state.addRenderedComponent({
              id: `gen-${Date.now()}`,
              componentId: data.component_id,
              props: data.props as Record<string, unknown>,
              placement: data.placement,
              timestamp: data.timestamp || new Date().toISOString(),
            });
            break;

          // Tool Approval events (Agent Interactive UX)
          case "tool_approval_required":
            // For now, show as a special question
            state.setPendingQuestion({
              question_id: data.approval_id,
              question: `The agent wants to execute: ${data.tool_name}\n\nReason: ${data.reason || "This action requires approval."}\n\nDo you approve?`,
              options: ["Yes, proceed", "No, cancel"],
              allow_freeform: false,
            });
            break;

          default:
            // Ignore heartbeat and pong messages (handled in WebSocket class)
            break;
        }
      },
      onOpen: () => {
        if (get().currentSession?.id !== sessionId) {
          return;
        }
        set({ wsConnectionState: "connected" });
        // eslint-disable-next-line no-console
        console.log("Connected to chat WebSocket");
      },
      onClose: () => {
        if (get().currentSession?.id !== sessionId) {
          return;
        }
        set({ wsConnectionState: "disconnected" });
        // eslint-disable-next-line no-console
        console.log("Disconnected from chat WebSocket");
      },
      onError: (error) => {
        if (get().currentSession?.id !== sessionId) {
          return;
        }
        set({ wsConnectionState: "reconnecting" });
        console.error("Chat WebSocket error:", error);
      },
    });

    ws.connect();
    set({ currentWebSocket: ws });
  },

  // Disconnect WebSocket
  disconnectFromSession: () => {
    const { currentWebSocket } = get();
    if (currentWebSocket) {
      currentWebSocket.disconnect();
    }
    set({ currentWebSocket: null, wsConnectionState: "disconnected" });
  },

  // Clear error
  clearError: () => {
    set({ error: null });
  },

  // Set selected repositories for deployment
  setSelectedRepositories: (ids: string[]) => {
    set({ selectedRepositoryIds: ids });
  },

  // Set agent status
  setAgentStatus: (status: AgentStatus) => {
    set({ agentStatus: status });
  },

  // Set current deployment plan
  setCurrentPlan: (plan: DeploymentPlan | null) => {
    set({
      currentPlan: plan,
      agentStatus: plan ? "planning" : "idle",
    });
  },

  // Approve deployment plan and trigger Terraform generation (Phase 1 → Phase 2)
  approvePlan: async () => {
    const { currentSession } = get();

    if (!currentSession) {
      set({ error: "No session selected" });
      return;
    }

    set({ agentStatus: "planning", error: null });

    try {
      await chatService.approvePlan(currentSession.id);

      // Clear plan state, agent will publish terraform_generated via WebSocket
      set({
        pendingIntent: null,
        intentAssumptions: [],
        intentRisks: [],
        isStreaming: true,
        streamingContent: "",
      });
    } catch (error) {
      set({
        error: error instanceof Error ? error.message : "Failed to approve plan",
        agentStatus: "failed",
      });
    }
  },

  // Approve and deploy the current plan
  approvePlanForDeployment: async () => {
    const { currentSession, currentPlan } = get();

    if (!currentSession) {
      set({ error: "No session selected" });
      return;
    }

    set({ agentStatus: "applying", error: null });

    try {
      // Use the chatService to approve (will use saved credentials on backend)
      const result = await chatService.approveDeployment(currentSession.id);

      if (currentPlan) {
        set({
          currentPlan: {
            ...currentPlan,
            status: "deploying",
          },
        });
      }

      // eslint-disable-next-line no-console
      console.log("Deployment started:", result.deployment_id);
    } catch (error) {
      const message = error instanceof Error ? error.message : "Failed to approve plan";
      if (message.includes("already been approved and is being deployed")) {
        set({
          error: null,
          agentStatus: "applying",
        });
        return;
      }
      set({
        error: message,
        agentStatus: "failed",
      });
    }
  },

  // Reject plan with feedback
  rejectPlan: async (feedback: string) => {
    const { currentSession, currentPlan } = get();

    if (!currentSession || !currentPlan) {
      set({ error: "No plan to reject" });
      return;
    }

    set({ error: null, agentStatus: "planning" });

    try {
      // Use the chatService to reject
      await chatService.rejectPlan(currentSession.id, feedback);

      // Reset plan to trigger regeneration
      set({
        currentPlan: null,
      });
    } catch (error) {
      set({
        error: error instanceof Error ? error.message : "Failed to reject plan",
        agentStatus: "idle",
      });
    }
  },

  // Add action to history
  addActionHistory: (item: ActionHistoryItem) => {
    set((state) => ({
      actionHistory: [...state.actionHistory, item],
    }));
  },

  // Clear action history
  clearActionHistory: () => {
    set({ actionHistory: [] });
  },

  // Update deployment phase
  updateDeploymentPhase: (phase: DeploymentPhase) => {
    set({
      deploymentPhase: phase,
      // Also update agentStatus to keep them in sync
      agentStatus: phase as AgentStatus,
    });
  },

  // Set deployment result
  setDeploymentResult: (result: DeploymentResult | null) => {
    set({ deploymentResult: result });
  },

  // Add streaming tool execution
  addStreamingToolExecution: (item: ActionHistoryItem) => {
    set((state) => ({
      streamingToolExecutions: [...state.streamingToolExecutions, item],
    }));
  },

  // Update streaming tool execution
  updateStreamingToolExecution: (id: string, updates: Partial<ActionHistoryItem>) => {
    set((state) => ({
      streamingToolExecutions: state.streamingToolExecutions.map((t) =>
        t.id === id ? { ...t, ...updates } : t
      ),
    }));
  },

  // Clear streaming tool executions
  clearStreamingToolExecutions: () => {
    set({ streamingToolExecutions: [] });
  },

  // Handle session title update from WebSocket
  handleSessionTitleUpdate: (sessionId: string, title: string) => {
    set((state) => ({
      sessions: state.sessions.map((s) => (s.id === sessionId ? { ...s, title } : s)),
      currentSession:
        state.currentSession?.id === sessionId
          ? { ...state.currentSession, title }
          : state.currentSession,
    }));
  },

  // GitOps / PR status actions
  setPrStatus: (url: string | null, number: number | null) => {
    set({
      currentPrUrl: url,
      currentPrNumber: number,
      prStatus: url ? "open" : "none",
    });
  },

  clearPrStatus: () => {
    set({
      currentPrUrl: null,
      currentPrNumber: null,
      prStatus: "none",
    });
  },

  handlePrCreated: (url: string, number: number) => {
    set((state) => ({
      currentPrUrl: url,
      currentPrNumber: number,
      prStatus: "open",
      agentStatus: "validating",
      messages: markLatestTerraformApprovalGateApproved(state.messages),
    }));
  },

  handlePrMerged: (deploymentUrl?: string) => {
    set((state) => ({
      prStatus: "merged",
      deploymentResult: deploymentUrl
        ? {
            ...state.deploymentResult,
            phase: "applying",
            live_url: deploymentUrl,
          }
        : state.deploymentResult,
    }));
  },

  // Neo-inspired UX actions
  setDeploymentOutputs: (outputs: Record<string, string>, nextSteps: string[]) => {
    set({
      deploymentOutputs: outputs,
      deploymentNextSteps: nextSteps,
    });
  },

  setCredentialRequest: (request: CredentialRequest | null) => {
    set({ credentialRequest: request });
  },

  setErrorRecovery: (recovery: ErrorRecovery | null) => {
    set({ errorRecovery: recovery });
  },

  setPendingIntent: (
    intent: Record<string, unknown> | null,
    assumptions: string[],
    risks: string[],
    estimatedCost: number | null
  ) => {
    set({
      pendingIntent: intent,
      intentAssumptions: assumptions,
      intentRisks: risks,
      intentEstimatedCost: estimatedCost,
    });
  },

  setPreviewReady: (resources: string[], summary: string, cost: number | null) => {
    set({
      previewResources: resources,
      previewSummary: summary,
      intentEstimatedCost: cost,
    });
  },

  clearIntentAndPreview: () => {
    set({
      pendingIntent: null,
      intentAssumptions: [],
      intentRisks: [],
      intentEstimatedCost: null,
      previewResources: [],
      previewSummary: null,
    });
  },

  // Task Planning actions (Agent Interactive UX)
  setTaskPlan: (plan: TaskPlan | null) => {
    set({ currentTaskPlan: plan });
  },

  updateTaskStepStatus: (stepId: string, status: TaskStep["status"], _message?: string) => {
    set((state) => {
      if (!state.currentTaskPlan) return state;
      return {
        currentTaskPlan: {
          ...state.currentTaskPlan,
          steps: state.currentTaskPlan.steps.map((step) =>
            step.id === stepId ? { ...step, status } : step
          ),
        },
      };
    });
  },

  clearTaskPlan: () => {
    set({ currentTaskPlan: null });
  },

  // Agent Questions actions (Agent Interactive UX)
  setPendingQuestion: (question: AgentQuestion | null) => {
    set({ pendingQuestion: question });
  },

  answerQuestion: async (questionId: string, answer: string) => {
    const { currentSession } = get();
    if (!currentSession) {
      set({ error: "No session selected" });
      return;
    }

    set({ isAnsweringQuestion: true, error: null });

    try {
      await chatService.answerQuestion(currentSession.id, questionId, answer);
      set({ pendingQuestion: null, isAnsweringQuestion: false });
    } catch (error) {
      set({
        error: error instanceof Error ? error.message : "Failed to submit answer",
        isAnsweringQuestion: false,
      });
    }
  },

  clearPendingQuestion: () => {
    set({ pendingQuestion: null, isAnsweringQuestion: false });
  },

  // Decision Gate actions
  setPendingDecision: (decision: PendingDecision | null) => {
    set({ pendingDecision: decision });
  },

  resolveDecision: async (decisionId: string, optionId: string, decisionType: string) => {
    const { currentSession } = get();
    if (!currentSession) {
      set({ error: "No session selected" });
      return;
    }

    set({ isResolvingDecision: true, error: null });

    const clearDecisionState = {
      pendingDecision: null,
      isResolvingDecision: false,
      pendingIntent: null,
      intentAssumptions: [] as string[],
      intentRisks: [] as string[],
    };

    try {
      if (decisionType === "plan_approval" && optionId === "modify") {
        set(clearDecisionState);
        return;
      }

      await chatService.answerQuestion(currentSession.id, decisionId, optionId, decisionType);

      if (decisionType === "plan_approval" && optionId === "approve") {
        set({ ...clearDecisionState, isStreaming: true, streamingContent: "" });
      } else {
        set({ pendingDecision: null, isResolvingDecision: false });
      }
    } catch (error) {
      set({
        error: error instanceof Error ? error.message : "Failed to submit decision",
        isResolvingDecision: false,
      });
    }
  },

  clearPendingDecision: () => {
    set({ pendingDecision: null, isResolvingDecision: false });
  },

  // Generative UI actions
  addRenderedComponent: (component: RenderedComponent) => {
    set((state) => ({
      renderedComponents: [...state.renderedComponents, component],
    }));
  },

  dismissRenderedComponent: (id: string) => {
    set((state) => ({
      renderedComponents: state.renderedComponents.filter((c) => c.id !== id),
    }));
  },

  clearRenderedComponents: () => {
    set({ renderedComponents: [] });
  },
}));
