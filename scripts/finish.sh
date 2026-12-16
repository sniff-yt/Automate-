#!/usr/bin/env bash
# usage: bash finish.sh <out-prefix> clip1.mp4 clip2.mp4  -> <out-prefix>-raw.mp4 and <out-prefix>-ps2.mp4
set -euo pipefail
name="$1"; shift
outdir="$(dirname "$name")"; mkdir -p "$outdir"
parts=()
i=0
for f in "$@"; do
  i=$((i+1))
  # cut the trailing fade-to-black: find last non-black frame time
  end=$(ffmpeg -hide_banner -i "$f" -vf "blackdetect=d=0.2:pix_th=0.08" -an -f null - 2>&1 | grep -o 'black_start:[0-9.]*' | tail -1 | cut -d: -f2 || true)
  dur=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$f")
  if [ -n "$end" ] && python3 -c "import sys; sys.exit(0 if float('$end')>float('$dur')-3 else 1)"; then t="$end"; else t="$dur"; fi
  ffmpeg -loglevel error -y -i "$f" -t "$t" -vf "scale=720:1280,fps=30,setsar=1" -c:v libx264 -crf 16 -pix_fmt yuv420p -c:a aac -ar 48000 -ac 2 "$outdir/part$i.mp4"
  parts+=("$outdir/part$i.mp4")
done
inputs=(); filt=""
for j in "${!parts[@]}"; do inputs+=(-i "${parts[$j]}"); filt+="[$j:v][$j:a]"; done
filt+="concat=n=${#parts[@]}:v=1:a=1[v][a]"
ffmpeg -loglevel error -y "${inputs[@]}" -filter_complex "$filt" -map "[v]" -map "[a]" -c:v libx264 -crf 16 -pix_fmt yuv420p -c:a aac "$name-raw.mp4"
# PS2 look (vertical) + 1.5x speed, pitch kept
ffmpeg -loglevel error -y -i "$name-raw.mp4" -filter_complex "[0:v]scale=406:720:flags=bilinear,scale=720:1280:flags=bicubic,unsharp=3:3:0.25,eq=contrast=1.03:brightness=0.015:saturation=1.04:gamma=1.03,setpts=PTS/1.5[v];[0:a]atempo=1.5[a]" -map "[v]" -map "[a]" -c:v libx264 -crf 18 -pix_fmt yuv420p -c:a aac -b:a 192k "$name-ps2.mp4"
rm -f "$outdir"/part*.mp4
echo "wrote $name-ps2.mp4 ($(ffprobe -v error -show_entries format=duration -of csv=p=0 $name-ps2.mp4)s)"
