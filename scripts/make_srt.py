#!/usr/bin/env python3
"""Generate an .srt subtitle file for a PS2 sitcom episode.

Tries in order:
1. Local `faster_whisper` with word timestamps (if installed).
2. OpenAI Audio Transcriptions API (`OPENAI_API_KEY` env var, if set).
3. Deterministic fallback from `episode.json` timings scaled for the 1.5x speedup.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import urllib.request
from pathlib import Path


def fmt_ts(seconds: float) -> str:
    ms = max(0, int(round(seconds * 1000)))
    hrs, rem = divmod(ms, 3_600_000)
    mins, rem = divmod(rem, 60_000)
    secs, millis = divmod(rem, 1000)
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{millis:03d}"


def probe_duration(path: Path) -> float:
    res = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        capture_output=True,
        text=True,
        check=True,
    )
    return float(res.stdout.strip())


def parse_range(spec: str) -> tuple[float, float]:
    parts = spec.lower().rstrip("s").split("-")
    return float(parts[0]), float(parts[1])


def transcribe_faster_whisper(video: Path) -> list[tuple[float, float, str]] | None:
    try:
        from faster_whisper import WhisperModel  # type: ignore
    except ImportError:
        return None

    model = WhisperModel("base", device="cpu", compute_type="int8")
    segments, _ = model.transcribe(str(video), word_timestamps=True)
    out: list[tuple[float, float, str]] = []
    for seg in segments:
        text = seg.text.strip()
        if text:
            out.append((float(seg.start), float(seg.end), text))
    return out or None


def transcribe_openai(video: Path) -> list[tuple[float, float, str]] | None:
    api_key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not api_key:
        return None

    wav = video.with_suffix(".tmp.wav")
    subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-y", "-i", str(video), "-vn", "-ac", "1", "-ar", "16000", str(wav)],
        check=True,
    )
    try:
        boundary = "----AgyWhisperBoundary7d40c4"
        data = wav.read_bytes()
        body = (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="model"\r\n\r\nwhisper-1\r\n'
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="response_format"\r\n\r\nsrt\r\n'
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="file"; filename="{wav.name}"\r\n'
            f"Content-Type: audio/wav\r\n\r\n"
        ).encode("utf-8") + data + f"\r\n--{boundary}--\r\n".encode("utf-8")

        req = urllib.request.Request(
            "https://api.openai.com/v1/audio/transcriptions",
            data=body,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": f"multipart/form-data; boundary={boundary}",
            },
        )
        with urllib.request.urlopen(req, timeout=60) as resp:
            srt_text = resp.read().decode("utf-8")
        video.with_suffix(".openai.srt").write_text(srt_text, encoding="utf-8")
        # Return parsed blocks
        blocks = []
        for chunk in srt_text.strip().split("\n\n"):
            lines = chunk.splitlines()
            if len(lines) >= 3 and "-->" in lines[1]:
                a, b = [x.strip() for x in lines[1].split("-->")]
                blocks.append((_parse_srt_ts(a), _parse_srt_ts(b), " ".join(lines[2:])))
        return blocks or None
    finally:
        wav.unlink(missing_ok=True)


def _parse_srt_ts(ts: str) -> float:
    hms, ms = ts.replace(".", ",").split(",")
    h, m, s = [int(x) for x in hms.split(":")]
    return h * 3600 + m * 60 + s + int(ms) / 1000.0


def fallback_from_manifest(ep_dir: Path, speed: float = 1.5) -> list[tuple[float, float, str]]:
    manifest = ep_dir / "episode.json"
    if not manifest.exists():
        raise FileNotFoundError(
            f"Neither faster-whisper/OPENAI_API_KEY nor {manifest} is available to build subtitles."
        )
    data = json.loads(manifest.read_text(encoding="utf-8"))
    clip1 = ep_dir / "clip1.mp4"
    clip1_raw_dur = probe_duration(clip1) if clip1.exists() else 15.0
    # finish.sh trims trailing black frames; approximate ~0.5s trim if unknown
    clip1_offset = max(0.0, clip1_raw_dur - 0.5) / speed

    entries: list[tuple[float, float, str]] = []
    for item in data.get("clip1_lines", []):
        s, e = parse_range(item["time"])
        entries.append((s / speed, e / speed, item["text"]))
    for item in data.get("clip2_lines", []):
        s, e = parse_range(item["time"])
        entries.append((clip1_offset + s / speed, clip1_offset + e / speed, item["text"]))
    return entries


def write_srt(entries: list[tuple[float, float, str]], out_path: Path) -> None:
    blocks = []
    for idx, (start, end, text) in enumerate(entries, start=1):
        blocks.append(f"{idx}\n{fmt_ts(start)} --> {fmt_ts(end)}\n{text.strip()}")
    out_path.write_text("\n\n".join(blocks) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate ep.srt for a PS2 sitcom episode.")
    parser.add_argument("episode_dir", type=Path, help="Path to ./episodes/<slug>")
    parser.add_argument("--video", type=Path, help="Input ps2 video (defaults to <episode_dir>/ep-ps2.mp4)")
    parser.add_argument("--out", type=Path, help="Output .srt (defaults to <episode_dir>/ep.srt)")
    parser.add_argument("--force-manifest", action="store_true", help="Skip Whisper and build from episode.json")
    args = parser.parse_args()

    ep_dir = args.episode_dir.resolve()
    video = (args.video or (ep_dir / "ep-ps2.mp4")).resolve()
    out = (args.out or (ep_dir / "ep.srt")).resolve()

    entries = None
    mode = "manifest-fallback"
    if not args.force_manifest and video.exists():
        entries = transcribe_faster_whisper(video)
        if entries:
            mode = "faster-whisper"
        else:
            entries = transcribe_openai(video)
            if entries:
                mode = "openai-whisper"

    if not entries:
        entries = fallback_from_manifest(ep_dir)

    write_srt(entries, out)
    print(f"wrote {out} ({len(entries)} lines via {mode})")


if __name__ == "__main__":
    main()
