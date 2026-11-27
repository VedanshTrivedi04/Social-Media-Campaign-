import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Image as ImageIcon, Trash2 } from 'lucide-react';
import { toast } from 'sonner';
import { apiClient, unwrap } from '@/api/client';
import { friendlyErrorMessage } from '@/api/errors';
import { queryKeys } from '@/api/queries/queryKeys';
import { uploadAssetFile, useBrandsQuery } from '@/api/queries/useBrands';
import { ConfirmDialog } from '@/components/common/ConfirmDialog';
import { EmptyState } from '@/components/common/EmptyState';
import { ErrorState } from '@/components/common/ErrorState';
import { FileDropzone } from '@/components/common/FileDropzone';
import { PageHeader } from '@/components/common/PageHeader';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import { Skeleton } from '@/components/ui/skeleton';
import { formatBytes } from '@/lib/format';

export default function AssetsPage() {
  const qc = useQueryClient();
  const [brandId, setBrandId] = useState('all');
  const [kind, setKind] = useState('all');
  const [uploading, setUploading] = useState(false);
  const [deleteId, setDeleteId] = useState<string | null>(null);

  const brandsQuery = useBrandsQuery();
  const assetsQuery = useQuery({
    queryKey: queryKeys.assets({ brandId, kind }),
    queryFn: async () =>
      (
        await unwrap(
          apiClient.GET('/api/v1/assets', {
            params: {
              query: {
                brand_id: brandId !== 'all' ? brandId : undefined,
                kind:
                  kind !== 'all'
                    ? (kind as 'logo' | 'product' | 'creative' | 'export')
                    : undefined,
              },
            },
          }),
        )
      ).items,
  });

  const deleteAsset = useMutation({
    mutationFn: (assetId: string) =>
      unwrap(
        apiClient.DELETE('/api/v1/assets/{asset_id}', {
          params: { path: { asset_id: assetId } },
        }),
      ),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['assets'] });
      toast.success('Asset deleted');
    },
    onError: (err) => toast.error(friendlyErrorMessage(err)),
  });

  return (
    <div className="space-y-6">
      <PageHeader
        title="Assets Library"
        description="Logos, product photos, and AI-generated creatives."
      />

      <FileDropzone
        label="Upload brand logo or product image"
        disabled={uploading}
        onFilesSelected={async (files) => {
          if (!files[0]) return;
          setUploading(true);
          try {
            await uploadAssetFile(files[0], 'creative', brandId !== 'all' ? brandId : undefined);
            qc.invalidateQueries({ queryKey: ['assets'] });
            toast.success('Asset uploaded');
          } catch {
            toast.error('Upload failed');
          } finally {
            setUploading(false);
          }
        }}
      />

      <div className="flex flex-wrap items-center gap-2">
        <Select value={brandId} onValueChange={setBrandId}>
          <SelectTrigger className="w-44" aria-label="Filter by brand">
            <SelectValue placeholder="All brands" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All brands</SelectItem>
            {(brandsQuery.data ?? []).map((b) => (
              <SelectItem key={b.id} value={b.id}>
                {b.name}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        <Select value={kind} onValueChange={setKind}>
          <SelectTrigger className="w-40" aria-label="Filter by kind">
            <SelectValue placeholder="All kinds" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All types</SelectItem>
            <SelectItem value="logo">Logo</SelectItem>
            <SelectItem value="product">Product</SelectItem>
            <SelectItem value="creative">Creative</SelectItem>
          </SelectContent>
        </Select>
      </div>

      {assetsQuery.isLoading ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[1, 2, 3, 4].map((i) => (
            <Skeleton key={i} className="h-48 w-full" />
          ))}
        </div>
      ) : assetsQuery.isError ? (
        <ErrorState onRetry={() => void assetsQuery.refetch()} />
      ) : (assetsQuery.data?.length ?? 0) === 0 ? (
        <EmptyState
          icon={<ImageIcon className="h-6 w-6" />}
          title="No assets yet"
          description="Upload logos or product images above to use across your Brand Kits."
        />
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {assetsQuery.data?.map((asset) => (
            <div
              key={asset.id}
              className="overflow-hidden rounded-card border border-border bg-surface shadow-card"
            >
              <div className="aspect-video bg-surface-muted flex items-center justify-center overflow-hidden">
                {asset.url ? (
                  <img
                    src={asset.url}
                    alt={asset.prompt || `${asset.kind} asset`}
                    loading="lazy"
                    className="h-full w-full object-cover"
                  />
                ) : (
                  <ImageIcon className="h-8 w-8 text-text-subtle" />
                )}
              </div>
              <div className="flex items-center justify-between p-3">
                <div>
                  <Badge variant="outline" className="capitalize">
                    {asset.kind}
                  </Badge>
                  <p className="mt-1 text-caption text-text-muted tabular-nums">
                    {formatBytes(asset.size_bytes)}
                  </p>
                </div>
                <Button
                  variant="ghost"
                  size="icon"
                  aria-label="Delete asset"
                  onClick={() => setDeleteId(asset.id)}
                >
                  <Trash2 className="h-4 w-4 text-danger" />
                </Button>
              </div>
            </div>
          ))}
        </div>
      )}

      <ConfirmDialog
        open={Boolean(deleteId)}
        onOpenChange={(v) => !v && setDeleteId(null)}
        title="Delete asset?"
        description="This permanently removes the file from storage."
        confirmLabel="Delete"
        destructive
        loading={deleteAsset.isPending}
        onConfirm={async () => {
          if (!deleteId) return;
          await deleteAsset.mutateAsync(deleteId);
          setDeleteId(null);
        }}
      />
    </div>
  );
}
