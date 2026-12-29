import { create } from 'zustand';
export const useApp = create(() => ({ ready: false, boot: 0, splash: true, ws: 'Capture', shade: 'rendered', tex: true, wire: false, xray: false, grid: true, dots: false, camView: false, side: true, panel: true, op: null, busy: null, toast: null, search: false, keys: false,
  take: null, frame: 0, playing: false, loop: true, speed: 1, boost: 1, falloff: 5, w: new Array(68).fill(0), id: new Array(126).fill(0), sel: 'jaw_drop',
  hair: 'None', hairColor: '#2a1b12', hairLen: 1, hairVol: 1, eye: '#604028', pores: .35, rough: .52, light: 1, env: 1, spin: 0, rootMotion: false, anchor: true, sculpt: false, brush: 'grab', bRadius: .03, bStrength: .5, sym: true,
  body: false, stance: 'Relaxed', shape: [0, 0, 0, 0, 0, 0], robot: false, char: null, live: false, rec: false, linkOn: false, hist: 0, redo: 0, hasTex: false, src: null, name: 'Head' }));
export const set = useApp.setState, get = useApp.getState;
