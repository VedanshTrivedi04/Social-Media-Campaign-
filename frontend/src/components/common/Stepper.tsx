import { Check } from 'lucide-react';
import { cn } from '@/lib/cn';

export interface StepItem {
  id: string;
  label: string;
  description?: string;
}

interface StepperProps {
  steps: StepItem[];
  currentStep: number;
  onStepClick?: (index: number) => void;
  className?: string;
}

export function Stepper({ steps, currentStep, onStepClick, className }: StepperProps) {
  return (
    <nav aria-label="Progress" className={cn('w-full', className)}>
      <ol className="flex flex-wrap items-center gap-2 sm:gap-4">
        {steps.map((step, index) => {
          const isDone = index < currentStep;
          const isActive = index === currentStep;
          const clickable = Boolean(onStepClick && index <= currentStep);

          return (
            <li key={step.id} className="flex flex-1 items-center gap-2 min-w-[120px]">
              <button
                type="button"
                disabled={!clickable}
                onClick={() => clickable && onStepClick?.(index)}
                aria-current={isActive ? 'step' : undefined}
                className={cn(
                  'group flex w-full items-center gap-2.5 rounded-control p-2 text-left transition-colors',
                  clickable ? 'cursor-pointer hover:bg-surface-muted' : 'cursor-default',
                )}
              >
                <span
                  className={cn(
                    'flex h-7 w-7 shrink-0 items-center justify-center rounded-full text-caption font-semibold tabular-nums transition-colors',
                    isDone && 'bg-primary-600 text-white',
                    isActive && 'border-2 border-primary-600 bg-primary-50 text-primary-700',
                    !isDone && !isActive && 'border border-border-strong bg-surface text-text-subtle',
                  )}
                >
                  {isDone ? <Check className="h-3.5 w-3.5" aria-hidden="true" /> : index + 1}
                </span>
                <span className="min-w-0 flex-1">
                  <span
                    className={cn(
                      'block truncate text-small font-medium',
                      isActive ? 'text-text' : isDone ? 'text-primary-700' : 'text-text-muted',
                    )}
                  >
                    {step.label}
                  </span>
                  {step.description && (
                    <span className="hidden truncate text-caption text-text-subtle lg:block">
                      {step.description}
                    </span>
                  )}
                </span>
              </button>
              {index < steps.length - 1 && (
                <div
                  className={cn(
                    'hidden h-px w-6 shrink-0 sm:block',
                    isDone ? 'bg-primary-600' : 'bg-border',
                  )}
                  aria-hidden="true"
                />
              )}
            </li>
          );
        })}
      </ol>
    </nav>
  );
}
