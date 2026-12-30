/**
 * usePlayEnhanced Tests
 * ~~~~~~~~~~~~~~~~~~~~~
 *
 * Covers the entire PCM audio streaming pipeline managed by usePlayEnhanced:
 * - 5 WebSocket subscriptions on mount and cleanup on unmount
 * - audio_stream_start: PCMStreamBuffer + AudioPlaybackEngine lifecycle
 * - audio_chunk: decode, accumulate, auto-start threshold
 * - audio_stream_end: Redux complete dispatch
 * - audio_stream_error: error dispatch + cleanup
 * - fingerprint_progress: status/message updates with auto-clear
 * - seekTo: full flow (state → buffer reset → WS send)
 * - playEnhanced: WS send + Redux sync
 * - WS disconnect cleanup
 */

import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import { renderHook, act, waitFor } from '@testing-library/react';
import { ReactNode, createElement } from 'react';
import { Provider } from 'react-redux';
import { usePlayEnhanced } from '../usePlayEnhanced';
import { STREAM_START_WATCHDOG_MS } from '../useAudioStreamingCore';
import PCMStreamBuffer from '@/services/audio/PCMStreamBuffer';
import AudioPlaybackEngine from '@/services/audio/AudioPlaybackEngine';
import * as pcmDecoding from '@/utils/audio/pcmDecoding';
import * as WebSocketContextModule from '@/contexts/WebSocketContext';
import {
  setVolume as setVolumeAction,
  setMuted as setMutedAction,
} from '@/store/slices/playerSlice';
import { createTestStore } from '@/test/test-utils';

// ============================================================================
// Module mocks (hoisted by Vitest)
// ============================================================================

vi.mock('@/contexts/WebSocketContext', async (importOriginal) => {
  const actual = await importOriginal<typeof WebSocketContextModule>();
  return { ...actual, useWebSocketContext: vi.fn() };
});

vi.mock('@/services/audio/PCMStreamBuffer', async (importOriginal) => {
  // Constructor mocked; the real statics stay — capacityForStream (#5663) is
  // pure sizing math, asserted in PCMStreamBuffer.test.ts. Copied explicitly:
  // class static methods are non-enumerable, so Object.assign skips them.
  const real = await importOriginal<typeof import('@/services/audio/PCMStreamBuffer')>();
  return {
    default: Object.assign(vi.fn(), {
      capacityForStream: real.default.capacityForStream,
      MAX_CAPACITY_BYTES: real.default.MAX_CAPACITY_BYTES,
      MIN_CAPACITY_BYTES: real.default.MIN_CAPACITY_BYTES,
    }),
  };
});
vi.mock('@/services/audio/AudioPlaybackEngine', () => ({ default: vi.fn() }));
vi.mock('@/utils/audio/pcmDecoding', () => ({ decodeAudioChunkMessage: vi.fn() }));

// ============================================================================
// Test infrastructure
// ============================================================================

type TestStore = ReturnType<typeof createTestStore>;

function makeWrapper(store: TestStore) {
  return function Wrapper({ children }: { children: ReactNode }) {
    return createElement(Provider, { store, children });
  };
}

// ============================================================================
// Fixture factories
// ============================================================================

function makeStreamStartMsg(overrides: Record<string, any> = {}) {
  return {
    type: 'audio_stream_start',
    data: {
      track_id: 1,
      preset: 'adaptive',
      intensity: 1.0,
      sample_rate: 44100,
      channels: 2,
      total_chunks: 10,
      chunk_duration: 30,
      total_duration: 300,
      stream_type: 'enhanced' as const,
      ...overrides,
    },
  };
}

function makeChunkMsg(overrides: Record<string, any> = {}) {
  return {
    type: 'audio_chunk',
    data: {
      chunk_index: 0,
      chunk_count: 10,
      frame_index: 0,
      frame_count: 1,
      samples: 'AAAAAAAAAA==',
      sample_count: 44100,
      stream_type: 'enhanced' as const,
      ...overrides,
    },
  };
}

function makeStreamEndMsg(overrides: Record<string, any> = {}) {
  return {
    type: 'audio_stream_end',
    data: {
      track_id: 1,
      total_samples: 441000,
      duration: 300,
      stream_type: 'enhanced' as const,
      ...overrides,
    },
  };
}

function makeStreamErrorMsg(overrides: Record<string, any> = {}) {
  return {
    type: 'audio_stream_error',
    data: {
      track_id: 1,
      error: 'Encode failed',
      code: 'ENCODE_ERROR',
      stream_type: 'enhanced' as const,
      ...overrides,
    },
  };
}

// ============================================================================
// Shared mock state (reset per test in beforeEach)
// ============================================================================

const handlers: Record<string, (msg: any) => void> = {};
const mockUnsubscribers: Record<string, ReturnType<typeof vi.fn>> = {};
const mockSend = vi.fn();
const mockReissueActiveStreamAs = vi.fn(() => false);
let mockWsConnected = true;

let mockBufferInstance: {
  initialize: ReturnType<typeof vi.fn>;
  append: ReturnType<typeof vi.fn>;
  getAvailableSamples: ReturnType<typeof vi.fn>;
  getFillPercentage: ReturnType<typeof vi.fn>;
  reset: ReturnType<typeof vi.fn>;
  dispose: ReturnType<typeof vi.fn>;
};

let mockEngineInstance: {
  startPlayback: ReturnType<typeof vi.fn>;
  stopPlayback: ReturnType<typeof vi.fn>;
  pausePlayback: ReturnType<typeof vi.fn>;
  resumePlayback: ReturnType<typeof vi.fn>;
  setVolume: ReturnType<typeof vi.fn>;
  isPlaying: ReturnType<typeof vi.fn>;
  onStateChanged: ReturnType<typeof vi.fn>;
  onUnderrun: ReturnType<typeof vi.fn>;
  onStallChange: ReturnType<typeof vi.fn>;
  getCurrentPlaybackTime: ReturnType<typeof vi.fn>;
  getMinBufferSamples: ReturnType<typeof vi.fn>;
  markStreamEnded: ReturnType<typeof vi.fn>;
  hasStreamEnded: ReturnType<typeof vi.fn>;
  setSeekOffset: ReturnType<typeof vi.fn>;
  resetStreamEnded: ReturnType<typeof vi.fn>;
  dispose: ReturnType<typeof vi.fn>;
};

let mockAudioContextInstance: {
  sampleRate: number;
  close: ReturnType<typeof vi.fn>;
  state: string;
};

function setupMocks() {
  Object.keys(handlers).forEach((k) => delete handlers[k]);
  Object.keys(mockUnsubscribers).forEach((k) => delete mockUnsubscribers[k]);
  mockSend.mockReset();
  mockReissueActiveStreamAs.mockReset();
  mockReissueActiveStreamAs.mockReturnValue(false);
  mockWsConnected = true;

  // Fresh PCMStreamBuffer mock
  mockBufferInstance = {
    initialize: vi.fn(),
    append: vi.fn(),
    getAvailableSamples: vi.fn().mockReturnValue(0),
    getFillPercentage: vi.fn().mockReturnValue(0),
    reset: vi.fn(),
    dispose: vi.fn(),
  };
  // Use `function` (not an arrow) so `new PCMStreamBuffer()` works — arrows
  // have no [[Construct]] and throw "is not a constructor" (#3933).
  vi.mocked(PCMStreamBuffer).mockImplementation(function () { return mockBufferInstance as any; });

  // Fresh AudioPlaybackEngine mock
  mockEngineInstance = {
    startPlayback: vi.fn().mockResolvedValue(undefined),
    stopPlayback: vi.fn(),
    pausePlayback: vi.fn(),
    resumePlayback: vi.fn(),
    setVolume: vi.fn(),
    isPlaying: vi.fn().mockReturnValue(false),
    onStateChanged: vi.fn(),
    onUnderrun: vi.fn(),
    onStallChange: vi.fn(),
    getCurrentPlaybackTime: vi.fn().mockReturnValue(0),
    setSeekOffset: vi.fn(),
    resetStreamEnded: vi.fn(),
    // 2s threshold @ 44100Hz stereo = 176400 samples — matches the auto-start
    // assertions below (buffer >= threshold ⇒ startPlayback).
    getMinBufferSamples: vi.fn().mockReturnValue(176400),
    markStreamEnded: vi.fn(),
    hasStreamEnded: vi.fn().mockReturnValue(false),
    dispose: vi.fn(),
  };
  // `function` form so `new AudioPlaybackEngine()` constructs (see note above, #3933).
  vi.mocked(AudioPlaybackEngine).mockImplementation(function () { return mockEngineInstance as any; });

  // Mock decodeAudioChunkMessage
  vi.mocked(pcmDecoding.decodeAudioChunkMessage).mockReturnValue({
    samples: new Float32Array([0.1, 0.2, 0.3]),
    metadata: {
      chunkIndex: 0,
      chunkCount: 10,
      frameIndex: 0,
      frameCount: 1,
      sampleCount: 3,
      sampleRate: 44100,
      channels: 2,
    },
  });

  // Mock window.AudioContext
  mockAudioContextInstance = {
    sampleRate: 44100,
    close: vi.fn(),
    state: 'running',
  };
  // `function` form so `new AudioContext()` constructs (arrows have no
  // [[Construct]] and throw "is not a constructor", #3933).
  vi.stubGlobal('AudioContext', vi.fn(function () { return mockAudioContextInstance; }));

  // Mock global fetch (used in playEnhanced to load track data)
  vi.stubGlobal(
    'fetch',
    vi.fn().mockResolvedValue({
      ok: true,
      json: () => Promise.resolve({ tracks: [] }),
    })
  );

  // Wire up WebSocket context mock
  vi.mocked(WebSocketContextModule.useWebSocketContext).mockImplementation(() => ({
    isConnected: mockWsConnected,
    connectionStatus: 'connected' as const,
    subscribe: vi.fn((type: string, handler: (msg: any) => void) => {
      handlers[type] = handler;
      const unsub = vi.fn();
      mockUnsubscribers[type] = unsub;
      return unsub;
    }),
    subscribeAll: vi.fn(() => vi.fn()),
    send: mockSend,
    connect: vi.fn(),
    disconnect: vi.fn(),
    // #3581: WebSocketContextValue gained setResumePositionGetter in #3373.
    // Without it here, every test throws "wsContext.setResumePositionGetter
    // is not a function" on mount and the React Scheduler cascades the
    // failure through the rest of the suite.
    setResumePositionGetter: vi.fn(),
    // #3759 / #3763: reissueActiveStreamAs is invoked from
    // useEnhancementControl on toggle/preset/intensity changes, and from
    // useAudioStreamingCore's handleStreamError to auto-resume after a
    // recoverable chunk failure (#4655).
    reissueActiveStreamAs: mockReissueActiveStreamAs,
  }));
}

function fireHandler(type: string, msg: any) {
  act(() => {
    handlers[type]?.(msg);
  });
}

// ============================================================================
// 1. Subscription lifecycle
// ============================================================================

describe('usePlayEnhanced – subscription lifecycle', () => {
  let store: TestStore;

  beforeEach(() => {
    setupMocks();
    store = createTestStore();
  });

  afterEach(() => {
    vi.clearAllMocks();
    vi.unstubAllGlobals();
  });

  it('subscribes to all 5 WebSocket message types on mount', () => {
    renderHook(() => usePlayEnhanced(), { wrapper: makeWrapper(store) });

    expect(Object.keys(handlers)).toEqual(
      expect.arrayContaining(['audio_chunk', 'audio_stream_end', 'audio_stream_error', 'audio_stream_start', 'fingerprint_progress'])
    );
  });

  it('calls all 5 unsubscribers on unmount', () => {
    const { unmount } = renderHook(() => usePlayEnhanced(), {
      wrapper: makeWrapper(store),
    });
    unmount();

    expect(mockUnsubscribers['audio_stream_start']).toHaveBeenCalledOnce();
    expect(mockUnsubscribers['audio_chunk']).toHaveBeenCalledOnce();
    expect(mockUnsubscribers['audio_stream_end']).toHaveBeenCalledOnce();
    expect(mockUnsubscribers['audio_stream_error']).toHaveBeenCalledOnce();
    expect(mockUnsubscribers['fingerprint_progress']).toHaveBeenCalledOnce();
  });

  it('returns isStreaming=false and error=null in initial state', () => {
    const { result } = renderHook(() => usePlayEnhanced(), {
      wrapper: makeWrapper(store),
    });
    expect(result.current.isStreaming).toBe(false);
    expect(result.current.error).toBeNull();
    expect(result.current.isPaused).toBe(false);
    expect(result.current.isSeeking).toBe(false);
    expect(result.current.fingerprintStatus).toBe('idle');
  });

  it('keeps stopPlayback stable across re-renders (#6018)', () => {
    // The inline onCleanupExtra/onDisconnectExtra options gave cleanupStreaming a
    // new identity each render, which rebuilt stopPlayback, handleNext/Previous
    // and the whole playback-controls context value with it.
    const { result, rerender } = renderHook(() => usePlayEnhanced(), {
      wrapper: makeWrapper(store),
    });
    const first = result.current;

    rerender();
    rerender();

    expect(result.current.stopPlayback).toBe(first.stopPlayback);
  });
});

// ============================================================================
// 2. audio_stream_start handler
// ============================================================================

describe('usePlayEnhanced – audio_stream_start', () => {
  let store: TestStore;

  beforeEach(() => {
    setupMocks();
    store = createTestStore();
    renderHook(() => usePlayEnhanced(), { wrapper: makeWrapper(store) });
  });

  afterEach(() => {
    vi.clearAllMocks();
    vi.unstubAllGlobals();
  });

  it('creates and initializes PCMStreamBuffer with correct sample rate and channels', () => {
    fireHandler('audio_stream_start', makeStreamStartMsg());

    expect(vi.mocked(PCMStreamBuffer)).toHaveBeenCalledOnce();
    expect(mockBufferInstance.initialize).toHaveBeenCalledWith(44100, 2);
  });

  it('creates AudioContext with stream sample rate', () => {
    fireHandler('audio_stream_start', makeStreamStartMsg({ sample_rate: 48000 }));

    expect(vi.mocked(window.AudioContext)).toHaveBeenCalledWith({ sampleRate: 48000 });
  });

  it('creates AudioPlaybackEngine with AudioContext and buffer', () => {
    fireHandler('audio_stream_start', makeStreamStartMsg());

    expect(vi.mocked(AudioPlaybackEngine)).toHaveBeenCalledOnce();
    const [ctxArg, bufArg] = vi.mocked(AudioPlaybackEngine).mock.calls[0];
    expect(ctxArg).toBe(mockAudioContextInstance);
    expect(bufArg).toBe(mockBufferInstance);
  });

  it('seeds a new engine with the Redux volume converted to gain (#5607)', () => {
    store.dispatch(setVolumeAction(30));
    mockEngineInstance.setVolume.mockClear();

    fireHandler('audio_stream_start', makeStreamStartMsg());

    // 30 (0-100 Redux) → 0.3 engine gain, not the constructor's 1.0 default.
    expect(mockEngineInstance.setVolume).toHaveBeenCalledWith(0.3);
  });

  it('seeds a new engine at gain 0 while muted (#5607)', () => {
    store.dispatch(setMutedAction(true));
    mockEngineInstance.setVolume.mockClear();

    fireHandler('audio_stream_start', makeStreamStartMsg());

    expect(mockEngineInstance.setVolume).toHaveBeenCalledWith(0);
  });

  it('re-applies the gain to the current engine when Redux volume changes (#5607)', () => {
    fireHandler('audio_stream_start', makeStreamStartMsg());
    mockEngineInstance.setVolume.mockClear();

    act(() => {
      store.dispatch(setVolumeAction(50));
    });

    // Covers WS-sourced volume (volume_changed / player_state.volume): they
    // dispatch to Redux only, and this re-apply is what reaches the engine.
    expect(mockEngineInstance.setVolume).toHaveBeenCalledWith(0.5);
  });

  it('dispatches startStreaming with correct track_id and total_chunks', () => {
    fireHandler('audio_stream_start', makeStreamStartMsg({ track_id: 7, total_chunks: 20 }));

    const streamingState = store.getState().player.streaming.enhanced;
    expect(streamingState.trackId).toBe(7);
    expect(streamingState.totalChunks).toBe(20);
  });

  it('accepts normal stream starts in the shared playback session (#4812)', () => {
    fireHandler('audio_stream_start', makeStreamStartMsg({ stream_type: 'normal' }));

    expect(vi.mocked(PCMStreamBuffer)).toHaveBeenCalledOnce();
    expect(store.getState().player.streaming.enhanced.state).toBe('buffering');
  });

  it('passes through when stream_type is absent (no filter applied)', () => {
    const msg = makeStreamStartMsg();
    delete (msg.data as any).stream_type;
    fireHandler('audio_stream_start', msg);

    expect(vi.mocked(PCMStreamBuffer)).toHaveBeenCalledOnce();
  });

  it('clears isSeeking when handling a seek stream_start', async () => {
    // First trigger a seek to set isSeeking=true
    const { result } = renderHook(() => usePlayEnhanced(), {
      wrapper: makeWrapper(store),
    });

    // Seed currentTrackInfo via a playEnhanced call, then verify seekTo sets isSeeking
    // Simulate: seekTo sets isSeeking=true, then stream_start with is_seek=true clears it
    act(() => {
      handlers['audio_stream_start']?.(makeStreamStartMsg({ is_seek: true }));
    });

    await waitFor(() => {
      expect(result.current.isSeeking).toBe(false);
    });
  });

  it('processes pending chunks queued before stream_start', () => {
    // Chunk arrives before stream_start → gets queued (buffer.append not called)
    fireHandler('audio_chunk', makeChunkMsg({ chunk_index: 0 }));
    expect(mockBufferInstance.append).not.toHaveBeenCalled();

    // Now stream_start arrives → pending chunk is processed
    fireHandler('audio_stream_start', makeStreamStartMsg());
    expect(mockBufferInstance.append).toHaveBeenCalledOnce();
  });

  it('auto-starts playback when buffer already meets threshold on stream_start', () => {
    // Simulate 2+ seconds already buffered: sampleRate * channels * 2 = 176400
    mockBufferInstance.getAvailableSamples.mockReturnValue(176400);

    fireHandler('audio_stream_start', makeStreamStartMsg());

    expect(mockEngineInstance.startPlayback).toHaveBeenCalledOnce();
  });

  it('dispatches setStreamingError when stream initialization fails', () => {
    vi.mocked(PCMStreamBuffer).mockImplementation(() => {
      throw new Error('AudioContext denied');
    });

    fireHandler('audio_stream_start', makeStreamStartMsg());

    expect(store.getState().player.streaming.enhanced.state).toBe('error');
    expect(store.getState().player.streaming.enhanced.error).toContain('Failed to initialize streaming');
  });
});

// ============================================================================
// 3. audio_chunk handler
// ============================================================================

describe('usePlayEnhanced – audio_chunk', () => {
  let store: TestStore;

  beforeEach(() => {
    setupMocks();
    store = createTestStore();
    renderHook(() => usePlayEnhanced(), { wrapper: makeWrapper(store) });
    // Initialize the stream so chunks are processed normally
    fireHandler('audio_stream_start', makeStreamStartMsg());
    vi.mocked(AudioPlaybackEngine).mockClear();
    vi.mocked(PCMStreamBuffer).mockClear();
  });

  afterEach(() => {
    vi.clearAllMocks();
    vi.unstubAllGlobals();
  });

  it('queues chunk when stream not yet initialized', () => {
    // Tear down and re-mount with a fresh store (no stream_start fired)
    setupMocks();
    const freshStore = createTestStore();
    renderHook(() => usePlayEnhanced(), { wrapper: makeWrapper(freshStore) });

    fireHandler('audio_chunk', makeChunkMsg());

    // decodeAudioChunkMessage should NOT be called (chunk was queued, not processed)
    expect(pcmDecoding.decodeAudioChunkMessage).not.toHaveBeenCalled();
    expect(mockBufferInstance.append).not.toHaveBeenCalled();
  });

  it('decodes and appends samples to buffer', () => {
    fireHandler('audio_chunk', makeChunkMsg({ chunk_index: 0 }));

    expect(pcmDecoding.decodeAudioChunkMessage).toHaveBeenCalledOnce();
    expect(mockBufferInstance.append).toHaveBeenCalledOnce();
    const [samples, ...extraArgs] = mockBufferInstance.append.mock.calls[0];
    expect(samples).toBeInstanceOf(Float32Array);
    // #4642: append() takes samples only — no crossfadeSamples argument.
    expect(extraArgs).toEqual([]);
  });

  it('dispatches updateStreamingProgress with correct counts', () => {
    mockBufferInstance.getAvailableSamples.mockReturnValue(1000);

    fireHandler('audio_chunk', makeChunkMsg({ chunk_index: 0 }));

    const streamingState = store.getState().player.streaming.enhanced;
    expect(streamingState.processedChunks).toBe(1);
    expect(streamingState.bufferedSamples).toBe(1000);
    expect(streamingState.progress).toBeGreaterThan(0);
  });

  it('auto-starts engine when buffer reaches 2-second threshold', () => {
    // sampleRate=44100, channels=2, 2s = 176400 samples
    mockBufferInstance.getAvailableSamples.mockReturnValue(176400);
    mockEngineInstance.isPlaying.mockReturnValue(false);

    fireHandler('audio_chunk', makeChunkMsg());

    expect(mockEngineInstance.startPlayback).toHaveBeenCalledOnce();
  });

  it('does NOT auto-start engine when already playing', () => {
    mockBufferInstance.getAvailableSamples.mockReturnValue(176400);
    mockEngineInstance.isPlaying.mockReturnValue(true); // already playing

    fireHandler('audio_chunk', makeChunkMsg());

    expect(mockEngineInstance.startPlayback).not.toHaveBeenCalled();
  });

  it('does NOT auto-start engine when buffer below threshold', () => {
    mockBufferInstance.getAvailableSamples.mockReturnValue(100); // far below 176400
    mockEngineInstance.isPlaying.mockReturnValue(false);

    fireHandler('audio_chunk', makeChunkMsg());

    expect(mockEngineInstance.startPlayback).not.toHaveBeenCalled();
  });

  it('accepts normal chunks in the shared playback session (#4812)', () => {
    fireHandler('audio_chunk', makeChunkMsg({ stream_type: 'normal' }));

    expect(pcmDecoding.decodeAudioChunkMessage).toHaveBeenCalledOnce();
    expect(mockBufferInstance.append).toHaveBeenCalledOnce();
  });

  it('resets buffer on out-of-sequence chunk', () => {
    // First fire two chunks in order to advance lastReceivedChunkIndex to 5
    fireHandler('audio_chunk', makeChunkMsg({ chunk_index: 5 }));
    fireHandler('audio_chunk', makeChunkMsg({ chunk_index: 6 }));
    mockBufferInstance.reset.mockClear();

    // Now fire chunk_index 0 → detected as out-of-sequence (0 < 6 - 1)
    fireHandler('audio_chunk', makeChunkMsg({ chunk_index: 0 }));

    expect(mockBufferInstance.reset).toHaveBeenCalledOnce();
  });

  it('dispatches setStreamingError when decode fails', () => {
    vi.mocked(pcmDecoding.decodeAudioChunkMessage).mockImplementation(() => {
      throw new Error('Bad base64');
    });

    fireHandler('audio_chunk', makeChunkMsg());

    expect(store.getState().player.streaming.enhanced.state).toBe('error');
    expect(store.getState().player.streaming.enhanced.error).toContain('Failed to process audio chunk');
  });
});

// ============================================================================
// 4. audio_stream_end handler
// ============================================================================

describe('usePlayEnhanced – audio_stream_end', () => {
  let store: TestStore;

  beforeEach(() => {
    setupMocks();
    store = createTestStore();
    renderHook(() => usePlayEnhanced(), { wrapper: makeWrapper(store) });
    fireHandler('audio_stream_start', makeStreamStartMsg());
  });

  afterEach(() => {
    vi.clearAllMocks();
    vi.unstubAllGlobals();
  });

  it('dispatches completeStreaming when stream ends', () => {
    fireHandler('audio_stream_end', makeStreamEndMsg());

    expect(store.getState().player.streaming.enhanced.state).toBe('complete');
    expect(store.getState().player.streaming.enhanced.progress).toBe(100);
  });

  it('accepts normal stream completion in the shared playback session (#4812)', () => {
    fireHandler('audio_stream_end', makeStreamEndMsg({ stream_type: 'normal' }));

    expect(store.getState().player.streaming.enhanced.state).toBe('complete');
  });

  it('passes through when stream_type is absent', () => {
    const msg = makeStreamEndMsg();
    delete (msg.data as any).stream_type;
    fireHandler('audio_stream_end', msg);

    expect(store.getState().player.streaming.enhanced.state).toBe('complete');
  });
});

// ============================================================================
// 5. audio_stream_error handler
// ============================================================================

describe('usePlayEnhanced – audio_stream_error', () => {
  let store: TestStore;

  beforeEach(() => {
    setupMocks();
    store = createTestStore();
    renderHook(() => usePlayEnhanced(), { wrapper: makeWrapper(store) });
    fireHandler('audio_stream_start', makeStreamStartMsg());
  });

  afterEach(() => {
    vi.clearAllMocks();
    vi.unstubAllGlobals();
  });

  it('dispatches setStreamingError with error message and code', () => {
    fireHandler('audio_stream_error', makeStreamErrorMsg({ error: 'Encode failed', code: 'ENC_ERR' }));

    const streamingState = store.getState().player.streaming.enhanced;
    expect(streamingState.state).toBe('error');
    expect(streamingState.error).toContain('Encode failed');
    expect(streamingState.error).toContain('ENC_ERR');
  });

  it('clears streaming resources after error', () => {
    // After error, buffer/engine refs are nulled (cleanupStreaming called)
    // We verify by checking that a subsequent chunk is treated as pre-init (queued)
    fireHandler('audio_stream_error', makeStreamErrorMsg());
    vi.mocked(pcmDecoding.decodeAudioChunkMessage).mockClear();

    fireHandler('audio_chunk', makeChunkMsg());
    // Should be queued, not decoded
    expect(pcmDecoding.decodeAudioChunkMessage).not.toHaveBeenCalled();
  });

  it('accepts normal stream errors in the shared playback session (#4812)', () => {
    fireHandler('audio_stream_error', makeStreamErrorMsg({ stream_type: 'normal' }));

    expect(store.getState().player.streaming.enhanced.state).toBe('error');
  });

  // ==========================================================================
  // recovery_position auto-resume (#4655)
  // ==========================================================================

  it('auto-resumes from recovery_position when the backend names one', () => {
    fireHandler('audio_stream_error', makeStreamErrorMsg({ recovery_position: 42.5 }));

    expect(mockReissueActiveStreamAs).toHaveBeenCalledWith('play_enhanced', {}, 42.5);
  });

  it('re-issues as play_normal for a normal-stream recovery', () => {
    fireHandler(
      'audio_stream_error',
      makeStreamErrorMsg({ stream_type: 'normal', recovery_position: 10.0 })
    );

    expect(mockReissueActiveStreamAs).toHaveBeenCalledWith('play_normal', {}, 10.0);
  });

  it('does NOT attempt a reissue when recovery_position is absent — same as before #4655', () => {
    fireHandler('audio_stream_error', makeStreamErrorMsg());

    expect(mockReissueActiveStreamAs).not.toHaveBeenCalled();
    // Existing teardown behaviour is unchanged.
    expect(mockBufferInstance.dispose).toHaveBeenCalled();
    expect(mockEngineInstance.dispose).toHaveBeenCalled();
  });

  it('bounds retry: does not re-attempt at the same (track, recovery_position) pair', () => {
    fireHandler('audio_stream_error', makeStreamErrorMsg({ recovery_position: 5.0 }));
    expect(mockReissueActiveStreamAs).toHaveBeenCalledTimes(1);

    // The exact same recovery point fails again (e.g. the reissued stream
    // hits the identical unrecoverable error) — must not loop.
    fireHandler('audio_stream_error', makeStreamErrorMsg({ recovery_position: 5.0 }));
    expect(mockReissueActiveStreamAs).toHaveBeenCalledTimes(1);
  });

  it('allows a retry at a DIFFERENT recovery_position for the same track', () => {
    fireHandler('audio_stream_error', makeStreamErrorMsg({ recovery_position: 5.0 }));
    fireHandler('audio_stream_error', makeStreamErrorMsg({ recovery_position: 9.0 }));

    expect(mockReissueActiveStreamAs).toHaveBeenCalledTimes(2);
    expect(mockReissueActiveStreamAs).toHaveBeenNthCalledWith(2, 'play_enhanced', {}, 9.0);
  });
});

describe('usePlayEnhanced – recovery guard is per play, not per session (#6585)', () => {
  let store: TestStore;

  beforeEach(() => {
    setupMocks();
    store = createTestStore();
  });

  afterEach(() => {
    vi.clearAllMocks();
    vi.unstubAllGlobals();
  });

  async function playTrackOne() {
    const { result } = renderHook(() => usePlayEnhanced(), { wrapper: makeWrapper(store) });
    await act(async () => {
      await result.current.playEnhanced(1, 'adaptive', 1);
    });
    fireHandler('audio_stream_start', makeStreamStartMsg({ track_id: 1 }));
    return result;
  }

  it('replaying the track earns a fresh recovery at the same failing position', async () => {
    const result = await playTrackOne();
    fireHandler('audio_stream_error', makeStreamErrorMsg({ recovery_position: 5.0 }));
    expect(mockReissueActiveStreamAs).toHaveBeenCalledTimes(1);

    await act(async () => {
      await result.current.playEnhanced(1, 'adaptive', 1);
    });
    fireHandler('audio_stream_start', makeStreamStartMsg({ track_id: 1 }));
    fireHandler('audio_stream_error', makeStreamErrorMsg({ recovery_position: 5.0 }));

    expect(mockReissueActiveStreamAs).toHaveBeenCalledTimes(2);
  });

  it('a seek earns a fresh recovery too', async () => {
    const result = await playTrackOne();
    fireHandler('audio_stream_error', makeStreamErrorMsg({ recovery_position: 5.0 }));

    act(() => {
      result.current.seekTo(1);
    });
    fireHandler('audio_stream_start', makeStreamStartMsg({ track_id: 1, is_seek: true, seek_position: 1 }));
    fireHandler('audio_stream_error', makeStreamErrorMsg({ recovery_position: 5.0 }));

    expect(mockReissueActiveStreamAs).toHaveBeenCalledTimes(2);
  });

  it('within one play, the same failing position is still terminal after one attempt', async () => {
    await playTrackOne();
    fireHandler('audio_stream_error', makeStreamErrorMsg({ recovery_position: 5.0 }));
    fireHandler('audio_stream_start', makeStreamStartMsg({ track_id: 1, is_seek: true, seek_position: 5 }));
    fireHandler('audio_stream_error', makeStreamErrorMsg({ recovery_position: 5.0 }));

    expect(mockReissueActiveStreamAs).toHaveBeenCalledTimes(1);
  });
});

// ============================================================================
// 5b. Streaming resource disposal (#4147, #4869)
// ============================================================================

describe('usePlayEnhanced – streaming resource disposal (#4147, #4869)', () => {
  let store: TestStore;

  beforeEach(() => {
    setupMocks();
    store = createTestStore();
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.clearAllMocks();
  });

  it('disposes the buffer and engine on unmount (not just nulls the refs)', () => {
    const { unmount } = renderHook(() => usePlayEnhanced(), { wrapper: makeWrapper(store) });
    fireHandler('audio_stream_start', makeStreamStartMsg());
    expect(mockBufferInstance.dispose).not.toHaveBeenCalled();
    expect(mockEngineInstance.dispose).not.toHaveBeenCalled();

    unmount();
    expect(mockBufferInstance.dispose).toHaveBeenCalled();
    expect(mockEngineInstance.dispose).toHaveBeenCalled();
  });

  it('disposes the buffer and engine when cleanupStreaming runs (stream_error)', () => {
    renderHook(() => usePlayEnhanced(), { wrapper: makeWrapper(store) });
    fireHandler('audio_stream_start', makeStreamStartMsg());

    fireHandler('audio_stream_error', makeStreamErrorMsg());
    expect(mockBufferInstance.dispose).toHaveBeenCalled();
    expect(mockEngineInstance.dispose).toHaveBeenCalled();
  });

  it('disposes the engine when the stream-start watchdog cleans up', async () => {
    vi.useFakeTimers();
    vi.spyOn(console, 'error').mockImplementation(() => {});
    const stableWsContext = vi.mocked(WebSocketContextModule.useWebSocketContext)();
    vi.mocked(WebSocketContextModule.useWebSocketContext).mockReturnValue(stableWsContext);
    const { result } = renderHook(() => usePlayEnhanced(), { wrapper: makeWrapper(store) });
    fireHandler('audio_stream_start', makeStreamStartMsg());
    mockEngineInstance.dispose.mockClear();

    await act(async () => {
      await result.current.playEnhanced(99, 'adaptive', 1);
    });
    expect(mockEngineInstance.dispose).not.toHaveBeenCalled();

    act(() => {
      vi.advanceTimersByTime(STREAM_START_WATCHDOG_MS + 1);
    });
    expect(mockEngineInstance.dispose).toHaveBeenCalledOnce();
  });

  it('disposes the previous buffer and engine before a new stream replaces them', () => {
    renderHook(() => usePlayEnhanced(), { wrapper: makeWrapper(store) });
    fireHandler('audio_stream_start', makeStreamStartMsg());
    mockBufferInstance.dispose.mockClear();
    mockEngineInstance.dispose.mockClear();

    // A fresh (non-seek) stream_start must release the prior buffer.
    fireHandler('audio_stream_start', makeStreamStartMsg({ track_id: 99 }));
    expect(mockBufferInstance.dispose).toHaveBeenCalled();
    expect(mockEngineInstance.dispose).toHaveBeenCalled();
  });
});

// ============================================================================
// 6. fingerprint_progress handler
// ============================================================================

describe('usePlayEnhanced – fingerprint_progress', () => {
  let store: TestStore;

  beforeEach(() => {
    setupMocks();
    store = createTestStore();
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.clearAllMocks();
    vi.unstubAllGlobals();
    vi.useRealTimers();
  });

  it('sets fingerprintStatus and fingerprintMessage from message', async () => {
    const { result } = renderHook(() => usePlayEnhanced(), {
      wrapper: makeWrapper(store),
    });

    act(() => {
      handlers['fingerprint_progress']?.({
        data: { status: 'queued', message: 'Computing fingerprint…' },
      });
    });

    expect(result.current.fingerprintStatus).toBe('queued');
    expect(result.current.fingerprintMessage).toBe('Computing fingerprint…');
  });

  it('auto-clears a cached fingerprint after 2 seconds', async () => {
    const { result } = renderHook(() => usePlayEnhanced(), {
      wrapper: makeWrapper(store),
    });

    act(() => {
      handlers['fingerprint_progress']?.({
        data: { status: 'cached', message: 'Done!' },
      });
    });

    expect(result.current.fingerprintStatus).toBe('cached');

    act(() => {
      vi.advanceTimersByTime(2001);
    });

    expect(result.current.fingerprintStatus).toBe('idle');
    expect(result.current.fingerprintMessage).toBeNull();
  });

  it('shows a failure before clearing it after two seconds', async () => {
    const { result } = renderHook(() => usePlayEnhanced(), {
      wrapper: makeWrapper(store),
    });

    act(() => {
      handlers['fingerprint_progress']?.({
        data: { status: 'failed', message: 'Analysis failed' },
      });
    });

    expect(result.current.fingerprintStatus).toBe('failed');
    expect(result.current.fingerprintMessage).toBe('Analysis failed');
    act(() => { vi.advanceTimersByTime(2001); });
    expect(result.current.fingerprintStatus).toBe('idle');
    expect(result.current.fingerprintMessage).toBeNull();
  });

  it('handles missing data fields gracefully', async () => {
    const { result } = renderHook(() => usePlayEnhanced(), {
      wrapper: makeWrapper(store),
    });

    act(() => {
      handlers['fingerprint_progress']?.({ data: {} });
    });

    expect(result.current.fingerprintStatus).toBe('idle');
    expect(result.current.fingerprintMessage).toBeNull();
  });
});

// ============================================================================
// 7. seekTo
// ============================================================================

describe('usePlayEnhanced – seekTo', () => {
  let store: TestStore;

  async function setupWithStream(startOverrides: Record<string, any> = {}) {
    store = createTestStore();
    const { result } = renderHook(() => usePlayEnhanced(), {
      wrapper: makeWrapper(store),
    });

    // Call playEnhanced to set currentTrackInfo
    await act(async () => {
      await result.current.playEnhanced(42, 'adaptive', 0.8);
    });

    // Simulate stream_start so buffer/engine refs are populated
    fireHandler('audio_stream_start', makeStreamStartMsg({ track_id: 42, stream_type: 'enhanced', ...startOverrides }));

    return result;
  }

  beforeEach(() => {
    setupMocks();
  });

  afterEach(() => {
    vi.clearAllMocks();
    vi.unstubAllGlobals();
  });

  it('stops the engine and clears the streamEnded latch when a re-issue opens a new epoch (#5862)', async () => {
    await setupWithStream({ stream_epoch: 5 });
    const engine = vi.mocked(AudioPlaybackEngine).mock.results[
      vi.mocked(AudioPlaybackEngine).mock.results.length - 1
    ].value as typeof mockEngineInstance;
    engine.stopPlayback.mockClear();

    // The previous stream ended (latching streamEnded), then an enhancement
    // re-issue / reconnect opens a NEW stream from the playhead.
    fireHandler('audio_stream_end', makeStreamEndMsg({ reason: 'completed', track_id: 42 }));
    expect(engine.markStreamEnded).toHaveBeenCalled();

    act(() => {
      fireHandler('audio_stream_start', makeStreamStartMsg({
        track_id: 42, is_seek: true, seek_position: 10, stream_epoch: 99,
      }));
    });

    // The superseded buffer is discarded INCLUDING the worklet queue (the
    // engine is stopped), and the latch from the old stream's end is cleared
    // so low-water hysteresis works for the rest of the track.
    expect(engine.stopPlayback).toHaveBeenCalledTimes(1);
    expect(engine.resetStreamEnded).toHaveBeenCalled();
    expect(engine.setSeekOffset).toHaveBeenCalledWith(10); // clock re-armed at the resume position
  });

  it('a reconnect-resume after a backend restart replaces the buffer even when the epoch repeats (#6590)', async () => {
    store = createTestStore();
    const { result, rerender } = renderHook(() => usePlayEnhanced(), { wrapper: makeWrapper(store) });
    await act(async () => {
      await result.current.playEnhanced(42, 'adaptive', 0.8);
    });
    fireHandler('audio_stream_start', makeStreamStartMsg({ track_id: 42, stream_epoch: 1 }));
    const engine = vi.mocked(AudioPlaybackEngine).mock.results[
      vi.mocked(AudioPlaybackEngine).mock.results.length - 1
    ].value as typeof mockEngineInstance;
    engine.stopPlayback.mockClear();
    mockBufferInstance.reset.mockClear();

    // The backend restarts: the socket drops and comes back, and its epoch count starts over.
    mockWsConnected = false;
    act(() => { rerender(); });
    mockWsConnected = true;
    act(() => { rerender(); });
    act(() => {
      fireHandler('audio_stream_start', makeStreamStartMsg({
        track_id: 42, is_seek: true, seek_position: 10, stream_epoch: 1,
      }));
    });

    // Old content discarded and the engine stopped (tracker reset) BEFORE the offset is re-armed,
    // so the clock is the resume position rather than resume position + time already played.
    expect(engine.stopPlayback).toHaveBeenCalledTimes(1);
    expect(mockBufferInstance.reset).toHaveBeenCalled();
    expect(engine.stopPlayback.mock.invocationCallOrder[0])
      .toBeLessThan(Math.max(...engine.setSeekOffset.mock.invocationCallOrder));
    expect(engine.setSeekOffset).toHaveBeenLastCalledWith(10);
  });

  it('applies the backend seek_position to the playback clock on the resume path (#5860)', async () => {
    const result = await setupWithStream();
    const engine = vi.mocked(AudioPlaybackEngine).mock.results[
      vi.mocked(AudioPlaybackEngine).mock.results.length - 1
    ].value as typeof mockEngineInstance;

    act(() => {
      result.current.seekTo(60);
    });
    // seekTo stopped the engine (which resets the tracker, old offset gone).
    expect(engine.stopPlayback).toHaveBeenCalled();

    act(() => {
      fireHandler('audio_stream_start', makeStreamStartMsg({
        track_id: 42, is_seek: true, seek_position: 60, stream_epoch: 7,
      }));
    });

    // The ack's seek_position is re-armed on the clock: without this the
    // position restarted at ~0 after every seek (#5860).
    expect(engine.setSeekOffset).toHaveBeenCalledWith(60);
    expect(result.current.isSeeking).toBe(false);
  });

  it('sets isSeeking to true', async () => {
    const result = await setupWithStream();

    act(() => {
      result.current.seekTo(60);
    });

    expect(result.current.isSeeking).toBe(true);
  });

  it('stops the playback engine', async () => {
    const result = await setupWithStream();
    mockEngineInstance.stopPlayback.mockClear();

    act(() => {
      result.current.seekTo(60);
    });

    expect(mockEngineInstance.stopPlayback).toHaveBeenCalledOnce();
  });

  it('resets the PCM buffer', async () => {
    const result = await setupWithStream();
    mockBufferInstance.reset.mockClear();

    act(() => {
      result.current.seekTo(60);
    });

    expect(mockBufferInstance.reset).toHaveBeenCalledOnce();
  });

  it('sends seek message to WebSocket with correct position', async () => {
    const result = await setupWithStream();
    mockSend.mockClear();

    act(() => {
      result.current.seekTo(90.5);
    });

    expect(mockSend).toHaveBeenCalledWith({
      type: 'seek',
      data: expect.objectContaining({
        track_id: 42,
        position: 90.5,
      }),
    });
    // #5604: preset/intensity are deliberately omitted — the backend resolves
    // them from the connection's active stream settings (kept current by the
    // live-change reissue path), not from the stale play-time snapshot.
    const seekFrame = mockSend.mock.calls.find(
      (call) => (call[0] as { type: string }).type === 'seek'
    );
    const seekData = (seekFrame?.[0] as { data: Record<string, unknown> }).data;
    expect(seekData).not.toHaveProperty('preset');
    expect(seekData).not.toHaveProperty('intensity');
  });

  it('does nothing when no track info is available', () => {
    // Fresh setup without calling playEnhanced → no currentTrackInfo
    store = createTestStore();
    const { result } = renderHook(() => usePlayEnhanced(), {
      wrapper: makeWrapper(store),
    });

    act(() => {
      result.current.seekTo(30);
    });

    expect(mockSend).not.toHaveBeenCalled();
    expect(result.current.isSeeking).toBe(false);
  });

  it('does nothing when WebSocket is disconnected', async () => {
    // Set WS as disconnected
    mockWsConnected = false;
    vi.mocked(WebSocketContextModule.useWebSocketContext).mockImplementation(() => ({
      isConnected: false,
      connectionStatus: 'disconnected' as const,
      subscribe: vi.fn((type, handler) => {
        handlers[type] = handler;
        const unsub = vi.fn();
        mockUnsubscribers[type] = unsub;
        return unsub;
      }),
      subscribeAll: vi.fn(() => vi.fn()),
      send: mockSend,
      connect: vi.fn(),
      disconnect: vi.fn(),
      setResumePositionGetter: vi.fn(),
      reissueActiveStreamAs: vi.fn(() => false),
    }));

    store = createTestStore();
    const { result } = renderHook(() => usePlayEnhanced(), {
      wrapper: makeWrapper(store),
    });

    // Manually set track info by re-running playEnhanced (will throw for WS disconnected)
    // We test seekTo guard directly by poking via playEnhanced first in connected state,
    // but this test verifies the disconnected path:
    act(() => {
      result.current.seekTo(30);
    });

    expect(mockSend).not.toHaveBeenCalled();
  });
});

// ============================================================================
// 8. stopPlayback / pausePlayback / resumePlayback / setVolume
// ============================================================================

describe('usePlayEnhanced – playback controls', () => {
  let store: TestStore;

  beforeEach(() => {
    setupMocks();
    store = createTestStore();
    renderHook(() => usePlayEnhanced(), { wrapper: makeWrapper(store) });
    fireHandler('audio_stream_start', makeStreamStartMsg());
  });

  afterEach(() => {
    vi.clearAllMocks();
    vi.unstubAllGlobals();
  });

  it('stopPlayback: stops engine and dispatches resetStreaming', async () => {
    // Use the same store that the hook is wrapped with
    const testStore = createTestStore();
    const { result } = renderHook(() => usePlayEnhanced(), {
      wrapper: makeWrapper(testStore),
    });
    fireHandler('audio_stream_start', makeStreamStartMsg());
    mockEngineInstance.stopPlayback.mockClear();

    act(() => {
      result.current.stopPlayback();
    });

    expect(mockEngineInstance.stopPlayback).toHaveBeenCalledOnce();
    expect(mockEngineInstance.dispose).toHaveBeenCalledOnce();
    await waitFor(() =>
      expect(testStore.getState().player.streaming.enhanced.state).toBe('idle')
    );
  });

  it('pausePlayback: calls engine.pausePlayback', () => {
    // The Redux isPlaying=false effect auto-calls pausePlayback when engine exists.
    // Clear the mock after stream_start so we only count the explicit call.
    const { result } = renderHook(() => usePlayEnhanced(), {
      wrapper: makeWrapper(createTestStore()),
    });
    fireHandler('audio_stream_start', makeStreamStartMsg());
    mockEngineInstance.pausePlayback.mockClear();

    act(() => {
      result.current.pausePlayback();
    });

    // Called at least once: explicit call + Redux isPlaying=false effect may add more
    expect(mockEngineInstance.pausePlayback).toHaveBeenCalled();
  });

  it('resumePlayback: calls engine.resumePlayback', () => {
    // Same effect caveat applies — just verify the engine method was invoked.
    const { result } = renderHook(() => usePlayEnhanced(), {
      wrapper: makeWrapper(createTestStore()),
    });
    fireHandler('audio_stream_start', makeStreamStartMsg());
    mockEngineInstance.resumePlayback.mockClear();

    act(() => {
      result.current.resumePlayback();
    });

    expect(mockEngineInstance.resumePlayback).toHaveBeenCalledOnce();
  });

  it('setVolume: forwards clamped volume to engine', () => {
    const { result } = renderHook(() => usePlayEnhanced(), {
      wrapper: makeWrapper(createTestStore()),
    });
    fireHandler('audio_stream_start', makeStreamStartMsg());

    act(() => {
      result.current.setVolume(0.7);
    });

    expect(mockEngineInstance.setVolume).toHaveBeenCalledWith(0.7);
  });
});

// ============================================================================
// 8b. A user pause survives a seek (#5459)
// ============================================================================

describe('usePlayEnhanced – pause survives a seek (#5459)', () => {
  let store: TestStore;

  async function playingStream() {
    store = createTestStore();
    const { result } = renderHook(() => usePlayEnhanced(), { wrapper: makeWrapper(store) });
    await act(async () => {
      await result.current.playEnhanced(42, 'adaptive', 0.8);
    });
    fireHandler('audio_stream_start', makeStreamStartMsg({ track_id: 42 }));
    return result;
  }

  function seekStreamBuffered() {
    fireHandler(
      'audio_stream_start',
      makeStreamStartMsg({ track_id: 42, is_seek: true, seek_position: 60 })
    );
    mockEngineInstance.startPlayback.mockClear();
    mockBufferInstance.getAvailableSamples.mockReturnValue(176400); // meets the start threshold
    mockEngineInstance.isPlaying.mockReturnValue(false);
    fireHandler('audio_chunk', makeChunkMsg({ chunk_index: 4 }));
  }

  beforeEach(() => {
    setupMocks();
  });

  afterEach(() => {
    vi.clearAllMocks();
    vi.unstubAllGlobals();
  });

  it('a seek made while paused does not start playback once the new stream buffers', async () => {
    const result = await playingStream();
    act(() => { result.current.pausePlayback(); });
    act(() => { result.current.seekTo(60); });

    seekStreamBuffered();

    expect(mockEngineInstance.startPlayback).not.toHaveBeenCalled();
    expect(result.current.isPaused).toBe(true);
  });

  it('pressing play afterwards starts the held stream', async () => {
    const result = await playingStream();
    act(() => { result.current.pausePlayback(); });
    act(() => { result.current.seekTo(60); });
    seekStreamBuffered();

    act(() => { result.current.resumePlayback(); });

    expect(mockEngineInstance.startPlayback).toHaveBeenCalledOnce();
    expect(result.current.isPaused).toBe(false);
  });

  it('a seek made while playing still auto-starts', async () => {
    const result = await playingStream();
    act(() => { result.current.seekTo(60); });

    seekStreamBuffered();

    expect(mockEngineInstance.startPlayback).toHaveBeenCalledOnce();
  });

  it('a chunk landing while paused mid-stream does not restart playback', async () => {
    const result = await playingStream();
    act(() => { result.current.pausePlayback(); });
    mockEngineInstance.startPlayback.mockClear();
    mockBufferInstance.getAvailableSamples.mockReturnValue(176400);

    fireHandler('audio_chunk', makeChunkMsg());

    expect(mockEngineInstance.startPlayback).not.toHaveBeenCalled();
  });

  it('choosing another track releases the pause', async () => {
    const result = await playingStream();
    act(() => { result.current.pausePlayback(); });
    await act(async () => {
      await result.current.playEnhanced(43, 'adaptive', 0.8);
    });
    fireHandler('audio_stream_start', makeStreamStartMsg({ track_id: 43 }));
    mockEngineInstance.startPlayback.mockClear();
    mockBufferInstance.getAvailableSamples.mockReturnValue(176400);

    fireHandler('audio_chunk', makeChunkMsg());

    expect(mockEngineInstance.startPlayback).toHaveBeenCalledOnce();
  });
});

// ============================================================================
// 8c. audio_stream_end reason (#5462)
// ============================================================================

describe('usePlayEnhanced – audio_stream_end reason (#5462)', () => {
  let store: TestStore;

  beforeEach(() => {
    setupMocks();
    store = createTestStore();
    renderHook(() => usePlayEnhanced(), { wrapper: makeWrapper(store) });
    fireHandler('audio_stream_start', makeStreamStartMsg());
  });

  afterEach(() => {
    vi.clearAllMocks();
    vi.unstubAllGlobals();
  });

  it('a stopped stream is not reported as a completed track', () => {
    fireHandler('audio_stream_end', makeStreamEndMsg({ reason: 'stopped' }));

    const streaming = store.getState().player.streaming.enhanced;
    expect(streaming.state).not.toBe('complete'); // the auto-advance trigger
    expect(streaming.progress).not.toBe(100);
    // A superseded stream's engine is replaced or reset; it must not be marked ended.
    expect(mockEngineInstance.markStreamEnded).not.toHaveBeenCalled();
  });

  it('an errored stream ends in error, not complete', () => {
    fireHandler('audio_stream_end', makeStreamEndMsg({ reason: 'errored' }));

    const streaming = store.getState().player.streaming.enhanced;
    expect(streaming.state).toBe('error');
    expect(streaming.progress).not.toBe(100);
    expect(streaming.error).toContain('gaps');
    // It still delivered everything it will, so the engine plays the tail out.
    expect(mockEngineInstance.markStreamEnded).toHaveBeenCalledOnce();
  });

  it('a completed stream is complete', () => {
    fireHandler('audio_stream_end', makeStreamEndMsg({ reason: 'completed' }));

    expect(store.getState().player.streaming.enhanced.state).toBe('complete');
    expect(mockEngineInstance.markStreamEnded).toHaveBeenCalledOnce();
  });
});

// ============================================================================
// 8d. Chunks queued before audio_stream_start (#5464)
// ============================================================================

describe('usePlayEnhanced – chunks queued before audio_stream_start (#5464)', () => {
  afterEach(() => {
    vi.clearAllMocks();
    vi.unstubAllGlobals();
  });

  it('counts a queued content chunk once, not once per sub-frame', () => {
    setupMocks();
    const store = createTestStore();
    renderHook(() => usePlayEnhanced(), { wrapper: makeWrapper(store) });
    vi.mocked(pcmDecoding.decodeAudioChunkMessage).mockImplementation((message: any) => ({
      samples: new Float32Array(3),
      metadata: {
        chunkIndex: message.data.chunk_index,
        chunkCount: 10,
        frameIndex: message.data.frame_index,
        frameCount: message.data.frame_count,
        sampleCount: 3,
        sampleRate: 44100,
        channels: 2,
      },
    }));

    // All three sub-frames of content chunk 0 race ahead of the start message.
    for (let frame = 0; frame < 3; frame++) {
      fireHandler('audio_chunk', makeChunkMsg({ chunk_index: 0, frame_index: frame, frame_count: 3 }));
    }
    fireHandler('audio_stream_start', makeStreamStartMsg({ total_chunks: 10 }));
    // A live, non-final sub-frame of chunk 1 publishes the running count.
    fireHandler('audio_chunk', makeChunkMsg({ chunk_index: 1, frame_index: 0, frame_count: 2 }));

    expect(store.getState().player.streaming.enhanced.processedChunks).toBe(1);
  });
});

describe('usePlayEnhanced – a seek stream publishes its progress (#6588)', () => {
  afterEach(() => {
    vi.clearAllMocks();
    vi.unstubAllGlobals();
  });

  it('a backward seek leaves buffering on its first chunk, below the old high-water decile', () => {
    setupMocks();
    const store = createTestStore();
    renderHook(() => usePlayEnhanced(), { wrapper: makeWrapper(store) });
    vi.mocked(pcmDecoding.decodeAudioChunkMessage).mockImplementation((message: any) => ({
      samples: new Float32Array(3),
      metadata: {
        chunkIndex: message.data.chunk_index,
        chunkCount: 10,
        frameIndex: 0,
        frameCount: 1,
        sampleCount: 3,
        sampleRate: 44100,
        channels: 2,
      },
    }));
    mockBufferInstance.getAvailableSamples.mockReturnValue(1000);

    // Stream the first eight of ten chunks: the last dispatched progress is 80%.
    fireHandler('audio_stream_start', makeStreamStartMsg({ total_chunks: 10 }));
    for (let i = 0; i < 8; i++) fireHandler('audio_chunk', makeChunkMsg({ chunk_index: i }));
    expect(store.getState().player.streaming.enhanced.processedChunks).toBe(8);

    // Seek back to chunk 2: the resume-into-existing-buffer path.
    fireHandler('audio_stream_start', makeStreamStartMsg({
      total_chunks: 10, is_seek: true, seek_position: 20, start_chunk: 2,
    }));
    expect(store.getState().player.streaming.enhanced.state).toBe('buffering');
    fireHandler('audio_chunk', makeChunkMsg({ chunk_index: 2 }));

    const enhanced = store.getState().player.streaming.enhanced;
    expect(enhanced.state).toBe('streaming');
    expect(enhanced.processedChunks).toBe(3);
    expect(enhanced.bufferedSamples).toBe(1000);
  });
});

// ============================================================================
// 8e. Local playback stall (#5461)
// ============================================================================

describe('usePlayEnhanced – local playback stall (#5461)', () => {
  afterEach(() => {
    vi.clearAllMocks();
    vi.unstubAllGlobals();
  });

  it('records an engine stall and its recovery in Redux', () => {
    setupMocks();
    const store = createTestStore();
    renderHook(() => usePlayEnhanced(), { wrapper: makeWrapper(store) });
    fireHandler('audio_stream_start', makeStreamStartMsg());

    expect(mockEngineInstance.onStallChange).toHaveBeenCalledOnce();
    const reportStall = mockEngineInstance.onStallChange.mock.calls[0][0];

    act(() => { reportStall(true); });
    expect(store.getState().player.streaming.enhanced.stalled).toBe(true);

    act(() => { reportStall(false); });
    expect(store.getState().player.streaming.enhanced.stalled).toBe(false);
  });
});

// ============================================================================
// 9. playEnhanced
// ============================================================================

describe('usePlayEnhanced – playEnhanced', () => {
  let store: TestStore;

  beforeEach(() => {
    setupMocks();
    store = createTestStore();
  });

  afterEach(() => {
    vi.clearAllMocks();
    vi.unstubAllGlobals();
  });

  it('dispatches startStreaming with the requested trackId', async () => {
    const { result } = renderHook(() => usePlayEnhanced(), {
      wrapper: makeWrapper(store),
    });

    await act(async () => {
      await result.current.playEnhanced(5, 'adaptive', 0.9);
    });

    const streaming = store.getState().player.streaming.enhanced;
    expect(streaming.trackId).toBe(5);
    expect(streaming.state).toBe('buffering');
  });

  it('resets prior streaming state before starting a new stream', async () => {
    const { result } = renderHook(() => usePlayEnhanced(), {
      wrapper: makeWrapper(store),
    });

    // Put the store in error state to prove resetStreaming runs before startStreaming
    const { setStreamingError } = await import('@/store/slices/playerSlice');
    act(() => {
      store.dispatch(setStreamingError({ streamType: 'enhanced', error: 'previous error' }));
    });
    expect(store.getState().player.streaming.enhanced.state).toBe('error');

    await act(async () => {
      await result.current.playEnhanced(2, 'adaptive', 1.0);
    });

    // resetStreaming + startStreaming → ends up in 'buffering'
    expect(store.getState().player.streaming.enhanced.state).toBe('buffering');
  });

  it('sends play_enhanced message to WebSocket', async () => {
    const { result } = renderHook(() => usePlayEnhanced(), {
      wrapper: makeWrapper(store),
    });

    await act(async () => {
      await result.current.playEnhanced(3, 'adaptive', 0.5);
    });

    expect(mockSend).toHaveBeenCalledWith({
      type: 'play_enhanced',
      data: { track_id: 3, preset: 'adaptive', intensity: 0.5, request_id: expect.any(String) },
    });
  });

  it('drops a stale start and error and accepts the replacement on the same track', async () => {
    const { result } = renderHook(() => usePlayEnhanced(), { wrapper: makeWrapper(store) });
    await act(async () => { await result.current.playNormal(3); });
    const old = mockSend.mock.lastCall![0].data.request_id;
    await act(async () => { await result.current.playNormal(3); });
    const current = mockSend.mock.lastCall![0].data.request_id;
    expect(current).not.toBe(old);
    fireHandler('audio_stream_start', makeStreamStartMsg({ track_id: 3, request_id: old }));
    expect(vi.mocked(PCMStreamBuffer)).not.toHaveBeenCalled();
    fireHandler('audio_stream_start', makeStreamStartMsg({ track_id: 3, request_id: current }));
    expect(vi.mocked(PCMStreamBuffer)).toHaveBeenCalledOnce();
    fireHandler('audio_stream_error', { type: 'audio_stream_error', data: { track_id: 3, request_id: old, error: 'stale' } });
    expect(store.getState().player.streaming.enhanced.state).not.toBe('error');
  });

  it('sends play_normal without enhancement parameters', async () => {
    const { result } = renderHook(() => usePlayEnhanced(), {
      wrapper: makeWrapper(store),
    });

    await act(async () => {
      await result.current.playNormal(3);
    });

    expect(mockSend).toHaveBeenCalledWith({
      type: 'play_normal',
      data: { track_id: 3, request_id: expect.any(String) },
    });
  });

  it('dispatches setStreamingError when WebSocket is not connected', async () => {
    vi.mocked(WebSocketContextModule.useWebSocketContext).mockReturnValue({
      isConnected: false,
      connectionStatus: 'disconnected' as const,
      subscribe: vi.fn(() => vi.fn()),
      subscribeAll: vi.fn(() => vi.fn()),
      send: mockSend,
      connect: vi.fn(),
      disconnect: vi.fn(),
      setResumePositionGetter: vi.fn(),
      reissueActiveStreamAs: vi.fn(() => false),
    });

    const disconnectedStore = createTestStore();
    const { result } = renderHook(() => usePlayEnhanced(), {
      wrapper: makeWrapper(disconnectedStore),
    });

    await act(async () => {
      await result.current.playEnhanced(1, 'adaptive', 1.0);
    });

    expect(disconnectedStore.getState().player.streaming.enhanced.state).toBe('error');
    expect(disconnectedStore.getState().player.streaming.enhanced.error).toContain('WebSocket not connected');
  });
});

// ============================================================================
// 10. WebSocket disconnect cleanup
// ============================================================================

describe('usePlayEnhanced – WS disconnect cleanup', () => {
  let store: TestStore;

  afterEach(() => {
    vi.clearAllMocks();
    vi.unstubAllGlobals();
  });

  it('keeps buffered playback alive while WebSocket reconnects (#3185)', () => {
    setupMocks();
    store = createTestStore();

    const { rerender } = renderHook(() => usePlayEnhanced(), {
      wrapper: makeWrapper(store),
    });

    // Start a stream so engine/buffer are populated
    fireHandler('audio_stream_start', makeStreamStartMsg());
    expect(store.getState().player.streaming.enhanced.state).toBe('buffering');

    // Simulate disconnect: change mock to return isConnected=false, then re-render
    vi.mocked(WebSocketContextModule.useWebSocketContext).mockReturnValue({
      isConnected: false,
      connectionStatus: 'disconnected' as const,
      subscribe: vi.fn(() => vi.fn()),
      subscribeAll: vi.fn(() => vi.fn()),
      send: mockSend,
      connect: vi.fn(),
      disconnect: vi.fn(),
      setResumePositionGetter: vi.fn(),
      reissueActiveStreamAs: vi.fn(() => false),
    });

    act(() => {
      rerender();
    });

    expect(mockEngineInstance.stopPlayback).not.toHaveBeenCalled();
    expect(store.getState().player.streaming.enhanced.state).toBe('buffering');
  });
});
