/**
 * Virtualized album grids tell assistive tech the size of the whole collection and each card's
 * place in it (#6465). Only a window of cards is mounted, so without aria-setsize/aria-posinset a
 * screen reader reports the mounted handful as the entire list.
 *
 * The virtualizer is stubbed to mount fixed rows of 3 columns, so a card's position has to come from
 * the flat album index (row * columns + column), not from the row index.
 */

import { vi, describe, it, expect, beforeEach } from 'vitest';
import { render, screen } from '@/test/test-utils';

const layout = vi.hoisted(() => ({
  scrollElement: null as HTMLElement | null,
  rows: [] as number[],
}));

vi.mock('@/components/library/Items/utilities/useGridVirtualizer', () => ({
  INITIAL_ITEM_LIMIT: 24,
  computeColumnsPerRow: () => 3,
  useContainerWidth: () => 900,
  useAppScrollElement: () => layout.scrollElement,
  useGridVirtualizer: () => ({
    getVirtualItems: () => layout.rows.map((index) => ({ index, start: index * 284, size: 284, key: index })),
    getTotalSize: () => 5000,
    options: { scrollMargin: 0 },
  }),
}));

vi.mock('@/components/album/AlbumCard/AlbumCard', () => ({
  AlbumCard: ({ title }: { title: string }) => <span>{title}</span>,
}));

import { VirtualizedAlbumGrid } from '../VirtualizedAlbumGrid';
import { EraGroupedAlbums } from '../EraGroupedAlbums';

const album = (id: number) => ({ id, title: `Album ${id}`, artist: 'Artist' }) as never;
const shared = { fingerprints: new Map(), hasNextPage: false, onLoadMore: vi.fn() };

const position = (title: string) => {
  const item = screen.getByText(title).closest('[role="listitem"]') as HTMLElement;
  return [item.getAttribute('aria-setsize'), item.getAttribute('aria-posinset')];
};

describe('album grid list semantics (#6465)', () => {
  beforeEach(() => {
    layout.scrollElement = document.body;
    layout.rows = [];
  });

  it('numbers a mounted window from the flat album index, against the whole collection', () => {
    layout.rows = [2, 3]; // albums 6-8 and 9 of ten; the other rows are not mounted
    const albums = Array.from({ length: 10 }, (_, i) => album(i + 1));

    render(<VirtualizedAlbumGrid {...shared} albums={albums} setSize={500} />);

    expect(screen.getAllByRole('listitem')).toHaveLength(4);
    expect(position('Album 7')).toEqual(['500', '7']);
    expect(position('Album 8')).toEqual(['500', '8']);
    expect(position('Album 9')).toEqual(['500', '9']);
    expect(position('Album 10')).toEqual(['500', '10']);
  });

  it('numbers every card when the grid cannot virtualize', () => {
    layout.scrollElement = null;
    const albums = Array.from({ length: 5 }, (_, i) => album(i + 1));

    render(<VirtualizedAlbumGrid {...shared} albums={albums} setSize={40} />);

    expect(position('Album 1')).toEqual(['40', '1']);
    expect(position('Album 5')).toEqual(['40', '5']);
  });

  it('keeps counting across era sections', () => {
    layout.rows = [0, 1];
    const eraGroups = [
      { label: '1990 - 1994', albums: [album(1), album(2), album(3), album(4)] },
      { label: '1985 - 1989', albums: [album(5), album(6)] },
    ];

    render(<EraGroupedAlbums {...shared} eraGroups={eraGroups} setSize={90} />);

    expect(position('Album 4')).toEqual(['90', '4']);
    expect(position('Album 5')).toEqual(['90', '5']);
    expect(position('Album 6')).toEqual(['90', '6']);
  });
});
