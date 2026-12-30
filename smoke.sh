#!/usr/bin/env bash
set -euo pipefail
bin=${1:?render-blood binary}
out=${2:?new output directory}
mkdir -p "$(dirname "$out")"
mkdir "$out" # Never mix runs.
mkdir "$out/a" "$out/b"
"$bin" demo "$out/a" 540 960 24
"$bin" demo "$out/b" 540 960 24
diff -qr "$out/a" "$out/b"
for dir in "$out/a" "$out/b"; do
  ffmpeg -nostdin -v error -n -threads 1 -framerate 24 -start_number 0 \
    -i "$dir/%d.ppm" -frames:v 24 -threads 1 "$dir/%06d.png"
done
diff -qr "$out/a" "$out/b"
[[ $(find "$out/a" -name '*.png' -exec sha256sum {} + | cut -d ' ' -f1 | sort -u | wc -l) -eq 24 ]]
ffmpeg -nostdin -v error -n -threads 1 -framerate 24 -start_number 1 \
  -i "$out/a/%06d.png" -frames:v 24 -c:v libx264 -threads 1 -pix_fmt yuv420p "$out/prova.mp4"
ffmpeg -nostdin -v error -xerror -threads 1 -i "$out/prova.mp4" -f null -
[[ $(ffprobe -v error -count_frames -select_streams v:0 -show_entries stream=nb_read_frames \
  -of default=noprint_wrappers=1:nokey=1 "$out/prova.mp4") -eq 24 ]]
printf '%s\n' "OK: 24 PNG únicos e determinísticos; MP4 decodificado."
