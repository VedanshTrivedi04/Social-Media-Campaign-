import { useState, type KeyboardEvent } from 'react';
import { X } from 'lucide-react';
import { Input } from '@/components/ui/input';
import { cn } from '@/lib/cn';

interface TagInputProps {
  values: string[];
  onChange: (values: string[]) => void;
  placeholder?: string;
  max?: number;
  prefix?: string;
  ariaLabel?: string;
  className?: string;
}

export function TagInput({
  values,
  onChange,
  placeholder = 'Type and press Enter…',
  max = 30,
  prefix = '',
  ariaLabel = 'Add tag',
  className,
}: TagInputProps) {
  const [draft, setDraft] = useState('');

  const addTag = (raw: string) => {
    const cleaned = raw.trim();
    if (!cleaned) return;
    const formatted = prefix && !cleaned.startsWith(prefix) ? `${prefix}${cleaned}` : cleaned;
    if (values.includes(formatted) || values.length >= max) {
      setDraft('');
      return;
    }
    onChange([...values, formatted]);
    setDraft('');
  };

  const handleKeyDown = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Enter' || e.key === ',') {
      e.preventDefault();
      addTag(draft);
    } else if (e.key === 'Backspace' && !draft && values.length > 0) {
      onChange(values.slice(0, -1));
    }
  };

  return (
    <div className={cn('space-y-2', className)}>
      <div className="flex flex-wrap gap-1.5">
        {values.map((tag) => (
          <span
            key={tag}
            className="inline-flex items-center gap-1 rounded-full bg-primary-50 px-2.5 py-1 text-caption font-medium text-primary-700"
          >
            <span>{tag}</span>
            <button
              type="button"
              onClick={() => onChange(values.filter((v) => v !== tag))}
              aria-label={`Remove ${tag}`}
              className="rounded-full p-0.5 hover:bg-primary-100"
            >
              <X className="h-3 w-3" />
            </button>
          </span>
        ))}
      </div>
      <Input
        value={draft}
        onChange={(e) => setDraft(e.target.value)}
        onKeyDown={handleKeyDown}
        onBlur={() => addTag(draft)}
        placeholder={values.length >= max ? `Limit of ${max} reached` : placeholder}
        disabled={values.length >= max}
        aria-label={ariaLabel}
      />
    </div>
  );
}
