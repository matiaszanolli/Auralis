import { TrackCountBox, TrackCountText } from './PlaylistDialog.styles';

interface TrackCountNoteProps {
  count: number;
  /** What follows "N tracks", e.g. "in this playlist". */
  suffix: string;
}

/** TrackCountNote - Boxed "N tracks ..." line under the playlist form fields */
export const TrackCountNote = ({ count, suffix }: TrackCountNoteProps) => (
  <TrackCountBox>
    <TrackCountText>
      {count} track{count !== 1 ? 's' : ''} {suffix}
    </TrackCountText>
  </TrackCountBox>
);
