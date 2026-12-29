"""Converts Google's GLR TFLite model to ONNX so WebGPU runs it correctly. Weights are stored as 16-bit
floats and widened on load, which halves the download. Needs: tf2onnx, tensorflow-cpu, onnx.
usage: glr_to_onnx.py model.tflite out.onnx"""
import sys, subprocess, numpy as np, onnx
from onnx import helper, numpy_helper, TensorProto
src, dst = sys.argv[1:3]
subprocess.run([sys.executable, '-m', 'tf2onnx.convert', '--tflite', src, '--output', dst, '--opset', '17'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
m = onnx.load(dst); g = m.graph
for n in g.node:
    if n.op_type == 'TFL_GELU':
        approx = any(a.name == 'approximate' and a.i for a in n.attribute)
        del n.attribute[:]; n.op_type = 'FastGelu' if approx else 'Gelu'; n.domain = 'com.microsoft'
m.opset_import.append(helper.make_opsetid('com.microsoft', 1))
casts = []
for i, t in enumerate(list(g.initializer)):
    a = numpy_helper.to_array(t)
    if a.dtype != np.float32 or a.size < 256: continue
    g.initializer.remove(t); g.initializer.append(numpy_helper.from_array(a.astype(np.float16), t.name + '_f16'))
    casts.append(helper.make_node('Cast', [t.name + '_f16'], [t.name], to=TensorProto.FLOAT))
nodes = casts + list(g.node); del g.node[:]; g.node.extend(nodes)
onnx.checker.check_model(m); onnx.save(m, dst)
