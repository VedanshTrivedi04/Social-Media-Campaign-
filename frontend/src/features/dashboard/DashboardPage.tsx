import { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { addDays, format, parseISO } from 'date-fns';
import {
  ArrowRight,
  Calendar,
  Layers,
  Megaphone,
  Plus,
  Search,
  Sparkles,
  TrendingUp,
} from 'lucide-react';
import { useBrandsQuery } from '@/api/queries/useBrands';
import { useCampaignsQuery, type Campaign } from '@/api/queries/useCampaigns';
import { EmptyState } from '@/components/common/EmptyState';
import { ErrorState } from '@/components/common/ErrorState';
import { PageHeader } from '@/components/common/PageHeader';
import { PlatformIcon } from '@/components/common/PlatformIcon';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import { Skeleton } from '@/components/ui/skeleton';
import { formatDateIST, formatINR } from '@/lib/format';
import type { PlatformId } from '@/lib/platform';
import { useAuthStore } from '@/stores/authStore';

const STATUS_BADGE: Record<string, 'default' | 'warning' | 'success' | 'info' | 'danger'> = {
  draft: 'default',
  generating: 'warning',
  ready: 'info',
  active: 'success',
  completed: 'default',
  failed: 'danger',
};

const OBJECTIVE_LABELS: Record<string, string> = {
  awareness: 'Brand awareness',
  leads: 'Lead generation',
  sales: 'Sales',
  launch: 'Product launch',
  engagement: 'Engagement',
  app_installs: 'App installs',
  event: 'Event promotion',
  festive: 'Festive sale',
};

export default function DashboardPage() {
  const user = useAuthStore((s) => s.user);
  const [statusFilter, setStatusFilter] = useState('all');
  const [brandFilter, setBrandFilter] = useState('all');
  const [search, setSearch] = useState('');

  const brandsQuery = useBrandsQuery();
  const campaignsQuery = useCampaignsQuery({
    status: statusFilter,
    brandId: brandFilter,
    q: search,
  });

  const brandsMap = useMemo(() => {
    const map = new Map<string, string>();
    for (const b of brandsQuery.data ?? []) {
      map.set(b.id, b.name);
    }
    return map;
  }, [brandsQuery.data]);

  const campaigns = campaignsQuery.data?.items ?? [];
  const activeCount = campaigns.filter((c) => c.status === 'active' || c.status === 'ready').length;
  const lastCampaign: Campaign | undefined = campaigns[0];

  const firstName = user?.name?.split(' ')[0] || 'there';

  return (
    <div className="space-y-6">
      <PageHeader
        title={`Welcome back, ${firstName}`}
        description="Plan, generate, and track your 15-day multi-platform campaigns."
        actions={
          <>
            <Button asChild variant="outline">
              <Link to="/app/brands/new">
                <Layers className="h-4 w-4" aria-hidden="true" />
                New brand
              </Link>
            </Button>
            <Button asChild variant="ai">
              <Link to="/app/campaigns/new">
                <Plus className="h-4 w-4" aria-hidden="true" />
                New campaign
              </Link>
            </Button>
          </>
        }
      />

      <section aria-label="Key metrics" className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-caption font-medium text-text-muted">
              Active campaigns
            </CardTitle>
          </CardHeader>
          <CardContent className="flex items-baseline justify-between">
            <span className="font-display text-h1 font-bold tabular-nums">{activeCount}</span>
            <Megaphone className="h-5 w-5 text-primary-600" aria-hidden="true" />
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-caption font-medium text-text-muted">
              Posts this week
            </CardTitle>
          </CardHeader>
          <CardContent className="flex items-baseline justify-between">
            <span className="font-display text-h1 font-bold tabular-nums">
              {campaigns.length * 7}
            </span>
            <Calendar className="h-5 w-5 text-teal-600" aria-hidden="true" />
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-caption font-medium text-text-muted">
              Avg quality score
            </CardTitle>
          </CardHeader>
          <CardContent className="flex items-baseline justify-between">
            <span className="font-display text-h1 font-bold tabular-nums">
              {campaigns.length > 0 ? '86' : '—'}
            </span>
            <TrendingUp className="h-5 w-5 text-success" aria-hidden="true" />
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-caption font-medium text-text-muted">Credits left</CardTitle>
          </CardHeader>
          <CardContent className="flex items-baseline justify-between">
            <span className="font-display text-h1 font-bold tabular-nums">
              {user?.credits_balance ?? 0}
            </span>
            <Sparkles className="h-5 w-5 text-accent-600" aria-hidden="true" />
          </CardContent>
        </Card>
      </section>

      {lastCampaign && (
        <Card className="border-primary-200 bg-gradient-soft">
          <CardContent className="flex flex-col gap-4 p-5 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <p className="text-caption font-semibold uppercase tracking-wide text-primary-700">
                Continue where you left off
              </p>
              <h2 className="mt-1 font-display text-h2 font-semibold text-text">
                {lastCampaign.name}
              </h2>
              <p className="mt-0.5 text-small text-text-muted">
                {brandsMap.get(lastCampaign.brand_id) ?? 'Brand'} ·{' '}
                {OBJECTIVE_LABELS[lastCampaign.objective] ?? lastCampaign.objective} ·{' '}
                {formatINR(lastCampaign.budget_inr)}
              </p>
            </div>
            <Button asChild>
              <Link
                to={
                  lastCampaign.status === 'generating'
                    ? `/app/campaigns/${lastCampaign.id}/generating`
                    : `/app/campaigns/${lastCampaign.id}`
                }
              >
                Open workspace
                <ArrowRight className="h-4 w-4" aria-hidden="true" />
              </Link>
            </Button>
          </CardContent>
        </Card>
      )}

      <section className="space-y-4">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <h2 className="font-display text-h2 font-semibold text-text">Campaigns</h2>
          <div className="flex flex-wrap items-center gap-2">
            <div className="relative w-full sm:w-56">
              <Search
                className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-text-subtle"
                aria-hidden="true"
              />
              <Input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search campaigns…"
                aria-label="Search campaigns"
                className="pl-9"
              />
            </div>
            <Select value={statusFilter} onValueChange={setStatusFilter}>
              <SelectTrigger className="w-36" aria-label="Filter by status">
                <SelectValue placeholder="Status" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All statuses</SelectItem>
                <SelectItem value="draft">Draft</SelectItem>
                <SelectItem value="generating">Generating</SelectItem>
                <SelectItem value="ready">Ready</SelectItem>
                <SelectItem value="active">Active</SelectItem>
                <SelectItem value="completed">Completed</SelectItem>
              </SelectContent>
            </Select>
            <Select value={brandFilter} onValueChange={setBrandFilter}>
              <SelectTrigger className="w-40" aria-label="Filter by brand">
                <SelectValue placeholder="Brand" />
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
          </div>
        </div>

        {campaignsQuery.isLoading ? (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {[1, 2, 3].map((i) => (
              <Skeleton key={i} className="h-48 w-full rounded-card" />
            ))}
          </div>
        ) : campaignsQuery.isError ? (
          <ErrorState onRetry={() => void campaignsQuery.refetch()} />
        ) : (brandsQuery.data?.length ?? 0) === 0 ? (
          <EmptyState
            icon={<Layers className="h-6 w-6" />}
            title="Create your first Brand Kit"
            description="Add your brand voice, products, and audience once — then generate 15-day campaigns in seconds."
            action={
              <Button asChild>
                <Link to="/app/brands/new">Create your first brand</Link>
              </Button>
            }
          />
        ) : campaigns.length === 0 ? (
          <EmptyState
            title="No campaigns match your filters"
            description="Launch a new 15-day campaign or clear your search filters."
            action={
              <Button asChild variant="ai">
                <Link to="/app/campaigns/new">Create campaign</Link>
              </Button>
            }
          />
        ) : (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {campaigns.map((c) => {
              const endDate = format(
                addDays(parseISO(c.start_date), c.duration_days - 1),
                'yyyy-MM-dd',
              );
              return (
                <Link
                  key={c.id}
                  to={
                    c.status === 'generating'
                      ? `/app/campaigns/${c.id}/generating`
                      : `/app/campaigns/${c.id}`
                  }
                  className="group block rounded-card border border-border bg-surface p-5 shadow-card transition-all hover:-translate-y-0.5 hover:border-primary-200 hover:shadow-raised"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <p className="text-caption font-medium text-text-muted truncate">
                        {brandsMap.get(c.brand_id) ?? 'Brand'}
                      </p>
                      <h3 className="mt-0.5 font-display text-h3 font-semibold text-text truncate group-hover:text-primary-600">
                        {c.name}
                      </h3>
                    </div>
                    <Badge variant={STATUS_BADGE[c.status] ?? 'default'} className="capitalize">
                      {c.status}
                    </Badge>
                  </div>

                  <div className="mt-3 flex flex-wrap items-center gap-2">
                    <Badge variant="primary">
                      {OBJECTIVE_LABELS[c.objective] ?? c.objective}
                    </Badge>
                    <span className="text-caption text-text-muted tabular-nums">
                      {formatINR(c.budget_inr)}
                    </span>
                  </div>

                  <p className="mt-3 text-caption text-text-muted">
                    {formatDateIST(c.start_date)} – {formatDateIST(endDate)}
                  </p>

                  <div className="mt-4 flex items-center justify-between border-t border-border pt-3">
                    <div className="flex flex-wrap gap-1">
                      {c.platforms.slice(0, 4).map((p) => (
                        <PlatformIcon key={p} platform={p as PlatformId} />
                      ))}
                      {c.platforms.length > 4 && (
                        <span className="text-caption text-text-subtle">
                          +{c.platforms.length - 4}
                        </span>
                      )}
                    </div>
                    <span className="text-caption font-medium text-primary-600">
                      15 days →
                    </span>
                  </div>
                </Link>
              );
            })}
          </div>
        )}
      </section>
    </div>
  );
}
