import { useCallback, useEffect, useRef, useState } from 'react';
import { API_BASE_URL, apiClient, unwrap } from '@/api/client';
import type { components } from '@/api/schema';

type JobStatus = components['schemas']['JobStatus'];

export interface JobPartial {
  type: string;
  post_id?: string;
  data?: Record<string, unknown>;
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

export function useJobStream(jobId: string | null | undefined): JobStreamState {
  const [status, setStatus] = useState<JobStatus | 'idle'>(jobId ? 'queued' : 'idle');
  const [step, setStep] = useState<string | null>(null);
  const [pct, setPct] = useState(0);
  const [partials, setPartials] = useState<JobPartial[]>([]);
  const [result, setResult] = useState<Record<string, unknown> | null>(null);
  const [error, setError] = useState<string | null>(null);

  const lastEventIdRef = useRef<string | null>(null);
  const retriesRef = useRef(0);
  const pollTimerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const reconnectTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const esRef = useRef<EventSource | null>(null);
  const cancelledRef = useRef(false);

  const cleanup = useCallback(() => {
    if (esRef.current) {
      esRef.current.close();
      esRef.current = null;
    }
    if (pollTimerRef.current) {
      clearInterval(pollTimerRef.current);
      pollTimerRef.current = null;
    }
    if (reconnectTimerRef.current) {
      clearTimeout(reconnectTimerRef.current);
      reconnectTimerRef.current = null;
    }
  }, []);

  const fetchJobOnce = useCallback(
    async (id: string) => {
      try {
        const job = await unwrap(
          apiClient.GET('/api/v1/jobs/{job_id}', { params: { path: { job_id: id } } }),
        );
        setStatus(job.status);
        setStep(job.current_step ?? null);
        setPct(job.progress);
        if (job.status === 'succeeded') {
          setResult(job.result ?? {});
          setPct(100);
          cleanup();
        } else if (job.status === 'failed' || job.status === 'cancelled') {
          const errMsg =
            (job.error as { message?: string } | null)?.message || 'Generation failed';
          setError(errMsg);
          cleanup();
        }
      } catch {
        // Keep polling on transient network error
      }
    },
    [cleanup],
  );

  const startPolling = useCallback(
    (id: string) => {
      if (pollTimerRef.current) return;
      void fetchJobOnce(id);
      pollTimerRef.current = setInterval(() => {
        void fetchJobOnce(id);
      }, POLL_INTERVAL_MS);
    },
    [fetchJobOnce],
  );

  useEffect(() => {
    if (!jobId) {
      setStatus('idle');
      return;
    }

    cancelledRef.current = false;
    retriesRef.current = 0;
    setStatus('queued');
    setStep(null);
    setPct(0);
    setPartials([]);
    setResult(null);
    setError(null);

    // Fetch initial state immediately so page refresh resumes smoothly
    void fetchJobOnce(jobId);

    const connect = () => {
      if (cancelledRef.current) return;
      if (typeof EventSource === 'undefined') {
        startPolling(jobId);
        return;
      }

      const qs = lastEventIdRef.current
        ? `?last_event_id=${encodeURIComponent(lastEventIdRef.current)}`
        : '';
      const es = new EventSource(`${API_BASE_URL}/api/v1/jobs/${jobId}/stream${qs}`, {
        withCredentials: true,
      });
      esRef.current = es;

      es.addEventListener('progress', (e: MessageEvent) => {
        if (e.lastEventId) lastEventIdRef.current = e.lastEventId;
        retriesRef.current = 0;
        try {
          const data = JSON.parse(e.data as string) as {
            step?: string;
            pct?: number;
          };
          setStatus('running');
          if (data.step) setStep(data.step);
          if (typeof data.pct === 'number') setPct(data.pct);
        } catch {
          // Ignore malformed heartbeat
        }
      });

      es.addEventListener('partial', (e: MessageEvent) => {
        if (e.lastEventId) lastEventIdRef.current = e.lastEventId;
        try {
          const data = JSON.parse(e.data as string) as JobPartial;
          setPartials((prev) => [...prev, data]);
        } catch {
          // Ignore
        }
      });

      es.addEventListener('done', (e: MessageEvent) => {
        if (e.lastEventId) lastEventIdRef.current = e.lastEventId;
        try {
          const data = e.data ? (JSON.parse(e.data as string) as Record<string, unknown>) : {};
          setResult(data);
        } catch {
          setResult({});
        }
        setStatus('succeeded');
        setPct(100);
        cleanup();
      });

      es.addEventListener('error', (e: Event) => {
        const msgEvent = e as MessageEvent;
        if (typeof msgEvent.data === 'string' && msgEvent.data.length > 0) {
          try {
            const parsed = JSON.parse(msgEvent.data) as { message?: string };
            setError(parsed.message || 'Generation failed');
          } catch {
            setError('Generation failed');
          }
          setStatus('failed');
          cleanup();
          return;
        }

        es.close();
        esRef.current = null;
        if (cancelledRef.current) return;

        if (retriesRef.current < MAX_RECONNECTS) {
          const delay = Math.min(16_000, 500 * 2 ** retriesRef.current);
          retriesRef.current += 1;
          reconnectTimerRef.current = setTimeout(connect, delay);
        } else {
          startPolling(jobId);
        }
      });
    };

    connect();

    return () => {
      cancelledRef.current = true;
      cleanup();
    };
  }, [jobId, cleanup, fetchJobOnce, startPolling]);

  const cancel = useCallback(async () => {
    if (!jobId) return;
    cancelledRef.current = true;
    cleanup();
    await unwrap(
      apiClient.POST('/api/v1/jobs/{job_id}/cancel', { params: { path: { job_id: jobId } } }),
    );
    setStatus('cancelled');
  }, [jobId, cleanup]);

  return { status, step, pct, partials, result, error, cancel };
}
