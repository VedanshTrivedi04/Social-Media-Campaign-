import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { describe, expect, it } from 'vitest';
import { API_BASE_URL } from '@/api/client';
import { AppProviders } from '@/app/providers';
import { mockPost } from '@/test/fixtures/campaignFixtures';
import { defaultHandlers } from '@/test/msw/handlers';
import { server } from '@/test/msw/server';
import { PostEditorSheet } from './PostEditorSheet';

describe('PostEditorSheet', () => {
  it('shows live character counter and AI edit accept/discard diff', async () => {
    server.use(
      ...defaultHandlers,
      http.post(`${API_BASE_URL}/api/v1/posts/post-1/ai-edit`, () =>
        HttpResponse.json({ job_id: 'job-edit-1', status: 'queued', credits_reserved: 1 }, { status: 202 }),
      ),
      http.get(`${API_BASE_URL}/api/v1/jobs/job-edit-1`, () =>
        HttpResponse.json({
          id: 'job-edit-1',
          type: 'ai_edit',
          status: 'succeeded',
          progress: 100,
          current_step: 'done',
          campaign_id: 'camp-1',
          post_id: 'post-1',
          result: { text: 'Short Diwali glow caption ✨' },
          error: null,
          credits_cost: 1,
          credits_charged: true,
          started_at: null,
          finished_at: null,
          created_at: '2026-11-27T00:00:00Z',
          updated_at: '2026-11-27T00:00:00Z',
        }),
      ),
    );

    const user = userEvent.setup();
    render(
      <AppProviders>
        <PostEditorSheet postId="post-1" campaignId="camp-1" open onClose={() => {}} />
      </AppProviders>,
    );

    await waitFor(() =>
      expect(screen.getByText(mockPost.hook)).toBeInTheDocument(),
    );

    expect(screen.getByText(/\/ 2200/)).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Shorter' }));
    await waitFor(() =>
      expect(screen.getByText('Review AI Suggestion')).toBeInTheDocument(),
    );

    await user.click(screen.getByRole('button', { name: 'Accept change' }));
    expect(screen.getByDisplayValue('Short Diwali glow caption ✨')).toBeInTheDocument();
  });
});
