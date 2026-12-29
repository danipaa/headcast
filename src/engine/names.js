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
export const PRESETS = {
  Neutral: {}, Smile: S({ 'lip_corner_puller_*': .75, 'cheek_raiser_*': .55, 'dimpler_*': .2 }), Laugh: S({ 'lip_corner_puller_*': .9, 'cheek_raiser_*': .8, jaw_drop: .45, 'upper_lip_raiser_*': .35, 'lid_tightener_*': .4 }),
  Surprise: S({ 'inner_brow_raiser_*': .9, 'outer_brow_raiser_*': .9, 'upper_lid_raiser_*': .8, jaw_drop: .6 }), Angry: S({ 'brow_lowerer_*': 1, 'lid_tightener_*': .6, 'nose_wrinkler_*': .5, 'lip_pressor_*': .7, 'lip_tightener_*': .5 }),
  Sad: S({ 'inner_brow_raiser_*': .9, 'brow_lowerer_*': .3, 'lip_corner_depressor_*': .8, chin_raiser_b: .5, 'eyes_closed_*': .2 }), Disgust: S({ 'nose_wrinkler_*': 1, 'upper_lip_raiser_*': .7, 'brow_lowerer_*': .5 }),
  Wink: { eyes_closed_l: 1, cheek_raiser_l: .7, lip_corner_puller_l: .6, lip_corner_puller_r: .2 }, Kiss: S({ 'lip_pucker_*': 1, lip_funneler_lt: .3, lip_funneler_rt: .3 }), Puff: S({ 'cheek_puff_*': 1, 'lip_pressor_*': .5 }),
  Tongue: S({ jaw_drop: .45, tongue_out: .9, 'lip_corner_puller_*': .4 }), Smirk: { lip_corner_puller_r: .8, dimpler_r: .6, outer_brow_raiser_l: .6, cheek_raiser_r: .3 },
};
