"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

/**
 * Dashboard redirects to /chat (the Command Center).
 * Kept as a route for backwards compatibility with bookmarks/links.
 */
export default function DashboardPage() {
  const router = useRouter();

  useEffect(() => {
    router.replace("/chat");
  }, [router]);

  return null;
}
