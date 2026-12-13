#!/usr/bin/env python3
"""Local AI story writer (Ollama) + Free 3D prop generator (Hunyuan3D-2 via gradio_client).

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


def generate_story_with_ollama(model: str = "qwen2.5:1.5b") -> Path:
    if not shutil.which("ollama"):
        raise RuntimeError("ollama binary not found in PATH.")

    existing = sorted(p.name for p in EPISODES_DIR.iterdir() if p.is_dir())
    user_prompt = (
        f"Avoid repeating these existing slugs: {', '.join(existing[-15:])}.\n"
        "Invent a brand new hilarious premise and return ONLY the JSON object."
    )
    full_prompt = f"{STORY_SYSTEM_PROMPT}\n\n{user_prompt}"

    res = subprocess.run(
        ["ollama", "run", model, full_prompt],
        capture_output=True,
        text=True,
        timeout=180,
        check=True,
    )
    raw = res.stdout.strip()
    match = re.search(r"\{.*\}", raw, flags=re.S)
    if not match:
        raise RuntimeError(f"Ollama did not return JSON: {raw[:300]}")
    data = json.loads(match.group(0))

    title = str(data.get("title", "AI Episode")).strip()
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d-%H%M")
    slug_base = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:32] or "ai-ep"
    slug = f"ai-{stamp}-{slug_base}"
    ep_dir = EPISODES_DIR / slug
    ep_dir.mkdir(parents=True, exist_ok=True)

    hook = data["clip1_lines"][0]["text"]
    punch = data["clip1_lines"][1]["text"]
    hashtags = ["#Shorts", "#PS2", "#AISitcom", "#Comedy", "#RetroGaming", "#LowPoly", "#3DAnimation"]
    meta = {
        "slug": slug,
        "title": title,
        "location": data.get("location", "small apartment living room at night"),
        "props": data.get("props", "an absurd purchase in the middle of the room"),
        "prop_prompt": data.get("prop_prompt", f"{title}, low poly 3D asset"),
        "caption": f"{hook} — would you forgive this?",
        "youtube_title": f'{title} — "{punch}" #Shorts'[:100],
        "youtube_description": f'{hook} Would you forgive this?\n\nEpisode: {title}\nCast: Dante ("Mm."), Rocco, Lucia\n\n' + " ".join(hashtags),
        "youtube_tags": [h.lstrip("#") for h in hashtags] + ["ps2 cutscene", "sitcom", "ai video"],
        "clip1_lines": data["clip1_lines"],
        "clip2_lines": data["clip2_lines"],
        "generated_by": f"ollama:{model}",
    }
    (ep_dir / "episode.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {ep_dir / 'episode.json'} via {model}")
    return ep_dir


def _make_gradio_client(space_id: str, hf_token: str | None):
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


def _extract_glb_path(result: object) -> Path | None:
    items = result if isinstance(result, (list, tuple)) else [result]
    for item in items:
        cand = item.get("value") if isinstance(item, dict) and "value" in item else item
        if isinstance(cand, str) and cand.lower().endswith(".glb"):
            p = Path(cand)
            if p.exists() and p.stat().st_size > 1000:
                return p
    first = items[0]
    cand = first.get("value") if isinstance(first, dict) and "value" in first else str(first)
    p = Path(cand)
    return p if p.exists() and p.stat().st_size > 1000 else None


def generate_prop_hunyuan3d(ep_dir: Path) -> Path | None:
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

    # 1. Primary AI 3D model: Tencent Hunyuan3D-2 (direct text -> .glb, infinite timeout)
    print(f"[hunyuan3d-2] Generating 3D prop.glb for '{caption}' (no timeout)...")
    try:
        client = _make_gradio_client("tencent/Hunyuan3D-2", hf_token)
        result = client.predict(
            caption=caption,
            steps=20,
            guidance_scale=5.0,
            octree_resolution=192,
            check_box_rembg=True,
            randomize_seed=True,
            api_name="/shape_generation",
        )
        src_path = _extract_glb_path(result)
        if src_path:
            shutil.copyfile(src_path, out_glb)
            print(f"[hunyuan3d-2] saved {out_glb} ({out_glb.stat().st_size} bytes)")
            return out_glb
    except Exception as exc:  # noqa: BLE001
        print(f"[warn] Hunyuan3D-2 failed ({exc}); trying Flux-TRELLIS fallback...")

    # 2. Fallback AI 3D model: gokaygokay/Flux-TRELLIS (Flux image -> TRELLIS .glb)
    try:
        from gradio_client import handle_file  # type: ignore

        client = _make_gradio_client("gokaygokay/Flux-TRELLIS", hf_token)
        client.predict(api_name="/start_session")
        img_res = client.predict(
            prompt=f"{caption}, isolated single object centered on plain white studio background",
            seed=0,
            randomize_seed=True,
            width=768,
            height=768,
            guidance_scale=3.5,
            api_name="/generate_flux_image",
        )
        img_path = img_res["value"] if isinstance(img_res, dict) and "value" in img_res else str(img_res)
        client.predict(
            image=handle_file(img_path),
            seed=0,
            ss_guidance_strength=7.5,
            ss_sampling_steps=12,
            slat_guidance_strength=3.0,
            slat_sampling_steps=12,
            api_name="/image_to_3d",
        )
        glb_res = client.predict(
            mesh_simplify=0.95,
            texture_size=1024,
            api_name="/extract_glb",
        )
        src_path = _extract_glb_path(glb_res)
        if src_path:
            shutil.copyfile(src_path, out_glb)
            print(f"[flux-trellis] saved {out_glb} ({out_glb.stat().st_size} bytes)")
            return out_glb
    except Exception as exc:  # noqa: BLE001
        print(f"[warn] Flux-TRELLIS failed ({exc}); using bundled CC0 prop fallback.")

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
