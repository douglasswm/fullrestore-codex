/**
 * Ready step - explains GitOps workflow and completes onboarding.
 */

"use client";

import { useState } from "react";

import { LoadingSpinner } from "@/components/ui/LoadingSpinner";

interface ReadyStepProps {
  onComplete: () => void;
  onBack: () => void;
}

export function ReadyStep({ onComplete, onBack }: ReadyStepProps) {
  const [isCompleting, setIsCompleting] = useState(false);

  const handleComplete = async () => {
    setIsCompleting(true);
    await onComplete();
  };

  return (
    <div className="border border-gray-200 bg-white p-8 shadow-lg">
      <div className="mb-6 text-center">
        <div className="mx-auto mb-4 flex h-16 w-16 items-center justify-center bg-green-100">
          <svg
            className="h-8 w-8 text-green-600"
            fill="none"
            viewBox="0 0 24 24"
            stroke="currentColor"
          >
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
          </svg>
        </div>
        <h1 className="mb-2 font-display text-2xl font-bold text-gray-900">You&apos;re All Set!</h1>
        <p className="text-gray-600">
          Your account is configured and ready to deploy applications.
        </p>
      </div>

      <div className="mb-8 bg-gray-50 p-6">
        <h2 className="mb-4 font-semibold text-gray-800">How GitOps Deployments Work</h2>
        <div className="space-y-4">
          <div className="flex items-start space-x-3">
            <div className="flex h-6 w-6 flex-shrink-0 items-center justify-center bg-forest-100 text-xs font-bold text-forest-600">
              1
            </div>
            <div>
              <h3 className="font-medium text-gray-800">Create a Deployment</h3>
              <p className="text-sm text-gray-600">
                Connect your repository and configure your deployment settings.
              </p>
            </div>
          </div>

          <div className="flex items-start space-x-3">
            <div className="flex h-6 w-6 flex-shrink-0 items-center justify-center bg-forest-100 text-xs font-bold text-forest-600">
              2
            </div>
            <div>
              <h3 className="font-medium text-gray-800">Review the Pull Request</h3>
              <p className="text-sm text-gray-600">
                FullRestore creates a PR with your infrastructure code. Review the Terraform plan to
                see exactly what will be deployed.
              </p>
            </div>
          </div>

          <div className="flex items-start space-x-3">
            <div className="flex h-6 w-6 flex-shrink-0 items-center justify-center bg-forest-100 text-xs font-bold text-forest-600">
              3
            </div>
            <div>
              <h3 className="font-medium text-gray-800">Approve and Deploy</h3>
              <p className="text-sm text-gray-600">
                When you approve the deployment, the PR is merged and your infrastructure is
                provisioned automatically.
              </p>
            </div>
          </div>

          <div className="flex items-start space-x-3">
            <div className="flex h-6 w-6 flex-shrink-0 items-center justify-center bg-forest-100 text-xs font-bold text-forest-600">
              4
            </div>
            <div>
              <h3 className="font-medium text-gray-800">Automatic Updates</h3>
              <p className="text-sm text-gray-600">
                Push changes to your repository and FullRestore will automatically update your
                deployment with a new PR.
              </p>
            </div>
          </div>
        </div>
      </div>

      <div className="mb-4 border border-forest-200 bg-forest-50 p-4">
        <h3 className="text-forest-800 mb-1 font-semibold">Ready to deploy?</h3>
        <p className="text-sm text-forest-700">
          Click below to go to your dashboard and create your first deployment.
        </p>
      </div>

      <div className="flex justify-between">
        <button
          onClick={onBack}
          className="border border-gray-300 bg-white px-4 py-2 font-medium text-gray-700 transition hover:bg-gray-50"
        >
          Back
        </button>
        <button
          onClick={handleComplete}
          disabled={isCompleting}
          className="bg-forest-500 px-8 py-3 font-semibold text-white transition hover:bg-forest-600 disabled:opacity-50"
        >
          {isCompleting ? (
            <span className="flex items-center">
              <LoadingSpinner size="sm" className="mr-2" />
              Finishing...
            </span>
          ) : (
            "Go to Dashboard"
          )}
        </button>
      </div>
    </div>
  );
}
