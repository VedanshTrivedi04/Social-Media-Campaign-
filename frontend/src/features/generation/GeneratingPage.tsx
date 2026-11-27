import { useEffect, useState } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { CheckCircle2, Loader2, Sparkles } from 'lucide-react';
import { useQueryClient } from '@tanstack/react-query';
import { queryKeys } from '@/api/queries/queryKeys';
import { useGenerateCampaignMutation } from '@/api/queries/useCampaigns';
import { ConfirmDialog } from '@/components/common/ConfirmDialog';
import { ErrorState } from '@/components/common/ErrorState';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent } from '@/components/ui/card';
import { Progress } from '@/components/ui/progress';
import { useJobStream } from '@/hooks/useJobStream';
import { trackEvent } from '@/lib/analytics';
import { cn } from '@/lib/cn';

const PIPELINE_STEPS = [
  { key: 'context', label: 'Understanding brand' },
  { key: 'strategy', label: 'Strategy' },
  { key: 'calendar', label: '15-day calendar' },
  { key: 'posts', label: 'Writing posts' },
  { key: 'adapt', label: 'Adapting for platforms' },
  { key: 'score', label: 'Quality check' },
];

const TIPS = [
  'Tip: You can drag any post to another day on the 15-day calendar.',
  'Tip: Use AI Edit inside any post to translate copy to Hindi or Hinglish.',
  'Tip: Export your full campaign to CSV, Excel, PDF, or .ics calendar.',
];

export default function GeneratingPage() {
  const { id: campaignId } = useParams<{ id: string }>();
  const [params, setParams] = useSearchParams();
  const jobId = params.get('job');
  const navigate = useNavigate();
  const qc = useQueryClient();
  const regenerate = useGenerateCampaignMutation();

  const [tipIdx, setTipIdx] = useState(0);
  const [cancelOpen, setCancelOpen] = useState(false);

  const stream = useJobStream(jobId);

  useEffect(() => {
    const t = setInterval(() => setTipIdx((i) => (i + 1) % TIPS.length), 4500);
    return () => clearInterval(t);
  }, []);

  useEffect(() => {
    if (stream.status === 'succeeded' && campaignId) {
      trackEvent('generation_completed');
      qc.invalidateQueries({ queryKey: queryKeys.campaign(campaignId) });
      qc.invalidateQueries({ queryKey: queryKeys.calendar(campaignId) });
      qc.invalidateQueries({ queryKey: queryKeys.strategy(campaignId) });
      qc.invalidateQueries({ queryKey: queryKeys.me });
      const timer = setTimeout(() => {
        navigate(`/app/campaigns/${campaignId}`, { replace: true });
      }, 900);
      return () => clearTimeout(timer);
    }
    if (stream.status === 'failed') {
      trackEvent('generation_failed');
    }
  }, [stream.status, campaignId, qc, navigate]);

  const activeStepIdx = Math.max(
    0,
    PIPELINE_STEPS.findIndex((s) => stream.step?.toLowerCase().includes(s.key)),
  );

  return (
    <div className="min-h-[calc(100vh-8rem)] rounded-modal bg-gradient-soft p-4 sm:p-8 flex flex-col items-center justify-center">
      <Card className="w-full max-w-2xl shadow-raised">
        <CardContent className="p-6 sm:p-8 space-y-6">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-3">
              <div className="flex h-11 w-11 items-center justify-center rounded-card bg-gradient-brand text-white">
                {stream.status === 'succeeded' ? (
                  <CheckCircle2 className="h-6 w-6" aria-hidden="true" />
                ) : (
                  <Sparkles className="h-5 w-5 animate-pulse" aria-hidden="true" />
                )}
              </div>
              <div>
                <h1 className="font-display text-h2 font-bold text-text">
                  {stream.status === 'succeeded'
                    ? 'Campaign ready!'
                    : 'Generating your 15-day campaign'}
                </h1>
                <p className="text-small text-text-muted">
                  Safe to refresh — progress resumes automatically.
                </p>
              </div>
            </div>
            <span className="font-display text-h2 font-bold text-primary-600 tabular-nums">
              {stream.pct}%
            </span>
          </div>

          <Progress value={stream.pct} aria-label="Generation progress" />

          <div aria-live="polite" className="space-y-2.5">
            {PIPELINE_STEPS.map((s, idx) => {
              const isDone = stream.status === 'succeeded' || idx < activeStepIdx;
              const isCurrent = stream.status !== 'succeeded' && idx === activeStepIdx;
              return (
                <div
                  key={s.key}
                  className={cn(
                    'flex items-center justify-between rounded-control px-3 py-2 text-small',
                    isCurrent && 'bg-primary-50 text-primary-700 font-medium',
                    isDone && 'text-text',
                    !isDone && !isCurrent && 'text-text-subtle',
                  )}
                >
                  <div className="flex items-center gap-2.5">
                    {isDone ? (
                      <CheckCircle2 className="h-4 w-4 text-success" aria-hidden="true" />
                    ) : isCurrent ? (
                      <Loader2 className="h-4 w-4 animate-spin text-primary-600" aria-hidden="true" />
                    ) : (
                      <span className="h-2 w-2 rounded-full bg-border-strong ml-1 mr-1" />
                    )}
                    <span>{s.label}</span>
                  </div>
                  {isDone && <Badge variant="success">Done</Badge>}
                </div>
              );
            })}
          </div>

          {stream.status === 'failed' && (
            <ErrorState
              title="Generation interrupted"
              message={stream.error || 'Something went wrong while generating.'}
              onRetry={async () => {
                if (!campaignId) return;
                const job = await regenerate.mutateAsync(campaignId);
                setParams({ job: job.job_id }, { replace: true });
              }}
              secondaryAction={
                campaignId && (
                  <Button asChild variant="outline" size="sm">
                    <Link to={`/app/campaigns/${campaignId}`}>View partial results</Link>
                  </Button>
                )
              }
            />
          )}

          <div className="flex items-center justify-between border-t border-border pt-4 text-caption text-text-muted">
            <p>{TIPS[tipIdx]}</p>
            {stream.status !== 'succeeded' && stream.status !== 'failed' && (
              <Button variant="ghost" size="sm" onClick={() => setCancelOpen(true)}>
                Cancel
              </Button>
            )}
          </div>
        </CardContent>
      </Card>

      {stream.partials.length > 0 && (
        <div className="mt-6 w-full max-w-2xl space-y-2">
          <p className="text-caption font-semibold uppercase tracking-wide text-text-muted">
            Streaming results ({stream.partials.length})
          </p>
          <div className="grid gap-2 sm:grid-cols-2">
            {stream.partials.slice(-4).map((p, i) => (
              <div
                key={`${p.id ?? i}`}
                className="rounded-card border border-border bg-surface p-3 text-small shadow-card"
              >
                <Badge variant="teal" className="mb-1">
                  {p.type}
                </Badge>
                <p className="text-text-muted truncate">
                  {p.type === 'post' && p.id
                    ? `Generated post ${p.id.slice(0, 8)}…`
                    : `${p.type === 'calendar' ? 'Calendar' : 'Strategy'} ready`}
                </p>
              </div>
            ))}
          </div>
        </div>
      )}

      <ConfirmDialog
        open={cancelOpen}
        onOpenChange={setCancelOpen}
        title="Cancel generation?"
        description="Any completed steps will be kept, and unused credits will not be charged."
        confirmLabel="Cancel job"
        destructive
        onConfirm={async () => {
          await stream.cancel();
          setCancelOpen(false);
          if (campaignId) navigate(`/app/campaigns/${campaignId}`);
        }}
      />
    </div>
  );
}
