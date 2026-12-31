// OpenXR (GNM) blendshapes -> the 52 ARKit names most characters use.
const LR = (a, b) => [[`${b}Left`, [[`${a}_l`, 1]]], [`${b}Right`, [[`${a}_r`, 1]]]], avg = (n, ...k) => [n, k.map(x => [x, 1 / k.length])];
export const ARKIT = Object.fromEntries([
  ...LR('brow_lowerer', 'browDown'), avg('browInnerUp', 'inner_brow_raiser_l', 'inner_brow_raiser_r'), ...LR('outer_brow_raiser', 'browOuterUp'),
  avg('cheekPuff', 'cheek_puff_l', 'cheek_puff_r'), ...LR('cheek_raiser', 'cheekSquint'), ...LR('eyes_closed', 'eyeBlink'), ...LR('lid_tightener', 'eyeSquint'), ...LR('upper_lid_raiser', 'eyeWide'),
  avg('jawForward', 'jaw_thrust'), avg('jawLeft', 'jaw_sideways_left'), avg('jawRight', 'jaw_sideways_right'), avg('jawOpen', 'jaw_drop'), avg('mouthClose', 'lips_toward'),
  ...LR('dimpler', 'mouthDimple'), ...LR('lip_corner_depressor', 'mouthFrown'), avg('mouthFunnel', 'lip_funneler_lb', 'lip_funneler_lt', 'lip_funneler_rb', 'lip_funneler_rt'),
  avg('mouthLeft', 'mouth_left'), avg('mouthRight', 'mouth_right'), ...LR('lower_lip_depressor', 'mouthLowerDown'), ...LR('lip_pressor', 'mouthPress'), avg('mouthPucker', 'lip_pucker_l', 'lip_pucker_r'),
  avg('mouthRollLower', 'lip_suck_lb', 'lip_suck_rb'), avg('mouthRollUpper', 'lip_suck_lt', 'lip_suck_rt'), avg('mouthShrugLower', 'chin_raiser_b'), avg('mouthShrugUpper', 'chin_raiser_t'),
  ...LR('lip_corner_puller', 'mouthSmile'), ...LR('lip_stretcher', 'mouthStretch'), ...LR('upper_lip_raiser', 'mouthUpperUp'), ...LR('nose_wrinkler', 'noseSneer'), avg('tongueOut', 'tongue_out'),
]);
export function toArkit(w, idx, rot) {
  const o = {}; for (const [n, src] of Object.entries(ARKIT)) o[n] = Math.min(1, src.reduce((s, [k, c]) => s + w[idx[k]] * c, 0));
  if (rot) for (const [s, j] of [['Left', 2], ['Right', 3]]) { const p = rot[j * 3] / 0.5, y = rot[j * 3 + 1] / 0.6, out = s === 'Left' ? y : -y; o['eyeLookDown' + s] = Math.min(1, Math.max(0, p)); o['eyeLookUp' + s] = Math.min(1, Math.max(0, -p)); o['eyeLookOut' + s] = Math.min(1, Math.max(0, out)); o['eyeLookIn' + s] = Math.min(1, Math.max(0, -out)); }
  return o;
}
// characters that only ship a handful of shapes (VRoid, VRM, Ready Player Me style)
export const FALLBACK = { jawOpen: ['A', 'aa', 'mouthOpen', 'Fcl_MTH_A', 'mouth_open', 'JawOpen'], eyeBlinkLeft: ['Blink_L', 'blinkLeft', 'Fcl_EYE_Close_L'], eyeBlinkRight: ['Blink_R', 'blinkRight', 'Fcl_EYE_Close_R'], mouthSmileLeft: ['mouthSmile', 'Joy', 'happy', 'Fcl_MTH_Fun', 'smile'], mouthPucker: ['U', 'ou', 'Fcl_MTH_U'], mouthFunnel: ['O', 'oh', 'Fcl_MTH_O'], browInnerUp: ['Surprised', 'surprised', 'Fcl_BRW_Surprised'] };
const norm = s => s.toLowerCase().replace(/^.*(blendshape|bs|shapes?)[\d]*[._]/, '').replace(/[^a-z]/g, '').replace(/left$/, 'l').replace(/right$/, 'r');
/** Match a character's morph names to our channels. Returns [{morph, from}] */
export function matchMorphs(names, exprNames) {
  const ours = new Map(); for (const n of Object.keys(ARKIT)) ours.set(norm(n), n); for (const s of ['Left', 'Right']) for (const d of ['Down', 'Up', 'In', 'Out']) ours.set(norm(`eyeLook${d}${s}`), `eyeLook${d}${s}`);
  const raw = new Map(exprNames.map(n => [norm(n), n])), out = [];
  for (const [i, n] of names.entries()) { const k = norm(n); if (raw.has(k)) { out.push({ i, name: n, raw: raw.get(k) }); continue; } if (ours.has(k)) { out.push({ i, name: n, ark: ours.get(k) }); continue; } const f = Object.entries(FALLBACK).find(([, l]) => l.some(x => norm(x) === k)); if (f) out.push({ i, name: n, ark: f[0] }); }
  return out;
}
export const GROUPS = [['Brows', /brow/], ['Eyes', /eyes_|lid_/], ['Cheeks & nose', /cheek|nose/], ['Jaw', /jaw|chin/], ['Mouth', /lip|mouth|dimpler/], ['Tongue', /tongue/]];
export const pretty = n => n.replace(/_l$/, ' L').replace(/_r$/, ' R').replace(/_(lb|lt|rb|rt)$/, (_, a) => ' ' + a.toUpperCase()).replace(/_([bt])$/, (_, a) => ' ' + a.toUpperCase()).replace(/_/g, ' ').replace(/^./, c => c.toUpperCase());
const S = (o) => { const r = {}; for (const [k, v] of Object.entries(o)) if (k.endsWith('*')) { r[k.slice(0, -1) + 'l'] = v; r[k.slice(0, -1) + 'r'] = v; } else r[k] = v; return r; };
const F = v => ({ lip_funneler_lb: v, lip_funneler_lt: v, lip_funneler_rb: v, lip_funneler_rt: v }), K = (b, t = b) => ({ lip_suck_lb: b, lip_suck_rb: b, lip_suck_lt: t, lip_suck_rt: t });
/** Expressions, set by eye on the head: small and slightly uneven, the way faces are. */
export const FEEL = {
  Neutral: {}, 'Soft smile': S({ 'lip_corner_puller_*': .42, 'cheek_raiser_*': .3, 'lid_tightener_*': .12, dimpler_l: .14, dimpler_r: .08 }), 'Big smile': S({ 'lip_corner_puller_*': .88, 'cheek_raiser_*': .72, 'upper_lip_raiser_*': .3, 'lower_lip_depressor_*': .22, 'lid_tightener_*': .28, jaw_drop: .1, 'dimpler_*': .12 }),
  Laugh: S({ 'lip_corner_puller_*': .92, 'cheek_raiser_*': .95, jaw_drop: .5, 'upper_lip_raiser_*': .42, 'lower_lip_depressor_*': .25, 'lid_tightener_*': .4, 'eyes_closed_*': .34, 'nose_wrinkler_*': .18, 'inner_brow_raiser_*': .12 }), Smirk: { lip_corner_puller_r: .62, dimpler_r: .5, cheek_raiser_r: .32, lip_corner_puller_l: .08, outer_brow_raiser_l: .34, lid_tightener_r: .2, lid_tightener_l: .12, mouth_right: .12 },
  Surprise: S({ 'inner_brow_raiser_*': .85, 'outer_brow_raiser_*': .8, 'upper_lid_raiser_*': .7, jaw_drop: .42, ...F(.12) }), Shock: S({ 'inner_brow_raiser_*': 1, 'outer_brow_raiser_*': .85, 'upper_lid_raiser_*': 1, jaw_drop: .85, 'lip_stretcher_*': .25, 'lower_lip_depressor_*': .2 }),
  Angry: S({ 'brow_lowerer_*': .95, 'lid_tightener_*': .5, 'upper_lid_raiser_*': .4, 'nose_wrinkler_*': .28, 'lip_pressor_*': .55, 'lip_tightener_*': .45, chin_raiser_b: .25 }), Furious: S({ 'brow_lowerer_*': 1, 'nose_wrinkler_*': .8, 'upper_lip_raiser_*': .6, 'lower_lip_depressor_*': .6, 'lip_stretcher_*': .35, 'lid_tightener_*': .6, 'cheek_raiser_*': .35, jaw_drop: .3, jaw_thrust: .2 }),
  Sad: S({ 'inner_brow_raiser_*': .85, 'brow_lowerer_*': .42, 'lip_corner_depressor_*': .55, chin_raiser_b: .42, chin_raiser_t: .2, 'eyes_closed_*': .22, 'lid_tightener_*': .12 }), Crying: S({ 'inner_brow_raiser_*': 1, 'brow_lowerer_*': .75, 'lip_corner_depressor_*': .5, 'lip_stretcher_*': .5, chin_raiser_b: .7, 'cheek_raiser_*': .55, 'eyes_closed_*': .55, 'lower_lip_depressor_*': .3, 'upper_lip_raiser_*': .22, jaw_drop: .14 }),
  Fear: S({ 'inner_brow_raiser_*': .95, 'outer_brow_raiser_*': .45, 'brow_lowerer_*': .5, 'upper_lid_raiser_*': .9, 'lip_stretcher_*': .55, jaw_drop: .24, 'lower_lip_depressor_*': .15 }), Disgust: S({ 'nose_wrinkler_*': .85, upper_lip_raiser_l: .72, upper_lip_raiser_r: .5, 'brow_lowerer_*': .42, 'cheek_raiser_*': .3, 'lid_tightener_*': .3, chin_raiser_b: .3, 'lip_corner_depressor_*': .2 }),
  Contempt: { lip_corner_puller_l: .34, dimpler_l: .75, lip_corner_puller_r: 0, lid_tightener_l: .25, lid_tightener_r: .25, eyes_closed_l: .16, eyes_closed_r: .16, chin_raiser_b: .12 }, Thinking: S({ brow_lowerer_l: .35, brow_lowerer_r: .2, outer_brow_raiser_r: .4, mouth_left: .4, 'lip_pressor_*': .35, 'lid_tightener_*': .2, 'lip_pucker_*': .22 }),
  Doubt: { outer_brow_raiser_l: .85, inner_brow_raiser_l: .45, brow_lowerer_r: .55, lid_tightener_r: .35, lip_corner_depressor_l: .2, lip_corner_depressor_r: .3, mouth_right: .22, lip_pressor_l: .25, lip_pressor_r: .25 }, Worried: S({ 'inner_brow_raiser_*': .8, 'brow_lowerer_*': .5, 'lip_pressor_*': .3, 'lip_stretcher_*': .2, ...K(.18, .05), 'upper_lid_raiser_*': .15 }),
  Tired: S({ 'eyes_closed_*': .42, 'inner_brow_raiser_*': .2, 'lip_corner_depressor_*': .18, jaw_drop: .05 }), Pain: S({ 'brow_lowerer_*': .9, 'eyes_closed_*': .85, 'cheek_raiser_*': .8, 'nose_wrinkler_*': .5, 'upper_lip_raiser_*': .5, 'lip_stretcher_*': .5, 'lower_lip_depressor_*': .3, jaw_drop: .12 }),
  Wink: { eyes_closed_l: 1, cheek_raiser_l: .72, lip_corner_puller_l: .62, lip_corner_puller_r: .3, outer_brow_raiser_r: .3, cheek_raiser_r: .15 }, Kiss: S({ 'lip_pucker_*': .95, ...F(.18), 'eyes_closed_*': .25, 'inner_brow_raiser_*': .15 }), Puff: S({ 'cheek_puff_*': 1, 'lip_pressor_*': .5, 'inner_brow_raiser_*': .2 }), Tongue: S({ jaw_drop: .42, tongue_out: .9, 'lip_corner_puller_*': .45, 'cheek_raiser_*': .4 })
};
/** Mouth shapes of speech, for lip sync by hand. */
export const SPEECH = {
  Rest: {}, 'M B P': S({ lips_toward: .2, 'lip_pressor_*': .45, ...K(.22, .16) }), 'F V': S({ ...K(.62, 0), 'upper_lip_raiser_*': .3, jaw_drop: .06, 'lip_stretcher_*': .1 }), 'Th': S({ jaw_drop: .13, tongue_out: .28, tongue_up: .2, 'lower_lip_depressor_*': .12, 'upper_lip_raiser_*': .1 }), 'T D S': S({ jaw_drop: .06, 'lip_stretcher_*': .25, 'lower_lip_depressor_*': .28, 'upper_lip_raiser_*': .16, tongue_up: .4 }),
  'Sh Ch': S({ ...F(.62), 'lip_pucker_*': .25, jaw_drop: .1, 'lower_lip_depressor_*': .15 }), L: S({ jaw_drop: .22, tongue_up: .8, tongue_out: .1, 'lower_lip_depressor_*': .12 }), 'K G': S({ jaw_drop: .2, 'lower_lip_depressor_*': .14, 'upper_lip_raiser_*': .1 }), R: S({ 'lip_pucker_*': .38, ...F(.3), jaw_drop: .14 }),
  Ah: S({ jaw_drop: .55, 'lower_lip_depressor_*': .16, 'upper_lip_raiser_*': .12 }), Eh: S({ jaw_drop: .32, 'lip_stretcher_*': .25, 'lower_lip_depressor_*': .2, 'upper_lip_raiser_*': .14 }), Ee: S({ jaw_drop: .1, 'lip_stretcher_*': .5, 'lip_corner_puller_*': .28, 'lower_lip_depressor_*': .3, 'upper_lip_raiser_*': .18 }), Oh: S({ jaw_drop: .36, ...F(.45), 'lip_pucker_*': .3 }), Oo: S({ jaw_drop: .1, 'lip_pucker_*': .8, ...F(.35) }), 'W Q': S({ jaw_drop: .05, 'lip_pucker_*': .95, ...F(.18) })
};
export const PRESETS = { ...FEEL, ...SPEECH };
