#!/usr/bin/env python3
"""Synthesize character-voiced dialogue audio for an episode using free edge-tts.

Produces clip1_audio.wav, clip2_audio.wav, and timeline.json inside the episode directory.
Falls back to espeak-ng if edge-tts is unavailable or fails offline.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import shutil
import subprocess
from pathlib import Path

VOICES = {
    "DANTE": {"voice": "en-US-ChristopherNeural", "rate": "-18%", "pitch": "-8Hz"},
    "ROCCO": {"voice": "en-US-GuyNeural", "rate": "+8%", "pitch": "+3Hz"},
    "LUCIA": {"voice": "en-US-JennyNeural", "rate": "+10%", "pitch": "+2Hz"},
}

ESPEAK_VOICES = {
    "DANTE": ("en-us+m3", "130", "25"),
    "ROCCO": ("en-us+m1", "165", "55"),
    "LUCIA": ("en-us+f3", "170", "65"),
}


def probe_duration(path: Path) -> float:
    res = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        capture_output=True,
        text=True,
        check=True,
    )
    return float(res.stdout.strip())


async def _synth_edge_tts(text: str, speaker: str, out_mp3: Path) -> bool:
    try:
        import edge_tts  # type: ignore
    except ImportError:
        return False

    cfg = VOICES.get(speaker.upper(), VOICES["DANTE"])
    try:
        comm = edge_tts.Communicate(text, voice=cfg["voice"], rate=cfg["rate"], pitch=cfg["pitch"])
        await comm.save(str(out_mp3))
        return out_mp3.exists() and out_mp3.stat().st_size > 0
    except Exception as exc:  # noqa: BLE001
        print(f"[warn] edge-tts failed for {speaker}: {exc}")
        return False


def _synth_espeak(text: str, speaker: str, out_wav: Path) -> None:
    if not shutil.which("espeak-ng") and not shutil.which("espeak"):
        # Ultimate silent tone fallback so ffmpeg never fails in restricted environments
        subprocess.run(
            ["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", "1.8", str(out_wav)],
            check=True,
        )
        return
    exe = "espeak-ng" if shutil.which("espeak-ng") else "espeak"
    voice, speed, pitch = ESPEAK_VOICES.get(speaker.upper(), ESPEAK_VOICES["DANTE"])
    subprocess.run([exe, "-v", voice, "-s", speed, "-p", pitch, "-w", str(out_wav), text], check=True)


def synth_line(text: str, speaker: str, out_wav: Path) -> float:
    tmp_mp3 = out_wav.with_suffix(".mp3")
    ok = asyncio.run(_synth_edge_tts(text, speaker, tmp_mp3))
    if ok:
        subprocess.run(
            ["ffmpeg", "-loglevel", "error", "-y", "-i", str(tmp_mp3), "-ar", "48000", "-ac", "2", str(out_wav)],
            check=True,
        )
        tmp_mp3.unlink(missing_ok=True)
    else:
        raw_wav = out_wav.with_suffix(".espeak.wav")
        _synth_espeak(text, speaker, raw_wav)
        subprocess.run(
            ["ffmpeg", "-loglevel", "error", "-y", "-i", str(raw_wav), "-ar", "48000", "-ac", "2", str(out_wav)],
            check=True,
        )
        raw_wav.unlink(missing_ok=True)
    return probe_duration(out_wav)


def build_clip_audio(lines: list[dict], work_dir: Path, clip_name: str, default_framing_seq: list[str]) -> dict:
    part_wavs: list[Path] = []
    shots: list[dict] = []
    cursor = 0.20  # brief beat before first word

    # Initial silence
    lead_wav = work_dir / f"{clip_name}_lead.wav"
    subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", f"{cursor:.3f}", str(lead_wav)],
        check=True,
    )
    part_wavs.append(lead_wav)

    for idx, item in enumerate(lines):
        speaker = item["speaker"].upper()
        text = item["text"]
        line_wav = work_dir / f"{clip_name}_line_{idx}.wav"
        dur = synth_line(text, speaker, line_wav)

        gap = 0.85 if idx == len(lines) - 1 else 0.30
        gap_wav = work_dir / f"{clip_name}_gap_{idx}.wav"
        subprocess.run(
            ["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", f"{gap:.3f}", str(gap_wav)],
            check=True,
        )

        framing = default_framing_seq[min(idx, len(default_framing_seq) - 1)]
        if idx == len(lines) - 1:
            framing = "wide"

        shots.append(
            {
                "index": idx,
                "speaker": speaker,
                "text": text,
                "speak_start": round(cursor, 3),
                "speak_end": round(cursor + dur, 3),
                "shot_start": round(0.0 if idx == 0 else cursor - 0.10, 3),
                "shot_end": round(cursor + dur + gap, 3),
                "framing": framing,
                "is_final": idx == len(lines) - 1,
            }
        )
        part_wavs.extend([line_wav, gap_wav])
        cursor += dur + gap

    # Concatenate dialogue + subtle ambient room hum
    concat_txt = work_dir / f"{clip_name}_parts.txt"
    concat_txt.write_text("\n".join(f"file '{p.as_posix()}'" for p in part_wavs) + "\n", encoding="utf-8")
    voice_wav = work_dir / f"{clip_name}_voice.wav"
    subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_txt), "-c:a", "pcm_s16le", str(voice_wav)],
        check=True,
    )

    total_dur = probe_duration(voice_wav)
    final_wav = work_dir.parent / f"{clip_name}_audio.wav"
    # Mix gentle low-level pink-noise room tone under dialogue
    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(voice_wav),
            "-f",
            "lavfi",
            "-i",
            f"anoisesrc=color=pink:amplitude=0.008:duration={total_dur:.3f}",
            "-filter_complex",
            "[0:a][1:a]amix=inputs=2:duration=first:normalize=0[a]",
            "-map",
            "[a]",
            "-ar",
            "48000",
            "-ac",
            "2",
            str(final_wav),
        ],
        check=True,
    )

    return {
        "audio": final_wav.name,
        "duration": round(total_dur, 3),
        "shots": shots,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Build TTS dialogue audio and shot timeline for an episode.")
    parser.add_argument("episode_dir", type=Path, help="Path to episodes/<slug>")
    args = parser.parse_args()

    ep_dir = args.episode_dir.resolve()
    manifest = json.loads((ep_dir / "episode.json").read_text(encoding="utf-8"))

    work_dir = ep_dir / ".tts_tmp"
    work_dir.mkdir(parents=True, exist_ok=True)
    try:
        c1 = build_clip_audio(
            manifest["clip1_lines"],
            work_dir,
            "clip1",
            ["closeup", "closeup", "twoshot", "closeup", "wide"],
        )
        c2 = build_clip_audio(
            manifest["clip2_lines"],
            work_dir,
            "clip2",
            ["medium", "closeup", "twoshot", "wide"],
        )
        timeline = {
            "slug": manifest["slug"],
            "title": manifest["title"],
            "location": manifest.get("location", ""),
            "props": manifest.get("props", ""),
            "clip1": c1,
            "clip2": c2,
        }
        (ep_dir / "timeline.json").write_text(json.dumps(timeline, indent=2) + "\n", encoding="utf-8")
        print(
            f"wrote {ep_dir / 'timeline.json'} (clip1={c1['duration']}s, clip2={c2['duration']}s)"
        )
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)


if __name__ == "__main__":
    main()
