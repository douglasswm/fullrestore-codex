/**
 * Notification state store using Zustand.
 */

import { create } from "zustand";

export type NotificationType =
  | "deployment_success"
  | "deployment_failed"
  | "deployment_started"
  | "drift_detected"
  | "rollback_completed"
  | "teardown_completed"
  | "provider_outage"
  | "quota_warning"
  | "info"
  | "error"
  | "warning"
  | "success";

export interface Notification {
  id: string;
  type: NotificationType;
  title: string;
  message: string;
  deployment_id?: string;
  read: boolean;
  created_at: string;
}

export interface Toast {
  id: string;
  type: "info" | "error" | "warning" | "success";
  title: string;
  message?: string;
  duration?: number;
}

interface NotificationState {
  // Server notifications
  notifications: Notification[];
  unreadCount: number;
  isLoading: boolean;

  // Local toasts
  toasts: Toast[];

  // Actions
  setNotifications: (notifications: Notification[]) => void;
  addNotification: (notification: Notification) => void;
  markAsRead: (notificationIds: string[]) => void;
  markAllAsRead: () => void;
  clearNotifications: () => void;

  // Toast actions
  showToast: (toast: Omit<Toast, "id">) => void;
  dismissToast: (id: string) => void;
  clearToasts: () => void;
}

let toastIdCounter = 0;

export const useNotificationStore = create<NotificationState>((set, get) => ({
  // Initial state
  notifications: [],
  unreadCount: 0,
  isLoading: false,
  toasts: [],

  // Set notifications from server
  setNotifications: (notifications) => {
    const unreadCount = notifications.filter((n) => !n.read).length;
    set({ notifications, unreadCount });
  },

  // Add a new notification
  addNotification: (notification) => {
    set((state) => ({
      notifications: [notification, ...state.notifications],
      unreadCount: state.unreadCount + (notification.read ? 0 : 1),
    }));
  },

  // Mark specific notifications as read
  markAsRead: (notificationIds) => {
    set((state) => {
      const notifications = state.notifications.map((n) =>
        notificationIds.includes(n.id) ? { ...n, read: true } : n
      );
      const unreadCount = notifications.filter((n) => !n.read).length;
      return { notifications, unreadCount };
    });
  },

  // Mark all notifications as read
  markAllAsRead: () => {
    set((state) => ({
      notifications: state.notifications.map((n) => ({ ...n, read: true })),
      unreadCount: 0,
    }));
  },

  // Clear all notifications
  clearNotifications: () => {
    set({ notifications: [], unreadCount: 0 });
  },

  // Show a toast notification
  showToast: (toast) => {
    const id = `toast-${++toastIdCounter}`;
    const newToast: Toast = { ...toast, id };

    set((state) => ({
      toasts: [...state.toasts, newToast],
    }));

    // Auto-dismiss after duration (default 5 seconds)
    const duration = toast.duration ?? 5000;
    if (duration > 0) {
      setTimeout(() => {
        get().dismissToast(id);
      }, duration);
    }
  },

  // Dismiss a specific toast
  dismissToast: (id) => {
    set((state) => ({
      toasts: state.toasts.filter((t) => t.id !== id),
    }));
  },

  // Clear all toasts
  clearToasts: () => {
    set({ toasts: [] });
  },
}));

// Helper functions for common toast types
export const toast = {
  success: (title: string, message?: string) =>
    useNotificationStore.getState().showToast({ type: "success", title, message }),
  error: (title: string, message?: string) =>
    useNotificationStore.getState().showToast({ type: "error", title, message }),
  warning: (title: string, message?: string) =>
    useNotificationStore.getState().showToast({ type: "warning", title, message }),
  info: (title: string, message?: string) =>
    useNotificationStore.getState().showToast({ type: "info", title, message }),
};
