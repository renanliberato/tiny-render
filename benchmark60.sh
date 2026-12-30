#!/usr/bin/env bash
set -euo pipefail
bin=${1:?render-blood binary}
out=${2:?new output directory}
mkdir -p "$(dirname "$out")"
mkdir "$out"
mkdir "$out/seq" "$out/par"
time "$bin" demo "$out/seq" 540 960 60
time (
  pids=()
  for start in 0 15 30 45; do
    "$bin" demo "$out/par" 540 960 60 "$start" "$((start+15))" &
    pids+=("$!")
  done
  for pid in "${pids[@]}"; do wait "$pid"; done
)
diff -qr "$out/seq" "$out/par"
[[ $(find "$out/par" -name '*.ppm' -exec sha256sum {} + | cut -d ' ' -f1 | sort -u | wc -l) -eq 60 ]]
time ffmpeg -nostdin -v error -n -threads 2 -framerate 60 -start_number 0 \
  -i "$out/par/%d.ppm" -frames:v 60 -c:v libx264 -preset ultrafast -crf 18 \
  -threads 4 -pix_fmt yuv420p "$out/prova60.mp4"
ffmpeg -nostdin -v error -xerror -threads 1 -i "$out/prova60.mp4" -f null -
[[ $(ffprobe -v error -count_frames -select_streams v:0 -show_entries stream=nb_read_frames -of csv=p=0 "$out/prova60.mp4") -eq 60 ]]
[[ $(ffprobe -v error -select_streams v:0 -show_entries stream=r_frame_rate -of csv=p=0 "$out/prova60.mp4") == "60/1" ]]
echo "OK: 60 PPM únicos, determinismo seq/par, MP4 60fps."
