"use client";

import { MessageSquare } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useState, useCallback } from "react";

import { ChatInput } from "@/components/chat/ChatInput";
import { ChatMessageList } from "@/components/chat/ChatMessageList";
import { ChatSessionList } from "@/components/chat/ChatSessionList";
import { ChatWelcome } from "@/components/chat/ChatWelcome";
import { ConnectionStatus } from "@/components/chat/ConnectionStatus";
import { CredentialInputCard } from "@/components/chat/CredentialInputCard";
import { DecisionGateCard } from "@/components/chat/DecisionGateCard";
import { DeploymentSuccessCard } from "@/components/chat/DeploymentSuccessCard";
import { ErrorRecoveryCard } from "@/components/chat/ErrorRecoveryCard";
import { GenerativeComponent } from "@/components/chat/generative";
import { PRStatusCard } from "@/components/chat/PRStatusCard";
import { TaskPlanCard } from "@/components/chat/TaskPlanCard";
import { TerraformPreview } from "@/components/chat/TerraformPreview";
import { PageHeader } from "@/components/layout/PageHeader";
import { useDeploymentGuard } from "@/hooks/useDeploymentGuard";
import { chatService } from "@/services/chat";
import { useAuthStore } from "@/stores/authStore";
import { useChatStore } from "@/stores/chatStore";

export default function ChatPage() {
  const router = useRouter();
  const { isAuthenticated, accessToken } = useAuthStore();
  const {
    sessions,
    currentSession,
    messages,
    isLoadingSessions,
    isLoadingMessages,
    isStreaming,
    streamingContent,
    streamingToolExecutions,
    error,
    fetchSessions,
    selectSession,
    connectToSession,
    disconnectFromSession,
    clearError,
    // Deployment state (still used for navigation guard)
    deploymentPhase,
    wsConnectionState,
    // GitOps PR status
    currentPrUrl,
    currentPrNumber,
    prStatus,
    // Neo-inspired UX state
    deploymentOutputs,
    deploymentNextSteps,
    credentialRequest,
    errorRecovery,
    previewResources,
    previewSummary,
    intentEstimatedCost,
    setCredentialRequest,
    setErrorRecovery,
    clearIntentAndPreview,
    approvePlanForDeployment,
    currentTaskPlan,
    // Decision Gate
    pendingDecision,
    isResolvingDecision,
    resolveDecision,
    // Generative UI
    renderedComponents,
    dismissRenderedComponent,
  } = useChatStore();

  const [isMobileSidebarOpen, setIsMobileSidebarOpen] = useState(false);
  const [isSubmittingCredentials, setIsSubmittingCredentials] = useState(false);
  const [isCreatingPR, setIsCreatingPR] = useState(false);

  // Navigation guard during active deployment
  useDeploymentGuard({ deploymentPhase });

  // Handle retry connection
  const handleRetryConnection = useCallback(() => {
    if (currentSession && accessToken) {
      connectToSession(currentSession.id, accessToken);
    }
  }, [currentSession, accessToken, connectToSession]);

  // Handle credential submission
  const handleCredentialSubmit = useCallback(
    async (credentials: Record<string, string>) => {
      if (!currentSession || !credentialRequest) return;
      setIsSubmittingCredentials(true);
      try {
        await chatService.submitCredentials(
          currentSession.id,
          credentialRequest.provider,
          credentials
        );
        setCredentialRequest(null);
      } catch (err) {
        console.error("Failed to submit credentials:", err);
      } finally {
        setIsSubmittingCredentials(false);
      }
    },
    [currentSession, credentialRequest, setCredentialRequest]
  );

  // Handle plan modification request (still used by TerraformPreview)
  const handlePlanModify = useCallback(() => {
    clearIntentAndPreview();
  }, [clearIntentAndPreview]);

  // Handle PR creation from preview
  const handleCreatePR = useCallback(async () => {
    setIsCreatingPR(true);
    try {
      await approvePlanForDeployment();
    } catch (err) {
      console.error("Failed to create PR:", err);
    } finally {
      setIsCreatingPR(false);
    }
  }, [approvePlanForDeployment]);

  // Handle deployment retry
  const handleDeploymentRetry = useCallback(() => {
    setErrorRecovery(null);
    // Retry will happen through chat
  }, [setErrorRecovery]);

  // Auth check
  useEffect(() => {
    if (!isAuthenticated) {
      router.push("/");
    }
  }, [isAuthenticated, router]);

  // Fetch sessions on mount
  useEffect(() => {
    if (isAuthenticated) {
      fetchSessions();
    }
  }, [isAuthenticated, fetchSessions]);

  // Connect WebSocket when session changes
  useEffect(() => {
    if (currentSession && accessToken) {
      connectToSession(currentSession.id, accessToken);
    }

    return () => {
      disconnectFromSession();
    };
  }, [currentSession, accessToken, connectToSession, disconnectFromSession]);

  // Close mobile sidebar when session is selected
  useEffect(() => {
    if (currentSession) {
      setIsMobileSidebarOpen(false);
    }
  }, [currentSession]);

  if (!isAuthenticated) {
    return null;
  }

  return (
    <div className="flex h-[calc(100vh-4rem)] flex-col">
      <PageHeader title="Chat" description="Deploy and manage your infrastructure" />

      {/* Connection Status Banner */}
      <ConnectionStatus state={wsConnectionState} onRetry={handleRetryConnection} />

      {/* Error banner */}
      {error && (
        <div className="mx-4 mb-4 flex items-center justify-between rounded-md bg-red-500/10 px-4 py-2 text-red-500">
          <span>{error}</span>
          <button onClick={clearError} className="text-sm underline">
            Dismiss
          </button>
        </div>
      )}

      <div className="flex flex-1 overflow-hidden">
        {/* Sessions sidebar - Desktop */}
        <div className="hidden w-64 flex-shrink-0 border-r border-gray-200 dark:border-gray-700 lg:block">
          <ChatSessionList
            sessions={sessions}
            currentSessionId={currentSession?.id}
            isLoading={isLoadingSessions}
            onSelectSession={selectSession}
          />
        </div>

        {/* Sessions sidebar - Mobile */}
        {isMobileSidebarOpen && (
          <>
            <div
              className="fixed inset-0 z-40 bg-black/50 lg:hidden"
              onClick={() => setIsMobileSidebarOpen(false)}
            />
            <div className="fixed inset-y-0 left-0 z-50 w-64 bg-white dark:bg-gray-900 lg:hidden">
              <ChatSessionList
                sessions={sessions}
                currentSessionId={currentSession?.id}
                isLoading={isLoadingSessions}
                onSelectSession={selectSession}
                onClose={() => setIsMobileSidebarOpen(false)}
              />
            </div>
          </>
        )}

        {/* Main chat area */}
        <div className="flex flex-1 flex-col overflow-hidden">
          {/* Mobile header with menu button */}
          <div className="flex items-center gap-2 border-b border-gray-200 p-2 dark:border-gray-700 lg:hidden">
            <button
              onClick={() => setIsMobileSidebarOpen(true)}
              className="rounded-md p-2 hover:bg-gray-100 dark:hover:bg-gray-800"
            >
              <MessageSquare className="h-5 w-5" />
            </button>
            <span className="truncate font-medium">{currentSession?.title || "Select a chat"}</span>
          </div>

          {/* Chat content */}
          {currentSession ? (
            <>
              {/* Scrollable chat area with messages and contextual cards */}
              <div className="flex-1 overflow-y-auto">
                <ChatMessageList
                  messages={messages}
                  isLoading={isLoadingMessages}
                  isStreaming={isStreaming}
                  streamingContent={streamingContent}
                  streamingToolExecutions={streamingToolExecutions}
                  renderedComponents={renderedComponents}
                  onDismissComponent={dismissRenderedComponent}
                  ctaCards={
                    <>
                      {/* PR Status Card (GitOps workflow) */}
                      {currentPrUrl && prStatus !== "none" && prStatus !== "closed" && (
                        <div className="mx-4 mt-4">
                          <PRStatusCard
                            prUrl={currentPrUrl}
                            prNumber={currentPrNumber || 0}
                            status={prStatus as "creating" | "open" | "merged" | "closed"}
                          />
                        </div>
                      )}

                      {/* Step-by-step task plan (informational) */}
                      {currentTaskPlan && (
                        <div className="mx-4 mt-4">
                          <TaskPlanCard plan={currentTaskPlan} />
                        </div>
                      )}

                      {/* Generative UI Panel Components */}
                      {renderedComponents.filter((c) => c.placement === "panel").length > 0 && (
                        <div className="mx-4 mt-4 space-y-2">
                          {renderedComponents
                            .filter((c) => c.placement === "panel")
                            .map((component) => (
                              <GenerativeComponent
                                key={component.id}
                                componentId={component.componentId}
                                props={component.props}
                                onDismiss={() => dismissRenderedComponent(component.id)}
                              />
                            ))}
                        </div>
                      )}

                      {/* Neo-inspired UX: Credential Request */}
                      {credentialRequest && (
                        <div className="mx-4 mt-4">
                          <CredentialInputCard
                            provider={credentialRequest.provider}
                            requiredFields={credentialRequest.required_fields}
                            message={credentialRequest.message}
                            onSubmit={handleCredentialSubmit}
                            isSubmitting={isSubmittingCredentials}
                          />
                        </div>
                      )}

                      {/* Unified Decision Gate */}
                      {pendingDecision && (
                        <div className="mx-4 mt-4">
                          <DecisionGateCard
                            decision={pendingDecision}
                            onDecide={resolveDecision}
                            isSubmitting={isResolvingDecision}
                          />
                        </div>
                      )}

                      {/* Neo-inspired UX: Terraform Preview */}
                      {previewResources.length > 0 && (
                        <div className="mx-4 mt-4">
                          <TerraformPreview
                            resources={previewResources}
                            changesSummary={previewSummary || ""}
                            estimatedCost={intentEstimatedCost}
                            onCreatePR={handleCreatePR}
                            onModify={handlePlanModify}
                            isCreating={isCreatingPR}
                          />
                        </div>
                      )}

                      {/* Neo-inspired UX: Error Recovery */}
                      {errorRecovery && (
                        <div className="mx-4 mt-4">
                          <ErrorRecoveryCard
                            error={error || "Deployment failed"}
                            recovery={errorRecovery}
                            onRetry={handleDeploymentRetry}
                          />
                        </div>
                      )}

                      {/* Neo-inspired UX: Deployment Success */}
                      {deploymentOutputs && Object.keys(deploymentOutputs).length > 0 && (
                        <div className="mx-4 mt-4">
                          <DeploymentSuccessCard
                            outputs={deploymentOutputs}
                            nextSteps={deploymentNextSteps}
                          />
                        </div>
                      )}
                    </>
                  }
                />
              </div>

              {/* Input - stays fixed at bottom */}
              <ChatInput disabled={isStreaming} />
            </>
          ) : (
            <ChatWelcome />
          )}
        </div>
      </div>
    </div>
  );
}
