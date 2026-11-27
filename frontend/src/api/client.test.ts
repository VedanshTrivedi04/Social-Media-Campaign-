import { http, HttpResponse } from 'msw';
import { describe, expect, it } from 'vitest';
import { API_BASE_URL, apiClient, unwrap } from './client';
import { ApiError, friendlyErrorMessage, isUpgradeError } from './errors';
import { useAuthStore } from '@/stores/authStore';
import { server } from '@/test/msw/server';

describe('apiClient and error mapping', () => {
  it('retries once on 401 after single-flight refresh', async () => {
    useAuthStore.getState().setAuth('expired-token');
    let refreshCalls = 0;
    let meCalls = 0;

    server.use(
      http.post(`${API_BASE_URL}/api/v1/auth/refresh`, () => {
        refreshCalls += 1;
        return HttpResponse.json({
          access_token: 'fresh-token',
          token_type: 'bearer',
          expires_in: 900,
        });
      }),
      http.get(`${API_BASE_URL}/api/v1/me`, ({ request }) => {
        meCalls += 1;
        const auth = request.headers.get('Authorization');
        if (auth === 'Bearer fresh-token') {
          return HttpResponse.json({
            id: 'u1',
            email: 'asha@kaveri.in',
            name: 'Asha',
            auth_provider: 'email',
            is_verified: true,
            plan: {
              code: 'pro',
              name: 'Pro',
              price_inr: 1499,
              monthly_credits: 150,
              max_brands: 5,
              max_campaigns_per_month: 20,
              features: {},
            },
            credits_balance: 120,
            credits_reset_at: '2026-12-31T00:00:00Z',
            created_at: '2026-11-01T00:00:00Z',
          });
        }
        return HttpResponse.json(
          { error: { code: 'UNAUTHORIZED', message: 'Expired', details: {} } },
          { status: 401 },
        );
      }),
    );

    const user = await unwrap(apiClient.GET('/api/v1/me'));
    expect(user.email).toBe('asha@kaveri.in');
    expect(refreshCalls).toBe(1);
    expect(meCalls).toBe(2);
    expect(useAuthStore.getState().accessToken).toBe('fresh-token');
  });

  it('maps error envelope and upgrade errors', () => {
    const err = new ApiError(402, 'CREDITS_EXHAUSTED', 'Out of credits');
    expect(isUpgradeError(err)).toBe(true);
    expect(friendlyErrorMessage(err)).toContain('out of AI credits');
  });
});
