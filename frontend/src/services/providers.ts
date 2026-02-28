/**
 * Providers API service.
 * T104 [US2] - Provider credential management and health checks.
 */

import { api } from "./api";

export interface ProviderCredential {
  id: string;
  user_id: string;
  provider: string;
  token_hint: string | null;
  is_valid: boolean;
  validated_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface ProviderHealth {
  provider: string;
  status: "operational" | "degraded" | "outage" | "unknown";
  message: string | null;
  last_checked: string;
}

export interface ProviderInfo {
  provider: string;
  display_name: string;
  supported_regions: string[];
  supported_tiers: string[];
}

export interface CredentialFieldSchema {
  key: string;
  label: string;
  type: "text" | "password" | "textarea" | "select";
  placeholder?: string;
  help_url?: string;
  required: boolean;
  options?: { value: string; label: string }[];
  validation?: {
    pattern?: string;
    min_length?: number;
    max_length?: number;
    error_message?: string;
  };
}

export interface ProviderSchema {
  provider: string;
  display_name: string;
  description: string;
  icon: string;
  docs_url: string;
  status: "available" | "coming_soon" | "beta";
  credential_fields: CredentialFieldSchema[];
  supported_regions: string[];
  default_region: string;
}

export interface ProvidersListResponse {
  credentials: ProviderCredential[];
}

export interface AddCredentialRequest {
  provider: string;
  credentials: Record<string, string>;
}

export interface VerifyCredentialRequest {
  credentials: Record<string, string>;
}

/**
 * Extract token from provider-specific credential keys.
 */
function extractToken(credentials: Record<string, string>): string | undefined {
  return credentials["do_token"] || credentials["api_token"] || credentials["token"];
}

class ProvidersService {
  /**
   * List all configured providers for the user.
   */
  async list(): Promise<ProviderCredential[]> {
    const response = await api.get<ProvidersListResponse>("/api/providers");
    return response.credentials;
  }

  /**
   * Add provider credentials.
   */
  async addCredential(
    provider: string,
    credentials: Record<string, string>
  ): Promise<ProviderCredential> {
    const token = extractToken(credentials);
    return api.post<ProviderCredential>("/api/providers", { provider, token });
  }

  /**
   * Verify provider credentials without saving.
   */
  async verifyCredential(
    provider: string,
    credentials: Record<string, string>
  ): Promise<{ valid: boolean; message: string }> {
    const token = extractToken(credentials);
    const account_id = credentials["account_id"] || null;

    const result = await api.post<{
      is_valid: boolean;
      error_message: string | null;
    }>(`/api/providers/${provider}/verify`, { token, account_id });

    return {
      valid: result.is_valid,
      message: result.error_message || "",
    };
  }

  /**
   * Delete provider credentials by credential ID.
   */
  async deleteCredential(credentialId: string): Promise<void> {
    await api.delete(`/api/providers/${credentialId}`);
  }

  /**
   * Get provider health status.
   * Transforms array response to object keyed by provider name.
   */
  async getHealth(): Promise<Record<string, ProviderHealth>> {
    const healthArray = await api.get<ProviderHealth[]>("/api/providers/health");
    return Object.fromEntries(healthArray.map((h) => [h.provider, h]));
  }

  /**
   * Get supported provider info.
   */
  async getProviderInfo(): Promise<ProviderInfo[]> {
    return api.get<ProviderInfo[]>("/api/providers/info");
  }

  /**
   * Get provider schemas for dynamic UI generation.
   * Returns credential field definitions per provider.
   */
  async getProviderSchemas(): Promise<ProviderSchema[]> {
    return api.get<ProviderSchema[]>("/api/providers/schema");
  }
}

export const providersService = new ProvidersService();
