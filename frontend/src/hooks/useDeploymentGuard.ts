/**
 * useDeploymentGuard hook for preventing navigation during active deployments.
 * Shows browser confirmation when user tries to leave during deployment.
 */

"use client";

import { useEffect, useCallback } from "react";

import { DeploymentPhase } from "@/services/chatWebsocket";

/**
 * Phases that indicate an active deployment is in progress.
 */
const ACTIVE_PHASES: DeploymentPhase[] = ["planning", "validating", "applying", "verifying"];

/**
 * Check if a phase represents an active deployment.
 */
function isActiveDeployment(phase: DeploymentPhase | null): boolean {
  if (!phase) return false;
  return ACTIVE_PHASES.includes(phase);
}

interface UseDeploymentGuardOptions {
  /** Current deployment phase */
  deploymentPhase: DeploymentPhase | null;
  /** Custom warning message */
  message?: string;
  /** Whether the guard is enabled (default: true) */
  enabled?: boolean;
}

/**
 * Hook to warn users before navigating away during active deployment.
 * Listens to beforeunload event to show browser confirmation dialog.
 *
 * @example
 * ```tsx
 * function DeploymentPage() {
 *   const { deploymentPhase } = useChatStore();
 *
 *   useDeploymentGuard({
 *     deploymentPhase,
 *     message: "A deployment is in progress. Are you sure you want to leave?",
 *   });
 *
 *   return <div>...</div>;
 * }
 * ```
 */
export function useDeploymentGuard({
  deploymentPhase,
  message = "A deployment is in progress. Leaving this page may interrupt the process. Are you sure you want to leave?",
  enabled = true,
}: UseDeploymentGuardOptions): {
  isBlocking: boolean;
} {
  const isBlocking = enabled && isActiveDeployment(deploymentPhase);

  const handleBeforeUnload = useCallback(
    (event: BeforeUnloadEvent) => {
      if (isBlocking) {
        // Standard way to show confirmation dialog
        event.preventDefault();
        // For older browsers
        event.returnValue = message;
        return message;
      }
    },
    [isBlocking, message]
  );

  useEffect(() => {
    if (isBlocking) {
      window.addEventListener("beforeunload", handleBeforeUnload);
      return () => {
        window.removeEventListener("beforeunload", handleBeforeUnload);
      };
    }
  }, [isBlocking, handleBeforeUnload]);

  return { isBlocking };
}

/**
 * Hook to check if navigation should be blocked.
 * Can be used with Next.js router events for in-app navigation.
 *
 * @example
 * ```tsx
 * const { shouldBlock, confirmNavigation } = useNavigationBlock({
 *   deploymentPhase,
 * });
 *
 * // In your navigation handler:
 * if (shouldBlock && !confirmNavigation()) {
 *   return; // Block navigation
 * }
 * router.push('/new-page');
 * ```
 */
export function useNavigationBlock({
  deploymentPhase,
  message = "A deployment is in progress. Are you sure you want to leave?",
  enabled = true,
}: UseDeploymentGuardOptions): {
  shouldBlock: boolean;
  confirmNavigation: () => boolean;
} {
  const shouldBlock = enabled && isActiveDeployment(deploymentPhase);

  const confirmNavigation = useCallback((): boolean => {
    if (!shouldBlock) return true;
    return window.confirm(message);
  }, [shouldBlock, message]);

  return { shouldBlock, confirmNavigation };
}

export default useDeploymentGuard;
