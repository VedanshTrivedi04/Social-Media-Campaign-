import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { apiClient, unwrap } from '@/api/client';
import { friendlyErrorMessage, isUpgradeError } from '@/api/errors';
import { queryKeys } from '@/api/queries/queryKeys';
import type { components } from '@/api/schema';
import { trackEvent } from '@/lib/analytics';
import { useAuthStore } from '@/stores/authStore';
import { useUiStore } from '@/stores/uiStore';

export type Campaign = components['schemas']['CampaignResponse'];
export type CampaignCreate = components['schemas']['CampaignCreate'];
export type CampaignUpdate = components['schemas']['CampaignUpdate'];
export type CampaignStatus = components['schemas']['CampaignStatus'];
export type StrategyResponse = components['schemas']['StrategyResponse'];
export type CampaignStrategy = components['schemas']['CampaignStrategy'];
export type CalendarResponse = components['schemas']['CalendarResponse'];
export type Post = components['schemas']['PostResponse'];
export type PostUpdate = components['schemas']['PostUpdate'];
export type PostStatus = components['schemas']['PostStatus'];

export function useCampaignsQuery(filters?: { status?: string; brandId?: string; q?: string }) {
  const accessToken = useAuthStore((s) => s.accessToken);
  return useQuery({
    queryKey: queryKeys.campaigns(filters),
    enabled: Boolean(accessToken),
    queryFn: () =>
      unwrap(
        apiClient.GET('/api/v1/campaigns', {
          params: {
            query: {
              status:
                filters?.status && filters.status !== 'all'
                  ? (filters.status as CampaignStatus)
                  : undefined,
              brand_id:
                filters?.brandId && filters.brandId !== 'all' ? filters.brandId : undefined,
              q: filters?.q || undefined,
            },
          },
        }),
      ),
  });
}

export function useCampaignQuery(id: string | undefined) {
  return useQuery({
    queryKey: queryKeys.campaign(id ?? ''),
    enabled: Boolean(id),
    queryFn: () =>
      unwrap(
        apiClient.GET('/api/v1/campaigns/{campaign_id}', {
          params: { path: { campaign_id: id! } },
        }),
      ),
  });
}

export function useCreateCampaignMutation() {
  const qc = useQueryClient();
  const openUpgrade = useUiStore((s) => s.openUpgradeModal);
  return useMutation({
    mutationFn: (body: CampaignCreate) => unwrap(apiClient.POST('/api/v1/campaigns', { body })),
    onSuccess: (c) => {
      qc.invalidateQueries({ queryKey: ['campaigns'] });
      trackEvent('campaign_created', { objective: c.objective });
    },
    onError: (err) => {
      if (isUpgradeError(err)) openUpgrade(err.message);
      else toast.error(friendlyErrorMessage(err));
    },
  });
}

export function useUpdateCampaignMutation(campaignId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: CampaignUpdate) =>
      unwrap(
        apiClient.PATCH('/api/v1/campaigns/{campaign_id}', {
          params: { path: { campaign_id: campaignId } },
          body,
        }),
      ),
    onSuccess: (c) => {
      qc.setQueryData(queryKeys.campaign(campaignId), c);
      qc.invalidateQueries({ queryKey: ['campaigns'] });
      qc.invalidateQueries({ queryKey: queryKeys.calendar(campaignId) });
      toast.success('Campaign updated');
    },
    onError: (err) => toast.error(friendlyErrorMessage(err)),
  });
}

export function useDeleteCampaignMutation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (campaignId: string) =>
      unwrap(
        apiClient.DELETE('/api/v1/campaigns/{campaign_id}', {
          params: { path: { campaign_id: campaignId } },
        }),
      ),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['campaigns'] });
      toast.success('Campaign deleted');
    },
    onError: (err) => toast.error(friendlyErrorMessage(err)),
  });
}

export function useDuplicateCampaignMutation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (campaignId: string) =>
      unwrap(
        apiClient.POST('/api/v1/campaigns/{campaign_id}/duplicate', {
          params: { path: { campaign_id: campaignId } },
        }),
      ),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['campaigns'] });
      toast.success('Campaign duplicated');
    },
    onError: (err) => toast.error(friendlyErrorMessage(err)),
  });
}

export function useSaveTemplateMutation(campaignId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (name: string) =>
      unwrap(
        apiClient.POST('/api/v1/campaigns/{campaign_id}/save-as-template', {
          params: { path: { campaign_id: campaignId } },
          body: { name },
        }),
      ),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: queryKeys.templates });
      toast.success('Saved as template');
    },
    onError: (err) => toast.error(friendlyErrorMessage(err)),
  });
}

export function useGenerateCampaignMutation() {
  const openUpgrade = useUiStore((s) => s.openUpgradeModal);
  return useMutation({
    mutationFn: (campaignId: string) =>
      unwrap(
        apiClient.POST('/api/v1/campaigns/{campaign_id}/generate', {
          params: { path: { campaign_id: campaignId } },
        }),
      ),
    onSuccess: () => {
      trackEvent('generation_started');
    },
    onError: (err) => {
      if (isUpgradeError(err)) openUpgrade(err.message);
      else toast.error(friendlyErrorMessage(err));
    },
  });
}
