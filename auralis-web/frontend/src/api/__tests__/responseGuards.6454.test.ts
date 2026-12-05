/**
 * Guards for the track, enhancement-status and fingerprint-envelope responses (#6454).
 */

import { describe, it, expect } from 'vitest';
import { hasFingerprintObject, isEnhancementStatusShape, isTrackResponseShape } from '../responseGuards';

describe('isTrackResponseShape', () => {
  it('accepts a track carrying the id and title transformTrack reads', () => {
    expect(isTrackResponseShape({ id: 7, title: 'Song', album: null, duration: 1 })).toBe(true);
  });

  it('rejects a body without them', () => {
    expect(isTrackResponseShape({ id: '7', title: 'Song' })).toBe(false);
    expect(isTrackResponseShape({ id: 7 })).toBe(false);
    expect(isTrackResponseShape(null)).toBe(false);
  });
});

describe('isEnhancementStatusShape', () => {
  it('accepts the status the state is seeded from', () => {
    expect(isEnhancementStatusShape({ enabled: true, preset: 'adaptive', intensity: 0.5 })).toBe(true);
  });

  it('rejects a drifted field instead of writing undefined into state', () => {
    expect(isEnhancementStatusShape({ enabled: 'yes', preset: 'adaptive', intensity: 0.5 })).toBe(false);
    expect(isEnhancementStatusShape({ enabled: true, preset: 'adaptive' })).toBe(false);
    expect(isEnhancementStatusShape({ enabled: true, intensity: 1, mode: 'adaptive' })).toBe(false);
    expect(isEnhancementStatusShape([])).toBe(false);
  });
});

describe('hasFingerprintObject', () => {
  it('accepts an envelope with a fingerprint object', () => {
    expect(hasFingerprintObject({ album_id: 1, fingerprint: { lufs: -14 } })).toBe(true);
  });

  it('rejects a missing, null or non-object fingerprint', () => {
    expect(hasFingerprintObject({ album_id: 1 })).toBe(false);
    expect(hasFingerprintObject({ fingerprint: null })).toBe(false);
    expect(hasFingerprintObject({ fingerprint: [] })).toBe(false);
    expect(hasFingerprintObject('fingerprint')).toBe(false);
  });
});
