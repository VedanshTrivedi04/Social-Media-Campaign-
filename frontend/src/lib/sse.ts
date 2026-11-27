export interface SseMessage {
  event: string;
  data: string;
  id: string | null;
}

/**
 * Incremental parser for a `text/event-stream` body. Feed it decoded chunks; it calls
 * `onMessage` once per complete event. Comment lines (heartbeats) are ignored.
 */
export function createSseParser(onMessage: (message: SseMessage) => void) {
  let buffer = '';

  return (chunk: string) => {
    buffer = (buffer + chunk).replace(/\r\n/g, '\n');
    let boundary = buffer.indexOf('\n\n');
    while (boundary !== -1) {
      const block = buffer.slice(0, boundary);
      buffer = buffer.slice(boundary + 2);
      boundary = buffer.indexOf('\n\n');

      let event = 'message';
      let id: string | null = null;
      const data: string[] = [];
      for (const line of block.split('\n')) {
        if (!line || line.startsWith(':')) continue;
        const colon = line.indexOf(':');
        const field = colon === -1 ? line : line.slice(0, colon);
        const value = colon === -1 ? '' : line.slice(colon + 1).replace(/^ /, '');
        if (field === 'event') event = value;
        else if (field === 'data') data.push(value);
        else if (field === 'id') id = value;
      }
      if (data.length > 0) onMessage({ event, data: data.join('\n'), id });
    }
  };
}
