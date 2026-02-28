"use client";

import hljs from "highlight.js";
import DOMPurify from "isomorphic-dompurify";
import {
  AlertTriangle,
  Check,
  CheckCircle,
  ChevronDown,
  ChevronRight,
  DollarSign,
  ExternalLink,
  FileCode,
  GitPullRequest,
  Lightbulb,
  Loader2,
  Server,
} from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import {
  ApprovalGateComponent,
  FileChangesComponent,
  MessageComponent,
  PlanSummaryComponent,
  PRCreatedComponent,
  ResourcePreviewComponent,
  ThoughtTrailComponent,
} from "@/services/chat";
import { useChatStore } from "@/stores/chatStore";

/**
 * Plan Summary Card - Shows provider, resource count, cost estimate
 */
function PlanSummaryCard({ component }: { component: PlanSummaryComponent }) {
  return (
    <Card className="border-blue-200 bg-blue-50 !p-4 dark:border-blue-800 dark:bg-blue-950">
      <div className="flex items-center gap-2">
        <Server className="h-5 w-5 text-blue-600" />
        <span className="font-semibold text-gray-900 dark:text-gray-100">Infrastructure Plan</span>
      </div>

      <div className="mt-3 grid grid-cols-3 gap-4 text-sm">
        <div>
          <span className="text-gray-500 dark:text-gray-400">Provider</span>
          <p className="font-medium capitalize text-gray-900 dark:text-gray-100">
            {component.provider}
          </p>
        </div>
        <div>
          <span className="text-gray-500 dark:text-gray-400">Resources</span>
          <p className="font-medium text-gray-900 dark:text-gray-100">{component.resource_count}</p>
        </div>
        <div>
          <span className="text-gray-500 dark:text-gray-400">Est. Cost</span>
          <p className="font-medium text-gray-900 dark:text-gray-100">
            ${(component.estimated_cost?.monthly ?? 0).toFixed(2)}/mo
          </p>
        </div>
      </div>

      {component.warnings && component.warnings.length > 0 && (
        <div className="mt-3 rounded bg-amber-100 p-2 dark:bg-amber-900/30">
          <div className="flex items-center gap-1 text-sm font-medium text-amber-700 dark:text-amber-300">
            <AlertTriangle className="h-4 w-4" />
            Warnings
          </div>
          <ul className="mt-1 list-inside list-disc text-xs text-amber-600 dark:text-amber-400">
            {component.warnings.map((warning, i) => (
              <li key={i}>{warning}</li>
            ))}
          </ul>
        </div>
      )}
    </Card>
  );
}

/**
 * File Changes Card - Shows Terraform file changes with syntax highlighting
 * Note: dangerouslySetInnerHTML is used for syntax-highlighted code from our backend.
 * This is the same pattern used in ChatMessage.tsx for code blocks.
 */
function FileChangesCard({ component }: { component: FileChangesComponent }) {
  const [expandedFiles, setExpandedFiles] = useState<Set<string>>(new Set());

  const toggleFile = (path: string) => {
    setExpandedFiles((prev) => {
      const next = new Set(prev);
      if (next.has(path)) {
        next.delete(path);
      } else {
        next.add(path);
      }
      return next;
    });
  };

  const highlightCode = (code: string, language: string = "hcl") => {
    try {
      let highlighted: string;
      if (hljs.getLanguage(language)) {
        highlighted = hljs.highlight(code, { language }).value;
      } else {
        highlighted = hljs.highlightAuto(code).value;
      }
      return DOMPurify.sanitize(highlighted);
    } catch {
      return DOMPurify.sanitize(code);
    }
  };

  return (
    <Card className="border-green-200 bg-green-50 !p-4 dark:border-green-800 dark:bg-green-950">
      <div className="flex items-center gap-2">
        <FileCode className="h-5 w-5 text-green-600" />
        <span className="font-semibold text-gray-900 dark:text-gray-100">Terraform Files</span>
        <span className="text-sm text-gray-500">({component.files.length} files)</span>
      </div>

      <div className="mt-3 space-y-2">
        {component.files.map((file) => {
          const isExpanded = expandedFiles.has(file.path);
          return (
            <div
              key={file.path}
              className="overflow-hidden rounded border border-green-200 dark:border-green-800"
            >
              <button
                onClick={() => toggleFile(file.path)}
                className="flex w-full items-center gap-2 bg-green-100 px-3 py-2 text-left font-mono text-sm hover:bg-green-200 dark:bg-green-900/50 dark:hover:bg-green-900"
              >
                {isExpanded ? (
                  <ChevronDown className="h-4 w-4 text-green-600" />
                ) : (
                  <ChevronRight className="h-4 w-4 text-green-600" />
                )}
                <span className="text-green-700 dark:text-green-300">{file.path}</span>
                {file.change_type === "added" && (
                  <span className="ml-auto rounded bg-green-600 px-1.5 py-0.5 text-xs text-white">
                    new
                  </span>
                )}
              </button>
              {isExpanded && (
                <pre className="max-h-80 overflow-auto bg-gray-900 p-3 text-xs text-gray-100">
                  <code
                    dangerouslySetInnerHTML={{
                      __html: highlightCode(file.content, file.language || "hcl"),
                    }}
                  />
                </pre>
              )}
            </div>
          );
        })}
      </div>

      {component.total_lines && (
        <p className="mt-2 text-xs text-gray-500 dark:text-gray-400">
          {component.total_lines} total lines
        </p>
      )}
    </Card>
  );
}

/**
 * Resource Preview Card - Shows resources to be created
 */
function ResourcePreviewCard({ component }: { component: ResourcePreviewComponent }) {
  return (
    <Card className="border-purple-200 bg-purple-50 !p-4 dark:border-purple-800 dark:bg-purple-950">
      <div className="flex items-center gap-2">
        <Server className="h-5 w-5 text-purple-600" />
        <span className="font-semibold text-gray-900 dark:text-gray-100">Resources to Create</span>
      </div>

      <div className="mt-3 space-y-2">
        {component.resources.map((resource, i) => (
          <div
            key={i}
            className="flex items-center justify-between rounded bg-purple-100 px-3 py-2 dark:bg-purple-900/30"
          >
            <div className="flex items-center gap-2">
              <CheckCircle className="h-4 w-4 text-green-500" />
              <span className="font-mono text-sm text-gray-900 dark:text-gray-100">
                {resource.type}.{resource.name}
              </span>
            </div>
            {resource.estimated_cost !== undefined && (
              <span className="text-xs text-gray-500">
                ${resource.estimated_cost.toFixed(2)}/mo
              </span>
            )}
          </div>
        ))}
      </div>

      {component.total_cost !== undefined && (
        <div className="mt-3 flex items-center gap-2 border-t border-purple-200 pt-3 dark:border-purple-700">
          <DollarSign className="h-4 w-4 text-purple-600" />
          <span className="text-sm font-medium text-gray-900 dark:text-gray-100">
            Total: ${component.total_cost.toFixed(2)}/month
          </span>
        </div>
      )}
    </Card>
  );
}

/**
 * Approval Gate Card - CTA for plan/terraform approval transitions
 */
function ApprovalGateCard({ component }: { component: ApprovalGateComponent }) {
  const approvePlan = useChatStore((state) => state.approvePlan);
  const approvePlanForDeployment = useChatStore((state) => state.approvePlanForDeployment);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const gateType = component.gate_type || "terraform";
  const isTerraformGate = gateType === "terraform";
  const isPending = component.status === "pending";
  const isApproved = component.status === "approved";
  const actionLabel = isTerraformGate ? "Create Pull Request" : "Approve & Generate Terraform";
  const title = isTerraformGate ? "Ready for Pull Request" : "Ready for Terraform Generation";
  const description = isTerraformGate
    ? "Approve to create a deployment pull request for this repository."
    : "Approve to proceed with Terraform generation for this deployment plan.";
  const cardClass = isPending
    ? "border-amber-200 bg-amber-50 dark:border-amber-800 dark:bg-amber-950"
    : "border-green-200 bg-green-50 dark:border-green-800 dark:bg-green-950";
  const statusLabel = isTerraformGate
    ? isApproved
      ? "Pull request approval completed."
      : component.status
    : component.status;

  const handleApprove = async () => {
    setIsSubmitting(true);
    try {
      if (isTerraformGate) {
        await approvePlanForDeployment();
      } else {
        await approvePlan();
      }
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <Card className={`${cardClass} !p-4`}>
      <div className="flex items-center gap-2">
        <GitPullRequest className={`h-5 w-5 ${isPending ? "text-amber-600" : "text-green-600"}`} />
        <span className="font-semibold text-gray-900 dark:text-gray-100">{title}</span>
      </div>
      <p className="mt-1 text-sm text-gray-600 dark:text-gray-400">{description}</p>

      {isPending ? (
        <>
          <div className="mt-3">
            <Button onClick={handleApprove} disabled={isSubmitting} variant="primary">
              {isSubmitting ? (
                <>
                  <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                  Processing...
                </>
              ) : (
                actionLabel
              )}
            </Button>
          </div>
          <p className="mt-2 text-xs text-gray-500 dark:text-gray-400">
            Need changes? Reply in chat with what to modify.
          </p>
        </>
      ) : (
        <p className="mt-3 text-sm font-medium text-gray-700 dark:text-gray-300">
          Status: {statusLabel}
        </p>
      )}
    </Card>
  );
}

/**
 * PR Created Card - Shows pull request link and status
 */
function PRCreatedCard({ component }: { component: PRCreatedComponent }) {
  const statusConfig = {
    pending_review: {
      icon: <GitPullRequest className="h-5 w-5 text-green-600" />,
      title: "Pull Request Created",
      description: "Review and merge to deploy your infrastructure.",
      bgColor: "bg-green-50 dark:bg-green-950",
      borderColor: "border-green-200 dark:border-green-800",
    },
    merged: {
      icon: <Check className="h-5 w-5 text-purple-600" />,
      title: "Pull Request Merged",
      description: "Infrastructure is being deployed.",
      bgColor: "bg-purple-50 dark:bg-purple-950",
      borderColor: "border-purple-200 dark:border-purple-800",
    },
    closed: {
      icon: <GitPullRequest className="h-5 w-5 text-gray-500" />,
      title: "Pull Request Closed",
      description: "The deployment was cancelled.",
      bgColor: "bg-gray-50 dark:bg-gray-900",
      borderColor: "border-gray-200 dark:border-gray-700",
    },
  };

  const config = statusConfig[component.status];

  return (
    <Card className={`${config.borderColor} ${config.bgColor} !p-4`}>
      <div className="flex items-center gap-2">
        {config.icon}
        <span className="font-medium text-gray-900 dark:text-gray-100">{config.title}</span>
      </div>

      {component.title && (
        <p className="mt-2 font-medium text-gray-700 dark:text-gray-300">{component.title}</p>
      )}

      <p className="mt-1 text-sm text-gray-600 dark:text-gray-400">
        {component.description || config.description}
      </p>

      <div className="mt-2 flex items-center gap-4 text-xs text-gray-500">
        <span className="font-mono">{component.repository}</span>
        <span className="font-mono">{component.branch}</span>
      </div>

      <a
        href={component.pr_url}
        target="_blank"
        rel="noopener noreferrer"
        className="mt-3 inline-flex items-center gap-1 text-blue-600 hover:underline dark:text-blue-400"
      >
        View PR #{component.pr_number}
        <ExternalLink className="h-4 w-4" />
      </a>
    </Card>
  );
}

/**
 * Thought Trail Card - Shows AI reasoning
 */
function ThoughtTrailCard({ component }: { component: ThoughtTrailComponent }) {
  const [isExpanded, setIsExpanded] = useState(false);

  return (
    <Card className="border-gray-200 bg-gray-50 !p-4 dark:border-gray-700 dark:bg-gray-900">
      <button
        onClick={() => setIsExpanded(!isExpanded)}
        className="flex w-full items-center gap-2 text-left"
      >
        {isExpanded ? (
          <ChevronDown className="h-5 w-5 text-gray-500" />
        ) : (
          <ChevronRight className="h-5 w-5 text-gray-500" />
        )}
        <Lightbulb className="h-5 w-5 text-amber-500" />
        <span className="text-sm font-semibold text-gray-700 dark:text-gray-300">AI Reasoning</span>
      </button>

      {isExpanded && (
        <div className="mt-3 space-y-2">
          <p className="text-sm text-gray-600 dark:text-gray-400">{component.reasoning}</p>
          {component.steps && component.steps.length > 0 && (
            <ol className="ml-4 list-decimal space-y-1 text-sm text-gray-600 dark:text-gray-400">
              {component.steps.map((step, i) => (
                <li key={i}>{step}</li>
              ))}
            </ol>
          )}
        </div>
      )}
    </Card>
  );
}

/**
 * Render a single message component based on its type.
 */
function renderComponent(component: MessageComponent, index: number) {
  switch (component.type) {
    case "plan_summary":
      return <PlanSummaryCard key={index} component={component} />;
    case "file_changes":
      return <FileChangesCard key={index} component={component} />;
    case "resource_preview":
      return <ResourcePreviewCard key={index} component={component} />;
    case "approval_gate":
      return <ApprovalGateCard key={index} component={component} />;
    case "pr_created":
      return <PRCreatedCard key={index} component={component} />;
    case "thought_trail":
      return <ThoughtTrailCard key={index} component={component} />;
    default:
      return null;
  }
}

interface MessageComponentsProps {
  components: MessageComponent[];
}

/**
 * Renders all Neo-style components for a chat message.
 */
export function MessageComponents({ components }: MessageComponentsProps) {
  if (!components || components.length === 0) {
    return null;
  }

  return (
    <div className="mt-4 space-y-3">
      {components.map((component, index) => renderComponent(component, index))}
    </div>
  );
}
