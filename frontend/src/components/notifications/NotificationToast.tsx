/**
 * Notification toast component.
 * T137 [US3] - Toast notifications for real-time alerts.
 * Updated for Greptile-inspired aesthetic: sharp corners, forest accents.
 */

import { Toast, useNotificationStore } from "@/stores/notificationStore";

interface NotificationToastProps {
  toast: Toast;
  onDismiss: (id: string) => void;
}

const TOAST_CONFIG = {
  success: {
    bgColor: "bg-forest-50 border-forest-200",
    iconColor: "text-forest-500",
    iconPath: "M5 13l4 4L19 7",
  },
  error: {
    bgColor: "bg-red-50 border-red-200",
    iconColor: "text-red-500",
    iconPath: "M6 18L18 6M6 6l12 12",
  },
  warning: {
    bgColor: "bg-amber-50 border-amber-200",
    iconColor: "text-amber-500",
    iconPath:
      "M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z",
  },
  info: {
    bgColor: "bg-blue-50 border-blue-200",
    iconColor: "text-blue-500",
    iconPath: "M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z",
  },
} as const;

function ToastIcon({ type }: { type: Toast["type"] }) {
  const config = TOAST_CONFIG[type] || TOAST_CONFIG.info;
  return (
    <svg
      className={`h-5 w-5 ${config.iconColor}`}
      fill="none"
      viewBox="0 0 24 24"
      stroke="currentColor"
    >
      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d={config.iconPath} />
    </svg>
  );
}

export function NotificationToast({ toast, onDismiss }: NotificationToastProps) {
  const config = TOAST_CONFIG[toast.type] || TOAST_CONFIG.info;

  return (
    <div
      role={toast.type === "error" ? "alert" : "status"}
      aria-live={toast.type === "error" ? "assertive" : "polite"}
      className={`flex items-start gap-3 border p-4 shadow-lg ${config.bgColor} animate-slide-in`}
    >
      <div className="flex-shrink-0" aria-hidden="true">
        <ToastIcon type={toast.type} />
      </div>
      <div className="min-w-0 flex-1">
        <p className="text-sm font-medium text-gray-900">{toast.title}</p>
        {toast.message && <p className="mt-1 text-sm text-gray-600">{toast.message}</p>}
      </div>
      <button
        onClick={() => onDismiss(toast.id)}
        className="flex-shrink-0 text-gray-400 hover:text-gray-600"
        aria-label="Dismiss notification"
      >
        <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
          <path
            strokeLinecap="round"
            strokeLinejoin="round"
            strokeWidth={2}
            d="M6 18L18 6M6 6l12 12"
          />
        </svg>
      </button>
    </div>
  );
}

/**
 * Toast container that renders all active toasts.
 */
export function ToastContainer() {
  const { toasts, dismissToast } = useNotificationStore();

  if (toasts.length === 0) return null;

  return (
    <div
      className="fixed bottom-4 right-4 z-50 max-w-sm space-y-2"
      aria-label="Notifications"
      role="region"
    >
      {toasts.map((toast) => (
        <NotificationToast key={toast.id} toast={toast} onDismiss={dismissToast} />
      ))}
    </div>
  );
}
