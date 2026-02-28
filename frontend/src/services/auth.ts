/**
 * Authentication service.
 * T074 [US1] - Handles OAuth flow and token management.
 */

import { api } from "./api";

interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
}

interface UserResponse {
  id: string;
  github_username: string;
  avatar_url?: string;
  email?: string;
}

interface AuthCallbackResponse {
  tokens: TokenResponse;
  user: UserResponse;
  github_app_installed: boolean;
  github_app_installation_url?: string;
  requires_installation: boolean;
  onboarding_required: boolean;
}

interface OnboardingStatus {
  onboarding_completed: boolean;
  onboarding_completed_at?: string;
  has_github_app_installed: boolean;
  has_provider_credentials: boolean;
  has_state_storage: boolean;
  has_repository: boolean;
  has_deployment: boolean;
  next_step?: string;
}

interface OAuthRedirectResponse {
  redirect_url: string;
}

class AuthService {
  /**
   * Get GitHub OAuth redirect URL.
   */
  async getOAuthUrl(): Promise<string> {
    const response = await api.get<OAuthRedirectResponse>("/api/auth/github");
    return response.redirect_url;
  }

  /**
   * Handle OAuth callback and exchange code for tokens.
   */
  async handleCallback(code: string, state: string): Promise<AuthCallbackResponse> {
    return api.get<AuthCallbackResponse>("/api/auth/github/callback", {
      params: { code, state },
    });
  }

  /**
   * Refresh access token using refresh token.
   */
  async refreshToken(refreshToken: string): Promise<TokenResponse> {
    return api.post<TokenResponse>("/api/auth/refresh", {
      refresh_token: refreshToken,
    });
  }

  /**
   * Logout user.
   */
  async logout(): Promise<void> {
    await api.post("/api/auth/logout");
  }

  /**
   * Initiate GitHub OAuth flow.
   * Opens OAuth in a popup window.
   */
  initiateOAuth(): void {
    this.getOAuthUrl().then((url) => {
      globalThis.location.href = url;
    });
  }

  /**
   * Get onboarding status for current user.
   */
  async getOnboardingStatus(): Promise<OnboardingStatus> {
    return api.get<OnboardingStatus>("/api/users/me/onboarding-status");
  }

  /**
   * Mark onboarding as complete.
   */
  async completeOnboarding(): Promise<void> {
    await api.post("/api/users/me/complete-onboarding");
  }
}

export const authService = new AuthService();
