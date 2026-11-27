import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { API_BASE_URL, apiClient, refreshAccessToken, unwrap } from '@/api/client';
import { friendlyErrorMessage, isUpgradeError } from '@/api/errors';
import { queryKeys } from '@/api/queries/queryKeys';
import type { components } from '@/api/schema';
import { trackEvent } from '@/lib/analytics';
import { useAuthStore } from '@/stores/authStore';
import { useUiStore } from '@/stores/uiStore';

type CampaignStrategy = components['schemas']['CampaignStrategy'];
type CalendarResponse = components['schemas']['CalendarResponse'];
type PostResponse = components['schemas']['PostResponse'];
type PostUpdate = components['schemas']['PostUpdate'];
type RegeneratePostRequest = components['schemas']['RegeneratePostRequest'];
type AiEditRequest = components['schemas']['AiEditRequest'];
type Platform = components['schemas']['Platform'];

export function useStrategyQuery(campaignId: string | undefined) {
  return useQuery({
    queryKey: queryKeys.strategy(campaignId ?? ''),
    enabled: Boolean(campaignId),
    queryFn: () =>
      unwrap(
        apiClient.GET('/api/v1/campaigns/{campaign_id}/strategy', {
          params: { path: { campaign_id: campaignId! } },
        }),
      ),
  });
}

export function useStrategyVersionsQuery(campaignId: string | undefined) {
  return useQuery({
    queryKey: queryKeys.strategyVersions(campaignId ?? ''),
    enabled: Boolean(campaignId),
    queryFn: () =>
      unwrap(
        apiClient.GET('/api/v1/campaigns/{campaign_id}/strategy/versions', {
          params: { path: { campaign_id: campaignId! } },
        }),
      ),
  });
}

export function useUpdateStrategyMutation(campaignId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (data: CampaignStrategy) =>
      unwrap(
        apiClient.PATCH('/api/v1/campaigns/{campaign_id}/strategy', {
          params: { path: { campaign_id: campaignId } },
          body: { data },
        }),
      ),
    onSuccess: (s) => {
      qc.setQueryData(queryKeys.strategy(campaignId), s);
      qc.invalidateQueries({ queryKey: queryKeys.strategyVersions(campaignId) });
      toast.success('Strategy saved as new version');
    },
    onError: (err) => toast.error(friendlyErrorMessage(err)),
  });
}

export function useRegenerateStrategyMutation(campaignId: string) {
  const openUpgrade = useUiStore((s) => s.openUpgradeModal);
  return useMutation({
    mutationFn: (instructions?: string) =>
      unwrap(
        apiClient.POST('/api/v1/campaigns/{campaign_id}/strategy/regenerate', {
          params: { path: { campaign_id: campaignId } },
          body: { instructions: instructions || null },
        }),
      ),
    onError: (err) => {
      if (isUpgradeError(err)) openUpgrade(err.message);
      else toast.error(friendlyErrorMessage(err));
    },
  });
}

export function useRestoreStrategyVersionMutation(campaignId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (version: number) =>
      unwrap(
        apiClient.POST('/api/v1/campaigns/{campaign_id}/strategy/restore/{version}', {
          params: { path: { campaign_id: campaignId, version } },
        }),
      ),
    onSuccess: (s) => {
      qc.setQueryData(queryKeys.strategy(campaignId), s);
      qc.invalidateQueries({ queryKey: queryKeys.strategyVersions(campaignId) });
      toast.success(`Restored version ${s.version}`);
    },
    onError: (err) => toast.error(friendlyErrorMessage(err)),
  });
}

export function useCalendarQuery(campaignId: string | undefined) {
  return useQuery({
    queryKey: queryKeys.calendar(campaignId ?? ''),
    enabled: Boolean(campaignId),
    queryFn: () =>
      unwrap(
        apiClient.GET('/api/v1/campaigns/{campaign_id}/calendar', {
          params: { path: { campaign_id: campaignId! } },
        }),
      ),
  });
}

export function usePostQuery(postId: string | undefined) {
  return useQuery({
    queryKey: queryKeys.post(postId ?? ''),
    enabled: Boolean(postId),
    queryFn: () =>
      unwrap(
        apiClient.GET('/api/v1/posts/{post_id}', {
          params: { path: { post_id: postId! } },
        }),
      ),
  });
}

export function usePostVersionsQuery(postId: string | undefined) {
  return useQuery({
    queryKey: queryKeys.postVersions(postId ?? ''),
    enabled: Boolean(postId),
    queryFn: async () =>
      (
        await unwrap(
          apiClient.GET('/api/v1/posts/{post_id}/versions', {
            params: { path: { post_id: postId! } },
          }),
        )
      ).items,
  });
}

export function useUpdatePostMutation(campaignId?: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ postId, body }: { postId: string; body: PostUpdate }) =>
      unwrap(
        apiClient.PATCH('/api/v1/posts/{post_id}', {
          params: { path: { post_id: postId } },
          body,
        }),
      ),
    onMutate: async ({ postId, body }) => {
      if (!campaignId) return undefined;
      await qc.cancelQueries({ queryKey: queryKeys.calendar(campaignId) });
      const prevCalendar = qc.getQueryData<CalendarResponse>(queryKeys.calendar(campaignId));
      if (prevCalendar) {
        qc.setQueryData<CalendarResponse>(queryKeys.calendar(campaignId), {
          ...prevCalendar,
          posts: prevCalendar.posts.map((p) =>
            p.id === postId
              ? {
                  ...p,
                  day_number: body.day_number ?? p.day_number,
                  position: body.position ?? p.position,
                  status: body.status ?? p.status,
                  post_time: body.post_time ?? p.post_time,
                  topic: body.topic ?? p.topic,
                  hook: body.hook ?? p.hook,
                }
              : p,
          ),
        });
      }
      return { prevCalendar };
    },
    onError: (err, _vars, ctx) => {
      if (campaignId && ctx?.prevCalendar) {
        qc.setQueryData(queryKeys.calendar(campaignId), ctx.prevCalendar);
      }
      toast.error(friendlyErrorMessage(err));
    },
    onSuccess: (updated: PostResponse, vars) => {
      qc.setQueryData(queryKeys.post(vars.postId), updated);
      if (vars.body.status) {
        trackEvent('post_status_changed', { status: vars.body.status });
      }
      if (campaignId) {
        qc.invalidateQueries({ queryKey: queryKeys.calendar(campaignId) });
      }
    },
  });
}

export function useRegeneratePostMutation(postId: string) {
  const openUpgrade = useUiStore((s) => s.openUpgradeModal);
  return useMutation({
    mutationFn: (body: RegeneratePostRequest) =>
      unwrap(
        apiClient.POST('/api/v1/posts/{post_id}/regenerate', {
          params: { path: { post_id: postId } },
          body,
        }),
      ),
    onSuccess: (_data, vars) => {
      trackEvent('post_regenerated', { field: vars.field });
    },
    onError: (err) => {
      if (isUpgradeError(err)) openUpgrade(err.message);
      else toast.error(friendlyErrorMessage(err));
    },
  });
}

export function useAiEditPostMutation(postId: string) {
  const openUpgrade = useUiStore((s) => s.openUpgradeModal);
  return useMutation({
    mutationFn: (body: AiEditRequest) =>
      unwrap(
        apiClient.POST('/api/v1/posts/{post_id}/ai-edit', {
          params: { path: { post_id: postId } },
          body,
        }),
      ),
    onSuccess: (_data, vars) => {
      trackEvent('ai_edit_used', { action: vars.action });
    },
    onError: (err) => {
      if (isUpgradeError(err)) openUpgrade(err.message);
      else toast.error(friendlyErrorMessage(err));
    },
  });
}

export function useGenerateVariantsMutation(postId: string) {
  const openUpgrade = useUiStore((s) => s.openUpgradeModal);
  return useMutation({
    mutationFn: (platforms: Platform[]) =>
      unwrap(
        apiClient.POST('/api/v1/posts/{post_id}/variants', {
          params: { path: { post_id: postId } },
          body: { platforms },
        }),
      ),
    onError: (err) => {
      if (isUpgradeError(err)) openUpgrade(err.message);
      else toast.error(friendlyErrorMessage(err));
    },
  });
}

export function useGeneratePostImageMutation(postId: string) {
  const openUpgrade = useUiStore((s) => s.openUpgradeModal);
  return useMutation({
    mutationFn: () =>
      unwrap(
        apiClient.POST('/api/v1/posts/{post_id}/image', {
          params: { path: { post_id: postId } },
        }),
      ),
    onError: (err) => {
      if (isUpgradeError(err)) openUpgrade(err.message);
      else toast.error(friendlyErrorMessage(err));
    },
  });
}

export function useRestorePostVersionMutation(postId: string, campaignId?: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (version: number) =>
      unwrap(
        apiClient.POST('/api/v1/posts/{post_id}/restore/{version}', {
          params: { path: { post_id: postId, version } },
        }),
      ),
    onSuccess: (updated) => {
      qc.setQueryData(queryKeys.post(postId), updated);
      qc.invalidateQueries({ queryKey: queryKeys.postVersions(postId) });
      if (campaignId) qc.invalidateQueries({ queryKey: queryKeys.calendar(campaignId) });
      toast.success('Post version restored');
    },
    onError: (err) => toast.error(friendlyErrorMessage(err)),
  });
}

const EXPORT_POLL_MS = 2000;
const EXPORT_MAX_POLLS = 90;

async function requestExport(url: string): Promise<Response> {
  const send = () => {
    const token = useAuthStore.getState().accessToken;
    const headers: Record<string, string> = token ? { Authorization: `Bearer ${token}` } : {};
    return fetch(url, { credentials: 'include', headers });
  };
  const response = await send();
  return response.status === 401 && (await refreshAccessToken()) ? send() : response;
}

/** A slow PDF is rendered by a background job; wait for it and return its file URL. */
async function waitForExportJob(jobId: string): Promise<string> {
  for (let attempt = 0; attempt < EXPORT_MAX_POLLS; attempt += 1) {
    const job = await unwrap(
      apiClient.GET('/api/v1/jobs/{job_id}', { params: { path: { job_id: jobId } } }),
    );
    if (job.status === 'succeeded' && job.download_url) return job.download_url;
    if (job.status === 'failed' || job.status === 'cancelled') break;
    await new Promise((resolve) => setTimeout(resolve, EXPORT_POLL_MS));
  }
  throw new Error('Export failed. Please try again.');
}

function saveLink(href: string, filename: string) {
  const a = document.createElement('a');
  a.href = href;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
}

export async function downloadCampaignExport(
  campaignId: string,
  format: 'csv' | 'xlsx' | 'pdf' | 'ics',
  filenameBase: string,
) {
  const res = await requestExport(
    `${API_BASE_URL}/api/v1/campaigns/${campaignId}/export?format=${format}`,
  );
  if (!res.ok) {
    throw new Error(`Export failed (${res.status})`);
  }
  if (res.status === 202) {
    const { job_id: jobId } = (await res.json()) as { job_id: string };
    // The storage URL is cross-origin and already sends a download disposition.
    saveLink(await waitForExportJob(jobId), `${filenameBase}.${format}`);
  } else {
    const url = URL.createObjectURL(await res.blob());
    saveLink(url, `${filenameBase}.${format}`);
    URL.revokeObjectURL(url);
  }
  trackEvent('export_downloaded', { format });
}
