import { memo, type SyntheticEvent } from 'react';
import MusicNote from '@mui/icons-material/MusicNote';
import { tokens } from '@/design-system';
import { AlbumArtThumbnail } from './TrackRow.styles';

interface TrackRowAlbumArtProps {
  albumArt?: string;
  title: string;
  album?: string;
  shouldShowImage: boolean;
  onImageError: (event: SyntheticEvent<HTMLImageElement>) => void;
}

/**
 * TrackRowAlbumArt - Album art thumbnail for track row
 *
 * Shows album art image or fallback music note icon.
 */
const TrackRowAlbumArtComponent = ({
  albumArt,
  title,
  album,
  shouldShowImage,
  onImageError,
}: TrackRowAlbumArtProps) => {
  return (
    // Decorative: the row and its title cell already name the track.
    <AlbumArtThumbnail className="track-row-art" aria-hidden="true">
      {shouldShowImage && albumArt ? (
        <img src={albumArt} alt={album || title} onError={onImageError} loading="lazy" />
      ) : (
        <MusicNote sx={{ color: tokens.colors.opacityScale.white.strong, fontSize: tokens.typography.fontSize.lg }} />
      )}
    </AlbumArtThumbnail>
  );
};

/**
 * Memoized TrackRowAlbumArt with custom comparator
 * Only re-renders when albumArt, title, album, or shouldShowImage change
 * onImageError is excluded as it's recreated on parent render but doesn't affect visual state
 */
export const TrackRowAlbumArt = memo<TrackRowAlbumArtProps>(
  TrackRowAlbumArtComponent,
  (prev, next) => {
    return (
      prev.albumArt === next.albumArt &&
      prev.title === next.title &&
      prev.album === next.album &&
      prev.shouldShowImage === next.shouldShowImage
    );
  }
);

export default TrackRowAlbumArt;
