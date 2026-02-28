/**
 * Navigation component with light Greptile-inspired aesthetic.
 * Provides consistent navigation across all authenticated pages.
 * Updated: sharp corners, forest green accents.
 */

"use client";

import Image from "next/image";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useState } from "react";

import {
  NotificationBell,
  NotificationsPanel,
} from "@/components/notifications/NotificationsPanel";
import { ThemeToggle } from "@/components/theme/ThemeToggle";
import { Button } from "@/components/ui/Button";
import { useAuthStore } from "@/stores/authStore";

interface NavigationProps {
  showNotifications?: boolean;
}

export function Navigation({ showNotifications = true }: NavigationProps) {
  const pathname = usePathname();
  const router = useRouter();
  const { user, logout } = useAuthStore();
  const [isNotificationsOpen, setIsNotificationsOpen] = useState(false);
  const [isMobileMenuOpen, setIsMobileMenuOpen] = useState(false);

  const navLinks = [
    { href: "/dashboard", label: "Dashboard" },
    { href: "/repositories", label: "Repos" },
    { href: "/infrastructure", label: "Infra" },
    { href: "/groups", label: "Groups" },
    { href: "/settings/providers", label: "Settings" },
  ];

  const isActive = (href: string) => {
    if (href === "/dashboard") {
      return pathname === "/dashboard";
    }
    return pathname.startsWith(href);
  };

  return (
    <>
      <header className="sticky top-0 z-40 border-b border-gray-200 bg-white/95 backdrop-blur supports-[backdrop-filter]:bg-white/80">
        <div className="container mx-auto flex items-center justify-between px-4 py-3">
          {/* Logo */}
          <Link href="/chat" className="font-display text-lg font-bold text-gray-900">
            <span className="text-forest-600">Full</span>Restore
          </Link>

          {/* Desktop Navigation */}
          <nav aria-label="Main navigation" className="hidden items-center gap-1 md:flex">
            {navLinks.map((link) => (
              <Link
                key={link.href}
                href={link.href}
                className={`relative px-3 py-2 text-sm font-medium transition-colors ${
                  isActive(link.href)
                    ? "bg-forest-50 text-forest-700"
                    : "text-gray-600 hover:bg-gray-100 hover:text-gray-900"
                }`}
              >
                {link.label}
                {isActive(link.href) && (
                  <span className="absolute bottom-0 left-1/2 h-0.5 w-4 -translate-x-1/2 bg-forest-500" />
                )}
              </Link>
            ))}
          </nav>

          {/* Actions */}
          <div className="flex items-center gap-3">
            <Button variant="primary" size="sm" className="hidden sm:flex">
              <Link href="/chat" className="flex items-center">
                <svg
                  className="mr-1.5 h-4 w-4"
                  fill="none"
                  viewBox="0 0 24 24"
                  stroke="currentColor"
                  aria-hidden="true"
                >
                  <path
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    strokeWidth={2}
                    d="M12 4v16m8-8H4"
                  />
                </svg>
                Deploy
              </Link>
            </Button>

            <ThemeToggle />

            {showNotifications && <NotificationBell onClick={() => setIsNotificationsOpen(true)} />}

            {/* User Menu */}
            <div className="flex items-center gap-2">
              {user?.avatar_url && (
                <Image
                  src={user.avatar_url}
                  alt={user.github_username}
                  width={32}
                  height={32}
                  className="ring-2 ring-gray-200"
                />
              )}
              <button
                onClick={() => {
                  logout();
                  router.push("/");
                }}
                className="text-sm text-gray-500 transition-colors hover:text-gray-900"
                aria-label="Logout"
              >
                <svg className="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    strokeWidth={2}
                    d="M17 16l4-4m0 0l-4-4m4 4H7m6 4v1a3 3 0 01-3 3H6a3 3 0 01-3-3V7a3 3 0 013-3h4a3 3 0 013 3v1"
                  />
                </svg>
              </button>
            </div>

            {/* Mobile Menu Button */}
            <button
              className="flex h-9 w-9 items-center justify-center border border-gray-200 text-gray-600 md:hidden"
              onClick={() => setIsMobileMenuOpen(!isMobileMenuOpen)}
              aria-label="Toggle menu"
            >
              <svg className="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                {isMobileMenuOpen ? (
                  <path
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    strokeWidth={2}
                    d="M6 18L18 6M6 6l12 12"
                  />
                ) : (
                  <path
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    strokeWidth={2}
                    d="M4 6h16M4 12h16M4 18h16"
                  />
                )}
              </svg>
            </button>
          </div>
        </div>

        {/* Mobile Navigation */}
        {isMobileMenuOpen && (
          <nav className="border-t border-gray-200 bg-white p-4 md:hidden">
            <div className="space-y-2">
              {navLinks.map((link) => (
                <Link
                  key={link.href}
                  href={link.href}
                  onClick={() => setIsMobileMenuOpen(false)}
                  className={`block px-4 py-3 text-sm font-medium transition-colors ${
                    isActive(link.href)
                      ? "bg-forest-50 text-forest-700"
                      : "text-gray-600 hover:bg-gray-100 hover:text-gray-900"
                  }`}
                >
                  {link.label}
                </Link>
              ))}
              <Link
                href="/chat"
                onClick={() => setIsMobileMenuOpen(false)}
                className="block bg-forest-500 px-4 py-3 text-center text-sm font-medium text-white"
              >
                New Deployment
              </Link>
            </div>
          </nav>
        )}
      </header>

      {showNotifications && (
        <NotificationsPanel
          isOpen={isNotificationsOpen}
          onClose={() => setIsNotificationsOpen(false)}
        />
      )}
    </>
  );
}
