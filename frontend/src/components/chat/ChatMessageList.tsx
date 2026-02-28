"use client";

import { useEffect, useMemo, useRef } from "react";

import { GenerativeComponent, RenderedComponent } from "@/components/chat/generative";
import { ChatMessage as ChatMessageType } from "@/services/chat";
import { ActionHistoryItem } from "@/types/tool";

import { ChatMessage, StreamingMessage } from "./ChatMessage";

interface ChatMessageListProps {
  messages: ChatMessageType[];
  isLoading: boolean;
  isStreaming: boolean;
  streamingContent: string;
  streamingToolExecutions?: ActionHistoryItem[];
  renderedComponents?: RenderedComponent[];
  onDismissComponent?: (id: string) => void;
  ctaCards?: React.ReactNode;
}

type TimelineItem =
  | { kind: "message"; message: ChatMessageType; index: number }
  | { kind: "component"; component: RenderedComponent };

export function ChatMessageList({
  messages,
  isLoading,
  isStreaming,
  streamingContent,
  streamingToolExecutions = [],
  renderedComponents = [],
  onDismissComponent,
  ctaCards,
}: ChatMessageListProps) {
  const bottomRef = useRef<HTMLDivElement>(null);
  const containerRef = useRef<HTMLDivElement>(null);

  // Build interleaved timeline of messages and inline generative components
  const inlineComponents = renderedComponents.filter((c) => c.placement === "inline");
  const timeline = useMemo<TimelineItem[]>(() => {
    const items: TimelineItem[] = messages.map((message, index) => ({
      kind: "message" as const,
      message,
      index,
    }));

    for (const component of inlineComponents) {
      items.push({ kind: "component" as const, component });
    }

    // Sort by timestamp
    items.sort((a, b) => {
      const tsA = a.kind === "message" ? a.message.created_at : a.component.timestamp;
      const tsB = b.kind === "message" ? b.message.created_at : b.component.timestamp;
      return (tsA || "").localeCompare(tsB || "");
    });

    return items;
  }, [messages, inlineComponents]);

  // Auto-scroll to bottom on new messages
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, streamingContent, renderedComponents]);

  if (isLoading) {
    return (
      <div className="flex flex-1 items-center justify-center">
        <div className="h-8 w-8 animate-spin rounded-full border-4 border-gray-200 border-t-forest-500" />
      </div>
    );
  }

  if (messages.length === 0 && !isStreaming && inlineComponents.length === 0) {
    return (
      <div className="flex flex-1 flex-col items-center justify-center text-gray-500">
        <p>No messages yet. Ask a question to get started!</p>
      </div>
    );
  }

  return (
    <div ref={containerRef}>
      <div className="divide-y divide-gray-200 dark:divide-gray-700">
        {timeline.map((item) => {
          if (item.kind === "message") {
            return <ChatMessage key={item.message.id} message={item.message} />;
          }

          return (
            <div key={item.component.id} className="px-4 py-3">
              <GenerativeComponent
                componentId={item.component.componentId}
                props={item.component.props}
                onDismiss={
                  onDismissComponent ? () => onDismissComponent(item.component.id) : undefined
                }
              />
            </div>
          );
        })}

        {/* CTA cards rendered after messages, before streaming */}
        {ctaCards}

        {/* Streaming message with tool executions */}
        {isStreaming && (
          <StreamingMessage content={streamingContent} toolExecutions={streamingToolExecutions} />
        )}
      </div>

      {/* Scroll anchor */}
      <div ref={bottomRef} />
    </div>
  );
}
