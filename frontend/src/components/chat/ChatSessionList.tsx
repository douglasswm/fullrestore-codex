"use client";

import { MessageSquare, Plus, Trash2, X } from "lucide-react";
import { useState } from "react";

import { cn } from "@/lib/utils";
import { ChatSession } from "@/services/chat";
import { useChatStore } from "@/stores/chatStore";

interface ChatSessionListProps {
  sessions: ChatSession[];
  currentSessionId?: string;
  isLoading: boolean;
  onSelectSession: (sessionId: string) => void;
  onClose?: () => void;
}

export function ChatSessionList({
  sessions,
  currentSessionId,
  isLoading,
  onSelectSession,
  onClose,
}: ChatSessionListProps) {
  const { deleteSession, clearCurrentSession } = useChatStore();
  const [deletingId, setDeletingId] = useState<string | null>(null);

  const handleDelete = async (sessionId: string, e: React.MouseEvent) => {
    e.stopPropagation();
    setDeletingId(sessionId);
    try {
      await deleteSession(sessionId);
    } finally {
      setDeletingId(null);
    }
  };

  const handleNewChat = () => {
    clearCurrentSession();
    onClose?.();
  };

  const formatDate = (dateString: string) => {
    const date = new Date(dateString);
    const now = new Date();
    const diffMs = now.getTime() - date.getTime();
    const diffMins = Math.floor(diffMs / 60000);
    const diffHours = Math.floor(diffMs / 3600000);
    const diffDays = Math.floor(diffMs / 86400000);

    if (diffMins < 1) return "Just now";
    if (diffMins < 60) return `${diffMins}m ago`;
    if (diffHours < 24) return `${diffHours}h ago`;
    if (diffDays < 7) return `${diffDays}d ago`;
    return date.toLocaleDateString();
  };

  return (
    <div className="flex h-full flex-col bg-gray-50 dark:bg-gray-900">
      {/* Header */}
      <div className="flex items-center justify-between border-b border-gray-200 p-4 dark:border-gray-700">
        <h2 className="font-semibold text-gray-900 dark:text-white">Chats</h2>
        <div className="flex items-center gap-2">
          <button
            onClick={handleNewChat}
            className="rounded-md p-1.5 text-gray-500 hover:bg-gray-200 hover:text-gray-700 dark:hover:bg-gray-800 dark:hover:text-gray-300"
            title="New chat"
          >
            <Plus className="h-5 w-5" />
          </button>
          {onClose && (
            <button
              onClick={onClose}
              className="rounded-md p-1.5 text-gray-500 hover:bg-gray-200 hover:text-gray-700 dark:hover:bg-gray-800 dark:hover:text-gray-300 lg:hidden"
              title="Close"
            >
              <X className="h-5 w-5" />
            </button>
          )}
        </div>
      </div>

      {/* Session list */}
      <div className="flex-1 overflow-y-auto">
        {isLoading ? (
          <div className="space-y-2 p-4">
            {[...Array(3)].map((_, i) => (
              <div key={i} className="h-16 animate-pulse rounded-md bg-gray-200 dark:bg-gray-800" />
            ))}
          </div>
        ) : sessions.length === 0 ? (
          <div className="flex flex-col items-center justify-center p-8 text-center text-gray-500">
            <MessageSquare className="mb-2 h-8 w-8" />
            <p>No chats yet</p>
            <p className="text-sm">Start a new chat to get started</p>
          </div>
        ) : (
          <div className="p-2">
            {sessions.map((session) => (
              <div
                key={session.id}
                role="button"
                tabIndex={0}
                onClick={() => onSelectSession(session.id)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" || e.key === " ") {
                    e.preventDefault();
                    onSelectSession(session.id);
                  }
                }}
                className={cn(
                  "group flex w-full cursor-pointer items-center justify-between rounded-md p-3 text-left transition-colors",
                  currentSessionId === session.id
                    ? "bg-green-500/10 text-green-600 dark:text-green-400"
                    : "text-gray-700 hover:bg-gray-200 dark:text-gray-300 dark:hover:bg-gray-800"
                )}
              >
                <div className="min-w-0 flex-1">
                  <p className="truncate font-medium">{session.title}</p>
                  <p className="text-xs text-gray-500">{formatDate(session.updated_at)}</p>
                </div>

                {/* Delete button */}
                <button
                  onClick={(e) => handleDelete(session.id, e)}
                  disabled={deletingId === session.id}
                  className={cn(
                    "ml-2 rounded p-1 opacity-0 transition-opacity group-hover:opacity-100",
                    "text-gray-400 hover:bg-red-100 hover:text-red-500 dark:hover:bg-red-900/20"
                  )}
                  title="Delete chat"
                >
                  {deletingId === session.id ? (
                    <div className="h-4 w-4 animate-spin rounded-full border-2 border-gray-400 border-t-transparent" />
                  ) : (
                    <Trash2 className="h-4 w-4" />
                  )}
                </button>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
