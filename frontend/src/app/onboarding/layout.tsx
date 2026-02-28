/**
 * Onboarding layout - minimal layout without sidebar.
 */

export default function OnboardingLayout({ children }: { children: React.ReactNode }) {
  return <div className="min-h-screen bg-cream">{children}</div>;
}
