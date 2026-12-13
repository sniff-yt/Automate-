#!/usr/bin/env python3
"""Local AI story writer (Ollama) + Multi-model Free AI 3D prop builder (gradio_client).

Usage:
  python3 renderer/ai_builder.py --new-episode [--model qwen2.5:1.5b]
  python3 renderer/ai_builder.py --gen-prop episodes/03-arizona-boat
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import shutil
import subprocess
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EPISODES_DIR = ROOT / "episodes"

STORY_SYSTEM_PROMPT = """You write short 2-clip comedy scripts for a 2003 PS2-style 3D sitcom.
Cast (MUST use exact uppercase speaker names):
- LUCIA: logical, exasperated woman
- DANTE: deadpan man who ALWAYS starts every line with "Mm." and agrees calmly with absurd decisions
- ROCCO: loud hyped bro who loves Dante's terrible decisions

Rules:
- Output ONLY valid JSON, no markdown fences, no commentary.
- Clip 1 has 5 lines (alternating LUCIA, DANTE, LUCIA, DANTE, LUCIA).
- Clip 2 has 4 lines (ROCCO, DANTE, ROCCO, DANTE).
- Every line under 9 words. Every DANTE line starts with "Mm. ".
- Everyday relatable absurd purchase or decision.

JSON schema:
{
  "title": "Short Episode Title",
  "location": "short setting description (e.g. suburban driveway in Phoenix at noon)",
  "props": "main joke prop description",
  "prop_prompt": "3 to 7 words describing the single 3D hero object for a 3D model generator",
  "clip1_lines": [
    {"time": "0-3s", "speaker": "LUCIA", "text": "..."},
    {"time": "3-5s", "speaker": "DANTE", "text": "Mm. ..."},
    {"time": "5-9s", "speaker": "LUCIA", "text": "..."},
    {"time": "9-12s", "speaker": "DANTE", "text": "Mm. ..."},
    {"time": "12-15s", "speaker": "LUCIA", "text": "..."}
  ],
  "clip2_lines": [
    {"time": "0-3s", "speaker": "ROCCO", "text": "Bro. ..."},
    {"time": "3-6s", "speaker": "DANTE", "text": "Mm. ..."},
    {"time": "6-10s", "speaker": "ROCCO", "text": "..."},
    {"time": "10-15s", "speaker": "DANTE", "text": "Mm. ..."}
  ]
}"""


def infer_prop_prompt(ep: dict) -> str:
    slug = ep.get("slug", "")
    mapping = {
        "arizona-boat": "white fiberglass speedboat on trailer, low poly 3D asset",
        "gaming-chair": "black and orange ergonomic gaming chair, low poly 3D asset",
        "second-dog": "fluffy sheepdog sitting, low poly 3D asset",
        "day-trader": "computer desk with four monitors, low poly 3D asset",
        "sink-fountain": "kitchen sink cabinet with faucet, low poly 3D asset",
        "music-fridge": "modern double door refrigerator, low poly 3D asset",
        "vacation-mower": "red push lawn mower, low poly 3D asset",
        "rims-no-car": "stack of chrome car wheel rims, low poly 3D asset",
        "three-massage-chairs": "black leather robotic massage chair, low poly 3D asset",
        "bread-to-grill": "stainless steel barbecue grill, low poly 3D asset",
        "living-room-hoop": "orange basketball hoop on backboard, low poly 3D asset",
        "giant-chair-trip": "giant wooden rocking chair, low poly 3D asset",
        "school-horse": "standing brown horse with saddle, low poly 3D asset",
        "hottub-interview": "wooden round hot tub spa, low poly 3D asset",
    }
    for key, val in mapping.items():
        if key in slug:
            return val
    return f"{ep.get('props', 'modern living room TV')[:80]}, low poly 3D asset"


def _query_ollama_json(model: str, user_prompt: str) -> dict:
    """Query local Ollama /api/chat with strict JSON mode, falling back to CLI."""
    url = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/") + "/api/chat"
    payload = json.dumps({
        "model": model,
        "messages": [
            {"role": "system", "content": STORY_SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        "format": "json",
        "stream": False,
        "options": {"temperature": 0.8},
    }).encode("utf-8")

    for attempt in range(3):
        raw = ""
        try:
            req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=180) as resp:
                body = json.loads(resp.read().decode("utf-8"))
                raw = body.get("message", {}).get("content", "")
        except Exception:  # noqa: BLE001
            if shutil.which("ollama"):
                res = subprocess.run(
                    ["ollama", "run", model, f"{STORY_SYSTEM_PROMPT}\n\n{user_prompt}"],
                    capture_output=True,
                    text=True,
                    timeout=180,
                    check=True,
                )
                raw = res.stdout.strip()
        m = re.search(r"\{.*\}", raw, flags=re.S)
        if m:
            try:
                data = json.loads(m.group(0))
                if isinstance(data.get("clip1_lines"), list) and data["clip1_lines"] and isinstance(data.get("clip2_lines"), list) and data["clip2_lines"]:
                    return data
            except json.JSONDecodeError:
                pass
        print(f"[warn] Ollama attempt {attempt + 1} returned unusable JSON; retrying...")

    raise RuntimeError("Ollama failed to return valid episode JSON after 3 attempts.")


def _normalize_lines(lines: list, default_speakers: list[str]) -> list[dict]:
    normalized = []
    for idx, item in enumerate(lines[:5]):
        if not isinstance(item, dict):
            continue
        spk = str(item.get("speaker") or default_speakers[idx % len(default_speakers)]).strip().upper()
        if spk not in {"LUCIA", "DANTE", "ROCCO"}:
            spk = default_speakers[idx % len(default_speakers)]
        txt = str(item.get("text", "")).strip()
        if not txt:
            continue
        if spk == "DANTE" and not txt.lower().startswith("mm"):
            txt = f"Mm. {txt}"
        normalized.append({"time": str(item.get("time") or f"{idx * 3}-{(idx + 1) * 3}s"), "speaker": spk, "text": txt})
    return normalized


def generate_story_with_ollama(model: str = "qwen2.5:1.5b") -> Path:
    """Generate a validated new PS2 comedy episode.json via local Ollama."""
    existing = sorted(p.name for p in EPISODES_DIR.iterdir() if p.is_dir())
    user_prompt = (
        f"Avoid repeating these existing slugs: {', '.join(existing[-15:])}.\n"
        "Invent a brand new hilarious everyday absurd purchase or decision premise and return ONLY the JSON object."
    )
    data = _query_ollama_json(model, user_prompt)

    c1 = _normalize_lines(data["clip1_lines"], ["LUCIA", "DANTE", "LUCIA", "DANTE", "LUCIA"])
    c2 = _normalize_lines(data["clip2_lines"], ["ROCCO", "DANTE", "ROCCO", "DANTE"])
    if not c1 or not c2:
        raise RuntimeError(f"Ollama returned empty dialogue lines: {data}")

    title = str(data.get("title", "AI Episode")).strip() or "AI Episode"
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d-%H%M")
    slug_base = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:32] or "ai-ep"
    slug = f"ai-{stamp}-{slug_base}"
    ep_dir = EPISODES_DIR / slug
    ep_dir.mkdir(parents=True, exist_ok=True)

    hook = c1[0]["text"]
    punch = c1[1]["text"] if len(c1) > 1 else c2[-1]["text"]
    prop_desc = str(data.get("props", "an absurd purchase in the middle of the room")).strip()
    raw_prop_prompt = str(data.get("prop_prompt") or prop_desc).strip()
    prop_prompt = raw_prop_prompt if "3d" in raw_prop_prompt.lower() else f"{raw_prop_prompt}, low poly 3D asset"

    hashtags = ["#Shorts", "#PS2", "#AISitcom", "#Comedy", "#RetroGaming", "#LowPoly", "#3DAnimation"]
    meta = {
        "slug": slug,
        "title": title,
        "location": str(data.get("location", "small apartment living room at night")).strip(),
        "props": prop_desc,
        "prop_prompt": prop_prompt,
        "caption": f"{hook} — would you forgive this?",
        "youtube_title": f'{title} — "{punch}" #Shorts'[:100],
        "youtube_description": f'{hook} Would you forgive this?\n\nEpisode: {title}\nCast: Dante ("Mm."), Rocco, Lucia\n\n' + " ".join(hashtags),
        "youtube_tags": [h.lstrip("#") for h in hashtags] + ["ps2 cutscene", "sitcom", "ai video"],
        "clip1_lines": c1,
        "clip2_lines": c2,
        "generated_by": f"ollama:{model}",
    }
    (ep_dir / "episode.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {ep_dir / 'episode.json'} via {model}")
    return ep_dir


def _make_gradio_client(space_id: str, hf_token: str | None):
    """Create a Gradio Client with infinite read timeout and version-safe token arg."""
    import inspect
    from gradio_client import Client  # type: ignore

    params = inspect.signature(Client.__init__).parameters
    kwargs: dict = {}
    if "httpx_kwargs" in params:
        kwargs["httpx_kwargs"] = {"timeout": None}
    if hf_token:
        if "token" in params:
            kwargs["token"] = hf_token
        elif "hf_token" in params:
            kwargs["hf_token"] = hf_token
    return Client(space_id, **kwargs)


def _extract_file_path(result: object, scratch: Path, suffixes: tuple[str, ...]) -> Path | None:
    """Resolve a local path or URL from arbitrary Gradio outputs matching suffix."""
    items = list(result) if isinstance(result, (list, tuple)) else [result]
    candidates: list[str] = []
    for item in items:
        if isinstance(item, dict):
            val = item.get("value") if "value" in item else item
            if isinstance(val, dict):
                for key in ("path", "url"):
                    if isinstance(val.get(key), str):
                        candidates.append(val[key])
            elif isinstance(val, str):
                candidates.append(val)
        elif isinstance(item, str):
            candidates.append(item)

    for ext_pass in (True, False):
        for cand in candidates:
            low = cand.lower()
            if ext_pass and not any(low.endswith(s) for s in suffixes):
                continue
            if cand.startswith(("http://", "https://")):
                dst = scratch / ("dl_" + Path(cand.split("?")[0]).name)
                try:
                    urllib.request.urlretrieve(cand, dst)
                    if dst.exists() and dst.stat().st_size > 1000:
                        return dst
                except Exception:  # noqa: BLE001
                    continue
            p = Path(cand)
            if p.exists() and p.is_file() and p.stat().st_size > 1000:
                return p
    return None


def _generate_prop_image(caption: str, hf_token: str | None, scratch: Path) -> Path | None:
    """Generate a clean centered prop image for Image-to-3D models via FLUX.1-schnell."""
    print(f"[flux] Generating reference image for '{caption}'...")
    try:
        client = _make_gradio_client("black-forest-labs/FLUX.1-schnell", hf_token)
        res = client.predict(
            prompt=f"{caption}, isolated single 3D object centered on plain solid white studio background, full object visible",
            seed=0,
            randomize_seed=True,
            width=768,
            height=768,
            num_inference_steps=4,
            api_name="/infer",
        )
        img = _extract_file_path(res, scratch, (".webp", ".png", ".jpg", ".jpeg"))
        if img:
            print(f"[flux] saved reference image ({img.stat().st_size} bytes)")
            return img
    except Exception as exc:  # noqa: BLE001
        print(f"[warn] FLUX.1-schnell image step failed ({exc})")
    return None


def _build_ai_backends(caption: str, prop_img: Path | None, hf_token: str | None, scratch: Path):
    """Build ordered (name, callable) list of free ZeroGPU 3D generators."""
    from gradio_client import handle_file  # type: ignore

    backends = []

    if prop_img is not None:
        img_file = handle_file(str(prop_img))

        def run_hunyuan2(api_name: str, extra: dict) -> object:
            c = _make_gradio_client("tencent/Hunyuan3D-2", hf_token)
            return c.predict(
                caption=None,
                image=img_file,
                steps=20,
                guidance_scale=5.0,
                octree_resolution=192,
                check_box_rembg=True,
                randomize_seed=True,
                api_name=api_name,
                **extra,
            )

        def run_trellis() -> object:
            c = _make_gradio_client("trellis-community/TRELLIS", hf_token)
            c.predict(api_name="/start_session")
            pre = c.predict(image=img_file, api_name="/preprocess_image")
            pre_path = _extract_file_path(pre, scratch, (".png", ".webp", ".jpg"))
            return c.predict(
                image=handle_file(str(pre_path or prop_img)),
                ss_guidance_strength=7.5,
                ss_sampling_steps=12,
                slat_guidance_strength=3.0,
                slat_sampling_steps=12,
                mesh_simplify=0.95,
                texture_size=1024,
                api_name="/generate_and_extract_glb",
            )

        def run_trellis2() -> object:
            c = _make_gradio_client("microsoft/TRELLIS.2", hf_token)
            c.predict(api_name="/start_session")
            pre = c.predict(input=img_file, api_name="/preprocess_image")
            pre_path = _extract_file_path(pre, scratch, (".png", ".webp", ".jpg"))
            return c.predict(
                image=handle_file(str(pre_path or prop_img)),
                resolution="512",
                decimation_target=100000,
                texture_size=1024,
                api_name="/generate_glb",
            )

        def run_hunyuan21() -> object:
            c = _make_gradio_client("tencent/Hunyuan3D-2.1", hf_token)
            return c.predict(
                image=img_file,
                steps=20,
                guidance_scale=5.0,
                octree_resolution=192,
                check_box_rembg=True,
                randomize_seed=True,
                api_name="/shape_generation",
            )

        def run_hunyuan2mv() -> object:
            c = _make_gradio_client("tencent/Hunyuan3D-2mv", hf_token)
            return c.predict(
                caption=None,
                image=img_file,
                steps=10,
                guidance_scale=5.0,
                octree_resolution=192,
                check_box_rembg=True,
                randomize_seed=True,
                api_name="/shape_generation",
            )

        def run_flux_trellis() -> object:
            c = _make_gradio_client("gokaygokay/Flux-TRELLIS", hf_token)
            c.predict(api_name="/start_session")
            c.predict(
                image=img_file,
                ss_guidance_strength=7.5,
                ss_sampling_steps=12,
                slat_guidance_strength=3.0,
                slat_sampling_steps=12,
                api_name="/image_to_3d",
            )
            return c.predict(mesh_simplify=0.95, texture_size=1024, api_name="/extract_glb")

        backends.extend([
            ("tencent/Hunyuan3D-2 (textured)", lambda: run_hunyuan2("/generation_all", {})),
            ("trellis-community/TRELLIS", run_trellis),
            ("microsoft/TRELLIS.2", run_trellis2),
            ("tencent/Hunyuan3D-2 (shape)", lambda: run_hunyuan2("/shape_generation", {})),
            ("tencent/Hunyuan3D-2.1", run_hunyuan21),
            ("tencent/Hunyuan3D-2mv", run_hunyuan2mv),
            ("gokaygokay/Flux-TRELLIS", run_flux_trellis),
        ])

    def run_shape_e() -> object:
        c = _make_gradio_client("hysts/Shap-E", hf_token)
        return c.predict(
            prompt=caption,
            seed=0,
            guidance_scale=15.0,
            num_inference_steps=32,
            api_name="/text-to-3d",
        )

    backends.append(("hysts/Shap-E (text-to-3d)", run_shape_e))
    return backends


def generate_prop_hunyuan3d(ep_dir: Path) -> Path | None:
    """Generate episode hero prop.glb via HF AI 3D models with infinite timeout & fallbacks."""
    out_glb = ep_dir / "prop.glb"
    if out_glb.exists():
        return out_glb

    manifest = json.loads((ep_dir / "episode.json").read_text(encoding="utf-8"))
    caption = manifest.get("prop_prompt") or infer_prop_prompt(manifest)

    try:
        import gradio_client  # type: ignore  # noqa: F401
    except ImportError:
        print("[warn] gradio_client not installed; using bundled CC0 prop fallback.")
        return None

    hf_token = os.environ.get("HF_TOKEN", "").strip() or None
    print(f"[ai-3d] Generating 3D prop.glb for '{caption}' (infinite timeout)...")

    with tempfile.TemporaryDirectory() as tmp:
        scratch = Path(tmp)
        prop_img = _generate_prop_image(caption, hf_token, scratch)
        for name, runner in _build_ai_backends(caption, prop_img, hf_token, scratch):
            try:
                print(f"[ai-3d] Trying {name}...")
                res = runner()
                src_path = _extract_file_path(res, scratch, (".glb", ".gltf"))
                if src_path:
                    shutil.copyfile(src_path, out_glb)
                    print(f"[ai-3d] {name} saved {out_glb} ({out_glb.stat().st_size} bytes)")
                    return out_glb
                print(f"[warn] {name} returned no usable .glb; falling back to next model...")
            except Exception as exc:  # noqa: BLE001
                print(f"[warn] {name} failed ({exc}); falling back to next model...")

    print("[warn] All AI 3D models unavailable; using bundled CC0 prop fallback.")
    return None


def main() -> None:
    parser = argparse.ArgumentParser(description="Local AI story writer & Hunyuan3D-2 prop builder.")
    parser.add_argument("--new-episode", action="store_true", help="Generate a new episode.json via Ollama.")
    parser.add_argument("--model", default=os.environ.get("OLLAMA_MODEL", "qwen2.5:1.5b"), help="Ollama model name.")
    parser.add_argument("--gen-prop", type=Path, help="Generate prop.glb for an episode dir via Hunyuan3D-2.")
    args = parser.parse_args()

    if args.new_episode:
        ep_dir = generate_story_with_ollama(model=args.model)
        generate_prop_hunyuan3d(ep_dir)
        return

    if args.gen_prop:
        generate_prop_hunyuan3d(args.gen_prop.resolve())
        return

    parser.print_help()


if __name__ == "__main__":
    main()
