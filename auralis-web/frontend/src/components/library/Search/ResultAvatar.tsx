
import AlbumIcon from '@mui/icons-material/Album';
import PersonIcon from '@mui/icons-material/Person';
import MusicNoteIcon from '@mui/icons-material/MusicNote';
import {
  ArtistSearchAvatar,
  DefaultSearchAvatar
} from '@/components/library/Styles/SearchStyles.styles';
import AlbumArt from '@/components/album/AlbumArt';
import { assertNever } from '@/utils/assertNever';

interface SearchResult {
  type: 'track' | 'album' | 'artist';
  id: number;
  title: string;
  subtitle?: string;
  albumId?: number;
}

interface ResultAvatarProps {
  result: SearchResult;
}

/**
 * ResultAvatar - Renders appropriate avatar for search result
 *
 * Returns:
 * - AlbumArt for albums and tracks with album artwork
 * - Artist avatar (first letter) for artists
 * - Default icon avatars for fallbacks
 *
 * Type-specific avatar rendering logic
 */
export const ResultAvatar = ({ result }: ResultAvatarProps) => {
  // Album or track with album artwork
  if (result.type === 'album' || (result.type === 'track' && result.albumId)) {
    return (
      <AlbumArt
        albumId={result.albumId || result.id}
        size={40}
        borderRadius={4}
        alt="" // decorative: the result row renders its title (#6467)
      />
    );
  }

  // Artist - first letter avatar
  if (result.type === 'artist') {
    return (
      <ArtistSearchAvatar>
        {result.title.charAt(0).toUpperCase()}
      </ArtistSearchAvatar>
    );
  }

  // Default icon-based avatars
  const getIcon = () => {
    switch (result.type) {
      case 'track':
        return <MusicNoteIcon />;
      case 'album':
        return <AlbumIcon />;
      case 'artist':
        return <PersonIcon />;
      default:
        return assertNever(result.type, <MusicNoteIcon />);
    }
  };

  return (
    <DefaultSearchAvatar>
      {getIcon()}
    </DefaultSearchAvatar>
  );
};

export default ResultAvatar;
