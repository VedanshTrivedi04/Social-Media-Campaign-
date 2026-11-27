import DOMPurify from 'dompurify';
import { Heart, MessageSquare, Repeat2, Share, ThumbsUp } from 'lucide-react';
import { cn } from '@/lib/cn';
import type { PlatformId } from '@/lib/platform';

interface PreviewProps {
  platform: PlatformId;
  brandName?: string;
  caption: string;
  hashtags?: string[];
  ctaText?: string;
  textOnImage?: string;
  colors?: string[];
  variantContent?: Record<string, unknown>;
}

function clean(text: string): string {
  return DOMPurify.sanitize(text, { ALLOWED_TAGS: [] });
}

export function PlatformPreview({
  platform,
  brandName = 'Your Brand',
  caption,
  hashtags = [],
  ctaText,
  textOnImage,
  colors = ['#4F46E5', '#EC4899'],
  variantContent,
}: PreviewProps) {
  const safeCaption = clean(caption);
  const hashtagLine = hashtags.map((h) => (h.startsWith('#') ? h : `#${h}`)).join(' ');
  const bgGradient = `linear-gradient(135deg, ${colors[0] || '#4F46E5'} 0%, ${colors[1] || '#EC4899'} 100%)`;

  if (platform === 'instagram') {
    const truncated = safeCaption.length > 125 ? `${safeCaption.slice(0, 125)}… more` : safeCaption;
    return (
      <div className="mx-auto w-full max-w-[340px] overflow-hidden rounded-card border border-border bg-surface shadow-card">
        <div className="flex items-center gap-2.5 p-3">
          <div className="h-8 w-8 rounded-full bg-gradient-brand" />
          <div className="text-caption font-semibold text-text">{brandName}</div>
        </div>
        <div
          className="flex aspect-[4/5] items-center justify-center p-6 text-center text-white"
          style={{ background: bgGradient }}
        >
          <p className="font-display text-h3 font-bold drop-shadow">
            {textOnImage || 'Visual Creative'}
          </p>
        </div>
        <div className="space-y-1.5 p-3 text-caption">
          <div className="flex items-center gap-3 text-text">
            <Heart className="h-4 w-4" />
            <MessageSquare className="h-4 w-4" />
            <Share className="h-4 w-4" />
          </div>
          <p className="text-text">
            <strong className="mr-1.5">{brandName}</strong>
            {truncated}
          </p>
          {hashtagLine && <p className="text-primary-600">{hashtagLine}</p>}
        </div>
      </div>
    );
  }

  if (platform === 'facebook') {
    return (
      <div className="mx-auto w-full max-w-[380px] rounded-card border border-border bg-surface p-3.5 shadow-card space-y-3">
        <div className="flex items-center gap-2.5">
          <div className="h-9 w-9 rounded-full bg-platform-facebook/15 text-platform-facebook flex items-center justify-center font-bold text-caption">
            {brandName.slice(0, 2).toUpperCase()}
          </div>
          <div>
            <p className="text-small font-semibold text-text">{brandName}</p>
            <p className="text-[11px] text-text-subtle">Sponsored · India</p>
          </div>
        </div>
        <p className="text-small text-text whitespace-pre-line">{safeCaption}</p>
        <div
          className="flex aspect-video items-center justify-center rounded-control p-4 text-center text-white"
          style={{ background: bgGradient }}
        >
          <span className="font-display font-semibold">{textOnImage || ctaText || brandName}</span>
        </div>
        <div className="flex items-center justify-between border-t border-border pt-2 text-caption text-text-muted">
          <span className="flex items-center gap-1"><ThumbsUp className="h-3.5 w-3.5" /> Like</span>
          <span className="flex items-center gap-1"><MessageSquare className="h-3.5 w-3.5" /> Comment</span>
          <span className="flex items-center gap-1"><Share className="h-3.5 w-3.5" /> Share</span>
        </div>
      </div>
    );
  }

  if (platform === 'linkedin') {
    const truncated = safeCaption.length > 180 ? `${safeCaption.slice(0, 180)}… see more` : safeCaption;
    return (
      <div className="mx-auto w-full max-w-[400px] rounded-card border border-border bg-surface p-4 shadow-card space-y-3">
        <div className="flex items-center gap-2.5">
          <div className="h-10 w-10 rounded-control bg-platform-linkedin/15 text-platform-linkedin flex items-center justify-center font-bold text-small">
            {brandName.slice(0, 2).toUpperCase()}
          </div>
          <div>
            <p className="text-small font-semibold text-text">{brandName}</p>
            <p className="text-caption text-text-subtle">Official Page · 1d</p>
          </div>
        </div>
        <p className="text-small text-text whitespace-pre-line">{truncated}</p>
        {hashtagLine && <p className="text-caption text-platform-linkedin">{hashtagLine}</p>}
      </div>
    );
  }

  if (platform === 'x') {
    const tweets = (variantContent?.tweets as string[] | undefined) ??
      safeCaption.match(/.{1,260}(\s|$)/g)?.map((s) => s.trim()) ?? [safeCaption];
    return (
      <div className="mx-auto w-full max-w-[380px] space-y-2">
        {tweets.map((tweet, idx) => (
          <div
            key={idx}
            className="rounded-card border border-border bg-surface p-3.5 shadow-card space-y-2"
          >
            <div className="flex items-center justify-between text-caption">
              <span className="font-semibold text-text">
                {brandName} · {idx + 1}/{tweets.length}
              </span>
              <span
                className={cn(
                  'tabular-nums font-mono',
                  tweet.length > 280 ? 'text-danger font-semibold' : 'text-text-subtle',
                )}
              >
                {tweet.length}/280
              </span>
            </div>
            <p className="text-small text-text">{tweet}</p>
            <div className="flex gap-5 text-text-subtle">
              <MessageSquare className="h-3.5 w-3.5" />
              <Repeat2 className="h-3.5 w-3.5" />
              <Heart className="h-3.5 w-3.5" />
            </div>
          </div>
        ))}
      </div>
    );
  }

  if (platform === 'youtube') {
    const title = (variantContent?.title as string) || textOnImage || 'YouTube Short';
    return (
      <div className="mx-auto w-full max-w-[260px] overflow-hidden rounded-modal border border-border bg-text text-white shadow-raised">
        <div
          className="flex aspect-[9/16] flex-col justify-between p-4"
          style={{ background: bgGradient }}
        >
          <span className="w-fit rounded-full bg-black/40 px-2.5 py-0.5 text-[11px]">Shorts</span>
          <div className="space-y-1">
            <p className="font-display text-small font-bold">{title}</p>
            <p className="line-clamp-2 text-caption text-white/85">{safeCaption}</p>
          </div>
        </div>
      </div>
    );
  }

  if (platform === 'whatsapp') {
    return (
      <div className="mx-auto w-full max-w-[340px] rounded-card border border-border bg-surface-muted p-4">
        <div className="rounded-card rounded-tl-none bg-success-bg border border-success/20 p-3 text-small text-text shadow-sm space-y-2">
          <p className="whitespace-pre-line">{safeCaption}</p>
          {ctaText && (
            <div className="border-t border-success/20 pt-2 text-center text-caption font-semibold text-success">
              {ctaText}
            </div>
          )}
          <p className="text-right text-[10px] text-text-subtle">7:30 PM ✓✓</p>
        </div>
      </div>
    );
  }

  if (platform === 'email') {
    const subject = (variantContent?.subject as string) || textOnImage || `${brandName} Update`;
    const preheader = (variantContent?.preheader as string) || safeCaption.slice(0, 80);
    return (
      <div className="mx-auto w-full max-w-[420px] overflow-hidden rounded-card border border-border bg-surface shadow-card">
        <div className="border-b border-border bg-surface-muted/60 p-3 space-y-1">
          <p className="text-caption text-text-muted">From: {brandName}</p>
          <p className="text-small font-semibold text-text">{subject}</p>
          <p className="text-caption text-text-subtle truncate">{preheader}</p>
        </div>
        <div className="p-4 space-y-3 text-small text-text">
          <p className="whitespace-pre-line">{safeCaption}</p>
          {ctaText && (
            <div className="pt-1">
              <span className="inline-block rounded-control bg-primary-600 px-4 py-2 text-caption font-semibold text-white">
                {ctaText}
              </span>
            </div>
          )}
        </div>
      </div>
    );
  }

  // google_ads
  const headlines = (variantContent?.headlines as string[]) || [
    textOnImage || brandName,
    ctaText || 'Shop Now',
    'Limited Offer',
  ];
  return (
    <div className="mx-auto w-full max-w-[420px] rounded-card border border-border bg-surface p-4 shadow-card space-y-1.5">
      <p className="text-[11px] font-semibold text-text">Sponsored · {brandName.toLowerCase().replace(/\s+/g, '')}.in</p>
      <p className="text-body font-semibold text-info">{headlines.slice(0, 3).join(' | ')}</p>
      <p className="text-small text-text-muted">{safeCaption.slice(0, 90)}</p>
    </div>
  );
}
