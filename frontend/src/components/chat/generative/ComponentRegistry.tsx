"use client";

import { ComponentType } from "react";

import { GenerativeCostBreakdown } from "./GenerativeCostBreakdown";
import { GenerativeDeploymentDetail } from "./GenerativeDeploymentDetail";
import { GenerativeDeploymentList } from "./GenerativeDeploymentList";
import { GenerativeDriftAlert } from "./GenerativeDriftAlert";
import { GenerativeInfraOverview } from "./GenerativeInfraOverview";
import { GenerativeProviderStatus } from "./GenerativeProviderStatus";
import { GenerativeRepoList } from "./GenerativeRepoList";

/**
 * Registry of generative UI components that can be dynamically rendered
 * by the AI orchestrator via render_component WebSocket events.
 *
 * Each key maps to a React component that accepts props from the backend.
 * To add a new generative component:
 * 1. Create the component in this directory
 * 2. Add an entry to COMPONENT_REGISTRY
 * 3. Add the component_id to VALID_COMPONENTS in orchestrator_agent.py
 */
// eslint-disable-next-line @typescript-eslint/no-explicit-any
export const COMPONENT_REGISTRY: Record<string, ComponentType<any>> = {
  "deployment-list": GenerativeDeploymentList,
  "deployment-detail": GenerativeDeploymentDetail,
  "infra-overview": GenerativeInfraOverview,
  "cost-breakdown": GenerativeCostBreakdown,
  "provider-status": GenerativeProviderStatus,
  "repo-list": GenerativeRepoList,
  "drift-alert": GenerativeDriftAlert,
};

/**
 * Rendered component instance stored in chat state.
 */
export interface RenderedComponent {
  id: string;
  componentId: string;
  props: Record<string, unknown>;
  placement: "inline" | "panel";
  timestamp: string;
}

interface GenerativeComponentProps {
  componentId: string;
  props: Record<string, unknown>;
  onDismiss?: () => void;
}

/**
 * Renders a generative component by looking it up in the registry.
 * Shows a warning fallback if the component_id is not found.
 */
export function GenerativeComponent({ componentId, props, onDismiss }: GenerativeComponentProps) {
  const Component = COMPONENT_REGISTRY[componentId];

  if (!Component) {
    return (
      <div className="border border-dashed border-yellow-300 bg-yellow-50 p-3 text-sm text-yellow-700 dark:border-yellow-700 dark:bg-yellow-950 dark:text-yellow-400">
        Unknown component: {componentId}
      </div>
    );
  }

  return (
    <div className="group relative my-2 overflow-hidden">
      {onDismiss && (
        <button
          onClick={onDismiss}
          className="absolute right-2 top-2 z-10 hidden rounded bg-gray-200/80 px-1.5 py-0.5 text-xs text-gray-600 hover:bg-gray-300 group-hover:block dark:bg-gray-700/80 dark:text-gray-300 dark:hover:bg-gray-600"
        >
          Dismiss
        </button>
      )}
      <Component {...props} />
    </div>
  );
}
