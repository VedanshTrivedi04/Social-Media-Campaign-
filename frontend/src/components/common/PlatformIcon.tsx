import {
  Camera,
  Globe,
  Linkedin,
  Mail,
  MessageCircle,
  PlaySquare,
  Search,
  Share2,
} from 'lucide-react';
import { cn } from '@/lib/cn';
import { PLATFORM_META, type PlatformId } from '@/lib/platform';

interface PlatformIconProps {
  platform: PlatformId;
  showLabel?: boolean;
  size?: 'sm' | 'md';
  className?: string;
}

export function PlatformIcon({
  platform,
  showLabel = false,
  size = 'sm',
  className,
}: PlatformIconProps) {
  const meta = PLATFORM_META[platform] ?? {
    label: platform,
    bgSoftClass: 'bg-surface-muted text-text-muted',
  };
  const iconSize = size === 'sm' ? 'h-3.5 w-3.5' : 'h-4 w-4';

  const renderIcon = () => {
    switch (platform) {
      case 'instagram':
        return <Camera className={iconSize} aria-hidden="true" />;
      case 'facebook':
        return <Share2 className={iconSize} aria-hidden="true" />;
      case 'linkedin':
        return <Linkedin className={iconSize} aria-hidden="true" />;
      case 'x':
        return <Globe className={iconSize} aria-hidden="true" />;
      case 'youtube':
        return <PlaySquare className={iconSize} aria-hidden="true" />;
      case 'whatsapp':
        return <MessageCircle className={iconSize} aria-hidden="true" />;
      case 'email':
        return <Mail className={iconSize} aria-hidden="true" />;
      case 'google_ads':
        return <Search className={iconSize} aria-hidden="true" />;
      default:
        return <Globe className={iconSize} aria-hidden="true" />;
    }
  };

  return (
    <span
      className={cn(
        'inline-flex items-center gap-1.5 rounded-full border border-border bg-surface font-medium text-text',
        size === 'sm' ? 'px-2 py-0.5 text-caption' : 'px-2.5 py-1 text-small',
        className,
      )}
      title={meta.label}
    >
      <span className={meta.colorClass}>{renderIcon()}</span>
      {showLabel ? <span>{meta.label}</span> : <span className="sr-only">{meta.label}</span>}
    </span>
  );
}
