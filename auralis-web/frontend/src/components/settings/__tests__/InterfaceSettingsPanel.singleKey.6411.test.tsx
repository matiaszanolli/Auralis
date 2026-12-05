/**
 * The Interface panel carries the single-key shortcuts switch (#6411)
 */

import { describe, it, expect, vi } from 'vitest';
import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { render } from '@/test/test-utils';
import { InterfaceSettingsPanel } from '../InterfaceSettingsPanel';

const renderPanel = (singleKeyShortcuts: boolean) => {
  const onSettingChange = vi.fn();
  render(
    <InterfaceSettingsPanel
      showVisualizations
      miniPlayerOnClose={false}
      singleKeyShortcuts={singleKeyShortcuts}
      onSettingChange={onSettingChange}
    />
  );
  return onSettingChange;
};

describe('InterfaceSettingsPanel single-key shortcuts switch (#6411)', () => {
  it('reflects the stored value', () => {
    renderPanel(false);

    expect(screen.getByRole('switch', { name: 'Single-key shortcuts' })).not.toBeChecked();
  });

  it('records turning it off', async () => {
    const user = userEvent.setup();
    const onSettingChange = renderPanel(true);

    await user.click(screen.getByRole('switch', { name: 'Single-key shortcuts' }));

    expect(onSettingChange).toHaveBeenCalledWith('single_key_shortcuts', false);
  });
});
