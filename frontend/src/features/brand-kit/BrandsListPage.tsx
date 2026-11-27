import { useState } from 'react';
import { Link } from 'react-router-dom';
import { ExternalLink, Layers, Pencil, Plus, Trash2 } from 'lucide-react';
import { useBrandsQuery, useDeleteBrandMutation } from '@/api/queries/useBrands';
import { ConfirmDialog } from '@/components/common/ConfirmDialog';
import { EmptyState } from '@/components/common/EmptyState';
import { ErrorState } from '@/components/common/ErrorState';
import { PageHeader } from '@/components/common/PageHeader';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent } from '@/components/ui/card';
import { Skeleton } from '@/components/ui/skeleton';

export default function BrandsListPage() {
  const brandsQuery = useBrandsQuery();
  const deleteMutation = useDeleteBrandMutation();
  const [deleteTarget, setDeleteTarget] = useState<{ id: string; name: string } | null>(null);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Brand Kits"
        description="Manage your brand voice, audience personas, products, and visual identity."
        actions={
          <Button asChild>
            <Link to="/app/brands/new">
              <Plus className="h-4 w-4" aria-hidden="true" />
              New brand kit
            </Link>
          </Button>
        }
      />

      {brandsQuery.isLoading ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {[1, 2, 3].map((i) => (
            <Skeleton key={i} className="h-44 w-full rounded-card" />
          ))}
        </div>
      ) : brandsQuery.isError ? (
        <ErrorState onRetry={() => void brandsQuery.refetch()} />
      ) : (brandsQuery.data?.length ?? 0) === 0 ? (
        <EmptyState
          icon={<Layers className="h-6 w-6" />}
          title="No Brand Kits yet"
          description="Create a Brand Kit manually or auto-fill it from your website URL in seconds."
          action={
            <Button asChild>
              <Link to="/app/brands/new">Create your first brand</Link>
            </Button>
          }
        />
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {brandsQuery.data?.map((brand) => (
            <Card key={brand.id} className="flex flex-col justify-between">
              <CardContent className="p-5">
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-3 min-w-0">
                    <div
                      className="flex h-11 w-11 shrink-0 items-center justify-center rounded-control font-display text-h3 font-bold text-white"
                      style={{ backgroundColor: brand.colors[0] || '#4F46E5' }}
                    >
                      {brand.name.slice(0, 2).toUpperCase()}
                    </div>
                    <div className="min-w-0">
                      <h2 className="font-display text-h3 font-semibold text-text truncate">
                        {brand.name}
                      </h2>
                      <p className="text-caption text-text-muted truncate">
                        {brand.industry || 'General'}
                      </p>
                    </div>
                  </div>
                  <Badge variant="outline" className="capitalize">
                    {brand.language_default}
                  </Badge>
                </div>

                {brand.description && (
                  <p className="mt-3 line-clamp-2 text-small text-text-muted">{brand.description}</p>
                )}

                <div className="mt-4 flex items-center gap-1.5">
                  {brand.colors.slice(0, 5).map((c) => (
                    <span
                      key={c}
                      className="h-5 w-5 rounded-full border border-border-strong"
                      style={{ backgroundColor: c }}
                      title={c}
                    />
                  ))}
                  {brand.website && (
                    <a
                      href={brand.website}
                      target="_blank"
                      rel="noreferrer"
                      className="ml-auto inline-flex items-center gap-1 text-caption text-primary-600 hover:underline"
                    >
                      Website
                      <ExternalLink className="h-3 w-3" aria-hidden="true" />
                    </a>
                  )}
                </div>

                <div className="mt-4 flex items-center justify-between border-t border-border pt-3">
                  <Button asChild variant="outline" size="sm">
                    <Link to={`/app/brands/${brand.id}`}>
                      <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
                      Edit kit
                    </Link>
                  </Button>
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => setDeleteTarget({ id: brand.id, name: brand.name })}
                    aria-label={`Delete ${brand.name}`}
                    className="text-danger hover:bg-danger-bg hover:text-danger"
                  >
                    <Trash2 className="h-4 w-4" />
                  </Button>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        onOpenChange={(open) => !open && setDeleteTarget(null)}
        title={`Delete ${deleteTarget?.name ?? 'brand'}?`}
        description="This removes the brand kit, personas, and products. Existing campaigns keep their generated copy."
        confirmLabel="Delete brand"
        destructive
        loading={deleteMutation.isPending}
        onConfirm={async () => {
          if (!deleteTarget) return;
          await deleteMutation.mutateAsync(deleteTarget.id);
          setDeleteTarget(null);
        }}
      />
    </div>
  );
}
