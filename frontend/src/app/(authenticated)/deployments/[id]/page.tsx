/**
 * Deployment detail page with Greptile-inspired sidebar layout.
 * T200 [GitOps] - Added PR review section for GitOps workflow.
 */

"use client";

import Link from "next/link";
import { useRouter, useParams } from "next/navigation";
import { useEffect, useState } from "react";

import { DeploymentHistory } from "@/components/deployment/DeploymentHistory";
import { DeploymentLogs } from "@/components/deployment/DeploymentLogs";
import { DeploymentStatusCard } from "@/components/deployment/DeploymentStatus";
import { PRReviewModal } from "@/components/deployment/PRReviewModal";
import { RollbackDialog } from "@/components/deployment/RollbackDialog";
import { TeardownDialog } from "@/components/deployment/TeardownDialog";
import { ToastContainer } from "@/components/notifications/NotificationToast";
import { Button } from "@/components/ui/Button";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { PageHeader } from "@/components/ui/PageHeader";
import { SectionLabel } from "@/components/ui/SectionLabel";
import { deploymentsService, PRDetails } from "@/services/deployments";
import { useAuthStore } from "@/stores/authStore";
import { TriggerType, useDeploymentStore } from "@/stores/deploymentStore";

function getTriggerLabel(trigger?: TriggerType): string {
  switch (trigger) {
    case "push":
      return "Automatic deployment (push)";
    case "webhook":
      return "Webhook";
    case "rollback":
      return "Rollback";
    default:
      return "Manual";
  }
}

export default function DeploymentDetailPage() {
  const router = useRouter();
  const params = useParams();
  const deploymentId = params.id as string;

  const { isAuthenticated, accessToken } = useAuthStore();
  const {
    currentDeployment,
    isLoading,
    fetchDeployment,
    connectToDeployment,
    disconnectFromDeployment,
    cancelDeployment,
  } = useDeploymentStore();

  const [activeTab, setActiveTab] = useState<"overview" | "logs">("overview");

  const [showRollbackDialog, setShowRollbackDialog] = useState(false);
  const [rollbackTargetVersion, setRollbackTargetVersion] = useState<number>(0);
  const [isRollingBack, setIsRollingBack] = useState(false);
  const [rollbackError, setRollbackError] = useState<string | null>(null);

  const [showTeardownDialog, setShowTeardownDialog] = useState(false);
  const [isTearingDown, setIsTearingDown] = useState(false);
  const [teardownError, setTeardownError] = useState<string | null>(null);

  // GitOps PR review state
  const [showPRReview, setShowPRReview] = useState(false);
  const [prDetails, setPrDetails] = useState<PRDetails | null>(null);
  const [isPRLoading, setIsPRLoading] = useState(false);
  const [isApprovingPR, setIsApprovingPR] = useState(false);

  const hasDeploymentInStore = currentDeployment?.id === deploymentId;

  // Fetch PR details when status is pending_review
  useEffect(() => {
    const fetchPRDetails = async () => {
      if (!currentDeployment) return;
      try {
        setIsPRLoading(true);
        const details = await deploymentsService.getPRDetails(currentDeployment.id);
        setPrDetails(details);
      } catch (error) {
        console.error("Failed to fetch PR details", error);
      } finally {
        setIsPRLoading(false);
      }
    };

    if (currentDeployment?.status === "pending_review" && currentDeployment?.pull_request_number) {
      fetchPRDetails();
    }
  }, [currentDeployment]);

  const handleApprovePR = async () => {
    if (!currentDeployment) return;
    try {
      setIsApprovingPR(true);
      await deploymentsService.approvePR(currentDeployment.id);
      setShowPRReview(false);
      // Refresh deployment status
      await fetchDeployment(deploymentId);
    } catch (error) {
      console.error("Failed to approve PR", error);
    } finally {
      setIsApprovingPR(false);
    }
  };

  useEffect(() => {
    if (!isAuthenticated) {
      router.push("/");
      return;
    }

    if (!hasDeploymentInStore) {
      fetchDeployment(deploymentId);
    }

    if (accessToken) {
      connectToDeployment(deploymentId, accessToken);
    }

    return () => {
      disconnectFromDeployment();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isAuthenticated, deploymentId, accessToken]);

  if (!isAuthenticated) {
    return null;
  }

  if (isLoading && !currentDeployment) {
    return (
      <div className="flex items-center justify-center py-16">
        <div className="text-center">
          <LoadingSpinner size="lg" className="mx-auto mb-4 text-forest-500" />
          <p className="text-gray-600">Loading deployment...</p>
        </div>
      </div>
    );
  }

  if (!currentDeployment) {
    return (
      <div className="flex items-center justify-center py-16">
        <div className="text-center">
          <h2 className="mb-2 font-display text-xl font-semibold text-gray-900">
            Deployment Not Found
          </h2>
          <p className="mb-4 text-gray-600">
            The deployment you&apos;re looking for doesn&apos;t exist.
          </p>
          <Link href="/chat" className="text-forest-600 hover:text-forest-700">
            Return to Chat
          </Link>
        </div>
      </div>
    );
  }

  const isInProgress = ["pending", "analyzing", "generating", "provisioning"].includes(
    currentDeployment.status
  );

  const canDelete =
    currentDeployment.status !== "destroying" && currentDeployment.status !== "destroyed";

  const handleRollbackClick = (version: number) => {
    setRollbackTargetVersion(version);
    setRollbackError(null);
    setShowRollbackDialog(true);
  };

  const handleRollbackConfirm = async () => {
    try {
      setIsRollingBack(true);
      setRollbackError(null);
      await deploymentsService.rollback(deploymentId, rollbackTargetVersion);
      setShowRollbackDialog(false);
      fetchDeployment(deploymentId);
    } catch (err) {
      setRollbackError(err instanceof Error ? err.message : "Rollback failed");
    } finally {
      setIsRollingBack(false);
    }
  };

  const handleTeardownConfirm = async () => {
    try {
      setIsTearingDown(true);
      setTeardownError(null);
      await deploymentsService.teardown(deploymentId);
      setShowTeardownDialog(false);
      fetchDeployment(deploymentId);
    } catch (err) {
      setTeardownError(err instanceof Error ? err.message : "Teardown failed");
    } finally {
      setIsTearingDown(false);
    }
  };

  return (
    <>
      {/* Deployment Header */}
      <PageHeader
        title={currentDeployment.repository_url}
        subtitle={`Branch: ${currentDeployment.branch} - ${currentDeployment.provider}`}
        action={
          <div className="flex items-center gap-2">
            {isInProgress && (
              <Button variant="danger" onClick={() => cancelDeployment(deploymentId)}>
                Cancel
              </Button>
            )}
            {canDelete && (
              <Button variant="danger" onClick={() => setShowTeardownDialog(true)}>
                Delete
              </Button>
            )}
            {currentDeployment.live_url && (
              <a href={currentDeployment.live_url} target="_blank" rel="noopener noreferrer">
                <Button variant="cta">View Site</Button>
              </a>
            )}
          </div>
        }
      />

      {/* Tabs */}
      <div className="mb-6 flex gap-4 border-b border-gray-200">
        <button
          onClick={() => setActiveTab("overview")}
          className={`border-b-2 px-1 pb-3 font-medium ${
            activeTab === "overview"
              ? "border-forest-500 text-forest-600"
              : "border-transparent text-gray-500 hover:text-gray-700"
          }`}
        >
          Overview
        </button>
        <button
          onClick={() => setActiveTab("logs")}
          className={`border-b-2 px-1 pb-3 font-medium ${
            activeTab === "logs"
              ? "border-forest-500 text-forest-600"
              : "border-transparent text-gray-500 hover:text-gray-700"
          }`}
        >
          Logs
          {currentDeployment.logs.length > 0 && (
            <span className="ml-2 bg-gray-100 px-2 py-0.5 text-xs text-gray-600">
              {currentDeployment.logs.length}
            </span>
          )}
        </button>
      </div>

      {activeTab === "overview" ? (
        <div className="space-y-6">
          {/* Status Card */}
          <DeploymentStatusCard
            status={currentDeployment.status}
            liveUrl={currentDeployment.live_url}
            errorMessage={currentDeployment.error_message}
          />

          {/* GitOps PR Review Section */}
          {currentDeployment.status === "pending_review" && (
            <div className="border border-purple-200 bg-purple-50 p-6">
              <div className="mb-4 flex items-center gap-3">
                <svg
                  className="h-5 w-5 text-purple-500"
                  fill="none"
                  viewBox="0 0 24 24"
                  stroke="currentColor"
                >
                  <path
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    strokeWidth={2}
                    d="M8 9l3 3-3 3m5 0h3M5 20h14a2 2 0 002-2V6a2 2 0 00-2-2H5a2 2 0 00-2 2v12a2 2 0 002 2z"
                  />
                </svg>
                <h3 className="font-semibold text-gray-900">Review Deployment PR</h3>
              </div>

              <p className="mb-4 text-sm text-gray-600">
                Review the generated Terraform configuration and approve to provision
                infrastructure.
              </p>

              <PRReviewContent
                isPRLoading={isPRLoading}
                prDetails={prDetails}
                pullRequestUrl={currentDeployment.pull_request_url}
                pullRequestNumber={currentDeployment.pull_request_number}
                onShowPRReview={() => setShowPRReview(true)}
              />
            </div>
          )}

          {/* Deployment Details */}
          <div className="border border-gray-200 bg-white p-6">
            <SectionLabel className="mb-4">Deployment Details</SectionLabel>
            <div className="grid gap-4 md:grid-cols-2">
              <div>
                <span className="text-sm text-gray-500">Repository</span>
                <p className="font-medium text-gray-900">{currentDeployment.repository_url}</p>
              </div>
              <div>
                <span className="text-sm text-gray-500">Branch</span>
                <p className="font-medium text-gray-900">{currentDeployment.branch}</p>
              </div>
              <div>
                <span className="text-sm text-gray-500">Provider</span>
                <p className="font-medium text-gray-900">{currentDeployment.provider}</p>
              </div>
              {currentDeployment.region && (
                <div>
                  <span className="text-sm text-gray-500">Region</span>
                  <p className="font-medium text-gray-900">{currentDeployment.region}</p>
                </div>
              )}
              <div>
                <span className="text-sm text-gray-500">Triggered by</span>
                <p className="font-medium text-gray-900">
                  {getTriggerLabel(currentDeployment.triggered_by)}
                </p>
              </div>
              {currentDeployment.commit_sha && (
                <div>
                  <span className="text-sm text-gray-500">Commit</span>
                  <p className="flex items-center gap-2 font-medium text-gray-900">
                    <code className="bg-gray-100 px-1.5 py-0.5 font-mono text-sm">
                      {currentDeployment.commit_sha.substring(0, 7)}
                    </code>
                    {currentDeployment.commit_message && (
                      <span className="max-w-xs truncate text-sm text-gray-600">
                        {currentDeployment.commit_message}
                      </span>
                    )}
                  </p>
                </div>
              )}
              {currentDeployment.version && currentDeployment.version > 1 && (
                <div>
                  <span className="text-sm text-gray-500">Version</span>
                  <p className="font-medium text-gray-900">v{currentDeployment.version}</p>
                </div>
              )}
              <div>
                <span className="text-sm text-gray-500">Created</span>
                <p className="font-medium text-gray-900">
                  {new Date(currentDeployment.created_at).toLocaleString()}
                </p>
              </div>
              {currentDeployment.updated_at && (
                <div>
                  <span className="text-sm text-gray-500">Last Updated</span>
                  <p className="font-medium text-gray-900">
                    {new Date(currentDeployment.updated_at).toLocaleString()}
                  </p>
                </div>
              )}
              <div>
                <span className="text-sm text-gray-500">Auto-deploy</span>
                <p className="font-medium text-gray-900">
                  {currentDeployment.auto_deploy_enabled ? (
                    <span className="text-green-700">Enabled</span>
                  ) : (
                    <span className="text-gray-500">Disabled</span>
                  )}
                </p>
              </div>
            </div>
          </div>

          {/* Deployment History */}
          <DeploymentHistory
            deploymentId={deploymentId}
            currentStatus={currentDeployment.status}
            onRollback={handleRollbackClick}
            isRollingBack={isRollingBack}
          />

          {/* Recent Logs Preview */}
          <div className="border border-gray-200 bg-white p-6">
            <div className="mb-4 flex items-center justify-between">
              <SectionLabel>Recent Logs</SectionLabel>
              <button
                onClick={() => setActiveTab("logs")}
                className="text-sm text-forest-600 hover:text-forest-700"
              >
                View All
              </button>
            </div>
            <DeploymentLogs logs={currentDeployment.logs.slice(-10)} />
          </div>
        </div>
      ) : (
        <div className="border border-gray-200 bg-white p-6">
          <SectionLabel className="mb-4">Deployment Logs</SectionLabel>
          <DeploymentLogs logs={currentDeployment.logs} />
        </div>
      )}

      {/* Rollback Dialog */}
      <RollbackDialog
        isOpen={showRollbackDialog}
        targetVersion={rollbackTargetVersion}
        onConfirm={handleRollbackConfirm}
        onCancel={() => {
          setShowRollbackDialog(false);
          setRollbackError(null);
        }}
        isLoading={isRollingBack}
        error={rollbackError}
      />

      {/* Teardown Dialog */}
      <TeardownDialog
        isOpen={showTeardownDialog}
        deploymentName={currentDeployment.repository_url}
        onConfirm={handleTeardownConfirm}
        onCancel={() => {
          setShowTeardownDialog(false);
          setTeardownError(null);
        }}
        isLoading={isTearingDown}
        error={teardownError}
      />

      {/* GitOps PR Review Modal */}
      {prDetails && (
        <PRReviewModal
          isOpen={showPRReview}
          onClose={() => setShowPRReview(false)}
          prNumber={prDetails.pr_number}
          prUrl={prDetails.pr_url}
          prTitle={prDetails.pr_title}
          prStatus={prDetails.pr_status}
          files={prDetails.files}
          planOutput={prDetails.plan_output}
          onApprove={handleApprovePR}
          isApproving={isApprovingPR}
        />
      )}

      <ToastContainer />
    </>
  );
}

interface PRReviewContentProps {
  isPRLoading: boolean;
  prDetails: PRDetails | null;
  pullRequestUrl?: string;
  pullRequestNumber?: number;
  onShowPRReview: () => void;
}

function PRReviewContent({
  isPRLoading,
  prDetails,
  pullRequestUrl,
  pullRequestNumber,
  onShowPRReview,
}: Readonly<PRReviewContentProps>) {
  if (isPRLoading) {
    return (
      <div className="flex items-center gap-2 text-sm text-gray-500">
        <LoadingSpinner size="sm" />
        Loading PR details...
      </div>
    );
  }

  if (prDetails) {
    return (
      <div className="space-y-3">
        {!prDetails.plan_output && (
          <div className="text-xs text-amber-600">
            Terraform plan is being generated. You can still review the code changes.
          </div>
        )}
        <div className="flex flex-wrap gap-3">
          <a
            href={prDetails.pr_url}
            target="_blank"
            rel="noopener noreferrer"
            className="flex items-center gap-1 text-sm font-medium text-purple-600 hover:text-purple-700"
          >
            View PR #{prDetails.pr_number} on GitHub
            <ExternalLinkIcon />
          </a>
          <Button variant="primary" onClick={onShowPRReview}>
            Review &amp; Approve
          </Button>
        </div>
      </div>
    );
  }

  if (pullRequestUrl) {
    return (
      <a
        href={pullRequestUrl}
        target="_blank"
        rel="noopener noreferrer"
        className="flex items-center gap-1 text-sm font-medium text-purple-600 hover:text-purple-700"
      >
        View PR #{pullRequestNumber} on GitHub
        <ExternalLinkIcon />
      </a>
    );
  }

  return null;
}

function ExternalLinkIcon() {
  return (
    <svg className="h-3 w-3" fill="none" viewBox="0 0 24 24" stroke="currentColor">
      <path
        strokeLinecap="round"
        strokeLinejoin="round"
        strokeWidth={2}
        d="M10 6H6a2 2 0 00-2 2v10a2 2 0 002 2h10a2 2 0 002-2v-4M14 4h6m0 0v6m0-6L10 14"
      />
    </svg>
  );
}
