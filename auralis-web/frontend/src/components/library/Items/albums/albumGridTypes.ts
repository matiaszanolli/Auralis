/**
 * Shared prop types for CozyAlbumGrid's two virtualization strategies
 * (VirtualizedAlbumGrid, EraGroupedAlbums).
 */

export interface VirtualizedGridSharedProps {
  /** Albums in the whole collection, not just the loaded pages, for aria-setsize (#6465). */
  setSize: number;
  fingerprints: Map<number, import('@/utils/fingerprintToGradient').AudioFingerprint | null>;
  hasNextPage: boolean;
  onLoadMore: () => void;
  onAlbumClick?: (albumId: number, albumTitle?: string, albumArtist?: string) => void;
  onAlbumHover?: (albumId: number, albumTitle?: string, albumArtist?: string) => void;
  onAlbumHoverEnd?: () => void;
}
