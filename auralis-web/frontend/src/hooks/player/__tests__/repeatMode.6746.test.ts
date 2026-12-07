/**
 * The repeat-mode values are declared once, in types/domain.ts (#6746)
 */

import { vi, describe, it, expect, beforeEach } from 'vitest';
import { renderHook } from '@testing-library/react';
import { REPEAT_MODES, isRepeatMode, type RepeatMode } from '@/types/domain';
import { useQueueModeMutations } from '../useQueueModeMutations';
import type { QueueMutationRunner } from '../queueMutationRunner';

vi.mock('react-redux', () => ({ useDispatch: () => vi.fn() }));
vi.mock('@/hooks/api/useRestAPI', () => ({ useRestAPI: () => ({ post: vi.fn() }) }));

const runMutation = vi.fn(() => Promise.resolve());
const setError = vi.fn();
const runner = { runMutation, setError, snapshot: vi.fn() } as unknown as QueueMutationRunner;

describe('repeat modes (#6746)', () => {
  beforeEach(() => vi.clearAllMocks());

  it('accepts every declared mode and nothing else', () => {
    expect(REPEAT_MODES.map(isRepeatMode)).toEqual(REPEAT_MODES.map(() => true));
    for (const value of ['shuffle', 'ALL', '', null, undefined, 1, ['off']]) {
      expect(isRepeatMode(value)).toBe(false);
    }
  });

  it.each(REPEAT_MODES)('setRepeatMode runs the mutation for %s', async (mode) => {
    const { result } = renderHook(() => useQueueModeMutations(runner));

    await result.current.setRepeatMode(mode);

    expect(runMutation).toHaveBeenCalledTimes(1);
    expect(setError).not.toHaveBeenCalled();
  });

  it('setRepeatMode rejects an unknown mode before any in-flight accounting', async () => {
    const { result } = renderHook(() => useQueueModeMutations(runner));

    await expect(result.current.setRepeatMode('loop' as RepeatMode)).rejects.toMatchObject({
      code: 'INVALID_REPEAT_MODE',
    });

    // runMutation is what sets the loading state.
    expect(runMutation).not.toHaveBeenCalled();
    expect(setError).toHaveBeenCalledWith(expect.objectContaining({ code: 'INVALID_REPEAT_MODE' }));
  });
});
