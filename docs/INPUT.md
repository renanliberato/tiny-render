# Evaluated mesh input

The adapters expect a directory with `manifest.json` and local NPZ files. Each frame specifies the static and dynamic triangle streams in world coordinates, dimensions, camera and lights. The renderer consumes evaluated geometry; it does not load Blender scenes or rigs.

```json
{
  "case": "triangle-demo",
  "fps": 24,
  "source_sha256": {},
  "frames": [
    {
      "index": 0,
      "t": 0.0,
      "width": 540,
      "height": 960,
      "static": "empty.npz",
      "dynamic": "triangle.npz",
      "triangles": 1,
      "camera": {
        "type": "PERSP",
        "position": [0, -3, 2],
        "focal": [0, 0, 0],
        "up": [0, 0, 1],
        "view_angle_deg": 45,
        "parallel_scale": 1,
        "clip": [0.01, 100]
      },
      "lights": [
        {"position": [-3, -4, 6], "focal": [0, 0, 0], "energy": 1}
      ]
    }
  ]
}
```

Each NPZ contains a `meta` scalar string encoding a JSON list of groups and arrays named `p<key>`, `n<key>` for each group. Positions and per-corner normals are float32 arrays of shape `(triangles * 3, 3)`. A group material contains a name, linear RGB color (0–1), roughness and metalness. E.g.:

```python
import numpy as np
import json

p = np.array([[-.8, 0, -.6], [.8, 0, -.6], [0, 0, .8]], dtype=np.float32)
n = np.repeat([[0., -1., 0.]], 3, axis=0).astype(np.float32)
meta = [{"key": 0, "triangles": 1,
         "material": {"name": "matte", "color": [.1, .3, .65],
                      "rough": .65, "metal": 0.}}]
np.savez("triangle.npz", meta=np.array(json.dumps(meta)), p0=p, n0=n)
np.savez("empty.npz", meta=np.array("[]"))
```

Save the sample manifest and NPZs in a fresh directory and point the adapters at it. Frames must be in order with zero-based contiguous indices and dimensions matching the sequence. Static files identify identical static geometry between frames; if geometry or colors change, use a new filename. Use local, trusted inputs; the packer rejects symlinked NPZs and disables NumPy pickle loading. Optional `rig_sha256` tracks an upstream rig identity if provided; Tiny Render does not open the rig.

Limits: at most 1,000,000 triangles per packed stream and 2.4 MP per frame, width 16–2160, height 16–3840. The Studio adapter uses a 24 fps source manifest; bridge and batch expose frame range options. No audio.

## Native binary format (RBS3)

Little endian: 5 unsigned 32-bit values (magic `RBS3`, width, height, triangle count, orthographic flag), then 24 float32 values: eye, focal, up (3 each), parallel scale or tangent of half vertical field of view, near, far, key light direction (3), one reserved float, two fill directions (3 each) and relative weights (one each). Each triangle is 23 float32 values: 9 vertex positions, 9 corner normals, 3 sRGB values, roughness, metalness. Older RBS1/2 headers remain accepted by the native reader; RBS3 is recommended.

The native binary accepts `mesh INPUT.rbs OUTPUT.ppm`, `mesh-cast`, and `mesh-preview`. See `main.blood` for batch and procedural demo entry points.
