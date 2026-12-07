/**
 * LibraryViewRouter - View Routing Component
 *
 * Routes between different library views:
 * - Albums view (grid of albums) with Album Character Pane
 * - Album detail view (tracks from specific album)
 * - Artists view (list of artists)
 * - Artist detail view (albums/tracks from specific artist)
 *
 * Extracted from CozyLibraryView.tsx to separate routing logic.
 * Uses ViewContainer for consistent header/layout across views.
 *
 * Returns null if current view should be handled by parent (songs/favorites).
 */

import { useState, useCallback } from 'react';
import { CozyAlbumGrid, type AlbumSortOption } from '@/components/library/Items/albums/CozyAlbumGrid';
import { RecentlyTouchedSection } from '@/components/library/Items/albums/RecentlyTouchedSection';
import { CozyArtistList } from '@/components/library/Items/artists/CozyArtistList';
import AlbumDetailView from '@/components/library/Details/AlbumDetailView';
import ArtistDetailView from '@/components/library/Details/ArtistDetailView';
import PlaylistDetailView from '@/components/library/Details/PlaylistDetailView';
import { ViewContainer } from './ViewContainer';
import { AlbumCharacterPane } from '@/components/library/AlbumCharacterPane';
import { SegmentedControl } from '@/design-system';
import { useAlbumFingerprint } from '@/hooks/fingerprint/useAlbumFingerprint';
import { useRecentlyTouched } from '@/hooks/library/useRecentlyTouched';

/** Sort options for album grid */
const ALBUM_SORT_OPTIONS: readonly { value: AlbumSortOption; label: string }[] = [
  { value: 'az', label: 'A-Z' },
  { value: 'year', label: 'Year' },
  { value: 'era', label: 'Era' },
];

export interface LibraryViewRouterProps {
  view: string;
  /** Debounced top-bar query; forwarded to the albums/artists backend search (#5866). */
  searchQuery?: string;
  selectedAlbumId: number | null;
  selectedArtistId: number | null;
  selectedArtistName: string;
  /** Parsed `playlist-<id>` view id (parsePlaylistViewId), null when absent. */
  playlistId?: number | null;

  // Navigation callbacks
  onBackFromAlbum: () => void;
  onBackFromArtist: () => void;
  /** Playlist detail's back navigation (#6007). */
  onBackToSongs?: () => void;
  onAlbumClick: (albumId: number) => void;
  onArtistClick: (artistId: number, artistName: string) => void;
}

/**
 * Library View Router Component
 *
 * Handles routing between albums/artists views and their detail pages.
 * Returns null for track list views (songs/favorites) which are handled by parent.
 */
export const LibraryViewRouter = ({
  view,
  searchQuery = '',
  selectedAlbumId,
  selectedArtistId,
  selectedArtistName,
  playlistId = null,
  onBackFromAlbum,
  onBackFromArtist,
  onBackToSongs,
  onAlbumClick,
  onArtistClick,
}: LibraryViewRouterProps) => {
  // Playlist detail (#6007): the view id itself carries the playlist id —
  // the sidebar's PlaylistList navigates to `playlist-<id>`.
  if (playlistId !== null) {
    return <PlaylistDetailView playlistId={playlistId} onBack={onBackToSongs} />;
  }

  // Album detail view (from albums or artists view)
  if (selectedAlbumId !== null) {
    return (
      <AlbumDetailView
        albumId={selectedAlbumId}
        onBack={onBackFromAlbum}
      />
    );
  }

  // Albums view - grid of albums with character pane on hover.
  // Rendered as a dedicated sub-component (AlbumsView) so its hooks run
  // unconditionally — calling them inside this `if` branch was a Rules-of-Hooks
  // violation that corrupted fiber state slots on view transitions (#3924).
  if (view === 'albums') {
    return <AlbumsView onAlbumClick={onAlbumClick} search={searchQuery} />;
  }

  // Artists view
  if (view === 'artists') {
    // Artist detail view
    if (selectedArtistId !== null) {
      return (
        <ArtistDetailView
          artistId={selectedArtistId}
          artistName={selectedArtistName}
          onBack={onBackFromArtist}
          onAlbumClick={onAlbumClick}
        />
      );
    }

    // Artist list view
    return (
      <ViewContainer icon="🎤" title="Artists" subtitle="Browse artists in your music library">
        <CozyArtistList onArtistClick={onArtistClick} search={searchQuery} />
      </ViewContainer>
    );
  }

  // Return null for track list views (songs/favorites)
  // These are handled by the parent CozyLibraryView component
  return null;
};

/**
 * Albums view — owns all album-grid local state (hover, sort, fingerprint,
 * recently-touched). Extracted from LibraryViewRouter so its hooks are called
 * unconditionally rather than inside an `if (view === 'albums')` branch (#3924).
 */
interface AlbumsViewProps {
  onAlbumClick: (albumId: number) => void;
  search?: string;
}

const AlbumsView = ({ onAlbumClick, search }: AlbumsViewProps) => {
  const [hoveredAlbumId, setHoveredAlbumId] = useState<number | null>(null);
  const [hoveredAlbumTitle, setHoveredAlbumTitle] = useState<string | undefined>(undefined);
  const [sortBy, setSortBy] = useState<AlbumSortOption>('az');

  // Recently touched albums tracking
  const { recentAlbums, touchAlbum } = useRecentlyTouched();

  // Fetch fingerprint for hovered album
  const { fingerprint, isLoading } = useAlbumFingerprint(
    hoveredAlbumId ?? 0,
    { enabled: hoveredAlbumId !== null }
  );

  // albumArtist is accepted-and-dropped: only the pane's title is consumed.
  const handleAlbumHover = useCallback((albumId: number, albumTitle?: string) => {
    setHoveredAlbumId(albumId);
    setHoveredAlbumTitle(albumTitle);
  }, []);

  const handleAlbumHoverEnd = useCallback(() => {
    setHoveredAlbumId(null);
    setHoveredAlbumTitle(undefined);
  }, []);

  // Track album access from the click's own payload, not hover state
  // (#5633): keyboard and touch activation fire onClick with no prior
  // mouseenter, so the hover-sourced title used to be undefined and those
  // opens were never recorded in "recently touched". Hover state still
  // drives the AlbumCharacterPane; it no longer gates tracking.
  const handleAlbumClick = useCallback(
    (albumId: number, albumTitle?: string, albumArtist?: string) => {
      if (albumTitle) {
        touchAlbum(albumId, albumTitle, albumArtist ?? 'Unknown Artist');
      }
      onAlbumClick(albumId);
    },
    [onAlbumClick, touchAlbum]
  );

  return (
    <ViewContainer
      icon="📀"
      title="Albums"
      subtitle="Browse your music collection by album"
      headerActions={
        <SegmentedControl
          value={sortBy}
          onChange={setSortBy}
          options={ALBUM_SORT_OPTIONS}
          size="sm"
          aria-label="Sort albums by"
        />
      }
      rightPane={
        <AlbumCharacterPane
          fingerprint={fingerprint ?? null}
          albumTitle={hoveredAlbumTitle}
          isLoading={isLoading && hoveredAlbumId !== null}
        />
      }
    >
      <>
        {/* Recently Touched Section */}
        <RecentlyTouchedSection
          recentAlbums={recentAlbums}
          onAlbumClick={handleAlbumClick}
          onAlbumHover={handleAlbumHover}
          onAlbumHoverEnd={handleAlbumHoverEnd}
        />

        {/* Main Album Grid */}
        <CozyAlbumGrid
          sortBy={sortBy}
          search={search}
          onAlbumClick={handleAlbumClick}
          onAlbumHover={handleAlbumHover}
          onAlbumHoverEnd={handleAlbumHoverEnd}
        />
      </>
    </ViewContainer>
  );
};

export default LibraryViewRouter;
