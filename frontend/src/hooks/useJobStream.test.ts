import { act, renderHook, waitFor } from '@testing-library/react';
import { http, HttpResponse } from 'msw';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { API_BASE_URL } from '@/api/client';
import { server } from '@/test/msw/server';
import { useJobStream } from './useJobStream';

type Listener = (e: MessageEvent) => void;

class MockEventSource {
  static instances: MockEventSource[] = [];
  url: string;
  listeners: Record<string, Listener[]> = {};
  closed = false;

  constructor(url: string) {
    this.url = url;
    MockEventSource.instances.push(this);
  }

  addEventListener(type: string, cb: Listener) {
    this.listeners[type] = this.listeners[type] || [];
    this.listeners[type].push(cb);
  }

  emit(type: string, data: unknown, lastEventId = '') {
    const evt = { data: JSON.stringify(data), lastEventId } as MessageEvent;
    for (const cb of this.listeners[type] || []) {
      cb(evt);
    }
  }

  emitConnectionError() {
    const evt = new Event('error') as unknown as MessageEvent;
    for (const cb of this.listeners.error || []) {
      cb(evt);
    }
  }

  close() {
    this.closed = true;
  }
}

describe('useJobStream', () => {
  beforeEach(() => {
    MockEventSource.instances = [];
    vi.stubGlobal('EventSource', MockEventSource);
    server.use(
      http.get(`${API_BASE_URL}/api/v1/jobs/job-1`, () =>
        HttpResponse.json({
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
        }),
      ),
    );
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.useRealTimers();
  });

  it('tracks progress, partials, and done events', async () => {
    const { result } = renderHook(() => useJobStream('job-1'));

    await waitFor(() => expect(MockEventSource.instances.length).toBe(1));
    const es = MockEventSource.instances[0]!;

    act(() => {
      es.emit('progress', { step: 'posts', pct: 60 }, 'evt-1');
      es.emit('partial', { type: 'post', post_id: 'p1' }, 'evt-2');
    });

    expect(result.current.status).toBe('running');
    expect(result.current.step).toBe('posts');
    expect(result.current.pct).toBe(60);
    expect(result.current.partials).toHaveLength(1);

    act(() => {
      es.emit('done', { campaign_id: 'c1' }, 'evt-3');
    });

    expect(result.current.status).toBe('succeeded');
    expect(result.current.pct).toBe(100);
    expect(es.closed).toBe(true);
  });

  it('handles server error events', async () => {
    const { result } = renderHook(() => useJobStream('job-1'));
    await waitFor(() => expect(MockEventSource.instances.length).toBe(1));
    const es = MockEventSource.instances[0]!;

    act(() => {
      es.emit('error', { message: 'Provider timeout' });
    });

    expect(result.current.status).toBe('failed');
    expect(result.current.error).toBe('Provider timeout');
  });
});
