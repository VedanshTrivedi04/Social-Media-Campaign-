import { useState } from 'react';
import { Plus, X } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { cn } from '@/lib/cn';

const PRESET_SWATCHES = ['#4F46E5', '#F43F5E', '#14B8A6', '#0F172A', '#F59E0B', '#10B981'];

interface ColorPickerProps {
  colors: string[];
  onChange: (colors: string[]) => void;
  max?: number;
  className?: string;
}

export function ColorPicker({ colors, onChange, max = 5, className }: ColorPickerProps) {
  const [hexInput, setHexInput] = useState('#4F46E5');

  const addColor = (hex: string) => {
    const normalized = hex.startsWith('#') ? hex.toUpperCase() : `#${hex.toUpperCase()}`;
    if (!/^#(?:[0-9A-F]{3}){1,2}$/.test(normalized)) return;
    if (colors.includes(normalized) || colors.length >= max) return;
    onChange([...colors, normalized]);
  };

  const removeColor = (hex: string) => {
    onChange(colors.filter((c) => c !== hex));
  };

  return (
    <div className={cn('space-y-3', className)}>
      <div className="flex flex-wrap items-center gap-2">
        {colors.map((color) => (
          <div
            key={color}
            className="flex items-center gap-1.5 rounded-full border border-border bg-surface py-1 pl-1.5 pr-2 text-caption font-medium text-text"
          >
            <span
              className="h-4 w-4 rounded-full border border-border-strong"
              style={{ backgroundColor: color }}
              aria-hidden="true"
            />
            <span className="tabular-nums">{color}</span>
            <button
              type="button"
              onClick={() => removeColor(color)}
              aria-label={`Remove color ${color}`}
              className="rounded-full p-0.5 text-text-subtle hover:bg-surface-muted hover:text-text"
            >
              <X className="h-3 w-3" />
            </button>
          </div>
        ))}
        {colors.length === 0 && (
          <span className="text-caption text-text-subtle">No brand colours added yet</span>
        )}
      </div>

      {colors.length < max && (
        <div className="flex flex-wrap items-center gap-2">
          <input
            type="color"
            aria-label="Pick brand colour"
            value={/^#[0-9A-Fa-f]{6}$/.test(hexInput) ? hexInput : '#4F46E5'}
            onChange={(e) => setHexInput(e.target.value.toUpperCase())}
            className="h-9 w-11 cursor-pointer rounded-control border border-border bg-surface p-0.5"
          />
          <Input
            value={hexInput}
            onChange={(e) => setHexInput(e.target.value)}
            placeholder="#4F46E5"
            aria-label="Hex colour code"
            className="h-9 w-28 font-mono text-caption"
          />
          <Button type="button" variant="outline" size="sm" onClick={() => addColor(hexInput)}>
            <Plus className="h-3.5 w-3.5" aria-hidden="true" />
            Add
          </Button>
          <div className="flex items-center gap-1 pl-1">
            {PRESET_SWATCHES.map((swatch) => (
              <button
                key={swatch}
                type="button"
                aria-label={`Add preset colour ${swatch}`}
                onClick={() => addColor(swatch)}
                className="h-5 w-5 rounded-full border border-border-strong transition-transform hover:scale-110"
                style={{ backgroundColor: swatch }}
              />
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
