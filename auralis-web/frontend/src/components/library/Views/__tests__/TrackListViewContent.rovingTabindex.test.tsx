/**
 * TrackListViewContent roving tabindex + selection ARIA (#5011)
 * ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
 *
 * The list declared aria-multiselectable, but its rows never exposed
 * aria-selected and there was no arrow-key roving navigation -- two of the
 * properties aria-multiselectable exists for. This renders the real
 * SelectableTrackRow/TrackRow chain (not stubbed, per the issue's own WIRING
 * completeness check: "check via a rendered-output test, not just
 * prop-passing") against a virtualizer mock that renders every row, so
 * keyboard navigation can be exercised without fighting real scroll layout
 * in jsdom.
 */

import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@/test/test-utils';
import userEvent from '@testing-library/user-event';
import type { LibraryTrack } from '@/types/domain';
import { TrackListViewContent } from '../TrackListViewContent';

vi.mock('@tanstack/react-virtual', () => ({
  useVirtualizer: (opts: { count: number }) => ({
    getVirtualItems: () =>
      Array.from({ length: opts.count }, (_, i) => ({ index: i, size: 56, start: i * 56 })),
    getTotalSize: () => opts.count * 56,
    options: { scrollMargin: 0 },
    scrollToIndex: vi.fn(),
  }),
}));

function makeTrack(id: number): LibraryTrack {
  return {
    id,
    title: `Track ${id}`,
    artist: `Artist ${id}`,
    album: 'Album',
    duration: 180,
    filepath: `/music/${id}.flac`,
  } as LibraryTrack;
}

const tracks = [makeTrack(1), makeTrack(2), makeTrack(3)];

function renderList(selected: Set<number> = new Set()) {
  return render(
    <TrackListViewContent
      tracks={tracks}
      hasMore={false}
      isLoadingMore={false}
      totalTracks={tracks.length}
      isPlaying={false}
      selectedTracks={selected}
      isSelected={(id) => selected.has(id)}
      onToggleSelect={vi.fn()}
      onTrackPlay={vi.fn()}
      onPause={vi.fn()}
      onEditMetadata={vi.fn()}
    />
  );
}

describe('TrackListViewContent roving tabindex + aria-selected (#5011)', () => {
  it('reflects selection state via aria-selected on the real rendered row', () => {
    renderList(new Set([2]));

    expect(screen.getByRole('row', { name: /Track 1/ })).toHaveAttribute('aria-selected', 'false');
    expect(screen.getByRole('row', { name: /Track 2/ })).toHaveAttribute('aria-selected', 'true');
    expect(screen.getByRole('row', { name: /Track 3/ })).toHaveAttribute('aria-selected', 'false');
  });

  it('starts with exactly one row as the roving tabindex stop', () => {
    renderList();

    const rows = screen.getAllByRole('row');
    const tabbable = rows.filter((o) => o.getAttribute('tabindex') === '0');
    expect(tabbable).toHaveLength(1);
    expect(tabbable[0]).toHaveTextContent('Track 1');
    expect(rows.filter((o) => o.getAttribute('tabindex') === '-1')).toHaveLength(2);
  });

  it('ArrowDown moves both DOM focus and the roving tabindex to the next row', async () => {
    const user = userEvent.setup();
    renderList();

    const first = screen.getByRole('row', { name: /Track 1/ });
    first.focus();
    expect(first).toHaveFocus();

    await user.keyboard('{ArrowDown}');

    const second = screen.getByRole('row', { name: /Track 2/ });
    expect(second).toHaveFocus();
    expect(second).toHaveAttribute('tabindex', '0');
    expect(first).toHaveAttribute('tabindex', '-1');
  });

  it('ArrowUp at the first row stays put (no wraparound past the start)', async () => {
    const user = userEvent.setup();
    renderList();

    const first = screen.getByRole('row', { name: /Track 1/ });
    first.focus();

    await user.keyboard('{ArrowUp}');

    expect(first).toHaveFocus();
    expect(first).toHaveAttribute('tabindex', '0');
  });

  it('End moves focus to the last row, Home back to the first', async () => {
    const user = userEvent.setup();
    renderList();

    screen.getByRole('row', { name: /Track 1/ }).focus();
    await user.keyboard('{End}');

    const last = screen.getByRole('row', { name: /Track 3/ });
    expect(last).toHaveFocus();
    expect(last).toHaveAttribute('tabindex', '0');

    await user.keyboard('{Home}');

    const first = screen.getByRole('row', { name: /Track 1/ });
    expect(first).toHaveFocus();
    expect(first).toHaveAttribute('tabindex', '0');
    expect(last).toHaveAttribute('tabindex', '-1');
  });

  it('clicking a row updates the roving stop so ArrowDown continues from there', async () => {
    const user = userEvent.setup();
    renderList();

    const second = screen.getByRole('row', { name: /Track 2/ });
    second.focus(); // simulates the DOM focus a real click would also cause

    await user.keyboard('{ArrowDown}');

    const third = screen.getByRole('row', { name: /Track 3/ });
    expect(third).toHaveFocus();
    expect(third).toHaveAttribute('tabindex', '0');
    expect(second).toHaveAttribute('tabindex', '-1');
  });
});

describe('TrackListViewContent is one Tab stop, with keyboard equivalents for row controls (#6409)', () => {
  const manyTracks = Array.from({ length: 30 }, (_, i) => makeTrack(i + 1));

  function renderMany(handlers: { onToggleSelect?: () => void; onTrackPlay?: () => void } = {}) {
    render(
      <TrackListViewContent
        tracks={manyTracks}
        hasMore={false}
        isLoadingMore={false}
        totalTracks={manyTracks.length}
        isPlaying={false}
        selectedTracks={new Set()}
        isSelected={() => false}
        onToggleSelect={handlers.onToggleSelect ?? vi.fn()}
        onTrackPlay={handlers.onTrackPlay ?? vi.fn()}
        onPause={vi.fn()}
        onEditMetadata={vi.fn()}
      />
    );
  }

  it('exactly one element in the grid has tabIndex >= 0 for 30 rows', () => {
    renderMany();

    const grid = screen.getByRole('grid');
    const stops = Array.from(
      grid.querySelectorAll<HTMLElement>('button, input, [tabindex]')
    ).filter((el) => el.tabIndex >= 0);

    expect(stops).toHaveLength(1);
    expect(stops[0]).toHaveAttribute('role', 'row');
  });

  it('Ctrl+Space on the focused row toggles that track, and does not play it', async () => {
    const user = userEvent.setup();
    const onTrackPlay = vi.fn();
    const onToggleSelect = vi.fn();
    renderMany({ onToggleSelect, onTrackPlay });

    screen.getByRole('row', { name: /Track 3 by/ }).focus();
    await user.keyboard('{Control>} {/Control}');

    expect(onToggleSelect).toHaveBeenCalledTimes(1);
    expect(onToggleSelect.mock.calls[0][0]).toBe(3);
    expect(onToggleSelect.mock.calls[0][1]).toMatchObject({ ctrlKey: true });
    expect(onTrackPlay).not.toHaveBeenCalled();
  });
});

describe('Row controls are reached with the arrow keys (#6409 grid)', () => {
  const focusRow = (n: number) => screen.getByRole('row', { name: new RegExp(`Track ${n} by`) }).focus();
  const checkbox = (n: number) => screen.getByRole('checkbox', { name: `Select Track ${n}` });
  const play = (n: number) => screen.getByRole('button', { name: `Play Track ${n}` });
  const more = (n: number) => screen.getByRole('button', { name: `More options for Track ${n}` });

  it('ArrowRight walks checkbox, Play, More and stops; ArrowLeft returns to the row', async () => {
    const user = userEvent.setup();
    renderList();
    focusRow(1);

    await user.keyboard('{ArrowRight}');
    expect(checkbox(1)).toHaveFocus();
    await user.keyboard('{ArrowRight}');
    expect(play(1)).toHaveFocus();
    await user.keyboard('{ArrowRight}{ArrowRight}');
    expect(more(1)).toHaveFocus();
    await user.keyboard('{ArrowLeft}{ArrowLeft}{ArrowLeft}');
    expect(screen.getByRole('row', { name: /Track 1 by/ })).toHaveFocus();
  });

  it('ArrowDown/ArrowUp keep the column; Home/End move within the row', async () => {
    const user = userEvent.setup();
    renderList();
    focusRow(1);

    await user.keyboard('{ArrowRight}{ArrowRight}{ArrowDown}');
    expect(play(2)).toHaveFocus();
    await user.keyboard('{End}');
    expect(more(2)).toHaveFocus();
    await user.keyboard('{ArrowUp}');
    expect(more(1)).toHaveFocus();
    await user.keyboard('{Home}');
    expect(checkbox(1)).toHaveFocus();
    await user.keyboard('{Control>}{End}{/Control}');
    expect(checkbox(3)).toHaveFocus();
  });

  it('Tab from a control leaves the grid; Shift+Tab first steps back to the row', async () => {
    const user = userEvent.setup();
    renderList();
    const grid = screen.getByRole('grid');

    focusRow(2);
    await user.keyboard('{ArrowRight}{ArrowRight}');
    await user.tab();
    expect(grid).not.toContainElement(document.activeElement as HTMLElement);

    // Shift+Tab: the handler steps to the row and leaves the default alone, so the browser
    // goes backwards from the row. jsdom's Tab emulation starts from the old target instead.
    focusRow(2);
    await user.keyboard('{ArrowRight}{ArrowRight}');
    const notPrevented = fireEvent.keyDown(play(2), { key: 'Tab', shiftKey: true });
    expect(notPrevented).toBe(true);
    expect(screen.getByRole('row', { name: /Track 2 by/ })).toHaveFocus();
  });

  it('Space on the focused checkbox selects, and Enter on More opens its menu, neither playing', async () => {
    const user = userEvent.setup();
    const onToggleSelect = vi.fn();
    const onTrackPlay = vi.fn();
    render(
      <TrackListViewContent
        tracks={tracks}
        hasMore={false}
        isLoadingMore={false}
        totalTracks={tracks.length}
        isPlaying={false}
        selectedTracks={new Set()}
        isSelected={() => false}
        onToggleSelect={onToggleSelect}
        onTrackPlay={onTrackPlay}
        onPause={vi.fn()}
        onEditMetadata={vi.fn()}
      />
    );
    focusRow(1);

    await user.keyboard('{ArrowRight}');
    await user.keyboard(' ');
    expect(onToggleSelect).toHaveBeenCalledTimes(1);
    expect(onToggleSelect.mock.calls[0][0]).toBe(1);

    await user.keyboard('{ArrowRight}{ArrowRight}{Enter}');
    expect(screen.getByRole('menu')).toBeInTheDocument();
    expect(onTrackPlay).not.toHaveBeenCalled();
  });
});
