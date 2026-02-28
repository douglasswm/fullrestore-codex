"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

/**
 * Infrastructure page redirects to /chat (the Command Center).
 * Users access infrastructure via chat: "show me my infrastructure".
 */
export default function InfrastructurePage() {
  const router = useRouter();

  useEffect(() => {
    router.replace("/chat");
  }, [router]);

  return null;
}
