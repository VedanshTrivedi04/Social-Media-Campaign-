import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  CalendarHeart,
  Download,
  Eye,
  Flame,
  Megaphone,
  Rocket,
  ShoppingBag,
  Sparkles,
  UserPlus,
} from 'lucide-react';
import { toast } from 'sonner';
import { useBrandsQuery, usePersonasQuery, useProductsQuery } from '@/api/queries/useBrands';
import { useCreateCampaignMutation, useGenerateCampaignMutation } from '@/api/queries/useCampaigns';
import type { components } from '@/api/schema';
import { DateRangePicker } from '@/components/common/DateRangePicker';
import { EmptyState } from '@/components/common/EmptyState';
import { PageHeader } from '@/components/common/PageHeader';
import { PlatformIcon } from '@/components/common/PlatformIcon';
import { Stepper } from '@/components/common/Stepper';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import { Textarea } from '@/components/ui/textarea';
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip';
import { cn } from '@/lib/cn';
import { formatINR } from '@/lib/format';
import { ALL_PLATFORMS, PLATFORM_META, type PlatformId } from '@/lib/platform';
import { useAuthStore } from '@/stores/authStore';
import { useUiStore } from '@/stores/uiStore';
import { useWizardStore } from '@/stores/wizardStore';

type Objective = components['schemas']['Objective'];
type Language = components['schemas']['Language'];

const CAMPAIGN_CREDIT_COST = 10;

const OBJECTIVES: {
  id: Objective;
  title: string;
  desc: string;
  stage: string;
  icon: typeof Eye;
}[] = [
  { id: 'awareness', title: 'Brand awareness', desc: 'Reach new audiences and build recall', stage: 'Awareness', icon: Eye },
  { id: 'leads', title: 'Lead generation', desc: 'Capture qualified signups & DMs', stage: 'Consideration', icon: UserPlus },
  { id: 'sales', title: 'Direct sales', desc: 'Drive conversions with strong offers', stage: 'Conversion', icon: ShoppingBag },
  { id: 'launch', title: 'Product launch', desc: 'Build hype & launch day momentum', stage: 'Awareness → Conversion', icon: Rocket },
  { id: 'engagement', title: 'Community engagement', desc: 'Spark saves, shares & comments', stage: 'Retention', icon: Flame },
  { id: 'app_installs', title: 'App installs', desc: 'Drive mobile downloads & trials', stage: 'Conversion', icon: Download },
  { id: 'event', title: 'Event promotion', desc: 'Fill webinars, popups & workshops', stage: 'Consideration', icon: Megaphone },
  { id: 'festive', title: 'Festive sale', desc: 'Diwali, Holi & seasonal gifting push', stage: 'Conversion', icon: CalendarHeart },
];

const BUDGET_PRESETS = [5000, 10000, 25000, 50000];

const STEPS = [
  { id: 'brand', label: 'Brand & Product', description: 'Who we are marketing' },
  { id: 'objective', label: 'Objective', description: 'Pick campaign goal' },
  { id: 'settings', label: 'Settings & Launch', description: '15 days, budget & channels' },
];

export default function CampaignWizardPage() {
  const [step, setStep] = useState(0);
  const navigate = useNavigate();
  const user = useAuthStore((s) => s.user);
  const openUpgrade = useUiStore((s) => s.openUpgradeModal);

  const draft = useWizardStore((s) => s.campaignDraft);
  const setDraft = useWizardStore((s) => s.setCampaignDraft);
  const resetDraft = useWizardStore((s) => s.resetCampaignDraft);

  const brandsQuery = useBrandsQuery();
  const personasQuery = usePersonasQuery(draft.brand_id || undefined);
  const productsQuery = useProductsQuery(draft.brand_id || undefined);

  const createCampaign = useCreateCampaignMutation();
  const generateCampaign = useGenerateCampaignMutation();

  const creditsLeft = user?.credits_balance ?? 0;
  const enoughCredits = creditsLeft >= CAMPAIGN_CREDIT_COST;

  const togglePlatform = (p: PlatformId) => {
    const exists = draft.platforms.includes(p);
    if (exists && draft.platforms.length === 1) {
      toast.error('Select at least one platform');
      return;
    }
    setDraft({
      platforms: exists
        ? draft.platforms.filter((item) => item !== p)
        : [...draft.platforms, p],
    });
  };

  const toggleLanguage = (lang: Language) => {
    const exists = draft.languages.includes(lang);
    if (exists && draft.languages.length === 1) return;
    setDraft({
      languages: exists
        ? draft.languages.filter((item) => item !== lang)
        : [...draft.languages, lang],
    });
  };

  const togglePersona = (pid: string) => {
    const exists = draft.persona_ids.includes(pid);
    setDraft({
      persona_ids: exists
        ? draft.persona_ids.filter((id) => id !== pid)
        : [...draft.persona_ids, pid],
    });
  };

  const handleLaunch = async () => {
    if (!draft.brand_id) {
      toast.error('Please select a brand');
      setStep(0);
      return;
    }
    if (!draft.name.trim()) {
      toast.error('Please enter a campaign name');
      return;
    }
    if (!enoughCredits) {
      openUpgrade(`Generating a 15-day campaign requires ${CAMPAIGN_CREDIT_COST} credits.`);
      return;
    }

    try {
      const campaign = await createCampaign.mutateAsync({
        brand_id: draft.brand_id,
        product_id: draft.product_id || null,
        persona_ids: draft.persona_ids,
        name: draft.name.trim(),
        objective: draft.objective,
        start_date: draft.start_date,
        duration_days: 15,
        budget_inr: draft.budget_inr,
        platforms: draft.platforms,
        languages: draft.languages,
        key_offer: draft.key_offer.trim() || null,
        extra_instructions: draft.extra_instructions.trim() || null,
      });

      const job = await generateCampaign.mutateAsync(campaign.id);
      resetDraft();
      navigate(`/app/campaigns/${campaign.id}/generating?job=${job.job_id}`);
    } catch {
      // Handled by mutation onError (toast or UpgradeModal)
    }
  };

  if (!brandsQuery.isLoading && (brandsQuery.data?.length ?? 0) === 0) {
    return (
      <EmptyState
        title="Create a Brand Kit first"
        description="You need at least one Brand Kit before launching an AI campaign."
        action={
          <Button asChild>
            <Link to="/app/brands/new">Create Brand Kit</Link>
          </Button>
        }
      />
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="New 15-Day Campaign"
        description="Configure your brand, goal, and channels — AI builds the strategy and 15 posts."
      />

      <Stepper steps={STEPS} currentStep={step} onStepClick={setStep} />

      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardContent className="p-6 space-y-6">
            {step === 0 && (
              <div className="space-y-5">
                <div className="space-y-1.5">
                  <Label>Select Brand Kit *</Label>
                  <Select
                    value={draft.brand_id}
                    onValueChange={(v) =>
                      setDraft({ brand_id: v, product_id: '', persona_ids: [] })
                    }
                  >
                    <SelectTrigger aria-label="Select brand">
                      <SelectValue placeholder="Choose a brand…" />
                    </SelectTrigger>
                    <SelectContent>
                      {(brandsQuery.data ?? []).map((b) => (
                        <SelectItem key={b.id} value={b.id}>
                          {b.name}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>

                {draft.brand_id && (
                  <>
                    <div className="space-y-1.5">
                      <Label>Featured Product (optional)</Label>
                      <Select
                        value={draft.product_id || 'none'}
                        onValueChange={(v) => setDraft({ product_id: v === 'none' ? '' : v })}
                      >
                        <SelectTrigger aria-label="Select product">
                          <SelectValue placeholder="Entire brand" />
                        </SelectTrigger>
                        <SelectContent>
                          <SelectItem value="none">Entire brand (no single product)</SelectItem>
                          {(productsQuery.data ?? []).map((p) => (
                            <SelectItem key={p.id} value={p.id}>
                              {p.name}
                            </SelectItem>
                          ))}
                        </SelectContent>
                      </Select>
                    </div>

                    <div className="space-y-2">
                      <Label>Target Personas</Label>
                      <div className="flex flex-wrap gap-2">
                        {(personasQuery.data ?? []).map((p) => {
                          const selected = draft.persona_ids.includes(p.id);
                          return (
                            <button
                              key={p.id}
                              type="button"
                              onClick={() => togglePersona(p.id)}
                              className={cn(
                                'rounded-full border px-3 py-1.5 text-small font-medium transition-colors',
                                selected
                                  ? 'border-primary-600 bg-primary-50 text-primary-700'
                                  : 'border-border bg-surface text-text-muted hover:border-border-strong',
                              )}
                            >
                              {p.name}
                            </button>
                          );
                        })}
                        {(personasQuery.data?.length ?? 0) === 0 && (
                          <p className="text-caption text-text-subtle">
                            No personas saved for this brand yet.
                          </p>
                        )}
                      </div>
                    </div>
                  </>
                )}
              </div>
            )}

            {step === 1 && (
              <div className="grid gap-3 sm:grid-cols-2">
                {OBJECTIVES.map((obj) => {
                  const selected = draft.objective === obj.id;
                  const Icon = obj.icon;
                  return (
                    <button
                      key={obj.id}
                      type="button"
                      onClick={() => setDraft({ objective: obj.id })}
                      className={cn(
                        'flex flex-col items-start gap-2 rounded-card border p-4 text-left transition-all',
                        selected
                          ? 'border-primary-600 bg-primary-50/70 shadow-sm'
                          : 'border-border bg-surface hover:border-border-strong',
                      )}
                    >
                      <div className="flex w-full items-center justify-between">
                        <span
                          className={cn(
                            'flex h-9 w-9 items-center justify-center rounded-control',
                            selected
                              ? 'bg-primary-600 text-white'
                              : 'bg-surface-muted text-text-muted',
                          )}
                        >
                          <Icon className="h-4 w-4" aria-hidden="true" />
                        </span>
                        <Badge variant="outline">{obj.stage}</Badge>
                      </div>
                      <div>
                        <p className="font-semibold text-text">{obj.title}</p>
                        <p className="text-caption text-text-muted">{obj.desc}</p>
                      </div>
                    </button>
                  );
                })}
              </div>
            )}

            {step === 2 && (
              <div className="space-y-5">
                <div className="space-y-1.5">
                  <Label htmlFor="camp-name">Campaign name *</Label>
                  <Input
                    id="camp-name"
                    value={draft.name}
                    onChange={(e) => setDraft({ name: e.target.value })}
                    placeholder="e.g. Diwali Glow Launch 2026"
                  />
                </div>

                <div className="space-y-1.5">
                  <Label>15-Day Schedule (IST)</Label>
                  <DateRangePicker
                    startDate={draft.start_date}
                    onChange={(start_date) => setDraft({ start_date })}
                    durationDays={15}
                  />
                </div>

                <div className="space-y-2">
                  <Label htmlFor="camp-budget">Total Budget (₹)</Label>
                  <Input
                    id="camp-budget"
                    type="number"
                    min={0}
                    value={draft.budget_inr}
                    onChange={(e) => setDraft({ budget_inr: Number(e.target.value) || 0 })}
                  />
                  <div className="flex flex-wrap gap-2">
                    {BUDGET_PRESETS.map((amt) => (
                      <button
                        key={amt}
                        type="button"
                        onClick={() => setDraft({ budget_inr: amt })}
                        className={cn(
                          'rounded-full border px-3 py-1 text-caption font-medium tabular-nums',
                          draft.budget_inr === amt
                            ? 'border-primary-600 bg-primary-50 text-primary-700'
                            : 'border-border bg-surface text-text-muted hover:bg-surface-muted',
                        )}
                      >
                        {formatINR(amt)}
                      </button>
                    ))}
                  </div>
                </div>

                <div className="space-y-2">
                  <Label>Platforms</Label>
                  <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                    {ALL_PLATFORMS.map((p) => {
                      const active = draft.platforms.includes(p);
                      return (
                        <button
                          key={p}
                          type="button"
                          onClick={() => togglePlatform(p)}
                          aria-pressed={active}
                          className={cn(
                            'flex items-center gap-2 rounded-control border p-2.5 text-left text-small font-medium transition-colors',
                            active
                              ? 'border-primary-600 bg-primary-50/70 text-text'
                              : 'border-border bg-surface text-text-muted hover:border-border-strong',
                          )}
                        >
                          <PlatformIcon platform={p} />
                          <span className="truncate">{PLATFORM_META[p].label}</span>
                        </button>
                      );
                    })}
                  </div>
                </div>

                <div className="space-y-2">
                  <Label>Content Languages</Label>
                  <div className="flex flex-wrap gap-2">
                    {(['english', 'hindi', 'hinglish'] as Language[]).map((lang) => {
                      const active = draft.languages.includes(lang);
                      return (
                        <button
                          key={lang}
                          type="button"
                          onClick={() => toggleLanguage(lang)}
                          aria-pressed={active}
                          className={cn(
                            'rounded-full border px-3.5 py-1.5 text-small font-medium capitalize',
                            active
                              ? 'border-primary-600 bg-primary-50 text-primary-700'
                              : 'border-border bg-surface text-text-muted',
                          )}
                        >
                          {lang === 'hindi' ? 'Hindi (हिन्दी)' : lang}
                        </button>
                      );
                    })}
                  </div>
                </div>

                <div className="space-y-1.5">
                  <Label htmlFor="camp-offer">Key Offer (optional)</Label>
                  <Input
                    id="camp-offer"
                    value={draft.key_offer}
                    onChange={(e) => setDraft({ key_offer: e.target.value })}
                    placeholder="e.g. Flat 20% off with code GLOW20"
                  />
                </div>

                <div className="space-y-1.5">
                  <Label htmlFor="camp-notes">Extra Instructions for AI (optional)</Label>
                  <Textarea
                    id="camp-notes"
                    value={draft.extra_instructions}
                    onChange={(e) => setDraft({ extra_instructions: e.target.value })}
                    placeholder="Focus on festive gifting and dermatologist trust."
                  />
                </div>
              </div>
            )}

            <div className="flex items-center justify-between border-t border-border pt-4">
              <Button
                type="button"
                variant="outline"
                disabled={step === 0}
                onClick={() => setStep((s) => Math.max(0, s - 1))}
              >
                Previous
              </Button>
              {step < STEPS.length - 1 ? (
                <Button
                  type="button"
                  onClick={() => {
                    if (step === 0 && !draft.brand_id) {
                      toast.error('Select a brand first');
                      return;
                    }
                    setStep((s) => s + 1);
                  }}
                >
                  Next step
                </Button>
              ) : (
                <Tooltip>
                  <TooltipTrigger asChild>
                    <span>
                      <Button
                        type="button"
                        variant="ai"
                        disabled={!enoughCredits}
                        loading={createCampaign.isPending || generateCampaign.isPending}
                        onClick={() => void handleLaunch()}
                      >
                        Generate campaign · {CAMPAIGN_CREDIT_COST} credits
                      </Button>
                    </span>
                  </TooltipTrigger>
                  {!enoughCredits && (
                    <TooltipContent>
                      Not enough credits ({creditsLeft} left, needs {CAMPAIGN_CREDIT_COST})
                    </TooltipContent>
                  )}
                </Tooltip>
              )}
            </div>
          </CardContent>
        </Card>

        <Card className="h-fit lg:sticky lg:top-24">
          <CardHeader>
            <CardTitle className="text-small text-text-muted">Campaign Summary</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4 text-small">
            <div className="space-y-1">
              <p className="text-caption text-text-subtle">Objective</p>
              <p className="font-semibold capitalize text-text">{draft.objective}</p>
            </div>
            <div className="space-y-1">
              <p className="text-caption text-text-subtle">Duration &amp; Budget</p>
              <p className="font-semibold text-text tabular-nums">
                15 days · {formatINR(draft.budget_inr)}
              </p>
            </div>
            <div className="space-y-1">
              <p className="text-caption text-text-subtle">Channels ({draft.platforms.length})</p>
              <div className="flex flex-wrap gap-1">
                {draft.platforms.map((p) => (
                  <PlatformIcon key={p} platform={p as PlatformId} />
                ))}
              </div>
            </div>
            <div className="rounded-card border border-primary-200 bg-primary-50/60 p-3.5">
              <div className="flex items-center justify-between">
                <span className="flex items-center gap-1.5 font-medium text-primary-700">
                  <Sparkles className="h-4 w-4" aria-hidden="true" />
                  Credit cost
                </span>
                <span className="font-bold text-primary-700 tabular-nums">
                  {CAMPAIGN_CREDIT_COST} credits
                </span>
              </div>
              <p className="mt-1 text-caption text-text-muted tabular-nums">
                Your balance: {creditsLeft} credits
              </p>
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
