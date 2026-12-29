import { LandmarkNet } from './landmarks.js';
// LiteRT loads its wasm glue with importScripts, which module workers lack, and looks for its .wasm beside the worker.
self.importScripts = (...u) => u.forEach(s => { const x = new XMLHttpRequest(); x.open('GET', s, false); x.send(); (0, eval)(x.responseText + '\n//# sourceURL=' + s); });
const _fetch = self.fetch.bind(self); self.fetch = (u, o) => _fetch(typeof u === 'string' && /litert[^/]*\.wasm$/.test(u) ? self.location.origin + '/litert/' + u.split('/').pop() : u, o);
let net, chain = Promise.resolve();
const ops = {
  async init(a) { net = await LandmarkNet[a.kind](a.bytes, a.base); return { kind: net.kind, ms: net.ms }; },
  async detect(a) { const r = await net.detect(a.bmp); a.bmp.close(); return r; },
  async track(a) { const r = await net.pass(a.bmp, a.box, a.cut); a.bmp.close(); return r; },
};
onmessage = ({ data: { id, op, a } }) => { chain = chain.then(() => ops[op](a)).then(r => postMessage({ id, r }), e => postMessage({ id, err: e.message || String(e) })); };
