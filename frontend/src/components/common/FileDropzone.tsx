import { useRef, useState } from 'react';
import { UploadCloud } from 'lucide-react';
import { cn } from '@/lib/cn';

interface FileDropzoneProps {
  accept?: string;
  maxSizeBytes?: number;
  disabled?: boolean;
  onFilesSelected: (files: File[]) => void;
  label?: string;
  hint?: string;
  className?: string;
}

export function FileDropzone({
  accept = 'image/png,image/jpeg,image/webp,image/svg+xml',
  maxSizeBytes = 10 * 1024 * 1024,
  disabled = false,
  onFilesSelected,
  label = 'Drag and drop files here, or click to browse',
  hint = 'PNG, JPG, WEBP or SVG up to 10 MB',
  className,
}: FileDropzoneProps) {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [dragging, setDragging] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleFiles = (fileList: FileList | null) => {
    if (!fileList || fileList.length === 0) return;
    const valid: File[] = [];
    for (const file of Array.from(fileList)) {
      if (file.size > maxSizeBytes) {
        setError(`${file.name} exceeds the ${(maxSizeBytes / (1024 * 1024)).toFixed(0)} MB limit.`);
        return;
      }
      valid.push(file);
    }
    setError(null);
    onFilesSelected(valid);
  };

  return (
    <div className={className}>
      <button
        type="button"
        disabled={disabled}
        onClick={() => inputRef.current?.click()}
        onDragOver={(e) => {
          e.preventDefault();
          if (!disabled) setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragging(false);
          if (!disabled) handleFiles(e.dataTransfer.files);
        }}
        className={cn(
          'flex w-full flex-col items-center justify-center rounded-card border-2 border-dashed border-border-strong bg-surface-muted/40 px-4 py-6 text-center transition-colors hover:border-primary-500 hover:bg-primary-50/40 disabled:cursor-not-allowed disabled:opacity-50',
          dragging && 'border-primary-600 bg-primary-50',
        )}
      >
        <UploadCloud className="mb-2 h-7 w-7 text-primary-600" aria-hidden="true" />
        <span className="text-small font-medium text-text">{label}</span>
        <span className="mt-1 text-caption text-text-subtle">{hint}</span>
      </button>
      <input
        ref={inputRef}
        type="file"
        accept={accept}
        className="sr-only"
        disabled={disabled}
        onChange={(e) => {
          handleFiles(e.target.files);
          e.target.value = '';
        }}
      />
      {error && (
        <p role="alert" className="mt-1.5 text-caption text-danger">
          {error}
        </p>
      )}
    </div>
  );
}
