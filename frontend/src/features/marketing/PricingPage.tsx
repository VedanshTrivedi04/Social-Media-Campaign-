import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { Check, Sparkles } from 'lucide-react';
import { apiClient, unwrap } from '@/api/client';
import { queryKeys } from '@/api/queries/queryKeys';
import { ErrorState } from '@/components/common/ErrorState';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Skeleton } from '@/components/ui/skeleton';
import { formatINR } from '@/lib/format';

export default function PricingPage() {
  const plansQuery = useQuery({
    queryKey: queryKeys.plans,
    queryFn: () => unwrap(apiClient.GET('/api/v1/plans')),
  });

  return (
    <div className="min-h-screen bg-background text-text">
      <header className="border-b border-border bg-surface">
        <div className="mx-auto flex h-16 max-w-[1280px] items-center justify-between px-6">
          <Link to="/" className="flex items-center gap-2 font-display text-h3 font-bold">
            <Sparkles className="h-5 w-5 text-primary-600" />
            CampaignCraft AI
          </Link>
          <div className="flex items-center gap-3">
            <Button asChild variant="ghost" size="sm">
              <Link to="/login">Sign in</Link>
            </Button>
            <Button asChild size="sm" variant="accent">
              <Link to="/signup">Start free</Link>
            </Button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-[1280px] px-6 py-16 space-y-12">
        <div className="text-center space-y-3">
          <h1 className="font-display text-display font-bold">Simple, transparent ₹ pricing</h1>
          <p className="text-body text-text-muted">
            Every plan includes all 8 platform previews, Hindi/Hinglish AI edits, and exports.
          </p>
        </div>

        {plansQuery.isLoading ? (
          <div className="grid gap-6 md:grid-cols-3">
            {[1, 2, 3].map((i) => (
              <Skeleton key={i} className="h-80 w-full" />
            ))}
          </div>
        ) : plansQuery.isError ? (
          <ErrorState onRetry={() => void plansQuery.refetch()} />
        ) : (
          <div className="grid gap-6 md:grid-cols-3">
            {(plansQuery.data ?? []).map((plan) => {
              const isPro = plan.code === 'pro';
              return (
                <Card
                  key={plan.code}
                  className={isPro ? 'border-primary-600 shadow-raised' : undefined}
                >
                  <CardHeader>
                    <div className="flex items-center justify-between">
                      <CardTitle>{plan.name}</CardTitle>
                      {isPro && <Badge variant="teal">Most popular</Badge>}
                    </div>
                    <p className="font-display text-display font-bold tabular-nums">
                      {formatINR(plan.price_inr)}
                      <span className="text-small font-normal text-text-muted">/mo</span>
                    </p>
                  </CardHeader>
                  <CardContent className="space-y-6">
                    <ul className="space-y-2.5 text-small text-text-muted">
                      <li className="flex items-center gap-2">
                        <Check className="h-4 w-4 text-success" />
                        {plan.monthly_credits} monthly AI credits
                      </li>
                      <li className="flex items-center gap-2">
                        <Check className="h-4 w-4 text-success" />
                        Up to {plan.max_brands} Brand Kits
                      </li>
                      <li className="flex items-center gap-2">
                        <Check className="h-4 w-4 text-success" />
                        {plan.max_campaigns_per_month} campaigns per month
                      </li>
                    </ul>
                    <Button asChild variant={isPro ? 'ai' : 'outline'} className="w-full">
                      <Link to="/signup">Get started</Link>
                    </Button>
                  </CardContent>
                </Card>
              );
            })}
          </div>
        )}
      </main>
    </div>
  );
}
