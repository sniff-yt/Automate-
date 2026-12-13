#!/usr/bin/env python3
"""Upload rendered PS2 sitcom Shorts to YouTube using YouTube Data API v3.

Zero external dependencies (uses Python stdlib urllib + OAuth 2.0).

Environment variables (from GitHub Secrets or config.env):
  YOUTUBE_CLIENT_ID
  YOUTUBE_CLIENT_SECRET
  YOUTUBE_REFRESH_TOKEN
  YOUTUBE_PRIVACY        (optional: private | unlisted | public, default: private)

First-time setup to obtain YOUTUBE_REFRESH_TOKEN:
  python3 scripts/youtube_upload.py --auth
"""

from __future__ import annotations

import argparse
import http.server
import json
import os
import threading
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCOPE = "https://www.googleapis.com/auth/youtube.upload"
TOKEN_URL = "https://oauth2.googleapis.com/token"
UPLOAD_URL = "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status"


def load_dotenv(env_path: Path) -> None:
    if not env_path.exists():
        return
    for raw in env_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def _post_form(url: str, data: dict[str, str]) -> dict:
    encoded = urllib.parse.urlencode(data).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=encoded,
        method="POST",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"OAuth HTTP {exc.code}: {exc.read().decode('utf-8', 'replace')}") from exc


def get_access_token(client_id: str, client_secret: str, refresh_token: str) -> str:
    res = _post_form(
        TOKEN_URL,
        {
            "client_id": client_id,
            "client_secret": client_secret,
            "refresh_token": refresh_token,
            "grant_type": "refresh_token",
        },
    )
    return res["access_token"]


def run_auth_flow() -> None:
    client_id = os.environ.get("YOUTUBE_CLIENT_ID", "").strip()
    client_secret = os.environ.get("YOUTUBE_CLIENT_SECRET", "").strip()
    if not client_id or not client_secret:
        raise SystemExit("Set YOUTUBE_CLIENT_ID and YOUTUBE_CLIENT_SECRET in config.env (or env) first.")

    code_box: dict[str, str] = {}
    done = threading.Event()

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            if "code" in qs:
                code_box["code"] = qs["code"][0]
                self.send_response(200)
                self.send_header("Content-Type", "text/plain")
                self.end_headers()
                self.wfile.write(b"YouTube OAuth authorized! Return to your terminal.")
                done.set()
            else:
                self.send_response(400)
                self.end_headers()
                self.wfile.write(b"Missing code parameter.")

        def log_message(self, format: str, *args: object) -> None:
            return

    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    redirect_uri = f"http://127.0.0.1:{port}"
    threading.Thread(target=server.serve_forever, daemon=True).start()

    params = urllib.parse.urlencode(
        {
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": SCOPE,
            "access_type": "offline",
            "prompt": "consent",
        }
    )
    auth_url = f"https://accounts.google.com/o/oauth2/v2/auth?{params}"
    print("\nOpen this URL in your browser to authorize YouTube uploads:\n")
    print(auth_url)
    print("\nWaiting for redirect callback on", redirect_uri, "...")
    done.wait(timeout=300)
    server.shutdown()

    if "code" not in code_box:
        raise SystemExit("Timed out waiting for OAuth callback.")

    tokens = _post_form(
        TOKEN_URL,
        {
            "code": code_box["code"],
            "client_id": client_id,
            "client_secret": client_secret,
            "redirect_uri": redirect_uri,
            "grant_type": "authorization_code",
        },
    )
    rt = tokens.get("refresh_token", "")
    if not rt:
        raise SystemExit(f"No refresh_token returned: {tokens}")
    print("\nAdd this to config.env and GitHub Secrets as YOUTUBE_REFRESH_TOKEN:\n")
    print(rt)


def upload_video(
    ep_dir: Path,
    privacy: str = "private",
    force: bool = False,
) -> str | None:
    marker = ep_dir / "youtube_uploaded.json"
    if marker.exists() and not force:
        info = json.loads(marker.read_text(encoding="utf-8"))
        print(f"[skip] {ep_dir.name} already uploaded: {info.get('url')}")
        return None

    video_path = ep_dir / "final.mp4"
    if not video_path.exists():
        raise FileNotFoundError(f"Missing {video_path}")

    meta_path = ep_dir / "episode.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
    title = (meta.get("youtube_title") or f"{ep_dir.name} #Shorts")[:100]
    description = meta.get("youtube_description") or "#Shorts #PS2 #AISitcom #Comedy"
    tags = meta.get("youtube_tags") or ["Shorts", "PS2", "AISitcom", "Comedy"]

    client_id = os.environ.get("YOUTUBE_CLIENT_ID", "").strip()
    client_secret = os.environ.get("YOUTUBE_CLIENT_SECRET", "").strip()
    refresh_token = os.environ.get("YOUTUBE_REFRESH_TOKEN", "").strip()
    if not (client_id and client_secret and refresh_token):
        raise RuntimeError(
            "Missing YOUTUBE_CLIENT_ID, YOUTUBE_CLIENT_SECRET, or YOUTUBE_REFRESH_TOKEN."
        )

    access_token = get_access_token(client_id, client_secret, refresh_token)
    file_size = video_path.stat().st_size

    body = json.dumps(
        {
            "snippet": {
                "title": title,
                "description": description,
                "tags": tags,
                "categoryId": "23",  # Comedy
            },
            "status": {
                "privacyStatus": privacy,
                "selfDeclaredMadeForKids": False,
            },
        }
    ).encode("utf-8")

    init_req = urllib.request.Request(
        UPLOAD_URL,
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json; charset=UTF-8",
            "X-Upload-Content-Length": str(file_size),
            "X-Upload-Content-Type": "video/mp4",
        },
    )
    try:
        with urllib.request.urlopen(init_req, timeout=60) as resp:
            upload_session_url = resp.headers["Location"]
    except urllib.error.HTTPError as exc:
        raise RuntimeError(
            f"YouTube upload init HTTP {exc.code}: {exc.read().decode('utf-8', 'replace')}"
        ) from exc

    upload_req = urllib.request.Request(
        upload_session_url,
        data=video_path.read_bytes(),
        method="PUT",
        headers={
            "Content-Type": "video/mp4",
            "Content-Length": str(file_size),
        },
    )
    try:
        with urllib.request.urlopen(upload_req, timeout=300) as resp:
            result = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise RuntimeError(
            f"YouTube upload PUT HTTP {exc.code}: {exc.read().decode('utf-8', 'replace')}"
        ) from exc

    vid = result["id"]
    url = f"https://youtube.com/shorts/{vid}"
    marker.write_text(
        json.dumps({"video_id": vid, "url": url, "title": title, "privacy": privacy}, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"[youtube] uploaded {ep_dir.name} -> {url} ({privacy})")
    return url


def main() -> None:
    load_dotenv(ROOT / "config.env")
    load_dotenv(ROOT / ".env")

    parser = argparse.ArgumentParser(description="Upload PS2 sitcom Shorts to YouTube.")
    parser.add_argument("episode", nargs="?", help="Episode slug or path.")
    parser.add_argument("--auth", action="store_true", help="Run interactive OAuth to print YOUTUBE_REFRESH_TOKEN.")
    parser.add_argument(
        "--privacy",
        default=os.environ.get("YOUTUBE_PRIVACY", "private"),
        choices=["private", "unlisted", "public"],
        help="YouTube privacy status (default: private).",
    )
    parser.add_argument("--force", action="store_true", help="Upload again even if youtube_uploaded.json exists.")
    args = parser.parse_args()

    if args.auth:
        run_auth_flow()
        return

    if not args.episode:
        parser.print_help()
        return

    ep_path = Path(args.episode)
    if not ep_path.exists():
        ep_path = ROOT / "episodes" / args.episode
    if not ep_path.is_dir():
        raise SystemExit(f"Episode folder not found: {ep_path}")

    upload_video(ep_path.resolve(), privacy=args.privacy, force=args.force)


if __name__ == "__main__":
    main()
