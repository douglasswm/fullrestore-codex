"use client";

import hljs from "highlight.js";
import { Bot, User, Loader2 } from "lucide-react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

import { cn } from "@/lib/utils";
import { ChatMessage as ChatMessageType } from "@/services/chat";
import { ActionHistoryItem } from "@/types/tool";

import { MessageComponents } from "./MessageComponents";
import { ToolCallsSection } from "./ToolCallsSection";
import { ToolExecutionInline } from "./ToolExecutionInline";

interface ChatMessageProps {
  message: ChatMessageType;
}

/**
 * Markdown renderer using react-markdown with GitHub-flavored markdown support.
 * Handles: headers, bold, italic, code blocks (with syntax highlighting), inline code,
 * lists, links, blockquotes, and tables.
 */
function FormattedContent({ content }: { content: string }) {
  return (
    <div className="prose prose-sm max-w-none dark:prose-invert">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          // Code blocks with syntax highlighting
          code({ className, children, ...props }) {
            const match = /language-(\w+)/.exec(className || "");
            const isInline = !match && !className;

            if (isInline) {
              return (
                <code
                  className="rounded bg-gray-100 px-1 py-0.5 font-mono text-sm dark:bg-gray-800"
                  {...props}
                >
                  {children}
                </code>
              );
            }

            const language = match?.[1] || "";
            const codeString = String(children).replace(/\n$/, "");
            let highlighted = codeString;

            try {
              if (language && hljs.getLanguage(language)) {
                highlighted = hljs.highlight(codeString, { language }).value;
              } else {
                highlighted = hljs.highlightAuto(codeString).value;
              }
            } catch {
              // Fall back to plain text if highlighting fails
            }

            return (
              <pre className="overflow-x-auto rounded-md bg-gray-900 p-4 text-sm text-gray-100">
                <code
                  className={className}
                  dangerouslySetInnerHTML={{ __html: highlighted }}
                  {...props}
                />
              </pre>
            );
          },
          // Remove extra wrapper from pre tags
          pre({ children }) {
            return <>{children}</>;
          },
        }}
      >
        {content}
      </ReactMarkdown>
    </div>
  );
}

export function ChatMessage({ message }: ChatMessageProps) {
  const isUser = message.role === "user";

  // Use collapsible ToolCallsSection for messages with tool executions
  const toolExecutions = message.tool_executions || [];

  return (
    <div
      className={cn(
        "flex gap-4 p-4",
        isUser ? "bg-white dark:bg-gray-900" : "bg-gray-50 dark:bg-gray-800/50"
      )}
    >
      {/* Avatar */}
      <div
        className={cn(
          "flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-full",
          isUser ? "bg-gray-200 dark:bg-gray-700" : "bg-forest-500/10"
        )}
      >
        {isUser ? (
          <User className="h-4 w-4 text-gray-600 dark:text-gray-400" />
        ) : (
          <Bot className="h-4 w-4 text-forest-500" />
        )}
      </div>

      {/* Content */}
      <div className="min-w-0 flex-1">
        <div className="mb-1 text-sm font-medium text-gray-500 dark:text-gray-400">
          {isUser ? "You" : "Assistant"}
        </div>

        {/* Tool executions - collapsible section (Pulumi Neo style) */}
        {!isUser && toolExecutions.length > 0 && (
          <ToolCallsSection toolExecutions={toolExecutions} />
        )}

        <div className="text-gray-900 dark:text-gray-100">
          <FormattedContent content={message.content} />
        </div>

        {/* Neo-style rich components (plan_summary, file_changes, etc.) */}
        {message.components && message.components.length > 0 && (
          <MessageComponents components={message.components} />
        )}

        {/* File references */}
        {message.context && message.context.length > 0 && (
          <div className="mt-4">
            <p className="mb-2 text-xs font-medium text-gray-500 dark:text-gray-400">
              Referenced files:
            </p>
            <div className="flex flex-wrap gap-2">
              {message.context.map((ctx, i) => (
                <span
                  key={i}
                  className="inline-flex items-center rounded bg-gray-100 px-2 py-1 font-mono text-xs text-gray-700 dark:bg-gray-800 dark:text-gray-300"
                >
                  {ctx.file_path}
                </span>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

interface StreamingMessageProps {
  content: string;
  toolExecutions?: ActionHistoryItem[];
}

export function StreamingMessage({ content, toolExecutions = [] }: StreamingMessageProps) {
  // While streaming, show individual tool executions inline (not collapsed)
  // so user can see progress in real-time
  const hasRunningTools = toolExecutions.some((t) => t.status === "running");

  return (
    <div className="flex gap-4 bg-gray-50 p-4 dark:bg-gray-800/50">
      {/* Avatar */}
      <div className="flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-full bg-forest-500/10">
        <Bot className="h-4 w-4 text-forest-500" />
      </div>

      {/* Content */}
      <div className="min-w-0 flex-1">
        <div className="mb-1 text-sm font-medium text-gray-500 dark:text-gray-400">Assistant</div>

        {/* Tool executions - show expanded during streaming for visibility */}
        {toolExecutions.length > 0 &&
          (hasRunningTools ? (
            // Show individual tool executions while running
            <div className="mb-3">
              {toolExecutions.map((tool) => (
                <ToolExecutionInline
                  key={tool.id}
                  item={tool}
                  isActive={tool.status === "running"}
                />
              ))}
            </div>
          ) : (
            // Use collapsible section when tools are complete
            <ToolCallsSection toolExecutions={toolExecutions} defaultExpanded />
          ))}

        {/* Streaming text content */}
        <div className="text-gray-900 dark:text-gray-100">
          {content ? (
            <>
              <FormattedContent content={content} />
              {/* Typing indicator */}
              <span className="ml-1 inline-block h-4 w-2 animate-pulse bg-forest-500" />
            </>
          ) : (
            /* Show thinking indicator when no content yet */
            <div className="flex items-center gap-2 text-gray-500">
              <Loader2 className="h-4 w-4 animate-spin" />
              <span>Thinking...</span>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
