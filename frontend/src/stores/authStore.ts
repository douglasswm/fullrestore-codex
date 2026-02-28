/**
 * Authentication state store using Zustand.
 */

import { create } from "zustand";
import { persist } from "zustand/middleware";

import { api } from "@/services/api";

export interface User {
  id: string;
  github_username: string;
  avatar_url?: string;
  email?: string;
}

export interface GitHubAppState {
  installed: boolean;
  installationUrl?: string;
}

interface AuthState {
  // State
  user: User | null;
  accessToken: string | null;
  refreshToken: string | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  githubApp: GitHubAppState | null;
  hasHydrated: boolean;

  // Actions
  setUser: (user: User | null) => void;
  setTokens: (accessToken: string, refreshToken: string) => void;
  setGitHubApp: (state: GitHubAppState) => void;
  logout: () => void;
  refreshAccessToken: () => Promise<boolean>;
  setHasHydrated: (hydrated: boolean) => void;
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set, get) => ({
      // Initial state
      user: null,
      accessToken: null,
      refreshToken: null,
      isAuthenticated: false,
      isLoading: false,
      githubApp: null,
      hasHydrated: false,

      // Set user and mark as authenticated
      setUser: (user) => {
        set({ user, isAuthenticated: !!user });
      },

      // Set both tokens and update API client
      setTokens: (accessToken, refreshToken) => {
        api.setToken(accessToken);
        set({ accessToken, refreshToken, isAuthenticated: true });
      },

      // Set GitHub App installation state
      setGitHubApp: (githubApp) => {
        set({ githubApp });
      },

      // Clear all auth state
      logout: () => {
        api.setToken(null);
        set({
          user: null,
          accessToken: null,
          refreshToken: null,
          isAuthenticated: false,
          githubApp: null,
        });
      },

      // Set hydration status
      setHasHydrated: (hydrated) => set({ hasHydrated: hydrated }),

      // Refresh the access token using refresh token
      refreshAccessToken: async () => {
        const { refreshToken } = get();

        if (!refreshToken) {
          get().logout();
          return false;
        }

        try {
          set({ isLoading: true });

          const response = await api.post<{
            access_token: string;
            refresh_token: string;
          }>("/api/auth/refresh", { refresh_token: refreshToken });

          get().setTokens(response.access_token, response.refresh_token);
          return true;
        } catch {
          get().logout();
          return false;
        } finally {
          set({ isLoading: false });
        }
      },
    }),
    {
      name: "fullrestore-auth",
      partialize: (state) => ({
        user: state.user,
        accessToken: state.accessToken,
        refreshToken: state.refreshToken,
        isAuthenticated: state.isAuthenticated,
        githubApp: state.githubApp,
      }),
      onRehydrateStorage: () => (state) => {
        // Restore token to API client on rehydration
        if (state?.accessToken) {
          api.setToken(state.accessToken);
        }
      },
    }
  )
);

// Set up hydration listener after store is created
// Only in browser environment - persist middleware is undefined during SSR
if (typeof window !== "undefined") {
  const unsub = useAuthStore.persist.onFinishHydration(() => {
    useAuthStore.getState().setHasHydrated(true);
    unsub(); // Only need to run once
  });

  // Also check if already hydrated (in case listener was set up after hydration)
  if (useAuthStore.persist.hasHydrated()) {
    useAuthStore.getState().setHasHydrated(true);
  }
}

// Register token refresh callback with API client
api.setRefreshCallback(() => useAuthStore.getState().refreshAccessToken());
