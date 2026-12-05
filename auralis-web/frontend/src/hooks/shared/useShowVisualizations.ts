import { useBooleanUserSetting } from './useBooleanUserSetting';

/**
 * The "Show visualizations" setting, for components outside the Settings dialog (#5676).
 *
 * Settings are fetched only inside the dialog, so the ambient background had nothing to read the
 * switch from and it persisted a value that changed nothing. It defaults to true until the first
 * answer arrives, and when the backend cannot be reached.
 */
export function useShowVisualizations(): boolean {
  return useBooleanUserSetting('show_visualizations');
}
