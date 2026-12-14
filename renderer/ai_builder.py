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
import mimetypes
import os
import re
import shutil
import subprocess
import tempfile
import time
import urllib.parse
import urllib.request
import uuid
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
- Clip 1 has 5 lines (LUCIA, DANTE, LUCIA, DANTE, LUCIA).
- Clip 2 has 4 lines (ROCCO, DANTE, ROCCO, DANTE).
- Every line MUST be complete funny English dialogue (3 to 8 real words).
- NEVER output "..." or placeholder text! Write actual dialogue for every line.
- Every DANTE line starts with "Mm. " followed by 2 to 6 calm deadpan words.

JSON schema:
{
  "title": "Short Episode Title",
  "location": "short setting description (e.g. suburban living room at night)",
  "props": "main joke prop description",
  "prop_prompt": "3 to 7 words describing the single 3D hero object",
  "clip1_lines": [
    {"time": "0-3s", "speaker": "LUCIA", "text": "<4-8 word shocked reaction>"},
    {"time": "3-5s", "speaker": "DANTE", "text": "<Mm. + 2-5 word calm reply>"},
    {"time": "5-9s", "speaker": "LUCIA", "text": "<4-8 word follow-up question>"},
    {"time": "9-12s", "speaker": "DANTE", "text": "<Mm. + 2-5 word calm reply>"},
    {"time": "12-15s", "speaker": "LUCIA", "text": "<4-8 word exasperated closer>"}
  ],
  "clip2_lines": [
    {"time": "0-3s", "speaker": "ROCCO", "text": "<Bro. + 3-6 word hyped reaction>"},
    {"time": "3-6s", "speaker": "DANTE", "text": "<Mm. + 2-5 word calm reply>"},
    {"time": "6-10s", "speaker": "ROCCO", "text": "<4-7 word hyped idea>"},
    {"time": "10-15s", "speaker": "DANTE", "text": "<Mm. + 2-5 word final punchline>"}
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


def _lines_valid(lines: object) -> bool:
    if not isinstance(lines, list) or len(lines) < 2:
        return False
    for item in lines:
        if not isinstance(item, dict):
            return False
        txt = str(item.get("text", "")).strip()
        if "..." in txt or txt.startswith("<"):
            return False
        words = re.findall(r"[A-Za-z]{2,}", re.sub(r"^(?:Mm|Bro)\.?\s*", "", txt, flags=re.I))
        if len(words) < 2:
            return False
    return True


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
        "options": {"temperature": 0.85},
    }).encode("utf-8")

    for attempt in range(4):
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
                if _lines_valid(data.get("clip1_lines")) and _lines_valid(data.get("clip2_lines")):
                    return data
            except json.JSONDecodeError:
                pass
        print(f"[warn] Ollama attempt {attempt + 1} returned unusable/placeholder JSON; retrying...")

    raise RuntimeError("Ollama failed to return valid episode JSON after 4 attempts.")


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


def _download_to(url: str, dst: Path, min_bytes: int = 1000) -> Path | None:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = resp.read()
        if len(data) > min_bytes:
            dst.write_bytes(data)
            return dst
    except Exception:  # noqa: BLE001
        pass
    return None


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
                dl = _download_to(cand, dst)
                if dl:
                    return dl
            p = Path(cand)
            if p.exists() and p.is_file() and p.stat().st_size > 1000:
                return p
    return None


def _generate_prop_image(caption: str, hf_token: str | None, scratch: Path) -> Path | None:
    """Generate a clean centered prop image via HF image Spaces or Pollinations fallback."""
    prompt = f"{caption}, isolated single 3D object centered on plain solid white studio background, full object visible"
    print(f"[img] Generating reference image for '{caption}'...")

    image_spaces = [
        (
            "black-forest-labs/FLUX.1-schnell",
            lambda c: c.predict(
                prompt=prompt,
                seed=0,
                randomize_seed=True,
                width=768,
                height=768,
                num_inference_steps=4,
                api_name="/infer",
            ),
        ),
        (
            "mrfakename/Z-Image-Turbo",
            lambda c: c.predict(
                prompt=prompt,
                height=768,
                width=768,
                num_inference_steps=6,
                seed=42,
                randomize_seed=True,
                api_name="/generate_image",
            ),
        ),
        (
            "Tongyi-MAI/Z-Image-Turbo",
            lambda c: c.predict(
                prompt=prompt,
                resolution="1024x1024 ( 1:1 )",
                seed=42,
                steps=6,
                shift=3.0,
                random_seed=True,
                gallery_images=[],
                api_name="/generate",
            ),
        ),
    ]

    for space_id, runner in image_spaces:
        try:
            client = _make_gradio_client(space_id, hf_token)
            res = runner(client)
            img = _extract_file_path(res, scratch, (".webp", ".png", ".jpg", ".jpeg"))
            if img:
                print(f"[img] {space_id} saved reference image ({img.stat().st_size} bytes)")
                return img
        except Exception as exc:  # noqa: BLE001
            print(f"[warn] {space_id} image step failed ({exc})")

    # Quota-free HTTP fallback: Pollinations.ai
    pol_url = f"https://image.pollinations.ai/prompt/{urllib.parse.quote(prompt)}?width=768&height=768&nologo=true"
    pol_img = _download_to(pol_url, scratch / "pollinations_ref.jpg", min_bytes=4000)
    if pol_img:
        print(f"[img] Pollinations.ai saved reference image ({pol_img.stat().st_size} bytes)")
        return pol_img
    print("[warn] Pollinations.ai image fallback failed")
    return None


def _build_ai_backends(caption: str, prop_img: Path | None, hf_token: str | None, scratch: Path):
    """Build ordered (name, callable) list of free AI 3D generators (infinite timeout)."""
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

        def run_hi3dgen() -> object:
            c = _make_gradio_client("Stable-X/Hi3DGen", hf_token)
            pre = c.predict(image=img_file, api_name="/preprocess_image")
            pre_path = _extract_file_path(pre, scratch, (".png", ".webp", ".jpg"))
            return c.predict(
                image=handle_file(str(pre_path or prop_img)),
                seed=0,
                ss_guidance_strength=3.0,
                ss_sampling_steps=25,
                slat_guidance_strength=3.0,
                slat_sampling_steps=6,
                api_name="/generate_3d",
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

        def run_triposg() -> object:
            c = _make_gradio_client("VAST-AI/TripoSG", hf_token)
            c.predict(api_name="/start_session")
            return c.predict(
                image=img_file,
                seed=0,
                num_inference_steps=30,
                guidance_scale=7.0,
                simplify=True,
                target_face_num=50000,
                api_name="/image_to_3d",
            )

        def run_instantmesh() -> object:
            c = _make_gradio_client("TencentARC/InstantMesh", hf_token)
            pre = c.predict(input_image=img_file, do_remove_background=True, api_name="/preprocess")
            pre_path = _extract_file_path(pre, scratch, (".png", ".webp", ".jpg"))
            mvs = c.predict(
                input_image=handle_file(str(pre_path or prop_img)),
                sample_steps=50,
                sample_seed=42,
                api_name="/generate_mvs",
            )
            return c.predict(api_name="/make3d") if mvs is not None else None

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
            ("Stable-X/Hi3DGen", run_hi3dgen),
            ("tencent/Hunyuan3D-2 (shape)", lambda: run_hunyuan2("/shape_generation", {})),
            ("tencent/Hunyuan3D-2.1", run_hunyuan21),
            ("tencent/Hunyuan3D-2mv", run_hunyuan2mv),
            ("VAST-AI/TripoSG", run_triposg),
            ("TencentARC/InstantMesh", run_instantmesh),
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


_STOP_WORDS = {
    "a", "an", "the", "and", "or", "in", "on", "of", "to", "for", "with", "low", "poly",
    "3d", "asset", "model", "prop", "object", "single", "giant", "big", "small", "new",
    "modern", "old", "white", "black", "red", "blue", "room", "living", "middle", "full",
}


def _post_multipart(url: str, fields: dict[str, str], files: dict[str, tuple[str, bytes, str]], timeout: int = 60) -> dict:
    """POST multipart/form-data and parse JSON response."""
    boundary = f"----AgyBoundary{uuid.uuid4().hex}"
    chunks: list[bytes] = []
    for key, val in fields.items():
        if val == "":
            continue
        chunks.append(
            (
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="{key}"\r\n\r\n'
                f"{val}\r\n"
            ).encode("utf-8")
        )
    for key, (filename, raw, ctype) in files.items():
        chunks.append(
            (
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="{key}"; filename="{filename}"\r\n'
                f"Content-Type: {ctype}\r\n\r\n"
            ).encode("utf-8")
        )
        chunks.append(raw)
        chunks.append(b"\r\n")
    chunks.append(f"--{boundary}--\r\n".encode("utf-8"))
    body = b"".join(chunks)

    req = urllib.request.Request(
        url,
        data=body,
        headers={
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "User-Agent": "PS2SitcomBot/1.0",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _generate_prop_modly(prop_img: Path, scratch: Path, out_glb: Path) -> Path | None:
    """Call local/tunnel Modly server (POST /generate/from-image) with unlimited wait."""
    modly_url = os.environ.get("MODLY_URL", "").strip().rstrip("/")
    if not modly_url:
        return None
    print(f"[modly] Submitting reference image to {modly_url}...")
    raw = prop_img.read_bytes()
    ctype = mimetypes.guess_type(prop_img.name)[0] or "image/png"
    fields = {"enable_texture": "true", "remesh": "triangle"}
    model_id = os.environ.get("MODLY_MODEL_ID", "").strip()
    if model_id:
        fields["model_id"] = model_id
    resp = _post_multipart(f"{modly_url}/generate/from-image", fields, {"image": (prop_img.name, raw, ctype)})
    job_id = resp.get("job_id")
    if not job_id:
        raise RuntimeError(f"Modly did not return job_id: {resp}")

    failures = 0
    while True:
        time.sleep(2.5)
        try:
            req = urllib.request.Request(f"{modly_url}/generate/status/{job_id}", headers={"User-Agent": "PS2SitcomBot/1.0"})
            with urllib.request.urlopen(req, timeout=30) as r:
                st = json.loads(r.read().decode("utf-8"))
            failures = 0
        except Exception:  # noqa: BLE001
            failures += 1
            if failures > 6:
                raise
            continue
        state = str(st.get("status", "")).lower()
        if state == "done":
            output_url = st.get("output_url") or ""
            full_url = urllib.parse.urljoin(modly_url + "/", output_url)
            dl = _download_to(full_url, scratch / "modly_prop.glb", min_bytes=5000)
            if dl and dl.read_bytes()[:4] == b"glTF":
                shutil.copyfile(dl, out_glb)
                print(f"[modly] Saved {out_glb} ({out_glb.stat().st_size} bytes)")
                return out_glb
            raise RuntimeError(f"Modly output invalid or empty: {output_url}")
        if state in ("error", "cancelled", "failed"):
            raise RuntimeError(st.get("error") or f"Modly job {state}")


def _generate_prop_comfyui(caption: str, prop_img: Path, scratch: Path, out_glb: Path) -> Path | None:
    """Call local/Colab/Kaggle ComfyUI API (POST /upload/image + POST /prompt) with unlimited wait."""
    comfy_url = os.environ.get("COMFYUI_URL", "").strip().rstrip("/")
    if not comfy_url:
        return None
    print(f"[comfyui] Uploading reference image to {comfy_url}...")
    raw = prop_img.read_bytes()
    ctype = mimetypes.guess_type(prop_img.name)[0] or "image/png"
    up = _post_multipart(f"{comfy_url}/upload/image", {"overwrite": "true"}, {"image": (prop_img.name, raw, ctype)})
    img_name = up.get("name") or prop_img.name

    wf_spec = os.environ.get("COMFYUI_WORKFLOW_JSON", "").strip()
    if wf_spec:
        wf_text = Path(wf_spec).read_text(encoding="utf-8") if Path(wf_spec).is_file() else wf_spec
        wf_text = wf_text.replace("__IMAGE__", img_name).replace("__PROMPT__", caption.replace('"', '\\"'))
        workflow = json.loads(wf_text)
    else:
        req_info = urllib.request.Request(f"{comfy_url}/object_info", headers={"User-Agent": "PS2SitcomBot/1.0"})
        with urllib.request.urlopen(req_info, timeout=20) as r:
            obj_info = json.loads(r.read().decode("utf-8"))
        if "Hy3DGenerateMesh" in obj_info and "Hy3DExportMesh" in obj_info:
            workflow = {
                "1": {"class_type": "LoadImage", "inputs": {"image": img_name}},
                "2": {"class_type": "DownloadAndLoadHy3DModel", "inputs": {"model": "hunyuan3d-dit-v2-0-fp16.safetensors"}},
                "3": {"class_type": "Hy3DGenerateMesh", "inputs": {"pipeline": ["2", 0], "image": ["1", 0], "steps": 25, "guidance_scale": 5.5, "seed": 42}},
                "4": {"class_type": "Hy3DVAEDecode", "inputs": {"vae": ["2", 1], "latents": ["3", 0]}},
                "5": {"class_type": "Hy3DExportMesh", "inputs": {"trimesh": ["4", 0], "filename_prefix": "ps2_prop", "file_format": "glb"}},
            }
        else:
            raise RuntimeError("Set COMFYUI_WORKFLOW_JSON with a 3D API workflow containing __IMAGE__ placeholder")

    payload = json.dumps({"prompt": workflow, "client_id": uuid.uuid4().hex}).encode("utf-8")
    req_p = urllib.request.Request(
        f"{comfy_url}/prompt",
        data=payload,
        headers={"Content-Type": "application/json", "User-Agent": "PS2SitcomBot/1.0"},
        method="POST",
    )
    with urllib.request.urlopen(req_p, timeout=30) as r:
        prompt_id = json.loads(r.read().decode("utf-8")).get("prompt_id")
    if not prompt_id:
        raise RuntimeError("ComfyUI did not return prompt_id")

    while True:
        time.sleep(2.5)
        req_h = urllib.request.Request(f"{comfy_url}/history/{prompt_id}", headers={"User-Agent": "PS2SitcomBot/1.0"})
        with urllib.request.urlopen(req_h, timeout=30) as r:
            hist = json.loads(r.read().decode("utf-8"))
        entry = hist.get(prompt_id)
        if not entry:
            continue
        status_info = entry.get("status") or {}
        if status_info.get("status_str") == "error":
            raise RuntimeError(f"ComfyUI execution error: {status_info}")
        outputs = entry.get("outputs") or {}
        for node_out in outputs.values():
            for items in node_out.values():
                if not isinstance(items, list):
                    continue
                for f in items:
                    if not isinstance(f, dict):
                        continue
                    fname = str(f.get("filename", ""))
                    if fname.lower().endswith((".glb", ".gltf")):
                        q = urllib.parse.urlencode(
                            {"filename": fname, "subfolder": f.get("subfolder", ""), "type": f.get("type", "output")}
                        )
                        dl = _download_to(f"{comfy_url}/view?{q}", scratch / "comfy_prop.glb", min_bytes=5000)
                        if dl and dl.read_bytes()[:4] == b"glTF":
                            shutil.copyfile(dl, out_glb)
                            print(f"[comfyui] Saved {out_glb} ({out_glb.stat().st_size} bytes)")
                            return out_glb
        raise RuntimeError("ComfyUI finished without producing a valid .glb output")


def _search_mintgg_cc0(manifest: dict, caption: str, scratch: Path, out_glb: Path) -> Path | None:
    """Fallback to 8,500+ CC0 GLB catalog (preferring realistic textured models) when AI 3D endpoints are busy."""
    cache = Path(tempfile.gettempdir()) / "mintgg_cc0_catalog.json"
    if not cache.exists():
        dl = _download_to(
            "https://raw.githubusercontent.com/mintdotgg/free-3d-models/main/catalog.json",
            cache,
            min_bytes=10000,
        )
        if not dl:
            return None

    try:
        items = json.loads(cache.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return None

    query_text = " ".join([caption, str(manifest.get("props", "")), str(manifest.get("title", ""))]).lower()
    tokens = {w for w in re.findall(r"[a-z]{3,}", query_text) if w not in _STOP_WORDS}
    if not tokens:
        return None

    best_score = 0
    best_item = None
    for it in items:
        cat = str(it.get("category", "")).lower()
        name = str(it.get("name", "")).lower()
        slug = str(it.get("slug", "")).lower()
        style = str(it.get("style", "")).lower()
        if "sci-fi" in cat and "alien" not in tokens and "space" not in tokens:
            continue
        hay_words = set(re.findall(r"[a-z]{3,}", f"{name} {slug} {cat}"))
        overlap = len(tokens & hay_words)
        if overlap == 0:
            continue
        score = overlap * 10
        if style == "realistic":
            score += 5
        if "cartoon" in name or "toy" in name:
            score -= 3
        if cat == "characters" and not (tokens & {"person", "man", "woman", "player"}):
            score -= 6
        if score > best_score:
            best_score = score
            best_item = it

    if not best_item or best_score < 10:
        return None

    url = best_item.get("glbUrl")
    if not url:
        return None
    dl = _download_to(url, scratch / "mintgg_prop.glb", min_bytes=5000)
    if dl and dl.read_bytes()[:4] == b"glTF":
        shutil.copyfile(dl, out_glb)
        print(f"[cc0-catalog] Matched '{best_item.get('name')}' -> {out_glb} ({out_glb.stat().st_size} bytes)")
        return out_glb
    return None


def generate_prop_hunyuan3d(ep_dir: Path) -> Path | None:
    """Generate episode hero prop.glb via Modly, ComfyUI, HF AI 3D models, live CC0 catalog, or local fallback."""
    out_glb = ep_dir / "prop.glb"
    if out_glb.exists():
        return out_glb

    manifest = json.loads((ep_dir / "episode.json").read_text(encoding="utf-8"))
    caption = manifest.get("prop_prompt") or infer_prop_prompt(manifest)
    hf_token = os.environ.get("HF_TOKEN", "").strip() or None
    print(f"[ai-3d] Generating 3D prop.glb for '{caption}' (infinite timeout)...")

    with tempfile.TemporaryDirectory() as tmp:
        scratch = Path(tmp)
        prop_img = _generate_prop_image(caption, hf_token, scratch)

        if prop_img is not None:
            for custom_name, custom_fn in (
                ("Modly", lambda: _generate_prop_modly(prop_img, scratch, out_glb)),
                ("ComfyUI", lambda: _generate_prop_comfyui(caption, prop_img, scratch, out_glb)),
            ):
                try:
                    res_path = custom_fn()
                    if res_path:
                        return res_path
                except Exception as exc:  # noqa: BLE001
                    print(f"[warn] {custom_name} failed ({exc}); falling back...")

        try:
            import gradio_client  # type: ignore  # noqa: F401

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
        except ImportError:
            print("[warn] gradio_client not installed; trying live CC0 catalog...")

        cc0 = _search_mintgg_cc0(manifest, caption, scratch, out_glb)
        if cc0:
            return cc0

    print("[warn] All AI 3D & remote CC0 lookups unavailable; using bundled CC0 prop fallback.")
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
