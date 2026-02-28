/**
 * Deployments API service.
 * T086 [US1] - Deployment operations.
 */

import { Deployment, DeploymentLog } from "@/stores/deploymentStore";

import { api } from "./api";

interface CreateDeploymentParams {
  repository_url: string;
  branch?: string;
  provider: string;
  provider_credentials: Record<string, string>;
  env_values?: Record<string, string>;
  scaling_tier?: string;
  target_repo?: string;
}

interface LogsResponse {
  logs: DeploymentLog[];
  total: number;
  has_more: boolean;
}

/**
 * PR file change details.
 * T200 [GitOps]
 */
export interface PRFile {
  filename: string;
  status: string;
  additions: number;
  deletions: number;
  patch?: string;
}

/**
 * PR details for GitOps deployments.
 * T200 [GitOps]
 */
export interface PRDetails {
  pr_number: number;
  pr_url: string;
  pr_title: string;
  pr_status: "open" | "merged" | "closed";
  files: PRFile[];
  plan_output?: {
    add: number;
    change: number;
    destroy: number;
    raw: string;
  };
}

class DeploymentsService {
  /**
   * List deployments.
   */
  async list(page = 1, perPage = 20, status?: string): Promise<Deployment[]> {
    return api.get<Deployment[]>("/api/deployments", {
      params: { page, per_page: perPage, status },
    });
  }

  /**
   * Get deployment details.
   */
  async get(id: string): Promise<Deployment> {
    return api.get<Deployment>(`/api/deployments/${id}`);
  }

  /**
   * Create a new deployment.
   */
  async create(params: CreateDeploymentParams): Promise<{ task_id: string; status: string }> {
    return api.post<{ task_id: string; status: string }>("/api/deployments", params);
  }

  /**
   * Get deployment logs.
   */
  async getLogs(id: string, limit = 100, offset = 0): Promise<LogsResponse> {
    return api.get<LogsResponse>(`/api/deployments/${id}/logs`, {
      params: { limit, offset },
    });
  }

  /**
   * Cancel a deployment.
   */
  async cancel(id: string): Promise<void> {
    await api.post(`/api/deployments/${id}/cancel`);
  }

  /**
   * Redeploy an existing deployment.
   */
  async redeploy(id: string): Promise<{ task_id: string; status: string }> {
    return api.post<{ task_id: string; status: string }>(`/api/deployments/${id}/redeploy`);
  }

  /**
   * Get deployment history for rollback.
   * T158 [US5]
   */
  async getHistory(id: string): Promise<DeploymentHistoryResponse> {
    return api.get<DeploymentHistoryResponse>(`/api/deployments/${id}/history`);
  }

  /**
   * Rollback to a previous version.
   * T158 [US5]
   */
  async rollback(
    id: string,
    targetVersion: number
  ): Promise<{ task_id: string; status: string; message: string }> {
    return api.post<{ task_id: string; status: string; message: string }>(
      `/api/deployments/${id}/rollback`,
      { target_version: targetVersion }
    );
  }

  /**
   * Teardown/destroy a deployment.
   * T168 [US6]
   */
  async teardown(id: string): Promise<{ status: string; task_id: string; message: string }> {
    return api.delete<{ status: string; task_id: string; message: string }>(
      `/api/deployments/${id}`
    );
  }

  /**
   * Bulk teardown multiple deployments.
   * T168 [US6]
   */
  async bulkTeardown(
    deploymentIds: string[]
  ): Promise<{ accepted: string[]; rejected: { id: string; reason: string }[] }> {
    return api.post<{
      accepted: string[];
      rejected: { id: string; reason: string }[];
    }>("/api/deployments/bulk-teardown", { deployment_ids: deploymentIds });
  }

  /**
   * Get PR details for a GitOps deployment.
   * T200 [GitOps]
   */
  async getPRDetails(deploymentId: string): Promise<PRDetails> {
    return api.get<PRDetails>(`/api/deployments/${deploymentId}/pr`);
  }

  /**
   * Approve and merge a deployment PR.
   * T200 [GitOps]
   */
  async approvePR(deploymentId: string): Promise<{ success: boolean; message: string }> {
    return api.post<{ success: boolean; message: string }>(
      `/api/deployments/${deploymentId}/pr/approve`
    );
  }
}

/**
 * History version entry.
 * T158 [US5]
 */
export interface HistoryVersion {
  version: number;
  created_at: string;
  commit_sha: string | null;
}

/**
 * Deployment history response.
 * T158 [US5]
 */
export interface DeploymentHistoryResponse {
  versions: HistoryVersion[];
}

export const deploymentsService = new DeploymentsService();
