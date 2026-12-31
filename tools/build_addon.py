"""Packs the Blender add-on with the model data the website already has. Runs on every deploy, needs only Python."""
import os, zipfile
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); A = os.path.join(R, 'addon', 'headcast'); P = os.path.join(R, 'public'); O = os.path.join(P, 'headcast_blender.zip')
from_site = {'skin_layers.py': 'skin_layers.py', 'NOTICE.txt': 'NOTICE.txt', **{f'data/{n}': f'{d}/{n}' for d, ns in (('data', ('head.bin', 'head.json')), ('figure', ('figure.bin', 'figure.json', 'people.bin', 'people.json', 'features.json'))) for n in ns}}
with zipfile.ZipFile(O, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as z:
    for d, ds, fs in os.walk(A):
        ds[:] = [x for x in ds if x != '__pycache__']
        for f in sorted(fs):
            p = os.path.join(d, f); n = os.path.relpath(p, A).replace(os.sep, '/')
            if n not in from_site and not f.endswith('.pyc'): z.write(p, n)
    for n, s in from_site.items(): z.write(os.path.join(P, s), n)
print('Blender add-on', round(os.path.getsize(O) / 1e6, 1), 'MB')
