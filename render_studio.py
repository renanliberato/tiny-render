#!/usr/bin/env python3
"""Blood Studio production adapter: manifest -> ordered checkpoint PNGs."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from PIL import Image

WINDOW = 96
ENGINE_ORIGIN = "tiny-render-studio-v1"
COMPILER_VERSION = "0.0.23"

def sha(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--bin", type=Path, required=True)
    p.add_argument("--input", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--width", type=int, required=True)
    p.add_argument("--height", type=int, required=True)
    p.add_argument("--workers", type=int, choices=range(1, 9), default=4)
    a = p.parse_args()
    here, binary = Path(__file__).resolve().parent, a.bin.resolve(strict=True)
    source = a.input.resolve(strict=True)
    mp = source / "manifest.json"
    man = json.loads(mp.read_text())
    frames = man["frames"]
    size = (a.width, a.height)
    if man.get("fps") != 24 or not frames or not 0 < a.width * a.height <= 2_400_000:
        p.error("Studio requires evaluated 24-fps frames and supported dimensions")
    for i, frame in enumerate(frames):
        if (frame["index"] != i or (frame["width"], frame["height"]) != size
                or frame["camera"]["type"] not in {"PERSP", "ORTHO"}):
            p.error(f"wrong resolution, index or unsupported camera at frame {i}")
    a.out.mkdir(parents=True, exist_ok=False)
    config = {
        "backend": "blood-studio", "preset": "studio", "shadow_map": False,
        "engine_origin": ENGINE_ORIGIN, "compiler_target": COMPILER_VERSION, "binary_sha256": sha(binary),
        "export_manifest_sha256": sha(mp), "source_sha256": man["source_sha256"],
        "source_fps": 24, "resolution": list(size), "frame_range_local": [0, len(frames)],
        "source_rig_sha256": man.get("rig_sha256"), "workers": a.workers, "window": WINDOW,
        "sources": {x: sha(here / x) for x in ("render_studio.py", "batch.py", "bridge.py")},
    }
    config["fingerprint"] = hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest()
    rows, batches = [], []
    start = time.monotonic()
    # Bound scratch I/O and keep no generated RBS/PPM in the final frame directory.
    with tempfile.TemporaryDirectory(prefix=".studio-", dir=a.out) as work:
        for lo in range(0, len(frames), WINDOW):
            count = min(WINDOW, len(frames) - lo)
            stage = Path(work) / str(lo)
            subprocess.run([sys.executable, str(here / "batch.py"), "--bin", str(binary),
                            "--input", str(source), "--out", str(stage), "--start", str(lo),
                            "--frames", str(count), "--preset", "studio",
                            "--workers", str(a.workers)], check=True)
            report = json.loads((stage / "benchmark.json").read_text())
            if (report["manifest_sha256"] != config["export_manifest_sha256"]
                    or report["binary_sha256"] != config["binary_sha256"] or report["preset"] != "studio"):
                raise RuntimeError("Blood batch provenance changed")
            batches.append(report)
            for j in range(count):
                i = lo + j
                png = stage / f"{j:06d}.png"
                with Image.open(png) as im:
                    if im.size != size or im.mode != "RGB":
                        raise RuntimeError(f"unexpected PNG layout: {i}")
                    im.verify()
                dst = a.out / f"{i:06d}.png"
                png.replace(dst)
                rows.append(dict(index=i, t=frames[i]["t"], png_sha256=sha(dst)))
            # TemporaryDirectory cleans on failure too; do not accumulate packs.
            import shutil
            shutil.rmtree(stage)
    (a.out / "provenance.json").write_text(json.dumps(config, indent=2) + "\n")
    (a.out / "benchmark.json").write_text(json.dumps({
        "config": config, "frames": rows, "batches": batches, "total_process_s": time.monotonic() - start,
    }, indent=2) + "\n")

if __name__ == "__main__":
    main()
