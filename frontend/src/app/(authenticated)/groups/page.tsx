/**
 * Repository groups management page with Greptile-inspired sidebar layout.
 */

"use client";

import { Plus } from "lucide-react";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { GroupCard } from "@/components/groups/GroupCard";
import { ToastContainer } from "@/components/notifications/NotificationToast";
import { Button } from "@/components/ui/Button";
import { EmptyState } from "@/components/ui/EmptyState";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { PageHeader } from "@/components/ui/PageHeader";
import { groupsService, Group } from "@/services/groups";
import { useAuthStore } from "@/stores/authStore";
import { toast } from "@/stores/notificationStore";

export default function GroupsPage() {
  const router = useRouter();
  const { isAuthenticated } = useAuthStore();

  const [groups, setGroups] = useState<Group[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [isCreating, setIsCreating] = useState(false);
  const [newGroupName, setNewGroupName] = useState("");
  const [newGroupDescription, setNewGroupDescription] = useState("");

  const fetchGroups = useCallback(async () => {
    try {
      const data = await groupsService.list();
      setGroups(data);
    } catch (error) {
      console.error("Failed to fetch groups:", error);
      toast.error("Failed to load groups");
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!isAuthenticated) {
      router.push("/");
      return;
    }
    fetchGroups();
  }, [isAuthenticated, router, fetchGroups]);

  if (!isAuthenticated) {
    return null;
  }

  const handleCreateGroup = async () => {
    if (!newGroupName.trim()) {
      toast.error("Group name is required");
      return;
    }

    try {
      await groupsService.create({
        name: newGroupName.trim(),
        description: newGroupDescription.trim() || undefined,
      });
      toast.success("Group created");
      setIsCreating(false);
      setNewGroupName("");
      setNewGroupDescription("");
      fetchGroups();
    } catch {
      toast.error("Failed to create group");
    }
  };

  const handleDeleteGroup = async (groupId: string) => {
    if (!confirm("Are you sure you want to delete this group?")) return;

    try {
      await groupsService.delete(groupId);
      toast.success("Group deleted");
      fetchGroups();
    } catch {
      toast.error("Failed to delete group");
    }
  };

  const renderGroupsContent = () => {
    if (isLoading) {
      return (
        <div className="border border-gray-200 bg-white p-8 text-center">
          <LoadingSpinner size="lg" className="mx-auto mb-4 text-forest-500" />
          <p className="text-gray-600">Loading groups...</p>
        </div>
      );
    }

    if (groups.length === 0) {
      return (
        <EmptyState
          icon={
            <svg className="h-8 w-8" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth={2}
                d="M19 11H5m14 0a2 2 0 012 2v6a2 2 0 01-2 2H5a2 2 0 01-2-2v-6a2 2 0 012-2m14 0V9a2 2 0 00-2-2M5 11V9a2 2 0 012-2m0 0V5a2 2 0 012-2h6a2 2 0 012 2v2M7 7h10"
              />
            </svg>
          }
          title="No groups yet"
          description="Create a group to organize repositories for batch deployments."
          action={{
            label: "Create Group",
            onClick: () => setIsCreating(true),
          }}
        />
      );
    }

    return (
      <div className="grid gap-6 md:grid-cols-2 lg:grid-cols-3">
        {groups.map((group) => (
          <GroupCard key={group.id} group={group} onDelete={() => handleDeleteGroup(group.id)} />
        ))}
      </div>
    );
  };

  return (
    <>
      {/* Page Header */}
      <PageHeader
        title="Repository Groups"
        subtitle="Organize repositories for batch deployments"
        action={
          <Button variant="cta" onClick={() => setIsCreating(true)}>
            <Plus className="mr-2 h-4 w-4" />
            New Group
          </Button>
        }
      />

      {/* Create Group Form */}
      {isCreating && (
        <div className="mb-6 border border-gray-200 bg-white p-6">
          <h3 className="mb-4 font-display text-lg font-semibold text-gray-900">
            Create New Group
          </h3>
          <div className="space-y-4">
            <div>
              <label htmlFor="group-name" className="mb-1 block text-sm font-medium text-gray-700">
                Group Name
              </label>
              <input
                id="group-name"
                type="text"
                value={newGroupName}
                onChange={(e) => setNewGroupName(e.target.value)}
                placeholder="e.g., Production Apps"
                className="w-full border border-gray-300 px-3 py-2 focus:border-forest-500 focus:ring-2 focus:ring-forest-500"
              />
            </div>
            <div>
              <label
                htmlFor="group-description"
                className="mb-1 block text-sm font-medium text-gray-700"
              >
                Description (optional)
              </label>
              <textarea
                id="group-description"
                value={newGroupDescription}
                onChange={(e) => setNewGroupDescription(e.target.value)}
                placeholder="Describe the purpose of this group"
                rows={3}
                className="w-full border border-gray-300 px-3 py-2 focus:border-forest-500 focus:ring-2 focus:ring-forest-500"
              />
            </div>
            <div className="flex gap-3">
              <Button variant="cta" onClick={handleCreateGroup}>
                Create Group
              </Button>
              <Button
                variant="ghost"
                onClick={() => {
                  setIsCreating(false);
                  setNewGroupName("");
                  setNewGroupDescription("");
                }}
              >
                Cancel
              </Button>
            </div>
          </div>
        </div>
      )}

      {/* Groups List */}
      {renderGroupsContent()}

      <ToastContainer />
    </>
  );
}
