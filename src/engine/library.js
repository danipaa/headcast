// Saved faces live in this browser (IndexedDB). Nothing is uploaded; a backup file moves them to another computer.
const open = () => new Promise((r, j) => { const q = indexedDB.open('headcast', 1); q.onupgradeneeded = () => q.result.createObjectStore('faces', { keyPath: 'id' }); q.onsuccess = () => r(q.result); q.onerror = () => j(new Error('This browser is blocking storage, so faces cannot be saved here. Leave private browsing, or save a project file instead.')); });
const run = async (mode, f) => { const d = await open(); return new Promise((r, j) => { const t = d.transaction('faces', mode), q = f(t.objectStore('faces')); t.oncomplete = () => { d.close(); r(q?.result); }; t.onerror = t.onabort = () => { d.close(); j(new Error('The face could not be saved. Your browser may be out of storage.')); }; }); };
export const faces = { all: () => run('readonly', s => s.getAll()).then(a => a.sort((x, y) => y.at - x.at)), put: f => run('readwrite', s => s.put(f)), del: id => run('readwrite', s => s.delete(id)) };
const T = { Float32Array, Int16Array, Uint8Array };
/** JSON that keeps typed arrays intact. */
export const pack = o => JSON.stringify(o, (k, v) => v?.buffer && T[v.constructor.name] ? { $t: v.constructor.name, d: b64(new Uint8Array(v.buffer, v.byteOffset, v.byteLength)) } : v);
export const unpack = s => JSON.parse(s, (k, v) => v?.$t && T[v.$t] ? new T[v.$t](Uint8Array.from(atob(v.d), c => c.charCodeAt(0)).buffer) : v);
const b64 = u => { let s = ''; for (let i = 0; i < u.length; i += 32768) s += String.fromCharCode(...u.subarray(i, i + 32768)); return btoa(s); };
