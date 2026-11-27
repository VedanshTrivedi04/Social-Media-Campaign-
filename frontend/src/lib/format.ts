import { format as formatDateFn, parseISO } from 'date-fns';
import { toZonedTime } from 'date-fns-tz';

export const IST_TIMEZONE = 'Asia/Kolkata';

const inrFormatter = new Intl.NumberFormat('en-IN', {
  style: 'currency',
  currency: 'INR',
  maximumFractionDigits: 0,
});

const numberFormatter = new Intl.NumberFormat('en-IN');

export function formatINR(amount: number | null | undefined): string {
  if (amount === null || amount === undefined || Number.isNaN(amount)) {
    return '₹0';
  }
  return inrFormatter.format(Math.round(amount));
}

export function formatNumber(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return '0';
  }
  return numberFormatter.format(value);
}

/**
 * Formats a date string (YYYY-MM-DD or ISO) as "Mon, 8 Dec 2026" in IST.
 */
export function formatDateIST(dateInput: string | Date): string {
  const date = typeof dateInput === 'string' ? parseISO(dateInput) : dateInput;
  if (Number.isNaN(date.getTime())) return '';
  const zoned = toZonedTime(date, IST_TIMEZONE);
  return formatDateFn(zoned, 'EEE, d MMM yyyy');
}

/**
 * Formats a short date as "8 Dec" in IST.
 */
export function formatShortDateIST(dateInput: string | Date): string {
  const date = typeof dateInput === 'string' ? parseISO(dateInput) : dateInput;
  if (Number.isNaN(date.getTime())) return '';
  const zoned = toZonedTime(date, IST_TIMEZONE);
  return formatDateFn(zoned, 'd MMM');
}

/**
 * Formats a time string ("19:30:00" or "19:30") as "7:30 PM" IST.
 */
export function formatTimeIST(timeInput: string | null | undefined): string {
  if (!timeInput) return '';
  const parts = timeInput.split(':');
  const hour = Number(parts[0] ?? 0);
  const minute = Number(parts[1] ?? 0);
  if (Number.isNaN(hour) || Number.isNaN(minute)) return timeInput;
  const period = hour >= 12 ? 'PM' : 'AM';
  const h12 = hour % 12 === 0 ? 12 : hour % 12;
  const mm = String(minute).padStart(2, '0');
  return `${h12}:${mm} ${period}`;
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}
