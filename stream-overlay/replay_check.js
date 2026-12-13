/**
 * stream-overlay/replay_check.js
 *
 * GET|POST /replay/check
 *   Runs the whole replay-check sequence server-side over the existing obs-websocket
 *   connection, so the Stream Deck only needs ONE request instead of a 9-step multi-action:
 *
 *   start buffer (if not already running) -> warmup -> save -> wait for OBS to report the
 *   saved file's path -> stop buffer (only if we started it) -> point "Replay Check" at that
 *   file -> show source -> restart playback -> hide source.
 *
 * No file watcher needed: obs-websocket reports the exact path of the saved file.
 */

const fsp     = require('fs/promises');
const pathLib = require('path');

// ── Config ────────────────────────────────────────────────
const CLEANUP_PREFIX  = 'Replay';      // delete other files starting with this in the replay folder; null = off
const INPUT_NAME      = 'Replay Check';
const SCENE_NAME      = null;          // null = auto-detect the scene containing INPUT_NAME
const FILE_KEY        = 'local_file';  // Media Source. (VLC Video Source would need a playlist instead.)
const WARMUP_MS       = 3000;          // buffer needs to record something before saving
const SAVE_TIMEOUT_MS = 5000;          // fallback if the ReplayBufferSaved event never arrives
const PLAYBACK_MS     = 3000;          // how long the source stays visible

const sleep = ms => new Promise(r => setTimeout(r, ms));

// Deletes every other regular file in the same folder whose name starts with CLEANUP_PREFIX.
// Runs after the source points at the new file, so the previous file is no longer held open.
async function cleanupOldReplays(currentPath) {
  if (!CLEANUP_PREFIX) return;
  const dir     = pathLib.dirname(currentPath);
  const current = pathLib.basename(currentPath);
  let deleted = 0;
  for (const entry of await fsp.readdir(dir, { withFileTypes: true })) {
    if (!entry.isFile() || entry.name === current || !entry.name.startsWith(CLEANUP_PREFIX)) continue;
    try {
      await fsp.unlink(pathLib.join(dir, entry.name));
      deleted++;
    } catch (e) {
      console.warn(`[replay] could not delete ${entry.name}: ${e.code || e.message}`);  // e.g. EBUSY; next run retries
    }
  }
  if (deleted) console.log(`[replay] cleaned up ${deleted} old file(s)`);
}

// ── Helpers ───────────────────────────────────────────────
async function findScene(obs) {
  if (SCENE_NAME) return SCENE_NAME;
  const { scenes } = await obs.call('GetSceneList');
  for (const { sceneName } of scenes) {
    const { sceneItems } = await obs.call('GetSceneItemList', { sceneName });
    if (sceneItems.some(i => i.sourceName === INPUT_NAME)) return sceneName;
  }
  throw new Error(`"${INPUT_NAME}" is not in any scene (or is inside a group); set SCENE_NAME`);
}

async function setVisible(obs, sceneName, visible) {
  const { sceneItemId } = await obs.call('GetSceneItemId', { sceneName, sourceName: INPUT_NAME });
  await obs.call('SetSceneItemEnabled', { sceneName, sceneItemId, sceneItemEnabled: visible });
}

async function saveReplay(obs) {
  let onSaved;
  const saved = new Promise(resolve => {
    onSaved = ({ savedReplayPath }) => resolve(savedReplayPath);
    obs.on('ReplayBufferSaved', onSaved);   // listen BEFORE triggering the save
  });
  try {
    await obs.call('SaveReplayBuffer');
    const path = await Promise.race([saved, sleep(SAVE_TIMEOUT_MS).then(() => null)]);
    if (path) return path;
    const { savedReplayPath } = await obs.call('GetLastReplayBufferReplay');
    return savedReplayPath;
  } finally {
    obs.off('ReplayBufferSaved', onSaved);
  }
}

async function runReplayCheck(obs) {
  const scene = await findScene(obs);
  const { outputActive: wasActive } = await obs.call('GetReplayBufferStatus');

  if (!wasActive) {
    await obs.call('StartReplayBuffer');
    await sleep(WARMUP_MS);
  }

  let path;
  try {
    path = await saveReplay(obs);
  } finally {
    if (!wasActive) {
      try { await obs.call('StopReplayBuffer'); }
      catch (e) { console.warn('[replay] stop failed:', e.message); }
    }
  }

  await obs.call('SetInputSettings', {
    inputName: INPUT_NAME,
    inputSettings: { is_local_file: true, [FILE_KEY]: path },
  });

  try { await cleanupOldReplays(path); }
  catch (e) { console.warn('[replay] cleanup failed:', e.message); }

  await setVisible(obs, scene, true);
  try {
    await obs.call('TriggerMediaInputAction', {
      inputName: INPUT_NAME,
      mediaAction: 'OBS_WEBSOCKET_MEDIA_INPUT_ACTION_RESTART',
    });
  } catch (_) { /* source may auto-play on becoming active; not fatal */ }
  try {
    await sleep(PLAYBACK_MS);
  } finally {
    await setVisible(obs, scene, false);
  }
  return path;
}

// ── Route ─────────────────────────────────────────────────
module.exports = function registerReplayCheck(app, getObs) {
  let busy = false;

  app.all('/replay/check', async (_req, res) => {
    if (busy) return res.status(409).json({ ok: false, error: 'Replay check already running' });
    busy = true;
    try {
      const obs = await getObs();
      if (!obs) { busy = false; return res.status(503).json({ ok: false, error: 'OBS not connected' }); }
      res.status(202).json({ ok: true, started: true });   // Stream Deck doesn't need to wait
      const path = await runReplayCheck(obs);
      console.log(`[replay] played ${path}`);
    } catch (e) {
      console.warn('[replay] failed:', e.message);
      if (!res.headersSent) res.status(500).json({ ok: false, error: e.message });
    } finally {
      busy = false;
    }
  });
};
