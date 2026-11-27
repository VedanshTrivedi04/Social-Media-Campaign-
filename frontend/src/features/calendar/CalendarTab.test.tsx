import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { describe, expect, it } from 'vitest';
import { API_BASE_URL } from '@/api/client';
import { AppProviders } from '@/app/providers';
import { queryKeys } from '@/api/queries/queryKeys';
import { mockCampaign, mockPost } from '@/test/fixtures/campaignFixtures';
import { defaultHandlers } from '@/test/msw/handlers';
import { server } from '@/test/msw/server';
import { CalendarTab } from './CalendarTab';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';

describe('CalendarTab', () => {
  it('supports keyboard "Move to day" with optimistic update and rollback on error', async () => {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    qc.setQueryData(queryKeys.calendar('camp-1'), {
      campaign: mockCampaign,
      strategy: null,
      posts: [mockPost],
    });

    server.use(
      ...defaultHandlers,
      http.patch(`${API_BASE_URL}/api/v1/posts/post-1`, () =>
        HttpResponse.json(
          { error: { code: 'INTERNAL', message: 'Failed', details: {} } },
          { status: 500 },
        ),
      ),
    );

    const user = userEvent.setup();
    render(
      <QueryClientProvider client={qc}>
        <AppProviders>
          <CalendarTab
            campaignId="camp-1"
            startDate="2026-12-08"
            posts={[mockPost]}
            onOpenPost={() => {}}
          />
        </AppProviders>
      </QueryClientProvider>,
    );

    const menuBtn = screen.getByRole('button', { name: /Actions for post/i });
    await user.click(menuBtn);
    await user.click(screen.getByRole('button', { name: '5' }));

    // Rolled back to day 1 after 500
    await waitFor(() => {
      const cached = qc.getQueryData<{ posts: (typeof mockPost)[] }>(queryKeys.calendar('camp-1'));
      expect(cached?.posts[0]?.day_number).toBe(1);
    });
  });
});
