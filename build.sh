#!/usr/bin/env bash
# Rebuilds every large file from its official source, then builds the site.
set -euo pipefail
HF=https://huggingface.co/google
get(){ mkdir -p "$(dirname "$2")"; [ -s "$2" ] || curl -fsSL --retry 5 --retry-all-errors -o "$2" "$1"; }
get $HF/glr-v4/resolve/main/v4_0/tflite/glr_head_small/model.tflite public/models/glr_head_small.tflite & 
get $HF/glr-v4/resolve/main/v4_0/tflite/glr_head_small/metadata.json .m/tflite/glr_head_small/metadata.json &
for f in gnm_head gnm_openxr_head gnm_body; do get $HF/gnm-v4/resolve/main/v4_0/$f.npz .m/v4_0/$f.npz & done
wait
[ "$(stat -c %s public/models/glr_head_small.tflite)" = 33359088 ]; [ -s public/models/glr_head_small.onnx ] # converted by tools/glr_to_onnx.py
mkdir -p public/litert public/data; cp node_modules/@litertjs/core/wasm/litert_wasm_{internal,compat_internal}.* public/litert/
if [ ! -s public/data/body.bin ]; then
  python3 -m venv .v 2>/dev/null || { python3 -m pip install -q --break-system-packages virtualenv && python3 -m virtualenv -q .v; }
  .v/bin/pip install -q "numpy<2.4" scipy absl-py "etils[epath,enp]" immutabledict importlib_resources jaxtyping opt-einsum typeguard==2.13.3 typing_extensions
  [ -d .g ] || git clone -q --depth 1 https://github.com/google/GNM .g
  GNM_MODELS=.m .v/bin/python tools/prep_assets.py
  GNM_MODELS=.m GNM_CACHE_DIR=.m PYTHONPATH=.g .v/bin/python tools/prep_body.py
fi
python3 tools/build_addon.py
npx vite build
