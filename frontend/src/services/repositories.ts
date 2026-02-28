/**
 * Repositories API service.
 * T080 [US1] - Repository operations.
 */

import { api } from "./api";

export interface Repository {
  id: number;
  uuid?: string; // Database primary key (UUID) for API operations like chat
  full_name: string;
  name: string;
  owner: string;
  default_branch: string;
  private: boolean;
  html_url: string;
  description?: string;
}

export interface RepositoryListResponse {
  repositories: Repository[];
  total: number;
  page: number;
  per_page: number;
  has_more: boolean;
}

export interface AnalysisResult {
  project_type: string;
  detected_env_vars: string[];
  package_manager: string;
  node_version?: string;
  framework_version?: string;
  build_command?: string;
  output_directory?: string;
  has_database: boolean;
  has_docker: boolean;
  has_typescript: boolean;
  recommended_tier: string;
}

// =============================================================================
// Multi-Service Scan Types (Phase 6)
// =============================================================================

export type EnvVarClassification = "secret" | "config" | "optional";

export type DeploymentMode = "buildpack" | "dockerfile" | "compose";

export interface DetectedEnvVar {
  key: string;
  classification: EnvVarClassification;
  default_value?: string;
  source_file?: string;
  source_line?: number;
  is_required: boolean;
}

export interface DetectedService {
  name: string;
  source_dir: string;
  project_type: string;
  framework?: string;
  build_command?: string;
  start_command?: string;
  output_directory?: string;
  deployment_mode: DeploymentMode;
  dockerfile_path?: string;
  exposed_port?: number;
  detected_env_vars: DetectedEnvVar[];
  is_static: boolean;
}

export interface MonorepoAnalysis {
  is_monorepo: boolean;
  workspace_type?: string;
  services: DetectedService[];
  shared_env_vars: DetectedEnvVar[];
}

export interface Branch {
  name: string;
  is_default: boolean;
}

export interface BranchListResponse {
  branches: Branch[];
  default_branch: string;
}

class RepositoriesService {
  /**
   * List user's GitHub repositories.
   */
  async list(page = 1, perPage = 30): Promise<RepositoryListResponse> {
    return api.get<RepositoryListResponse>("/api/repositories", {
      params: { page, per_page: perPage },
    });
  }

  /**
   * Get repository details.
   */
  async get(owner: string, repo: string): Promise<Repository> {
    return api.get<Repository>(`/api/repositories/${owner}/${repo}`);
  }

  /**
   * List branches for a repository.
   */
  async listBranches(owner: string, repo: string): Promise<BranchListResponse> {
    return api.get<BranchListResponse>(`/api/repositories/${owner}/${repo}/branches`);
  }

  /**
   * Analyze a repository.
   */
  async analyze(owner: string, repo: string, branch?: string): Promise<AnalysisResult> {
    return api.post<AnalysisResult>(`/api/repositories/${owner}/${repo}/analyze`, undefined, {
      params: branch ? { branch } : undefined,
    });
  }

  /**
   * Start async repository analysis.
   */
  async analyzeAsync(
    owner: string,
    repo: string,
    branch?: string
  ): Promise<{ task_id: string; status: string }> {
    return api.post<{ task_id: string; status: string }>(
      `/api/repositories/${owner}/${repo}/analyze/async`,
      undefined,
      { params: branch ? { branch } : undefined }
    );
  }

  /**
   * Deep scan a repository for all deployable services.
   * This is the new multi-service detection endpoint.
   */
  async scan(owner: string, repo: string, branch?: string): Promise<MonorepoAnalysis> {
    return api.post<MonorepoAnalysis>(`/api/repositories/${owner}/${repo}/scan`, undefined, {
      params: branch ? { branch } : undefined,
    });
  }

  /**
   * List files in a repository.
   */
  async listFiles(
    owner: string,
    repo: string,
    branch?: string
  ): Promise<{ files: string[]; count: number; branch: string }> {
    return api.get(`/api/repositories/${owner}/${repo}/files`, {
      params: branch ? { branch } : undefined,
    });
  }
}

export const repositoriesService = new RepositoriesService();
