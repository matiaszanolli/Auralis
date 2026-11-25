'use strict';

const { APP_PORT } = require('./url-safety');

// The backend is spawned with `env: { ...process.env, ... }` — the entire
// parent environment is inherited unfiltered. `is_dev_mode()`
// (auralis-web/backend/config/app.py) treats an ambient AURALIS_DEV_MODE=1
// left exported in the launching shell (a leftover dev session, a global
// dotfile export) exactly the same as an explicit `--dev` flag: it silently
// re-widens the CORS/WebSocket origin allowlist and re-enables Swagger/
// ReDoc/OpenAPI in what is otherwise a packaged production launch (#4898,
// completing the defense #4350/#4802 established).
//
// A packaged build never passes `--dev` in pythonArgs, so the only guard
// available to the *production* spawn path is to explicitly clear whatever
// AURALIS_DEV_MODE the parent shell happened to have set.
//
// AURALIS_PORT is pinned the same way (#6170): the backend honours it, but Electron health-checks,
// loads and trusts APP_ORIGIN, so an AURALIS_PORT exported in the launching shell would move the
// backend while the privileged window kept trusting whatever listens on 8765.
//
// The development spawn path sets it to '1' instead (#5373). The renderer is
// served from the Vite dev server on :3000 and its WebSocket handshake carries
// that Origin; the backend's origin allowlist admits :3000 only in dev mode,
// and the dev spawn passes no `--dev` flag, so without this the socket closed
// with 1008 and nothing pointed at the cause.

/**
 * Return the env object to pass to the spawned backend process.
 *
 * @param {NodeJS.ProcessEnv} baseEnv - the parent environment (`process.env`)
 * @param {boolean} isDevelopment - true for the development spawn path
 * @returns {NodeJS.ProcessEnv} a new env object; never mutates `baseEnv`
 */
function buildBackendEnv(baseEnv, isDevelopment) {
  const env = { ...baseEnv };
  // Production: never let an ambient AURALIS_DEV_MODE reach the backend.
  // Development: always on, so the :3000 renderer's origin is admitted.
  env.AURALIS_DEV_MODE = isDevelopment ? '1' : '0';
  env.AURALIS_PORT = String(APP_PORT);
  if (!isDevelopment && baseEnv.FLATPAK_ID && baseEnv.XDG_CACHE_HOME) {
    // Flatpak can mount both the wrapper's TMPDIR and /tmp with noexec.
    // PyInstaller loads its extracted libraries from the app's private cache.
    env.TMPDIR = baseEnv.XDG_CACHE_HOME;
  }
  return env;
}

module.exports = { buildBackendEnv };
