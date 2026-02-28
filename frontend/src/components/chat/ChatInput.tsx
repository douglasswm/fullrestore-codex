"use client";

import { Send } from "lucide-react";
import { useState, useRef, KeyboardEvent } from "react";

import { cn } from "@/lib/utils";
import { useChatStore } from "@/stores/chatStore";

interface ChatInputProps {
  disabled?: boolean;
}

export function ChatInput({ disabled = false }: ChatInputProps) {
  const [message, setMessage] = useState("");
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const { sendMessage, isStreaming, messageCount } = useChatStore();

  const MAX_MESSAGES = 200;
  const WARNING_THRESHOLD = 180;

  const handleSubmit = async () => {
    if (!message.trim() || disabled || isStreaming) {
      return;
    }

    const content = message.trim();
    setMessage("");

    // Reset textarea height
    if (textareaRef.current) {
      textareaRef.current.style.height = "auto";
    }

    await sendMessage(content);
  };

  const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    // Submit on Enter (without Shift)
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSubmit();
    }
  };

  const handleInput = () => {
    // Auto-resize textarea
    if (textareaRef.current) {
      textareaRef.current.style.height = "auto";
      textareaRef.current.style.height = `${Math.min(textareaRef.current.scrollHeight, 200)}px`;
    }
  };

  const isDisabled = disabled || isStreaming || messageCount >= MAX_MESSAGES;
  const isApproachingLimit = messageCount >= WARNING_THRESHOLD;

  return (
    <div className="border-t border-gray-200 bg-white p-4 dark:border-gray-700 dark:bg-gray-900">
      {/* Warning banner */}
      {isApproachingLimit && messageCount < MAX_MESSAGES && (
        <div className="mb-2 bg-yellow-500/10 px-3 py-2 text-sm text-yellow-600 dark:text-yellow-400">
          Approaching session limit: {messageCount}/{MAX_MESSAGES} messages
        </div>
      )}

      {messageCount >= MAX_MESSAGES && (
        <div className="mb-2 bg-red-500/10 px-3 py-2 text-sm text-red-500">
          Session message limit reached. Please start a new chat.
        </div>
      )}

      <div className="flex items-end gap-2">
        <div className="relative flex-1">
          <textarea
            ref={textareaRef}
            value={message}
            onChange={(e) => setMessage(e.target.value)}
            onKeyDown={handleKeyDown}
            onInput={handleInput}
            placeholder={
              isStreaming ? "Waiting for response..." : "Ask a question about your code..."
            }
            disabled={isDisabled}
            rows={1}
            className={cn(
              "w-full resize-none border px-4 py-3 pr-12",
              "focus:border-forest-500 focus:outline-none focus:ring-1 focus:ring-forest-500",
              "disabled:cursor-not-allowed disabled:opacity-50",
              "dark:border-gray-600 dark:bg-gray-800 dark:text-white dark:placeholder-gray-400"
            )}
            style={{ maxHeight: "200px" }}
          />

          {/* Character count */}
          {message.length > 0 && (
            <div className="absolute bottom-1 right-14 text-xs text-gray-400">
              {message.length}/10000
            </div>
          )}
        </div>

        <button
          onClick={handleSubmit}
          disabled={isDisabled || !message.trim()}
          className={cn(
            "flex h-12 w-12 flex-shrink-0 items-center justify-center transition-colors",
            "bg-forest-500 text-white hover:bg-forest-600",
            "disabled:cursor-not-allowed disabled:bg-gray-200 disabled:text-gray-400 dark:disabled:bg-gray-700"
          )}
          title="Send message"
        >
          {isStreaming ? (
            <div className="h-5 w-5 animate-spin rounded-full border-2 border-white border-t-transparent" />
          ) : (
            <Send className="h-5 w-5" />
          )}
        </button>
      </div>

      <p className="mt-2 text-xs text-gray-500">Press Enter to send, Shift+Enter for new line</p>
    </div>
  );
}
