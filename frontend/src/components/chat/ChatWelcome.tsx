"use client";

import {
  AlertTriangle,
  DollarSign,
  Key,
  Layers,
  MessageSquare,
  Rocket,
  Server,
  Sparkles,
} from "lucide-react";
import { useEffect, useState } from "react";

import { DeploymentCard } from "@/components/deployment/DeploymentCard";
import { providersService, ProviderCredential } from "@/services/providers";
import { Repository, repositoriesService } from "@/services/repositories";
import { useAuthStore } from "@/stores/authStore";
import { useChatStore } from "@/stores/chatStore";
import { useDeploymentStore } from "@/stores/deploymentStore";

interface SmartPrompt {
  text: string;
  icon: React.FC<{ className?: string }>;
}

function getSmartPrompts(
  deployments: { status: string; repository_url?: string }[],
  providers: ProviderCredential[]
): SmartPrompt[] {
  const prompts: SmartPrompt[] = [];

  if (providers.length === 0) {
    prompts.push({ text: "Help me configure a cloud provider", icon: Key });
  }

  if (deployments.length === 0) {
    prompts.push({ text: "Deploy my first application", icon: Rocket });
  }

  const failed = deployments.filter((d) => d.status === "failed");
  if (failed.length > 0) {
    const failedRepo = failed[0].repository_url || "my last deployment";
    prompts.push({
      text: `Why did ${failedRepo} fail?`,
      icon: AlertTriangle,
    });
  }

  const live = deployments.filter((d) => d.status === "live");
  if (live.length > 0) {
    prompts.push({ text: "Show me my infrastructure", icon: Server });
    prompts.push({ text: "What's my monthly cost?", icon: DollarSign });
  }

  prompts.push({ text: "Show me all my deployments", icon: Layers });

  return prompts.slice(0, 4);
}

export function ChatWelcome() {
  const { isAuthenticated } = useAuthStore();
  const { createSession, sendMessage } = useChatStore();
  const { deployments, fetchDeployments } = useDeploymentStore();

  const [repositories, setRepositories] = useState<Repository[]>([]);
  const [selectedRepo, setSelectedRepo] = useState<string>("");
  const [isLoading, setIsLoading] = useState(false);
  const [isCreating, setIsCreating] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [providers, setProviders] = useState<ProviderCredential[]>([]);

  useEffect(() => {
    if (!isAuthenticated) return;

    const fetchData = async () => {
      setIsLoading(true);
      setLoadError(null);
      try {
        const [repoResponse, providerList] = await Promise.all([
          repositoriesService.list(1, 100),
          providersService.list().catch(() => []),
        ]);

        const reposWithUuid = repoResponse.repositories.filter((r) => r.uuid);
        setRepositories(reposWithUuid);
        if (reposWithUuid.length > 0) {
          setSelectedRepo(reposWithUuid[0].uuid!);
        }
        setProviders(providerList);
      } catch (err) {
        setLoadError(err instanceof Error ? err.message : "Failed to load repositories");
      } finally {
        setIsLoading(false);
      }
    };

    fetchData();
    fetchDeployments();
  }, [isAuthenticated, fetchDeployments]);

  const handleStartChat = async () => {
    if (!selectedRepo) return;

    setIsCreating(true);
    try {
      await createSession(selectedRepo);
    } catch {
      // Error is handled in store
    } finally {
      setIsCreating(false);
    }
  };

  const handlePromptClick = async (promptText: string) => {
    if (!selectedRepo) return;

    setIsCreating(true);
    try {
      await createSession(selectedRepo);
      // Auto-send the prompt as the first message
      await sendMessage(promptText);
    } catch {
      // Error is handled in store
    } finally {
      setIsCreating(false);
    }
  };

  const liveCount = deployments.filter((d) => d.status === "live").length;
  const failedCount = deployments.filter((d) => d.status === "failed").length;
  const recentDeployments = deployments.slice(0, 3);
  const smartPrompts = getSmartPrompts(deployments, providers);

  return (
    <div className="flex flex-1 flex-col items-center overflow-y-auto p-8">
      <div className="w-full max-w-2xl">
        {/* Header */}
        <div className="mb-8 text-center">
          <div className="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-full bg-forest-500/10">
            <Sparkles className="h-7 w-7 text-forest-500" />
          </div>
          <h2 className="mb-1 text-2xl font-bold text-gray-900 dark:text-white">
            What would you like to deploy?
          </h2>
          <p className="text-gray-500 dark:text-gray-400">
            Describe your intent and I&apos;ll handle the infrastructure.
          </p>
        </div>

        {/* Stats Bar */}
        {deployments.length > 0 && (
          <div className="mb-6 grid grid-cols-3 gap-3">
            <div className="border border-gray-200 bg-white px-4 py-3 text-center dark:border-gray-700 dark:bg-gray-900">
              <div className="text-lg font-bold text-gray-900 dark:text-white">
                {deployments.length}
              </div>
              <div className="text-xs text-gray-500">Total</div>
            </div>
            <div className="border border-gray-200 bg-white px-4 py-3 text-center dark:border-gray-700 dark:bg-gray-900">
              <div className="text-lg font-bold text-forest-600">{liveCount}</div>
              <div className="text-xs text-gray-500">Live</div>
            </div>
            <div className="border border-gray-200 bg-white px-4 py-3 text-center dark:border-gray-700 dark:bg-gray-900">
              <div
                className={`text-lg font-bold ${failedCount > 0 ? "text-red-600" : "text-gray-900 dark:text-white"}`}
              >
                {failedCount}
              </div>
              <div className="text-xs text-gray-500">Failed</div>
            </div>
          </div>
        )}

        {/* Repository selector */}
        <div className="mb-6">
          <label
            htmlFor="repo-select"
            className="mb-2 block text-sm font-medium text-gray-700 dark:text-gray-300"
          >
            Select a repository
          </label>

          {isLoading ? (
            <div className="h-10 animate-pulse rounded-md bg-gray-200 dark:bg-gray-700" />
          ) : loadError ? (
            <div className="text-sm text-red-500">{loadError}</div>
          ) : repositories.length === 0 ? (
            <div className="text-sm text-gray-500">
              No repositories found. Please connect a repository first.
            </div>
          ) : (
            <select
              id="repo-select"
              value={selectedRepo}
              onChange={(e) => setSelectedRepo(e.target.value)}
              className="w-full border border-gray-300 bg-white px-3 py-2 text-gray-900 focus:border-forest-500 focus:outline-none focus:ring-1 focus:ring-forest-500 dark:border-gray-600 dark:bg-gray-800 dark:text-white"
            >
              {repositories.map((repo) => (
                <option key={repo.uuid} value={repo.uuid}>
                  {repo.full_name}
                </option>
              ))}
            </select>
          )}
        </div>

        {/* Start button */}
        <div className="mb-8 text-center">
          <button
            onClick={handleStartChat}
            disabled={!selectedRepo || isCreating || isLoading}
            className="inline-flex items-center gap-2 bg-forest-500 px-6 py-3 font-medium text-white transition-colors hover:bg-forest-600 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {isCreating ? (
              <>
                <div className="h-4 w-4 animate-spin rounded-full border-2 border-white border-t-transparent" />
                Starting...
              </>
            ) : (
              <>
                <MessageSquare className="h-4 w-4" />
                Start Chat
              </>
            )}
          </button>
        </div>

        {/* Smart prompts */}
        <div className="mb-8">
          <p className="mb-3 text-center text-sm text-gray-500 dark:text-gray-400">
            Or try one of these:
          </p>
          <div className="grid grid-cols-2 gap-2">
            {smartPrompts.map((prompt) => (
              <button
                key={prompt.text}
                onClick={() => handlePromptClick(prompt.text)}
                disabled={!selectedRepo || isCreating}
                className="dark:hover:bg-forest-950 flex items-center gap-2 border border-gray-200 bg-white px-3 py-2.5 text-left text-sm text-gray-700 transition-colors hover:border-forest-300 hover:bg-forest-50 disabled:cursor-not-allowed disabled:opacity-50 dark:border-gray-700 dark:bg-gray-900 dark:text-gray-300 dark:hover:border-forest-700"
              >
                <prompt.icon className="h-4 w-4 shrink-0 text-forest-500" />
                <span>{prompt.text}</span>
              </button>
            ))}
          </div>
        </div>

        {/* Recent Deployments */}
        {recentDeployments.length > 0 && (
          <div>
            <h3 className="mb-3 text-sm font-medium text-gray-500 dark:text-gray-400">
              Recent Deployments
            </h3>
            <div className="space-y-2">
              {recentDeployments.map((deployment) => (
                <DeploymentCard key={deployment.id} deployment={deployment} />
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
