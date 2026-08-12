#!/usr/bin/env python3
"""
serve_editor.py — MLT-powered Batch Video Editor Backend (portable)
==================================================================
Parameterized version for the video-use skill.

Usage:
    python serve_editor.py --dir "D:\\path\\to\\videos"
    python serve_editor.py --dir "D:\\videos" --port 9000 --melt "D:\\Tools\\Shotcut\\Shotcut\\melt.exe"

The server serves static files from <dir> and provides API endpoints for
the interactive HTML editor at http://localhost:<port>/<edit-name>/verify/interactive_editor.html

API:
  GET  /api/projects           — list all video projects
  GET  /api/project/<id>      — load project JSON
  POST /api/project/<id>      — save project JSON
  POST /api/render/<id>       — render single project (MLT XML → MP4)
  POST /api/render-all         — batch render all projects
  GET  /api/render-settings    — load output directory preference
  POST /api/render-settings    — save output directory preference
  POST /api/choose-directory   — open the native Windows folder picker
  GET  /api/files              — list media files
  GET  /api/melt-status        — melt.exe status
  POST /api/pipeline           — run TTS+subtitles pipeline
"""

from __future__ import annotations

import argparse
import http.server
import json
import os
import re
import shutil
import subprocess
import sys
import threading
from pathlib import Path
from urllib.parse import urlparse, parse_qs, unquote, quote

# ====================================================================
# Config (set via CLI args in main())
# ====================================================================
PORT = 8765
PROJECT_DIR: Path = Path(".")
EDIT_DIR: Path = Path("edit")
PROJECTS_DIR: Path = Path("edit/projects")
MEDIA_DIR: Path = Path(".")
MELT_EXE = r"D:\Tools\Shotcut\Shotcut\melt.exe"

PROJECTS_INDEX: Path = Path("edit/projects_index.json")
RENDER_QUEUE: list[dict] = []
RENDER_LOCK = threading.Lock()

# Skill directory (for template auto-copy)
SKILL_DIR = Path(__file__).parent.parent  # helpers/ → skill root
EDIT_NAME = "edit"


def _render_settings_path() -> Path:
    return EDIT_DIR / "editor_settings.json"


def _default_output_dir() -> Path:
    return EDIT_DIR / "renders"


def load_render_settings() -> dict:
    path = _render_settings_path()
    settings = {
        "output_dir": str(_default_output_dir().resolve()),
        "skip_confirm": False,
        "configured": path.exists(),
    }
    if path.exists():
        try:
            saved = json.loads(path.read_text(encoding="utf-8"))
            if saved.get("output_dir"):
                settings["output_dir"] = str(Path(saved["output_dir"]).resolve())
            settings["skip_confirm"] = bool(saved.get("skip_confirm", False))
        except (OSError, ValueError, TypeError):
            pass
    return settings


def save_render_settings(data: dict) -> dict:
    raw_dir = str(data.get("output_dir") or _default_output_dir()).strip()
    output_dir = Path(raw_dir)
    if not output_dir.is_absolute():
        output_dir = (EDIT_DIR / output_dir).resolve()
    else:
        output_dir = output_dir.resolve()
    settings = {
        "output_dir": str(output_dir),
        "skip_confirm": bool(data.get("skip_confirm", False)),
        "configured": True,
    }
    _render_settings_path().parent.mkdir(parents=True, exist_ok=True)
    _render_settings_path().write_text(
        json.dumps(settings, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return settings


def choose_output_directory(initial_dir: str = "") -> str | None:
    """Show a native Windows folder picker without exposing a console window."""
    initial = initial_dir or load_render_settings()["output_dir"]
    script = r'''
Add-Type -AssemblyName System.Windows.Forms
$dialog = New-Object System.Windows.Forms.FolderBrowserDialog
$dialog.Description = '选择视频渲染输出文件夹'
$dialog.ShowNewFolderButton = $true
if ($args[0] -and (Test-Path -LiteralPath $args[0])) { $dialog.SelectedPath = $args[0] }
if ($dialog.ShowDialog() -eq [System.Windows.Forms.DialogResult]::OK) {
  [Console]::OutputEncoding = [System.Text.Encoding]::UTF8
  Write-Output $dialog.SelectedPath
}
$dialog.Dispose()
'''
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-STA", "-Command", script, initial],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        creationflags=flags,
    )
    selected = result.stdout.strip()
    return selected or None


def find_melt(custom: str | None = None) -> str | None:
    """Find melt.exe in common locations or use custom path."""
    if custom and os.path.exists(custom):
        return custom
    candidates = [
        r"D:\Tools\Shotcut\Shotcut\melt.exe",
        r"D:\Tools\Shotcut\melt.exe",
        r"C:\Program Files\Shotcut\melt.exe",
        r"C:\Program Files (x86)\Shotcut\melt.exe",
    ]
    for c in candidates:
        if os.path.exists(c):
            return c
    for d in os.environ.get("PATH", "").split(";"):
        p = os.path.join(d, "melt.exe")
        if os.path.exists(p):
            return p
    return None


def ensure_editor_html():
    """Copy interactive_editor.html template to <dir>/<edit-name>/verify/ if missing."""
    target = EDIT_DIR / "verify" / "interactive_editor.html"
    if target.exists():
        return
    template = SKILL_DIR / "templates" / "interactive_editor.html"
    if template.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(str(template), str(target))
        print(f"[OK] Editor HTML copied to {target}")


def _to_url(path_obj) -> str:
    return str(path_obj).replace("\\", "/")


def _to_rel_url(path_str: str) -> str:
    p = Path(path_str)
    try:
        rel = p.relative_to(EDIT_DIR.parent)
        return str(rel).replace("\\", "/")
    except ValueError:
        return str(path_str).replace("\\", "/")


def _normalize_project_paths(proj: dict) -> dict:
    for track_key in ("video", "audio_voice", "audio_bgm", "subtitles"):
        for clip in proj.get("tracks", {}).get(track_key, []):
            if "src" in clip and clip["src"]:
                clip["src"] = _to_rel_url(clip["src"])
    return proj


def _safe_id(name: str) -> str:
    base = Path(name).stem
    base = re.sub(r'[\\/:*?"<>|]', "_", base)
    base = re.sub(r'\s+', "_", base)
    return base.strip("_") or f"video_{uuid.uuid4().hex[:6]}"


def scan_source_videos() -> list[Path]:
    videos = []
    for ext in ("*.mp4", "*.mov", "*.avi"):
        for f in sorted(MEDIA_DIR.glob(ext)):
            if "edit" in f.parts or f.name.startswith("_"):
                continue
            videos.append(f)
    return videos


def find_generated_assets(idx: int) -> dict:
    num = f"{idx:02d}"
    tts = EDIT_DIR / f"_video_{num}_tts.mp3"
    bgm = EDIT_DIR / f"_video_{num}_bgm.mp3"
    return {"tts": tts if tts.exists() else None, "bgm": bgm if bgm.exists() else None}


def _video_duration(path: Path) -> float:
    cmd = [
        "ffprobe", "-v", "quiet",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(path)
    ]
    try:
        return float(subprocess.check_output(cmd, text=True).strip())
    except Exception:
        return 10.0


def _project_duration(proj: dict) -> float:
    explicit = float(proj.get("duration", 0) or 0)
    if explicit > 0:
        return explicit
    ends = []
    for clip in proj.get("tracks", {}).get("video", []):
        position = float(clip.get("position", 0) or 0)
        clip_in = float(clip.get("in", 0) or 0)
        clip_out = float(clip.get("out", clip_in + 3) or clip_in + 3)
        ends.append(position + max(0.0, clip_out - clip_in))
    return max(ends, default=15.0)


def _infer_video_hook(proj: dict) -> str:
    content = " ".join(str(proj.get(key, "")) for key in
                       ("product_name", "name", "script", "source_video")).lower()
    rules = [
        (("vacuum", "sealer"), "Must-Have Mini Vacuum Sealer!!!"),
        (("storage", "organizer"), "Useful Storage Helper Recommendation!!!"),
        (("clean", "brush"), "Must-Have Cleaning Gadget!!!"),
        (("kitchen", "tool"), "Useful Kitchen Gadget Recommendation!!!"),
        (("beauty", "skincare"), "Useful Beauty Find Recommendation!!!"),
    ]
    for keywords, hook in rules:
        if any(keyword in content for keyword in keywords):
            return hook
    return "Useful Little Gadget Recommendation!!!"


def _default_video_hook(proj: dict) -> dict:
    duration = min(3.4, max(1.0, _project_duration(proj)))
    return {
        "kind": "hook",
        "text": _infer_video_hook(proj),
        "start": 0.0,
        "end": round(duration, 2),
        "position": 0.0,
        "x": 50,
        "y": 20,
        "width": 88,
        "height": 14,
        "size": 78,
        "font": "Segoe UI",
        "weight": 800,
        "italic": False,
        "underline": False,
        "align": "centre",
        "color": "#ffffff",
        "background": "#00000070",
        "outline_color": "#000000",
        "outline_width": 3,
        "effect": "highlight",
        "timeline_aligned": True,
    }


def _default_subtitle_style() -> dict:
    """Bottom safe-area defaults shared by generated and migrated captions."""
    return {
        "kind": "subtitle",
        "x": 50,
        "y": 88,
        "width": 88,
        "height": 12,
        "font": "Segoe UI",
        "size": 52,
        "weight": 800,
        "italic": False,
        "underline": False,
        "align": "centre",
        "color": "#ffffff",
        "background": "#00000088",
        "outline_color": "#000000",
        "outline_width": 3,
        "effect": "highlight",
        "timeline_aligned": True,
    }


def _ensure_project_schema(proj: dict) -> bool:
    changed = False
    tracks = proj.setdefault("tracks", {})
    if "text_overlays" not in tracks:
        tracks["text_overlays"] = []
        changed = True
    if not isinstance(tracks.get("video_hook"), list):
        tracks["video_hook"] = []
        changed = True
    if not tracks["video_hook"]:
        tracks["video_hook"].append(_default_video_hook(proj))
        changed = True
    if not isinstance(tracks.get("subtitles"), list):
        tracks["subtitles"] = []
        changed = True
    subtitle_defaults = _default_subtitle_style()
    for subtitle in tracks["subtitles"]:
        for key, value in subtitle_defaults.items():
            if key not in subtitle:
                subtitle[key] = value
                changed = True

    defs = proj.get("_trackDefs")
    if isinstance(defs, list):
        cleaned = []
        for item in defs:
            key = item.get("key")
            duplicate_empty_hook = (
                item.get("label") == "视频钩子" and key != "video_hook" and not tracks.get(key)
            )
            if duplicate_empty_hook:
                tracks.pop(key, None)
                changed = True
                continue
            cleaned.append(item)
        defs[:] = cleaned
        for item in defs:
            if item.get("key") == "subtitles" and item.get("hint") != "可拖动 / 缩放 / 编辑":
                item["hint"] = "可拖动 / 缩放 / 编辑"
                changed = True
        if not any(item.get("key") == "video_hook" for item in defs):
            hook_def = {
                "key": "video_hook", "label": "视频钩子", "cls": "hook",
                "icon": "⚡", "hint": "自动英文钩子 / 可编辑",
            }
            video_index = next((i for i, item in enumerate(defs)
                                if item.get("key") == "video"), -1)
            defs.insert(video_index + 1 if video_index >= 0 else 0, hook_def)
            changed = True
    return changed


def _default_project(video_path: Path, idx: int = 0) -> dict:
    duration = _video_duration(video_path)
    assets = find_generated_assets(idx)
    vid_rel = _to_rel_url(str(video_path))
    tracks = {
        "video": [{"src": vid_rel, "in": 0, "out": duration, "position": 0}],
        "video_hook": [],
        "audio_voice": [],
        "audio_bgm": [],
        "subtitles": [],
        "text_overlays": [],
        "transitions": []
    }
    if assets["tts"] and assets["tts"].exists():
        tracks["audio_voice"].append({
            "src": _to_rel_url(str(assets["tts"])),
            "position": 0, "volume": 1.0
        })
    if assets["bgm"] and assets["bgm"].exists():
        tracks["audio_bgm"].append({
            "src": _to_rel_url(str(assets["bgm"])),
            "position": 0, "volume": 0.15
        })
    project = {
        "id": _safe_id(video_path.name),
        "name": video_path.stem,
        "profile": {"width": 1080, "height": 1920, "fps": 30, "sample_rate": 48000},
        "tracks": tracks,
        "media_files": scan_media_files()
    }
    project["tracks"]["video_hook"] = [_default_video_hook(project)]
    return project


def load_projects_index() -> dict:
    if PROJECTS_INDEX.exists():
        with open(PROJECTS_INDEX, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"projects": []}


def save_projects_index(index: dict):
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    with open(PROJECTS_INDEX, "w", encoding="utf-8") as f:
        json.dump(index, f, indent=2, ensure_ascii=False)


def discover_projects(force_refresh: bool = False) -> list[dict]:
    index = load_projects_index()
    existing = {p["id"]: p for p in index.get("projects", [])}
    videos = scan_source_videos()
    projects = []
    used_ids = set()

    # Check if custom project JSONs exist in the projects dir
    has_custom_jsons = PROJECTS_DIR.exists() and any(PROJECTS_DIR.glob("*.json"))

    # Source video projects — skip auto-creation if custom JSONs already exist
    for i, vid in enumerate(videos):
        vid_id = _safe_id(vid.name)
        used_ids.add(vid_id)
        if has_custom_jsons and vid_id not in existing:
            # Don't auto-create default projects when custom ones exist
            continue
        if vid_id in existing and not force_refresh:
            projects.append(existing[vid_id])
        else:
            proj = _default_project(vid, idx=i + 1)
            projects.append({
                "id": proj["id"], "name": proj["name"],
                "source_video": vid.name, "status": "ready",
                "output": f"{EDIT_NAME}/output_{proj['id']}.mp4"
            })
            save_video_project(proj["id"], proj)

    # Preserve custom projects from index (not matching any source video)
    for p in index.get("projects", []):
        if p["id"] not in used_ids:
            projects.append(p)
            used_ids.add(p["id"])

    # Also scan for orphan project JSONs not yet in the index
    if PROJECTS_DIR.exists():
        for json_file in sorted(PROJECTS_DIR.glob("*.json")):
            pid = json_file.stem
            if pid not in used_ids:
                try:
                    with open(json_file, "r", encoding="utf-8") as f:
                        proj = json.load(f)
                    projects.append({
                        "id": pid,
                        "name": proj.get("name", pid),
                        "source_video": proj.get("source_video", "custom"),
                        "status": "ready",
                        "output": f"{EDIT_NAME}/output_{pid}.mp4"
                    })
                    used_ids.add(pid)
                except Exception:
                    pass

    index["projects"] = projects
    save_projects_index(index)
    return projects


def load_video_project(project_id: str) -> dict | None:
    path = PROJECTS_DIR / f"{project_id}.json"
    if path.exists():
        with open(path, "r", encoding="utf-8") as f:
            proj = json.load(f)
        proj["id"] = project_id
        if _ensure_project_schema(proj):
            save_video_project(project_id, proj)
        proj["media_files"] = scan_media_files()
        proj = _normalize_project_paths(proj)
        return proj
    return None


def save_video_project(project_id: str, proj: dict):
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    path = PROJECTS_DIR / f"{project_id}.json"
    with open(path, "w", encoding="utf-8") as f:
        json.dump(proj, f, indent=2, ensure_ascii=False)


def scan_media_files() -> list[dict]:
    files = []
    for ext in ("*.mp4", "*.mov", "*.avi", "*.mp3", "*.wav", "*.m4a"):
        for f in MEDIA_DIR.glob(ext):
            if "edit" in f.parts:
                continue
            size_mb = f.stat().st_size / (1024 * 1024)
            rel = f.relative_to(EDIT_DIR.parent) if str(f).startswith(str(EDIT_DIR.parent)) else f
            files.append({
                "name": f.name, "path": _to_url(rel),
                "size_mb": round(size_mb, 1),
                "type": "audio" if ext in (".mp3", ".wav", ".m4a") else "video"
            })
    for ext in ("*.mp3", "*.wav", "*.ass", "*.srt"):
        for f in EDIT_DIR.glob(ext):
            rel = f.relative_to(EDIT_DIR.parent) if str(f).startswith(str(EDIT_DIR.parent)) else f
            files.append({
                "name": f"{EDIT_NAME}/{f.name}", "path": _to_url(rel),
                "size_mb": round(f.stat().st_size / (1024 * 1024), 1),
                "type": "audio"
            })
    return files


def render_project(project_id: str, proj: dict, output_dir: str | None = None) -> dict:
    melt = find_melt(MELT_EXE)
    if not melt:
        return {"status": "error", "message": "melt.exe not found."}
    index = load_projects_index()
    meta = next((p for p in index.get("projects", []) if p["id"] == project_id), None)
    output_name = meta["output"].split("/")[-1] if meta else f"output_{project_id}.mp4"
    chosen_dir = Path(output_dir).resolve() if output_dir else Path(load_render_settings()["output_dir"])
    chosen_dir.mkdir(parents=True, exist_ok=True)
    output_path = chosen_dir / output_name

    sys.path.insert(0, str(Path(__file__).parent))
    from mlt_builder import MLTBuilder
    builder = MLTBuilder(proj)
    mlt_xml = builder.build()

    mlt_path = EDIT_DIR / f"_temp_{project_id}.mlt"
    with open(mlt_path, "w", encoding="utf-8") as f:
        f.write(mlt_xml)

    cmd = [
        melt, str(mlt_path),
        "-consumer", f"avformat:{output_path}",
        "acodec=aac", "ab=192k",
        "vcodec=libx264", "preset=medium",
        "crf=18", "pix_fmt=yuv420p",
        "movflags=+faststart"
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, cwd=str(EDIT_DIR))

    if result.returncode != 0:
        return {"status": "error", "message": result.stderr[-500:], "cmd": " ".join(cmd)}

    size_mb = output_path.stat().st_size / (1024 * 1024) if output_path.exists() else 0
    try:
        rel_output = output_path.relative_to(EDIT_DIR.parent)
        output_label = str(rel_output)
        output_url = "/" + quote(_to_url(rel_output), safe="/")
    except ValueError:
        output_label = str(output_path)
        output_url = None
    return {
        "status": "ok", "project_id": project_id,
        "output": output_label,
        "output_path": str(output_path),
        "size_mb": round(size_mb, 1),
        "url": output_url,
    }


# ====================================================================
# HTTP Server
# ====================================================================
class EditorHandler(http.server.SimpleHTTPRequestHandler):
    protocol_version = "HTTP/1.1"  # Enable HTTP/1.1 for Range requests (video seeking)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(EDIT_DIR.parent), **kwargs)

    def end_headers(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, DELETE, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        # Allow caching for static media files (video/audio) so browser can
        # reuse buffered data for seeking; keep no-cache for everything else.
        path = urlparse(self.path).path.lower()
        if any(path.endswith(ext) for ext in ('.mp4', '.mov', '.avi', '.mp3', '.wav', '.m4a')):
            self.send_header("Cache-Control", "public, max-age=3600")
            self.send_header("Accept-Ranges", "bytes")
        else:
            self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
        super().end_headers()

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _json_response(self, data: dict, status: int = 200):
        body = json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_body(self) -> dict:
        length = int(self.headers.get("Content-Length", 0))
        if length == 0:
            return {}
        body = self.rfile.read(length)
        return json.loads(body)

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        if path == "/api/projects":
            return self._json_response({"projects": discover_projects()})
        if path.startswith("/api/project/"):
            pid = unquote(path.split("/api/project/", 1)[1].strip("/"))
            proj = load_video_project(pid)
            if proj:
                return self._json_response(proj)
            return self._json_response({"status": "error", "message": f"Project {pid} not found"}, 404)
        if path == "/api/files":
            return self._json_response({"files": scan_media_files()})
        if path == "/api/melt-status":
            melt = find_melt(MELT_EXE)
            return self._json_response({"available": melt is not None, "path": melt, "version": ""})
        if path == "/api/render-settings":
            return self._json_response(load_render_settings())
        # Handle Range requests for media files (video seeking)
        range_header = self.headers.get("Range")
        if range_header:
            self._serve_range_file(path, range_header)
            return
        super().do_GET()

    def _serve_range_file(self, url_path: str, range_header: str):
        """Serve a partial file response (HTTP 206) for Range requests."""
        file_path = self.translate_path(urlparse(url_path).path)
        if not os.path.isfile(file_path):
            self.send_error(404, "File not found")
            return
        file_size = os.path.getsize(file_path)
        # Parse Range header: "bytes=START-END" (END optional)
        m = re.match(r'bytes=(\d*)-(\d*)', range_header.strip())
        if not m:
            self.send_response(416)
            self.send_header("Content-Range", f"bytes */{file_size}")
            self.end_headers()
            return
        start_str, end_str = m.groups()
        if start_str:
            start = int(start_str)
        else:
            # Suffix range: last N bytes
            suffix = int(end_str) if end_str else file_size
            start = max(0, file_size - suffix)
            end = file_size - 1
        if end_str and not start_str:
            end = file_size - 1  # already handled above
        elif end_str:
            end = int(end_str)
        else:
            end = file_size - 1
        if start >= file_size:
            self.send_response(416)
            self.send_header("Content-Range", f"bytes */{file_size}")
            self.end_headers()
            return
        end = min(end, file_size - 1)
        content_length = end - start + 1
        self.send_response(206)
        self.send_header("Content-Type", self.guess_type(file_path))
        self.send_header("Content-Length", str(content_length))
        self.send_header("Content-Range", f"bytes {start}-{end}/{file_size}")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Last-Modified", self.date_time_string(os.path.getmtime(file_path)))
        self.end_headers()
        with open(file_path, 'rb') as f:
            f.seek(start)
            remaining = content_length
            while remaining > 0:
                chunk = f.read(min(65536, remaining))
                if not chunk:
                    break
                self.wfile.write(chunk)
                remaining -= len(chunk)

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path
        if path == "/api/render-settings":
            settings = save_render_settings(self._read_body())
            return self._json_response({"status": "ok", **settings})
        if path == "/api/choose-directory":
            body = self._read_body() if self.headers.get("Content-Length") else {}
            selected = choose_output_directory(str(body.get("initial_dir", "")))
            if selected:
                return self._json_response({"status": "ok", "output_dir": selected})
            return self._json_response({"status": "cancelled", "output_dir": ""})
        if path.startswith("/api/project/"):
            pid = unquote(path.split("/api/project/", 1)[1].strip("/"))
            data = self._read_body()
            save_video_project(pid, data)
            index = load_projects_index()
            for p in index.get("projects", []):
                if p["id"] == pid:
                    p["status"] = "modified"
            save_projects_index(index)
            return self._json_response({"status": "ok", "message": f"Project {pid} saved"})
        if path.startswith("/api/render/"):
            pid = unquote(path.split("/api/render/", 1)[1].strip("/"))
            body = self._read_body() if self.headers.get("Content-Length") else {}
            proj = load_video_project(pid)
            if not proj:
                return self._json_response({"status": "error", "message": f"Project {pid} not found"}, 404)
            with RENDER_LOCK:
                result = render_project(pid, proj, body.get("output_dir"))
            if result["status"] == "ok":
                index = load_projects_index()
                for p in index.get("projects", []):
                    if p["id"] == pid:
                        p["status"] = "rendered"
                save_projects_index(index)
            return self._json_response(result)
        if path == "/api/render-all":
            body = self._read_body() if self.headers.get("Content-Length") else {}
            projects = discover_projects()
            results = []
            with RENDER_LOCK:
                for meta in projects:
                    pid = meta["id"]
                    proj = load_video_project(pid)
                    if not proj:
                        results.append({"project_id": pid, "status": "error", "message": "Project not found"})
                        continue
                    index = load_projects_index()
                    for p in index.get("projects", []):
                        if p["id"] == pid:
                            p["status"] = "rendering"
                    save_projects_index(index)
                    result = render_project(pid, proj, body.get("output_dir"))
                    results.append(result)
                    if result["status"] == "ok":
                        index = load_projects_index()
                        for p in index.get("projects", []):
                            if p["id"] == pid:
                                p["status"] = "rendered"
                        save_projects_index(index)
                    else:
                        index = load_projects_index()
                        for p in index.get("projects", []):
                            if p["id"] == pid:
                                p["status"] = "error"
                        save_projects_index(index)
            return self._json_response({"status": "ok", "results": results})
        if path.startswith("/api/transcribe/"):
            pid = unquote(path.split("/api/transcribe/", 1)[1].strip("/"))
            proj = load_video_project(pid)
            if not proj:
                return self._json_response({"status": "error", "message": f"Project {pid} not found"}, 404)
            # Transcribe every timeline clip, not only vclips[0].
            vclips = proj.get("tracks", {}).get("video", [])
            if not vclips:
                return self._json_response({"status": "error", "message": "No video track found"}, 400)
            # Read request body for options
            body = self._read_body() if self.headers.get("Content-Length") else {}
            model_name = body.get("model", "base")
            language = body.get("language", "en")
            # Run transcription as subprocess (uses venv Python with faster-whisper)
            venv_python = r"C:\Users\Administrator\.workbuddy\binaries\python\envs\default\Scripts\python.exe"
            transcribe_script = os.path.join(os.path.dirname(__file__), "transcribe.py")
            all_segments = []
            ordered_clips = sorted(
                enumerate(vclips),
                key=lambda pair: (float(pair[1].get("position", 0) or 0), pair[0]),
            )
            try:
                for clip_order, (original_index, vclip) in enumerate(ordered_clips):
                    video_src = vclip.get("src", "")
                    video_path = os.path.join(str(EDIT_DIR.parent), video_src) if not os.path.isabs(video_src) else video_src
                    if not os.path.isfile(video_path):
                        video_path = os.path.join(str(PROJECT_DIR), video_src)
                    if not os.path.isfile(video_path):
                        return self._json_response({"status": "error", "message": f"Video file not found: {video_src}"}, 400)

                    clip_in = float(vclip.get("in", 0) or 0)
                    clip_out = float(vclip.get("out", 0) or 0)
                    clip_position = float(vclip.get("position", 0) or 0)
                    clip_duration = max(0.0, clip_out - clip_in) if clip_out > 0 else 0.0
                    cmd = [venv_python, transcribe_script, video_path,
                           "--model", model_name, "--language", language]
                    if clip_in > 0:
                        cmd.extend(["--start", str(clip_in)])
                    if clip_duration > 0:
                        cmd.extend(["--duration", str(clip_duration)])

                    result = subprocess.run(cmd, capture_output=True, text=True, timeout=300, cwd=str(EDIT_DIR.parent))
                    if result.returncode != 0:
                        return self._json_response({
                            "status": "error",
                            "message": f"Transcription failed on clip {clip_order + 1}/{len(ordered_clips)}: {result.stderr[:500]}",
                        }, 500)
                    segments = json.loads(result.stdout)
                    for seg in segments:
                        # transcribe.py returns source timestamps. Convert to project timeline.
                        timeline_start = float(seg.get("start", 0)) - clip_in + clip_position
                        timeline_end = float(seg.get("end", 0)) - clip_in + clip_position
                        clip_timeline_end = clip_position + clip_duration if clip_duration > 0 else timeline_end
                        seg["start"] = round(max(clip_position, timeline_start), 2)
                        seg["end"] = round(min(clip_timeline_end, timeline_end), 2)
                        seg["clip_index"] = original_index
                        seg["clip_order"] = clip_order
                        seg["clip_src"] = video_src
                        if seg["end"] > seg["start"]:
                            all_segments.append(seg)

                all_segments.sort(key=lambda seg: (seg["start"], seg["end"]))
                return self._json_response({
                    "status": "ok",
                    "segments": all_segments,
                    "count": len(all_segments),
                    "clip_count": len(ordered_clips),
                })
            except subprocess.TimeoutExpired:
                return self._json_response({"status": "error", "message": "Transcription timed out (>5min)"}, 504)
            except Exception as e:
                return self._json_response({"status": "error", "message": str(e)}, 500)

        if path == "/api/pipeline":
            body = self._read_body() if self.headers.get("Content-Length") else {}
            config = body.get("config", {})
            if not config.get("case_dir"):
                config["case_dir"] = str(PROJECT_DIR)
            if not config.get("ffmpeg"):
                config["ffmpeg"] = "ffmpeg"
            if not config.get("ffprobe"):
                config["ffprobe"] = "ffprobe"
            if not config.get("edit_name"):
                config["edit_name"] = EDIT_NAME
            if body.get("render_all", True):
                config["render_all"] = True

            venv_python = r"C:\Users\Administrator\.workbuddy\binaries\python\envs\default\Scripts\python.exe"
            if not os.path.isfile(venv_python):
                venv_python = sys.executable

            pipeline_script = os.path.join(os.path.dirname(__file__), "codex_pipeline.py")
            config_file = EDIT_DIR / "_pipeline_config.json"
            config_file.parent.mkdir(parents=True, exist_ok=True)
            config_file.write_text(json.dumps(config, indent=2, ensure_ascii=False), encoding="utf-8")

            cmd = [venv_python, pipeline_script, "--config", str(config_file)]
            if config.get("render_all"):
                cmd.append("--render-all")

            try:
                result = subprocess.run(cmd, capture_output=True, text=True, timeout=600,
                                        cwd=str(EDIT_DIR.parent), encoding="utf-8", errors="replace")
                if result.returncode != 0:
                    return self._json_response({
                        "status": "error",
                        "message": f"Pipeline failed: {result.stderr[-800:]}",
                    }, 500)
                try:
                    output = json.loads(result.stdout.strip().split("\n")[-1])
                except (json.JSONDecodeError, IndexError):
                    output = {"raw_stdout": result.stdout[-500:]}
                return self._json_response({"status": "ok", **output})
            except subprocess.TimeoutExpired:
                return self._json_response({"status": "error", "message": "Pipeline timed out (>10min)"}, 504)
            except Exception as e:
                return self._json_response({"status": "error", "message": str(e)}, 500)

        self.send_error(404, "API not found")

    def log_message(self, format, *args):
        sys.stderr.write(f"[{self.log_date_time_string()}] {format % args}\n")


def main():
    global PORT, PROJECT_DIR, EDIT_DIR, PROJECTS_DIR, MEDIA_DIR, MELT_EXE, PROJECTS_INDEX, EDIT_NAME

    ap = argparse.ArgumentParser(description="MLT Batch Video Editor Server")
    ap.add_argument("--dir", required=True, help="Video directory to serve")
    ap.add_argument("--port", type=int, default=8765, help="HTTP port (default: 8765)")
    ap.add_argument("--edit-name", default="edit", help="Edit directory name (default: edit)")
    ap.add_argument("--melt", default=None, help="Path to melt.exe")
    args = ap.parse_args()

    PROJECT_DIR = Path(args.dir).resolve()
    EDIT_NAME = args.edit_name
    EDIT_DIR = PROJECT_DIR / EDIT_NAME
    PROJECTS_DIR = EDIT_DIR / "projects"
    MEDIA_DIR = PROJECT_DIR
    MELT_EXE = args.melt or r"D:\Tools\Shotcut\Shotcut\melt.exe"
    PORT = args.port
    PROJECTS_INDEX = EDIT_DIR / "projects_index.json"

    EDIT_DIR.mkdir(parents=True, exist_ok=True)
    ensure_editor_html()
    discover_projects()

    melt = find_melt(MELT_EXE)
    if melt:
        print(f"[OK] melt found: {melt}")
    else:
        print(f"[WARN] melt not found. Rendering disabled.")

    os.chdir(str(EDIT_DIR.parent))
    with http.server.ThreadingHTTPServer(("0.0.0.0", PORT), EditorHandler) as httpd:
        print(f"\n{'='*60}")
        print(f"  MLT Batch Video Editor Server")
        print(f"  http://localhost:{PORT}/{EDIT_NAME}/verify/interactive_editor.html")
        print(f"  Serving: {EDIT_DIR.parent}")
        print(f"  Melt: {'OK' if melt else 'MISSING'}")
        print(f"{'='*60}\n")
        httpd.serve_forever()


if __name__ == "__main__":
    main()
