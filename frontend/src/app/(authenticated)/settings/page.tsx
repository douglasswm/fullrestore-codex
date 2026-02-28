/**
 * Settings main page with navigation to settings sections.
 */

"use client";

import { ChevronRight, Key, User } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { ToastContainer } from "@/components/notifications/NotificationToast";
import { PageHeader } from "@/components/ui/PageHeader";
import { SectionLabel } from "@/components/ui/SectionLabel";
import { useAuthStore } from "@/stores/authStore";

interface SettingsLink {
  href: string;
  icon: React.ReactNode;
  title: string;
  description: string;
}

const settingsLinks: SettingsLink[] = [
  {
    href: "/settings/providers",
    icon: <Key className="h-5 w-5" />,
    title: "Cloud Providers",
    description: "Configure cloud provider credentials for deployments",
  },
];

const comingSoonLinks: SettingsLink[] = [
  {
    href: "#",
    icon: <User className="h-5 w-5" />,
    title: "Account",
    description: "Manage your account settings and preferences",
  },
];

export default function SettingsPage() {
  const router = useRouter();
  const { isAuthenticated, user } = useAuthStore();

  useEffect(() => {
    if (!isAuthenticated) {
      router.push("/");
    }
  }, [isAuthenticated, router]);

  if (!isAuthenticated) {
    return null;
  }

  return (
    <>
      <PageHeader
        title="Settings"
        subtitle={`Manage your account and preferences, ${user?.github_username}`}
      />

      {/* Available Settings */}
      <div className="mb-8">
        <SectionLabel className="mb-4">Available</SectionLabel>
        <div className="space-y-3">
          {settingsLinks.map((link) => (
            <Link
              key={link.href}
              href={link.href}
              className="flex items-center justify-between border border-gray-200 bg-white p-4 transition-shadow hover:shadow-md"
            >
              <div className="flex items-center gap-4">
                <div className="flex h-10 w-10 items-center justify-center bg-gray-100 text-gray-600">
                  {link.icon}
                </div>
                <div>
                  <h3 className="font-semibold text-gray-900">{link.title}</h3>
                  <p className="text-sm text-gray-500">{link.description}</p>
                </div>
              </div>
              <ChevronRight className="h-5 w-5 text-gray-400" />
            </Link>
          ))}
        </div>
      </div>

      {/* Coming Soon */}
      <div>
        <SectionLabel className="mb-4">Coming Soon</SectionLabel>
        <div className="space-y-3">
          {comingSoonLinks.map((link) => (
            <div
              key={link.title}
              className="flex items-center justify-between border border-gray-200 bg-gray-50 p-4 opacity-60"
            >
              <div className="flex items-center gap-4">
                <div className="flex h-10 w-10 items-center justify-center bg-gray-100 text-gray-400">
                  {link.icon}
                </div>
                <div>
                  <h3 className="font-semibold text-gray-600">{link.title}</h3>
                  <p className="text-sm text-gray-400">{link.description}</p>
                </div>
              </div>
              <span className="bg-gray-200 px-2 py-1 text-xs font-medium text-gray-500">
                Coming Soon
              </span>
            </div>
          ))}
        </div>
      </div>

      <ToastContainer />
    </>
  );
}
