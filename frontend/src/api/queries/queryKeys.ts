export const queryKeys = {
  me: ['me'] as const,
  plans: ['plans'] as const,
  usage: (cursor?: string) => ['usage', cursor ?? null] as const,
  brands: ['brands'] as const,
  brand: (id: string) => ['brand', id] as const,
  personas: (brandId: string) => ['personas', brandId] as const,
  products: (brandId: string) => ['products', brandId] as const,
  competitors: (brandId: string) => ['competitors', brandId] as const,
  campaigns: (filters?: { status?: string; brandId?: string; q?: string }) =>
    ['campaigns', filters ?? {}] as const,
  campaign: (id: string) => ['campaign', id] as const,
  strategy: (id: string) => ['strategy', id] as const,
  strategyVersions: (id: string) => ['strategyVersions', id] as const,
  calendar: (id: string) => ['calendar', id] as const,
  post: (id: string) => ['post', id] as const,
  postVersions: (id: string) => ['postVersions', id] as const,
  job: (id: string) => ['job', id] as const,
  assets: (filters?: { brandId?: string; kind?: string }) =>
    ['assets', filters ?? {}] as const,
  templates: ['templates'] as const,
};
