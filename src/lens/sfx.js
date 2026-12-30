// Short sounds made on the spot, so there is nothing to download. Only on a press, one at a time, quiet, with a switch.
// The method comes from the hypnoscope toolbox; the voices are Headcast's own: shutters, rings and glass.
const VOICE = {
  tick: (t, v) => { v.tone(t, 1700, 1150, .02, .2, 'triangle'); v.hiss(t, 5200, .016, .12); },
  ring: (t, v) => { [0, .034, .062].forEach((d, i) => v.hiss(t + d, 3600 + i * 700, .012, .2 - i * .05)); v.tone(t, 420, 400, .05, .1, 'triangle'); },
  drop: (t, v) => { v.tone(t, 280, 760, .085, .34); v.tone(t + .035, 640, 980, .07, .14); },
  shut: (t, v) => { v.tone(t, 720, 220, .12, .28); },
  shutter: (t, v) => { v.hiss(t, 2400, .022, .42); v.hiss(t + .075, 1700, .03, .36); v.tone(t, 180, 120, .06, .22, 'triangle'); },
  focus: (t, v) => { v.tone(t, 1560, 1560, .05, .16); v.tone(t + .085, 1560, 1560, .07, .16); },
  wave: (t, v) => { v.hiss(t, 260, .8, .32, 3600); v.tone(t, 104, 300, .8, .15); },
  save: (t, v) => { [784, 1175, 1568].forEach((f, i) => v.tone(t + i * .07, f, f * 1.003, .24, .15)); }
};
const RULES = [['[data-snd]', e => e.dataset.snd], ['.wst button', 'ring'], ['.dial button', 'ring'], ['.styles button, .face .fc, .demos button', 'drop'], ['[role=checkbox]', 'ring'], ['.pri', 'shutter'], ['button, a', 'tick']];
export const sfx = {
  on: (() => { try { return localStorage.getItem('headcast-sound') !== 'off'; } catch { return true; } })(),
  set(v) { this.on = v; try { localStorage.setItem('headcast-sound', v ? 'on' : 'off'); } catch { /* private window */ } if (v) this.play('focus'); },
  listen() { if (this.ready) return; this.ready = true; addEventListener('click', e => { if (!this.on) return; for (const [q, w] of RULES) { const b = e.target.closest?.(q); if (!b) continue; if (!b.disabled) this.play(typeof w === 'function' ? w(b) : w); return; } }, true); },
  wire(c) { const out = c.createGain(), wet = c.createGain(), con = c.createConvolver(), n = c.sampleRate * .4 | 0, ir = c.createBuffer(2, n, c.sampleRate); for (let k = 0; k < 2; k++) { const d = ir.getChannelData(k); for (let i = 0; i < n; i++) d[i] = (Math.random() * 2 - 1) * (1 - i / n) ** 4; } con.buffer = ir; wet.gain.value = .16; out.gain.value = .5; out.connect(c.destination); out.connect(con); con.connect(wet); wet.connect(c.destination); return out; },
  voice(c, to) { const env = (t, len, a) => { const g = c.createGain(); g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(a, t + Math.min(.008, len / 3)); g.gain.exponentialRampToValueAtTime(.0008, t + len + .04); g.connect(to); return g; }; return {
    tone: (t, a, b, len, amp, type = 'sine') => { const o = c.createOscillator(); o.type = type; o.frequency.setValueAtTime(a, t); o.frequency.exponentialRampToValueAtTime(Math.max(20, b), t + len); o.connect(env(t, len, amp)); o.start(t); o.stop(t + len + .06); },
    hiss: (t, f, len, amp, f2) => { const n = c.sampleRate * (len + .06) | 0, b = c.createBuffer(1, n, c.sampleRate), d = b.getChannelData(0); for (let i = 0; i < n; i++) d[i] = Math.random() * 2 - 1; const s = c.createBufferSource(), q = c.createBiquadFilter(); s.buffer = b; q.type = 'bandpass'; q.Q.value = 1.1; q.frequency.setValueAtTime(f, t); if (f2) q.frequency.exponentialRampToValueAtTime(f2, t + len); s.connect(q); q.connect(env(t, len, amp)); s.start(t); } }; },
  play(name) { const v = VOICE[name]; if (!v || !this.on) return; try { if (!this.c) { this.c = new (window.AudioContext || window.webkitAudioContext)(); this.out = this.wire(this.c); } if (this.c.state !== 'running') this.c.resume(); const c = this.c, t = c.currentTime + .004; this.now?.gain.setTargetAtTime(0, t, .02); const g = this.now = c.createGain(); g.connect(this.out); v(t, this.voice(c, g)); (this.log ||= []).push(name); clearTimeout(this.rest); this.rest = setTimeout(() => c.suspend?.(), 12000); } catch (e) { console.warn('sound', e.message); } }
};
