/**
 * TopBanner component for trial notifications and announcements.
 * Greptile-style: dark background, message, green CTA button.
 */

import Link from "next/link";

interface TopBannerProps {
  message: string;
  ctaText?: string;
  ctaHref?: string;
  onDismiss?: () => void;
}

export function TopBanner({ message, ctaText, ctaHref, onDismiss }: TopBannerProps) {
  return (
    <div className="flex items-center justify-center gap-4 bg-gray-900 px-4 py-2 text-sm">
      <span className="text-gray-300">{message}</span>
      {ctaText && ctaHref && (
        <Link
          href={ctaHref}
          className="bg-forest-500 px-3 py-1 font-mono text-xs font-medium uppercase tracking-wider text-white transition-colors hover:bg-forest-600"
        >
          {ctaText}
        </Link>
      )}
      {onDismiss && (
        <button
          onClick={onDismiss}
          className="ml-2 text-gray-400 hover:text-white"
          aria-label="Dismiss banner"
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
      )}
    </div>
  );
}
