import { Link } from 'react-router-dom';
import { Sparkles } from 'lucide-react';
import { Progress } from '@/components/ui/progress';
import { cn } from '@/lib/cn';

interface CreditsMeterProps {
  balance: number;
  monthlyTotal: number;
  compact?: boolean;
  className?: string;
}

export function CreditsMeter({
  balance,
  monthlyTotal,
  compact = false,
  className,
}: CreditsMeterProps) {
  const safeTotal = Math.max(1, monthlyTotal);
  const pct = Math.min(100, Math.max(0, Math.round((balance / safeTotal) * 100)));
  const low = pct <= 20;

  if (compact) {
    return (
      <Link
        to="/app/billing"
        className={cn(
          'flex items-center justify-center rounded-control p-2 text-primary-600 hover:bg-primary-50',
          className,
        )}
        title={`${balance} of ${monthlyTotal} credits`}
        aria-label={`${balance} of ${monthlyTotal} credits left`}
      >
        <Sparkles className="h-4 w-4" />
      </Link>
    );
  }

  return (
    <div className={cn('rounded-card border border-border bg-surface-muted/60 p-3.5', className)}>
      <div className="flex items-center justify-between text-caption">
        <span className="font-medium text-text">AI Credits</span>
        <Link to="/app/billing" className="font-semibold text-primary-600 hover:text-primary-700">
          Upgrade
        </Link>
      </div>
      <Progress
        value={pct}
        className="mt-2 h-2"
        indicatorClassName={low ? 'bg-warning' : 'bg-primary-600'}
        aria-label="Credits remaining"
      />
      <p className="mt-2 text-caption text-text-muted tabular-nums">
        <strong className="font-semibold text-text">{balance}</strong> of {monthlyTotal} credits
      </p>
    </div>
  );
}
