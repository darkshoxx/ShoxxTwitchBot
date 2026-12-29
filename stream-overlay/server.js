/**
 * stream-overlay/server.js
 *
 * POST /event                        — bot pushes any event
 * POST /toggle/:source               — Stream Deck toggles notescam / livesplit
 * POST /refresh                      — refresh all OBS browser sources (and reload connected clients)
 * GET  /layout                       — current layout state
 * POST /test/:type                   — dev helpers
 *
 * Access: requests from this machine are allowed. Any other device needs the shared
 * key from the environment variable OVERLAY_KEY and then reaches the bingo pages only.
 * Every route that changes something is POST only.
 *
 * Layout state drives both:
 *   1. OBS scene visibility (via obs-websocket)
 *   2. WebSocket broadcast so HTML overlays reflow animated positions
 */

const express = require('express');
const http    = require('http');
const { WebSocketServer } = require('ws');
const path    = require('path');

// obs-websocket-js v5 (npm install obs-websocket-js)
let OBSWebSocket;
try { ({ default: OBSWebSocket } = require('obs-websocket-js')); } catch (_) {}

// ── Access control ────────────────────────────────────────
// This machine: everything. Other devices: only with the shared key, and then only
// what the bingo pages need. The key comes from the environment and is never in the repo.
const crypto = require('crypto');
const OVERLAY_KEY = (process.env.OVERLAY_KEY || '').trim();
const KEY_COOKIE  = 'overlay_key';
const REMOTE_PAGES  = new Set(['/bingo-plugboard', '/bingo-called', '/bingo-board']);
const REMOTE_STATIC = new Set(['/css/tokens.css', '/css/theme.css', '/js/ws-client.js']);

function isLocal(req) {
  const addr = req.socket.remoteAddress || '';
  return addr === '::1' || addr.startsWith('127.') || addr.startsWith('::ffff:127.');
}

function keyMatches(candidate) {
  if (!OVERLAY_KEY || typeof candidate !== 'string') return false;
  const a = crypto.createHash('sha256').update(candidate).digest();
  const b = crypto.createHash('sha256').update(OVERLAY_KEY).digest();
  return crypto.timingSafeEqual(a, b);
}

function cookieKey(req) {
  for (const part of (req.headers.cookie || '').split(';')) {
    const i = part.indexOf('=');
    if (i > -1 && part.slice(0, i).trim() === KEY_COOKIE) {
      try { return decodeURIComponent(part.slice(i + 1).trim()); } catch (_) { return null; }
    }
  }
  return null;
}

// Browsers send an Origin header when a page calls a server. Only this server's own
// pages may do that. Callers without the header (the bot, the Stream Deck) pass.
function originOk(req) {
  const origin = req.headers.origin;
  if (!origin) return true;
  return origin.toLowerCase() === `http://${req.headers.host || ''}`.toLowerCase();
}

// A request must be addressed to this PC by one of its own names or addresses. Without this,
// a foreign web address that is made to point at this PC (DNS rebinding) would pass the
// origin check above, because its Origin and its Host are the same foreign name.
// More names can be allowed with OVERLAY_HOSTS in .env (comma separated, without the port).
const os = require('os');
const EXTRA_HOSTS = (process.env.OVERLAY_HOSTS || '').split(',')
  .map(name => name.trim().toLowerCase()).filter(Boolean);

function ownHostNames() {
  const pcName = os.hostname().toLowerCase();
  const names = new Set(['localhost', '127.0.0.1', '[::1]', pcName, `${pcName}.local`, ...EXTRA_HOSTS]);
  // read on every request: the PC's network address can change while the server runs
  for (const addresses of Object.values(os.networkInterfaces())) {
    for (const entry of addresses || []) {
      const address = entry.address.split('%')[0].toLowerCase();
      names.add(entry.family === 'IPv6' ? `[${address}]` : address);
    }
  }
  return names;
}

function hostOk(req) {
  const host = (req.headers.host || '').toLowerCase();
  const colon = host.lastIndexOf(':');
  const nameEnd = host.startsWith('[') ? host.indexOf(']') + 1 : (colon === -1 ? host.length : colon);
  const port = host.slice(nameEnd + 1);
  if (port && Number(port) !== req.socket.localPort) return false;
  return ownHostNames().has(host.slice(0, nameEnd));
}

function remoteAllowed(req) {
  if (req.method === 'GET' && (REMOTE_PAGES.has(req.path) || REMOTE_STATIC.has(req.path))) return true;
  return /^\/bingo\/[a-z]+$/.test(req.path);
}

function accessGate(req, res, next) {
  if (!hostOk(req)) return res.status(403).json({ error: 'Forbidden host' });
  if (!originOk(req)) return res.status(403).json({ error: 'Forbidden origin' });
  if (isLocal(req)) return next();

  // First visit from another device: the link to a bingo page carries the key.
  // It is stored in a cookie and removed from the address.
  if (req.method === 'GET' && REMOTE_PAGES.has(req.path) && keyMatches(req.query.key)) {
    res.setHeader('Set-Cookie',
      `${KEY_COOKIE}=${encodeURIComponent(OVERLAY_KEY)}; Path=/; HttpOnly; SameSite=Lax; Max-Age=31536000`);
    return res.redirect(req.path);
  }
  if (!keyMatches(cookieKey(req)) || !remoteAllowed(req)) return res.status(403).json({ error: 'Forbidden' });
  next();
}

function wsAllowed({ req }) {
  return hostOk(req) && originOk(req) && (isLocal(req) || keyMatches(cookieKey(req)));
}

const app    = express();
const server = http.createServer(app);
const wss    = new WebSocketServer({ server, verifyClient: wsAllowed });
const PORT   = 3000;

const fs = require('fs');

// ── Layout state (single source of truth) ────────────────
const layout = { notescam: false, livesplit: false, queue_open: false };

// ── Bingo state ───────────────────────────────────────────
const LABELS_FILE = path.join(__dirname, '..', 'data', 'bingo-labels.txt');

function loadLabels() {
  try {
    return fs.readFileSync(LABELS_FILE, 'utf8')
      .split('\n')
      .map(l => l.trim())
      .filter(Boolean);
  } catch (_) { return []; }
}

const bingo = {
  labels: loadLabels(),   // all possible labels
  called: new Set(),      // labels currently toggled on
};

function bingoSnapshot() {
  return {
    type: 'bingo',
    labels: bingo.labels,
    called: [...bingo.called],
  };
}

// ── OBS connection ────────────────────────────────────────
let obs = null;
async function connectOBS() {
  if (!OBSWebSocket) { console.warn('[obs] obs-websocket-js not installed, skipping'); return; }
  obs = new OBSWebSocket();
  try {
    await obs.connect('ws://localhost:4455', process.env.OBS_PW);
    console.log('[obs] connected');

    // The notescam frame starts in the state the notescam source has in OBS
    await syncNotescamFromOBS();

    // --- Add the refresh routine here ---
    await refreshBrowserSources();

  } catch (e) {
    console.warn('[obs] could not connect:', e.message);
    obs = null;
  }
}

async function refreshBrowserSources() {
  if (!obs) {
    console.warn('[obs] Not connected, skipping browser source refresh');
    return { ok: false, error: 'OBS not connected' };
  }
  try {
    // 1. Get a list of all inputs in OBS
    const { inputs } = await obs.call('GetInputList');

    // 2. Filter for browser sources ('browser_source' is the internal OBS id)
    const browserInputs = inputs.filter(input => input.inputKind === 'browser_source');

    console.log(`[obs] Refreshing ${browserInputs.length} browser sources...`);

    // 3. Fire the refresh command for each one
    for (const input of browserInputs) {
      await obs.call('PressInputPropertiesButton', {
        inputName: input.inputName,
        propertyName: 'refreshnocache' // Tells OBS to click the "Refresh cache of current page" button
      });
    }
    console.log('[obs] All browser sources refreshed successfully.');
    return { ok: true, count: browserInputs.length };
  } catch (err) {
    console.error('[obs] Failed to refresh browser sources:', err.message);
    return { ok: false, error: err.message };
  }
}

// OBS scene names for the two toggleable sources
// Set these to whatever your OBS scenes are actually called
const OBS_SCENES = {
  notescam:  '4 Notescam SOURCE',
  livesplit: 'Livesplit Scene',
};
const NOTESCAM_SCENE = '00 Notescam';   // the scene that holds the notescam source

// async function setOBSSceneVisible(sceneName, visible) {
//   if (!obs) return;
//   try {
//     await obs.call('SetSceneItemEnabled', {
//       sceneName: '00 Notescam',        // your parent scene name
//       sceneItemId: sceneName,   // if using nested scenes; adjust as needed
//       sceneItemEnabled: visible,
//     });
//   } catch (e) {
//     console.warn('[obs] setVisible failed:', e.message);
//   }
// }

async function setSourceVisible(sceneName, sourceName, visible) {
  if (!obs) return;
  try {
    const { sceneItems } = await obs.call('GetSceneItemList', { sceneName });
    const item = sceneItems.find(i => i.sourceName === sourceName);
    if (!item) { console.warn(`[obs] source "${sourceName}" not found in "${sceneName}"`); return; }
    await obs.call('SetSceneItemEnabled', {
      sceneName,
      sceneItemId: item.sceneItemId,
      sceneItemEnabled: visible,
    });
  } catch (e) {
    console.warn('[obs] setSourceVisible failed:', e.message);
  }
}

// Is the notescam source switched on in OBS? null when OBS cannot say (not connected, source not found).
async function notescamVisibleInOBS() {
  if (!obs) return null;
  try {
    const { sceneItems } = await obs.call('GetSceneItemList', { sceneName: NOTESCAM_SCENE });
    const item = sceneItems.find(i => i.sourceName === OBS_SCENES.notescam);
    return item ? Boolean(item.sceneItemEnabled) : null;
  } catch (e) {
    console.warn('[obs] could not read the notescam state:', e.message);
    return null;
  }
}

// Take the notescam state from OBS, so that frame and source cannot start out of step.
async function syncNotescamFromOBS() {
  const visible = await notescamVisibleInOBS();
  if (visible === null || visible === layout.notescam) return;
  layout.notescam = visible;
  broadcast({ type: 'layout', ...layout });
  console.log(`[layout] notescam → ${visible} (taken from OBS)`);
}

// ── Static + routes ───────────────────────────────────────
app.use(accessGate);
app.use(express.json());
app.use(express.static(path.join(__dirname, 'public')));
require('./replay-check')(app, async () => { if (!obs) await connectOBS(); return obs; });

const overlayDir = path.join(__dirname, 'overlays');
['webcam','background','alerts','chat','hud','notescam','livesplit','border-4x3','border-16x9','bingo-plugboard','bingo-called','bingo-board', 'queue-overlay', 'queue-control'].forEach(name => {
  app.get(`/${name}`, (_req, res) =>
    res.sendFile(path.join(overlayDir, `${name}.html`))
  );
});
app.get('/', (_req, res) => res.sendFile(path.join(overlayDir, 'index.html')));

// ── WebSocket ─────────────────────────────────────────────
function broadcast(payload) {
  const msg = JSON.stringify(payload);
  wss.clients.forEach(c => { if (c.readyState === 1) c.send(msg); });
}

wss.on('connection', ws => {
  ws.send(JSON.stringify({ type: 'connected' }));
  ws.send(JSON.stringify({ type: 'layout', ...layout }));
  ws.send(JSON.stringify(bingoSnapshot()));
});

// ── /refresh ──────────────────────────────────────────────
app.post('/refresh', async (_req, res) => {
  if (!obs) await connectOBS();
  const obsResult = await refreshBrowserSources();
  broadcast({ type: 'refresh' });
  res.json({ ...obsResult, broadcast: true });
});

// ── /event ────────────────────────────────────────────────
app.post('/event', (req, res) => {
  const event = req.body;
  if (!event?.type) return res.status(400).json({ error: 'Missing type' });
  if (event.type === 'log') {
    console.log(`[BOT] ${event.message}`);
    broadcast({ type: 'bot_log', message: event.message });   // lets the queue dashboard show it
    return res.json({ ok: true });
  }
  broadcast(event);
  res.json({ ok: true });
});

// ── /toggle/:source  (Stream Deck binds here) ─────────────
app.post('/toggle/:source', async (req, res) => {
  const src = req.params.source;
  if (!(src in layout)) return res.status(404).json({ error: 'Unknown source' });

  // The notescam toggles from what OBS shows now, not from what this server remembers
  if (src === 'notescam') await syncNotescamFromOBS();
  layout[src] = !layout[src];
  broadcast({ type: 'layout', ...layout });
  await setSourceVisible(NOTESCAM_SCENE, OBS_SCENES.notescam, layout.notescam);

  console.log(`[layout] ${src} → ${layout[src]}`);
  res.json({ ok: true, layout });
});

// STALE, switched off (code review task 8). Force-set a layout switch rather than toggle it
// (useful for Stream Deck "on release" actions). Never finished: it calls setOBSSceneVisible,
// which is commented out above, and that error took the whole server down on the first
// request. Kept for a later revival. To revive it, make it switch the OBS source the way
// /toggle/:source does (setSourceVisible), then add it to the start banner again.
// app.post('/set/:source/:value', async (req, res) => {
//   const src = req.params.source;
//   const val = req.params.value === 'true';
//   if (!(src in layout)) return res.status(404).json({ error: 'Unknown source' });
//
//   layout[src] = val;
//   broadcast({ type: 'layout', ...layout });
//   await setOBSSceneVisible(OBS_SCENES[src], val);
//   res.json({ ok: true, layout });
// });

app.get('/layout', (_req, res) => res.json(layout));

const QUEUE_FILE_PATH = path.join(__dirname, '..', 'data', 'current-queue.json');

// ── Queue Endpoints (Delegated Controller Model) ───────────

app.get('/queue/state', (_req, res) => {
  try {
    const raw     = fs.readFileSync(QUEUE_FILE_PATH, 'utf8');
    const entries = JSON.parse(raw);
    res.json(entries);
  } catch (_) {
    res.json([]);
  }
});

app.post('/queue/open', (_req, res) => {
  layout.queue_open = true;
  broadcast({ type: 'layout', ...layout });
  res.json({ ok: true, message: 'Queue opened.' });
});

app.post('/queue/close', (_req, res) => {
  layout.queue_open = false;
  broadcast({ type: 'layout', ...layout });
  res.json({ ok: true, message: 'Queue closed.' });
});

// Centralized Action Endpoint for Dashboard UI
app.post('/queue/action', async (req, res) => {
  const { action, arg } = req.body;
  if (!action) return res.status(400).json({ ok: false, error: 'Missing action' });

  // 1. Update server layout state if action affects open/close
  if (action === 'open') {
    layout.queue_open = true;
    broadcast({ type: 'layout', ...layout });
  } else if (action === 'close') {
    layout.queue_open = false;
    broadcast({ type: 'layout', ...layout });
  }

  // 2. Broadcast command event so main.py executes Twitch chat & category updates
  broadcast({ type: 'queue_command', command: action, arg });

  // 3. Return JSON response to queue-control UI
  res.json({ ok: true, message: `Executed command: ${action}` });
});

// ── Stream Deck quick-toggle for a named bingo square ─────
const QUICK_TOGGLE_LABEL = 'Obvious Toggle Square';

app.post('/bingo/quicktoggle', (_req, res) => {
  if (!bingo.labels.includes(QUICK_TOGGLE_LABEL)) {
    return res.status(404).json({ error: 'Label not found', label: QUICK_TOGGLE_LABEL });
  }
  if (bingo.called.has(QUICK_TOGGLE_LABEL)) {
    bingo.called.delete(QUICK_TOGGLE_LABEL);
  } else {
    bingo.called.add(QUICK_TOGGLE_LABEL);
  }
  broadcast(bingoSnapshot());
  res.json({ ok: true, label: QUICK_TOGGLE_LABEL, called: bingo.called.has(QUICK_TOGGLE_LABEL) });
});

// ── Queue shortcuts for the Stream Deck (no body, POST only, nothing posted to chat) ──
// The bot executes them via its WebSocket listener; the result shows in this console
// ([BOT] ...) and in the queue-control status box.
function queueCommand(res, command, arg) {
  broadcast({ type: 'queue_command', command, arg });
  res.json({ ok: true, message: `Sent: ${command}${arg ? ' ' + arg : ''}` });
}
app.post('/queue/next', (_req, res) => queueCommand(res, 'next'));
app.post('/queue/start', (_req, res) => queueCommand(res, 'start'));              // category + launch, nothing removed
app.post('/queue/no',   (_req, res) => queueCommand(res, 'fuzzy', 'no'));         // "Games + Demos"
app.post('/queue/pick/:n', (req, res) => {                                        // candidate number
  if (!/^\d+$/.test(req.params.n)) return res.status(400).json({ ok: false, error: 'n must be a number' });
  queueCommand(res, 'fuzzy', req.params.n);
});

// ── LiveSplit Server proxy ────────────────────────────────
// Bridges the browser overlay to LiveSplit's raw TCP server.
// Enable "LiveSplit Server" component in your LiveSplit layout.
const net = require('net');
const LS_PORT = 16834;

app.get('/livesplit', (_req, res) => {
  const client = new net.Socket();
  let buf = '';
  const results = {};
  const TIMEOUT = 800;

  client.setTimeout(TIMEOUT);
  client.connect(LS_PORT, '127.0.0.1', () => {
    // Request current time and layout dimensions
    client.write('getcurrenttime\r\n');
    client.write('getlayoutwidth\r\n');
    client.write('getlayoutheight\r\n');
  });

  client.on('data', data => { buf += data.toString(); });

  function finish() {
    client.destroy();
    const lines = buf.split('\r\n').filter(Boolean);
    results.time = lines[0] || null;
    const w = parseFloat(lines[1]);
    const h = parseFloat(lines[2]);
    if (w && h) results.aspect = w / h;
    res.json(results);
  }

  client.on('timeout', finish);
  client.on('close',   () => { if (!res.headersSent) finish(); });
  client.on('error',   () => { if (!res.headersSent) res.json({}); });
});

// ── Bingo endpoints ───────────────────────────────────────

// Toggle a single label on/off
app.post('/bingo/toggle', (req, res) => {
  const { label } = req.body;
  if (!label || !bingo.labels.includes(label))
    return res.status(400).json({ error: 'Unknown label' });
  if (bingo.called.has(label)) bingo.called.delete(label);
  else bingo.called.add(label);
  broadcast(bingoSnapshot());
  res.json({ ok: true, called: [...bingo.called] });
});

// Clear all called labels
app.post('/bingo/clear', (_req, res) => {
  bingo.called.clear();
  broadcast(bingoSnapshot());
  res.json({ ok: true });
});

// Reload labels file (if you edit it mid-stream)
app.post('/bingo/reload', (_req, res) => {
  bingo.labels = loadLabels();
  broadcast(bingoSnapshot());
  res.json({ ok: true, count: bingo.labels.length });
});

// Current state snapshot (for page init via HTTP)
app.get('/bingo/state', (_req, res) => res.json(bingoSnapshot()));

// Randomly call one uncalled label
app.post('/bingo/random', (_req, res) => {
  const uncalled = bingo.labels.filter(l => !bingo.called.has(l));
  if (!uncalled.length) return res.json({ ok: false, reason: 'all called' });
  const pick = uncalled[Math.floor(Math.random() * uncalled.length)];
  bingo.called.add(pick);
  broadcast(bingoSnapshot());
  res.json({ ok: true, picked: pick });
});

// Trigger bingo alarm
app.post('/bingo/bingo', (_req, res) => {
  broadcast({ type: 'bingo_alarm' });
  res.json({ ok: true });
});

// ── Dev helpers ───────────────────────────────────────────
app.post('/test/:type', (req, res) => {
  const demos = {
    follow:  { type: 'follow',  user: 'TestViewer' },
    sub:     { type: 'sub',     user: 'TestViewer', months: 1 },
    resub:   { type: 'sub',     user: 'OldFan',     months: 7 },
    pokemon: { type: 'pokemon', dex: Math.floor(Math.random()*1025)+1 },
    spin:    { type: 'spin' },
    raid: { type: 'raid', user: 'BigStreamer', viewers: 42 },
    ban: { type: 'ban', user: 'TestViewer' }, // How on earth would that even work?
    layout_notescam:  { type: 'layout', notescam: true,  livesplit: false },
    layout_livesplit: { type: 'layout', notescam: false, livesplit: true  },
    layout_both:      { type: 'layout', notescam: true,  livesplit: true  },
    layout_none:      { type: 'layout', notescam: false, livesplit: false },
  };
  const event = demos[req.params.type] || { type: req.params.type };
  if (req.params.type.startsWith('layout')) Object.assign(layout, event);
  broadcast(event);
  res.json({ ok: true, fired: event });
});

// ── Start ─────────────────────────────────────────────────
server.listen(PORT, async () => {
  await connectOBS();

  const line = (label, value) => console.log(`   ${label.padEnd(22)} ${value}`);
  const divider = () => console.log(`   ${'─'.repeat(60)}`);

  console.log(`\n🎮  darkshoxx Stream Overlay Server`);
  console.log(`    http://localhost:${PORT}/\n`);

  console.log(`   ── Overlay Browser Sources ─────────────────────────────`);
  line('Hub (control panel)', `http://localhost:${PORT}/`);
  line('Background',          `http://localhost:${PORT}/background        1920×1080`);
  line('Webcam frame',        `http://localhost:${PORT}/webcam            400×400`);
  line('Alerts + video',      `http://localhost:${PORT}/alerts            1920×1080`);
  line('Chat',                `http://localhost:${PORT}/chat              340×600`);
  line('HUD',                 `http://localhost:${PORT}/hud               1920×1080`);
  line('Notescam frame',      `http://localhost:${PORT}/notescam          1920×1080`);
  line('LiveSplit frame',     `http://localhost:${PORT}/livesplit         1920×1080`);
  line('Bingo board',         `http://localhost:${PORT}/bingo-board       400×600`);
  line('Bingo called list',   `http://localhost:${PORT}/bingo-called      560×400`);
  line('Queue (OBS strip)',    `http://localhost:${PORT}/queue-overlay     400×175`);
  divider();

  console.log(`   ── Control Panels (browser tabs, not OBS) ──────────────`);
  line('Bingo plugboard',     `http://localhost:${PORT}/bingo-plugboard`);
  line('Queue control',       `http://localhost:${PORT}/queue-control`);
  divider();

  console.log(`   ── Stream Deck endpoints ───────────────────────────────`);
  line('Toggle notescam',     `POST /toggle/notescam`);
  line('Toggle livesplit',    `POST /toggle/livesplit`);
  line('Toggle bingo square', `POST /bingo/quicktoggle`);
  line('Refresh all visuals', `POST /refresh`);
  line('Open queue',          `POST /queue/open`);
  line('Close queue',         `POST /queue/close`);
  line('Queue: next',         `POST /queue/next       (no chat message)`);
  line('Queue: start current', `POST /queue/start      (no chat message)`);
  line('Queue: category no',  `POST /queue/no         (answers the "Games + Demos?" prompt)`);
  line('Queue: category N', `POST /queue/pick/<n>   (answers the prompt with candidate n)`);
  line('Replay check',        `POST /replay/check`);
  divider();

  console.log(`   ── Other devices (tablet) ───────────────────────────────`);
  if (OVERLAY_KEY) {
    line('Bingo pages only',  `http://<this PC's address>:${PORT}/bingo-plugboard?key=<OVERLAY_KEY>   (once per device)`);
  } else {
    line('Blocked',           `OVERLAY_KEY is not set, so only this machine can connect`);
  }
  divider();

  console.log(`   ── Bot endpoints ────────────────────────────────────────`);
  line('Push event',          `POST /event`);
  line('Queue action',        `POST /queue/action  { action: next|start|open|close|current|peek|reload|set|fuzzy, arg }`);
  divider();

  console.log(`   ── Dev / test ───────────────────────────────────────────`);
  line('Fire test event',     `POST /test/follow|sub|resub|pokemon|spin|raid|ban`);
  line('Layout test',         `POST /test/layout_notescam|layout_livesplit|layout_both|layout_none`);
  line('Queue state',         `GET  /queue/state`);
  line('Bingo state',         `GET  /bingo/state`);
  line('Layout state',        `GET  /layout`);
  console.log('');
});
