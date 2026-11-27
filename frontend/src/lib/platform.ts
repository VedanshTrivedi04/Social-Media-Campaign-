export type PlatformId =
  | 'instagram'
  | 'facebook'
  | 'linkedin'
  | 'x'
  | 'youtube'
  | 'whatsapp'
  | 'email'
  | 'google_ads';

export interface PlatformMeta {
  id: PlatformId;
  label: string;
  shortLabel: string;
  captionLimit: number;
  hashtagLimit: number;
  secondaryLimitLabel?: string;
  secondaryLimit?: number;
  colorClass: string;
  bgSoftClass: string;
  barClass: string;
}

export const PLATFORM_META: Record<PlatformId, PlatformMeta> = {
  instagram: {
    id: 'instagram',
    label: 'Instagram',
    shortLabel: 'IG',
    captionLimit: 2200,
    hashtagLimit: 30,
    colorClass: 'text-platform-instagram',
    bgSoftClass: 'bg-platform-instagram/10 text-platform-instagram',
    barClass: 'bg-platform-instagram',
  },
  facebook: {
    id: 'facebook',
    label: 'Facebook',
    shortLabel: 'FB',
    captionLimit: 63206,
    hashtagLimit: 30,
    colorClass: 'text-platform-facebook',
    bgSoftClass: 'bg-platform-facebook/10 text-platform-facebook',
    barClass: 'bg-platform-facebook',
  },
  linkedin: {
    id: 'linkedin',
    label: 'LinkedIn',
    shortLabel: 'IN',
    captionLimit: 3000,
    hashtagLimit: 10,
    colorClass: 'text-platform-linkedin',
    bgSoftClass: 'bg-platform-linkedin/10 text-platform-linkedin',
    barClass: 'bg-platform-linkedin',
  },
  x: {
    id: 'x',
    label: 'X (Twitter)',
    shortLabel: 'X',
    captionLimit: 280,
    hashtagLimit: 5,
    colorClass: 'text-platform-x',
    bgSoftClass: 'bg-platform-x/10 text-platform-x',
    barClass: 'bg-platform-x',
  },
  youtube: {
    id: 'youtube',
    label: 'YouTube',
    shortLabel: 'YT',
    captionLimit: 5000,
    hashtagLimit: 15,
    secondaryLimitLabel: 'Title',
    secondaryLimit: 70,
    colorClass: 'text-platform-youtube',
    bgSoftClass: 'bg-platform-youtube/10 text-platform-youtube',
    barClass: 'bg-platform-youtube',
  },
  whatsapp: {
    id: 'whatsapp',
    label: 'WhatsApp',
    shortLabel: 'WA',
    captionLimit: 1024,
    hashtagLimit: 0,
    colorClass: 'text-platform-whatsapp',
    bgSoftClass: 'bg-platform-whatsapp/10 text-platform-whatsapp',
    barClass: 'bg-platform-whatsapp',
  },
  email: {
    id: 'email',
    label: 'Email',
    shortLabel: 'Email',
    captionLimit: 5000,
    hashtagLimit: 0,
    secondaryLimitLabel: 'Subject',
    secondaryLimit: 50,
    colorClass: 'text-platform-email',
    bgSoftClass: 'bg-platform-email/10 text-platform-email',
    barClass: 'bg-platform-email',
  },
  google_ads: {
    id: 'google_ads',
    label: 'Google Ads',
    shortLabel: 'Ads',
    captionLimit: 90,
    hashtagLimit: 0,
    secondaryLimitLabel: 'Headline',
    secondaryLimit: 30,
    colorClass: 'text-platform-google_ads',
    bgSoftClass: 'bg-platform-google_ads/15 text-text',
    barClass: 'bg-platform-google_ads',
  },
};

export const ALL_PLATFORMS: PlatformId[] = [
  'instagram',
  'facebook',
  'linkedin',
  'x',
  'youtube',
  'whatsapp',
  'email',
  'google_ads',
];

export function getCharStatus(
  length: number,
  limit: number,
): 'ok' | 'near' | 'over' {
  if (length > limit) return 'over';
  if (length >= Math.floor(limit * 0.85)) return 'near';
  return 'ok';
}
