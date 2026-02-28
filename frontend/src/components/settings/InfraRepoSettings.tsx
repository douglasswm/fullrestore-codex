/**
 * InfraRepoSettings component for GitOps configuration (Phase 8).
 * Allows users to choose where FullRestore stores generated Terraform code.
 */

"use client";

import { Building, GitBranch, Loader2, User } from "lucide-react";
import { useState } from "react";

export type InfraRepoType = "personal" | "org" | "existing";

export interface InfraRepoConfig {
  type: InfraRepoType;
  orgName?: string;
  existingRepoUrl?: string;
}

interface Organization {
  login: string;
  avatar_url?: string;
}

interface InfraRepoSettingsProps {
  currentRepo?: string;
  username: string;
  organizations?: Organization[];
  onSave: (config: InfraRepoConfig) => Promise<void>;
}

/**
 * Radio option component for repo type selection.
 */
function RadioOption({
  value,
  selected,
  onSelect,
  children,
}: {
  value: InfraRepoType;
  selected: boolean;
  onSelect: (value: InfraRepoType) => void;
  children: React.ReactNode;
}): React.ReactElement {
  return (
    <label
      className={`flex cursor-pointer items-start gap-3 border p-3 transition-colors ${
        selected ? "border-forest-500 bg-forest-50" : "border-gray-200 hover:border-gray-300"
      }`}
    >
      <input
        type="radio"
        checked={selected}
        onChange={() => onSelect(value)}
        className="mt-1 h-4 w-4 text-forest-600 focus:ring-forest-500"
      />
      <div className="flex-1">{children}</div>
    </label>
  );
}

/**
 * InfraRepoSettings allows users to configure their infrastructure repository.
 */
export function InfraRepoSettings({
  currentRepo,
  username,
  organizations = [],
  onSave,
}: InfraRepoSettingsProps): React.ReactElement {
  const [repoType, setRepoType] = useState<InfraRepoType>("personal");
  const [selectedOrg, setSelectedOrg] = useState<string>(organizations[0]?.login || "");
  const [existingRepo, setExistingRepo] = useState<string>("");
  const [isSaving, setIsSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSave = async () => {
    setIsSaving(true);
    setError(null);
    try {
      await onSave({
        type: repoType,
        orgName: repoType === "org" ? selectedOrg : undefined,
        existingRepoUrl: repoType === "existing" ? existingRepo : undefined,
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save configuration");
    } finally {
      setIsSaving(false);
    }
  };

  const isValid =
    repoType === "personal" ||
    (repoType === "org" && selectedOrg) ||
    (repoType === "existing" && existingRepo.trim());

  return (
    <div className="space-y-4">
      <div>
        <h3 className="font-medium text-gray-900">Infrastructure Repository</h3>
        <p className="mt-1 text-sm text-gray-600">
          Choose where FullRestore stores generated Terraform code for your deployments.
        </p>
      </div>

      <div className="space-y-2">
        {/* Personal account option */}
        <RadioOption value="personal" selected={repoType === "personal"} onSelect={setRepoType}>
          <div className="flex items-center gap-2">
            <User className="h-4 w-4 text-gray-500" />
            <span className="font-medium">Personal account</span>
          </div>
          <p className="mt-1 text-sm text-gray-500">{username}/fullrestore-infra</p>
        </RadioOption>

        {/* Organization option */}
        <RadioOption value="org" selected={repoType === "org"} onSelect={setRepoType}>
          <div className="flex items-center gap-2">
            <Building className="h-4 w-4 text-gray-500" />
            <span className="font-medium">Organization</span>
          </div>
          {repoType === "org" && (
            <div className="mt-2">
              {organizations.length > 0 ? (
                <select
                  value={selectedOrg}
                  onChange={(e) => setSelectedOrg(e.target.value)}
                  className="w-full border border-gray-300 px-3 py-2 text-sm focus:border-forest-500 focus:outline-none focus:ring-1 focus:ring-forest-500"
                >
                  {organizations.map((org) => (
                    <option key={org.login} value={org.login}>
                      {org.login}
                    </option>
                  ))}
                </select>
              ) : (
                <p className="text-sm text-gray-500">No organizations available</p>
              )}
              {selectedOrg && (
                <p className="mt-1 text-xs text-gray-400">{selectedOrg}/fullrestore-infra</p>
              )}
            </div>
          )}
        </RadioOption>

        {/* Existing repo option */}
        <RadioOption value="existing" selected={repoType === "existing"} onSelect={setRepoType}>
          <div className="flex items-center gap-2">
            <GitBranch className="h-4 w-4 text-gray-500" />
            <span className="font-medium">Use existing repository</span>
          </div>
          {repoType === "existing" && (
            <div className="mt-2">
              <input
                type="text"
                value={existingRepo}
                onChange={(e) => setExistingRepo(e.target.value)}
                placeholder="https://github.com/owner/repo"
                className="w-full border border-gray-300 px-3 py-2 text-sm focus:border-forest-500 focus:outline-none focus:ring-1 focus:ring-forest-500"
              />
              <p className="mt-1 text-xs text-gray-400">
                Enter the full URL of an existing repository you control
              </p>
            </div>
          )}
        </RadioOption>
      </div>

      {/* Current configuration display */}
      {currentRepo && (
        <div className="border border-green-200 bg-green-50 p-3 text-sm">
          <span className="text-green-700">Currently using: </span>
          <a
            href={currentRepo}
            target="_blank"
            rel="noopener noreferrer"
            className="font-mono text-green-800 hover:underline"
          >
            {currentRepo}
          </a>
        </div>
      )}

      {/* Error display */}
      {error && (
        <div className="border border-red-200 bg-red-50 p-3 text-sm text-red-700">{error}</div>
      )}

      {/* Save button */}
      <button
        onClick={handleSave}
        disabled={!isValid || isSaving}
        className={`px-4 py-2 text-sm font-medium text-white transition-colors ${
          isValid && !isSaving
            ? "bg-forest-600 hover:bg-forest-700"
            : "cursor-not-allowed bg-gray-400"
        }`}
      >
        {isSaving ? (
          <span className="flex items-center gap-2">
            <Loader2 className="h-4 w-4 animate-spin" />
            Saving...
          </span>
        ) : (
          "Save Configuration"
        )}
      </button>
    </div>
  );
}

export default InfraRepoSettings;
