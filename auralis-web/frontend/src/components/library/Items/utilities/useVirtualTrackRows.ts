import { useCallback, useRef, useState } from 'react';
import { useVirtualizer } from '@tanstack/react-virtual';
import { INITIAL_ITEM_LIMIT, useAppScrollElement } from '@/components/library/Items/utilities/useGridVirtualizer';

const ESTIMATED_ROW_HEIGHT = 56;
const OVERSCAN_ROWS = 12;

/** All rows in a table share one measured height. Retain the full scroll extent during setup. */
export function useVirtualTrackRows<T>(tracks: readonly T[]) {
  const containerRef = useRef<HTMLDivElement>(null);
  const scrollElement = useAppScrollElement();
  const [rowHeight, setRowHeight] = useState(ESTIMATED_ROW_HEIGHT);
  const count = tracks.length;

  // One measured row stands for all of them; a spacer error is only a scroll-bar jitter.
  const measureRow = useCallback((element: HTMLTableRowElement | null) => {
    const height = element?.getBoundingClientRect().height ?? 0;
    if (height > 0) setRowHeight((previous) => (Math.abs(previous - height) < 1 ? previous : height));
  }, []);

  const virtualizer = useVirtualizer({
    count,
    getScrollElement: () => scrollElement,
    estimateSize: () => rowHeight,
    overscan: OVERSCAN_ROWS,
    scrollMargin: containerRef.current?.offsetTop ?? 0,
  });

  const windowed = scrollElement ? virtualizer.getVirtualItems() : [];
  const firstIndex = windowed[0]?.index ?? 0;
  const lastIndex = windowed[windowed.length - 1]?.index;
  const end = Math.min(count, lastIndex === undefined ? INITIAL_ITEM_LIMIT : lastIndex + 1);
  return {
    containerRef, measureRow, firstIndex,
    visible: tracks.slice(firstIndex, end),
    spacerBefore: firstIndex * rowHeight,
    spacerAfter: (count - end) * rowHeight,
  };
}
