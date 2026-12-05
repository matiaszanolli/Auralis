
import {
  Box,
  FormControl,
  InputLabel,
  Select,
  MenuItem,
  Switch,
  FormControlLabel,
  Divider
} from '@mui/material';
import { useTheme } from '@/contexts/ThemeContext';
import type { ThemeMode } from '@/theme/semanticTheme';
import type { OnSettingChange } from '@/services/settingsService';
import { SectionContainer, SectionDescription } from '@/components/library/Styles/Dialog.styles';

interface InterfaceSettingsPanelProps {
  showVisualizations: boolean;
  miniPlayerOnClose: boolean;
  singleKeyShortcuts: boolean;
  onSettingChange: OnSettingChange;
}

/**
 * InterfaceSettingsPanel - UI and theme settings
 *
 * Manages:
 * - Theme selection (dark/light) — the live ThemeContext mode, not a stored string (#6019)
 * - Visualizations toggle
 * - Mini player on close toggle
 * - Single-key shortcuts toggle (WCAG 2.1.4, #6411)
 */
export const InterfaceSettingsPanel = ({
  showVisualizations,
  miniPlayerOnClose,
  singleKeyShortcuts,
  onSettingChange
}: InterfaceSettingsPanelProps) => {
  const { mode, setTheme } = useTheme();

  const handleThemeChange = (next: ThemeMode) => {
    setTheme(next);
    onSettingChange('theme', next);
  };

  return (
    <Box>
      <SectionContainer>
        <FormControl fullWidth>
          <InputLabel id="settings-interface-theme-label">Theme</InputLabel>
          <Select
            labelId="settings-interface-theme-label"
            value={mode}
            onChange={(e) => handleThemeChange(e.target.value)}
            label="Theme"
          >
            <MenuItem value="dark">Dark</MenuItem>
            <MenuItem value="light">Light</MenuItem>
          </Select>
        </FormControl>
      </SectionContainer>

      <Divider sx={{ my: 3 }} />

      <SectionContainer>
        <FormControlLabel
          control={
            <Switch
              checked={showVisualizations}
              onChange={(e) => onSettingChange('show_visualizations', e.target.checked)}
            />
          }
          label="Show visualizations"
        />
        <SectionDescription>
          Display audio visualizations and waveforms
        </SectionDescription>
      </SectionContainer>

      <Divider sx={{ my: 3 }} />

      <SectionContainer>
        <FormControlLabel
          control={
            <Switch
              checked={miniPlayerOnClose}
              onChange={(e) => onSettingChange('mini_player_on_close', e.target.checked)}
            />
          }
          label="Mini player on close"
        />
        <SectionDescription>
          Show mini player when closing main window
        </SectionDescription>
      </SectionContainer>

      <Divider sx={{ my: 3 }} />

      <SectionContainer>
        <FormControlLabel
          control={
            <Switch
              checked={singleKeyShortcuts}
              onChange={(e) => onSettingChange('single_key_shortcuts', e.target.checked)}
            />
          }
          label="Single-key shortcuts"
        />
        <SectionDescription>
          Letter, number and punctuation shortcuts (M, 1, 2, 3, /, ?). Turn off if speech control or
          accidental key presses trigger them; shortcuts with a modifier key keep working
        </SectionDescription>
      </SectionContainer>
    </Box>
  );
};

export default InterfaceSettingsPanel;
