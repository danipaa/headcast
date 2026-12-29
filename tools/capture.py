"""Full-quality GNM capture: GLR vit_large + GMR vit_large + video fitter.

Runs model stages one after another so it fits in ~7 GB of RAM.
Usage: python capture.py VIDEO OUT.npz [--glr DIR --gmr DIR --gnm NPZ] [--max-frames N]
"""
import argparse, dataclasses, gc, os, pickle, time
import numpy as np
from gnm.prediction import gnm_loader
from gnm.prediction.fitter import collection as C, first_order_fitter, forward, parameters as P, sample_data_loader
from gnm.prediction.fitter.losses import face_losses
from gnm.prediction.fitter.processors import (box as box_p, gmr as gmr_p, intrinsics, landmark_weights,
    landmarks as lm_p, pipeline, pnp_initializer)
from gnm.prediction.fitter.scenarios import collection_builder, presets, scenario
from gnm.prediction.models import catalog
from gnm.prediction.predictors import gmr, landmarks
from gnm.prediction.predictors.detectors import sliding_window_detector, iterative_detector
from gnm.prediction.predictors.trackers import landmark_tracker
from gnm.shape import gnm_jax, gnm_numpy

ap = argparse.ArgumentParser()
ap.add_argument('video'); ap.add_argument('out'); ap.add_argument('--glr'); ap.add_argument('--gmr')
ap.add_argument('--max-frames', type=int)
ap.add_argument('--track', help='small GLR dir used only to follow the face box')
ap.add_argument('--refine', type=int, default=1); ap.add_argument('--fit-steps', type=int); ap.add_argument('--resume', help='pickle checkpoint path')
a = ap.parse_args()
V, H = gnm_numpy.GNMMajorVersion.V4, gnm_numpy.GNMVariant.HEAD
t0 = time.time(); say = lambda *x: print(f'[{time.time()-t0:6.0f}s]', *x, flush=True)

s = sample_data_loader.load_sample(a.video, max_frames=a.max_frames)
say('frames', s.images.shape)
gnm_np = gnm_loader.load_gnm_from_remote(gnm_numpy.GNM, version=V, variant=H)
gnm_jnp = gnm_jax.GNM.from_gnm(gnm_np)
builder = collection_builder.CollectionBuilder.from_scenario(
    scenario.Scenario.SINGLE_PERSON_VIDEO, gnm_np=gnm_np, image_processor=s.image_processor)

def cached(model, tag):
    """Keep each single-frame prediction on disk so an interrupted run resumes."""
    if not ck: return model
    d = ck + '.' + tag; os.makedirs(d, exist_ok=True); f = model.predict_from_rois; n = [0]
    def g(*x, **k):
        q = f'{d}/{n[0]:05d}.pkl'; n[0] += 1
        if os.path.exists(q): return pickle.load(open(q, 'rb'))
        r = f(*x, **k); pickle.dump(r, open(q + '.t', 'wb')); os.replace(q + '.t', q); say(tag, n[0]); return r
    object.__setattr__(model, 'predict_from_rois', g); return model
def run(procs, col, par, done=0):
    for p in procs:
        n = type(p).__name__; col, par = pipeline.ProcessorPipeline(processors=(p,)).process(col, par); say('done', n)
    return col, par

ck = a.resume
def save(tag):
    if ck: pickle.dump((tag, col, par), open(ck, 'wb'))
tag = ''
if ck and os.path.exists(ck): tag, col, par = pickle.load(open(ck, 'rb')); say('resumed after', tag)
if not tag:
    lm = landmarks.LandmarkModel.from_custom_dir(a.glr) if a.glr else landmarks.LandmarkModel.from_remote(
        version=V, variant=H, preset=catalog.LandmarkModelPreset.VIT_LARGE)
    lm = cached(lm, 'glr')
    tr = landmarks.LandmarkModel.from_custom_dir(a.track) if a.track else lm
    det = iterative_detector.IterativeDetector(model=tr)
    col, par = run([builder.processors[0],
        box_p.DetectorTrackerBoxProcessor(tracker=landmark_tracker.LandmarkTracker(model=tr, detector=det, verbose=False)),
        lm_p.DenseLandmarksProcessor(model=lm, refinement_steps=a.refine, batch_size=1), *builder.processors[1:],
        landmark_weights.OutOfFrameWeightsProcessor(), intrinsics.IntrinsicsFromImageSizeProcessor()],
        C.Collection(), P.FittingParameters())
    del lm, tr, det; gc.collect()
    save('landmarks'); tag = 'landmarks'
if tag == 'landmarks':
    gm = gmr.GMRModel.from_custom_dir(a.gmr, signature='inference_with_camera_to_image') if a.gmr else gmr.GMRModel.from_remote(
        version=V, variant=H, preset=catalog.GMRModelPreset.VIT_LARGE, signature='inference_with_camera_to_image')
    gm = cached(gm, 'gmr')
    col, par = run([gmr_p.GMRProcessor(model=gm, gnm_np=gnm_np, batch_size=1)], col, par)
    del gm; gc.collect()
    save('gmr')
stages = presets.video_preset()
if a.fit_steps:
    stages = tuple(dataclasses.replace(x, num_steps=a.fit_steps, learning_rate=presets.warmup_cosine_schedule(a.fit_steps),
        **({'sampler': dataclasses.replace(x.sampler, steps_per_chunk=a.fit_steps)} if hasattr(x.sampler, 'steps_per_chunk') else {})) for x in stages)
fit = first_order_fitter.FirstOrderFitter(stages=stages,
    forward_fn=lambda parameters, collection: forward.landmark_fitting_forward(
        gnm_jnp=gnm_jnp, parameters=parameters, collection=collection),
    losses=face_losses.build_face_loss(gnm_np=gnm_np), verbose=False)
col, par = run([pnp_initializer.GNMPnPInitializer(gnm_np=gnm_np), fit], col, par)

T = s.images.shape[0]
g = par.gnm.broadcast_to((1, T, 1)).as_dict()
cam = par.camera.broadcast_to((1, T, 1))
out = {k: np.asarray(v)[0, :, 0] for k, v in g.items()}
# world -> pixel matrix, solved numerically from the fitted camera so any convention works
out['K'] = np.asarray(cam.intrinsic_matrix)[0, :, 0]
out['W2C'] = np.asarray(cam.world_to_camera_matrix)[0, :, 0]
fw = forward.landmark_fitting_forward(gnm_jnp=gnm_jnp, parameters=par, collection=col)
pred, obs = np.asarray(fw.landmarks_2d)[0, :, 0], np.asarray(col.landmarks.points)
obs = obs.reshape(pred.shape); err = np.linalg.norm(pred - obs, axis=-1)
out.update(landmarks_2d=obs, landmarks_fit=pred, images=np.asarray(s.images))
np.savez_compressed(a.out, **out)
say('mean landmark error px', err.mean().round(3), 'median', np.median(err).round(3), 'K', out['K'][0].round(1).tolist(), 'W2C', out['W2C'][0].round(3).tolist())
