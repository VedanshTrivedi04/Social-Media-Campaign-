import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it } from 'vitest';
import { API_BASE_URL } from '@/api/client';
import { AppProviders } from '@/app/providers';
import { UpgradeModal } from '@/components/common/UpgradeModal';
import { useAuthStore } from '@/stores/authStore';
import { useWizardStore } from '@/stores/wizardStore';
import { mockUser } from '@/test/fixtures/campaignFixtures';
import { defaultHandlers } from '@/test/msw/handlers';
import { server } from '@/test/msw/server';
import CampaignWizardPage from './CampaignWizardPage';

describe('CampaignWizardPage', () => {
  it('shows credit cost and opens UpgradeModal when credits are insufficient', async () => {
    server.use(...defaultHandlers);
    useAuthStore.getState().setAuth('tok', { ...mockUser, credits_balance: 2 });
    useWizardStore.getState().setCampaignDraft({
      brand_id: 'brand-1',
      name: 'Diwali Push',
    });

    const user = userEvent.setup();
    render(
      <AppProviders>
        <MemoryRouter>
          <CampaignWizardPage />
          <UpgradeModal />
        </MemoryRouter>
      </AppProviders>,
    );

    await waitFor(() => expect(screen.getByText('Campaign Summary')).toBeInTheDocument());
    expect(screen.getByText('10 credits')).toBeInTheDocument();

    // Advance through steps 1 -> 2 -> 3
    await user.click(screen.getByRole('button', { name: /Next step/i }));
    await user.click(screen.getByRole('button', { name: /Next step/i }));
    const genBtn = screen.getByRole('button', { name: /Generate campaign/i });
    expect(genBtn).toBeDisabled();
  });

  it('opens UpgradeModal on 402 CREDITS_EXHAUSTED from generate endpoint', async () => {
    server.use(
      ...defaultHandlers,
      http.post(`${API_BASE_URL}/api/v1/campaigns`, () =>
        HttpResponse.json({
          id: 'camp-new',
          brand_id: 'brand-1',
          product_id: null,
          persona_ids: [],
          name: 'Diwali Push',
          objective: 'awareness',
          start_date: '2026-12-08',
          duration_days: 15,
          budget_inr: 25000,
          platforms: ['instagram'],
          languages: ['english'],
          key_offer: null,
          extra_instructions: null,
          status: 'draft',
          created_at: '2026-11-01T00:00:00Z',
          updated_at: '2026-11-01T00:00:00Z',
        }),
      ),
      http.post(`${API_BASE_URL}/api/v1/campaigns/camp-new/generate`, () =>
        HttpResponse.json(
          { error: { code: 'CREDITS_EXHAUSTED', message: 'Not enough credits', details: {} } },
          { status: 402 },
        ),
      ),
    );
    useAuthStore.getState().setAuth('tok', { ...mockUser, credits_balance: 50 });
    useWizardStore.getState().setCampaignDraft({
      brand_id: 'brand-1',
      name: 'Diwali Push',
    });

    const user = userEvent.setup();
    render(
      <AppProviders>
        <MemoryRouter>
          <CampaignWizardPage />
          <UpgradeModal />
        </MemoryRouter>
      </AppProviders>,
    );

    await waitFor(() => expect(screen.getByRole('button', { name: /Next step/i })).toBeInTheDocument());
    await user.click(screen.getByRole('button', { name: /Next step/i }));
    await user.click(screen.getByRole('button', { name: /Next step/i }));
    await user.click(screen.getByRole('button', { name: /Generate campaign/i }));

    await waitFor(() =>
      expect(screen.getByText('Upgrade your plan to continue')).toBeInTheDocument(),
    );
  });
});
