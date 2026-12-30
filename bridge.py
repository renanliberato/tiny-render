#!/usr/bin/env python3
"""Convert evaluated mesh NPZ export to RBS3; Blood renders all pixels."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import statistics
import struct
import subprocess
import time

import numpy as np
from PIL import Image

HEADER = struct.Struct("<5I24f")
MAGIC = int.from_bytes(b"RBS3", "little")
MAX_TRIANGLES = 1_000_000


def srgb(linear):
    color = np.clip(linear, 0, 1)
    return np.where(color <= .0031308, 12.92 * color, 1.055 * color ** (1 / 2.4) - .055)


def frame_path(source, name):
    if not isinstance(name, str) or Path(name).name != name or not name.endswith(".npz"):
        raise ValueError(f"not an export NPZ basename: {name!r}")
    path = source / name
    if not path.is_file() or path.is_symlink():
        raise ValueError(f"missing or symlinked NPZ: {path}")
    return path


def pack_npz(path):
    parts = []
    with np.load(path, allow_pickle=False) as data:
        for row in json.loads(data["meta"].item()):
            key = row["key"]
            pts = np.asarray(data[f"p{key}"], dtype="<f4")
            norms = np.asarray(data[f"n{key}"], dtype="<f4")
            if pts.ndim != 2 or pts.shape != norms.shape or pts.shape[1] != 3 or len(pts) % 3:
                raise ValueError(f"invalid triangle stream: {path} part {key}")
            if len(pts) // 3 != row["triangles"] or not np.isfinite(pts).all() or not np.isfinite(norms).all():
                raise ValueError(f"invalid geometry data: {path} part {key}")
            mat = row["material"]
            color = srgb(mat["color"])
            if color.shape != (3,) or not np.isfinite(color).all():
                raise ValueError(f"invalid material color: {path} part {key}")
            if any(n in mat["name"].lower() for n in ("porcelain", "fracture surface")):
                color *= .83
            block = np.empty((len(pts) // 3, 23), dtype="<f4")
            block[:, :9] = pts.reshape(-1, 9)
            block[:, 9:18] = norms.reshape(-1, 9)
            block[:, 18:21] = color
            block[:, 21] = float(mat.get("rough", .55))
            block[:, 22] = float(mat.get("metal", 0.))
            parts.append(block)
    return parts


def write_rbs(path, rec, chunks):
    cam = rec["camera"]
    ortho = cam["type"] == "ORTHO"
    if cam["type"] not in ("ORTHO", "PERSP"):
        raise ValueError(f"unsupported camera: {cam['type']}")
    scale = cam["parallel_scale"] if ortho else math.tan(math.radians(cam["view_angle_deg"]) / 2)
    lights = sorted(rec["lights"],key=lambda x:x["energy"],reverse=True)
    key = lights[0] if lights else None
    def direction(q): return [p-f for p,f in zip(q["position"],q["focal"])]
    light = direction(key) if key else [-.5, -.8, 1.4]
    max_energy = max(key["energy"],1e-6) if key else 1.0
    fills=[]
    for i,fallback in [(1,[.5,.8,.7]),(2,[.8,-.5,.9])]:
        if i < len(lights):
            fills += direction(lights[i])+[.42*lights[i]["energy"]/max_energy+.12]
        else:
            fills += fallback+[.25]
    count = sum(len(b) for b in chunks)
    if not 0 <= count <= MAX_TRIANGLES or count != rec["triangles"]:
        raise ValueError(f"triangle count mismatch: {count} vs {rec['triangles']}")
    w, h = rec["width"], rec["height"]
    if not (16 <= w <= 2160 and 16 <= h <= 3840 and w*h <= 2_400_000):
        raise ValueError(f"unsupported dimensions: {w}x{h}")
    eye, focal, up = cam["position"], cam["focal"], cam["up"]
    forward = np.subtract(focal, eye)
    params = [*eye, *focal, *up, scale, *cam["clip"], *light, 0., *fills]
    if (not all(math.isfinite(x) for x in params) or scale <= 0
            or not 0 < cam["clip"][0] < cam["clip"][1]
            or np.linalg.norm(np.cross(forward, up)) < 1e-6):
        raise ValueError("invalid camera/light")
    with path.open("wb") as f:
        f.write(HEADER.pack(MAGIC, w, h, count, int(ortho), *params))
        for block in chunks:
            f.write(memoryview(block).cast("B"))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--bin", type=Path, required=True)
    p.add_argument("--input", type=Path, required=True, help="folder with evaluated mesh manifest+NPZ")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--preset",choices=["studio","cast","preview"],default="studio")
    p.add_argument("--start", type=int, default=0)
    p.add_argument("--frames", type=int, default=24)
    p.add_argument("--keep-rbs", action="store_true", help="retain packed triangles for debugging")
    a = p.parse_args()
    manifest_path = a.input / "manifest.json"
    man = json.loads(manifest_path.read_text())
    frames = man["frames"][a.start:a.start+a.frames]
    if a.start < 0 or not 1 <= a.frames <= 480 or len(frames) != a.frames:
        p.error("requested span must exist and contain 1–480 frames")
    a.out.mkdir(parents=True)
    rows = []
    static_name = None
    static = []
    for i, rec in enumerate(frames):
        begin = time.perf_counter()
        if rec["static"] != static_name:
            static = pack_npz(frame_path(a.input, rec["static"]))
            static_name = rec["static"]
        rbs, ppm, png = (a.out / f"{i:06d}.{ext}" for ext in ("rbs", "ppm", "png"))
        write_rbs(rbs, rec, static + pack_npz(frame_path(a.input, rec["dynamic"])))
        ready = time.perf_counter()
        subprocess.run([str(a.bin.resolve()), {"studio":"mesh","cast":"mesh-cast","preview":"mesh-preview"}[a.preset], str(rbs), str(ppm)], check=True)
        rendered = time.perf_counter()
        with Image.open(ppm) as im:
            if im.size != (rec["width"], rec["height"]):
                raise ValueError("renderer returned wrong resolution")
            im.save(png, compress_level=2)
        ppm.unlink()
        if not a.keep_rbs:
            rbs.unlink()
        done = time.perf_counter()
        rows.append(dict(index=rec["index"], t=rec["t"], w=rec["width"], h=rec["height"],
                         triangles=rec["triangles"], bridge_s=ready-begin,
                         native_s=rendered-ready, png_s=done-rendered, wall_s=done-begin,
                         sha256=hashlib.sha256(png.read_bytes()).hexdigest()))
        print(f"Blood {rec['index']}: {rec['triangles']:,} tris, {done-begin:.3f}s", flush=True)
    metrics = {k: statistics.median(r[k] for r in rows) for k in ("bridge_s", "native_s", "png_s", "wall_s")}
    (a.out / "benchmark.json").write_text(json.dumps({
        "backend": "blood-cpu-raster-v4", "preset": a.preset, "fps": man["fps"], "case": man["case"],
        "manifest_sha256": hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
        "binary_sha256": hashlib.sha256(a.bin.read_bytes()).hexdigest(),
        "median": metrics, "frames": rows
    }, indent=2) + "\n")


if __name__ == "__main__":
    main()
