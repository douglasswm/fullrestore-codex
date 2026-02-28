/**
 * Infrastructure API service.
 * T133 [US3] - Infrastructure state operations.
 */

import { api } from "./api";

export interface InfrastructureState {
  id: string;
  user_id: string;
  deployment_id: string;
  provider: string;
  resource_type: string;
  resource_id: string;
  state_data: Record<string, unknown>;
  is_healthy: boolean;
  has_drift: boolean;
  last_synced_at: string;
  created_at: string;
  updated_at: string;
}

export interface ProviderSummary {
  provider: string;
  resource_count: number;
  healthy_count: number;
  deployment_count: number;
}

export interface InfrastructureDashboard {
  providers: ProviderSummary[];
  total_deployments: number;
  total_resources: number;
  healthy_resources: number;
  drift_count: number;
  last_synced_at: string | null;
}

export interface DriftDifference {
  field: string;
  expected: unknown;
  actual: unknown;
}

export interface DriftCheckResult {
  deployment_id: string;
  has_drift: boolean;
  checked_at: string;
  differences: DriftDifference[];
}

export interface SyncRequest {
  deployment_ids?: string[];
  force?: boolean;
}

export interface SyncResponse {
  synced_count: number;
  errors: Array<{ deployment_id: string; error: string }>;
  synced_at: string;
}

export interface ExportRequest {
  format: "json" | "yaml" | "csv" | "terraform";
  deployment_ids?: string[];
}

export interface ExportResponse {
  export_url: string;
  metadata: {
    exported_at: string;
    format: string;
    size_bytes: number;
  };
}

export interface ExportRecord {
  id: string;
  format: string;
  content_type: string;
  created_at: string;
  size_bytes: number;
  download_url: string | null;
}

interface InfrastructureListResponse {
  states: InfrastructureState[];
  total: number;
}

interface ExportListResponse {
  exports: ExportRecord[];
  total: number;
}

class InfrastructureService {
  /**
   * Get all infrastructure states.
   */
  async getStates(provider?: string): Promise<InfrastructureState[]> {
    const response = await api.get<InfrastructureListResponse>("/api/infrastructure", {
      params: provider ? { provider } : undefined,
    });
    return response.states;
  }

  /**
   * Get infrastructure dashboard summary.
   */
  async getSummary(): Promise<InfrastructureDashboard> {
    return api.get<InfrastructureDashboard>("/api/infrastructure/summary");
  }

  /**
   * Trigger infrastructure sync.
   */
  async sync(request: SyncRequest = {}): Promise<SyncResponse> {
    return api.post<SyncResponse>("/api/infrastructure/sync", request);
  }

  /**
   * Check drift for a deployment.
   */
  async checkDrift(deploymentId: string): Promise<DriftCheckResult> {
    return api.get<DriftCheckResult>(`/api/infrastructure/drift/${deploymentId}`);
  }

  /**
   * Export infrastructure state.
   */
  async export(request: ExportRequest): Promise<ExportResponse> {
    return api.post<ExportResponse>("/api/infrastructure/export", request);
  }

  /**
   * List previous exports.
   */
  async listExports(limit = 50): Promise<ExportRecord[]> {
    const response = await api.get<ExportListResponse>("/api/infrastructure/exports", {
      params: { limit },
    });
    return response.exports;
  }

  /**
   * Download an export.
   */
  async downloadExport(exportId: string): Promise<Blob> {
    const response = await fetch(
      `${process.env.NEXT_PUBLIC_API_URL}/api/infrastructure/exports/${exportId}/download`,
      {
        headers: {
          Authorization: `Bearer ${api.getToken()}`,
        },
      }
    );
    if (!response.ok) {
      throw new Error(`Download failed: ${response.status}`);
    }
    return response.blob();
  }

  /**
   * Delete an export.
   */
  async deleteExport(exportId: string): Promise<void> {
    await api.delete(`/api/infrastructure/exports/${exportId}`);
  }
}

export const infrastructureService = new InfrastructureService();
