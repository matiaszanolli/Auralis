/**
 * The shared field guards that replaced the per-call-site copies (#6745).
 */

import { describe, it, expect } from 'vitest';

import { hasArrayField, hasNullableObjectField, hasNumericField } from '../responseGuards';

describe('hasNumericField', () => {
  const isAdded = hasNumericField<{ added_count: number }>('added_count');

  it('accepts an object carrying the number', () => {
    expect(isAdded({ added_count: 0 })).toBe(true);
  });

  it.each([
    ['null', null],
    ['an array carrying the property', Object.assign([], { added_count: 2 })],
    ['a string value', { added_count: '2' }],
    ['a missing field', {}],
  ])('rejects %s', (_label, value) => {
    expect(isAdded(value)).toBe(false);
  });

  it('requires every named field', () => {
    const isPair = hasNumericField<{ a: number; b: number }>('a', 'b');

    expect(isPair({ a: 1, b: 2 })).toBe(true);
    expect(isPair({ a: 1 })).toBe(false);
  });
});

describe('hasArrayField', () => {
  const hasAlbums = hasArrayField<{ albums: unknown[] }>('albums');

  it('accepts an array field and rejects anything else', () => {
    expect(hasAlbums({ albums: [] })).toBe(true);
    expect(hasAlbums({ albums: {} })).toBe(false);
    expect(hasAlbums(null)).toBe(false);
  });
});

describe('hasNullableObjectField', () => {
  const hasMetadata = hasNullableObjectField<{ metadata: object | null }>('metadata');

  it('accepts an object or null', () => {
    expect(hasMetadata({ metadata: {} })).toBe(true);
    expect(hasMetadata({ metadata: null })).toBe(true);
  });

  it('rejects a missing field, an array or a scalar', () => {
    expect(hasMetadata({})).toBe(false);
    expect(hasMetadata({ metadata: [] })).toBe(false);
    expect(hasMetadata({ metadata: 'x' })).toBe(false);
  });
});
