import posthog from 'posthog-js';

let initialized = false;

export function initAnalytics() {
  const key = import.meta.env.VITE_POSTHOG_KEY;
  if (!key || initialized || typeof window === 'undefined') return;
  posthog.init(key, {
    api_host: 'https://app.posthog.com',
    autocapture: false,
    capture_pageview: true,
    persistence: 'memory',
  });
  initialized = true;
}

export type AnalyticsEvent =
  | 'signup_completed'
  | 'brand_created'
  | 'brand_autofill_used'
  | 'campaign_created'
  | 'generation_started'
  | 'generation_completed'
  | 'generation_failed'
  | 'post_regenerated'
  | 'ai_edit_used'
  | 'post_status_changed'
  | 'export_downloaded'
  | 'upgrade_clicked'
  | 'subscription_started';

export function trackEvent(
  event: AnalyticsEvent,
  properties?: Record<string, string | number | boolean | undefined>,
) {
  if (!initialized) return;
  posthog.capture(event, properties);
}
