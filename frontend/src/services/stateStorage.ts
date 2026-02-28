/**
 * State Storage API service.
 * Manages user-owned S3 state storage configuration.
 */

import { api } from "./api";

export interface StateStorageConfig {
  provider: "s3" | "gcs" | "azure_blob" | "minio";
  bucket?: string;
  container_name?: string;
  region?: string;
  endpoint_url?: string;
  is_valid: boolean;
  validated_at?: string;
  created_at?: string;
  updated_at?: string;
}

export interface S3StateStorageRequest {
  config: {
    provider: "s3" | "minio";
    bucket: string;
    region: string;
    endpoint_url?: string;
    access_key_id: string;
    secret_access_key: string;
    encrypt?: boolean;
    force_path_style?: boolean;
  };
}

export interface StateStorageValidationResult {
  is_valid: boolean;
  provider: string;
  error_message?: string;
  bucket_exists: boolean;
  can_write: boolean;
  can_read: boolean;
}

class StateStorageService {
  /**
   * Get current state storage configuration.
   */
  async getConfig(): Promise<StateStorageConfig | null> {
    try {
      return await api.get<StateStorageConfig>("/api/state-storage");
    } catch {
      // 404 means no config set
      return null;
    }
  }

  /**
   * Save state storage configuration.
   */
  async saveConfig(request: S3StateStorageRequest): Promise<StateStorageConfig> {
    return api.post<StateStorageConfig>("/api/state-storage", request);
  }

  /**
   * Validate state storage configuration without saving.
   */
  async validateConfig(request: S3StateStorageRequest): Promise<StateStorageValidationResult> {
    return api.post<StateStorageValidationResult>("/api/state-storage/validate", request);
  }

  /**
   * Delete state storage configuration.
   */
  async deleteConfig(): Promise<void> {
    await api.delete("/api/state-storage");
  }
}

export const stateStorageService = new StateStorageService();
