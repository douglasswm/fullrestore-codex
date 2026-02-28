/**
 * Onboarding wizard page.
 * Guides new users through required setup steps.
 */

"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { authService } from "@/services/auth";
import { useAuthStore } from "@/stores/authStore";

import { ProviderStep } from "./components/ProviderStep";
import { ReadyStep } from "./components/ReadyStep";
import { StateStorageStep } from "./components/StateStorageStep";
import { WelcomeStep } from "./components/WelcomeStep";

type OnboardingStep = "welcome" | "provider" | "state_storage" | "ready";

const STEPS: OnboardingStep[] = ["welcome", "provider", "state_storage", "ready"];

export default function OnboardingPage() {
  const router = useRouter();
  const { isAuthenticated, user } = useAuthStore();
  const [currentStep, setCurrentStep] = useState<OnboardingStep>("welcome");
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Check auth and load onboarding status
  useEffect(() => {
    if (!isAuthenticated) {
      router.push("/");
      return;
    }

    const loadStatus = async () => {
      try {
        const status = await authService.getOnboardingStatus();

        // If onboarding already complete, go to dashboard
        if (status.onboarding_completed) {
          router.push("/chat");
          return;
        }

        // Keep welcome step, user navigates through steps
        // Status is just used to validate completed steps
        setIsLoading(false);
      } catch {
        setError("Failed to load onboarding status");
        setIsLoading(false);
      }
    };

    loadStatus();
  }, [isAuthenticated, router]);

  const currentStepIndex = STEPS.indexOf(currentStep);

  const handleNext = () => {
    const nextIndex = currentStepIndex + 1;
    if (nextIndex < STEPS.length) {
      setCurrentStep(STEPS[nextIndex]);
    }
  };

  const handleBack = () => {
    const prevIndex = currentStepIndex - 1;
    if (prevIndex >= 0) {
      setCurrentStep(STEPS[prevIndex]);
    }
  };

  const handleComplete = async () => {
    try {
      await authService.completeOnboarding();
      router.push("/chat");
    } catch {
      setError("Failed to complete onboarding");
    }
  };

  if (isLoading) {
    return (
      <div className="flex min-h-screen items-center justify-center">
        <LoadingSpinner size="lg" className="text-forest-500" />
      </div>
    );
  }

  if (error) {
    return (
      <div className="flex min-h-screen items-center justify-center">
        <div className="mx-auto max-w-md border border-red-200 bg-red-50 p-6 text-center">
          <p className="text-red-600">{error}</p>
          <button
            onClick={() => window.location.reload()}
            className="mt-4 bg-red-600 px-4 py-2 text-white hover:bg-red-700"
          >
            Retry
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="flex min-h-screen flex-col">
      {/* Progress indicator */}
      <div className="border-b border-gray-200 bg-white px-8 py-4">
        <div className="mx-auto max-w-2xl">
          <div className="flex items-center justify-between">
            {STEPS.map((step, index) => (
              <div key={step} className="flex items-center">
                <div
                  className={`flex h-8 w-8 items-center justify-center text-sm font-medium ${
                    index <= currentStepIndex
                      ? "bg-forest-500 text-white"
                      : "bg-gray-200 text-gray-500"
                  }`}
                >
                  {index + 1}
                </div>
                {index < STEPS.length - 1 && (
                  <div
                    className={`h-1 w-16 ${
                      index < currentStepIndex ? "bg-forest-500" : "bg-gray-200"
                    }`}
                  />
                )}
              </div>
            ))}
          </div>
          <div className="mt-2 flex justify-between text-xs text-gray-500">
            <span>Welcome</span>
            <span>Provider</span>
            <span>State Storage</span>
            <span>Ready</span>
          </div>
        </div>
      </div>

      {/* Step content */}
      <div className="flex flex-1 items-center justify-center p-8">
        <div className="w-full max-w-2xl">
          {currentStep === "welcome" && (
            <WelcomeStep username={user?.github_username || ""} onNext={handleNext} />
          )}
          {currentStep === "provider" && <ProviderStep onNext={handleNext} onBack={handleBack} />}
          {currentStep === "state_storage" && (
            <StateStorageStep onNext={handleNext} onBack={handleBack} />
          )}
          {currentStep === "ready" && <ReadyStep onComplete={handleComplete} onBack={handleBack} />}
        </div>
      </div>
    </div>
  );
}
