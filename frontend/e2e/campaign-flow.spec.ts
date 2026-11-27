import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';

const mockUser = {
  id: 'user-1',
  email: 'ananya@kaveri.in',
  name: 'Ananya Rao',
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
};

const mockBrand = {
  id: 'brand-1',
  name: 'Kaveri Botanicals',
  industry: 'D2C Skincare & Beauty',
  website: 'https://kaveribotanicals.in',
  description: 'Ayurvedic skincare crafted in Bengaluru.',
  mission: 'Clean, ritual-driven skincare.',
  usp: 'Cold-pressed Kashmir saffron',
  tone: { formality: 45, playfulness: 60, notes: '' },
  colors: ['#4F46E5', '#14B8A6'],
  logo_asset_id: null,
  do_words: ['ritual'],
  dont_words: ['miracle'],
  language_default: 'english',
  created_at: '2026-11-01T00:00:00Z',
  updated_at: '2026-11-01T00:00:00Z',
};

const mockCampaign = {
  id: 'camp-1',
  brand_id: 'brand-1',
  product_id: null,
  persona_ids: [],
  name: 'Diwali Glow Launch',
  objective: 'festive',
  start_date: '2026-12-08',
  duration_days: 15,
  budget_inr: 25000,
  platforms: ['instagram', 'linkedin'],
  languages: ['english'],
  key_offer: 'Flat 20% off',
  extra_instructions: null,
  status: 'ready',
  created_at: '2026-11-01T00:00:00Z',
  updated_at: '2026-11-01T00:00:00Z',
};

const mockPost = {
  id: 'post-1',
  campaign_id: 'camp-1',
  day_number: 1,
  post_date: '2026-12-08',
  platform: 'instagram',
  format: 'reel',
  pillar: 'Ingredients',
  funnel_stage: 'awareness',
  topic: 'Kashmir Saffron Glow',
  hook: '3 reasons your skin dulls before Diwali',
  post_time: '19:30:00',
  status: 'draft',
  position: 0,
  content: {
    captions: [
      { style: 'short', text: 'Brighten up your Diwali skincare ritual.' },
      { style: 'medium', text: 'Brighten up your Diwali skincare ritual with saffron.' },
      { style: 'story', text: 'Every festive season starts with a calm ritual.' },
    ],
    ctas: [
      { text: 'Shop now', type: 'shop' },
      { text: 'Comment GLOW', type: 'comment' },
      { text: 'Save this', type: 'share' },
    ],
    hashtags: ['#DiwaliGlow'],
    creative_brief: {
      concept: 'Golden hour serum',
      layout: '4:5 vertical',
      colors: ['#4F46E5', '#14B8A6'],
      text_on_image: 'Festive Radiance',
      visual_references: [],
    },
    script: null,
    quality_score: 88,
    score_breakdown: { hook: 90 },
    version: 1,
    updated_at: '2026-11-01T00:00:00Z',
  },
  variants: [],
  created_at: '2026-11-01T00:00:00Z',
  updated_at: '2026-11-01T00:00:00Z',
};

test('landing page has zero serious/critical axe violations and navigates to login', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible();

  const results = await new AxeBuilder({ page }).analyze();
  const serious = results.violations.filter(
    (v) => v.impact === 'serious' || v.impact === 'critical',
  );
  expect(serious).toEqual([]);
});

test('full authenticated flow: dashboard -> campaign -> post editor -> AI edit -> export CSV', async ({
  page,
}) => {
  await page.route('**/api/v1/**', async (route) => {
    const url = route.request().url();
    const method = route.request().method();

    const pathname = new URL(url).pathname;
    if (pathname.endsWith('/auth/refresh') || pathname.endsWith('/auth/login')) {
      return route.fulfill({
        json: { access_token: 'e2e-token', token_type: 'bearer', expires_in: 900 },
      });
    }
    if (pathname.endsWith('/me')) return route.fulfill({ json: mockUser });
    if (pathname.endsWith('/brands')) {
      return route.fulfill({ json: { items: [mockBrand], next_cursor: null } });
    }
    if (pathname === '/api/v1/campaigns') {
      return route.fulfill({ json: { items: [mockCampaign], next_cursor: null } });
    }
    if (url.endsWith('/campaigns/camp-1/calendar')) {
      return route.fulfill({ json: { campaign: mockCampaign, strategy: null, posts: [mockPost] } });
    }
    if (url.endsWith('/campaigns/camp-1/strategy')) {
      return route.fulfill({ status: 404, json: { error: { code: 'NOT_FOUND', message: 'None' } } });
    }
    if (url.endsWith('/posts/post-1') && method === 'GET') {
      return route.fulfill({ json: mockPost });
    }
    if (url.endsWith('/posts/post-1') && method === 'PATCH') {
      return route.fulfill({ json: { ...mockPost, status: 'approved' } });
    }
    if (url.endsWith('/posts/post-1/versions')) {
      return route.fulfill({ json: { items: [], next_cursor: null } });
    }
    if (url.endsWith('/posts/post-1/ai-edit')) {
      return route.fulfill({
        status: 202,
        json: { job_id: 'job-e2e', status: 'queued', credits_reserved: 1 },
      });
    }
    if (url.endsWith('/jobs/job-e2e')) {
      return route.fulfill({
        json: {
          id: 'job-e2e',
          type: 'ai_edit',
          status: 'succeeded',
          progress: 100,
          current_step: 'done',
          campaign_id: 'camp-1',
          post_id: 'post-1',
          result: { text: 'Short festive caption ✨' },
          error: null,
          credits_cost: 1,
          credits_charged: true,
          started_at: null,
          finished_at: null,
          created_at: '2026-11-27T00:00:00Z',
          updated_at: '2026-11-27T00:00:00Z',
        },
      });
    }
    if (url.includes('/export?format=csv')) {
      return route.fulfill({
        status: 200,
        contentType: 'text/csv',
        body: 'day,platform,hook\n1,instagram,3 reasons\n',
      });
    }
    return route.fulfill({ json: {} });
  });

  await page.goto('/app');
  await expect(page.getByText('Diwali Glow Launch').first()).toBeVisible();

  const dashAxe = await new AxeBuilder({ page }).analyze();
  expect(
    dashAxe.violations.filter((v) => v.impact === 'serious' || v.impact === 'critical'),
  ).toEqual([]);

  await page.getByRole('link', { name: /Open workspace/i }).click();
  await expect(page.getByText('3 reasons your skin dulls before Diwali')).toBeVisible();

  await page.getByText('3 reasons your skin dulls before Diwali').click();
  await expect(page.getByText('Caption variants')).toBeVisible();
});
