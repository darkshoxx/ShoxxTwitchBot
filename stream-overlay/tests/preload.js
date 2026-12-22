// Loaded into the server process by access.test.js (node -r preload.js server.js).
// It makes the server safe to start during a test:
//   - no connection to OBS (the OBS library is made to look missing)
//   - port 3999 instead of 3000, so a running overlay server is not disturbed
const Module = require('module');
const http = require('http');

const TEST_PORT = 3999;

const originalLoad = Module._load;
Module._load = function (request, ...rest) {
  if (request === 'obs-websocket-js') throw new Error('not available during tests');
  return originalLoad.call(this, request, ...rest);
};

const originalListen = http.Server.prototype.listen;
http.Server.prototype.listen = function (port, ...rest) {
  return originalListen.call(this, port === 3000 ? TEST_PORT : port, ...rest);
};
