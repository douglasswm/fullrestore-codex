"use client";

import { CheckCircle, Cloud, XCircle } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";

import { ProviderIcon } from "@/components/provider/ProviderIcon";
import { providersService, ProviderCredential } from "@/services/providers";

export function GenerativeProviderStatus() {
  const [providers, setProviders] = useState<ProviderCredential[]>([]);
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    providersService
      .list()
      .then(setProviders)
      .catch(() => setProviders([]))
      .finally(() => setIsLoading(false));
  }, []);

  if (isLoading) {
    return <div className="h-24 animate-pulse rounded bg-gray-100 dark:bg-gray-800" />;
  }

  if (providers.length === 0) {
    return (
      <div className="border border-dashed border-gray-300 p-6 text-center dark:border-gray-600">
        <Cloud className="mx-auto mb-2 h-8 w-8 text-gray-400" />
        <p className="text-sm text-gray-500 dark:text-gray-400">No cloud providers configured.</p>
        <Link
          href="/settings/providers"
          className="mt-2 inline-block text-sm font-medium text-forest-600 hover:text-forest-700"
        >
          Configure a provider
        </Link>
      </div>
    );
  }

  return (
    <div className="space-y-3">
      <h3 className="text-sm font-medium text-gray-500 dark:text-gray-400">Provider Status</h3>

      <div className="space-y-2">
        {providers.map((provider) => (
          <div
            key={provider.id}
            className="flex items-center justify-between border border-gray-200 bg-white px-4 py-3 dark:border-gray-700 dark:bg-gray-900"
          >
            <div className="flex items-center gap-3">
              <ProviderIcon provider={provider.provider} className="h-5 w-5" />
              <div>
                <div className="text-sm font-medium text-gray-900 dark:text-white">
                  {provider.provider}
                </div>
                {provider.token_hint && (
                  <div className="text-xs text-gray-500">{provider.token_hint}</div>
                )}
              </div>
            </div>

            <div className="flex items-center gap-2">
              {provider.is_valid ? (
                <span className="flex items-center gap-1 text-xs text-green-600">
                  <CheckCircle className="h-3.5 w-3.5" />
                  Connected
                </span>
              ) : (
                <span className="flex items-center gap-1 text-xs text-red-500">
                  <XCircle className="h-3.5 w-3.5" />
                  Invalid
                </span>
              )}
            </div>
          </div>
        ))}
      </div>

      <Link
        href="/settings/providers"
        className="block text-center text-xs text-gray-400 hover:text-gray-600 dark:hover:text-gray-300"
      >
        Manage providers
      </Link>
    </div>
  );
}
