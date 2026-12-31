'use strict';

const { execFile } = require('node:child_process');

// Default drain, lifespan and checkpoint allowance total 50 s. Leave 5 s for exit.
const BACKEND_KILL_GRACE_MS = 55_000;

/**
 * Stop the spawned backend: SIGTERM, then SIGKILL (child and its process group) once the grace
 * period passes without an exit. Resolves when the child has exited or been killed, so a quitting
 * app can wait for it instead of exiting first and leaving the SIGKILL timer to die with it (#5992).
 *
 * `killed` is not consulted: Node sets it as soon as a signal was *sent*, which is true right
 * after the SIGTERM, so a `!child.killed` guard on the escalation never lets it run. A child that
 * has already exited has a non-null exitCode or signalCode.
 *
 * @param {import('node:child_process').ChildProcess | null} child
 * @param {{ graceMs: number, killGroup?: (pid: number) => void, log?: (msg: string) => void }} options
 * @returns {Promise<void>}
 */
function terminateBackend(child, { graceMs, killGroup, log = () => {} }) {
  if (!child?.pid) return Promise.resolve();
  const finishGroup = () => {
    try {
      killGroup?.(child.pid);
    } catch (error) {
      if (error.code !== 'ESRCH') log(`Could not stop backend process group: ${error.message}`);
    }
  };
  if (child.exitCode !== null || child.signalCode !== null) {
    finishGroup();
    return Promise.resolve();
  }
  if (process.platform === 'win32') {
    // The packaged executable may be a PyInstaller parent. Terminate its
    // tree before the parent PID disappears.
    return new Promise((resolve, reject) => {
      execFile('taskkill', ['/PID', String(child.pid), '/T', '/F'], { timeout: graceMs }, (error) => {
        if (error && child.exitCode === null && child.signalCode === null) reject(error);
        else resolve();
      });
    });
  }
  return new Promise((resolve, reject) => {
    let timer;
    let escalated = false;
    const onExit = () => {
      clearTimeout(timer);
      if (!escalated) finishGroup();
      resolve();
    };
    child.once('exit', onExit);
    child.kill('SIGTERM');
    timer = setTimeout(() => {
      escalated = true;
      log('Backend still running after SIGTERM, sending SIGKILL...');
      child.kill('SIGKILL');
      finishGroup();
      timer = setTimeout(() => {
        child.removeListener('exit', onExit);
        reject(new Error(`Backend process ${child.pid} did not exit`));
      }, 5000);
    }, graceMs);
  });
}

module.exports = { BACKEND_KILL_GRACE_MS, terminateBackend };
