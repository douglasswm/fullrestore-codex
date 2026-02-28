/**
 * Welcome step - introduces the onboarding process.
 */

interface WelcomeStepProps {
  username: string;
  onNext: () => void;
}

export function WelcomeStep({ username, onNext }: WelcomeStepProps) {
  return (
    <div className="border border-gray-200 bg-white p-8 shadow-lg">
      <div className="mb-6 text-center">
        <div className="mx-auto mb-4 flex h-16 w-16 items-center justify-center bg-forest-100">
          <svg
            className="h-8 w-8 text-forest-600"
            fill="none"
            viewBox="0 0 24 24"
            stroke="currentColor"
          >
            <path
              strokeLinecap="round"
              strokeLinejoin="round"
              strokeWidth={2}
              d="M5 3v4M3 5h4M6 17v4m-2-2h4m5-16l2.286 6.857L21 12l-5.714 2.143L13 21l-2.286-6.857L5 12l5.714-2.143L13 3z"
            />
          </svg>
        </div>
        <h1 className="mb-2 font-display text-2xl font-bold text-gray-900">
          Welcome to FullRestore, {username}!
        </h1>
        <p className="text-gray-600">Let&apos;s get you set up to deploy your first application.</p>
      </div>

      <div className="mb-8 space-y-4">
        <div className="flex items-start space-x-4 bg-gray-50 p-4">
          <div className="flex h-8 w-8 flex-shrink-0 items-center justify-center bg-forest-100 text-forest-600">
            1
          </div>
          <div>
            <h3 className="font-semibold text-gray-800">Connect a Cloud Provider</h3>
            <p className="text-sm text-gray-600">
              Add your DigitalOcean or other cloud provider credentials.
            </p>
          </div>
        </div>

        <div className="flex items-start space-x-4 bg-gray-50 p-4">
          <div className="flex h-8 w-8 flex-shrink-0 items-center justify-center bg-forest-100 text-forest-600">
            2
          </div>
          <div>
            <h3 className="font-semibold text-gray-800">Configure State Storage</h3>
            <p className="text-sm text-gray-600">
              Set up an S3-compatible bucket to store your infrastructure state.
            </p>
          </div>
        </div>

        <div className="flex items-start space-x-4 bg-gray-50 p-4">
          <div className="flex h-8 w-8 flex-shrink-0 items-center justify-center bg-forest-100 text-forest-600">
            3
          </div>
          <div>
            <h3 className="font-semibold text-gray-800">Deploy with GitOps</h3>
            <p className="text-sm text-gray-600">
              Your deployments are managed through pull requests for full visibility.
            </p>
          </div>
        </div>
      </div>

      <button
        onClick={onNext}
        className="w-full bg-forest-500 px-4 py-3 font-semibold text-white transition hover:bg-forest-600"
      >
        Get Started
      </button>
    </div>
  );
}
