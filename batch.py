#!/usr/bin/env python3
"""Render independent real frames in Blood; cache static color+depth for each unchanged view."""
import argparse, concurrent.futures, hashlib, json, itertools, subprocess, time
from pathlib import Path
from PIL import Image
import bridge

def key(r):
    return (r["static"], json.dumps([r["width"], r["height"], r["camera"], r["lights"]], sort_keys=True))

def shard(batch, source, output, binary, idx, preset):
    begin=time.perf_counter()
    tmp=output / f"job-{idx:03d}"
    tmp.mkdir()
    rec=batch[0][1]
    static=bridge.pack_npz(bridge.frame_path(source, rec["static"]))
    count=sum(len(b) for b in static)
    static_path=tmp/"static.rbs"
    bridge.write_rbs(static_path, dict(rec, triangles=count), static)
    args=[str(binary), {"studio":"mesh-batch","cast":"mesh-batch-cast","preview":"mesh-batch-preview"}[preset], str(static_path)]
    bytes_written=static_path.stat().st_size
    for number,r in batch:
        dyn=bridge.pack_npz(bridge.frame_path(source, r["dynamic"]))
        n=sum(len(b) for b in dyn)
        packed=tmp/f"{number:06d}.rbs"
        assert count+n==r["triangles"]
        bridge.write_rbs(packed,dict(r,triangles=n),dyn)
        bytes_written+=packed.stat().st_size
        args.extend([str(packed),str(output/f"{number:06d}.ppm")])
    ready=time.perf_counter()
    subprocess.run(args,check=True)
    done=time.perf_counter()
    return dict(shard=idx, frames=len(batch),static_triangles=count,bytes_written=bytes_written,
                prep_s=ready-begin,native_s=done-ready)

def png_job(ppm):
    with Image.open(ppm) as im:
        im.save(ppm.with_suffix(".png"),compress_level=2)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--bin",type=Path,required=True)
    p.add_argument("--input",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--frames",type=int,default=60)
    p.add_argument("--start",type=int,default=0)
    p.add_argument("--preset",choices=["studio","cast","preview"],default="studio")
    p.add_argument("--preview",action="store_true",help="adaptive 2x2 shadow lookup on depth-continuous surfaces")
    p.add_argument("--workers",type=int,default=4)
    a=p.parse_args()
    manifest_path=a.input/"manifest.json"; manifest=json.loads(manifest_path.read_text())
    frames=manifest["frames"][a.start:a.start+a.frames]
    if not (0<=a.start and 1<=a.frames<=480 and 1<=a.workers<=8 and len(frames)==a.frames):
        p.error("invalid frame range or worker count")
    a.out.mkdir(parents=True)
    chunks=[]
    # One static render per unchanged camera/light/geometry segment in each shard.
    step=max(1,(len(frames)+a.workers-1)//a.workers)
    for _,group in itertools.groupby(enumerate(frames),key=lambda item:key(item[1])):
        group=list(group)
        chunks.extend(group[k:k+step] for k in range(0,len(group),step))
    start=time.perf_counter()
    with concurrent.futures.ThreadPoolExecutor(max_workers=a.workers) as pool:
        futures=[pool.submit(shard,c,a.input,a.out,a.bin.resolve(),i,"preview" if a.preview else a.preset) for i,c in enumerate(chunks)]
        stats=[f.result() for f in futures]
        raw_time=time.perf_counter()-start
        ppms=sorted(a.out.glob("*.ppm"))
        assert len(ppms)==a.frames
        # Raw result already includes temporary pack I/O and PPM output.
        list(pool.map(png_job,ppms))
        png_time=time.perf_counter()-start
    pngs=sorted(a.out.glob("*.png"))
    out=dict(preset="preview" if a.preview else a.preset,frames=a.frames, source_fps=manifest["fps"],workers=a.workers,
             unique_ppm=len({hashlib.sha256(f.read_bytes()).digest() for f in ppms}),
             unique_png=len({hashlib.sha256(f.read_bytes()).digest() for f in pngs}),
             manifest_sha256=hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
             binary_sha256=hashlib.sha256(a.bin.read_bytes()).hexdigest(),
             prep_and_native_wall_s=raw_time, total_png_wall_s=png_time,
             fps_ppm=a.frames/raw_time,fps_png=a.frames/png_time,shards=stats)
    (a.out/"benchmark.json").write_text(json.dumps(out,indent=2)+"\n")
    print(json.dumps(out,indent=2))
if __name__=="__main__":
    main()
