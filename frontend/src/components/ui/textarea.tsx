import * as React from 'react';
import { cn } from '@/lib/cn';
import { getCharStatus } from '@/lib/platform';

export interface TextareaProps extends React.TextareaHTMLAttributes<HTMLTextAreaElement> {
  error?: boolean;
  maxCount?: number;
  showCount?: boolean;
}

export const Textarea = React.forwardRef<HTMLTextAreaElement, TextareaProps>(
  ({ className, error, maxCount, showCount, value, defaultValue, ...props }, ref) => {
    const text = typeof value === 'string' ? value : typeof defaultValue === 'string' ? defaultValue : '';
    const count = text.length;
    const status = maxCount ? getCharStatus(count, maxCount) : 'ok';

    return (
      <div className="relative w-full">
        <textarea
          className={cn(
            'flex min-h-[96px] w-full rounded-control border border-border bg-surface px-3 py-2 text-small text-text transition-colors placeholder:text-text-subtle hover:border-border-strong focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-500 focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:bg-surface-muted disabled:opacity-60',
            error && 'border-danger focus-visible:ring-danger',
            (showCount || maxCount) && 'pb-6',
            className,
          )}
          ref={ref}
          value={value}
          defaultValue={defaultValue}
          aria-invalid={error || status === 'over' || undefined}
          {...props}
        />
        {(showCount || maxCount) && (
          <span
            className={cn(
              'pointer-events-none absolute bottom-2 right-3 text-caption tabular-nums',
              status === 'ok' && 'text-text-subtle',
              status === 'near' && 'font-medium text-warning',
              status === 'over' && 'font-semibold text-danger',
            )}
          >
            {maxCount ? `${count} / ${maxCount}` : count}
          </span>
        )}
      </div>
    );
  },
);
Textarea.displayName = 'Textarea';
