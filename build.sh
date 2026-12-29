#!/usr/bin/env bash
# Rebuilds every large file from its official source, then builds the site.
set -euo pipefail
HF=https://huggingface.co/google; GH=https://raw.githubusercontent.com/google/GNM/main/gnm/prediction/fitter/sample_data/video
get(){ mkdir -p "$(dirname "$2")"; [ -s "$2" ] || curl -fsSL --retry 5 --retry-all-errors -o "$2" "$1"; }
get $HF/glr-v4/resolve/main/v4_0/tflite/glr_head_small/model.tflite public/models/glr_head_small.tflite & 
get $HF/glr-v4/resolve/main/v4_0/tflite/glr_head_small/metadata.json .m/tflite/glr_head_small/metadata.json &
for f in gnm_head gnm_openxr_head gnm_body; do get $HF/gnm-v4/resolve/main/v4_0/$f.npz .m/v4_0/$f.npz & done
get $GH/set_01/clip_01.mp4 public/demos/clip1.mp4 & get $GH/set_02/clip_01.mp4 public/demos/hero.mp4 & get $GH/set_03/clip_01.mp4 public/demos/clip3.mp4 & get $GH/set_04/clip_01.mp4 public/demos/clip4.mp4 &
wait
[ "$(stat -c %s public/models/glr_head_small.tflite)" = 33359088 ]
mkdir -p public/litert public/data; cp node_modules/@litertjs/core/wasm/litert_wasm_{internal,compat_internal}.* public/litert/
if [ ! -s public/data/body.bin ]; then
  python3 -m venv .v 2>/dev/null || { python3 -m pip install -q --break-system-packages virtualenv && python3 -m virtualenv -q .v; }
  .v/bin/pip install -q "numpy<2.4" scipy absl-py "etils[epath,enp]" immutabledict importlib_resources jaxtyping opt-einsum typeguard==2.13.3 typing_extensions
  [ -d .g ] || git clone -q --depth 1 https://github.com/google/GNM .g
  GNM_MODELS=.m .v/bin/python tools/prep_assets.py
  GNM_MODELS=.m GNM_CACHE_DIR=.m PYTHONPATH=.g .v/bin/python tools/prep_body.py
fi
npx vite build
