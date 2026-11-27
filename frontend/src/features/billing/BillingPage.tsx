import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Check, CreditCard, Sparkles } from 'lucide-react';
import { Bar, BarChart, ResponsiveContainer, Tooltip as RechartsTooltip, XAxis, YAxis } from 'recharts';
import { toast } from 'sonner';
import { apiClient, unwrap } from '@/api/client';
import { friendlyErrorMessage } from '@/api/errors';
import { queryKeys } from '@/api/queries/queryKeys';
import { ConfirmDialog } from '@/components/common/ConfirmDialog';
import { CreditsMeter } from '@/components/common/CreditsMeter';
import { ErrorState } from '@/components/common/ErrorState';
import { PageHeader } from '@/components/common/PageHeader';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Skeleton } from '@/components/ui/skeleton';
import { trackEvent } from '@/lib/analytics';
import { formatDateIST, formatINR } from '@/lib/format';
import { useAuthStore } from '@/stores/authStore';

declare global {
  interface Window {
    Razorpay?: new (options: Record<string, unknown>) => { open: () => void };
  }
}

function loadRazorpayScript(): Promise<boolean> {
  return new Promise((resolve) => {
    if (window.Razorpay) {
      resolve(true);
      return;
    }
    const script = document.createElement('script');
    script.src = 'https://checkout.razorpay.com/v1/checkout.js';
    script.async = true;
    script.onload = () => resolve(true);
    script.onerror = () => resolve(false);
    document.body.appendChild(script);
  });
}

export default function BillingPage() {
  const qc = useQueryClient();
  const user = useAuthStore((s) => s.user);
  const [cancelOpen, setCancelOpen] = useState(false);

  const plansQuery = useQuery({
    queryKey: queryKeys.plans,
    queryFn: () => unwrap(apiClient.GET('/api/v1/plans')),
  });

  const usageQuery = useQuery({
    queryKey: queryKeys.usage(),
    queryFn: () => unwrap(apiClient.GET('/api/v1/usage')),
  });

  const checkoutMutation = useMutation({
    mutationFn: (planCode: 'pro' | 'agency') =>
      unwrap(apiClient.POST('/api/v1/billing/subscribe', { body: { plan_code: planCode } })),
    onError: (err) => toast.error(friendlyErrorMessage(err)),
  });

  const cancelMutation = useMutation({
    mutationFn: () => unwrap(apiClient.POST('/api/v1/billing/cancel')),
    onSuccess: (res) => {
      qc.invalidateQueries({ queryKey: queryKeys.me });
      toast.success(res.message || 'Subscription cancelled');
    },
    onError: (err) => toast.error(friendlyErrorMessage(err)),
  });

  const handleUpgrade = async (planCode: 'pro' | 'agency', planName: string) => {
    trackEvent('upgrade_clicked', { plan: planCode });
    const loaded = await loadRazorpayScript();
    if (!loaded || !window.Razorpay) {
      toast.error('Could not load Razorpay Checkout');
      return;
    }
    const sub = await checkoutMutation.mutateAsync(planCode);
    const rzp = new window.Razorpay({
      key: sub.razorpay_key_id || import.meta.env.VITE_RAZORPAY_KEY_ID,
      subscription_id: sub.subscription_id,
      name: 'CampaignCraft AI',
      description: `${planName} Monthly Subscription`,
      prefill: {
        name: user?.name,
        email: user?.email,
      },
      handler: () => {
        trackEvent('subscription_started', { plan: planCode });
        toast.success('Payment received! Updating your plan…');
        // Poll /me until plan updates
        let attempts = 0;
        const timer = setInterval(async () => {
          attempts += 1;
          await qc.invalidateQueries({ queryKey: queryKeys.me });
          await qc.invalidateQueries({ queryKey: queryKeys.usage() });
          if (attempts >= 8) clearInterval(timer);
        }, 2000);
      },
      modal: {
        ondismiss: () => toast.info('Checkout dismissed'),
      },
    });
    rzp.open();
  };

  if (plansQuery.isLoading || usageQuery.isLoading) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-10 w-64" />
        <Skeleton className="h-48 w-full" />
      </div>
    );
  }

  if (plansQuery.isError || usageQuery.isError) {
    return <ErrorState onRetry={() => void usageQuery.refetch()} />;
  }

  const usage = usageQuery.data;
  const ledger = usage?.ledger ?? [];
  const chartData = ledger.slice(0, 10).map((entry) => ({
    date: formatDateIST(entry.created_at).slice(0, 10),
    credits: Math.abs(entry.delta),
  }));

  return (
    <div className="space-y-6">
      <PageHeader
        title="Billing & Credits"
        description="Manage your subscription, monthly AI credits, and usage history."
      />

      <div className="grid gap-6 md:grid-cols-3">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center justify-between">
              <span>Current Plan</span>
              <Badge variant="primary" className="capitalize">
                {user?.plan?.name ?? 'Free'}
              </Badge>
            </CardTitle>
            <CardDescription>
              Resets {user?.credits_reset_at ? formatDateIST(user.credits_reset_at) : 'monthly'}
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <CreditsMeter
              balance={usage?.credits_balance ?? user?.credits_balance ?? 0}
              monthlyTotal={usage?.monthly_credits ?? user?.plan?.monthly_credits ?? 50}
            />
            {user?.plan?.code !== 'free' && (
              <Button
                variant="outline"
                size="sm"
                className="w-full text-danger"
                onClick={() => setCancelOpen(true)}
              >
                Cancel subscription
              </Button>
            )}
          </CardContent>
        </Card>

        <Card className="md:col-span-2">
          <CardHeader>
            <CardTitle>Credit Usage</CardTitle>
          </CardHeader>
          <CardContent className="h-48">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData}>
                <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <RechartsTooltip />
                <Bar dataKey="credits" fill="#4F46E5" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
      </div>

      <section className="space-y-3">
        <h2 className="font-display text-h2 font-semibold">Plans</h2>
        <div className="grid gap-4 md:grid-cols-3">
          {(plansQuery.data ?? []).map((plan) => {
            const isCurrent = user?.plan?.code === plan.code;
            const isPro = plan.code === 'pro';
            return (
              <Card
                key={plan.code}
                className={isPro ? 'border-primary-500 shadow-raised' : undefined}
              >
                <CardHeader>
                  <div className="flex items-center justify-between">
                    <CardTitle>{plan.name}</CardTitle>
                    {isPro && <Badge variant="teal">Recommended</Badge>}
                  </div>
                  <p className="font-display text-h1 font-bold tabular-nums">
                    {formatINR(plan.price_inr)}
                    <span className="text-small font-normal text-text-muted">/mo</span>
                  </p>
                </CardHeader>
                <CardContent className="space-y-4">
                  <ul className="space-y-2 text-small text-text-muted">
                    <li className="flex items-center gap-2">
                      <Check className="h-4 w-4 text-success" />
                      {plan.monthly_credits} AI credits / month
                    </li>
                    <li className="flex items-center gap-2">
                      <Check className="h-4 w-4 text-success" />
                      Up to {plan.max_brands} Brand Kits
                    </li>
                    <li className="flex items-center gap-2">
                      <Check className="h-4 w-4 text-success" />
                      {plan.max_campaigns_per_month} campaigns / month
                    </li>
                  </ul>
                  {isCurrent ? (
                    <Button variant="outline" disabled className="w-full">
                      Current plan
                    </Button>
                  ) : plan.code === 'free' ? null : (
                    <Button
                      variant={isPro ? 'ai' : 'primary'}
                      className="w-full"
                      loading={checkoutMutation.isPending}
                      onClick={() =>
                        void handleUpgrade(plan.code as 'pro' | 'agency', plan.name)
                      }
                    >
                      {isPro ? <Sparkles className="h-4 w-4" /> : <CreditCard className="h-4 w-4" />}
                      Upgrade to {plan.name}
                    </Button>
                  )}
                </CardContent>
              </Card>
            );
          })}
        </div>
      </section>

      <Card>
        <CardHeader>
          <CardTitle>Credit Ledger</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-small">
              <thead className="border-b border-border text-caption text-text-muted">
                <tr>
                  <th className="py-2">Date</th>
                  <th className="py-2">Reason</th>
                  <th className="py-2 text-right">Delta</th>
                  <th className="py-2 text-right">Balance</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {ledger.map((row) => (
                  <tr key={row.id}>
                    <td className="py-2 text-text-muted">{formatDateIST(row.created_at)}</td>
                    <td className="py-2 font-medium">{row.reason}</td>
                    <td
                      className={`py-2 text-right font-semibold tabular-nums ${
                        row.delta >= 0 ? 'text-success' : 'text-text'
                      }`}
                    >
                      {row.delta >= 0 ? `+${row.delta}` : row.delta}
                    </td>
                    <td className="py-2 text-right tabular-nums text-text-muted">
                      {row.balance_after}
                    </td>
                  </tr>
                ))}
                {ledger.length === 0 && (
                  <tr>
                    <td colSpan={4} className="py-6 text-center text-text-muted">
                      No credit transactions yet.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </CardContent>
      </Card>

      <ConfirmDialog
        open={cancelOpen}
        onOpenChange={setCancelOpen}
        title="Cancel subscription?"
        description="You will keep your remaining credits until the end of the current billing period."
        confirmLabel="Cancel subscription"
        destructive
        loading={cancelMutation.isPending}
        onConfirm={async () => {
          await cancelMutation.mutateAsync();
          setCancelOpen(false);
        }}
      />
    </div>
  );
}
