-- Migration v034 to v035
-- Add user_settings.single_key_shortcuts. Date: 2026-12-04
--
-- #6411: the m / 1 / 2 / 3 / / / ? window-level shortcuts have no modifier, so WCAG 2.1.4
-- (Level A) needs a way to turn them off. The Interface settings switch persists here;
-- existing rows keep the shortcuts on, as before.
--
-- Fresh installs already have the column: the runner skips "duplicate column".

ALTER TABLE user_settings ADD COLUMN single_key_shortcuts BOOLEAN NOT NULL DEFAULT 1;
