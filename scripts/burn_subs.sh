#!/usr/bin/env bash
# usage: bash burn_subs.sh in.mp4 subs.srt out.mp4  (vertical 9:16 yellow subtitles)
set -euo pipefail
esc=$(printf '%s' "$2" | sed "s/:/\\\\:/g")
ffmpeg -loglevel error -y -i "$1" -vf "subtitles='$esc':force_style='FontName=DejaVu Sans,FontSize=10.0,Bold=1,PrimaryColour=&H0000FFFF,OutlineColour=&H00000000,BackColour=&H80000000,BorderStyle=1,Outline=1.45,Shadow=0.85,Alignment=2,MarginV=52,MarginL=4,MarginR=4'" -c:v libx264 -crf 18 -pix_fmt yuv420p -c:a copy "$3"
echo "wrote $3"
