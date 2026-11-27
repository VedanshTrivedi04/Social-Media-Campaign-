import { create } from 'zustand';
import { safeStorage } from '@/lib/storage';
import type { components } from '@/api/schema';

type Language = components['schemas']['Language'];
type Objective = components['schemas']['Objective'];
type Platform = components['schemas']['Platform'];

export interface BrandDraft {
  name: string;
  industry: string;
  website: string;
  description: string;
  mission: string;
  usp: string;
  tone: {
    formality: number;
    playfulness: number;
    notes: string;
  };
  colors: string[];
  logo_asset_id: string | null;
  do_words: string[];
  dont_words: string[];
  language_default: Language;
  aiSuggestedFields: string[];
}

export interface CampaignDraft {
  brand_id: string;
  product_id: string;
  persona_ids: string[];
  name: string;
  objective: Objective;
  start_date: string;
  budget_inr: number;
  platforms: Platform[];
  languages: Language[];
  key_offer: string;
  extra_instructions: string;
}

const BRAND_DRAFT_KEY = 'campaigncraft_brand_draft_v1';
const CAMPAIGN_DRAFT_KEY = 'campaigncraft_campaign_draft_v1';

export const EMPTY_BRAND_DRAFT: BrandDraft = {
  name: '',
  industry: '',
  website: '',
  description: '',
  mission: '',
  usp: '',
  tone: { formality: 50, playfulness: 50, notes: '' },
  colors: ['#4F46E5', '#14B8A6'],
  logo_asset_id: null,
  do_words: [],
  dont_words: [],
  language_default: 'english',
  aiSuggestedFields: [],
};

export const EMPTY_CAMPAIGN_DRAFT: CampaignDraft = {
  brand_id: '',
  product_id: '',
  persona_ids: [],
  name: '',
  objective: 'awareness',
  start_date: new Date(Date.now() + 86400000).toISOString().slice(0, 10),
  budget_inr: 25000,
  platforms: ['instagram', 'linkedin'],
  languages: ['english'],
  key_offer: '',
  extra_instructions: '',
};

function loadJson<T>(key: string, fallback: T): T {
  const raw = safeStorage.getItem(key);
  if (!raw) return fallback;
  try {
    return { ...fallback, ...(JSON.parse(raw) as Partial<T>) };
  } catch {
    return fallback;
  }
}

interface WizardState {
  brandDraft: BrandDraft;
  campaignDraft: CampaignDraft;
  setBrandDraft: (patch: Partial<BrandDraft>) => void;
  resetBrandDraft: () => void;
  setCampaignDraft: (patch: Partial<CampaignDraft>) => void;
  resetCampaignDraft: () => void;
}

export const useWizardStore = create<WizardState>((set) => ({
  brandDraft: loadJson(BRAND_DRAFT_KEY, EMPTY_BRAND_DRAFT),
  campaignDraft: loadJson(CAMPAIGN_DRAFT_KEY, EMPTY_CAMPAIGN_DRAFT),
  setBrandDraft: (patch) =>
    set((s) => {
      const next = { ...s.brandDraft, ...patch };
      safeStorage.setItem(BRAND_DRAFT_KEY, JSON.stringify(next));
      return { brandDraft: next };
    }),
  resetBrandDraft: () => {
    safeStorage.removeItem(BRAND_DRAFT_KEY);
    set({ brandDraft: EMPTY_BRAND_DRAFT });
  },
  setCampaignDraft: (patch) =>
    set((s) => {
      const next = { ...s.campaignDraft, ...patch };
      safeStorage.setItem(CAMPAIGN_DRAFT_KEY, JSON.stringify(next));
      return { campaignDraft: next };
    }),
  resetCampaignDraft: () => {
    safeStorage.removeItem(CAMPAIGN_DRAFT_KEY);
    set({ campaignDraft: EMPTY_CAMPAIGN_DRAFT });
  },
}));
