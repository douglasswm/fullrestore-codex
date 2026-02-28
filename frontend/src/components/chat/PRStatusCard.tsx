"use client";

import { ExternalLink, GitPullRequest, Check, Loader2 } from "lucide-react";

import { Card } from "@/components/ui/Card";

interface PRStatusCardProps {
  prUrl: string;
  prNumber: number;
  status: "creating" | "open" | "merged" | "closed";
}

export function PRStatusCard({ prUrl, prNumber, status }: PRStatusCardProps) {
  const statusConfig = {
    creating: {
      icon: <Loader2 className="h-5 w-5 animate-spin text-blue-600" />,
      title: "Creating Pull Request",
      description: "Generating infrastructure configuration...",
      bgColor: "bg-blue-50 dark:bg-blue-950",
      borderColor: "border-blue-200 dark:border-blue-800",
    },
    open: {
      icon: <GitPullRequest className="h-5 w-5 text-green-600" />,
      title: "Pull Request Created",
      description: "Review and merge the PR to deploy your infrastructure.",
      bgColor: "bg-green-50 dark:bg-green-950",
      borderColor: "border-green-200 dark:border-green-800",
    },
    merged: {
      icon: <Check className="h-5 w-5 text-purple-600" />,
      title: "Pull Request Merged",
      description: "Deploying infrastructure...",
      bgColor: "bg-purple-50 dark:bg-purple-950",
      borderColor: "border-purple-200 dark:border-purple-800",
    },
    closed: {
      icon: <GitPullRequest className="h-5 w-5 text-gray-500" />,
      title: "Pull Request Closed",
      description: "The deployment was cancelled.",
      bgColor: "bg-gray-50 dark:bg-gray-900",
      borderColor: "border-gray-200 dark:border-gray-700",
    },
  };

  const config = statusConfig[status];

  return (
    <Card className={`${config.borderColor} ${config.bgColor} !p-4`}>
      <div className="flex items-center gap-2">
        {config.icon}
        <span className="font-medium text-gray-900 dark:text-gray-100">{config.title}</span>
      </div>
      <p className="mt-2 text-sm text-gray-600 dark:text-gray-400">{config.description}</p>
      {(status === "open" || status === "merged") && (
        <a
          href={prUrl}
          target="_blank"
          rel="noopener noreferrer"
          className="mt-2 inline-flex items-center gap-1 text-blue-600 hover:underline dark:text-blue-400"
        >
          View PR #{prNumber}
          <ExternalLink className="h-4 w-4" />
        </a>
      )}
    </Card>
  );
}
