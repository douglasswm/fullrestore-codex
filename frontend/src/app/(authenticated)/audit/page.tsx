/**
 * Audit Dashboard page for compliance reports and change history.
 * T210 [GitOps Phase 7] - Enterprise audit dashboard.
 */

"use client";

import {
  Calendar,
  Download,
  ExternalLink,
  GitCommit,
  GitPullRequest,
  Plus,
  RefreshCw,
  Shield,
  Trash2,
  User,
  Wrench,
} from "lucide-react";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { ToastContainer } from "@/components/notifications/NotificationToast";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { EmptyState } from "@/components/ui/EmptyState";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { PageHeader } from "@/components/ui/PageHeader";
import { StatCard } from "@/components/ui/StatCard";
import { api } from "@/services/api";
import { useAuthStore } from "@/stores/authStore";
import { toast } from "@/stores/notificationStore";

interface AuditEntry {
  timestamp: string;
  action: string;
  actor: string;
  resource_type: string;
  resource_name: string;
  commit_sha: string;
  pr_number: number | null;
  details: Record<string, unknown>;
}

interface ComplianceReport {
  generated_at: string;
  period_start: string;
  period_end: string;
  entries: AuditEntry[];
  summary: {
    total_changes: number;
    deployments_created: number;
    deployments_modified: number;
    deployments_deployed: number;
    deployments_destroyed: number;
    unique_actors: number;
  };
}

function formatDate(dateString: string): string {
  const date = new Date(dateString);
  return date.toLocaleDateString("en-US", {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function getActionIcon(action: string) {
  switch (action) {
    case "created":
      return <Plus className="h-4 w-4 text-green-600" />;
    case "deployed":
      return <GitCommit className="h-4 w-4 text-blue-600" />;
    case "modified":
      return <Wrench className="h-4 w-4 text-amber-600" />;
    case "destroyed":
      return <Trash2 className="h-4 w-4 text-red-600" />;
    default:
      return <GitCommit className="h-4 w-4 text-gray-600" />;
  }
}

function getActionBadgeVariant(
  action: string
): "success" | "warning" | "danger" | "info" | "default" {
  switch (action) {
    case "created":
      return "success";
    case "deployed":
      return "info";
    case "modified":
      return "warning";
    case "destroyed":
      return "danger";
    default:
      return "default";
  }
}

export default function AuditPage() {
  const router = useRouter();
  const { isAuthenticated } = useAuthStore();

  // Date range - default to last 30 days
  const [startDate, setStartDate] = useState(() => {
    const date = new Date();
    date.setDate(date.getDate() - 30);
    return date.toISOString().split("T")[0];
  });
  const [endDate, setEndDate] = useState(() => {
    return new Date().toISOString().split("T")[0];
  });

  // Repository selection
  const [repoFullName, setRepoFullName] = useState("");

  // Report state
  const [report, setReport] = useState<ComplianceReport | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [isExporting, setIsExporting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!isAuthenticated) {
      router.push("/");
    }
  }, [isAuthenticated, router]);

  const fetchReport = useCallback(async () => {
    if (!repoFullName) {
      toast.warning("Repository Required", "Please enter a repository name (owner/repo)");
      return;
    }

    setIsLoading(true);
    setError(null);

    try {
      const data = await api.get<ComplianceReport>("/audit/report", {
        params: {
          repo_full_name: repoFullName,
          start_date: new Date(startDate).toISOString(),
          end_date: new Date(endDate).toISOString(),
        },
      });
      setReport(data);
    } catch (err) {
      const message = err instanceof Error ? err.message : "Failed to fetch audit report";
      setError(message);
      toast.error("Error", message);
    } finally {
      setIsLoading(false);
    }
  }, [repoFullName, startDate, endDate]);

  const handleExport = async (format: "csv" | "json") => {
    if (!repoFullName) {
      toast.warning("Repository Required", "Please enter a repository name first");
      return;
    }

    setIsExporting(true);

    try {
      const url = new URL(
        `${process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000"}/api/audit/report/export`
      );
      url.searchParams.append("repo_full_name", repoFullName);
      url.searchParams.append("start_date", new Date(startDate).toISOString());
      url.searchParams.append("end_date", new Date(endDate).toISOString());
      url.searchParams.append("format", format);

      const response = await fetch(url.toString(), {
        headers: {
          Authorization: `Bearer ${api.getToken()}`,
        },
      });

      if (!response.ok) {
        throw new Error("Export failed");
      }

      const blob = await response.blob();
      const downloadUrl = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = downloadUrl;
      a.download = `audit-report-${startDate}-to-${endDate}.${format}`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(downloadUrl);

      toast.success("Export Complete", `Report exported as ${format.toUpperCase()}`);
    } catch (err) {
      const message = err instanceof Error ? err.message : "Export failed";
      toast.error("Export Failed", message);
    } finally {
      setIsExporting(false);
    }
  };

  if (!isAuthenticated) {
    return null;
  }

  return (
    <>
      <PageHeader
        title="Audit Dashboard"
        subtitle="Infrastructure change history and compliance reports"
        badge="Compliance"
        action={
          <div className="flex gap-2">
            <Button
              variant="outline"
              onClick={() => handleExport("csv")}
              disabled={isExporting || !report}
            >
              <Download className="mr-2 h-4 w-4" />
              CSV
            </Button>
            <Button
              variant="outline"
              onClick={() => handleExport("json")}
              disabled={isExporting || !report}
            >
              <Download className="mr-2 h-4 w-4" />
              JSON
            </Button>
          </div>
        }
      />

      {/* Filters */}
      <Card className="mb-6">
        <div className="flex flex-wrap items-end gap-4">
          {/* Repository */}
          <div className="min-w-[200px] flex-1">
            <label className="mb-1 block font-mono text-xs font-medium uppercase tracking-wider text-gray-500">
              Repository
            </label>
            <input
              type="text"
              value={repoFullName}
              onChange={(e) => setRepoFullName(e.target.value)}
              placeholder="owner/repo"
              className="w-full border border-gray-200 bg-white px-3 py-2 font-mono text-sm focus:border-forest-300 focus:outline-none focus:ring-1 focus:ring-forest-300"
            />
          </div>

          {/* Start Date */}
          <div className="w-48">
            <label className="mb-1 block font-mono text-xs font-medium uppercase tracking-wider text-gray-500">
              Start Date
            </label>
            <div className="relative">
              <Calendar className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-gray-400" />
              <input
                type="date"
                value={startDate}
                onChange={(e) => setStartDate(e.target.value)}
                className="w-full border border-gray-200 bg-white py-2 pl-10 pr-3 font-mono text-sm focus:border-forest-300 focus:outline-none focus:ring-1 focus:ring-forest-300"
              />
            </div>
          </div>

          {/* End Date */}
          <div className="w-48">
            <label className="mb-1 block font-mono text-xs font-medium uppercase tracking-wider text-gray-500">
              End Date
            </label>
            <div className="relative">
              <Calendar className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-gray-400" />
              <input
                type="date"
                value={endDate}
                onChange={(e) => setEndDate(e.target.value)}
                className="w-full border border-gray-200 bg-white py-2 pl-10 pr-3 font-mono text-sm focus:border-forest-300 focus:outline-none focus:ring-1 focus:ring-forest-300"
              />
            </div>
          </div>

          {/* Generate Button */}
          <Button onClick={fetchReport} disabled={isLoading}>
            <RefreshCw className={`mr-2 h-4 w-4 ${isLoading ? "animate-spin" : ""}`} />
            {isLoading ? "Loading..." : "Generate Report"}
          </Button>
        </div>
      </Card>

      {/* Error State */}
      {error && !isLoading && (
        <Card className="mb-6 border-red-200 bg-red-50">
          <p className="text-red-700">{error}</p>
        </Card>
      )}

      {/* Loading State */}
      {isLoading && (
        <div className="border border-gray-200 bg-white p-12 text-center">
          <LoadingSpinner size="lg" className="mx-auto mb-4 text-forest-500" />
          <p className="text-gray-500">Loading audit report...</p>
        </div>
      )}

      {/* Empty State */}
      {!isLoading && !report && !error && (
        <EmptyState
          icon={<Shield className="h-8 w-8" />}
          title="No audit report loaded"
          description="Enter a repository and date range to generate a compliance report."
        />
      )}

      {/* Report Content */}
      {report && !isLoading && (
        <>
          {/* Summary Stats */}
          <div className="mb-6 grid grid-cols-2 gap-4 md:grid-cols-4 lg:grid-cols-6">
            <StatCard
              value={report.summary.total_changes}
              label="Total Changes"
              icon={<GitCommit className="h-6 w-6 text-gray-400" />}
            />
            <StatCard
              value={report.summary.deployments_created}
              label="Created"
              valueClassName="text-green-600"
              icon={<Plus className="h-6 w-6 text-green-400" />}
            />
            <StatCard
              value={report.summary.deployments_modified}
              label="Modified"
              valueClassName="text-amber-600"
              icon={<Wrench className="h-6 w-6 text-amber-400" />}
            />
            <StatCard
              value={report.summary.deployments_deployed}
              label="Deployed"
              valueClassName="text-blue-600"
              icon={<GitCommit className="h-6 w-6 text-blue-400" />}
            />
            <StatCard
              value={report.summary.deployments_destroyed}
              label="Destroyed"
              valueClassName="text-red-600"
              icon={<Trash2 className="h-6 w-6 text-red-400" />}
            />
            <StatCard
              value={report.summary.unique_actors}
              label="Contributors"
              icon={<User className="h-6 w-6 text-gray-400" />}
            />
          </div>

          {/* Change History Table */}
          <Card>
            <div className="mb-4">
              <h2 className="font-mono text-sm font-semibold uppercase tracking-wider text-gray-500">
                Change History
              </h2>
            </div>

            {report.entries.length === 0 ? (
              <div className="py-8 text-center text-gray-500">No changes found in this period.</div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full">
                  <thead>
                    <tr className="border-b border-gray-200 bg-gray-50">
                      <th className="px-4 py-3 text-left font-mono text-xs font-medium uppercase tracking-wider text-gray-500">
                        Timestamp
                      </th>
                      <th className="px-4 py-3 text-left font-mono text-xs font-medium uppercase tracking-wider text-gray-500">
                        Action
                      </th>
                      <th className="px-4 py-3 text-left font-mono text-xs font-medium uppercase tracking-wider text-gray-500">
                        Actor
                      </th>
                      <th className="px-4 py-3 text-left font-mono text-xs font-medium uppercase tracking-wider text-gray-500">
                        Resource
                      </th>
                      <th className="px-4 py-3 text-left font-mono text-xs font-medium uppercase tracking-wider text-gray-500">
                        Commit
                      </th>
                      <th className="px-4 py-3 text-left font-mono text-xs font-medium uppercase tracking-wider text-gray-500">
                        PR
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-gray-100">
                    {report.entries.map((entry, index) => (
                      <tr key={index} className="hover:bg-gray-50">
                        <td className="whitespace-nowrap px-4 py-3 font-mono text-sm text-gray-600">
                          {formatDate(entry.timestamp)}
                        </td>
                        <td className="px-4 py-3">
                          <div className="flex items-center gap-2">
                            {getActionIcon(entry.action)}
                            <Badge variant={getActionBadgeVariant(entry.action)}>
                              {entry.action}
                            </Badge>
                          </div>
                        </td>
                        <td className="px-4 py-3">
                          <div className="flex items-center gap-2">
                            <User className="h-4 w-4 text-gray-400" />
                            <span className="text-sm text-gray-700">{entry.actor}</span>
                          </div>
                        </td>
                        <td className="px-4 py-3 font-mono text-sm text-gray-600">
                          {entry.resource_name}
                        </td>
                        <td className="px-4 py-3">
                          <a
                            href={`https://github.com/${repoFullName}/commit/${entry.commit_sha}`}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="inline-flex items-center gap-1 font-mono text-xs text-forest-600 hover:text-forest-700 hover:underline"
                          >
                            {entry.commit_sha.slice(0, 7)}
                            <ExternalLink className="h-3 w-3" />
                          </a>
                        </td>
                        <td className="px-4 py-3">
                          {entry.pr_number ? (
                            <a
                              href={`https://github.com/${repoFullName}/pull/${entry.pr_number}`}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="inline-flex items-center gap-1 text-sm text-purple-600 hover:text-purple-700 hover:underline"
                            >
                              <GitPullRequest className="h-3 w-3" />#{entry.pr_number}
                            </a>
                          ) : (
                            <span className="text-gray-400">-</span>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        </>
      )}

      <ToastContainer />
    </>
  );
}
