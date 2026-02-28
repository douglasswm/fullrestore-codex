/**
 * Deployment state store using Zustand.
 * T071 [US1] - Manages deployment state and real-time updates.
 */

import { create } from "zustand";

import { api } from "@/services/api";
import {
  createDeploymentWebSocket,
  DeploymentWebSocket,
  WebSocketMessage,
} from "@/services/websocket";

export type DeploymentStatus =
  | "pending"
  | "pending_review"
  | "analyzing"
  | "generating"
  | "provisioning"
  | "live"
  | "completed"
  | "failed"
  | "cancelled"
  | "destroying"
  | "destroyed"
  | "unhealthy"; // Infrastructure live but app not responding

// ============================================================================
// Context Lake UX Types (Phases 1-11)
// ============================================================================

/**
 * AI thought entry for the thought trail.
 */
export interface ThoughtEntry {
  id: string;
  type: "thought" | "tool_call";
  timestamp: string;
  content: string;
  toolName?: string;
  status?: "running" | "success" | "error";
  durationMs?: number;
}

/**
 * Security finding from validation pipeline.
 */
export interface SecurityFinding {
  checkId: string;
  description: string;
  resource: string;
  severity: "CRITICAL" | "HIGH" | "MEDIUM" | "LOW";
}

/**
 * Validation result from security scan.
 */
export interface ValidationResult {
  shouldBlock: boolean;
  hasWarnings: boolean;
  criticalCount: number;
  highCount: number;
  findings: SecurityFinding[];
}

/**
 * Health check result for post-deployment verification.
 */
export interface HealthCheckResult {
  id: string;
  name: string;
  type: "http" | "tcp" | "dns" | "custom";
  status: "pending" | "passing" | "failing" | "timeout";
  latencyMs?: number;
  statusCode?: number;
  errorMessage?: string;
  lastChecked: string;
}

export type HealthStatus = "pending" | "checking" | "healthy" | "unhealthy" | "timeout";

/**
 * GitOps PR status for infrastructure changes.
 */
export interface PRStatus {
  state: "none" | "creating" | "open" | "merged" | "closed";
  prUrl?: string;
  prNumber?: number;
  branchName?: string;
  filesChanged?: number;
  linesAdded?: number;
  linesRemoved?: number;
}

/**
 * Linked PR for GitOps sidebar display.
 */
export interface LinkedPR {
  number: number;
  url: string;
  title: string;
  state: "open" | "merged" | "closed";
  repo: string;
}

/**
 * Provider suggestion for deployment target selection.
 */
export interface ProviderSuggestion {
  provider: string;
  service: string;
  displayName: string;
  reason: string;
  estimatedCost?: string;
  recommended: boolean;
}

/**
 * Credential field for in-conversation collection.
 */
export interface CredentialField {
  key: string;
  label: string;
  type: "text" | "password" | "textarea";
  placeholder?: string;
  helpUrl?: string;
}

/**
 * Credential request for missing/invalid provider credentials.
 */
export interface CredentialRequest {
  isRequesting: boolean;
  provider: string;
  reason: "missing" | "invalid" | "expired";
  requiredFields: CredentialField[];
  existingCredentialHint?: string;
}

/**
 * Live infrastructure output after deployment.
 */
export interface InfrastructureOutput {
  name: string;
  value: string;
  type: "url" | "ip" | "text";
}

export interface DeploymentLog {
  message: string;
  log_type: "stdout" | "stderr" | "system" | "do_build";
  timestamp: string;
  service_name?: string; // For multi-service deployments
}

export type TriggerType = "manual" | "push" | "webhook" | "rollback";

export interface Deployment {
  id: string;
  repository_url: string;
  branch: string;
  provider: string;
  region?: string;
  status: DeploymentStatus;
  live_url?: string;
  error_message?: string;
  created_at: string;
  updated_at?: string;
  deployed_at?: string;
  logs: DeploymentLog[];
  // Auto-deploy fields (FR-036, FR-037)
  auto_deploy_enabled?: boolean;
  commit_sha?: string;
  commit_message?: string;
  triggered_by?: TriggerType;
  version?: number;
  // GitOps fields (T200)
  use_gitops?: boolean;
  gitops_branch?: string;
  pull_request_number?: number;
  pull_request_url?: string;
  pull_request_status?: "open" | "merged" | "closed";
  // Security scan fields (Phase 4)
  security_scan_status?: "passed" | "warning" | "error" | "unavailable";
  security_issues_count?: number;
}

// BYODB (Bring Your Own Database) types
export type ExternalDependencyType = "database" | "cache" | "message_queue" | "storage" | "api";

export interface ExternalDependency {
  name: string;
  dependency_type: ExternalDependencyType;
  env_var_name: string;
  connection_string: string;
  services?: string[]; // Service names that use this dependency (empty = all)
  verify_connection?: boolean;
}

// Per-service deployment tracking for multi-service repos
export interface ServiceDeploymentState {
  taskId: string;
  serviceName: string;
  status: DeploymentStatus;
  logs: DeploymentLog[];
  liveUrl?: string;
  errorMessage?: string;
}

interface DeploymentState {
  // Deployments list
  deployments: Deployment[];
  isLoading: boolean;
  error: string | null;

  // Current deployment being tracked
  currentDeployment: Deployment | null;
  currentWebSocket: DeploymentWebSocket | null;

  // Multi-service deployment tracking
  serviceDeployments: Map<string, ServiceDeploymentState>;
  serviceWebSockets: Map<string, DeploymentWebSocket>;

  // ============================================================================
  // Context Lake UX State (Phases 1-11)
  // ============================================================================

  // AI reasoning and thoughts (Phase 1-3)
  thoughts: ThoughtEntry[];
  aiReasoning: string | null;
  warnings: string[];

  // Validation results (Phase 4)
  validationResult: ValidationResult | null;

  // Cost breakdown (Phase 5)
  costBreakdown: Record<string, number> | null;

  // Live infrastructure outputs (Phase 6)
  infrastructureOutputs: InfrastructureOutput[];

  // Human-in-the-loop rejection workflow (Phase 7)
  rejectionFeedback: string | null;
  isRegenerating: boolean;
  regenerationAttempt: number;

  // GitOps workflow (Phase 8)
  gitOpsEnabled: boolean;
  prStatus: PRStatus | null;
  infraRepoUrl: string | null;
  linkedPRs: LinkedPR[];

  // Application health checks (Phase 9)
  healthChecks: HealthCheckResult[];
  healthStatus: HealthStatus | null;
  healthEndpoint: string;

  // Credential collection (Phase 10)
  credentialRequest: CredentialRequest | null;

  // Provider suggestions (Phase 11)
  providerSuggestions: ProviderSuggestion[] | null;
  selectedProvider: string | null;

  // Actions
  fetchDeployments: () => Promise<void>;
  fetchDeployment: (id: string) => Promise<void>;
  createDeployment: (params: CreateDeploymentParams) => Promise<string>;
  cancelDeployment: (id: string) => Promise<void>;
  deleteDeployment: (id: string) => Promise<void>;

  // Real-time updates
  connectToDeployment: (deploymentId: string, token: string) => void;
  disconnectFromDeployment: () => void;
  addLog: (log: DeploymentLog) => void;
  updateStatus: (status: DeploymentStatus, liveUrl?: string) => void;

  // Multi-service deployment tracking
  connectToServiceDeployment: (serviceName: string, taskId: string, token: string) => void;
  disconnectFromServiceDeployment: (serviceName: string) => void;
  disconnectFromAllServiceDeployments: () => void;
  addServiceLog: (serviceName: string, log: DeploymentLog) => void;
  updateServiceStatus: (
    serviceName: string,
    status: DeploymentStatus,
    liveUrl?: string,
    errorMessage?: string
  ) => void;
  getServiceDeployment: (serviceName: string) => ServiceDeploymentState | undefined;
  clearServiceDeployments: () => void;

  // ============================================================================
  // Context Lake UX Actions (Phases 1-11)
  // ============================================================================

  // AI reasoning and thoughts (Phase 1-3)
  addThought: (thought: ThoughtEntry) => void;
  setAIReasoning: (reasoning: string, warnings: string[]) => void;
  clearThoughts: () => void;

  // Validation results (Phase 4)
  setValidationResult: (result: ValidationResult | null) => void;

  // Cost breakdown (Phase 5)
  setCostBreakdown: (costs: Record<string, number> | null) => void;

  // Live infrastructure outputs (Phase 6)
  setInfrastructureOutputs: (outputs: InfrastructureOutput[]) => void;

  // Human-in-the-loop rejection workflow (Phase 7)
  rejectWithFeedback: (feedback: string, deploymentId: string) => Promise<void>;
  setRegenerating: (isRegenerating: boolean) => void;
  setRegenerationAttempt: (attempt: number) => void;

  // GitOps workflow (Phase 8)
  setGitOpsEnabled: (enabled: boolean) => void;
  setPRStatus: (status: PRStatus | null) => void;
  setInfraRepoUrl: (url: string | null) => void;
  addLinkedPR: (pr: LinkedPR) => void;
  createPR: (deploymentId: string) => Promise<void>;
  mergeAndDeploy: (deploymentId: string) => Promise<void>;

  // Application health checks (Phase 9)
  addHealthCheck: (check: HealthCheckResult) => void;
  updateHealthCheck: (id: string, update: Partial<HealthCheckResult>) => void;
  setHealthStatus: (status: HealthStatus | null) => void;
  setHealthEndpoint: (endpoint: string) => void;
  startHealthChecks: (deploymentId: string) => Promise<void>;

  // Credential collection (Phase 10)
  requestCredentials: (request: CredentialRequest) => void;
  submitCredentials: (provider: string, credentials: Record<string, string>) => Promise<void>;
  clearCredentialRequest: () => void;

  // Provider suggestions (Phase 11)
  setProviderSuggestions: (suggestions: ProviderSuggestion[] | null) => void;
  selectProvider: (provider: string, service: string) => void;
  clearProviderSuggestions: () => void;

  // Clear all Context Lake state
  clearContextLakeState: () => void;
}

interface CreateDeploymentParams {
  repository_url: string;
  branch?: string;
  provider: string;
  provider_credentials?: Record<string, string>; // Optional - uses stored credentials if not provided
  env_values?: Record<string, string>;
  scaling_tier?: string;
  target_repo?: string;
  user_preferences?: string;
}

export const useDeploymentStore = create<DeploymentState>((set, get) => ({
  // Initial state
  deployments: [],
  isLoading: false,
  error: null,
  currentDeployment: null,
  currentWebSocket: null,

  // Multi-service deployment tracking
  serviceDeployments: new Map<string, ServiceDeploymentState>(),
  serviceWebSockets: new Map<string, DeploymentWebSocket>(),

  // Context Lake UX state (Phases 1-11)
  thoughts: [],
  aiReasoning: null,
  warnings: [],
  validationResult: null,
  costBreakdown: null,
  infrastructureOutputs: [],
  rejectionFeedback: null,
  isRegenerating: false,
  regenerationAttempt: 1,
  gitOpsEnabled: false,
  prStatus: null,
  infraRepoUrl: null,
  linkedPRs: [],
  healthChecks: [],
  healthStatus: null,
  healthEndpoint: "/health",
  credentialRequest: null,
  providerSuggestions: null,
  selectedProvider: null,

  // Fetch all deployments
  fetchDeployments: async () => {
    set({ isLoading: true, error: null });

    try {
      const deployments = await api.get<Deployment[]>("/api/deployments");
      set({ deployments, isLoading: false });
    } catch (error) {
      set({
        error: error instanceof Error ? error.message : "Failed to fetch deployments",
        isLoading: false,
      });
    }
  },

  // Fetch single deployment
  fetchDeployment: async (id: string) => {
    set({ isLoading: true, error: null });

    try {
      const deployment = await api.get<Deployment>(`/api/deployments/${id}`);

      // Fetch logs
      const logsResponse = await api.get<{ logs: DeploymentLog[] }>(`/api/deployments/${id}/logs`);

      set({
        currentDeployment: { ...deployment, logs: logsResponse.logs },
        isLoading: false,
      });
    } catch (error) {
      set({
        error: error instanceof Error ? error.message : "Failed to fetch deployment",
        isLoading: false,
      });
    }
  },

  // Create new deployment
  createDeployment: async (params: CreateDeploymentParams) => {
    set({ isLoading: true, error: null });

    try {
      const response = await api.post<{ task_id: string; status: string }>(
        "/api/deployments",
        params
      );

      // Create initial deployment object
      const newDeployment: Deployment = {
        id: response.task_id,
        repository_url: params.repository_url,
        branch: params.branch || "main",
        provider: params.provider,
        status: "pending",
        created_at: new Date().toISOString(),
        logs: [],
      };

      set((state) => ({
        deployments: [newDeployment, ...state.deployments],
        currentDeployment: newDeployment,
        isLoading: false,
      }));

      return response.task_id;
    } catch (error) {
      set({
        error: error instanceof Error ? error.message : "Failed to create deployment",
        isLoading: false,
      });
      throw error;
    }
  },

  // Cancel deployment
  cancelDeployment: async (id: string) => {
    try {
      await api.post(`/api/deployments/${id}/cancel`);

      set((state) => ({
        deployments: state.deployments.map((d) =>
          d.id === id ? { ...d, status: "cancelled" as DeploymentStatus } : d
        ),
        currentDeployment:
          state.currentDeployment?.id === id
            ? { ...state.currentDeployment, status: "cancelled" as DeploymentStatus }
            : state.currentDeployment,
      }));
    } catch (error) {
      set({
        error: error instanceof Error ? error.message : "Failed to cancel deployment",
      });
    }
  },

  // Delete/teardown deployment
  deleteDeployment: async (id: string) => {
    try {
      await api.delete(`/api/deployments/${id}`);

      set((state) => ({
        deployments: state.deployments.filter((d) => d.id !== id),
        currentDeployment: state.currentDeployment?.id === id ? null : state.currentDeployment,
      }));
    } catch (error) {
      set({
        error: error instanceof Error ? error.message : "Failed to delete deployment",
      });
    }
  },

  // Connect to deployment WebSocket
  connectToDeployment: (deploymentId: string, token: string) => {
    // Disconnect existing connection
    get().disconnectFromDeployment();

    const ws = createDeploymentWebSocket(deploymentId, token, {
      onMessage: (data: WebSocketMessage) => {
        const state = get();

        if (data.type === "log" && data.line) {
          state.addLog({
            message: data.line,
            log_type: data.log_type || "system",
            timestamp: data.timestamp || new Date().toISOString(),
            service_name: data.service_name,
          });
        } else if (data.type === "status_update" && data.status) {
          state.updateStatus(data.status as DeploymentStatus);
        } else if (data.type === "completed") {
          state.updateStatus("live", data.live_url);

          // Extract Context Lake data from completion event
          const completedData = data as WebSocketMessage & {
            reasoning?: string;
            warnings?: string[];
            cost_breakdown?: Record<string, number>;
            outputs?: Array<{ name: string; value: string; type: "url" | "ip" | "text" }>;
            validation_result?: {
              should_block: boolean;
              has_warnings: boolean;
              critical_count: number;
              high_count: number;
              findings: Array<{
                check_id: string;
                description: string;
                resource: string;
                severity: "CRITICAL" | "HIGH" | "MEDIUM" | "LOW";
              }>;
            };
          };

          if (completedData.reasoning) {
            set({ aiReasoning: completedData.reasoning, warnings: completedData.warnings || [] });
          }
          if (completedData.cost_breakdown) {
            set({ costBreakdown: completedData.cost_breakdown });
          }
          if (completedData.outputs) {
            set({ infrastructureOutputs: completedData.outputs });
          }
          if (completedData.validation_result) {
            set({
              validationResult: {
                shouldBlock: completedData.validation_result.should_block,
                hasWarnings: completedData.validation_result.has_warnings,
                criticalCount: completedData.validation_result.critical_count,
                highCount: completedData.validation_result.high_count,
                findings: completedData.validation_result.findings.map((f) => ({
                  checkId: f.check_id,
                  description: f.description,
                  resource: f.resource,
                  severity: f.severity,
                })),
              },
            });
          }
          // Mark regeneration as complete if it was in progress
          if (state.isRegenerating) {
            set({ isRegenerating: false });
          }
        } else if (data.type === "failed") {
          state.updateStatus("failed");
          if (data.error) {
            set((s) => ({
              currentDeployment: s.currentDeployment
                ? { ...s.currentDeployment, error_message: data.error }
                : null,
            }));
          }
          // Mark regeneration as failed if it was in progress
          if (state.isRegenerating) {
            set({ isRegenerating: false });
          }
        } else if (data.type === "agent_status") {
          // Map agent_status events to thoughts (Phase 1)
          const agentData = data as WebSocketMessage & {
            thought?: string;
            tool_name?: string;
            tool_status?: "running" | "success" | "error";
            duration_ms?: number;
          };

          if (agentData.thought || agentData.tool_name) {
            const thought: ThoughtEntry = {
              id: `thought-${Date.now()}-${Math.random().toString(36).substr(2, 9)}`,
              type: agentData.tool_name ? "tool_call" : "thought",
              timestamp: data.timestamp || new Date().toISOString(),
              content: agentData.thought || `Executing ${agentData.tool_name}`,
              toolName: agentData.tool_name,
              status: agentData.tool_status,
              durationMs: agentData.duration_ms,
            };
            state.addThought(thought);
          }
        } else if (data.type === "health_check") {
          // Handle health check events (Phase 9)
          const healthData = data as WebSocketMessage & {
            status: "started" | "checking" | "healthy" | "unhealthy" | "timeout";
            attempt?: number;
            latency_ms?: number;
            status_code?: number;
            error?: string;
          };

          // Update overall health status
          if (healthData.status === "healthy") {
            set({ healthStatus: "healthy" });
          } else if (healthData.status === "unhealthy" || healthData.status === "timeout") {
            set({ healthStatus: healthData.status });
          } else if (healthData.status === "checking") {
            set({ healthStatus: "checking" });
          }

          // Add health check result
          if (healthData.status !== "started") {
            const checkResult: HealthCheckResult = {
              id: `check-${Date.now()}`,
              name: "HTTP Health",
              type: "http",
              status:
                healthData.status === "healthy"
                  ? "passing"
                  : healthData.status === "timeout"
                    ? "timeout"
                    : "failing",
              latencyMs: healthData.latency_ms,
              statusCode: healthData.status_code,
              errorMessage: healthData.error,
              lastChecked: data.timestamp || new Date().toISOString(),
            };
            state.addHealthCheck(checkResult);
          }
        } else if (data.type === "credential_required") {
          // Handle credential request events (Phase 10)
          const credData = data as WebSocketMessage & {
            provider: string;
            reason: "missing" | "invalid" | "expired";
            required_fields: Array<{
              key: string;
              label: string;
              type: "text" | "password" | "textarea";
              placeholder?: string;
              help_url?: string;
            }>;
            existing_hint?: string;
          };

          set({
            credentialRequest: {
              isRequesting: true,
              provider: credData.provider,
              reason: credData.reason,
              requiredFields: credData.required_fields.map((f) => ({
                key: f.key,
                label: f.label,
                type: f.type,
                placeholder: f.placeholder,
                helpUrl: f.help_url,
              })),
              existingCredentialHint: credData.existing_hint,
            },
          });
        } else if (data.type === "provider_suggestions") {
          // Handle provider suggestion events (Phase 11)
          const suggestionsData = data as WebSocketMessage & {
            suggestions: Array<{
              provider: string;
              service: string;
              display_name: string;
              reason: string;
              estimated_cost?: string;
              recommended: boolean;
            }>;
          };

          set({
            providerSuggestions: suggestionsData.suggestions.map((s) => ({
              provider: s.provider,
              service: s.service,
              displayName: s.display_name,
              reason: s.reason,
              estimatedCost: s.estimated_cost,
              recommended: s.recommended,
            })),
          });
        }
      },
      onOpen: () => {
        // eslint-disable-next-line no-console
        console.log("Connected to deployment WebSocket");
      },
      onClose: () => {
        // eslint-disable-next-line no-console
        console.log("Disconnected from deployment WebSocket");
      },
      onError: (error) => {
        console.error("WebSocket error:", error);
      },
    });

    ws.connect();
    set({ currentWebSocket: ws });
  },

  // Disconnect from WebSocket
  disconnectFromDeployment: () => {
    const { currentWebSocket } = get();
    if (currentWebSocket) {
      currentWebSocket.disconnect();
      set({ currentWebSocket: null });
    }
  },

  // Add log to current deployment
  addLog: (log: DeploymentLog) => {
    set((state) => {
      if (!state.currentDeployment) return state;

      return {
        currentDeployment: {
          ...state.currentDeployment,
          logs: [...state.currentDeployment.logs, log],
        },
      };
    });
  },

  // Update deployment status
  updateStatus: (status: DeploymentStatus, liveUrl?: string) => {
    set((state) => {
      if (!state.currentDeployment) return state;

      const updatedDeployment = {
        ...state.currentDeployment,
        status,
        ...(liveUrl && { live_url: liveUrl }),
        updated_at: new Date().toISOString(),
      };

      return {
        currentDeployment: updatedDeployment,
        deployments: state.deployments.map((d) =>
          d.id === updatedDeployment.id ? updatedDeployment : d
        ),
      };
    });
  },

  // Multi-service deployment tracking
  connectToServiceDeployment: (serviceName: string, taskId: string, token: string) => {
    const state = get();

    // Disconnect existing WebSocket for this service if any
    const existingWs = state.serviceWebSockets.get(serviceName);
    if (existingWs) {
      existingWs.disconnect();
    }

    // Initialize service deployment state
    const newServiceDeployments = new Map(state.serviceDeployments);
    newServiceDeployments.set(serviceName, {
      taskId,
      serviceName,
      status: "pending",
      logs: [],
    });

    const ws = createDeploymentWebSocket(taskId, token, {
      onMessage: (data: WebSocketMessage) => {
        const currentState = get();

        if (data.type === "log" && data.line) {
          currentState.addServiceLog(serviceName, {
            message: data.line,
            log_type: data.log_type || "system",
            timestamp: data.timestamp || new Date().toISOString(),
            service_name: serviceName,
          });
        } else if (data.type === "status_update" && data.status) {
          currentState.updateServiceStatus(serviceName, data.status as DeploymentStatus);
        } else if (data.type === "completed") {
          currentState.updateServiceStatus(serviceName, "live", data.live_url);
        } else if (data.type === "failed") {
          currentState.updateServiceStatus(serviceName, "failed", undefined, data.error);
        }
      },
      onOpen: () => {
        // eslint-disable-next-line no-console
        console.log(`Connected to service deployment WebSocket: ${serviceName}`);
      },
      onClose: () => {
        // eslint-disable-next-line no-console
        console.log(`Disconnected from service deployment WebSocket: ${serviceName}`);
      },
      onError: (error) => {
        console.error(`WebSocket error for service ${serviceName}:`, error);
      },
    });

    ws.connect();

    const newServiceWebSockets = new Map(state.serviceWebSockets);
    newServiceWebSockets.set(serviceName, ws);

    set({
      serviceDeployments: newServiceDeployments,
      serviceWebSockets: newServiceWebSockets,
    });
  },

  disconnectFromServiceDeployment: (serviceName: string) => {
    const state = get();
    const ws = state.serviceWebSockets.get(serviceName);
    if (ws) {
      ws.disconnect();
      const newServiceWebSockets = new Map(state.serviceWebSockets);
      newServiceWebSockets.delete(serviceName);
      set({ serviceWebSockets: newServiceWebSockets });
    }
  },

  disconnectFromAllServiceDeployments: () => {
    const { serviceWebSockets } = get();
    serviceWebSockets.forEach((ws) => ws.disconnect());
    set({
      serviceWebSockets: new Map(),
    });
  },

  addServiceLog: (serviceName: string, log: DeploymentLog) => {
    set((state) => {
      const serviceState = state.serviceDeployments.get(serviceName);
      if (!serviceState) return state;

      const newServiceDeployments = new Map(state.serviceDeployments);
      newServiceDeployments.set(serviceName, {
        ...serviceState,
        logs: [...serviceState.logs, log],
      });

      return { serviceDeployments: newServiceDeployments };
    });
  },

  updateServiceStatus: (
    serviceName: string,
    status: DeploymentStatus,
    liveUrl?: string,
    errorMessage?: string
  ) => {
    set((state) => {
      const serviceState = state.serviceDeployments.get(serviceName);
      if (!serviceState) return state;

      const newServiceDeployments = new Map(state.serviceDeployments);
      newServiceDeployments.set(serviceName, {
        ...serviceState,
        status,
        ...(liveUrl && { liveUrl }),
        ...(errorMessage && { errorMessage }),
      });

      return { serviceDeployments: newServiceDeployments };
    });
  },

  getServiceDeployment: (serviceName: string) => {
    return get().serviceDeployments.get(serviceName);
  },

  clearServiceDeployments: () => {
    const { serviceWebSockets } = get();
    serviceWebSockets.forEach((ws) => ws.disconnect());
    set({
      serviceDeployments: new Map(),
      serviceWebSockets: new Map(),
    });
  },

  // ============================================================================
  // Context Lake UX Actions (Phases 1-11)
  // ============================================================================

  // AI reasoning and thoughts (Phase 1-3)
  addThought: (thought) => set((state) => ({ thoughts: [...state.thoughts, thought] })),

  setAIReasoning: (reasoning, warnings) => set({ aiReasoning: reasoning, warnings }),

  clearThoughts: () => set({ thoughts: [], aiReasoning: null, warnings: [] }),

  // Validation results (Phase 4)
  setValidationResult: (result) => set({ validationResult: result }),

  // Cost breakdown (Phase 5)
  setCostBreakdown: (costs) => set({ costBreakdown: costs }),

  // Live infrastructure outputs (Phase 6)
  setInfrastructureOutputs: (outputs) => set({ infrastructureOutputs: outputs }),

  // Human-in-the-loop rejection workflow (Phase 7)
  rejectWithFeedback: async (feedback, deploymentId) => {
    set({ rejectionFeedback: feedback, isRegenerating: true });
    try {
      await api.post(`/api/deployments/${deploymentId}/reject`, { feedback });
      set((state) => ({
        regenerationAttempt: state.regenerationAttempt + 1,
        // Clear previous state for regeneration
        thoughts: [],
        aiReasoning: null,
        warnings: [],
        validationResult: null,
        costBreakdown: null,
      }));
    } catch (error) {
      set({
        error: error instanceof Error ? error.message : "Failed to submit feedback",
        isRegenerating: false,
      });
      throw error;
    }
  },

  setRegenerating: (isRegenerating) => set({ isRegenerating }),

  setRegenerationAttempt: (attempt) => set({ regenerationAttempt: attempt }),

  // GitOps workflow (Phase 8)
  setGitOpsEnabled: (enabled) => set({ gitOpsEnabled: enabled }),

  setPRStatus: (status) => set({ prStatus: status }),

  setInfraRepoUrl: (url) => set({ infraRepoUrl: url }),

  addLinkedPR: (pr) => set((state) => ({ linkedPRs: [...state.linkedPRs, pr] })),

  createPR: async (deploymentId) => {
    set({ prStatus: { state: "creating" } });
    try {
      const response = await api.post<{
        pr_url: string;
        pr_number: number;
        branch_name: string;
        files_changed: number;
        lines_added: number;
        lines_removed: number;
      }>(`/api/deployments/${deploymentId}/pr`);

      set({
        prStatus: {
          state: "open",
          prUrl: response.pr_url,
          prNumber: response.pr_number,
          branchName: response.branch_name,
          filesChanged: response.files_changed,
          linesAdded: response.lines_added,
          linesRemoved: response.lines_removed,
        },
      });
    } catch (error) {
      set({
        prStatus: { state: "none" },
        error: error instanceof Error ? error.message : "Failed to create PR",
      });
      throw error;
    }
  },

  mergeAndDeploy: async (deploymentId) => {
    try {
      await api.post(`/api/deployments/${deploymentId}/merge`);
      set((state) => ({
        prStatus: state.prStatus ? { ...state.prStatus, state: "merged" } : null,
      }));
    } catch (error) {
      set({
        error: error instanceof Error ? error.message : "Failed to merge and deploy",
      });
      throw error;
    }
  },

  // Application health checks (Phase 9)
  addHealthCheck: (check) => set((state) => ({ healthChecks: [...state.healthChecks, check] })),

  updateHealthCheck: (id, update) =>
    set((state) => ({
      healthChecks: state.healthChecks.map((check) =>
        check.id === id ? { ...check, ...update } : check
      ),
    })),

  setHealthStatus: (status) => set({ healthStatus: status }),

  setHealthEndpoint: (endpoint) => set({ healthEndpoint: endpoint }),

  startHealthChecks: async (deploymentId) => {
    set({ healthStatus: "checking", healthChecks: [] });
    try {
      await api.post(`/api/deployments/${deploymentId}/health-check`);
      // Health check results will come through WebSocket
    } catch (error) {
      set({
        healthStatus: "unhealthy",
        error: error instanceof Error ? error.message : "Failed to start health checks",
      });
    }
  },

  // Credential collection (Phase 10)
  requestCredentials: (request) => set({ credentialRequest: request }),

  submitCredentials: async (provider, credentials) => {
    try {
      await api.post(`/api/providers/${provider}/credentials`, credentials);
      set({ credentialRequest: null });
    } catch (error) {
      set({
        error: error instanceof Error ? error.message : "Failed to submit credentials",
      });
      throw error;
    }
  },

  clearCredentialRequest: () => set({ credentialRequest: null }),

  // Provider suggestions (Phase 11)
  setProviderSuggestions: (suggestions) => set({ providerSuggestions: suggestions }),

  selectProvider: (provider, service) =>
    set({
      selectedProvider: `${provider}:${service}`,
      providerSuggestions: null,
    }),

  clearProviderSuggestions: () => set({ providerSuggestions: null, selectedProvider: null }),

  // Clear all Context Lake state
  clearContextLakeState: () =>
    set({
      thoughts: [],
      aiReasoning: null,
      warnings: [],
      validationResult: null,
      costBreakdown: null,
      infrastructureOutputs: [],
      rejectionFeedback: null,
      isRegenerating: false,
      regenerationAttempt: 1,
      gitOpsEnabled: false,
      prStatus: null,
      infraRepoUrl: null,
      linkedPRs: [],
      healthChecks: [],
      healthStatus: null,
      healthEndpoint: "/health",
      credentialRequest: null,
      providerSuggestions: null,
      selectedProvider: null,
    }),
}));
