import { addDays, format, parseISO } from 'date-fns';
import { Calendar } from 'lucide-react';
import { Input } from '@/components/ui/input';
import { cn } from '@/lib/cn';
import { formatDateIST } from '@/lib/format';

interface DateRangePickerProps {
  startDate: string; // YYYY-MM-DD
  onChange: (startDate: string) => void;
  durationDays?: number;
  minDate?: string;
  className?: string;
}

export function DateRangePicker({
  startDate,
  onChange,
  durationDays = 15,
  minDate,
  className,
}: DateRangePickerProps) {
  const parsed = startDate ? parseISO(startDate) : null;
  const endDate =
    parsed && !Number.isNaN(parsed.getTime())
      ? format(addDays(parsed, durationDays - 1), 'yyyy-MM-dd')
      : '';

  return (
    <div className={cn('space-y-2', className)}>
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
        <div className="relative flex-1">
          <Input
            type="date"
            value={startDate}
            min={minDate}
            onChange={(e) => onChange(e.target.value)}
            aria-label="Campaign start date"
          />
        </div>
        <div className="flex items-center gap-2 rounded-control border border-border bg-surface-muted px-3 py-2 text-small text-text-muted">
          <Calendar className="h-4 w-4 text-primary-600" aria-hidden="true" />
          <span>
            {durationDays} days · Ends{' '}
            <strong className="font-medium text-text">
              {endDate ? formatDateIST(endDate) : '—'}
            </strong>
          </span>
        </div>
      </div>
    </div>
  );
}
