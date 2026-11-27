import { useCallback, useEffect, useRef, useState } from 'react';
import { API_BASE_URL, apiClient, refreshAccessToken, unwrap } from '@/api/client';
import type { components } from '@/api/schema';
import { createSseParser, type SseMessage } from '@/lib/sse';
import { useAuthStore } from '@/stores/authStore';

type JobStatus = components['schemas']['JobStatus'];

export interface JobPartial {
  /** "strategy" | "calendar" | "post" | "asset" */
  type: string;
  id?: string;
}

export interface JobStreamState {
  status: JobStatus | 'idle';
  step: string | null;
  pct: number;
  partials: JobPartial[];
  result: Record<string, unknown> | null;
  error: string | null;
  cancel: () => Promise<void>;
}

const MAX_RECONNECTS = 5;
const POLL_INTERVAL_MS = 3000;
// The server sends an event as soon as the stream opens. Silence for this long means
// something between us and the API is buffering, so polling runs alongside the stream.
const SILENCE_BEFORE_POLLING_MS = 8000;

function parseJson(raw: string): Record<string, unknown> | null {
  try {
    return JSON.parse(raw) as Record<string, unknown>;
  } catch {
    return null;
  }
}

export function useJobStream(jobId: string | null | undefined): JobStreamState {
  const [status, setStatus] = useState<JobStatus | 'idle'>(jobId ? 'queued' : 'idle');
  const [step, setStep] = useState<string | null>(null);
  const [pct, setPct] = useState(0);
  const [partials, setPartials] = useState<JobPartial[]>([]);
  const [result, setResult] = useState<Record<string, unknown> | null>(null);
  const [error, setError] = useState<string | null>(null);

  const stopRef = useRef<() => void>(() => {});

  const cancel = useCallback(async () => {
    if (!jobId) return;
    stopRef.current();
    await unwrap(
      apiClient.POST('/api/v1/jobs/{job_id}/cancel', { params: { path: { job_id: jobId } } }),
    );
    setStatus('cancelled');
  }, [jobId]);

  useEffect(() => {
    if (!jobId) {
      setStatus('idle');
      return;
    }

    setStatus('queued');
    setStep(null);
    setPct(0);
    setPartials([]);
    setResult(null);
    setError(null);

    const controller = new AbortController();
    let finished = false;
    let retries = 0;
    let lastEventId: string | null = null;
    let pollTimer: ReturnType<typeof setInterval> | null = null;
    let reconnectTimer: ReturnType<typeof setTimeout> | null = null;
    let silenceTimer: ReturnType<typeof setTimeout> | null = null;

    const stop = () => {
      finished = true;
      controller.abort();
      if (pollTimer) clearInterval(pollTimer);
      if (reconnectTimer) clearTimeout(reconnectTimer);
      if (silenceTimer) clearTimeout(silenceTimer);
    };
    stopRef.current = stop;

    const succeed = (value: Record<string, unknown>) => {
      setResult(value);
      setStatus('succeeded');
      setPct(100);
      stop();
    };

    const fail = (message: string, state: JobStatus = 'failed') => {
      setError(message);
      setStatus(state);
      stop();
    };

    const fetchJobOnce = async () => {
      try {
        const job = await unwrap(
          apiClient.GET('/api/v1/jobs/{job_id}', { params: { path: { job_id: jobId } } }),
        );
        if (finished) return;
        setStep(job.current_step ?? null);
        setPct((previous) => Math.max(previous, job.progress));
        if (job.status === 'succeeded') {
          succeed(job.result ?? {});
        } else if (job.status === 'failed' || job.status === 'cancelled') {
          const message = (job.error as { message?: string } | null)?.message;
          fail(message || 'Generation failed', job.status);
        } else {
          setStatus(job.status);
        }
      } catch {
        // A transient error: the next poll or stream event will recover.
      }
    };

    const startPolling = () => {
      if (pollTimer || finished) return;
      void fetchJobOnce();
      pollTimer = setInterval(() => void fetchJobOnce(), POLL_INTERVAL_MS);
    };

    const handle = (message: SseMessage) => {
      if (finished) return;
      if (message.id) lastEventId = message.id;
      retries = 0;
      if (silenceTimer) clearTimeout(silenceTimer);
      const data = parseJson(message.data);
      if (!data) return;
      if (message.event === 'progress') {
        setStatus('running');
        if (typeof data.step === 'string') setStep(data.step);
        if (typeof data.pct === 'number') setPct(data.pct);
      } else if (message.event === 'partial') {
        setPartials((previous) => [...previous, data as unknown as JobPartial]);
      } else if (message.event === 'done') {
        succeed((data.result as Record<string, unknown> | undefined) ?? {});
      } else if (message.event === 'error') {
        fail(
          typeof data.message === 'string' ? data.message : 'Generation failed',
          data.code === 'CANCELLED' ? 'cancelled' : 'failed',
        );
      }
    };

    // fetch rather than EventSource: the endpoint needs the Authorization header.
    const open = () => {
      const token = useAuthStore.getState().accessToken;
      const headers: Record<string, string> = { Accept: 'text/event-stream' };
      if (token) headers.Authorization = `Bearer ${token}`;
      if (lastEventId) headers['Last-Event-ID'] = lastEventId;
      return globalThis.fetch(`${API_BASE_URL}/api/v1/jobs/${jobId}/stream`, {
        headers,
        credentials: 'include',
        signal: controller.signal,
      });
    };

    const connect = async () => {
      if (finished) return;
      try {
        let response = await open();
        if (response.status === 401 && (await refreshAccessToken())) {
          response = await open();
        }
        if (!response.ok || !response.body) throw new Error(`stream ${response.status}`);
        const reader = response.body.getReader();
        const decoder = new TextDecoder();
        const feed = createSseParser(handle);
        while (!finished) {
          const { done, value } = await reader.read();
          if (done) break;
          feed(decoder.decode(value, { stream: true }));
        }
      } catch {
        // Dropped or refused: handled by the reconnect below.
      }
      if (finished) return;
      // The stream ended without an outcome, for example at a proxy time limit.
      if (retries < MAX_RECONNECTS) {
        const delay = Math.min(16_000, 500 * 2 ** retries);
        retries += 1;
        reconnectTimer = setTimeout(() => void connect(), delay);
      } else {
        startPolling();
      }
    };

    // Fetch the current state immediately so a page refresh resumes smoothly.
    void fetchJobOnce();
    silenceTimer = setTimeout(startPolling, SILENCE_BEFORE_POLLING_MS);
    void connect();

    return stop;
  }, [jobId]);

  return { status, step, pct, partials, result, error, cancel };
}
