// LiteRT loads its wasm glue with importScripts, which module workers lack.
self.importScripts = (...u) => u.forEach(s => { const x = new XMLHttpRequest(); x.open('GET', s, false); x.send(); (0, eval)(x.responseText + '\n//# sourceURL=' + s); });
const _fetch = self.fetch.bind(self); // ...and it looks for its .wasm beside the worker instead of in /litert/
self.fetch = (u, o) => _fetch(typeof u === 'string' && u.endsWith('.wasm') ? self.location.origin + '/litert/' + u.split('/').pop() : u, o);
let net, LandmarkNet; onmessage = async ({ data: { id, op, a } }) => { try {
  let r; if (op === 'init') { ({ LandmarkNet } = await import('./landmarks.js')); net = await LandmarkNet.create(p => postMessage({ progress: p }), a.base); r = { backend: net.backend, check: net.check }; }
  else if (op === 'detect') { r = await net.detect(a.bmp, a.bmp.width, a.bmp.height); a.bmp.close(); }
  else if (op === 'track') { r = await net.pass(a.bmp, a.box); a.bmp.close(); }
  postMessage({ id, r }); } catch (e) { postMessage({ id, err: e.message || String(e) }); } };
