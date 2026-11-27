import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { apiClient, unwrap } from '@/api/client';
import { friendlyErrorMessage, isUpgradeError } from '@/api/errors';
import { queryKeys } from '@/api/queries/queryKeys';
import type { components } from '@/api/schema';
import { trackEvent } from '@/lib/analytics';
import { useAuthStore } from '@/stores/authStore';
import { useUiStore } from '@/stores/uiStore';

export type Brand = components['schemas']['BrandResponse'];
export type BrandCreate = components['schemas']['BrandCreate'];
export type BrandUpdate = components['schemas']['BrandUpdate'];
export type Persona = components['schemas']['PersonaResponse'];
export type PersonaCreate = components['schemas']['PersonaCreate'];
export type PersonaUpdate = components['schemas']['PersonaUpdate'];
export type Product = components['schemas']['ProductResponse'];
export type ProductCreate = components['schemas']['ProductCreate'];
export type ProductUpdate = components['schemas']['ProductUpdate'];
export type Competitor = components['schemas']['CompetitorResponse'];
export type CompetitorCreate = components['schemas']['CompetitorCreate'];

export function useBrandsQuery() {
  const accessToken = useAuthStore((s) => s.accessToken);
  return useQuery({
    queryKey: queryKeys.brands,
    enabled: Boolean(accessToken),
    queryFn: async () => (await unwrap(apiClient.GET('/api/v1/brands'))).items,
  });
}

export function useBrandQuery(id: string | undefined) {
  return useQuery({
    queryKey: queryKeys.brand(id ?? ''),
    enabled: Boolean(id && id !== 'new'),
    queryFn: () =>
      unwrap(apiClient.GET('/api/v1/brands/{brand_id}', { params: { path: { brand_id: id! } } })),
  });
}

export function useCreateBrandMutation() {
  const qc = useQueryClient();
  const openUpgrade = useUiStore((s) => s.openUpgradeModal);
  return useMutation({
    mutationFn: (body: BrandCreate) => unwrap(apiClient.POST('/api/v1/brands', { body })),
    onSuccess: (brand) => {
      qc.invalidateQueries({ queryKey: queryKeys.brands });
      trackEvent('brand_created', { brand_id: brand.id });
      toast.success('Brand created');
    },
    onError: (err) => {
      if (isUpgradeError(err)) openUpgrade(err.message);
      else toast.error(friendlyErrorMessage(err));
    },
  });
}

export function useUpdateBrandMutation(brandId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: BrandUpdate) =>
      unwrap(
        apiClient.PATCH('/api/v1/brands/{brand_id}', {
          params: { path: { brand_id: brandId } },
          body,
        }),
      ),
    onSuccess: (brand) => {
      qc.setQueryData(queryKeys.brand(brandId), brand);
      qc.invalidateQueries({ queryKey: queryKeys.brands });
      toast.success('Brand saved');
    },
    onError: (err) => toast.error(friendlyErrorMessage(err)),
  });
}

export function useDeleteBrandMutation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (brandId: string) =>
      unwrap(
        apiClient.DELETE('/api/v1/brands/{brand_id}', {
          params: { path: { brand_id: brandId } },
        }),
      ),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: queryKeys.brands });
      toast.success('Brand deleted');
    },
    onError: (err) => toast.error(friendlyErrorMessage(err)),
  });
}

export function useAutofillBrandMutation() {
  const openUpgrade = useUiStore((s) => s.openUpgradeModal);
  return useMutation({
    mutationFn: (url: string) => unwrap(apiClient.POST('/api/v1/brands/autofill', { body: { url } })),
    onSuccess: () => {
      trackEvent('brand_autofill_used');
    },
    onError: (err) => {
      if (isUpgradeError(err)) openUpgrade(err.message);
      else toast.error(friendlyErrorMessage(err));
    },
  });
}

export function useVoiceSamplesMutation(brandId: string) {
  return useMutation({
    mutationFn: (texts: string[]) =>
      unwrap(
        apiClient.POST('/api/v1/brands/{brand_id}/voice-samples', {
          params: { path: { brand_id: brandId } },
          body: { texts },
        }),
      ),
    onSuccess: () => toast.success('Voice samples queued for indexing'),
    onError: (err) => toast.error(friendlyErrorMessage(err)),
  });
}

export function usePersonasQuery(brandId: string | undefined) {
  return useQuery({
    queryKey: queryKeys.personas(brandId ?? ''),
    enabled: Boolean(brandId && brandId !== 'new'),
    queryFn: async () =>
      (
        await unwrap(
          apiClient.GET('/api/v1/brands/{brand_id}/personas', {
            params: { path: { brand_id: brandId! } },
          }),
        )
      ).items,
  });
}

export function useCreatePersonaMutation(brandId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: PersonaCreate) =>
      unwrap(
        apiClient.POST('/api/v1/brands/{brand_id}/personas', {
          params: { path: { brand_id: brandId } },
          body,
        }),
      ),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: queryKeys.personas(brandId) });
      toast.success('Persona added');
    },
    onError: (err) => toast.error(friendlyErrorMessage(err)),
  });
}

export function useDeletePersonaMutation(brandId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (personaId: string) =>
      unwrap(
        apiClient.DELETE('/api/v1/brands/{brand_id}/personas/{item_id}', {
          params: { path: { brand_id: brandId, item_id: personaId } },
        }),
      ),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: queryKeys.personas(brandId) });
      toast.success('Persona removed');
    },
    onError: (err) => toast.error(friendlyErrorMessage(err)),
  });
}

export function useProductsQuery(brandId: string | undefined) {
  return useQuery({
    queryKey: queryKeys.products(brandId ?? ''),
    enabled: Boolean(brandId && brandId !== 'new'),
    queryFn: async () =>
      (
        await unwrap(
          apiClient.GET('/api/v1/brands/{brand_id}/products', {
            params: { path: { brand_id: brandId! } },
          }),
        )
      ).items,
  });
}

export function useCreateProductMutation(brandId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: ProductCreate) =>
      unwrap(
        apiClient.POST('/api/v1/brands/{brand_id}/products', {
          params: { path: { brand_id: brandId } },
          body,
        }),
      ),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: queryKeys.products(brandId) });
      toast.success('Product added');
    },
    onError: (err) => toast.error(friendlyErrorMessage(err)),
  });
}

export function useDeleteProductMutation(brandId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (productId: string) =>
      unwrap(
        apiClient.DELETE('/api/v1/brands/{brand_id}/products/{item_id}', {
          params: { path: { brand_id: brandId, item_id: productId } },
        }),
      ),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: queryKeys.products(brandId) });
      toast.success('Product removed');
    },
    onError: (err) => toast.error(friendlyErrorMessage(err)),
  });
}

export function useCompetitorsQuery(brandId: string | undefined) {
  return useQuery({
    queryKey: queryKeys.competitors(brandId ?? ''),
    enabled: Boolean(brandId && brandId !== 'new'),
    queryFn: async () =>
      (
        await unwrap(
          apiClient.GET('/api/v1/brands/{brand_id}/competitors', {
            params: { path: { brand_id: brandId! } },
          }),
        )
      ).items,
  });
}

export function useCreateCompetitorMutation(brandId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: CompetitorCreate) =>
      unwrap(
        apiClient.POST('/api/v1/brands/{brand_id}/competitors', {
          params: { path: { brand_id: brandId } },
          body,
        }),
      ),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: queryKeys.competitors(brandId) });
      toast.success('Competitor added');
    },
    onError: (err) => toast.error(friendlyErrorMessage(err)),
  });
}

export function useDeleteCompetitorMutation(brandId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (competitorId: string) =>
      unwrap(
        apiClient.DELETE('/api/v1/brands/{brand_id}/competitors/{item_id}', {
          params: { path: { brand_id: brandId, item_id: competitorId } },
        }),
      ),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: queryKeys.competitors(brandId) });
      toast.success('Competitor removed');
    },
    onError: (err) => toast.error(friendlyErrorMessage(err)),
  });
}

export async function uploadAssetFile(
  file: File,
  kind: 'logo' | 'product' | 'creative',
  brandId?: string,
) {
  const mime = (
    ['image/png', 'image/jpeg', 'image/webp', 'image/svg+xml', 'application/pdf'].includes(
      file.type,
    )
      ? file.type
      : 'image/png'
  ) as components['schemas']['UploadUrlRequest']['mime'];

  const presign = await unwrap(
    apiClient.POST('/api/v1/assets/upload-url', {
      body: { kind, mime, size: file.size, brand_id: brandId ?? null },
    }),
  );

  const putRes = await fetch(presign.upload_url, {
    method: presign.method || 'PUT',
    headers: presign.headers,
    body: file,
  });
  if (!putRes.ok) {
    throw new Error('File upload failed');
  }

  return unwrap(
    apiClient.POST('/api/v1/assets/{asset_id}/confirm', {
      params: { path: { asset_id: presign.asset_id } },
    }),
  );
}
