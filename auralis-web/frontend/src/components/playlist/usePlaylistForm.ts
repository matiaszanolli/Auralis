import { useState, useEffect, useCallback, type KeyboardEvent } from 'react';
import { failureMessage } from '@/utils/errorGuards';
import type { Playlist } from '@/services/playlistService';
import { useToast } from '@/components/shared/Toast';

export interface PlaylistFields {
  name: string;
  description: string;
}

interface UsePlaylistFormProps<T> {
  /** Prefills the fields. Leave out when creating: the form then clears when it closes. */
  playlist?: Playlist | null;
  /** Words the success and failure toasts. */
  action: 'create' | 'update';
  /** The request; receives trimmed fields. */
  submit: (fields: PlaylistFields) => Promise<T>;
  /** Runs after the success toast and before the dialog closes. */
  onSubmitted?: (result: T) => void;
  onClose: () => void;
}

/** Form state shared by the create and edit playlist dialogs. */
export function usePlaylistForm<T>({
  playlist,
  action,
  submit,
  onSubmitted,
  onClose,
}: UsePlaylistFormProps<T>) {
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [loading, setLoading] = useState(false);
  const { success, error } = useToast();
  const clearsOnClose = action === 'create';

  useEffect(() => {
    if (playlist) {
      setName(playlist.name);
      setDescription(playlist.description || '');
    }
  }, [playlist]);

  const close = useCallback(() => {
    if (clearsOnClose) {
      setName('');
      setDescription('');
    }
    onClose();
  }, [clearsOnClose, onClose]);

  const handleSubmit = useCallback(async () => {
    if (!name.trim()) {
      error('Please enter a playlist name');
      return;
    }

    setLoading(true);
    try {
      const result = await submit({ name: name.trim(), description: description.trim() });
      success(`Playlist "${name}" ${action}d successfully`);
      onSubmitted?.(result);
      close();
    } catch (err) {
      error(failureMessage(`Failed to ${action} playlist`, err));
    } finally {
      setLoading(false);
    }
  }, [name, description, action, submit, onSubmitted, close, success, error]);

  const handleClose = useCallback(() => {
    if (!loading) close();
  }, [loading, close]);

  const handleKeyPress = useCallback(
    (e: KeyboardEvent) => {
      if (e.key === 'Enter' && name.trim() && !loading) {
        handleSubmit();
      }
    },
    [name, loading, handleSubmit]
  );

  return {
    name,
    setName,
    description,
    setDescription,
    loading,
    handleSubmit,
    handleClose,
    handleKeyPress,
  };
}
