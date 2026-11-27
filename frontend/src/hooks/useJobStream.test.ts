import { act, renderHook, waitFor } from '@testing-library/react';
import { http, HttpResponse } from 'msw';
import { beforeEach, describe, expect, it } from 'vitest';
import { API_BASE_URL } from '@/api/client';
import { createSseParser, type SseMessage } from '@/lib/sse';
import { useAuthStore } from '@/stores/authStore';
import { server } from '@/test/msw/server';
import { useJobStream } from './useJobStream';

const job = () => ({
  id: 'job-1',
  type: 'campaign',
  status: 'running',
  progress: 10,
  current_step: 'strategy',
  campaign_id: 'c1',
  post_id: null,
  result: null,
  error: null,
  credits_cost: 10,
  credits_charged: false,
  started_at: null,
  finished_at: null,
  created_at: '2026-11-27T00:00:00Z',
  updated_at: '2026-11-27T00:00:00Z',
});

const frame = (id: number, event: string, data: unknown) =>
  `id: ${id}\nevent: ${event}\ndata: ${JSON.stringify(data)}\n\n`;

/** An event stream that sends the given chunks, then closes. */
const eventStream = (...chunks: string[]) =>
  new HttpResponse(
    new ReadableStream({
      start(controller) {
        for (const chunk of chunks) controller.enqueue(new TextEncoder().encode(chunk));
        controller.close();
      },
    }),
    { headers: { 'Content-Type': 'text/event-stream' } },
  );

const STREAM_URL = `${API_BASE_URL}/api/v1/jobs/job-1/stream`;

describe('createSseParser', () => {
  it('joins split chunks and ignores heartbeats', () => {
    const seen: SseMessage[] = [];
    const feed = createSseParser((message) => seen.push(message));
    feed(': heartbeat\n\nid: 7\nevent: prog');
    feed('ress\r\ndata: {"pct":5}\r\n\r\nevent: done\ndata: {}');
    expect(seen).toEqual([{ event: 'progress', data: '{"pct":5}', id: '7' }]);
    feed('\n\n');
    expect(seen[1]).toEqual({ event: 'done', data: '{}', id: null });
  });
});

describe('useJobStream', () => {
  beforeEach(() => {
    useAuthStore.getState().setAccessToken('access-token');
    server.use(http.get(`${API_BASE_URL}/api/v1/jobs/job-1`, () => HttpResponse.json(job())));
  });

  it('sends the access token and tracks progress, partials and the result', async () => {
    let authorization: string | null = null;
    server.use(
      http.get(STREAM_URL, ({ request }) => {
        authorization = request.headers.get('Authorization');
        return eventStream(
          frame(1, 'progress', { step: 'posts', done: 9, total: 17, pct: 60 }),
          frame(2, 'partial', { type: 'post', id: 'p1' }),
          frame(3, 'done', { result: { brand: { name: 'Chai' } } }),
        );
      }),
    );

    const { result } = renderHook(() => useJobStream('job-1'));

    await waitFor(() => expect(result.current.status).toBe('succeeded'));
    expect(authorization).toBe('Bearer access-token');
    expect(result.current.pct).toBe(100);
    expect(result.current.partials).toEqual([{ type: 'post', id: 'p1' }]);
    expect(result.current.result).toEqual({ brand: { name: 'Chai' } });
  });

  it('reports server error events', async () => {
    server.use(
      http.get(STREAM_URL, () =>
        eventStream(frame(1, 'error', { code: 'GENERATION_FAILED', message: 'Provider timeout' })),
      ),
    );

    const { result } = renderHook(() => useJobStream('job-1'));

    await waitFor(() => expect(result.current.status).toBe('failed'));
    expect(result.current.error).toBe('Provider timeout');
  });

  it('resumes with Last-Event-ID when the connection closes early', async () => {
    const resumedFrom: (string | null)[] = [];
    server.use(
      http.get(STREAM_URL, ({ request }) => {
        resumedFrom.push(request.headers.get('Last-Event-ID'));
        return resumedFrom.length === 1
          ? eventStream(frame(4, 'progress', { step: 'posts', pct: 40 }))
          : eventStream(frame(5, 'done', { result: {} }));
      }),
    );

    const { result } = renderHook(() => useJobStream('job-1'));

    await waitFor(() => expect(result.current.status).toBe('succeeded'), { timeout: 4000 });
    expect(resumedFrom).toEqual([null, '4']);
  });

  it('stops listening when unmounted', async () => {
    let calls = 0;
    server.use(
      http.get(STREAM_URL, () => {
        calls += 1;
        return eventStream(': heartbeat\n\n');
      }),
    );

    const { unmount } = renderHook(() => useJobStream('job-1'));
    await waitFor(() => expect(calls).toBe(1));
    unmount();
    await act(() => new Promise((resolve) => setTimeout(resolve, 900)));
    expect(calls).toBe(1);
  });
});
