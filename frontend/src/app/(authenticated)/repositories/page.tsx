"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

/**
 * Repositories list redirects to /chat (the Command Center).
 * Users discover repos through chat: "show me my repos".
 * Individual repo pages (/repositories/[owner]/[repo]) still work as deep links.
 */
export default function RepositoriesPage() {
  const router = useRouter();

  useEffect(() => {
    router.replace("/chat");
  }, [router]);

  return null;
}
