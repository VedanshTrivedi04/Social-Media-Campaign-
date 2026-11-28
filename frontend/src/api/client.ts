import createClient, { type Middleware } from 'openapi-fetch';
import type { paths } from './schema';
import { parseApiError } from './errors';
import { useAuthStore } from '@/stores/authStore';

// In production the API is served from this same origin (vercel.json proxies /api to it),
// which keeps the SameSite=Lax refresh cookie first-party.
const defaultBaseUrl = import.meta.env.DEV ? 'http://localhost:8000' : window.location.origin;

export const API_BASE_URL = (import.meta.env.VITE_API_URL || defaultBaseUrl).replace(/\/$/, '');

let refreshPromise: Promise<string | null> | null = null;

/**
 * Single-flight refresh token exchange using the httpOnly refresh cookie.
 */
export async function refreshAccessToken(): Promise<string | null> {
  if (refreshPromise) return refreshPromise;

  refreshPromise = (async () => {
    try {
      const res = await fetch(`${API_BASE_URL}/api/v1/auth/refresh`, {
        method: 'POST',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
      });
      if (!res.ok) {
        useAuthStore.getState().logout();
        return null;
      }
      const data = (await res.json()) as { access_token?: string };
      if (!data.access_token) {
        useAuthStore.getState().logout();
        return null;
      }
      useAuthStore.getState().setAccessToken(data.access_token);
      return data.access_token;
    } catch {
      useAuthStore.getState().logout();
      return null;
    } finally {
      refreshPromise = null;
    }
  })();

  return refreshPromise;
}

const authMiddleware: Middleware = {
  async onRequest({ request }) {
    const token = useAuthStore.getState().accessToken;
    if (token) {
      request.headers.set('Authorization', `Bearer ${token}`);
    }
    return request;
  },
  async onResponse({ request, response }) {
    const url = new URL(request.url);
    const isAuthRefresh = url.pathname.endsWith('/auth/refresh');
    const isAuthLogin = url.pathname.endsWith('/auth/login');

    if (response.status === 401 && !isAuthRefresh && !isAuthLogin && !request.headers.get('X-Retry-Once')) {
      const newToken = await refreshAccessToken();
      if (newToken) {
        const retryReq = new Request(request, {
          headers: new Headers(request.headers),
        });
        retryReq.headers.set('Authorization', `Bearer ${newToken}`);
        retryReq.headers.set('X-Retry-Once', '1');
        return fetch(retryReq);
      }
      if (typeof window !== 'undefined' && !window.location.pathname.startsWith('/login')) {
        const next = encodeURIComponent(window.location.pathname + window.location.search);
        window.location.assign(`/login?next=${next}`);
      }
    }
    return response;
  },
};

export const apiClient = createClient<paths>({
  baseUrl: API_BASE_URL,
  credentials: 'include',
  fetch: (input: Request) => globalThis.fetch(input),
});

apiClient.use(authMiddleware);

/**
 * Unwraps an openapi-fetch response, throwing ApiError on non-2xx.
 */
export async function unwrap<T>(
  promise: Promise<{ data?: T; error?: unknown; response: Response }>,
): Promise<T> {
  const { data, error, response } = await promise;
  if (!response.ok || error !== undefined) {
    throw parseApiError(response.status, error, response.headers);
  }
  return data as T;
}
