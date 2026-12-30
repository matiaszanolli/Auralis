/**
 * Detail-view primary actions are the design-system primary Button as it is (#6749)
 *
 * Emotion derives the class name from the resolved styles, so a local sx
 * override gives the button a class the plain primitive does not have.
 */

import { describe, it, expect, vi } from 'vitest';
import PlayArrow from '@mui/icons-material/PlayArrow';
import { render, screen } from '@/test/test-utils';
import { Button } from '@/design-system';
import { AlbumActionButtons } from '../AlbumActionButtons';
import { DetailError } from '../DetailError';

const plainPrimaryClass = () => {
  const { unmount } = render(
    <Button variant="primary" startIcon={<PlayArrow />}>Reference</Button>
  );
  const className = screen.getByRole('button', { name: 'Reference' }).className;
  unmount();
  return className;
};

describe('detail-view primary actions (#6749)', () => {
  it('album Play carries no override', () => {
    const expected = plainPrimaryClass();
    render(
      <AlbumActionButtons
        isPlaying={false}
        isFavorite={false}
        savingFavorite={false}
        onPlay={vi.fn()}
        onPause={vi.fn()}
        onToggleFavorite={vi.fn()}
      />
    );

    expect(screen.getByRole('button', { name: 'Play Album' }).className).toBe(expected);
  });

  it('the error view Back button carries no override', () => {
    const expected = plainPrimaryClass();
    render(<DetailError title="Gone" backLabel="Back" onBack={vi.fn()} />);

    expect(screen.getByRole('button', { name: 'Back' }).className).toBe(expected);
  });
});
