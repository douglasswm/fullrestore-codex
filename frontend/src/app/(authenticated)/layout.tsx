/**
 * Layout for authenticated pages - applies SidebarLayout to all child routes.
 * Handles auth hydration to prevent 401 errors on browser refresh.
 */

"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { SidebarLayout } from "@/components/layout/SidebarLayout";
import { useAuthStore } from "@/stores/authStore";

export default function AuthenticatedLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const { isAuthenticated, hasHydrated } = useAuthStore();

  useEffect(() => {
    if (hasHydrated && !isAuthenticated) {
      router.push("/");
    }
  }, [hasHydrated, isAuthenticated, router]);

  // Show loading spinner while hydrating from localStorage
  if (!hasHydrated) {
    return (
      <div className="flex h-screen items-center justify-center bg-gray-900">
        <div className="h-8 w-8 animate-spin rounded-full border-4 border-blue-600 border-t-transparent" />
      </div>
    );
  }

  // Redirect will happen in useEffect
  if (!isAuthenticated) {
    return null;
  }

  return <SidebarLayout showBanner={false}>{children}</SidebarLayout>;
}
