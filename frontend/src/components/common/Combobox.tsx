import { useState } from 'react';
import { Check, ChevronsUpDown } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover';
import { cn } from '@/lib/cn';

interface ComboboxProps {
  options: string[];
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
  ariaLabel?: string;
  className?: string;
}

export function Combobox({
  options,
  value,
  onChange,
  placeholder = 'Select or type…',
  ariaLabel = 'Select option',
  className,
}: ComboboxProps) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');

  const filtered = options.filter((opt) =>
    opt.toLowerCase().includes(query.trim().toLowerCase()),
  );

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <Button
          type="button"
          variant="outline"
          role="combobox"
          aria-expanded={open}
          aria-label={ariaLabel}
          className={cn('w-full justify-between font-normal', className)}
        >
          <span className={cn(!value && 'text-text-subtle')}>{value || placeholder}</span>
          <ChevronsUpDown className="h-4 w-4 text-text-muted" aria-hidden="true" />
        </Button>
      </PopoverTrigger>
      <PopoverContent className="w-[300px] p-2" align="start">
        <Input
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search or enter custom…"
          className="mb-2 h-9"
          aria-label="Filter options"
        />
        <div className="max-h-48 overflow-y-auto space-y-0.5">
          {filtered.map((opt) => (
            <button
              key={opt}
              type="button"
              onClick={() => {
                onChange(opt);
                setOpen(false);
                setQuery('');
              }}
              className="flex w-full items-center justify-between rounded-lg px-2.5 py-1.5 text-left text-small hover:bg-primary-50 hover:text-primary-700"
            >
              <span>{opt}</span>
              {value === opt && <Check className="h-4 w-4 text-primary-600" />}
            </button>
          ))}
          {query.trim() && !options.includes(query.trim()) && (
            <button
              type="button"
              onClick={() => {
                onChange(query.trim());
                setOpen(false);
                setQuery('');
              }}
              className="flex w-full items-center rounded-lg px-2.5 py-1.5 text-left text-small font-medium text-primary-600 hover:bg-primary-50"
            >
              Use “{query.trim()}”
            </button>
          )}
        </div>
      </PopoverContent>
    </Popover>
  );
}
