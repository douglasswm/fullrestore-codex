/**
 * Sidebar navigation component with Greptile-inspired dark aesthetic.
 * Features: fixed 240px width, dark background, organized sections,
 * green active state, collapsible subsections, mobile slide-in.
 */

"use client";

import {
  ChevronDown,
  ChevronRight,
  Database,
  History,
  Key,
  LogOut,
  Menu,
  MessageSquare,
  Rocket,
  Settings,
  Users,
  X,
} from "lucide-react";
import Image from "next/image";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import {
  NotificationBell,
  NotificationsPanel,
} from "@/components/notifications/NotificationsPanel";
import { ThemeToggle } from "@/components/theme/ThemeToggle";
import { useAuthStore } from "@/stores/authStore";

interface NavItem {
  href: string;
  label: string;
  icon: React.ReactNode;
  children?: NavItem[];
}

interface NavSection {
  label: string;
  items: NavItem[];
}

const navSections: NavSection[] = [
  {
    label: "FEATURES",
    items: [
      {
        href: "/chat",
        label: "Chat",
        icon: <MessageSquare className="h-4 w-4" />,
      },
      {
        href: "/deployments",
        label: "Deployments",
        icon: <Rocket className="h-4 w-4" />,
        children: [
          {
            href: "/deployments",
            label: "History",
            icon: <History className="h-4 w-4" />,
          },
        ],
      },
    ],
  },
  {
    label: "ORGANIZATION",
    items: [
      {
        href: "/groups",
        label: "Groups",
        icon: <Users className="h-4 w-4" />,
      },
    ],
  },
  {
    label: "ACCOUNT",
    items: [
      {
        href: "/settings/providers",
        label: "Providers",
        icon: <Key className="h-4 w-4" />,
      },
      {
        href: "/settings/state-storage",
        label: "State Storage",
        icon: <Database className="h-4 w-4" />,
      },
      {
        href: "/settings",
        label: "Settings",
        icon: <Settings className="h-4 w-4" />,
      },
    ],
  },
];

interface SidebarProps {
  isOpen?: boolean;
  onClose?: () => void;
}

export function Sidebar({ isOpen = true, onClose }: SidebarProps) {
  const pathname = usePathname();
  const router = useRouter();
  const { user, logout } = useAuthStore();
  const [expandedItems, setExpandedItems] = useState<string[]>(["/deployments"]);
  const [isNotificationsOpen, setIsNotificationsOpen] = useState(false);

  // Close sidebar on route change (mobile)
  useEffect(() => {
    if (onClose) {
      onClose();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pathname]);

  // Handle escape key
  useEffect(() => {
    const handleEscape = (e: KeyboardEvent) => {
      if (e.key === "Escape" && onClose) {
        onClose();
      }
    };

    document.addEventListener("keydown", handleEscape);
    return () => document.removeEventListener("keydown", handleEscape);
  }, [onClose]);

  const isActive = (href: string) => {
    if (href === "/chat") {
      return pathname === "/chat";
    }
    if (href === "/deployments") {
      return pathname.startsWith("/deployments");
    }
    if (href === "/settings") {
      return pathname === "/settings";
    }
    return pathname.startsWith(href);
  };

  const toggleExpanded = (href: string) => {
    setExpandedItems((prev) =>
      prev.includes(href) ? prev.filter((h) => h !== href) : [...prev, href]
    );
  };

  const handleLogout = () => {
    logout();
    router.push("/");
  };

  const renderNavItem = (item: NavItem, depth = 0) => {
    const active = isActive(item.href);
    const hasChildren = item.children && item.children.length > 0;
    const isExpanded = expandedItems.includes(item.href);

    return (
      <div key={item.href}>
        {hasChildren ? (
          <button
            onClick={() => toggleExpanded(item.href)}
            className={`flex w-full items-center justify-between px-3 py-2 text-sm transition-colors ${
              active
                ? "border-l-2 border-green-500 bg-[hsl(var(--sidebar-hover))] text-white"
                : "text-[hsl(var(--sidebar-text))] hover:bg-[hsl(var(--sidebar-hover))] hover:text-white"
            }`}
            style={{ paddingLeft: `${12 + depth * 12}px` }}
            aria-expanded={isExpanded}
          >
            <span className="flex items-center gap-3">
              {item.icon}
              {item.label}
            </span>
            {isExpanded ? (
              <ChevronDown className="h-4 w-4" />
            ) : (
              <ChevronRight className="h-4 w-4" />
            )}
          </button>
        ) : (
          <Link
            href={item.href}
            className={`flex items-center gap-3 px-3 py-2 text-sm transition-colors ${
              active
                ? "border-l-2 border-green-500 bg-[hsl(var(--sidebar-hover))] text-white"
                : "text-[hsl(var(--sidebar-text))] hover:bg-[hsl(var(--sidebar-hover))] hover:text-white"
            }`}
            style={{ paddingLeft: `${12 + depth * 12}px` }}
            aria-current={active ? "page" : undefined}
          >
            {item.icon}
            {item.label}
          </Link>
        )}

        {hasChildren && isExpanded && (
          <div className="ml-0">
            {item.children!.map((child) => renderNavItem(child, depth + 1))}
          </div>
        )}
      </div>
    );
  };

  const sidebarContent = (
    <>
      {/* Logo */}
      <div className="flex h-16 items-center border-b border-[hsl(var(--sidebar-border))] px-4">
        <Link href="/chat" className="text-lg font-bold text-white">
          <span className="text-green-500">Full</span>Restore
        </Link>
      </div>

      {/* Navigation */}
      <nav className="flex-1 overflow-y-auto py-4" role="navigation" aria-label="Main navigation">
        {navSections.map((section) => (
          <div key={section.label} className="mb-6">
            <h3 className="mb-2 px-4 font-mono text-[10px] font-medium uppercase tracking-wider text-[hsl(var(--sidebar-label))]">
              {section.label}
            </h3>
            <div className="space-y-0.5">{section.items.map((item) => renderNavItem(item))}</div>
          </div>
        ))}
      </nav>

      {/* Bottom section: Theme toggle, notifications, user */}
      <div className="border-t border-[hsl(var(--sidebar-border))] p-4">
        {/* Theme and notifications row */}
        <div className="mb-4 flex items-center justify-between">
          <ThemeToggle />
          <NotificationBell onClick={() => setIsNotificationsOpen(true)} />
        </div>

        {/* User info */}
        <div className="flex items-center gap-3">
          {user?.avatar_url && (
            <Image
              src={user.avatar_url}
              alt={user.github_username}
              width={36}
              height={36}
              className="rounded-full ring-2 ring-[hsl(var(--sidebar-border))]"
            />
          )}
          <div className="min-w-0 flex-1">
            <p className="truncate text-sm font-medium text-white">{user?.github_username}</p>
            <p className="truncate text-xs text-[hsl(var(--sidebar-text))]">
              {user?.email || "Connected"}
            </p>
          </div>
          <button
            onClick={handleLogout}
            className="p-1.5 text-[hsl(var(--sidebar-text))] transition-colors hover:bg-[hsl(var(--sidebar-hover))] hover:text-white"
            aria-label="Logout"
          >
            <LogOut className="h-4 w-4" />
          </button>
        </div>
      </div>

      {/* Notifications Panel */}
      <NotificationsPanel
        isOpen={isNotificationsOpen}
        onClose={() => setIsNotificationsOpen(false)}
      />
    </>
  );

  // Desktop sidebar
  const desktopSidebar = (
    <aside className="hidden h-screen w-60 flex-shrink-0 flex-col bg-[hsl(var(--sidebar-bg))] lg:flex">
      {sidebarContent}
    </aside>
  );

  // Mobile sidebar with overlay
  const mobileSidebar = isOpen ? (
    <>
      {/* Backdrop */}
      <div
        className="fixed inset-0 z-40 bg-black/50 lg:hidden"
        onClick={onClose}
        aria-hidden="true"
      />

      {/* Slide-in panel */}
      <aside
        className="fixed inset-y-0 left-0 z-50 flex w-60 flex-col bg-[hsl(var(--sidebar-bg))] lg:hidden"
        role="dialog"
        aria-modal="true"
        aria-label="Mobile navigation"
      >
        {/* Close button */}
        <button
          onClick={onClose}
          className="absolute right-4 top-4 p-2 text-[hsl(var(--sidebar-text))] hover:text-white"
          aria-label="Close menu"
        >
          <X className="h-5 w-5" />
        </button>

        {sidebarContent}
      </aside>
    </>
  ) : null;

  return (
    <>
      {desktopSidebar}
      {mobileSidebar}
    </>
  );
}

/**
 * Mobile menu button for toggling sidebar
 */
interface MobileMenuButtonProps {
  onClick: () => void;
}

export function MobileMenuButton({ onClick }: MobileMenuButtonProps) {
  return (
    <button
      onClick={onClick}
      className="fixed left-4 top-4 z-30 flex h-10 w-10 items-center justify-center bg-[hsl(var(--sidebar-bg))] text-white lg:hidden"
      aria-label="Open menu"
    >
      <Menu className="h-5 w-5" />
    </button>
  );
}
