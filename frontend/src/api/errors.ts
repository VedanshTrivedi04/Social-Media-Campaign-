import type { components } from './schema';

export type ErrorEnvelope = components['schemas']['ErrorEnvelope'];

export interface FieldValidationIssue {
  loc: string[];
  msg: string;
  type: string;
}

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: Record<string, unknown>;
  readonly retryAfterSec?: number;

  constructor(
    status: number,
    code: string,
    message: string,
    details: Record<string, unknown> = {},
    retryAfterSec?: number,
  ) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.details = details;
    this.retryAfterSec = retryAfterSec;
  }

  get fieldErrors(): Record<string, string> {
    const raw = this.details.errors;
    if (!Array.isArray(raw)) return {};
    const out: Record<string, string> = {};
    for (const item of raw as FieldValidationIssue[]) {
      const field = item.loc?.[item.loc.length - 1];
      if (field && !out[field]) {
        out[field] = item.msg;
      }
    }
    return out;
  }
}

const CODE_MESSAGES: Record<string, string> = {
  CREDITS_EXHAUSTED: 'You are out of AI credits. Upgrade your plan to continue.',
  PLAN_LIMIT: 'You have reached the limit for your current plan.',
  RATE_LIMITED: 'Too many requests. Please wait a moment and try again.',
  VALIDATION_ERROR: 'Please check the highlighted fields and try again.',
  NOT_FOUND: 'The requested item could not be found.',
  UNAUTHORIZED: 'Please sign in to continue.',
  EMAIL_NOT_VERIFIED: 'Please verify your email address before continuing.',
  CONFLICT: 'This item already exists or conflicts with another change.',
  GENERATION_FAILED: 'AI generation failed. Your credits were not deducted.',
};

export function friendlyErrorMessage(err: unknown): string {
  if (err instanceof ApiError) {
    if (err.code === 'RATE_LIMITED' && err.retryAfterSec) {
      return `Too many requests. Retry in ${err.retryAfterSec}s.`;
    }
    return CODE_MESSAGES[err.code] || err.message || 'Something went wrong.';
  }
  if (err instanceof Error) return err.message;
  return 'Something went wrong. Please try again.';
}

export function isUpgradeError(err: unknown): err is ApiError {
  return (
    err instanceof ApiError &&
    (err.status === 402 || err.code === 'CREDITS_EXHAUSTED' || err.code === 'PLAN_LIMIT')
  );
}

export function parseApiError(
  status: number,
  body: unknown,
  headers?: Headers,
): ApiError {
  const retryHeader = headers?.get('Retry-After');
  const retryAfterSec = retryHeader ? Number(retryHeader) || undefined : undefined;

  if (body && typeof body === 'object' && 'error' in body) {
    const env = (body as ErrorEnvelope).error;
    if (env && typeof env === 'object') {
      return new ApiError(
        status,
        env.code || 'INTERNAL',
        env.message || 'Request failed',
        (env.details as Record<string, unknown>) ?? {},
        retryAfterSec,
      );
    }
  }
  return new ApiError(
    status,
    status === 401 ? 'UNAUTHORIZED' : status === 404 ? 'NOT_FOUND' : 'INTERNAL',
    `Request failed with status ${status}`,
    {},
    retryAfterSec,
  );
}
