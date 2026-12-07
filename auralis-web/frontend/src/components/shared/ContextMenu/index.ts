/**
 * ContextMenu Module
 *
 * Unified context menu system for tracks, albums, artists, playlists
 * Includes main component, hook, and action generators
 */

export { default as ContextMenu } from './ContextMenu';

export { useContextMenu } from './useContextMenu';

export {
  getTrackContextActions,
  getArtistContextActions,
  getPlaylistContextActions,
} from './contextMenuActions';
export type { ContextMenuAction } from './contextMenuActions';
