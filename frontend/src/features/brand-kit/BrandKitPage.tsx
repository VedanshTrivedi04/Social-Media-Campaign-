import { useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { Check, Loader2, Plus, Sparkles, Trash2, Users } from 'lucide-react';
import { toast } from 'sonner';
import {
  uploadAssetFile,
  useAutofillBrandMutation,
  useBrandQuery,
  useCompetitorsQuery,
  useCreateBrandMutation,
  useCreateCompetitorMutation,
  useCreatePersonaMutation,
  useCreateProductMutation,
  useDeleteCompetitorMutation,
  useDeletePersonaMutation,
  useDeleteProductMutation,
  usePersonasQuery,
  useProductsQuery,
  useUpdateBrandMutation,
  useVoiceSamplesMutation,
} from '@/api/queries/useBrands';
import { ColorPicker } from '@/components/common/ColorPicker';
import { Combobox } from '@/components/common/Combobox';
import { FileDropzone } from '@/components/common/FileDropzone';
import { PageHeader } from '@/components/common/PageHeader';
import { Stepper } from '@/components/common/Stepper';
import { TagInput } from '@/components/common/TagInput';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import { Skeleton } from '@/components/ui/skeleton';
import { Slider } from '@/components/ui/slider';
import { Textarea } from '@/components/ui/textarea';
import { useJobStream } from '@/hooks/useJobStream';
import { useUnsavedChangesPrompt } from '@/hooks/useUnsavedChangesPrompt';
import { formatINR } from '@/lib/format';
import { useWizardStore } from '@/stores/wizardStore';
import type { components } from '@/api/schema';

const STEPS = [
  { id: 'basics', label: 'Basics', description: 'Identity & autofill' },
  { id: 'audience', label: 'Audience', description: 'Target personas' },
  { id: 'products', label: 'Products', description: 'Offers & rivals' },
  { id: 'voice', label: 'Voice & look', description: 'Tone & colours' },
  { id: 'samples', label: 'Voice samples', description: 'Past posts' },
];

const INDUSTRIES = [
  'D2C Skincare & Beauty',
  'Food & Beverage',
  'Fashion & Apparel',
  'SaaS & B2B Tech',
  'EdTech',
  'Health & Wellness',
  'Home & Lifestyle',
  'Fintech',
];

function tonePreviewSentence(formality: number, playfulness: number, name: string) {
  const brand = name || 'Your Brand';
  if (formality >= 70 && playfulness < 40) {
    return `${brand} delivers clinically tested formulations designed for consistent daily results.`;
  }
  if (playfulness >= 70) {
    return `Glow up with ${brand} ✨ Zero fuss, 100% good vibes — ready to shine?`;
  }
  return `Meet ${brand}: crafted for busy mornings in India, backed by real ingredients.`;
}

export default function BrandKitPage() {
  const { id } = useParams<{ id: string }>();
  const isNew = !id || id === 'new';
  const navigate = useNavigate();

  const [step, setStep] = useState(0);
  const [dirty, setDirty] = useState(false);
  const [autofillJobId, setAutofillJobId] = useState<string | null>(null);
  const [personaModalOpen, setPersonaModalOpen] = useState(false);
  const [productModalOpen, setProductModalOpen] = useState(false);
  const [competitorName, setCompetitorName] = useState('');
  const [voiceText, setVoiceText] = useState('');
  const [ingestedCount, setIngestedCount] = useState(0);

  // Persona dialog state
  const [pName, setPName] = useState('');
  const [pAges, setPAges] = useState<[number, number]>([22, 35]);
  const [pLocations, setPLocations] = useState<string[]>(['Bengaluru', 'Mumbai']);
  const [pIncome, setPIncome] = useState('₹8L–₹20L / yr');
  const [pInterests, setPInterests] = useState<string[]>([]);
  const [pPains, setPPains] = useState<string[]>([]);

  // Product dialog state
  const [prodName, setProdName] = useState('');
  const [prodCategory, setProdCategory] = useState('');
  const [prodPrice, setProdPrice] = useState('999');
  const [prodOffer, setProdOffer] = useState('');
  const [prodFeatures, setProdFeatures] = useState<string[]>([]);
  const [prodBenefits, setProdBenefits] = useState<string[]>([]);
  const [prodImageIds, setProdImageIds] = useState<string[]>([]);
  const [uploading, setUploading] = useState(false);

  const brandDraft = useWizardStore((s) => s.brandDraft);
  const setBrandDraft = useWizardStore((s) => s.setBrandDraft);
  const resetBrandDraft = useWizardStore((s) => s.resetBrandDraft);

  const brandQuery = useBrandQuery(isNew ? undefined : id);
  const personasQuery = usePersonasQuery(isNew ? undefined : id);
  const productsQuery = useProductsQuery(isNew ? undefined : id);
  const competitorsQuery = useCompetitorsQuery(isNew ? undefined : id);

  const createBrand = useCreateBrandMutation();
  const updateBrand = useUpdateBrandMutation(id ?? '');
  const autofillMutation = useAutofillBrandMutation();
  const voiceMutation = useVoiceSamplesMutation(id ?? '');
  const createPersona = useCreatePersonaMutation(id ?? '');
  const deletePersona = useDeletePersonaMutation(id ?? '');
  const createProduct = useCreateProductMutation(id ?? '');
  const deleteProduct = useDeleteProductMutation(id ?? '');
  const createCompetitor = useCreateCompetitorMutation(id ?? '');
  const deleteCompetitor = useDeleteCompetitorMutation(id ?? '');

  useUnsavedChangesPrompt(dirty);

  const jobStream = useJobStream(autofillJobId);

  useEffect(() => {
    if (!isNew && brandQuery.data) {
      const b = brandQuery.data;
      setBrandDraft({
        name: b.name,
        industry: b.industry,
        website: b.website ?? '',
        description: b.description,
        mission: b.mission,
        usp: b.usp,
        tone: b.tone,
        colors: b.colors,
        logo_asset_id: b.logo_asset_id,
        do_words: b.do_words,
        dont_words: b.dont_words,
        language_default: b.language_default,
        aiSuggestedFields: [],
      });
      setDirty(false);
    }
  }, [isNew, brandQuery.data, setBrandDraft]);

  useEffect(() => {
    if (jobStream.status === 'succeeded' && jobStream.result) {
      const raw = jobStream.result as Record<string, unknown>;
      const r = (
        raw.brand && typeof raw.brand === 'object' ? raw.brand : raw
      ) as Record<string, unknown>;
      const suggested: string[] = [];
      const patch: Partial<typeof brandDraft> = {};
      if (typeof r.name === 'string' && r.name) {
        patch.name = r.name;
        suggested.push('name');
      }
      if (typeof r.industry === 'string' && r.industry) {
        patch.industry = r.industry;
        suggested.push('industry');
      }
      if (typeof r.description === 'string' && r.description) {
        patch.description = r.description;
        suggested.push('description');
      }
      if (typeof r.mission === 'string' && r.mission) {
        patch.mission = r.mission;
        suggested.push('mission');
      }
      if (typeof r.usp === 'string' && r.usp) {
        patch.usp = r.usp;
        suggested.push('usp');
      }
      if (Array.isArray(r.colors) && r.colors.length > 0) {
        patch.colors = r.colors.filter((c): c is string => typeof c === 'string');
      }
      if (Array.isArray(r.do_words)) {
        patch.do_words = r.do_words.filter((w): w is string => typeof w === 'string');
      }
      if (Array.isArray(r.dont_words)) {
        patch.dont_words = r.dont_words.filter((w): w is string => typeof w === 'string');
      }
      if (r.tone && typeof r.tone === 'object') {
        const t = r.tone as { formality?: number; playfulness?: number; notes?: string };
        patch.tone = {
          formality: typeof t.formality === 'number' ? t.formality : 50,
          playfulness: typeof t.playfulness === 'number' ? t.playfulness : 50,
          notes: typeof t.notes === 'string' ? t.notes : '',
        };
      }
      if (
        r.language_default === 'english' ||
        r.language_default === 'hindi' ||
        r.language_default === 'hinglish'
      ) {
        patch.language_default = r.language_default;
      }
      setBrandDraft({ ...patch, aiSuggestedFields: suggested });
      setDirty(true);
      setAutofillJobId(null);
      toast.success('AI filled brand details — review and edit below');
    } else if (jobStream.status === 'failed') {
      setAutofillJobId(null);
      toast.error(jobStream.error || 'Could not autofill from that website');
    }
  }, [jobStream.status, jobStream.result, jobStream.error, setBrandDraft]);

  const updateField = (patch: Partial<typeof brandDraft>) => {
    setDirty(true);
    setBrandDraft(patch);
  };

  const handleSaveBrand = async () => {
    if (!brandDraft.name.trim()) {
      toast.error('Brand name is required');
      setStep(0);
      return;
    }
    const payload = {
      name: brandDraft.name.trim(),
      industry: brandDraft.industry,
      website: brandDraft.website.trim() || null,
      description: brandDraft.description,
      mission: brandDraft.mission,
      usp: brandDraft.usp,
      tone: brandDraft.tone,
      colors: brandDraft.colors,
      logo_asset_id: brandDraft.logo_asset_id,
      do_words: brandDraft.do_words,
      dont_words: brandDraft.dont_words,
      language_default: brandDraft.language_default,
    };

    if (isNew) {
      const created = await createBrand.mutateAsync(payload);
      setDirty(false);
      resetBrandDraft();
      navigate(`/app/brands/${created.id}`, { replace: true });
    } else {
      await updateBrand.mutateAsync(payload);
      setDirty(false);
    }
  };

  const handleAutofill = async () => {
    if (!brandDraft.website.startsWith('http')) {
      toast.error('Enter a valid https:// website URL first');
      return;
    }
    const job = await autofillMutation.mutateAsync(brandDraft.website);
    setAutofillJobId(job.job_id);
  };

  const isSuggested = (field: string) => brandDraft.aiSuggestedFields.includes(field);

  if (!isNew && brandQuery.isLoading) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-10 w-64" />
        <Skeleton className="h-96 w-full" />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title={isNew ? 'Create Brand Kit' : brandDraft.name || 'Edit Brand Kit'}
        description="Your Brand Kit powers every AI strategy, post, and creative brief."
        actions={
          <Button
            onClick={() => void handleSaveBrand()}
            loading={createBrand.isPending || updateBrand.isPending}
          >
            <Check className="h-4 w-4" aria-hidden="true" />
            {isNew ? 'Save brand & continue' : 'Save changes'}
          </Button>
        }
      />

      <Stepper steps={STEPS} currentStep={step} onStepClick={setStep} />

      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardContent className="p-6 space-y-6">
            {step === 0 && (
              <div className="space-y-4">
                <div className="rounded-card border border-primary-200 bg-gradient-soft p-4">
                  <Label htmlFor="brand-website">Website URL (AI Auto-fill)</Label>
                  <div className="mt-1.5 flex flex-col gap-2 sm:flex-row">
                    <Input
                      id="brand-website"
                      placeholder="https://kaveribotanicals.in"
                      value={brandDraft.website}
                      onChange={(e) => updateField({ website: e.target.value })}
                    />
                    <Button
                      type="button"
                      variant="ai"
                      onClick={() => void handleAutofill()}
                      loading={autofillMutation.isPending || Boolean(autofillJobId)}
                    >
                      Auto-fill with AI
                    </Button>
                  </div>
                  {autofillJobId && (
                    <p className="mt-2 flex items-center gap-2 text-caption text-primary-700">
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      Reading website and extracting brand details ({jobStream.pct}%)…
                    </p>
                  )}
                </div>

                <div className="grid gap-4 sm:grid-cols-2">
                  <div className="space-y-1.5">
                    <div className="flex items-center gap-2">
                      <Label htmlFor="brand-name">Brand name *</Label>
                      {isSuggested('name') && <Badge variant="teal">AI suggested</Badge>}
                    </div>
                    <Input
                      id="brand-name"
                      value={brandDraft.name}
                      onChange={(e) => updateField({ name: e.target.value })}
                      placeholder="e.g. Kaveri Botanicals"
                    />
                  </div>
                  <div className="space-y-1.5">
                    <div className="flex items-center gap-2">
                      <Label>Industry</Label>
                      {isSuggested('industry') && <Badge variant="teal">AI suggested</Badge>}
                    </div>
                    <Combobox
                      options={INDUSTRIES}
                      value={brandDraft.industry}
                      onChange={(v) => updateField({ industry: v })}
                    />
                  </div>
                </div>

                <div className="space-y-1.5">
                  <div className="flex items-center gap-2">
                    <Label htmlFor="brand-desc">Description</Label>
                    {isSuggested('description') && <Badge variant="teal">AI suggested</Badge>}
                  </div>
                  <Textarea
                    id="brand-desc"
                    value={brandDraft.description}
                    onChange={(e) => updateField({ description: e.target.value })}
                    placeholder="What do you sell and who do you serve?"
                  />
                </div>

                <div className="grid gap-4 sm:grid-cols-2">
                  <div className="space-y-1.5">
                    <div className="flex items-center gap-2">
                      <Label htmlFor="brand-mission">Mission</Label>
                      {isSuggested('mission') && <Badge variant="teal">AI suggested</Badge>}
                    </div>
                    <Textarea
                      id="brand-mission"
                      value={brandDraft.mission}
                      onChange={(e) => updateField({ mission: e.target.value })}
                    />
                  </div>
                  <div className="space-y-1.5">
                    <div className="flex items-center gap-2">
                      <Label htmlFor="brand-usp">Unique Selling Proposition (USP)</Label>
                      {isSuggested('usp') && <Badge variant="teal">AI suggested</Badge>}
                    </div>
                    <Textarea
                      id="brand-usp"
                      value={brandDraft.usp}
                      onChange={(e) => updateField({ usp: e.target.value })}
                    />
                  </div>
                </div>
              </div>
            )}

            {step === 1 && (
              <div className="space-y-4">
                <div className="flex items-center justify-between">
                  <div>
                    <h2 className="font-display text-h3 font-semibold">Target Personas</h2>
                    <p className="text-small text-text-muted">
                      {isNew
                        ? 'Save your brand first to attach personas.'
                        : 'Define who your campaigns speak to.'}
                    </p>
                  </div>
                  <Button
                    type="button"
                    size="sm"
                    disabled={isNew}
                    onClick={() => setPersonaModalOpen(true)}
                  >
                    <Plus className="h-4 w-4" />
                    Add persona
                  </Button>
                </div>

                <div className="grid gap-3 sm:grid-cols-2">
                  {(personasQuery.data ?? []).map((p) => (
                    <div key={p.id} className="rounded-card border border-border p-4 space-y-2">
                      <div className="flex items-start justify-between">
                        <div>
                          <h3 className="font-semibold text-text">{p.name}</h3>
                          <p className="text-caption text-text-muted">
                            Ages {p.age_min ?? 18}–{p.age_max ?? 45} · {p.income_band || 'Any income'}
                          </p>
                        </div>
                        <Button
                          variant="ghost"
                          size="icon"
                          aria-label={`Delete persona ${p.name}`}
                          onClick={() => deletePersona.mutate(p.id)}
                        >
                          <Trash2 className="h-4 w-4 text-danger" />
                        </Button>
                      </div>
                      <div className="flex flex-wrap gap-1">
                        {p.locations.map((loc) => (
                          <Badge key={loc}>{loc}</Badge>
                        ))}
                      </div>
                    </div>
                  ))}
                  {!isNew && (personasQuery.data?.length ?? 0) === 0 && (
                    <div className="sm:col-span-2 rounded-card border border-dashed p-6 text-center text-small text-text-muted">
                      <Users className="mx-auto mb-2 h-6 w-6 text-text-subtle" />
                      No personas yet. Add one so AI tailors hooks to your buyers.
                    </div>
                  )}
                </div>
              </div>
            )}

            {step === 2 && (
              <div className="space-y-6">
                <div className="flex items-center justify-between">
                  <div>
                    <h2 className="font-display text-h3 font-semibold">Products &amp; Offers</h2>
                    <p className="text-small text-text-muted">
                      {isNew
                        ? 'Save your brand first to add products.'
                        : 'Attach products to promote in your campaigns.'}
                    </p>
                  </div>
                  <Button
                    type="button"
                    size="sm"
                    disabled={isNew}
                    onClick={() => setProductModalOpen(true)}
                  >
                    <Plus className="h-4 w-4" />
                    Add product
                  </Button>
                </div>

                <div className="grid gap-3 sm:grid-cols-2">
                  {(productsQuery.data ?? []).map((prod) => (
                    <div key={prod.id} className="rounded-card border border-border p-4 space-y-1.5">
                      <div className="flex items-start justify-between">
                        <div>
                          <h3 className="font-semibold text-text">{prod.name}</h3>
                          <p className="text-caption text-text-muted">
                            {prod.category || 'Product'} ·{' '}
                            {prod.price_inr !== null ? formatINR(prod.price_inr) : '—'}
                          </p>
                        </div>
                        <Button
                          variant="ghost"
                          size="icon"
                          aria-label={`Delete product ${prod.name}`}
                          onClick={() => deleteProduct.mutate(prod.id)}
                        >
                          <Trash2 className="h-4 w-4 text-danger" />
                        </Button>
                      </div>
                      {prod.offer && <Badge variant="accent">{prod.offer}</Badge>}
                    </div>
                  ))}
                </div>

                <div className="border-t border-border pt-4 space-y-3">
                  <Label>Competitors</Label>
                  <div className="flex gap-2">
                    <Input
                      value={competitorName}
                      onChange={(e) => setCompetitorName(e.target.value)}
                      placeholder="Competitor brand name"
                      disabled={isNew}
                    />
                    <Button
                      type="button"
                      variant="outline"
                      disabled={isNew || !competitorName.trim()}
                      onClick={async () => {
                        await createCompetitor.mutateAsync({
                          name: competitorName.trim(),
                          notes: '',
                        });
                        setCompetitorName('');
                      }}
                    >
                      Add
                    </Button>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {(competitorsQuery.data ?? []).map((comp) => (
                      <Badge key={comp.id} variant="outline" className="gap-1.5 py-1">
                        <span>{comp.name}</span>
                        <button
                          type="button"
                          aria-label={`Remove ${comp.name}`}
                          onClick={() => deleteCompetitor.mutate(comp.id)}
                        >
                          ×
                        </button>
                      </Badge>
                    ))}
                  </div>
                </div>
              </div>
            )}

            {step === 3 && (
              <div className="space-y-5">
                <div className="grid gap-6 sm:grid-cols-2">
                  <div className="space-y-2">
                    <div className="flex justify-between text-small">
                      <Label>Formality</Label>
                      <span className="text-caption text-text-muted tabular-nums">
                        {brandDraft.tone.formality}%
                      </span>
                    </div>
                    <Slider
                      value={[brandDraft.tone.formality]}
                      onValueChange={([v]) =>
                        updateField({ tone: { ...brandDraft.tone, formality: v ?? 50 } })
                      }
                      max={100}
                    />
                    <div className="flex justify-between text-caption text-text-subtle">
                      <span>Casual</span>
                      <span>Formal</span>
                    </div>
                  </div>
                  <div className="space-y-2">
                    <div className="flex justify-between text-small">
                      <Label>Playfulness</Label>
                      <span className="text-caption text-text-muted tabular-nums">
                        {brandDraft.tone.playfulness}%
                      </span>
                    </div>
                    <Slider
                      value={[brandDraft.tone.playfulness]}
                      onValueChange={([v]) =>
                        updateField({ tone: { ...brandDraft.tone, playfulness: v ?? 50 } })
                      }
                      max={100}
                    />
                    <div className="flex justify-between text-caption text-text-subtle">
                      <span>Serious</span>
                      <span>Playful</span>
                    </div>
                  </div>
                </div>

                <div className="rounded-card bg-surface-muted/70 p-3.5 text-small">
                  <p className="text-caption font-semibold text-text-subtle">Live voice preview</p>
                  <p className="mt-1 text-text">
                    “
                    {tonePreviewSentence(
                      brandDraft.tone.formality,
                      brandDraft.tone.playfulness,
                      brandDraft.name,
                    )}
                    ”
                  </p>
                </div>

                <div className="grid gap-4 sm:grid-cols-2">
                  <div className="space-y-1.5">
                    <Label>Do-use words</Label>
                    <TagInput
                      values={brandDraft.do_words}
                      onChange={(do_words) => updateField({ do_words })}
                      placeholder="e.g. cold-pressed, ayurvedic"
                    />
                  </div>
                  <div className="space-y-1.5">
                    <Label>Don&apos;t-use words</Label>
                    <TagInput
                      values={brandDraft.dont_words}
                      onChange={(dont_words) => updateField({ dont_words })}
                      placeholder="e.g. guaranteed, #1, miracle"
                    />
                  </div>
                </div>

                <div className="space-y-2">
                  <Label>Brand colours (up to 5)</Label>
                  <ColorPicker
                    colors={brandDraft.colors}
                    onChange={(colors) => updateField({ colors })}
                  />
                </div>

                <div className="grid gap-4 sm:grid-cols-2">
                  <div className="space-y-1.5">
                    <Label>Default language</Label>
                    <Select
                      value={brandDraft.language_default}
                      onValueChange={(v) =>
                        updateField({
                          language_default: v as components['schemas']['Language'],
                        })
                      }
                    >
                      <SelectTrigger aria-label="Default language">
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectItem value="english">English</SelectItem>
                        <SelectItem value="hindi">Hindi (हिन्दी)</SelectItem>
                        <SelectItem value="hinglish">Hinglish</SelectItem>
                      </SelectContent>
                    </Select>
                  </div>
                  <div className="space-y-1.5">
                    <Label>Brand logo</Label>
                    <FileDropzone
                      label="Upload logo"
                      hint="PNG, SVG or WEBP"
                      disabled={uploading}
                      onFilesSelected={async (files) => {
                        if (!files[0]) return;
                        setUploading(true);
                        try {
                          const asset = await uploadAssetFile(
                            files[0],
                            'logo',
                            isNew ? undefined : id,
                          );
                          updateField({ logo_asset_id: asset.id });
                          toast.success('Logo uploaded');
                        } catch {
                          toast.error('Logo upload failed');
                        } finally {
                          setUploading(false);
                        }
                      }}
                    />
                  </div>
                </div>
              </div>
            )}

            {step === 4 && (
              <div className="space-y-4">
                <div>
                  <h2 className="font-display text-h3 font-semibold">Voice samples (Past posts)</h2>
                  <p className="text-small text-text-muted">
                    Paste 5–10 of your best past posts separated by a blank line so AI matches your
                    writing style.
                  </p>
                </div>
                <Textarea
                  rows={8}
                  value={voiceText}
                  onChange={(e) => setVoiceText(e.target.value)}
                  placeholder="Paste past captions or LinkedIn posts here, separated by an empty line…"
                />
                <div className="flex items-center justify-between">
                  <span className="text-caption text-text-muted">
                    Ingested samples: <strong className="text-text">{ingestedCount}</strong>
                  </span>
                  <Button
                    type="button"
                    variant="ai"
                    disabled={isNew || !voiceText.trim()}
                    loading={voiceMutation.isPending}
                    onClick={async () => {
                      const chunks = voiceText
                        .split(/\n\s*\n/)
                        .map((s) => s.trim())
                        .filter((s) => s.length >= 10);
                      if (chunks.length === 0) {
                        toast.error('Add at least one sample (10+ characters)');
                        return;
                      }
                      await voiceMutation.mutateAsync(chunks);
                      setIngestedCount((c) => c + chunks.length);
                      setVoiceText('');
                    }}
                  >
                    <Sparkles className="h-4 w-4" />
                    Ingest voice samples
                  </Button>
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
                <Button type="button" onClick={() => setStep((s) => Math.min(STEPS.length - 1, s + 1))}>
                  Next step
                </Button>
              ) : (
                <Button
                  type="button"
                  onClick={() => void handleSaveBrand()}
                  loading={createBrand.isPending || updateBrand.isPending}
                >
                  Save Brand Kit
                </Button>
              )}
            </div>
          </CardContent>
        </Card>

        <Card className="h-fit lg:sticky lg:top-24">
          <CardHeader>
            <CardTitle className="text-small text-text-muted">Live Brand Preview</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="flex items-center gap-3">
              <div
                className="flex h-12 w-12 items-center justify-center rounded-card font-display text-h3 font-bold text-white shadow-sm"
                style={{ backgroundColor: brandDraft.colors[0] || '#4F46E5' }}
              >
                {(brandDraft.name || 'BK').slice(0, 2).toUpperCase()}
              </div>
              <div className="min-w-0">
                <p className="font-display text-h3 font-semibold text-text truncate">
                  {brandDraft.name || 'Your Brand Name'}
                </p>
                <p className="text-caption text-text-muted truncate">
                  {brandDraft.industry || 'Industry'}
                </p>
              </div>
            </div>
            {brandDraft.usp && (
              <p className="rounded-control bg-primary-50 p-3 text-caption text-primary-700">
                <strong>USP:</strong> {brandDraft.usp}
              </p>
            )}
            <div className="flex gap-1.5">
              {brandDraft.colors.map((c) => (
                <div
                  key={c}
                  className="h-6 flex-1 rounded-control border border-border"
                  style={{ backgroundColor: c }}
                />
              ))}
            </div>
            <div className="text-caption text-text-muted space-y-1">
              <p>
                Language: <strong className="capitalize text-text">{brandDraft.language_default}</strong>
              </p>
              <p>
                Personas: <strong className="text-text">{personasQuery.data?.length ?? 0}</strong> ·
                Products: <strong className="text-text">{productsQuery.data?.length ?? 0}</strong>
              </p>
            </div>
          </CardContent>
        </Card>
      </div>

      <Dialog open={personaModalOpen} onOpenChange={setPersonaModalOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Add Target Persona</DialogTitle>
          </DialogHeader>
          <div className="space-y-4">
            <div className="space-y-1.5">
              <Label htmlFor="p-name">Persona name</Label>
              <Input
                id="p-name"
                value={pName}
                onChange={(e) => setPName(e.target.value)}
                placeholder="e.g. Urban Skincare Enthusiast"
              />
            </div>
            <div className="space-y-2">
              <Label>
                Age range ({pAges[0]} – {pAges[1]})
              </Label>
              <Slider
                value={pAges}
                min={13}
                max={80}
                onValueChange={(v) => setPAges([v[0] ?? 22, v[1] ?? 35])}
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="p-income">Income band</Label>
              <Input
                id="p-income"
                value={pIncome}
                onChange={(e) => setPIncome(e.target.value)}
              />
            </div>
            <div className="space-y-1.5">
              <Label>Locations</Label>
              <TagInput values={pLocations} onChange={setPLocations} />
            </div>
            <div className="space-y-1.5">
              <Label>Interests</Label>
              <TagInput values={pInterests} onChange={setPInterests} />
            </div>
            <div className="space-y-1.5">
              <Label>Pain points</Label>
              <TagInput values={pPains} onChange={setPPains} />
            </div>
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setPersonaModalOpen(false)}>
              Cancel
            </Button>
            <Button
              loading={createPersona.isPending}
              onClick={async () => {
                if (!pName.trim()) return;
                await createPersona.mutateAsync({
                  name: pName.trim(),
                  age_min: pAges[0],
                  age_max: pAges[1],
                  locations: pLocations,
                  income_band: pIncome || null,
                  interests: pInterests,
                  pain_points: pPains,
                });
                setPName('');
                setPersonaModalOpen(false);
              }}
            >
              Add persona
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog open={productModalOpen} onOpenChange={setProductModalOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Add Product</DialogTitle>
          </DialogHeader>
          <div className="space-y-3">
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="space-y-1.5">
                <Label htmlFor="prod-name">Product name</Label>
                <Input
                  id="prod-name"
                  value={prodName}
                  onChange={(e) => setProdName(e.target.value)}
                  placeholder="Kumkumadi Glow Serum"
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="prod-price">Price (₹)</Label>
                <Input
                  id="prod-price"
                  type="number"
                  value={prodPrice}
                  onChange={(e) => setProdPrice(e.target.value)}
                />
              </div>
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="space-y-1.5">
                <Label htmlFor="prod-cat">Category</Label>
                <Input
                  id="prod-cat"
                  value={prodCategory}
                  onChange={(e) => setProdCategory(e.target.value)}
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="prod-offer">Key offer</Label>
                <Input
                  id="prod-offer"
                  value={prodOffer}
                  onChange={(e) => setProdOffer(e.target.value)}
                  placeholder="Flat 20% off + free mini"
                />
              </div>
            </div>
            <div className="space-y-1.5">
              <Label>Features</Label>
              <TagInput values={prodFeatures} onChange={setProdFeatures} />
            </div>
            <div className="space-y-1.5">
              <Label>Benefits</Label>
              <TagInput values={prodBenefits} onChange={setProdBenefits} />
            </div>
            <FileDropzone
              label="Upload product image"
              onFilesSelected={async (files) => {
                if (!files[0]) return;
                const asset = await uploadAssetFile(files[0], 'product', id);
                setProdImageIds((prev) => [...prev, asset.id]);
                toast.success('Image attached');
              }}
            />
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setProductModalOpen(false)}>
              Cancel
            </Button>
            <Button
              loading={createProduct.isPending}
              onClick={async () => {
                if (!prodName.trim()) return;
                await createProduct.mutateAsync({
                  name: prodName.trim(),
                  category: prodCategory,
                  price_inr: prodPrice ? Number(prodPrice) : null,
                  offer: prodOffer || null,
                  features: prodFeatures,
                  benefits: prodBenefits,
                  image_asset_ids: prodImageIds,
                });
                setProdName('');
                setProdImageIds([]);
                setProductModalOpen(false);
              }}
            >
              Add product
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
