/**
 * Virtualized lists tell assistive tech their real size (#5672)
 *
 * Only the visible window of rows is mounted, so a screen reader counted the DOM and announced a
 * list of ~20 items for a library of thousands. The track grid carries aria-rowcount and each row
 * its aria-rowindex; queue items carry aria-setsize and aria-posinset.
 */

import { describe, it, expect, vi } from 'vitest';
import { render } from '@/test/test-utils';
import { screen } from '@testing-library/react';
import TrackRow from '@/components/library/Items/tracks/TrackRow';
import { QueueTrackItem } from '@/components/player/QueuePanel/QueueTrackItem';

const track = {
  id: 7, title: 'Oktubre', artist: 'Patricio Rey', album: 'Oktubre', duration: 200,
} as never;

describe('TrackRow position in the grid (#5672)', () => {
  it('exposes its position within the whole list; the grid carries the total', () => {
    render(<TrackRow track={track} index={41} onPlay={vi.fn()} />);

    expect(screen.getByRole('row')).toHaveAttribute('aria-rowindex', '42');
  });
});

describe('QueueTrackItem set size (#5672)', () => {
  it('exposes its position within the whole queue', () => {
    render(
      <ul>
        <QueueTrackItem
          track={track}
          index={2}
          setSize={300}
          isCurrentTrack={false}
          isDragging={false}
          isHovered={false}
          onRemove={vi.fn()}
          onReorder={vi.fn()}
          onDragStart={vi.fn()}
          onDragEnd={vi.fn()}
          onDragOver={vi.fn()}
          onHover={vi.fn()}
          disabled={false}
        />
      </ul>,
    );

    const item = screen.getByRole('listitem');
    expect(item).toHaveAttribute('aria-setsize', '300');
    expect(item).toHaveAttribute('aria-posinset', '3');
  });
});
