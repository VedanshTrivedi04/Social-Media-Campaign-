import { cn } from '@/lib/cn';

interface ScoreRingProps {
  score: number | null | undefined;
  size?: 'sm' | 'md' | 'lg';
  className?: string;
}

export function getScoreColor(score: number): {
  stroke: string;
  text: string;
  label: string;
} {
  if (score >= 80) return { stroke: 'stroke-success', text: 'text-success', label: 'Strong' };
  if (score >= 60) return { stroke: 'stroke-warning', text: 'text-warning', label: 'Good' };
  return { stroke: 'stroke-danger', text: 'text-danger', label: 'Needs work' };
}

export function ScoreRing({ score, size = 'sm', className }: ScoreRingProps) {
  const safeScore = score === null || score === undefined ? null : Math.round(score);
  const dim = size === 'sm' ? 32 : size === 'md' ? 44 : 60;
  const strokeWidth = size === 'sm' ? 3 : size === 'md' ? 4 : 5;
  const radius = (dim - strokeWidth) / 2;
  const circumference = 2 * Math.PI * radius;
  const pct = safeScore === null ? 0 : Math.min(100, Math.max(0, safeScore));
  const offset = circumference - (pct / 100) * circumference;
  const colors = safeScore === null ? null : getScoreColor(safeScore);

  return (
    <div
      className={cn('relative inline-flex items-center justify-center shrink-0', className)}
      style={{ width: dim, height: dim }}
      title={safeScore !== null ? `Quality score: ${safeScore}/100 (${colors?.label})` : 'Not scored yet'}
      aria-label={safeScore !== null ? `Quality score ${safeScore} out of 100` : 'Unscored'}
    >
      <svg width={dim} height={dim} className="-rotate-90" aria-hidden="true">
        <circle
          cx={dim / 2}
          cy={dim / 2}
          r={radius}
          fill="none"
          strokeWidth={strokeWidth}
          className="stroke-surface-muted"
        />
        {safeScore !== null && colors && (
          <circle
            cx={dim / 2}
            cy={dim / 2}
            r={radius}
            fill="none"
            strokeWidth={strokeWidth}
            strokeDasharray={circumference}
            strokeDashoffset={offset}
            strokeLinecap="round"
            className={colors.stroke}
          />
        )}
      </svg>
      <span
        className={cn(
          'absolute font-semibold tabular-nums',
          size === 'sm' ? 'text-[10px]' : size === 'md' ? 'text-caption' : 'text-small',
          colors ? colors.text : 'text-text-subtle',
        )}
      >
        {safeScore ?? '—'}
      </span>
    </div>
  );
}
