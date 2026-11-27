import { describe, expect, it } from 'vitest';
import { formatDateIST, formatINR, formatNumber, formatTimeIST } from './format';
import { getCharStatus } from './platform';

describe('format helpers', () => {
  it('formats INR with en-IN grouping', () => {
    expect(formatINR(125000)).toBe('₹1,25,000');
    expect(formatINR(0)).toBe('₹0');
    expect(formatINR(null)).toBe('₹0');
  });

  it('formats numbers with en-IN grouping', () => {
    expect(formatNumber(100000)).toBe('1,00,000');
  });

  it('formats dates in IST', () => {
    expect(formatDateIST('2026-12-08T00:00:00+05:30')).toBe('Tue, 8 Dec 2026');
  });

  it('formats times in 12-hour IST', () => {
    expect(formatTimeIST('19:30:00')).toBe('7:30 PM');
    expect(formatTimeIST('00:05')).toBe('12:05 AM');
  });
});

describe('platform limits', () => {
  it('computes ok, near, and over thresholds', () => {
    expect(getCharStatus(100, 280)).toBe('ok');
    expect(getCharStatus(240, 280)).toBe('near');
    expect(getCharStatus(281, 280)).toBe('over');
  });
});
