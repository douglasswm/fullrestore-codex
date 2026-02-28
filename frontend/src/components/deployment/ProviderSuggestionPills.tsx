/**
 * ProviderSuggestionPills component for Context Lake UX (Phase 11).
 * Displays clickable provider suggestion pills for deployment target selection.
 * When user doesn't specify a provider, the agent infers the best provider and presents options.
 */

"use client";

import { AlertCircle, CheckCircle, Loader2, Sparkles } from "lucide-react";
import { useState } from "react";

import { ProviderIcon } from "@/components/provider/ProviderIcon";
import { cn } from "@/lib/utils";
import type { ProviderSuggestion } from "@/stores/deploymentStore";

interface ProviderSuggestionPillsProps {
  suggestions: ProviderSuggestion[];
  onSelect: (provider: string, service: string) => void;
  isSelecting?: boolean;
  /** Optional: Whether user has credentials for each provider */
  credentialStatus?: Record<string, boolean>;
}

/**
 * ProviderSuggestionPills displays clickable provider suggestions.
 */
export function ProviderSuggestionPills({
  suggestions,
  onSelect,
  isSelecting = false,
  credentialStatus,
}: ProviderSuggestionPillsProps): React.ReactElement {
  const [hoveredProvider, setHoveredProvider] = useState<string | null>(null);
  const [selectingProvider, setSelectingProvider] = useState<string | null>(null);

  const handleSelect = (provider: string, service: string) => {
    setSelectingProvider(`${provider}-${service}`);
    onSelect(provider, service);
  };

  return (
    <div className="my-4">
      <p className="mb-3 flex items-center gap-2 text-sm text-gray-600 dark:text-gray-400">
        <Sparkles className="h-4 w-4 text-purple-500" />
        Based on your project, I recommend these deployment options:
      </p>

      <div className="flex flex-wrap gap-2">
        {suggestions.map((suggestion) => {
          const key = `${suggestion.provider}-${suggestion.service}`;
          const isHovered = hoveredProvider === key;
          const isThisSelecting = selectingProvider === key && isSelecting;
          const hasCredentials = credentialStatus?.[suggestion.provider];

          return (
            <button
              key={key}
              onClick={() => handleSelect(suggestion.provider, suggestion.service)}
              onMouseEnter={() => setHoveredProvider(key)}
              onMouseLeave={() => setHoveredProvider(null)}
              disabled={isSelecting}
              className={cn(
                "group relative flex items-center gap-2 border-2 px-4 py-2 transition-all duration-200",
                suggestion.recommended
                  ? "dark:bg-forest-950 dark:hover:bg-forest-900 border-forest-500 bg-forest-50 hover:bg-forest-100"
                  : "border-gray-200 bg-white hover:border-gray-300 hover:bg-gray-50 dark:border-gray-700 dark:bg-gray-800 dark:hover:border-gray-600 dark:hover:bg-gray-700",
                isSelecting ? "cursor-not-allowed opacity-50" : "cursor-pointer"
              )}
            >
              {/* Provider icon */}
              <ProviderIcon
                provider={suggestion.provider}
                className={
                  suggestion.recommended
                    ? "text-forest-600 dark:text-forest-400"
                    : "text-gray-600 dark:text-gray-400"
                }
              />

              {/* Display name */}
              <span
                className={cn(
                  "font-medium",
                  suggestion.recommended
                    ? "text-forest-700 dark:text-forest-300"
                    : "text-gray-700 dark:text-gray-300"
                )}
              >
                {suggestion.displayName}
              </span>

              {/* Credential status indicator */}
              {credentialStatus !== undefined &&
                (hasCredentials ? (
                  <CheckCircle
                    className="h-4 w-4 text-green-500"
                    aria-label="Credentials configured"
                  />
                ) : (
                  <AlertCircle
                    className="h-4 w-4 text-amber-500"
                    aria-label="Credentials required"
                  />
                ))}

              {/* Recommended badge */}
              {suggestion.recommended && (
                <span className="dark:bg-forest-900 ml-1 bg-forest-100 px-2 py-0.5 text-xs font-medium text-forest-700 dark:text-forest-300">
                  Recommended
                </span>
              )}

              {/* Estimated cost */}
              {suggestion.estimatedCost && (
                <span className="ml-1 text-xs text-gray-500 dark:text-gray-400">
                  {suggestion.estimatedCost}
                </span>
              )}

              {/* Loading indicator for this button */}
              {isThisSelecting && <Loader2 className="h-4 w-4 animate-spin text-forest-600" />}

              {/* Expanded tooltip on hover */}
              {isHovered && !isSelecting && (
                <div className="absolute bottom-full left-1/2 z-10 mb-2 w-64 -translate-x-1/2 bg-gray-900 p-3 text-sm text-white shadow-lg">
                  <p>{suggestion.reason}</p>
                  {!hasCredentials && credentialStatus !== undefined && (
                    <p className="mt-2 flex items-center gap-1 text-xs text-amber-300">
                      <AlertCircle className="h-3 w-3" />
                      Credentials required for this provider
                    </p>
                  )}
                  {/* Arrow pointing down */}
                  <div className="absolute bottom-0 left-1/2 -translate-x-1/2 translate-y-full">
                    <div className="border-8 border-transparent border-t-gray-900" />
                  </div>
                </div>
              )}
            </button>
          );
        })}
      </div>

      {/* Loading state after selection */}
      {isSelecting && (
        <div className="mt-3 flex items-center gap-2 text-sm text-blue-600 dark:text-blue-400">
          <Loader2 className="h-4 w-4 animate-spin" />
          <span>Preparing deployment...</span>
        </div>
      )}
    </div>
  );
}

/**
 * Fallback component when no specific suggestions available.
 */
export function GenericProviderFallback({
  onSelect,
  isSelecting,
}: {
  onSelect: (provider: string, service: string) => void;
  isSelecting?: boolean;
}): React.ReactElement {
  return (
    <div className="my-4 border border-gray-200 bg-gray-50 p-4 dark:border-gray-700 dark:bg-gray-800">
      <p className="mb-3 text-sm text-gray-600 dark:text-gray-400">
        I couldn&apos;t detect a specific framework. Choose a deployment target:
      </p>
      <div className="flex flex-wrap gap-2">
        <button
          onClick={() => onSelect("digitalocean", "droplet")}
          disabled={isSelecting}
          className={cn(
            "flex items-center gap-2 border border-gray-300 bg-white px-4 py-2 hover:bg-gray-50 dark:border-gray-600 dark:bg-gray-800 dark:text-gray-200 dark:hover:bg-gray-700",
            isSelecting && "cursor-not-allowed opacity-50"
          )}
        >
          <ProviderIcon provider="digitalocean" className="text-blue-600" />
          DigitalOcean Droplet
        </button>
        <button
          onClick={() => onSelect("aws", "ec2")}
          disabled={isSelecting}
          className={cn(
            "flex items-center gap-2 border border-gray-300 bg-white px-4 py-2 hover:bg-gray-50 dark:border-gray-600 dark:bg-gray-800 dark:text-gray-200 dark:hover:bg-gray-700",
            isSelecting && "cursor-not-allowed opacity-50"
          )}
        >
          <ProviderIcon provider="aws" className="text-amber-600" />
          AWS EC2
        </button>
        <button
          onClick={() => onSelect("docker", "compose")}
          disabled={isSelecting}
          className={cn(
            "flex items-center gap-2 border border-gray-300 bg-white px-4 py-2 hover:bg-gray-50 dark:border-gray-600 dark:bg-gray-800 dark:text-gray-200 dark:hover:bg-gray-700",
            isSelecting && "cursor-not-allowed opacity-50"
          )}
        >
          <ProviderIcon provider="docker" className="h-5 w-5 text-blue-500" />
          Docker Compose
        </button>
      </div>
    </div>
  );
}

export default ProviderSuggestionPills;
