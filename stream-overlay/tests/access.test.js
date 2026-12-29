// Access rules of the overlay server (server.js): who may reach what.
//
// Run from the stream-overlay folder:   npm test
//
// The real server.js is started as a separate process on port 3999, without OBS
// (see preload.js), with a made-up key. Requests are then sent to it:
//   - from this PC (127.0.0.1): everything is allowed, except requests that come from a
//     foreign web page
//   - from "another device" (this PC's own network address, which the server treats like
//     any other device): only the bingo pages, and only with the key
// The remote checks are skipped when the PC has no network address.
const { test, before, after } = require('node:test');
const assert = require('node:assert/strict');
const { spawn } = require('node:child_process');
const http = require('node:http');
const os = require('node:os');
const path = require('node:path');
const WebSocket = require('ws');

const PORT = 3999;
const KEY = 'test-key-123';
const OVERLAY_DIR = path.join(__dirname, '..');
const LOCAL = '127.0.0.1';
const LAN = Object.values(os.networkInterfaces()).flat()
  .find(i => i.family === 'IPv4' && !i.internal)?.address;
const EVIL = { Origin: 'http://evil.example' };

function request(host, method, urlPath, headers = {}) {
  return new Promise(resolve => {
    const req = http.request({ host, port: PORT, method, path: urlPath, headers }, res => {
      res.resume();
      res.on('end', () => resolve({ status: res.statusCode, headers: res.headers }));
    });
    req.on('error', e => resolve({ status: 'ERR ' + e.message, headers: {} }));
    req.end();
  });
}

function webSocket(host, headers = {}) {
  return new Promise(resolve => {
    const socket = new WebSocket(`ws://${host}:${PORT}`, { headers });
    socket.on('open', () => { socket.close(); resolve('open'); });
    socket.on('unexpected-response', (_req, res) => resolve('refused ' + res.statusCode));
    socket.on('error', e => resolve('refused ' + e.message));
  });
}

let server;

before(async () => {
  server = spawn(process.execPath, ['-r', path.join(__dirname, 'preload.js'), 'server.js'], {
    cwd: OVERLAY_DIR, env: { ...process.env, OVERLAY_KEY: KEY, OVERLAY_HOSTS: 'Stream-PC.example, other.example' },
    stdio: 'ignore',
  });
  for (let attempt = 0; attempt < 50; attempt++) {
    if ((await request(LOCAL, 'GET', '/layout')).status === 200) return;
    await new Promise(resolve => setTimeout(resolve, 100));
  }
  throw new Error(`the overlay server did not start on port ${PORT}`);
});

after(() => { if (server) server.kill(); });

// ── from this PC ──────────────────────────────────────────────────────────────
const OWN = { Origin: `http://${LOCAL}:${PORT}` };

// The /set route called a function that no longer exists, and one request ended the whole
// server. It is switched off (marked as stale in server.js) until it is built properly.
test('this PC: the stale /set route is switched off and does not stop the server', async () => {
  assert.equal((await request(LOCAL, 'POST', '/set/notescam/true')).status, 404);
  assert.equal((await request(LOCAL, 'GET', '/layout')).status, 200);
});

const localChecks = [
  ['GET /layout is allowed', 'GET', '/layout', {}, 200],
  ['GET /alerts page is allowed', 'GET', '/alerts', {}, 200],
  ['POST /queue/next is allowed', 'POST', '/queue/next', {}, 200],
  ['POST /queue/start is allowed', 'POST', '/queue/start', {}, 200],
  ['GET /queue/start does not exist', 'GET', '/queue/start', {}, 404],
  ['POST /test/follow is allowed', 'POST', '/test/follow', {}, 200],
  ['GET /queue/next no longer exists', 'GET', '/queue/next', {}, 404],
  ['GET /queue/no no longer exists', 'GET', '/queue/no', {}, 404],
  ['GET /queue/pick/1 no longer exists', 'GET', '/queue/pick/1', {}, 404],
  ['GET /replay/check no longer exists', 'GET', '/replay/check', {}, 404],
  ['GET /test/follow no longer exists', 'GET', '/test/follow', {}, 404],
  ['POST from the server\'s own page is allowed', 'POST', '/bingo/clear', OWN, 200],
  ['POST from a foreign web page is refused', 'POST', '/queue/next', EVIL, 403],
  ['GET from a foreign web page is refused', 'GET', '/layout', EVIL, 403],
  ['POST with origin "null" is refused', 'POST', '/queue/next', { Origin: 'null' }, 403],
];
for (const [name, method, urlPath, headers, expected] of localChecks) {
  test(`this PC: ${name}`, async () => {
    assert.equal((await request(LOCAL, method, urlPath, headers)).status, expected);
  });
}

// ── which names the server answers to ─────────────────────────────────────────
// A foreign web address can be made to point at this PC (DNS rebinding). Its requests then
// come from this PC and carry a matching Origin, so only the Host name gives them away.
const REBOUND = { Host: `evil.example:${PORT}`, Origin: `http://evil.example:${PORT}` };
const hostChecks = [
  ['localhost', { Host: `localhost:${PORT}` }, 200],
  ['LOCALHOST in capitals', { Host: `LOCALHOST:${PORT}` }, 200],
  ['the IPv6 loopback address', { Host: `[::1]:${PORT}` }, 200],
  ['the PC\'s own name', { Host: `${os.hostname()}:${PORT}` }, 200],
  ['the PC\'s own name with .local', { Host: `${os.hostname()}.local:${PORT}` }, 200],
  ['a name from OVERLAY_HOSTS', { Host: `stream-pc.example:${PORT}` }, 200],
  ['a name without a port', { Host: 'localhost' }, 200],
  ['a foreign name', { Host: `evil.example:${PORT}` }, 403],
  ['a foreign name with a matching origin (DNS rebinding)', REBOUND, 403],
  ['a foreign name that starts like an own one', { Host: `localhost.evil.example:${PORT}` }, 403],
  ['a foreign address', { Host: `203.0.113.7:${PORT}` }, 403],
  ['an own name with another port', { Host: 'localhost:1234' }, 403],
];
for (const [name, headers, expected] of hostChecks) {
  test(`this PC: a request addressed to ${name} gets ${expected}`, async () => {
    assert.equal((await request(LOCAL, 'POST', '/bingo/clear', headers)).status, expected);
  });
}
test('this PC: WebSocket addressed to a foreign name is refused', async () => {
  assert.equal(await webSocket(LOCAL, REBOUND), 'refused 401');
});
test('other device, with key: a request addressed to a foreign name is refused', LAN ? {} : { skip: 'no network address' }, async () => {
  const headers = { Cookie: `overlay_key=${KEY}`, Host: `evil.example:${PORT}` };
  assert.equal((await request(LAN, 'GET', '/bingo/state', headers)).status, 403);
});

test('this PC: WebSocket without origin is allowed', async () => {
  assert.equal(await webSocket(LOCAL), 'open');
});
test('this PC: WebSocket from the server\'s own page is allowed', async () => {
  assert.equal(await webSocket(LOCAL, OWN), 'open');
});
test('this PC: WebSocket from a foreign web page is refused', async () => {
  assert.equal(await webSocket(LOCAL, EVIL), 'refused 401');
});

// ── from another device ───────────────────────────────────────────────────────
const remote = { skip: LAN ? false : 'this PC has no network address' };
const COOKIE = { Cookie: `overlay_key=${KEY}` };

const withoutKey = [
  ['bingo page', 'GET', '/bingo-plugboard', 403],
  ['GET /layout', 'GET', '/layout', 403],
  ['style sheet', 'GET', '/css/tokens.css', 403],
  ['wrong key in the link', 'GET', '/bingo-plugboard?key=nope', 403],
];
for (const [name, method, urlPath, expected] of withoutKey) {
  test(`other device, no key: ${name} is refused`, remote, async () => {
    assert.equal((await request(LAN, method, urlPath)).status, expected);
  });
}
test('other device, no key: WebSocket is refused', remote, async () => {
  assert.equal(await webSocket(LAN), 'refused 401');
});

test('other device: the key link sets the cookie and redirects to the clean address', remote, async () => {
  const response = await request(LAN, 'GET', `/bingo-plugboard?key=${KEY}`);
  assert.equal(response.status, 302);
  assert.equal(response.headers.location, '/bingo-plugboard');
  assert.match(String(response.headers['set-cookie']), /^overlay_key=test-key-123; .*HttpOnly/);
});
test('other device: the key link does not open other pages', remote, async () => {
  assert.equal((await request(LAN, 'GET', `/layout?key=${KEY}`)).status, 403);
});

const withKeyAllowed = [
  ['GET', '/bingo-plugboard'],
  ['GET', '/bingo-board'],
  ['GET', '/bingo-called'],
  ['GET', '/bingo/state'],
  ['GET', '/css/tokens.css'],
  ['GET', '/css/theme.css'],
  ['GET', '/js/ws-client.js'],
];
for (const [method, urlPath] of withKeyAllowed) {
  test(`other device, with key: ${method} ${urlPath} is allowed`, remote, async () => {
    assert.equal((await request(LAN, method, urlPath, COOKIE)).status, 200);
  });
}
test('other device, with key: POST /bingo/clear from the bingo page is allowed', remote, async () => {
  const headers = { ...COOKIE, Origin: `http://${LAN}:${PORT}`, Host: `${LAN}:${PORT}` };
  assert.equal((await request(LAN, 'POST', '/bingo/clear', headers)).status, 200);
});
test('other device, with key: WebSocket is allowed', remote, async () => {
  assert.equal(await webSocket(LAN, COOKIE), 'open');
});
test('other device, with key: WebSocket from a foreign web page is refused', remote, async () => {
  assert.equal(await webSocket(LAN, { ...COOKIE, ...EVIL }), 'refused 401');
});

const withKeyRefused = [
  ['GET', '/'],
  ['GET', '/alerts'],
  ['GET', '/layout'],
  ['GET', '/queue/state'],
  ['POST', '/event'],
  ['POST', '/queue/next'],
  ['POST', '/queue/start'],
  ['POST', '/refresh'],
  ['POST', '/replay/check'],
  ['GET', '/masks/webcam-hex-400.svg'],
  ['GET', '/bingo/../layout'],
  ['GET', '/bingo/%2e%2e/layout'],
];
for (const [method, urlPath] of withKeyRefused) {
  test(`other device, with key: ${method} ${urlPath} is refused`, remote, async () => {
    assert.equal((await request(LAN, method, urlPath, COOKIE)).status, 403);
  });
}
