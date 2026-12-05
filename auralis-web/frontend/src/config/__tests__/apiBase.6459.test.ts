/**
 * One normalised base for every REST URL (#6459).
 *
 * A trailing slash on VITE_API_URL produced `//api/...` for REST while the WebSocket base was
 * stripped; backend-provided relative artwork URLs ignored an absolute override, so <img src>
 * loaded from the page origin; and apiRequest joined URLs with getApiUrl while useRestAPI used
 * buildUrl's absolute-URL passthrough. The modules read the env at load, so each case stubs it and
 * re-imports.
 */

import { describe, it, expect, afterEach, vi } from 'vitest';

async function load<T>(path: string): Promise<T> {
  vi.resetModules();
  return import(/* @vite-ignore */ path) as Promise<T>;
}

afterEach(() => {
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
  vi.resetModules();
});

describe('VITE_API_URL with a trailing slash', () => {
  it('joins to single-slash URLs, as the WebSocket base already did', async () => {
    vi.stubEnv('VITE_API_URL', 'http://h:1/');
    const config = await load<typeof import('../api')>('../api');

    expect(config.API_BASE_URL).toBe('http://h:1');
    expect(config.getApiUrl('/api/x')).toBe('http://h:1/api/x');
    expect(config.getApiUrl('api/x')).toBe('http://h:1/api/x');
    expect(config.WS_BASE_URL).toBe('ws://h:1');
  });

  it('leaves the default relative base empty', async () => {
    const config = await load<typeof import('../api')>('../api');

    expect(config.getApiUrl('/api/x')).toBe('/api/x');
  });
});

describe('backend-provided artwork URLs (#6459)', () => {
  it('resolve against an absolute override, sized or not', async () => {
    vi.stubEnv('VITE_API_URL', 'http://h:1/');
    const { withArtworkSize } = await load<typeof import('@/services/artworkService')>('@/services/artworkService');

    expect(withArtworkSize('/api/albums/1/artwork', 64)).toBe('http://h:1/api/albums/1/artwork?size=64');
    expect(withArtworkSize('/api/albums/1/artwork', 0)).toBe('http://h:1/api/albums/1/artwork');
    expect(withArtworkSize('https://cdn.test/artwork/a.jpg', 64)).toBe('https://cdn.test/artwork/a.jpg');
  });

  it('stay relative with no override', async () => {
    const { withArtworkSize } = await load<typeof import('@/services/artworkService')>('@/services/artworkService');

    expect(withArtworkSize('/api/albums/1/artwork', 64)).toBe('/api/albums/1/artwork?size=64');
  });
});

describe('apiRequest builds its URL with buildUrl (#6459)', () => {
  it('passes an absolute endpoint through, as useRestAPI does', async () => {
    vi.stubEnv('VITE_API_URL', 'http://h:1');
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, status: 200, json: () => Promise.resolve({}) });
    vi.stubGlobal('fetch', fetchMock);
    const { get } = await load<typeof import('@/utils/apiRequest')>('@/utils/apiRequest');

    await get('http://other:2/api/y');
    await get('/api/x');

    expect(fetchMock.mock.calls.map(([url]) => url)).toEqual(['http://other:2/api/y', 'http://h:1/api/x']);
  });
});
