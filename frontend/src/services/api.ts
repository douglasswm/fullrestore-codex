/**
 * Base API client for FullRestore backend communication.
 */

const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export interface ApiError {
  error: string;
  message: string;
  detail?: string; // FastAPI uses this field
  code?: string;
  details?: Record<string, unknown>;
  request_id?: string;
}

export class ApiClientError extends Error {
  constructor(
    public status: number,
    public apiError: ApiError
  ) {
    // FastAPI sends 'detail', our API sends 'message' - handle both
    super(apiError.detail || apiError.message || "Unknown error");
    this.name = "ApiClientError";
  }
}

interface RequestOptions extends RequestInit {
  params?: Record<string, string | number | boolean | undefined>;
}

type TokenRefreshCallback = () => Promise<boolean>;

class ApiClient {
  private baseUrl: string;
  private token: string | null = null;
  private refreshCallback: TokenRefreshCallback | null = null;
  private isRefreshing: boolean = false;
  private refreshPromise: Promise<boolean> | null = null;

  constructor(baseUrl: string = API_BASE_URL) {
    this.baseUrl = baseUrl;
  }

  setToken(token: string | null): void {
    this.token = token;
  }

  getToken(): string | null {
    return this.token;
  }

  /**
   * Register a callback to refresh the access token.
   * Called automatically when a 401 is received.
   */
  setRefreshCallback(callback: TokenRefreshCallback | null): void {
    this.refreshCallback = callback;
  }

  private buildUrl(
    path: string,
    params?: Record<string, string | number | boolean | undefined>
  ): string {
    const url = new URL(`${this.baseUrl}${path}`);

    if (params) {
      Object.entries(params).forEach(([key, value]) => {
        if (value !== undefined) {
          url.searchParams.append(key, String(value));
        }
      });
    }

    return url.toString();
  }

  private async request<T>(
    path: string,
    options: RequestOptions = {},
    timeoutMs: number = 30000,
    isRetry: boolean = false
  ): Promise<T> {
    const { params, ...fetchOptions } = options;

    const headers: HeadersInit = {
      "Content-Type": "application/json",
      ...fetchOptions.headers,
    };

    if (this.token) {
      (headers as Record<string, string>)["Authorization"] = `Bearer ${this.token}`;
    }

    const url = this.buildUrl(path, params);

    // Add timeout via AbortController
    const controller = new AbortController();
    const timeoutId = setTimeout(() => controller.abort(), timeoutMs);

    try {
      const response = await fetch(url, {
        ...fetchOptions,
        headers,
        signal: controller.signal,
      });

      clearTimeout(timeoutId);

      if (!response.ok) {
        let apiError: ApiError;

        try {
          apiError = await response.json();
        } catch {
          apiError = {
            error: "unknown_error",
            message: `Request failed with status ${response.status}`,
          };
        }

        // Handle 401 by attempting token refresh (but not for the refresh endpoint itself)
        if (
          response.status === 401 &&
          !isRetry &&
          this.refreshCallback &&
          !path.includes("/auth/refresh")
        ) {
          const refreshed = await this.tryRefreshToken();
          if (refreshed) {
            // Retry the original request with the new token
            return this.request<T>(path, options, timeoutMs, true);
          }
        }

        throw new ApiClientError(response.status, apiError);
      }

      // Handle 204 No Content
      if (response.status === 204) {
        return {} as T;
      }

      return response.json();
    } catch (error) {
      clearTimeout(timeoutId);
      if (error instanceof Error && error.name === "AbortError") {
        throw new Error(`Request timeout after ${timeoutMs}ms`);
      }
      throw error;
    }
  }

  /**
   * Attempt to refresh the token, ensuring only one refresh happens at a time.
   */
  private async tryRefreshToken(): Promise<boolean> {
    if (!this.refreshCallback) {
      return false;
    }

    // If already refreshing, wait for the existing refresh to complete
    if (this.isRefreshing && this.refreshPromise) {
      return this.refreshPromise;
    }

    this.isRefreshing = true;
    this.refreshPromise = this.refreshCallback()
      .catch(() => false)
      .finally(() => {
        this.isRefreshing = false;
        this.refreshPromise = null;
      });

    return this.refreshPromise;
  }

  async get<T>(path: string, options?: RequestOptions): Promise<T> {
    return this.request<T>(path, { ...options, method: "GET" });
  }

  async post<T>(path: string, data?: unknown, options?: RequestOptions): Promise<T> {
    return this.request<T>(path, {
      ...options,
      method: "POST",
      body: data ? JSON.stringify(data) : undefined,
    });
  }

  async put<T>(path: string, data?: unknown, options?: RequestOptions): Promise<T> {
    return this.request<T>(path, {
      ...options,
      method: "PUT",
      body: data ? JSON.stringify(data) : undefined,
    });
  }

  async patch<T>(path: string, data?: unknown, options?: RequestOptions): Promise<T> {
    return this.request<T>(path, {
      ...options,
      method: "PATCH",
      body: data ? JSON.stringify(data) : undefined,
    });
  }

  async delete<T>(path: string, options?: RequestOptions): Promise<T> {
    return this.request<T>(path, { ...options, method: "DELETE" });
  }
}

// Singleton instance
export const api = new ApiClient();

// Export for testing
export { ApiClient };
