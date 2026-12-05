/**
 * AlbumCharacterPane State Logic Tests
 *
 * Tests the top-level component state routing:
 * 1. Empty state — no track, no album fingerprint
 * 2. Loading state — isLoading=true
 * 3. Pending state — track playing, fingerprint not ready
 * 4. Full display — fingerprint available
 *
 * All sub-components and hooks are mocked to keep tests focused on branching logic.
 */

import { vi, describe, it, expect, beforeEach } from 'vitest';
import { render, screen } from '@/test/test-utils';
import type { AudioFingerprint } from '@/utils/fingerprintToGradient';

// ---------------------------------------------------------------------------
// Mock sub-components (render simple stubs with test IDs)
// ---------------------------------------------------------------------------

vi.mock('../FloatingParticles', () => ({
  FloatingParticles: ({ isAnimating }: any) => <div data-testid="floating-particles" data-animating={String(isAnimating)} />,
}));

vi.mock('../WaveformVisualization', () => ({
  WaveformVisualization: ({ isAnimating }: any) => <div data-testid="waveform-visualization" data-animating={String(isAnimating)} />,
}));

vi.mock('../GlowingArc', () => ({
  GlowingArc: ({ isAnimating }: any) => <div data-testid="glowing-arc" data-animating={String(isAnimating)} />,
}));

vi.mock('../CharacterTags', () => ({
  CharacterTags: ({ isAnimating }: any) => <div data-testid="character-tags" data-animating={String(isAnimating)} />,
}));

vi.mock('../EnergyField', () => ({
  EnergyField: ({ isAnimating }: any) => <div data-testid="energy-field" data-animating={String(isAnimating)} />,
}));

vi.mock('../RotatingDescription', () => ({
  RotatingDescription: () => <div data-testid="rotating-description" />,
}));

vi.mock('../PanePlaceholders', () => ({
  EmptyStatePane: ({ enhancementSection }: any) => (
    <div data-testid="empty-state-pane">{enhancementSection}</div>
  ),
  PendingStatePane: ({ enhancementSection, displayTitle }: any) => (
    <div data-testid="pending-state-pane">
      {enhancementSection}
      <span>{displayTitle}</span>
    </div>
  ),
  LoadingStatePane: ({ enhancementSection }: any) => (
    <div data-testid="loading-state-pane">{enhancementSection}</div>
  ),
  NoFingerprintPane: ({ enhancementSection }: any) => (
    <div data-testid="no-fingerprint-pane">{enhancementSection}</div>
  ),
}));

// ---------------------------------------------------------------------------
// Mock EnhancementToggle
// ---------------------------------------------------------------------------

vi.mock('@/components/shared/EnhancementToggle', () => ({
  EnhancementToggle: (props: any) => (
    <div data-testid="enhancement-toggle" data-enabled={props.isEnabled}>
      {props.label}
    </div>
  ),
}));

// ---------------------------------------------------------------------------
// Mock hooks
// ---------------------------------------------------------------------------

const mockUseEnhancementControl = vi.fn();
vi.mock('@/hooks/enhancement/useEnhancementControl', () => ({
  useEnhancementControl: () => mockUseEnhancementControl(),
}));

const mockUseTrackFingerprint = vi.fn();
vi.mock('@/hooks/fingerprint', () => ({
  useTrackFingerprint: (...args: any[]) => mockUseTrackFingerprint(...args),
}));

let mockDecay = { isAnimating: false, intensity: 0, isPlaying: false };
vi.mock('../usePlaybackWithDecay', () => ({
  usePlaybackWithDecay: () => mockDecay,
}));

let mockShowVisualizations = true;
vi.mock('@/hooks/shared/useShowVisualizations', () => ({
  useShowVisualizations: () => mockShowVisualizations,
}));

// ---------------------------------------------------------------------------
// Mock Redux selectors via react-redux useSelector
// ---------------------------------------------------------------------------

let mockIsPlaying = false;
let mockCurrentTrack: { id: number; title: string } | null = null;

// #5005: PlaybackSessionProvider (now mounted by test-utils' AllProviders)
// calls usePlayEnhanced() for real, which needs much more player.streaming
// Redux state than this file's hand-rolled useSelector fake below models.
// This component doesn't touch playback session state at all, so mock it
// directly rather than deep-replicating streaming state shape — matches
// this file's own "keep tests focused" intent. useEnhancementControl is
// already mocked above (`mockUseEnhancementControl`) — reuse that one
// rather than adding a second, conflicting mock for the same module.
vi.mock('@/hooks/enhancement/usePlayEnhanced', () => ({
  usePlayEnhanced: () => ({
    playEnhanced: vi.fn(),
    playNormal: vi.fn(),
    seekTo: vi.fn(),
    pausePlayback: vi.fn(),
    resumePlayback: vi.fn(),
    stopPlayback: vi.fn(),
    setVolume: vi.fn(),
    isStreaming: false,
    streamingState: 'idle',
    processedChunks: 0,
    totalChunks: 0,
    currentTime: 0,
    isPaused: false,
    isSeeking: false,
    error: null,
  }),
}));

vi.mock('react-redux', async () => {
  const actual = await vi.importActual<typeof import('react-redux')>('react-redux');
  return {
    ...actual,
    useSelector: (selector: any) => {
      // Match selectors by reference-checking their string representation
      // is unreliable — instead, call the selector with a fake state and
      // determine which value it wants based on the key it accesses.
      const fakeState = {
        player: {
          isPlaying: mockIsPlaying,
          currentTrack: mockCurrentTrack,
        },
        // #5005: PlaybackSessionProvider (now mounted by test-utils'
        // AllProviders) reads selectQueueTracks/selectCurrentIndex
        // unconditionally — an empty, neutral queue is enough since this
        // component doesn't itself consume queue state.
        queue: {
          tracks: [],
          currentIndex: -1,
        },
      };
      return selector(fakeState);
    },
  };
});

// ---------------------------------------------------------------------------
// Mock computeAlbumCharacter
// ---------------------------------------------------------------------------

vi.mock('@/utils/albumCharacterDescriptors', () => ({
  computeAlbumCharacter: () => ({
    tags: [{ label: 'Warm', category: 'Tone' }],
    energyLevel: 0.6,
    description: 'A warm track',
    rotatingDescriptions: ['Warm and mellow', 'Smooth vibes'],
  }),
}));

// ---------------------------------------------------------------------------
// Import component under test AFTER all mocks are set up
// ---------------------------------------------------------------------------

import { AlbumCharacterPane } from '../AlbumCharacterPane';

// ---------------------------------------------------------------------------
// Test helpers
// ---------------------------------------------------------------------------

const makeFakeFingerprint = (): AudioFingerprint =>
  ({
    spectral_centroid: 0.5,
    spectral_bandwidth: 0.4,
    spectral_rolloff: 0.6,
    spectral_contrast: 0.3,
    mfcc_mean: 0.5,
    chroma_mean: 0.7,
    rms_energy: 0.8,
  }) as unknown as AudioFingerprint;

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

describe('AlbumCharacterPane', () => {
  beforeEach(() => {
    vi.clearAllMocks();

    // Default hook returns
    mockUseEnhancementControl.mockReturnValue({
      enabled: false,
      setEnabled: vi.fn(),
    });

    mockUseTrackFingerprint.mockReturnValue({
      fingerprint: null,
      trackTitle: null,
      artist: null,
      isLoading: false,
      isPending: false,
      error: null,
    });

    // Default Redux state
    mockIsPlaying = false;
    mockCurrentTrack = null;
    mockDecay = { isAnimating: false, intensity: 0, isPlaying: false };
    mockShowVisualizations = true;
  });

  // -------------------------------------------------------------------------
  // State 1: Empty
  // -------------------------------------------------------------------------

  describe('Empty state', () => {
    it('renders EmptyStatePane when no fingerprint and no playing track', () => {
      render(<AlbumCharacterPane />);

      expect(screen.getByTestId('empty-state-pane')).toBeInTheDocument();
      expect(screen.queryByTestId('loading-state-pane')).not.toBeInTheDocument();
      expect(screen.queryByTestId('pending-state-pane')).not.toBeInTheDocument();
    });

    it('renders EmptyStatePane when fingerprint is explicitly null', () => {
      render(<AlbumCharacterPane fingerprint={null} />);

      expect(screen.getByTestId('empty-state-pane')).toBeInTheDocument();
    });
  });

  // -------------------------------------------------------------------------
  // State 2: Loading
  // -------------------------------------------------------------------------

  describe('Loading state', () => {
    it('renders LoadingStatePane when isLoading is true', () => {
      render(<AlbumCharacterPane isLoading={true} />);

      expect(screen.getByTestId('loading-state-pane')).toBeInTheDocument();
      expect(screen.queryByTestId('empty-state-pane')).not.toBeInTheDocument();
    });

    it('renders LoadingStatePane when playing track is loading', () => {
      mockCurrentTrack = { id: 1, title: 'Test' };

      mockUseTrackFingerprint.mockReturnValue({
        fingerprint: null,
        trackTitle: null,
        artist: null,
        isLoading: true,
        isPending: false,
        error: null,
      });

      render(<AlbumCharacterPane />);

      expect(screen.getByTestId('loading-state-pane')).toBeInTheDocument();
    });
  });

  // -------------------------------------------------------------------------
  // State 3: Pending (track playing, fingerprint being generated)
  // -------------------------------------------------------------------------

  describe('Pending state', () => {
    it('renders PendingStatePane when track is playing but fingerprint is pending', () => {
      mockCurrentTrack = { id: 42, title: 'My Track' };

      mockUseTrackFingerprint.mockReturnValue({
        fingerprint: null,
        trackTitle: null,
        artist: null,
        isLoading: false,
        isPending: true,
        error: null,
      });

      render(<AlbumCharacterPane />);

      expect(screen.getByTestId('pending-state-pane')).toBeInTheDocument();
      expect(screen.queryByTestId('empty-state-pane')).not.toBeInTheDocument();
      expect(screen.queryByTestId('loading-state-pane')).not.toBeInTheDocument();
    });
  });

  // -------------------------------------------------------------------------
  // State 4: Full display
  // -------------------------------------------------------------------------

  describe('Full display', () => {
    it('renders visualization components when fingerprint prop is provided', () => {
      const fingerprint = makeFakeFingerprint();
      render(<AlbumCharacterPane fingerprint={fingerprint} />);

      expect(screen.getByTestId('waveform-visualization')).toBeInTheDocument();
      expect(screen.getByTestId('glowing-arc')).toBeInTheDocument();
      expect(screen.getByTestId('character-tags')).toBeInTheDocument();
      expect(screen.getByTestId('energy-field')).toBeInTheDocument();
      expect(screen.getByTestId('rotating-description')).toBeInTheDocument();
      expect(screen.getByTestId('floating-particles')).toBeInTheDocument();
    });

    describe('Show visualizations switch (#6463)', () => {
      const animated = ['waveform-visualization', 'glowing-arc', 'character-tags', 'energy-field'];

      it('animates the pane while playing with visualizations on', () => {
        mockDecay = { isAnimating: true, intensity: 1, isPlaying: true };

        render(<AlbumCharacterPane fingerprint={makeFakeFingerprint()} />);

        for (const id of animated) {
          expect(screen.getByTestId(id)).toHaveAttribute('data-animating', 'true');
        }
        expect(screen.getByTestId('floating-particles')).toHaveAttribute('data-animating', 'true');
      });

      it('stops every animation and drops the particles with visualizations off', () => {
        mockDecay = { isAnimating: true, intensity: 1, isPlaying: true };
        mockShowVisualizations = false;

        render(<AlbumCharacterPane fingerprint={makeFakeFingerprint()} />);

        for (const id of animated) {
          expect(screen.getByTestId(id)).toHaveAttribute('data-animating', 'false');
        }
        expect(screen.queryByTestId('floating-particles')).not.toBeInTheDocument();
      });
    });

    it('shows "Album Character" heading when displaying album fingerprint', () => {
      const fingerprint = makeFakeFingerprint();
      render(<AlbumCharacterPane fingerprint={fingerprint} albumTitle="Test Album" />);

      expect(screen.getByText('Album Character')).toBeInTheDocument();
      expect(screen.getByText('Test Album')).toBeInTheDocument();
    });

    it('shows "Track Character" heading when a track is playing', () => {
      mockCurrentTrack = { id: 1, title: 'Playing Track' };

      mockUseTrackFingerprint.mockReturnValue({
        fingerprint: makeFakeFingerprint(),
        trackTitle: 'Playing Track',
        artist: 'Test Artist',
        isLoading: false,
        isPending: false,
        error: null,
      });

      render(<AlbumCharacterPane />);

      expect(screen.getByText('Track Character')).toBeInTheDocument();
    });

    it('renders mood discovery prompt in full display', () => {
      const fingerprint = makeFakeFingerprint();
      render(<AlbumCharacterPane fingerprint={fingerprint} />);

      expect(screen.getByText(/Explore mood-based discovery/)).toBeInTheDocument();
    });
  });

  // -------------------------------------------------------------------------
  // EnhancementToggle presence
  // -------------------------------------------------------------------------

  describe('EnhancementToggle', () => {
    it('renders EnhancementToggle in empty state', () => {
      render(<AlbumCharacterPane />);

      expect(screen.getByTestId('enhancement-toggle')).toBeInTheDocument();
    });

    it('renders EnhancementToggle in loading state', () => {
      render(<AlbumCharacterPane isLoading={true} />);

      expect(screen.getByTestId('enhancement-toggle')).toBeInTheDocument();
    });

    it('renders EnhancementToggle in full display', () => {
      const fingerprint = makeFakeFingerprint();
      render(<AlbumCharacterPane fingerprint={fingerprint} />);

      expect(screen.getByTestId('enhancement-toggle')).toBeInTheDocument();
    });

    it('passes enabled state from useEnhancementControl to EnhancementToggle', () => {
      mockUseEnhancementControl.mockReturnValue({
        enabled: true,
        setEnabled: vi.fn(),
      });

      const fingerprint = makeFakeFingerprint();
      render(<AlbumCharacterPane fingerprint={fingerprint} />);

      const toggle = screen.getByTestId('enhancement-toggle');
      expect(toggle).toHaveAttribute('data-enabled', 'true');
    });

    it('does NOT remount the enhancement subtree when toggle flips (#2760)', () => {
      // Pre-fix the section was `const EnhancementSection = useCallback(() =>
      // <Box>...</Box>, [isEnhancementEnabled, onEnhancementToggle])`. When
      // the toggle flipped, useCallback returned a new function reference;
      // React saw a new "component type" and unmounted+remounted the whole
      // subtree (losing state, focus, animation). Post-fix the section is
      // inline JSX — same DOM node persists across the toggle.
      mockUseEnhancementControl.mockReturnValue({
        enabled: false,
        setEnabled: vi.fn(),
      });

      const fingerprint = makeFakeFingerprint();
      const { rerender } = render(<AlbumCharacterPane fingerprint={fingerprint} />);
      const toggleBefore = screen.getByTestId('enhancement-toggle');
      expect(toggleBefore).toHaveAttribute('data-enabled', 'false');

      // Flip the toggle by changing what the hook returns, then re-render.
      mockUseEnhancementControl.mockReturnValue({
        enabled: true,
        setEnabled: vi.fn(),
      });
      rerender(<AlbumCharacterPane fingerprint={fingerprint} />);

      const toggleAfter = screen.getByTestId('enhancement-toggle');
      expect(toggleAfter).toHaveAttribute('data-enabled', 'true');
      // The DOM node must be the SAME identity — if React unmounted and
      // remounted the subtree, this would be a different node.
      expect(toggleAfter).toBe(toggleBefore);
    });
  });
});
