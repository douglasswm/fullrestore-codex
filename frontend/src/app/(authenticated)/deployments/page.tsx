/**
 * Deployments list page with status filtering.
 * Shows all deployments with ability to filter by status.
 */

"use client";

import { Rocket } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";

import { DeploymentCard } from "@/components/deployment/DeploymentCard";
import { ToastContainer } from "@/components/notifications/NotificationToast";
import { Button } from "@/components/ui/Button";
import { EmptyState } from "@/components/ui/EmptyState";
import { FilterDropdown } from "@/components/ui/FilterDropdown";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { PageHeader } from "@/components/ui/PageHeader";
import { DeploymentStatus, useDeploymentStore } from "@/stores/deploymentStore";

const STATUS_OPTIONS = [
  { value: "all", label: "All Statuses" },
  { value: "live", label: "Live" },
  { value: "provisioning", label: "Provisioning" },
  { value: "analyzing", label: "Analyzing" },
  { value: "pending", label: "Pending" },
  { value: "failed", label: "Failed" },
  { value: "destroyed", label: "Destroyed" },
];

export default function DeploymentsPage() {
  const { deployments, isLoading, fetchDeployments } = useDeploymentStore();
  const [statusFilter, setStatusFilter] = useState("all");

  useEffect(() => {
    fetchDeployments();
  }, [fetchDeployments]);

  const filteredDeployments =
    statusFilter === "all"
      ? deployments
      : deployments.filter((d) => d.status === (statusFilter as DeploymentStatus));

  return (
    <>
      <PageHeader
        title="Deployments"
        subtitle="View and manage all your deployments"
        action={
          <Link href="/chat">
            <Button variant="cta">
              <Rocket className="mr-2 h-4 w-4" />
              New Deployment
            </Button>
          </Link>
        }
      />

      {/* Filters */}
      <div className="mb-6">
        <FilterDropdown
          label="Status"
          options={STATUS_OPTIONS}
          value={statusFilter}
          onChange={setStatusFilter}
        />
      </div>

      {/* Content */}
      {isLoading && deployments.length === 0 ? (
        <div className="border border-gray-200 bg-white p-8 text-center">
          <LoadingSpinner size="lg" className="mx-auto mb-4 text-forest-500" />
          <p className="text-gray-500">Loading deployments...</p>
        </div>
      ) : filteredDeployments.length === 0 ? (
        <EmptyState
          icon={<Rocket className="h-8 w-8" />}
          title={statusFilter === "all" ? "No deployments yet" : `No ${statusFilter} deployments`}
          description={
            statusFilter === "all"
              ? "Get started by deploying your first application."
              : "Try changing the status filter to see other deployments."
          }
          action={
            statusFilter === "all"
              ? {
                  label: "Deploy Now",
                  href: "/chat",
                }
              : {
                  label: "Clear Filter",
                  onClick: () => setStatusFilter("all"),
                }
          }
        />
      ) : (
        <div className="space-y-4">
          {filteredDeployments.map((deployment) => (
            <DeploymentCard key={deployment.id} deployment={deployment} />
          ))}
        </div>
      )}

      <ToastContainer />
    </>
  );
}
