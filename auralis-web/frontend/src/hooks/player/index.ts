/**
 * Player hooks barrel. Other player hooks are imported from their own modules.
 *
 * Use Redux selectors (playerSlice / queueSlice) as the single source of
 * truth for playback state. Transport control goes through
 * PlaybackSessionContext (contexts/PlaybackSessionContext.tsx), which wraps
 * usePlayEnhanced once and is shared by Player.tsx and the global keyboard
 * shortcuts.
 */

export { usePlayTrack } from './usePlayTrack';
