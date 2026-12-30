/**
 * usePlayerStateSync Tests
 * ~~~~~~~~~~~~~~~~~~~~~~~~
 *
 * Verifies that every backend field in a `player_state` WebSocket message is
 * correctly mapped to the corresponding Redux action / state value.
 *
 * Architecture under test:
 *   Backend → WebSocket 'player_state' broadcast → usePlayerStateSync → Redux
 *
 * Test strategy:
 *   - Mock useWebSocketContext to capture the subscribe handler
 *   - Wrap the hook in a real (in-memory) Redux store
 *   - Fire synthetic player_state messages via the captured handler
 *   - Assert the resulting store state rather than spy call details
 */

import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import { UNKNOWN_ALBUM_LABEL } from '@/utils/unknownLabels';
import { renderHook, act } from '@testing-library/react';
import { ReactNode, createElement } from 'react';
import { Provider } from 'react-redux';
import { useQueueSubscription } from '../useQueueSubscription';
import { usePlayerStateSync } from '../usePlayerStateSync';
import { setCurrentTrack, setIsPlaying, setMuted, setVolume } from '@/store/slices/playerSlice';
import { setQueue, setCurrentIndex } from '@/store/slices/queueSlice';
import * as WebSocketContextModule from '@/contexts/WebSocketContext';
import { selectTotalQueueTime } from '@/store/selectors/queue';
import { createTestStore } from '@/test/test-utils';

// ============================================================================
// Mock WebSocket context
// ============================================================================

vi.mock('@/contexts/WebSocketContext', async (importOriginal) => {
  const actual = await importOriginal<typeof WebSocketContextModule>();
  return { ...actual, useWebSocketContext: vi.fn() };
});

// ============================================================================
// Test helpers
// ============================================================================

type TestStore = ReturnType<typeof createTestStore>;

function makeWrapper(store: TestStore) {
  return function Wrapper({ children }: { children: ReactNode }) {
    return createElement(Provider, { store, children });
  };
}

// ============================================================================
// Shared mock infrastructure
// ============================================================================

let playerStateHandler: ((message: any) => void) | null = null;
let positionChangedHandler: ((message: any) => void) | null = null;
// All captured handlers keyed by message type, so discrete-event tests (#4144)
// can fire any subscribed type without a dedicated module-level variable.
const handlers: Record<string, (message: any) => void> = {};
const mockUnsubscribe = vi.fn();

/**
 * Build a complete WebSocketContextValue mock covering ALL fields, so adding a
 * new context method doesn't silently break these tests with `undefined is not
 * a function` (#3965). Pass `overrides` to customize specific fields.
 */
function makeMockWsContext(
  overrides: Partial<ReturnType<typeof WebSocketContextModule.useWebSocketContext>> = {}
): ReturnType<typeof WebSocketContextModule.useWebSocketContext> {
  return {
    isConnected: true,
    connectionStatus: 'connected',
    subscribe: vi.fn(() => mockUnsubscribe),
    subscribeAll: vi.fn(() => mockUnsubscribe),
    send: vi.fn(),
    connect: vi.fn(),
    disconnect: vi.fn(),
    setResumePositionGetter: vi.fn(),
    reissueActiveStreamAs: vi.fn(() => false),
    ...overrides,
  };
}

function setupWebSocketMock() {
  playerStateHandler = null;
  positionChangedHandler = null;
  for (const key of Object.keys(handlers)) delete handlers[key];
  mockUnsubscribe.mockReset();

  vi.mocked(WebSocketContextModule.useWebSocketContext).mockReturnValue(
    makeMockWsContext({
      subscribe: vi.fn((type: string, handler: (msg: any) => void) => {
        handlers[type] = handler;
        if (type === 'player_state') {
          playerStateHandler = handler;
        } else if (type === 'position_changed') {
          positionChangedHandler = handler;
        }
        return mockUnsubscribe;
      }) as any,
    })
  );
}

/** Fire an arbitrary subscribed message type (#4144 discrete events). */
function fire(type: string, data: Record<string, any>) {
  act(() => {
    handlers[type]!({ type, data });
  });
}

function usePlayerAndQueueSync() {
  usePlayerStateSync();
  useQueueSubscription();
}

function firePlayerState(data: Record<string, any>) {
  act(() => {
    playerStateHandler!({ data });
  });
}

function firePositionChanged(data: Record<string, any>) {
  act(() => {
    positionChangedHandler!({ data });
  });
}

// ============================================================================
// Sample fixtures
// ============================================================================

const backendTrack = {
  id: 42,
  title: 'Stairway to Heaven',
  artist: 'Led Zeppelin',
  album: 'Led Zeppelin IV',
  duration: 482,
  artwork_url: 'https://example.com/art.jpg',
  album_id: 7, // lets art that appears later reach the player bar (#6586)
};

const expectedReduxTrack = {
  id: 42,
  title: 'Stairway to Heaven',
  artist: 'Led Zeppelin',
  album: 'Led Zeppelin IV',
  duration: 482,
  artworkUrl: 'https://example.com/art.jpg',
  albumId: 7,
};

// ============================================================================
// Subscription lifecycle
// ============================================================================

describe('usePlayerStateSync – subscription lifecycle', () => {
  let store: TestStore;

  beforeEach(() => {
    setupWebSocketMock();
    store = createTestStore();
  });

  afterEach(() => {
    vi.clearAllMocks();
  });

  it('subscribes to player_state on mount', () => {
    renderHook(() => usePlayerStateSync(), { wrapper: makeWrapper(store) });

    const { subscribe } = vi.mocked(WebSocketContextModule.useWebSocketContext)();
    expect(vi.mocked(subscribe)).toHaveBeenCalledWith('player_state', expect.any(Function));
  });

  it('calls unsubscribe on unmount', () => {
    const { unmount } = renderHook(() => usePlayerStateSync(), {
      wrapper: makeWrapper(store),
    });
    unmount();
    // Eight subscriptions are registered (player_state + position_changed (#3937)
    // + playback_started/resumed/paused/stopped + volume_changed + track_changed
    // (#4144)), so all eight unsubscribe callbacks fire on unmount.
    expect(mockUnsubscribe).toHaveBeenCalledTimes(8);
  });

  it('does not throw when subscribe is not available', () => {
    vi.mocked(WebSocketContextModule.useWebSocketContext).mockReturnValue(
      makeMockWsContext({
        isConnected: false,
        connectionStatus: 'disconnected',
        subscribe: undefined as any,
      })
    );

    expect(() =>
      renderHook(() => usePlayerStateSync(), { wrapper: makeWrapper(store) })
    ).not.toThrow();
  });
});

// ============================================================================
// current_track mapping
// ============================================================================

describe('usePlayerStateSync – current_track', () => {
  let store: TestStore;

  beforeEach(() => {
    setupWebSocketMock();
    store = createTestStore();
    renderHook(() => usePlayerStateSync(), { wrapper: makeWrapper(store) });
  });

  afterEach(() => {
    vi.clearAllMocks();
  });

  it('maps all backend track fields to Redux Track shape', () => {
    firePlayerState({ current_track: backendTrack });

    expect(store.getState().player.currentTrack).toEqual(expectedReduxTrack);
  });

  it('maps artwork_url to artworkUrl', () => {
    firePlayerState({ current_track: { ...backendTrack, artwork_url: 'https://cdn.example.com/cover.png' } });

    expect(store.getState().player.currentTrack?.artworkUrl).toBe('https://cdn.example.com/cover.png');
  });

  it('labels a missing album "Unknown Album" (the backend sends no sentinel, #6508)', () => {
    const { album: _unused, ...trackWithoutAlbum } = backendTrack;
    firePlayerState({ current_track: trackWithoutAlbum });

    expect(store.getState().player.currentTrack?.album).toBe(UNKNOWN_ALBUM_LABEL);
  });

  it('defaults duration to 0 when missing', () => {
    const { duration: _unused, ...trackWithoutDuration } = backendTrack;
    firePlayerState({ current_track: trackWithoutDuration });

    expect(store.getState().player.currentTrack?.duration).toBe(0);
  });

  it('sets currentTrack to null when backend sends null', () => {
    // First set a track
    firePlayerState({ current_track: backendTrack });
    expect(store.getState().player.currentTrack).not.toBeNull();

    // Then clear it
    firePlayerState({ current_track: null });
    expect(store.getState().player.currentTrack).toBeNull();
  });

  it('does not dispatch setCurrentTrack when field is absent', () => {
    firePlayerState({ is_playing: true }); // no current_track key

    expect(store.getState().player.currentTrack).toBeNull(); // unchanged default
  });

  it('does not dispatch setCurrentTrack when field is undefined', () => {
    firePlayerState({ current_track: undefined });

    expect(store.getState().player.currentTrack).toBeNull();
  });
});

// ============================================================================
// is_playing mapping
// ============================================================================

describe('usePlayerStateSync – is_playing', () => {
  let store: TestStore;

  beforeEach(() => {
    setupWebSocketMock();
    store = createTestStore();
    renderHook(() => usePlayerStateSync(), { wrapper: makeWrapper(store) });
  });

  afterEach(() => {
    vi.clearAllMocks();
  });

  it('sets isPlaying to true', () => {
    firePlayerState({ is_playing: true });
    expect(store.getState().player.isPlaying).toBe(true);
  });

  it('sets isPlaying to false', () => {
    firePlayerState({ is_playing: true });
    firePlayerState({ is_playing: false });
    expect(store.getState().player.isPlaying).toBe(false);
  });

  it('does not dispatch when field is absent', () => {
    firePlayerState({ volume: 50 }); // no is_playing
    expect(store.getState().player.isPlaying).toBe(false); // unchanged default
  });

  it('does not dispatch when field is undefined', () => {
    firePlayerState({ is_playing: undefined });
    expect(store.getState().player.isPlaying).toBe(false);
  });
});

// ============================================================================
// current_time mapping
// ============================================================================

describe('usePlayerStateSync – current_time', () => {
  let store: TestStore;

  beforeEach(() => {
    setupWebSocketMock();
    store = createTestStore();
    renderHook(() => usePlayerStateSync(), { wrapper: makeWrapper(store) });
  });

  afterEach(() => {
    vi.clearAllMocks();
  });

  it('sets currentTime', () => {
    // Set duration first so setCurrentTime clamp doesn't cap at 0
    firePlayerState({ duration: 300 });
    firePlayerState({ current_time: 123.45 });
    expect(store.getState().player.currentTime).toBe(123.45);
  });

  it('does not dispatch when field is absent', () => {
    firePlayerState({ is_playing: false });
    expect(store.getState().player.currentTime).toBe(0);
  });

  it('does not dispatch when field is undefined', () => {
    firePlayerState({ current_time: undefined });
    expect(store.getState().player.currentTime).toBe(0);
  });
});

// ============================================================================
// duration mapping
// ============================================================================

describe('usePlayerStateSync – duration', () => {
  let store: TestStore;

  beforeEach(() => {
    setupWebSocketMock();
    store = createTestStore();
    renderHook(() => usePlayerStateSync(), { wrapper: makeWrapper(store) });
  });

  afterEach(() => {
    vi.clearAllMocks();
  });

  it('sets duration', () => {
    firePlayerState({ duration: 300 });
    expect(store.getState().player.duration).toBe(300);
  });

  it('sets duration to zero', () => {
    firePlayerState({ duration: 300 });
    firePlayerState({ duration: 0 });
    expect(store.getState().player.duration).toBe(0);
  });

  it('does not dispatch when field is absent', () => {
    firePlayerState({ is_playing: false });
    expect(store.getState().player.duration).toBe(0);
  });

  it('applies duration before current_time so position is not clamped to a stale duration (#3936)', () => {
    // Cold start: store.duration is 0. A single message carrying both fields
    // must set duration FIRST, otherwise setCurrentTime clamps 120 → 0.
    firePlayerState({ current_time: 120, duration: 300 });
    expect(store.getState().player.duration).toBe(300);
    expect(store.getState().player.currentTime).toBe(120);
  });
});

// ============================================================================
// volume mapping
// ============================================================================

describe('usePlayerStateSync – volume', () => {
  let store: TestStore;

  beforeEach(() => {
    setupWebSocketMock();
    store = createTestStore();
    renderHook(() => usePlayerStateSync(), { wrapper: makeWrapper(store) });
  });

  afterEach(() => {
    vi.clearAllMocks();
  });

  it('sets volume', () => {
    firePlayerState({ volume: 80 });
    expect(store.getState().player.volume).toBe(80);
  });

  it('clamps volume above 100 to 100 (via reducer)', () => {
    firePlayerState({ volume: 120 });
    expect(store.getState().player.volume).toBe(100);
  });

  it('clamps volume below 0 to 0 (via reducer)', () => {
    firePlayerState({ volume: -10 });
    expect(store.getState().player.volume).toBe(0);
  });

  it('does not dispatch when field is absent', () => {
    firePlayerState({ is_playing: false });
    expect(store.getState().player.volume).toBe(80); // initial default (issue #2251)
  });
});

// ============================================================================
// is_muted mapping
// ============================================================================

describe('usePlayerStateSync – is_muted', () => {
  let store: TestStore;

  beforeEach(() => {
    setupWebSocketMock();
    store = createTestStore();
    renderHook(() => usePlayerStateSync(), { wrapper: makeWrapper(store) });
  });

  afterEach(() => {
    vi.clearAllMocks();
  });

  it('sets isMuted to true', () => {
    firePlayerState({ is_muted: true });
    expect(store.getState().player.isMuted).toBe(true);
  });

  it('sets isMuted to false', () => {
    firePlayerState({ is_muted: true });
    firePlayerState({ is_muted: false });
    expect(store.getState().player.isMuted).toBe(false);
  });

  it('does not dispatch when field is absent', () => {
    firePlayerState({ volume: 60 });
    expect(store.getState().player.isMuted).toBe(false);
  });

  it('does not dispatch when field is undefined', () => {
    firePlayerState({ is_muted: undefined });
    expect(store.getState().player.isMuted).toBe(false);
  });
});

// ============================================================================
// current_preset mapping
// ============================================================================

describe('usePlayerStateSync – current_preset', () => {
  let store: TestStore;

  beforeEach(() => {
    setupWebSocketMock();
    store = createTestStore();
    renderHook(() => usePlayerStateSync(), { wrapper: makeWrapper(store) });
  });

  afterEach(() => {
    vi.clearAllMocks();
  });

  it('sets preset', () => {
    // 'adaptive' is the only valid preset (#4861 follow-up) --
    // VALID_PRESETS.includes(...) above would silently drop anything else.
    firePlayerState({ current_preset: 'adaptive' });
    expect(store.getState().player.preset).toBe('adaptive');
  });

  it('does not dispatch when field is absent (falsy)', () => {
    firePlayerState({ is_playing: false });
    expect(store.getState().player.preset).toBe('adaptive'); // default
  });

  it('does not dispatch when field is empty string (falsy)', () => {
    firePlayerState({ current_preset: '' });
    expect(store.getState().player.preset).toBe('adaptive'); // default
  });
});

// ============================================================================
// queue mapping
// ============================================================================

describe('usePlayerStateSync – queue', () => {
  let store: TestStore;

  beforeEach(() => {
    setupWebSocketMock();
    store = createTestStore();
    renderHook(usePlayerAndQueueSync, { wrapper: makeWrapper(store) });
  });

  afterEach(() => {
    vi.clearAllMocks();
  });

  const backendQueueTracks = [
    { id: 1, title: 'Track One', artist: 'Artist A', album: 'Album A', duration: 180, artwork_url: 'https://example.com/1.jpg' },
    { id: 2, title: 'Track Two', artist: 'Artist B', album: 'Album B', duration: 240, artwork_url: 'https://example.com/2.jpg' },
  ];

  it('maps queue tracks to Redux Track shape', () => {
    fire('queue_changed', { tracks: backendQueueTracks });

    const { tracks } = store.getState().queue;
    expect(tracks).toHaveLength(2);
    expect(tracks[0]).toEqual({
      id: 1,
      title: 'Track One',
      artist: 'Artist A',
      album: 'Album A',
      duration: 180,
      artworkUrl: 'https://example.com/1.jpg',
    });
  });

  it('maps artwork_url to artworkUrl for each queue track', () => {
    fire('queue_changed', { tracks: backendQueueTracks });

    const { tracks } = store.getState().queue;
    expect(tracks[0].artworkUrl).toBe('https://example.com/1.jpg');
    expect(tracks[1].artworkUrl).toBe('https://example.com/2.jpg');
  });

  it('labels a missing album "Unknown Album" for queue tracks (#6508)', () => {
    const noAlbumTracks = [{ id: 5, title: 'T', artist: 'A', duration: 100, artwork_url: null }];
    fire('queue_changed', { tracks: noAlbumTracks });

    expect(store.getState().queue.tracks[0].album).toBe(UNKNOWN_ALBUM_LABEL);
  });

  it('defaults duration to 0 for queue tracks when missing', () => {
    const noDurationTracks = [{ id: 6, title: 'T', artist: 'A', album: 'X', artwork_url: null }];
    fire('queue_changed', { tracks: noDurationTracks });

    expect(store.getState().queue.tracks[0].duration).toBe(0);
  });

  it('dispatches setQueue with empty array to clear queue', () => {
    fire('queue_changed', { tracks: backendQueueTracks });
    expect(store.getState().queue.tracks).toHaveLength(2);

    fire('queue_changed', { tracks: [] });
    expect(store.getState().queue.tracks).toHaveLength(0);
  });

  it('does not dispatch setQueue when queue is not an array', () => {
    firePlayerState({ queue: 'not-an-array' });
    expect(store.getState().queue.tracks).toHaveLength(0); // unchanged
  });

  it('does not dispatch setQueue when field is absent', () => {
    firePlayerState({ is_playing: false });
    expect(store.getState().queue.tracks).toHaveLength(0);
  });
});

// ============================================================================
// queue_index mapping
// ============================================================================

describe('usePlayerStateSync – queue_index', () => {
  let store: TestStore;

  beforeEach(() => {
    setupWebSocketMock();
    store = createTestStore();
    renderHook(usePlayerAndQueueSync, { wrapper: makeWrapper(store) });

    // Seed queue so setCurrentIndex bounds check passes (index must be < length)
    act(() => {
      handlers.queue_changed!({
        type: 'queue_changed',
        data: {
          tracks: [
            { id: 1, title: 'T1', artist: 'A', album: '', duration: 100, artwork_url: null },
            { id: 2, title: 'T2', artist: 'A', album: '', duration: 100, artwork_url: null },
            { id: 3, title: 'T3', artist: 'A', album: '', duration: 100, artwork_url: null },
          ],
        },
      });
    });
  });

  afterEach(() => {
    vi.clearAllMocks();
  });

  it('sets queue currentIndex', () => {
    firePlayerState({ queue_index: 2 });
    expect(store.getState().queue.currentIndex).toBe(2);
  });

  it('sets queue currentIndex to 0', () => {
    firePlayerState({ queue_index: 2 });
    firePlayerState({ queue_index: 0 });
    expect(store.getState().queue.currentIndex).toBe(0);
  });

  it('does not dispatch when field is absent', () => {
    firePlayerState({ is_playing: true });
    expect(store.getState().queue.currentIndex).toBe(0); // unchanged default
  });

  it('does not dispatch when field is undefined', () => {
    firePlayerState({ queue_index: undefined });
    expect(store.getState().queue.currentIndex).toBe(0);
  });
});

// ============================================================================
// shuffle_enabled / repeat_mode (issue #3934 — the reconnect snapshot sync
// added in #3586 had zero test coverage)
// ============================================================================

describe('usePlayerStateSync – shuffle_enabled / repeat_mode', () => {
  let store: TestStore;

  beforeEach(() => {
    setupWebSocketMock();
    store = createTestStore();
    renderHook(() => usePlayerStateSync(), { wrapper: makeWrapper(store) });
  });

  afterEach(() => {
    vi.clearAllMocks();
  });

  it('sets isShuffled from shuffle_enabled', () => {
    firePlayerState({ shuffle_enabled: true });
    expect(store.getState().queue.isShuffled).toBe(true);
  });

  it('sets isShuffled back to false', () => {
    firePlayerState({ shuffle_enabled: true });
    firePlayerState({ shuffle_enabled: false });
    expect(store.getState().queue.isShuffled).toBe(false);
  });

  it('does not dispatch isShuffled when shuffle_enabled is absent', () => {
    firePlayerState({ is_playing: true });
    expect(store.getState().queue.isShuffled).toBe(false); // unchanged default
  });

  it('does not dispatch isShuffled when shuffle_enabled is undefined', () => {
    firePlayerState({ shuffle_enabled: undefined });
    expect(store.getState().queue.isShuffled).toBe(false);
  });

  it('sets repeatMode from repeat_mode', () => {
    firePlayerState({ repeat_mode: 'all' });
    expect(store.getState().queue.repeatMode).toBe('all');
  });

  it('sets repeatMode to "one"', () => {
    firePlayerState({ repeat_mode: 'one' });
    expect(store.getState().queue.repeatMode).toBe('one');
  });

  it('does not dispatch repeatMode when repeat_mode is absent', () => {
    firePlayerState({ is_playing: true });
    expect(store.getState().queue.repeatMode).toBe('off'); // unchanged default
  });

  it('does not dispatch repeatMode when repeat_mode is an invalid value (#4159)', () => {
    firePlayerState({ repeat_mode: 'bogus' });
    expect(store.getState().queue.repeatMode).toBe('off');
  });
});

// ============================================================================
// Full message: all fields together
// ============================================================================

describe('usePlayerStateSync – complete player_state message', () => {
  let store: TestStore;

  beforeEach(() => {
    setupWebSocketMock();
    store = createTestStore();
    renderHook(usePlayerAndQueueSync, { wrapper: makeWrapper(store) });
  });

  afterEach(() => {
    vi.clearAllMocks();
  });

  it('combines a player snapshot with the separately delivered queue', () => {
    fire('queue_changed', { tracks: [backendTrack] });
    firePlayerState({
      current_track: backendTrack,
      is_playing: true,
      current_time: 30,
      duration: 482,
      volume: 75,
      is_muted: false,
      current_preset: 'adaptive', // only valid preset (#4861 follow-up)
      queue_size: 1,
      queue_index: 0,
    });

    const playerState = store.getState().player;
    const queueState = store.getState().queue;

    expect(playerState.currentTrack).toEqual(expectedReduxTrack);
    expect(playerState.isPlaying).toBe(true);
    expect(playerState.currentTime).toBe(30);
    expect(playerState.duration).toBe(482);
    expect(playerState.volume).toBe(75);
    expect(playerState.isMuted).toBe(false);
    expect(playerState.preset).toBe('adaptive');
    expect(queueState.tracks).toHaveLength(1);
    expect(queueState.currentIndex).toBe(0);
  });
});

// ============================================================================
// Empty / unknown messages
// ============================================================================

describe('usePlayerStateSync – edge cases', () => {
  let store: TestStore;

  beforeEach(() => {
    setupWebSocketMock();
    store = createTestStore();
    renderHook(() => usePlayerStateSync(), { wrapper: makeWrapper(store) });
  });

  afterEach(() => {
    vi.clearAllMocks();
  });

  it('leaves state untouched on empty data object', () => {
    const before = store.getState();
    firePlayerState({});
    expect(store.getState().player).toEqual(before.player);
    expect(store.getState().queue).toEqual(before.queue);
  });

  it('does not throw when message.data is undefined', () => {
    expect(() => {
      act(() => {
        playerStateHandler!({ data: undefined });
      });
    }).not.toThrow();
  });

  it('does not throw when message.data has unknown extra fields', () => {
    expect(() => {
      firePlayerState({ unknown_field: 'value', another: 42 });
    }).not.toThrow();
  });

  it('handles multiple sequential messages correctly (last write wins)', () => {
    firePlayerState({ is_playing: true });
    firePlayerState({ is_playing: false });
    firePlayerState({ is_playing: true });

    expect(store.getState().player.isPlaying).toBe(true);
  });
});

describe('usePlayerStateSync – position_changed (#3937)', () => {
  let store: TestStore;

  beforeEach(() => {
    setupWebSocketMock();
    store = createTestStore();
    renderHook(() => usePlayerStateSync(), { wrapper: makeWrapper(store) });
  });

  afterEach(() => {
    vi.clearAllMocks();
  });

  // setCurrentTime clamps to [0, duration], so a duration must be present for
  // position ticks to apply (the clamp-on-cold-start gap is tracked separately
  // as #3936). Seed a duration via player_state first, mirroring real playback.
  it('updates redux currentTime from a position_changed tick', () => {
    firePlayerState({ duration: 300 });
    firePositionChanged({ position: 42.5 });
    expect(store.getState().player.currentTime).toBe(42.5);
  });

  it('applies sequential position ticks (1Hz playback)', () => {
    firePlayerState({ duration: 300 });
    firePositionChanged({ position: 1 });
    firePositionChanged({ position: 2 });
    firePositionChanged({ position: 3 });
    expect(store.getState().player.currentTime).toBe(3);
  });

  it('ignores non-finite or missing position values', () => {
    firePlayerState({ duration: 300 });
    firePositionChanged({ position: 10 });
    firePositionChanged({ position: NaN });
    firePositionChanged({});
    // currentTime stays at the last valid value, not NaN/undefined
    expect(store.getState().player.currentTime).toBe(10);
  });
});

// ============================================================================
// position_changed seq guard (#4544)
// ============================================================================
//
// position_changed mutates the same current_time field player_state does, and
// the backend computes it under a lock but broadcasts outside it — the exact
// producer shape the player_state seq guard exists for (#3732). Unguarded, a
// stale pre-seek tick landing after the post-seek snapshot rewinds the bar.

describe('usePlayerStateSync – position_changed seq guard (#4544)', () => {
  let store: TestStore;

  beforeEach(() => {
    setupWebSocketMock();
    store = createTestStore();
    renderHook(() => usePlayerStateSync(), { wrapper: makeWrapper(store) });
  });

  afterEach(() => {
    vi.clearAllMocks();
  });

  it('drops a tick whose seq is older than the last applied snapshot', () => {
    // Seek: snapshot at seq 5 moves playback to 100.
    firePlayerState({ seq: 5, duration: 300, current_time: 100 });
    expect(store.getState().player.currentTime).toBe(100);

    // Pre-seek tick (seq 4) arrives late — must not rewind the bar.
    firePositionChanged({ seq: 4, position: 30 });
    expect(store.getState().player.currentTime).toBe(100);
  });

  it('applies a tick whose seq equals the current generation', () => {
    // The backend stamps ticks with the CURRENT seq without bumping it, so an
    // equal seq is a legitimate refinement of the latest state, not a stale one.
    firePlayerState({ seq: 5, duration: 300, current_time: 100 });
    firePositionChanged({ seq: 5, position: 101 });
    expect(store.getState().player.currentTime).toBe(101);
  });

  it('does not advance the seq watermark, so later snapshots still apply', () => {
    firePlayerState({ seq: 5, duration: 300, current_time: 100 });
    firePositionChanged({ seq: 5, position: 101 });

    // A tick must not raise the watermark — a subsequent snapshot at the same
    // generation boundary must still be accepted.
    firePlayerState({ seq: 5, volume: 42 });
    expect(store.getState().player.volume).toBe(42);
  });

  it('applies ticks with no seq field (backward compatible)', () => {
    firePlayerState({ seq: 5, duration: 300, current_time: 100 });
    firePositionChanged({ position: 55 });
    expect(store.getState().player.currentTime).toBe(55);
  });

  it('skips the dispatch entirely rather than clamping a stale value', () => {
    firePlayerState({ seq: 9, duration: 300, current_time: 200 });
    firePositionChanged({ seq: 1, position: 0 });
    // 0 is finite and in range — it must be dropped because it is stale, not
    // coerced or clamped.
    expect(store.getState().player.currentTime).toBe(200);
  });
});

// ============================================================================
// Discrete playback events (#4144)
// ============================================================================

describe('usePlayerStateSync – discrete playback events (#4144)', () => {
  let store: TestStore;

  beforeEach(() => {
    setupWebSocketMock();
    store = createTestStore();
    renderHook(() => usePlayerStateSync(), { wrapper: makeWrapper(store) });
  });

  afterEach(() => {
    vi.clearAllMocks();
  });

  it('subscribes to all discrete player events on mount', () => {
    const { subscribe } = vi.mocked(WebSocketContextModule.useWebSocketContext)();
    for (const type of [
      'playback_started',
      'playback_resumed',
      'playback_paused',
      'playback_stopped',
      'volume_changed',
      'track_changed',
    ]) {
      expect(vi.mocked(subscribe)).toHaveBeenCalledWith(type, expect.any(Function));
    }
  });

  it('playback_paused sets isPlaying false without a player_state snapshot', () => {
    firePlayerState({ is_playing: true });
    expect(store.getState().player.isPlaying).toBe(true);

    fire('playback_paused', { state: 'paused' });
    expect(store.getState().player.isPlaying).toBe(false);
  });

  it('playback_stopped sets isPlaying false', () => {
    firePlayerState({ is_playing: true });
    fire('playback_stopped', { state: 'stopped' });
    expect(store.getState().player.isPlaying).toBe(false);
  });

  it('playback_started sets isPlaying true', () => {
    fire('playback_started', { state: 'playing' });
    expect(store.getState().player.isPlaying).toBe(true);
  });

  it('playback_resumed sets isPlaying true', () => {
    firePlayerState({ is_playing: false });
    fire('playback_resumed', { state: 'playing' });
    expect(store.getState().player.isPlaying).toBe(true);
  });

  it('volume_changed updates volume (0-100 scale)', () => {
    fire('volume_changed', { volume: 35 });
    expect(store.getState().player.volume).toBe(35);
  });

  it('volume_changed ignores non-finite values', () => {
    fire('volume_changed', { volume: 60 });
    fire('volume_changed', { volume: NaN });
    fire('volume_changed', {});
    expect(store.getState().player.volume).toBe(60);
  });

  it('drops an older transport event even when it has a different type (#5294)', () => {
    fire('playback_paused', { state: 'paused', seq: 5 });
    expect(store.getState().player.isPlaying).toBe(false);

    fire('playback_started', { state: 'playing', seq: 4 });
    expect(store.getState().player.isPlaying).toBe(false);
  });

  it('applies increasing transport events across started/resumed/paused/stopped', () => {
    fire('playback_started', { state: 'playing', seq: 1 });
    expect(store.getState().player.isPlaying).toBe(true);
    fire('playback_paused', { state: 'paused', seq: 2 });
    expect(store.getState().player.isPlaying).toBe(false);
    fire('playback_resumed', { state: 'playing', seq: 3 });
    expect(store.getState().player.isPlaying).toBe(true);
    fire('playback_stopped', { state: 'stopped', seq: 4 });
    expect(store.getState().player.isPlaying).toBe(false);
  });

  it('drops an older volume event', () => {
    fire('volume_changed', { volume: 80, seq: 8 });
    fire('volume_changed', { volume: 20, seq: 7 });
    expect(store.getState().player.volume).toBe(80);
  });

  it('keeps transport and volume sequence domains independent', () => {
    fire('playback_paused', { state: 'paused', seq: 100 });
    fire('volume_changed', { volume: 25, seq: 1 });
    expect(store.getState().player.volume).toBe(25);

    fire('volume_changed', { volume: 75, seq: 200 });
    fire('playback_resumed', { state: 'playing', seq: 101 });
    expect(store.getState().player.isPlaying).toBe(true);
  });
});

describe('usePlayerStateSync – discrete event seq reset on reconnect (#5294)', () => {
  it('accepts restarted transport and volume counters after reconnect', () => {
    setupWebSocketMock();
    const store = createTestStore();
    const mockContext = makeMockWsContext({
      connectionStatus: 'connected',
      subscribe: vi.fn((type: string, handler: (msg: any) => void) => {
        handlers[type] = handler;
        if (type === 'player_state') playerStateHandler = handler;
        return mockUnsubscribe;
      }) as any,
    });
    vi.mocked(WebSocketContextModule.useWebSocketContext).mockImplementation(() => mockContext);

    renderHook(() => usePlayerStateSync(), { wrapper: makeWrapper(store) });
    firePlayerState({ server_instance_id: 'proc-A', seq: 1 });
    fire('playback_paused', { state: 'paused', seq: 500 });
    fire('volume_changed', { volume: 80, seq: 500 });

    // Backend restarts: the new process's first snapshot carries a new id (#5882).
    firePlayerState({ server_instance_id: 'proc-B', seq: 0 });

    fire('playback_resumed', { state: 'playing', seq: 1 });
    fire('volume_changed', { volume: 10, seq: 1 });
    expect(store.getState().player.isPlaying).toBe(true);
    expect(store.getState().player.volume).toBe(10);
  });
});

// ============================================================================
// track_changed → currentIndex / currentTrack (#4144)
// ============================================================================

describe('usePlayerStateSync – track_changed (#4144)', () => {
  let store: TestStore;

  const queueTracks = [
    { id: 1, title: 'T1', artist: 'A', album: '', duration: 100, artwork_url: null },
    { id: 2, title: 'T2', artist: 'B', album: '', duration: 110, artwork_url: null },
    { id: 3, title: 'T3', artist: 'C', album: '', duration: 120, artwork_url: null },
  ];

  beforeEach(() => {
    setupWebSocketMock();
    store = createTestStore();
    renderHook(usePlayerAndQueueSync, { wrapper: makeWrapper(store) });
    // Seed the synced queue so track_changed can resolve track_index → track.
    fire('queue_changed', { tracks: queueTracks, current_index: 0 });
  });

  afterEach(() => {
    vi.clearAllMocks();
  });

  it("updates currentIndex and currentTrack on a 'next' skip with track_index", () => {
    fire('track_changed', { action: 'next', track_index: 1 });
    expect(store.getState().queue.currentIndex).toBe(1);
    expect(store.getState().player.currentTrack?.id).toBe(2);
  });

  it("updates state on a 'previous' skip", () => {
    fire('track_changed', { action: 'next', track_index: 2 });
    fire('track_changed', { action: 'previous', track_index: 1 });
    expect(store.getState().queue.currentIndex).toBe(1);
    expect(store.getState().player.currentTrack?.id).toBe(2);
  });

  it('ignores track_changed with no track_index (reconciles via player_state)', () => {
    fire('track_changed', { action: 'next', track_index: 1 });
    fire('track_changed', { action: 'next' }); // legacy/missing index
    // currentIndex stays at the last resolved value, not reset/NaN
    expect(store.getState().queue.currentIndex).toBe(1);
    expect(store.getState().player.currentTrack?.id).toBe(2);
  });

  it('ignores out-of-range track_index', () => {
    fire('track_changed', { action: 'next', track_index: 99 });
    expect(store.getState().queue.currentIndex).toBe(0); // unchanged seed
    expect(store.getState().player.currentTrack).toBeNull();
  });
});

// ============================================================================
// track_changed seq guard — out-of-order drop (#4582)
// ============================================================================
//
// NavigationService's next/previous calls are re-instantiated per
// request and their engine-mutate-then-broadcast steps can interleave under
// a rapid skip burst, so an older track_changed can arrive after a newer
// one. Each broadcast now carries NavigationService's own monotonic `seq`
// (a separate counter from player_state.seq — see usePlayerStateSync.ts).

describe('usePlayerStateSync – track_changed seq guard (#4582)', () => {
  let store: TestStore;

  const queueTracks = [
    { id: 1, title: 'T1', artist: 'A', album: '', duration: 100, artwork_url: null },
    { id: 2, title: 'T2', artist: 'B', album: '', duration: 110, artwork_url: null },
    { id: 3, title: 'T3', artist: 'C', album: '', duration: 120, artwork_url: null },
    { id: 4, title: 'T4', artist: 'D', album: '', duration: 130, artwork_url: null },
  ];

  beforeEach(() => {
    setupWebSocketMock();
    store = createTestStore();
    renderHook(usePlayerAndQueueSync, { wrapper: makeWrapper(store) });
    fire('queue_changed', { tracks: queueTracks, current_index: 0 });
  });

  afterEach(() => {
    vi.clearAllMocks();
  });

  it('leaves Redux on the newer index when an older-seq event arrives after a newer one', () => {
    fire('track_changed', { action: 'next', track_index: 3, seq: 5 });
    expect(store.getState().queue.currentIndex).toBe(3);

    // Reordered delivery: an earlier command's broadcast lands last.
    fire('track_changed', { action: 'next', track_index: 2, seq: 4 });
    expect(store.getState().queue.currentIndex).toBe(3);
    expect(store.getState().player.currentTrack?.id).toBe(4);
  });

  it('applies events with strictly increasing seq', () => {
    fire('track_changed', { action: 'next', track_index: 1, seq: 1 });
    expect(store.getState().queue.currentIndex).toBe(1);

    fire('track_changed', { action: 'next', track_index: 2, seq: 2 });
    expect(store.getState().queue.currentIndex).toBe(2);
  });

  it('applies events with no seq field (backward compatible)', () => {
    fire('track_changed', { action: 'next', track_index: 1 });
    expect(store.getState().queue.currentIndex).toBe(1);
  });

  it('does not cross-compare against the player_state seq watermark', () => {
    // player_state has already climbed to a high seq; track_changed's own
    // counter legitimately starts low — it must not be rejected as "stale"
    // against the unrelated player_state watermark.
    firePlayerState({ seq: 500, volume: 50 });
    fire('track_changed', { action: 'next', track_index: 1, seq: 1 });
    expect(store.getState().queue.currentIndex).toBe(1);
  });
});

describe('usePlayerStateSync – track_changed seq reset on reconnect (#4582/#4338)', () => {
  let store: TestStore;

  const queueTracks = [
    { id: 1, title: 'T1', artist: 'A', album: '', duration: 100, artwork_url: null },
    { id: 2, title: 'T2', artist: 'B', album: '', duration: 110, artwork_url: null },
    { id: 3, title: 'T3', artist: 'C', album: '', duration: 120, artwork_url: null },
    { id: 4, title: 'T4', artist: 'D', album: '', duration: 130, artwork_url: null },
  ];

  beforeEach(() => {
    setupWebSocketMock();
    store = createTestStore();
  });

  afterEach(() => {
    vi.clearAllMocks();
  });

  it('resets its watermark on reconnect, mirroring the player_state seq reset', () => {
    const mockContext = makeMockWsContext({
      connectionStatus: 'connected',
      subscribe: vi.fn((type: string, handler: (msg: any) => void) => {
        handlers[type] = handler;
        if (type === 'player_state') playerStateHandler = handler;
        return mockUnsubscribe;
      }) as any,
    });
    vi.mocked(WebSocketContextModule.useWebSocketContext).mockImplementation(() => mockContext);

    renderHook(usePlayerAndQueueSync, { wrapper: makeWrapper(store) });
    fire('queue_changed', { tracks: queueTracks, current_index: 0 });
    firePlayerState({ server_instance_id: 'proc-A', queue_index: 0 });

    fire('track_changed', { action: 'next', track_index: 3, seq: 50 });
    expect(store.getState().queue.currentIndex).toBe(3);

    // Backend restarts: NavigationService's module-level counter (a fresh
    // process) restarts from 1, announced by the new process's snapshot.
    fire('queue_changed', { tracks: queueTracks, current_index: 0 });
    firePlayerState({ server_instance_id: 'proc-B', queue_index: 0 });

    fire('track_changed', { action: 'next', track_index: 1, seq: 1 });
    expect(store.getState().queue.currentIndex).toBe(1);
  });
});

// ============================================================================
// seq — out-of-order snapshot drop (#3732)
// ============================================================================
//
// The backend broadcasts player_state outside its update lock (fixes a
// stall where one slow WS client blocked every other state update), so
// concurrent update_state() calls can now deliver messages out of order.
// Each snapshot carries a monotonic `seq`; the hook must drop any message
// whose seq is lower than the highest one already applied.

describe('usePlayerStateSync – seq (out-of-order drop, #3732)', () => {
  let store: TestStore;

  beforeEach(() => {
    setupWebSocketMock();
    store = createTestStore();
    renderHook(() => usePlayerStateSync(), { wrapper: makeWrapper(store) });
  });

  afterEach(() => {
    vi.clearAllMocks();
  });

  it('applies snapshots with increasing seq', () => {
    firePlayerState({ seq: 1, volume: 10 });
    expect(store.getState().player.volume).toBe(10);

    firePlayerState({ seq: 2, volume: 20 });
    expect(store.getState().player.volume).toBe(20);
  });

  it('drops a snapshot whose seq is lower than the highest already seen', () => {
    firePlayerState({ seq: 5, volume: 50 });
    expect(store.getState().player.volume).toBe(50);

    // Arrives late (was broadcast before seq=5 but delayed by a slow client).
    firePlayerState({ seq: 3, volume: 30 });
    expect(store.getState().player.volume).toBe(50);
  });

  it('applies a snapshot whose seq exactly equals the highest already seen', () => {
    firePlayerState({ seq: 5, volume: 50 });
    firePlayerState({ seq: 5, volume: 55 });
    expect(store.getState().player.volume).toBe(55);
  });

  it('applies messages without a seq field (backward compatible)', () => {
    firePlayerState({ volume: 33 });
    expect(store.getState().player.volume).toBe(33);
  });
});

// ============================================================================
// seq — reset on reconnect after a backend restart (#4338)
// ============================================================================
//
// A backend restart resets its StateManager seq counter to 0, but
// lastSeenSeqRef persists across reconnects (it's a useRef, not tied to the
// WS connection). Without a reset, every post-restart snapshot would be
// dropped as "older" than the pre-restart max until the counter climbed back
// past it.

describe('usePlayerStateSync – seq reset on reconnect (#4338)', () => {
  let store: TestStore;

  beforeEach(() => {
    setupWebSocketMock();
    store = createTestStore();
  });

  afterEach(() => {
    vi.clearAllMocks();
  });

  it('applies a low seq from a restarted backend (new server_instance_id)', () => {
    const mockContext = makeMockWsContext({
      connectionStatus: 'connected',
      subscribe: vi.fn((type: string, handler: (msg: any) => void) => {
        handlers[type] = handler;
        if (type === 'player_state') playerStateHandler = handler;
        return mockUnsubscribe;
      }) as any,
    });
    vi.mocked(WebSocketContextModule.useWebSocketContext).mockImplementation(() => mockContext);

    renderHook(() => usePlayerStateSync(), {
      wrapper: makeWrapper(store),
    });

    // Pre-restart session climbs to a high seq.
    firePlayerState({ server_instance_id: 'proc-A', seq: 500, volume: 50 });
    expect(store.getState().player.volume).toBe(50);

    // Post-restart snapshots restart from seq 1 — must be applied, not
    // dropped as "older than 500". No re-render happens in between: the
    // reset must not depend on a React effect having run (#5882).
    firePlayerState({ server_instance_id: 'proc-B', seq: 1, volume: 11 });
    expect(store.getState().player.volume).toBe(11);

    firePlayerState({ server_instance_id: 'proc-B', seq: 2, volume: 22 });
    expect(store.getState().player.volume).toBe(22);
  });

  it('applies the restarted backend\'s first snapshot even while connectionStatus is not yet connected (#5882)', () => {
    // The race: the first post-restart frame is handled before React has
    // rendered the 'connected' status, so a status-driven reset is too late.
    const mockContext = makeMockWsContext({
      connectionStatus: 'connecting' as any,
      subscribe: vi.fn((type: string, handler: (msg: any) => void) => {
        handlers[type] = handler;
        if (type === 'player_state') playerStateHandler = handler;
        return mockUnsubscribe;
      }) as any,
    });
    vi.mocked(WebSocketContextModule.useWebSocketContext).mockImplementation(() => mockContext);
    renderHook(() => usePlayerStateSync(), { wrapper: makeWrapper(store) });

    firePlayerState({ server_instance_id: 'proc-A', seq: 900, volume: 90 });
    firePlayerState({ server_instance_id: 'proc-B', seq: 0, volume: 5 });
    expect(store.getState().player.volume).toBe(5);
  });

  it('keeps the watermark across a reconnect to the same backend process', () => {
    renderHook(() => usePlayerStateSync(), { wrapper: makeWrapper(store) });

    firePlayerState({ server_instance_id: 'proc-A', seq: 10, volume: 50 });
    // Same process, so its counters did not reset: a lower seq is genuinely stale.
    firePlayerState({ server_instance_id: 'proc-A', seq: 4, volume: 40 });
    expect(store.getState().player.volume).toBe(50);
  });

  it('still drops an out-of-order snapshot within one continuous connected session', () => {
    const mockContext = makeMockWsContext({
      connectionStatus: 'connected',
      subscribe: vi.fn((type: string, handler: (msg: any) => void) => {
        handlers[type] = handler;
        if (type === 'player_state') playerStateHandler = handler;
        return mockUnsubscribe;
      }) as any,
    });
    vi.mocked(WebSocketContextModule.useWebSocketContext).mockImplementation(() => mockContext);

    renderHook(() => usePlayerStateSync(), { wrapper: makeWrapper(store) });

    firePlayerState({ seq: 5, volume: 50 });
    firePlayerState({ seq: 3, volume: 30 }); // late/out-of-order, same session
    expect(store.getState().player.volume).toBe(50);
  });
});

describe('usePlayerStateSync - duration/queue divergence (#4580)', () => {
  let store: TestStore;

  beforeEach(() => {
    setupWebSocketMock();
    store = createTestStore();
  });

  afterEach(() => {
    vi.clearAllMocks();
  });

  const seedQueue = () => {
    const tracks = [
      { id: 1, title: 'A', artist: 'X', album: 'Al', duration: 200, artworkUrl: null },
      { id: 2, title: 'B', artist: 'X', album: 'Al', duration: 300, artworkUrl: null },
    ];
    store.dispatch(setQueue(tracks));
    store.dispatch(setCurrentIndex(0));
    store.dispatch(setCurrentTrack(tracks[0]));
  };

  it('applies a duration correction to BOTH records when no queue array is sent', () => {
    seedQueue();
    renderHook(() => usePlayerStateSync(), { wrapper: makeWrapper(store) });

    // A player_state carrying only a duration correction — no `queue` field,
    // which is the shape that used to leave the two copies divergent.
    firePlayerState({ duration: 180 });

    const state = store.getState();
    expect(state.player.duration).toBe(180);
    expect(state.player.currentTrack?.duration).toBe(180);
    expect(state.queue.tracks[0].duration).toBe(180);
  });

  it('makes the queue selectors agree with the progress bar', () => {
    seedQueue();
    renderHook(() => usePlayerStateSync(), { wrapper: makeWrapper(store) });

    firePlayerState({ duration: 180 });

    // 180 + 300, not the pre-correction 200 + 300.
    expect(selectTotalQueueTime(store.getState())).toBe(480);
  });

  it('leaves the queue alone when the correction is not finite', () => {
    seedQueue();
    renderHook(() => usePlayerStateSync(), { wrapper: makeWrapper(store) });

    firePlayerState({ duration: Number.NaN });

    expect(store.getState().queue.tracks[0].duration).toBe(200);
    // setCurrentTrack seeded duration from the track; the NaN is skipped by
    // the Number.isFinite guard (#4158), so it stays put.
    expect(store.getState().player.duration).toBe(200);
  });

  it('applies a later queue_changed after a duration correction', () => {
    seedQueue();
    renderHook(usePlayerAndQueueSync, { wrapper: makeWrapper(store) });

    firePlayerState({ duration: 180 });
    fire('queue_changed', {
      tracks: [
        { id: 1, title: 'A', artist: 'X', album: 'Al', duration: 175, artwork_url: null },
      ],
    });

    // setQueue runs after setDuration in the hook, so the server-supplied
    // array is authoritative — the sync must not fight it.
    expect(store.getState().queue.tracks[0].duration).toBe(175);
  });
});

describe('player_state does not overwrite what the playing session owns (#5898)', () => {
  let store: TestStore;

  beforeEach(() => {
    setupWebSocketMock();
    store = createTestStore();
  });

  afterEach(() => {
    vi.clearAllMocks();
  });

  const seedPlaying = () => {
    const track = { id: 5, title: 'B', artist: 'X', album: 'Al', duration: 240, artworkUrl: null };
    store.dispatch(setCurrentTrack(track));
    store.dispatch(setVolume(35));
    store.dispatch(setMuted(true));
    store.dispatch(setIsPlaying(false));
  };

  it('keeps the live volume, mute and play state against a snapshot that never heard of them', () => {
    seedPlaying();
    renderHook(() => usePlayerStateSync(), { wrapper: makeWrapper(store) });

    firePlayerState({ volume: 80, is_muted: false, is_playing: true, current_time: 12 });

    const player = store.getState().player;
    expect(player.volume).toBe(35);
    expect(player.isMuted).toBe(true);
    expect(player.isPlaying).toBe(false);
  });

  it("does not put another track's duration on the playing track", () => {
    seedPlaying();
    renderHook(() => usePlayerStateSync(), { wrapper: makeWrapper(store) });

    firePlayerState({
      current_track: { id: 9, title: 'A', artist: 'X', album: 'Al', duration: 111, artwork_url: null },
      duration: 111,
    });

    expect(store.getState().player.currentTrack?.id).toBe(5);
    expect(store.getState().player.currentTrack?.duration).toBe(240);
  });

  it('adopts the snapshot on a cold start (no local track)', () => {
    renderHook(() => usePlayerStateSync(), { wrapper: makeWrapper(store) });

    firePlayerState({ volume: 64, is_muted: true, seq: 1 });

    expect(store.getState().player.volume).toBe(64);
    expect(store.getState().player.isMuted).toBe(true);
  });
});
