import { create } from 'zustand'; import { SKIN } from './skin/maps.js'; import { HAIR } from './hair/styles.js'; import { BODY } from './body/types.js'; import { useSyncExternalStore } from 'react';
export const COLORS = { 'GNM blue': '#2f7fc4', Periwinkle: '#6c82c8', Teal: '#2f9c93', Rose: '#c25f74', Graphite: '#4b5358', Porcelain: '#b9bec0' };
export const useApp = create(() => ({ ready: false, splash: true, ws: 'Capture', shade: 'mesh', xray: false, grid: true, dots: false, camView: false, side: true, op: null, busy: null, toast: null, search: false, keys: false,
  take: null, frame: 0, playing: false, loop: true, speed: 1, boost: 1, falloff: 5, w: new Array(68).fill(0), id: new Array(126).fill(0), sel: 'jaw_drop', layer: 0, scope: 'take', hover: null, tool: 'pose', mirror: false, idle: true,
  color: '#2f7fc4', line: '#ffffff', lines: .6, bold: .7, neck: true, crease: 1, eye: '#465c68', light: 1, env: 1, spin: 0, studio: 'Studio', rootMotion: false, anchor: true, sculpt: false, brush: 'grab', bRadius: .03, bStrength: .5, sym: true, every: false,
  body: false, build: { ...BODY }, frameOf: 'bust', robot: false, char: null, live: false, rec: false, linkOn: false, hist: 0, redo: 0, src: null, name: 'Head', skin: { ...SKIN }, hair: { ...HAIR, brows: 1, lashes: 1 }, skinRes: 4096, detail: -1, tier: 0, skinView: 0, painting: 0, lib: [], face: null, keep: false, feel: 1, mood: null, autoLook: true, scene: 0, part: null, dock: null, sound: true, sheet: 1, loaded: false }));
export const set = useApp.setState, get = useApp.getState;
// Most of the interface does not care which frame is playing. useUi skips redraws when only these fast-changing values moved.
const FAST = new Set(['frame', 'w', 'hover', 'painting', 'rev']); let calm = get(); useApp.subscribe(s => { for (const k in s) if (s[k] !== calm[k] && !FAST.has(k)) { calm = s; return; } });
export const useUi = () => useSyncExternalStore(useApp.subscribe, () => calm);
