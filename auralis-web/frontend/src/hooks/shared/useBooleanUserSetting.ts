import { useEffect, useState } from 'react';
import { getSettings, SETTINGS_CHANGED_EVENT, type UserSettings } from '@/services/settingsService';

type BooleanSettingKey = {
  [K in keyof UserSettings]: UserSettings[K] extends boolean ? K : never;
}[keyof UserSettings];

/**
 * One boolean user setting, for components outside the Settings dialog (#5676, #6411).
 *
 * Settings are fetched only inside the dialog, so anything else that obeys a switch needs this:
 * it reads the value once at mount, then follows the settingsService's change event. It starts at
 * `fallback` and stays there when the backend cannot be reached or the field is absent.
 */
export function useBooleanUserSetting(key: BooleanSettingKey, fallback = true): boolean {
  const [value, setValue] = useState(fallback);

  useEffect(() => {
    let cancelled = false;
    const read = (settings: UserSettings): boolean =>
      typeof settings[key] === 'boolean' ? settings[key] : fallback;

    getSettings()
      .then((settings) => {
        if (!cancelled) setValue(read(settings));
      })
      .catch(() => {
        /* keep the fallback */
      });

    const onChanged = (event: Event) => {
      setValue(read((event as CustomEvent<UserSettings>).detail));
    };
    window.addEventListener(SETTINGS_CHANGED_EVENT, onChanged);
    return () => {
      cancelled = true;
      window.removeEventListener(SETTINGS_CHANGED_EVENT, onChanged);
    };
  }, [key, fallback]);

  return value;
}
