import { useEffect, useState } from 'react';
import { History, Pencil, RefreshCw, Save, Sparkles } from 'lucide-react';
import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip as RechartsTooltip, BarChart, Bar, XAxis, YAxis } from 'recharts';
import { useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { queryKeys } from '@/api/queries/queryKeys';
import {
  useRegenerateStrategyMutation,
  useRestoreStrategyVersionMutation,
  useStrategyQuery,
  useStrategyVersionsQuery,
  useUpdateStrategyMutation,
} from '@/api/queries/useWorkspace';
import type { components } from '@/api/schema';
import { EmptyState } from '@/components/common/EmptyState';
import { ErrorState } from '@/components/common/ErrorState';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu';
import { Input } from '@/components/ui/input';
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover';
import { Skeleton } from '@/components/ui/skeleton';
import { Textarea } from '@/components/ui/textarea';
import { useJobStream } from '@/hooks/useJobStream';
import { formatDateIST, formatINR } from '@/lib/format';

type CampaignStrategy = components['schemas']['CampaignStrategy'];

const PILLAR_COLORS = ['#4F46E5', '#14B8A6', '#F43F5E', '#D97706', '#2563EB', '#7C3AED'];

interface StrategyTabProps {
  campaignId: string;
  budgetInr: number;
}

export function StrategyTab({ campaignId, budgetInr }: StrategyTabProps) {
  const qc = useQueryClient();
  const strategyQuery = useStrategyQuery(campaignId);
  const versionsQuery = useStrategyVersionsQuery(campaignId);
  const updateStrategy = useUpdateStrategyMutation(campaignId);
  const regenerateStrategy = useRegenerateStrategyMutation(campaignId);
  const restoreVersion = useRestoreStrategyVersionMutation(campaignId);

  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState<CampaignStrategy | null>(null);
  const [regenInstructions, setRegenInstructions] = useState('');
  const [regenJobId, setRegenJobId] = useState<string | null>(null);
  const [regenOpen, setRegenOpen] = useState(false);

  const jobStream = useJobStream(regenJobId);

  useEffect(() => {
    if (strategyQuery.data?.data) {
      setDraft(strategyQuery.data.data);
    }
  }, [strategyQuery.data]);

  useEffect(() => {
    if (jobStream.status === 'succeeded') {
      setRegenJobId(null);
      qc.invalidateQueries({ queryKey: queryKeys.strategy(campaignId) });
      qc.invalidateQueries({ queryKey: queryKeys.strategyVersions(campaignId) });
      toast.success('Strategy regenerated');
    } else if (jobStream.status === 'failed') {
      setRegenJobId(null);
      toast.error(jobStream.error || 'Strategy regeneration failed');
    }
  }, [jobStream.status, jobStream.error, qc, campaignId]);

  if (strategyQuery.isLoading) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-40 w-full" />
        <div className="grid gap-4 md:grid-cols-2">
          <Skeleton className="h-64" />
          <Skeleton className="h-64" />
        </div>
      </div>
    );
  }

  if (strategyQuery.isError) {
    return <ErrorState onRetry={() => void strategyQuery.refetch()} />;
  }

  const strategy = draft ?? strategyQuery.data?.data;
  if (!strategy) {
    return (
      <EmptyState
        title="No strategy generated yet"
        description="Generate this campaign to build a tailored multi-channel strategy."
      />
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Badge variant="primary">Version {strategyQuery.data?.version ?? 1}</Badge>
          <span className="text-caption text-text-muted">
            Posting cadence: {strategy.posting_frequency}
          </span>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button variant="outline" size="sm">
                <History className="h-4 w-4" aria-hidden="true" />
                Versions ({versionsQuery.data?.items.length ?? 1})
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end">
              {(versionsQuery.data?.items ?? []).map((v) => (
                <DropdownMenuItem
                  key={v.id}
                  onClick={() => restoreVersion.mutate(v.version)}
                  disabled={v.is_current}
                >
                  v{v.version} · {v.created_by.toUpperCase()} · {formatDateIST(v.created_at)}
                  {v.is_current ? ' (Current)' : ''}
                </DropdownMenuItem>
              ))}
            </DropdownMenuContent>
          </DropdownMenu>

          <Popover open={regenOpen} onOpenChange={setRegenOpen}>
            <PopoverTrigger asChild>
              <Button variant="outline" size="sm" loading={Boolean(regenJobId)}>
                <RefreshCw className="h-4 w-4" aria-hidden="true" />
                Regenerate · 2 credits
              </Button>
            </PopoverTrigger>
            <PopoverContent align="end" className="w-80 space-y-3">
              <p className="text-small font-semibold text-text">Regenerate strategy</p>
              <Textarea
                value={regenInstructions}
                onChange={(e) => setRegenInstructions(e.target.value)}
                placeholder="Optional instructions, e.g. Lean more into Reels and WhatsApp broadcasts"
              />
              <Button
                variant="ai"
                size="sm"
                className="w-full"
                loading={regenerateStrategy.isPending}
                onClick={async () => {
                  const job = await regenerateStrategy.mutateAsync(regenInstructions);
                  setRegenJobId(job.job_id);
                  setRegenOpen(false);
                }}
              >
                <Sparkles className="h-4 w-4" />
                Regenerate now
              </Button>
            </PopoverContent>
          </Popover>

          {editing ? (
            <Button
              size="sm"
              loading={updateStrategy.isPending}
              onClick={async () => {
                await updateStrategy.mutateAsync(strategy);
                setEditing(false);
              }}
            >
              <Save className="h-4 w-4" aria-hidden="true" />
              Save edits
            </Button>
          ) : (
            <Button variant="outline" size="sm" onClick={() => setEditing(true)}>
              <Pencil className="h-4 w-4" aria-hidden="true" />
              Edit strategy
            </Button>
          )}
        </div>
      </div>

      {/* Big Idea */}
      <div className="rounded-modal bg-gradient-brand p-[1.5px] shadow-card">
        <div className="rounded-[14.5px] bg-surface p-6 space-y-3">
          <Badge variant="teal">Big Idea</Badge>
          {editing ? (
            <div className="space-y-3">
              <Input
                value={strategy.tagline}
                onChange={(e) => setDraft({ ...strategy, tagline: e.target.value })}
                aria-label="Campaign tagline"
              />
              <Textarea
                value={strategy.big_idea}
                onChange={(e) => setDraft({ ...strategy, big_idea: e.target.value })}
                aria-label="Big idea"
              />
              <Textarea
                value={strategy.positioning}
                onChange={(e) => setDraft({ ...strategy, positioning: e.target.value })}
                aria-label="Positioning"
              />
            </div>
          ) : (
            <>
              <h2 className="font-display text-h1 font-bold text-text">“{strategy.tagline}”</h2>
              <p className="text-body text-text-muted">{strategy.big_idea}</p>
              <p className="text-small text-text">
                <strong>Positioning:</strong> {strategy.positioning}
              </p>
            </>
          )}
        </div>
      </div>

      {/* KPIs */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {strategy.kpis.map((kpi, idx) => (
          <Card key={idx}>
            <CardContent className="p-4">
              <p className="text-caption text-text-muted">{kpi.metric}</p>
              <p className="mt-1 font-display text-h2 font-bold text-primary-600 tabular-nums">
                {kpi.target}
              </p>
              <p className="text-caption text-text-subtle">{kpi.unit}</p>
            </CardContent>
          </Card>
        ))}
      </div>

      {/* Content Pillars + Platform Mix */}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Content Pillars</CardTitle>
          </CardHeader>
          <CardContent className="grid gap-4 sm:grid-cols-5 items-center">
            <div className="h-48 sm:col-span-2">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={strategy.pillars}
                    dataKey="share_pct"
                    nameKey="name"
                    innerRadius={42}
                    outerRadius={70}
                    paddingAngle={3}
                  >
                    {strategy.pillars.map((_, idx) => (
                      <Cell key={idx} fill={PILLAR_COLORS[idx % PILLAR_COLORS.length]} />
                    ))}
                  </Pie>
                  <RechartsTooltip />
                </PieChart>
              </ResponsiveContainer>
            </div>
            <div className="space-y-2.5 sm:col-span-3">
              {strategy.pillars.map((p, idx) => (
                <div key={p.name} className="flex items-start gap-2.5">
                  <span
                    className="mt-1.5 h-3 w-3 shrink-0 rounded-full"
                    style={{ backgroundColor: PILLAR_COLORS[idx % PILLAR_COLORS.length] }}
                  />
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center justify-between text-small font-medium">
                      <span className="truncate">{p.name}</span>
                      <span className="tabular-nums text-primary-600">{p.share_pct}%</span>
                    </div>
                    <p className="text-caption text-text-muted">{p.description}</p>
                  </div>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Platform Mix &amp; Budget</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="h-40">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={strategy.platform_mix}>
                  <XAxis dataKey="platform" tick={{ fontSize: 12 }} />
                  <YAxis tick={{ fontSize: 12 }} />
                  <RechartsTooltip />
                  <Bar dataKey="budget_pct" fill="#4F46E5" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-small">
                <thead className="border-b border-border text-caption text-text-muted">
                  <tr>
                    <th className="py-2">Platform</th>
                    <th className="py-2">Role</th>
                    <th className="py-2 text-right">Posts</th>
                    <th className="py-2 text-right">Budget</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {strategy.platform_mix.map((m) => (
                    <tr key={m.platform}>
                      <td className="py-2 font-medium capitalize">{m.platform}</td>
                      <td className="py-2 text-text-muted">{m.role}</td>
                      <td className="py-2 text-right tabular-nums">{m.posts_count}</td>
                      <td className="py-2 text-right tabular-nums">
                        {m.budget_pct}% ({formatINR((budgetInr * m.budget_pct) / 100)})
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Funnel Phases */}
      <Card>
        <CardHeader>
          <CardTitle>15-Day Funnel Timeline</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-4 md:grid-cols-3">
          {strategy.funnel_phases.map((phase) => (
            <div key={phase.stage} className="rounded-card border border-border bg-surface-muted/40 p-4 space-y-2">
              <div className="flex items-center justify-between">
                <Badge variant="primary" className="capitalize">
                  {phase.stage}
                </Badge>
                <span className="text-caption font-semibold text-text-muted">
                  Days {phase.days}
                </span>
              </div>
              <p className="text-small font-medium text-text">{phase.goal}</p>
              <ul className="space-y-1 text-caption text-text-muted">
                {phase.tactics.map((t) => (
                  <li key={t}>• {t}</li>
                ))}
              </ul>
            </div>
          ))}
        </CardContent>
      </Card>

      {/* Persona Messages & Hashtags */}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Persona Messaging</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            {strategy.personas_messages.map((pm) => (
              <div key={pm.persona} className="rounded-control border border-border p-3">
                <p className="text-caption font-semibold text-primary-700">{pm.persona}</p>
                <p className="mt-1 text-small text-text">{pm.key_message}</p>
              </div>
            ))}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Hashtag Strategy</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            <div>
              <p className="text-caption font-medium text-text-muted">Branded</p>
              <div className="mt-1 flex flex-wrap gap-1.5">
                {strategy.hashtag_strategy.branded.map((h) => (
                  <Badge key={h} variant="primary">{h}</Badge>
                ))}
              </div>
            </div>
            <div>
              <p className="text-caption font-medium text-text-muted">Niche</p>
              <div className="mt-1 flex flex-wrap gap-1.5">
                {strategy.hashtag_strategy.niche.map((h) => (
                  <Badge key={h} variant="teal">{h}</Badge>
                ))}
              </div>
            </div>
            <div>
              <p className="text-caption font-medium text-text-muted">Broad</p>
              <div className="mt-1 flex flex-wrap gap-1.5">
                {strategy.hashtag_strategy.broad.map((h) => (
                  <Badge key={h}>{h}</Badge>
                ))}
              </div>
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Risks & Assumptions */}
      <Card>
        <CardHeader>
          <CardTitle>Risks &amp; Assumptions</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-4 md:grid-cols-2 text-small">
          <div>
            <p className="font-semibold text-text">Risks</p>
            <ul className="mt-2 space-y-1 text-text-muted">
              {strategy.risks.map((r) => (
                <li key={r}>• {r}</li>
              ))}
            </ul>
          </div>
          <div>
            <p className="font-semibold text-text">Assumptions</p>
            <ul className="mt-2 space-y-1 text-text-muted">
              {strategy.assumptions.map((a) => (
                <li key={a}>• {a}</li>
              ))}
            </ul>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
