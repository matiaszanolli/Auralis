// #6152: the lock must not resolve an Electron below the GHSA-jr5w-w6x2-84p9 fix
// (affects >=43.0.0-alpha.1 <43.8.1). Chromium/V8 security backports ship as
// patch releases with no advisory of their own, so the floor tracks the latest
// release taken (#6519: 43.8.12; 96445f9d9: 45.4.1); Dependabot's grouped desktop
// PR proposes the next.
//
// The floor's major must be the locked major: while the floor sat at 43.8.12
// under a 45.x lock, "a newer major is fine" passed any 44+ release, so a
// downgrade within the shipped line went unguarded. A major bump now fails here
// until the floor moves with it.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const MIN_ELECTRON = [45, 4, 1];

function parse(v) {
  const m = /^(\d+)\.(\d+)\.(\d+)/.exec(v);
  assert.ok(m, `unparseable electron version: ${v}`);
  return [Number(m[1]), Number(m[2]), Number(m[3])];
}

function atLeast(v, min) {
  for (let i = 0; i < 3; i++) {
    if (v[i] !== min[i]) return v[i] > min[i];
  }
  return true;
}

test('desktop/pnpm-lock.yaml resolves an Electron past the advisory fix', () => {
  const lock = fs.readFileSync(path.join(__dirname, 'pnpm-lock.yaml'), 'utf8');
  const versions = [...lock.matchAll(/^ {2}electron@(\d[^:\s]*):/gm)].map((m) => m[1]);
  assert.ok(versions.length > 0, 'no electron entry found in pnpm-lock.yaml');
  for (const version of new Set(versions)) {
    const parsed = parse(version);
    assert.ok(
      atLeast(parsed, MIN_ELECTRON),
      `electron@${version} is below ${MIN_ELECTRON.join('.')} (GHSA-jr5w-w6x2-84p9 and later backports)`,
    );
    assert.equal(
      parsed[0],
      MIN_ELECTRON[0],
      `electron@${version} is a new major: move MIN_ELECTRON to the release now taken`,
    );
  }
});

test('package.json range cannot resolve below the minimum either', () => {
  const pkg = JSON.parse(fs.readFileSync(path.join(__dirname, 'package.json'), 'utf8'));
  const range = pkg.devDependencies.electron;
  const floor = parse(range.replace(/^[\^~>=\s]+/, ''));
  assert.ok(
    atLeast(floor, MIN_ELECTRON),
    `package.json allows electron ${range}, below ${MIN_ELECTRON.join('.')}`,
  );
});
