/**
 * Groups API service.
 * T113 [US2] - Repository groups management.
 */

import { api } from "./api";

export interface Group {
  id: string;
  name: string;
  description: string | null;
  user_id: string;
  created_at: string;
  updated_at: string;
  member_count: number;
}

export interface GroupMember {
  repository_id: string;
  repository_url: string;
  added_at: string;
}

export interface GroupDetail extends Group {
  members: GroupMember[];
}

export interface CreateGroupRequest {
  name: string;
  description?: string;
}

export interface UpdateGroupRequest {
  name?: string;
  description?: string;
}

export interface AddMemberRequest {
  repository_id: string;
}

export interface GroupDeployRequest {
  provider: string;
  provider_credentials: Record<string, string>;
  env_values?: Record<string, string>;
}

export interface GroupDeployResponse {
  deployment_ids: string[];
  failed: Array<{
    repository_id: string;
    error: string;
  }>;
}

class GroupsService {
  /**
   * List all groups for the user.
   */
  async list(): Promise<Group[]> {
    const response = await api.get<{ groups: Group[] }>("/api/groups");
    return response.groups;
  }

  /**
   * Get group details with members.
   */
  async get(groupId: string): Promise<GroupDetail> {
    return api.get<GroupDetail>(`/api/groups/${groupId}`);
  }

  /**
   * Create a new group.
   */
  async create(data: CreateGroupRequest): Promise<Group> {
    return api.post<Group>("/api/groups", data);
  }

  /**
   * Update a group.
   */
  async update(groupId: string, data: UpdateGroupRequest): Promise<Group> {
    return api.patch<Group>(`/api/groups/${groupId}`, data);
  }

  /**
   * Delete a group.
   */
  async delete(groupId: string): Promise<void> {
    await api.delete(`/api/groups/${groupId}`);
  }

  /**
   * Add repository to group.
   */
  async addMember(groupId: string, repositoryId: string): Promise<GroupMember> {
    return api.post<GroupMember>(`/api/groups/${groupId}/members`, {
      repository_id: repositoryId,
    });
  }

  /**
   * Remove repository from group.
   */
  async removeMember(groupId: string, repositoryId: string): Promise<void> {
    await api.delete(`/api/groups/${groupId}/members/${repositoryId}`);
  }

  /**
   * Deploy all repositories in a group.
   */
  async deploy(groupId: string, data: GroupDeployRequest): Promise<GroupDeployResponse> {
    return api.post<GroupDeployResponse>(`/api/groups/${groupId}/deploy`, data);
  }
}

export const groupsService = new GroupsService();
