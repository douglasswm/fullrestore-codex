/**
 * SidebarLayout wrapper component.
 * Wraps authenticated pages with sidebar navigation and optional top banner.
 */

"use client";

import { ReactNode, useState } from "react";

import { Sidebar, MobileMenuButton } from "./Sidebar";
import { TopBanner } from "./TopBanner";

interface SidebarLayoutProps {
  children: ReactNode;
  showBanner?: boolean;
  bannerMessage?: string;
  bannerCtaText?: string;
  bannerCtaHref?: string;
}

export function SidebarLayout({
  children,
  showBanner = false,
  bannerMessage = "You're on a free trial",
  bannerCtaText = "Upgrade",
  bannerCtaHref = "/settings/billing",
}: SidebarLayoutProps) {
  const [isMobileSidebarOpen, setIsMobileSidebarOpen] = useState(false);

  return (
    <div className="flex min-h-screen bg-cream">
      {/* Skip to main content link */}
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-[100] focus:bg-forest-500 focus:px-4 focus:py-2 focus:text-white"
      >
        Skip to main content
      </a>

      {/* Sidebar */}
      <Sidebar isOpen={isMobileSidebarOpen} onClose={() => setIsMobileSidebarOpen(false)} />

      {/* Mobile menu button */}
      <MobileMenuButton onClick={() => setIsMobileSidebarOpen(true)} />

      {/* Main content area */}
      <div className="flex flex-1 flex-col">
        {/* Optional banner */}
        {showBanner && (
          <TopBanner message={bannerMessage} ctaText={bannerCtaText} ctaHref={bannerCtaHref} />
        )}

        {/* Main content */}
        <main id="main-content" className="flex-1 overflow-auto px-4 py-8 lg:px-8">
          <div className="mx-auto max-w-7xl">{children}</div>
        </main>
      </div>
    </div>
  );
}
