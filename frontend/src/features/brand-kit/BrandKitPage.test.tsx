import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { createMemoryRouter, RouterProvider } from 'react-router-dom';
import { describe, expect, it } from 'vitest';
import { API_BASE_URL } from '@/api/client';
import { AppProviders } from '@/app/providers';
import { defaultHandlers } from '@/test/msw/handlers';
import { server } from '@/test/msw/server';
import BrandKitPage from './BrandKitPage';

describe('BrandKitPage', () => {
  it('runs AI autofill and shows teal AI suggested badges', async () => {
    server.use(
      ...defaultHandlers,
      http.post(`${API_BASE_URL}/api/v1/brands/autofill`, () =>
        HttpResponse.json({ job_id: 'job-auto-1', status: 'queued', credits_reserved: 0 }, { status: 202 }),
      ),
      http.get(`${API_BASE_URL}/api/v1/jobs/job-auto-1`, () =>
        HttpResponse.json({
          id: 'job-auto-1',
          type: 'autofill',
          status: 'succeeded',
          progress: 100,
          current_step: 'done',
          campaign_id: null,
          post_id: null,
          result: {
            brand: {
              name: 'Kaveri Botanicals',
              industry: 'D2C Skincare & Beauty',
              description: 'Clean Ayurvedic skincare.',
              usp: 'Cold-pressed saffron',
            },
          },
          error: null,
          credits_cost: 0,
          credits_charged: false,
          started_at: null,
          finished_at: null,
          created_at: '2026-11-27T00:00:00Z',
          updated_at: '2026-11-27T00:00:00Z',
        }),
      ),
    );

    const router = createMemoryRouter(
      [{ path: '/app/brands/new', element: <BrandKitPage /> }],
      { initialEntries: ['/app/brands/new'] },
    );

    const user = userEvent.setup();
    render(
      <AppProviders>
        <RouterProvider router={router} />
      </AppProviders>,
    );

    await user.type(screen.getByLabelText(/Website URL/i), 'https://kaveribotanicals.in');
    await user.click(screen.getByRole('button', { name: /Auto-fill with AI/i }));

    await waitFor(() =>
      expect(screen.getByDisplayValue('Kaveri Botanicals')).toBeInTheDocument(),
    );
    expect(screen.getAllByText('AI suggested').length).toBeGreaterThan(0);
  });
});
