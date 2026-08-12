#!/usr/bin/env python3
"""Product-video batch pipeline (fully configurable).

Merges the original Codex pipeline (TTS, BGM, subtitles, MLT JSON, reports)
with the speed-up / feature-display / hook-color-cycling / TTS-adaptive
pipeline from video_assembler.py.

Everything is driven by a config JSON:

  {
    "case_dir":       "D:/path/to/source",
    "feature_dir":    "功能展示",        // subdir under case_dir (default)
    "display_dir":    "纯展示",          // subdir under case_dir (default)
    "edit_name":      "edit",           // edit output subdir (default)
    "ffmpeg":         "ffmpeg",
    "ffprobe":        "ffprobe",
    "tts_provider":   "edge-tts",       // or "windows-sapi"
    "tts_voice":      "en-US-AriaNeural",
    "tts_rate":       "+30%",
    "bgm_provider":   "local-ffmpeg",
    "bgm_volume":    0.16,
    "output_count":   3,
    "scripts_file":   "口播文案.txt",   // relative to case_dir; alt: "scripts": [...]
    "hooks_file":     "钩子.txt",       // relative to case_dir; alt: "hooks": [...]
    "hook_colors":    ["red","yellow","lime","cyan","magenta","orange"],
    "hook_color_interval": 0.35,
    "hook_duration":  5.0,
    "hook_fontsize":  60,
    "font_path":      "C:/Windows/Fonts/arialbd.ttf",
    "speed_rules":    [{"max_dur":15,"factor":2},{"max_dur":30,"factor":4},{"max_dur":45,"factor":6},{"max_dur":60,"factor":8},{"max_dur":9999,"factor":10}],
    "feature_ratio":  0.5,
    "out_fps":        30,
    "out_crf":        20,
    "render_all":     true
  }

If scripts_file / hooks_file are omitted, falls back to "scripts" / "hooks"
lists in the config, then to built-in defaults.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import random
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

# ======================== DEFAULTS ========================

DEFAULT_SCRIPTS = [
    "Stop wasting food. This palm-sized vacuum sealer locks out air and keeps snacks fresh. "
    "Seal, vacuum, and cut with one cute tool. Fresh food, less waste.",
    "Meet the tiny kitchen helper that travels anywhere. Vacuum seal snacks at work, school, "
    "or picnics. It is lightweight, simple to use, and ready in seconds.",
    "One tool, three jobs. Vacuum the bag, heat seal the edge, then cut it cleanly. "
    "This compact sealer helps keep your fridge organized and your food fresh.",
    "Tired of stale snacks and fridge odors? Lock in freshness with a portable vacuum sealer. "
    "It handles bags in seconds and fits easily in a drawer or bag.",
    "Small body, serious sealing power. Protect leftovers, fruit, meat, and snacks with one "
    "touch. Vacuum, seal, and cut wherever you need it. Keep food fresher longer.",
]

DEFAULT_HOOKS = [
    "Must-Have Mini Vacuum Sealer!!!",
    "Useful Kitchen Gadget Recommendation!!!",
    "One Tiny Tool, Three Handy Jobs!!!",
    "Keep Snacks Fresh Anywhere!!!",
    "Small Sealer, Serious Freshness!!!",
]

DEFAULT_SPEED_RULES = [
    {"max_dur": 15, "factor": 2},
    {"max_dur": 30, "factor": 4},
    {"max_dur": 45, "factor": 6},
    {"max_dur": 60, "factor": 8},
    {"max_dur": 9999, "factor": 10},
]

DEFAULT_HOOK_COLORS = ["red", "yellow", "lime", "cyan", "magenta", "orange"]

# ======================== UTIL ========================

def run(cmd: list[str], *, cwd: str | Path | None = None, label: str = "") -> subprocess.CompletedProcess[str]:
    result = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True,
                            encoding="utf-8", errors="replace")
    if result.returncode:
        tail = result.stderr[-1200:] if result.stderr else "(no stderr)"
        raise RuntimeError(f"Command failed ({result.returncode}) [{label}]: {' '.join(cmd[:8])}\n{tail}")
    return result


def probe(ffprobe: str, path: Path) -> dict:
    result = run([
        ffprobe, "-v", "error", "-show_entries",
        "format=duration,size:stream=codec_type,codec_name,width,height,r_frame_rate",
        "-of", "json", str(path),
    ], label=f"probe {path.name}")
    return json.loads(result.stdout)


def probe_duration(ffprobe: str, path: Path) -> float:
    r = run([
        ffprobe, "-v", "error", "-show_entries", "format=duration",
        "-of", "csv=p=0", str(path),
    ], label=f"dur {path.name}")
    return float(r.stdout.strip())


def speed_factor(dur: float, rules: list[dict]) -> int:
    for rule in rules:
        if dur <= rule["max_dur"]:
            return rule["factor"]
    return rules[-1]["factor"] if rules else 2


def clean_text(raw: str) -> str:
    """Remove formatting artifacts from text files (markdown bars, zero-width chars, etc.)."""
    # Remove markdown blockquote bars and similar prefix chars.
    # IMPORTANT: use [ \t] not \\s for the leading/trailing classes — \\s includes
    # newlines and would greedily eat across lines, leaving mid-line artifacts.
    cleaned = re.sub(
        r"^[ \t\u200b\u200c\u200d\uFEFF]*[\u2588\u2590\u2502\u258E\u258D\u258C\u258F\u25A0▎▍▌▐▀▄█░▒▓│║╟╠├┝┞┟┠]*[ \t]*",
        "", raw, flags=re.MULTILINE)
    # Remove zero-width characters
    cleaned = re.sub(r"[\u200b\u200c\u200d\uFEFF]", "", cleaned)
    # Normalize whitespace
    cleaned = re.sub(r"[ \t]+", " ", cleaned)
    return cleaned.strip()


def read_text_file(path: Path) -> list[str]:
    """Read a text file.

    - If the file contains `---` separators, each section is one item.
    - Otherwise the whole file (after cleaning) is ONE item — a single
      voiceover script. Multi-paragraph scripts must not be split.
    """
    raw = path.read_text(encoding="utf-8-sig")
    cleaned = clean_text(raw)
    if not cleaned:
        return []
    if "---" in cleaned:
        return [s.strip() for s in cleaned.split("---") if s.strip()]
    # One file = one script. Collapse internal newlines into single spaces.
    return [re.sub(r"\s+", " ", cleaned)]


def read_scripts(case_dir: Path, cfg: dict) -> list[str]:
    """Resolve scripts from config: scripts list, scripts_files list, scripts_file glob, or file."""
    scripts = cfg.get("scripts")
    if scripts:
        return scripts

    # Support multiple files: scripts_files: ["file1.txt", "file2.txt"]
    scripts_files = cfg.get("scripts_files")
    if scripts_files:
        all_scripts = []
        for sf in scripts_files:
            p = case_dir / sf
            if p.exists():
                all_scripts.extend(read_text_file(p))
        if all_scripts:
            return all_scripts

    # Support glob pattern or single file
    scripts_file = cfg.get("scripts_file", "口播文案.txt")
    p = case_dir / scripts_file
    if p.exists():
        return read_text_file(p)

    # Try glob: if scripts_file contains * or ?, use it as a pattern
    if "*" in scripts_file or "?" in scripts_file:
        matched = sorted(case_dir.glob(scripts_file))
        if matched:
            all_scripts = []
            for m in matched:
                all_scripts.extend(read_text_file(m))
            return all_scripts

    # Try common naming: 口播文案1.txt, 口播文案2.txt, etc.
    stem = Path(scripts_file).stem
    pattern = f"{stem}*.txt" if not "*" in scripts_file else scripts_file
    matched = sorted(case_dir.glob(pattern))
    if matched:
        all_scripts = []
        for m in matched:
            all_scripts.extend(read_text_file(m))
        return all_scripts

    return list(DEFAULT_SCRIPTS)


def read_hooks(case_dir: Path, cfg: dict) -> list[str]:
    """Resolve hooks from config: hooks list, hooks_file, or defaults."""
    hooks = cfg.get("hooks")
    if hooks:
        return hooks

    hooks_file = cfg.get("hooks_file", "钩子.txt")
    p = case_dir / hooks_file
    if p.exists():
        lines = p.read_text(encoding="utf-8-sig").strip().splitlines()
        return [clean_text(line) for line in lines if clean_text(line)]

    # Try glob pattern
    if "*" in hooks_file or "?" in hooks_file:
        matched = sorted(case_dir.glob(hooks_file))
        if matched:
            all_hooks = []
            for m in matched:
                lines = m.read_text(encoding="utf-8-sig").strip().splitlines()
                all_hooks.extend([clean_text(l) for l in lines if clean_text(l)])
            return all_hooks

    return list(DEFAULT_HOOKS)


# ======================== TTS ========================

async def _edge_tts_save(text: str, output: Path, voice: str, rate: str) -> None:
    import edge_tts
    await edge_tts.Communicate(text, voice=voice, rate=rate).save(str(output))


def _sapi_tts(text: str, output_mp3: Path, ffmpeg: str) -> None:
    wav = output_mp3.with_suffix(".wav")
    escaped_text = text.replace("'", "''")
    escaped_wav = str(wav).replace("'", "''")
    command = (
        "Add-Type -AssemblyName System.Speech; "
        "$s=New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        "$s.Rate=1; "
        f"$s.SetOutputToWaveFile('{escaped_wav}'); "
        f"$s.Speak('{escaped_text}'); $s.Dispose()"
    )
    run(["powershell.exe", "-NoProfile", "-Command", command], label="sapi tts")
    run([ffmpeg, "-y", "-i", str(wav), "-codec:a", "libmp3lame", "-b:a", "160k", str(output_mp3)],
        label="sapi wav->mp3")
    wav.unlink(missing_ok=True)


def generate_tts(text: str, output: Path, cfg: dict) -> tuple[str, float]:
    provider = cfg.get("tts_provider", "edge-tts")
    if provider == "edge-tts":
        try:
            asyncio.run(_edge_tts_save(text, output, cfg["tts_voice"], cfg.get("tts_rate", "+0%")))
            dur = probe_duration(cfg["ffprobe"], output)
            return "edge-tts", dur
        except Exception as exc:
            print(f"  [WARN] edge-tts failed; using offline Windows SAPI: {exc}")
    _sapi_tts(text, output, cfg["ffmpeg"])
    dur = probe_duration(cfg["ffprobe"], output)
    return "windows-sapi", dur


# ======================== SPEED-UP ========================

def speed_clip(inp: Path, out: Path, speed: int, cfg: dict) -> float:
    """Speed up a clip, discard audio, output at out_fps. Returns new duration."""
    pts = 1.0 / speed
    out_fps = cfg.get("out_fps", 30)
    ffmpeg = cfg["ffmpeg"]
    run([
        ffmpeg, "-y", "-i", str(inp),
        "-filter:v", f"setpts={pts}*PTS,fps={out_fps},format=yuv420p",
        "-an",
        "-c:v", "libx264", "-preset", "fast", "-crf", "23",
        "-pix_fmt", "yuv420p",
        str(out),
    ], label=f"speed {inp.name} {speed}x")
    return probe_duration(cfg["ffprobe"], out)


# ======================== SUBTITLES ========================

def make_subtitles(text: str, duration: float) -> list[dict]:
    phrases = [p.strip() for p in re.split(r"(?<=[.!?])\s+", text) if p.strip()]
    weights = [max(1, len(p.split())) for p in phrases]
    usable = max(1.0, min(duration, 15.0) - 0.15)
    total = sum(weights)
    cursor = 0.0
    items = []
    for phrase, weight in zip(phrases, weights):
        span = usable * weight / total
        end = min(usable, cursor + span)
        items.append({
            "kind": "subtitle", "text": phrase, "start": round(cursor, 2),
            "end": round(end, 2), "position": round(cursor, 2),
            "x": 50, "y": 88, "width": 88, "height": 12,
            "font": "Segoe UI", "size": 52, "weight": 800,
            "italic": False, "underline": False, "align": "centre",
            "color": "#ffffff", "background": "#00000088",
            "outline_color": "#000000", "outline_width": 3,
            "effect": "highlight", "timeline_aligned": True,
        })
        cursor = end
    return items


def srt_timestamp(seconds: float) -> str:
    millis = int(round(seconds * 1000))
    hours, millis = divmod(millis, 3_600_000)
    minutes, millis = divmod(millis, 60_000)
    secs, millis = divmod(millis, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def write_srt(items: list[dict], output: Path) -> None:
    blocks = []
    for i, item in enumerate(items, 1):
        blocks.append(f"{i}\n{srt_timestamp(item['start'])} --> {srt_timestamp(item['end'])}\n{item['text']}")
    output.write_text("\n\n".join(blocks) + "\n", encoding="utf-8")


def write_ass(items: list[dict], output: Path) -> None:
    def ass_time(value: float) -> str:
        cs = int(round(value * 100))
        h, cs = divmod(cs, 360000)
        m, cs = divmod(cs, 6000)
        s, cs = divmod(cs, 100)
        return f"{h}:{m:02d}:{s:02d}.{cs:02d}"

    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2

[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: Default,Arial,52,&H00FFFFFF,&H000000FF,&H00101010,&H78000000,-1,0,0,0,100,100,0,0,1,3,1,2,60,60,130,1

[Events]
Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text
"""
    rows = []
    for item in items:
        text = item["text"].replace("\n", r"\N").replace(",", r"\,")
        rows.append(f"Dialogue: 0,{ass_time(item['start'])},{ass_time(item['end'])},Default,,0,0,0,,{text}")
    output.write_text(header + "\n".join(rows) + "\n", encoding="utf-8-sig")


def make_subtitle_cards(items: list[dict], directory: Path, label: str) -> list[Path]:
    from PIL import Image, ImageDraw, ImageFont

    font_path = Path(r"C:\Windows\Fonts\arialbd.ttf")
    font = ImageFont.truetype(str(font_path), 48)
    cards = []
    for idx, item in enumerate(items, 1):
        image = Image.new("RGBA", (1000, 300), (0, 0, 0, 0))
        draw = ImageDraw.Draw(image)
        words = item["text"].split()
        lines, current = [], ""
        for word in words:
            candidate = f"{current} {word}".strip()
            if draw.textbbox((0, 0), candidate, font=font, stroke_width=2)[2] > 900 and current:
                lines.append(current)
                current = word
            else:
                current = candidate
        if current:
            lines.append(current)
        text = "\n".join(lines)
        box = draw.multiline_textbbox((0, 0), text, font=font, spacing=10,
                                      align="center", stroke_width=3)
        x = (1000 - (box[2] - box[0])) / 2
        y = (300 - (box[3] - box[1])) / 2
        draw.rounded_rectangle((25, 15, 975, 285), radius=28, fill=(0, 0, 0, 90))
        draw.multiline_text((x, y), text, font=font, fill="white", spacing=10,
                            align="center", stroke_width=3, stroke_fill=(10, 10, 10, 255))
        path = directory / f"_{label}_subtitle_{idx:02d}.png"
        image.save(path)
        cards.append(path)
    return cards


def make_hook_card(text: str, directory: Path, label: str) -> Path:
    from PIL import Image, ImageDraw, ImageFont

    image = Image.new("RGBA", (1000, 260), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype(r"C:\Windows\Fonts\arialbd.ttf", 72)
    words, lines, current = text.split(), [], ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if draw.textbbox((0, 0), candidate, font=font, stroke_width=3)[2] > 900 and current:
            lines.append(current)
            current = word
        else:
            current = candidate
    if current:
        lines.append(current)
    content = "\n".join(lines)
    box = draw.multiline_textbbox((0, 0), content, font=font, spacing=8,
                                  align="center", stroke_width=4)
    x = (1000 - (box[2] - box[0])) / 2
    y = (260 - (box[3] - box[1])) / 2
    draw.rounded_rectangle((18, 12, 982, 248), radius=30, fill=(0, 0, 0, 112))
    draw.multiline_text((x, y), content, font=font, fill="white", spacing=8,
                        align="center", stroke_width=4, stroke_fill=(0, 0, 0, 255))
    path = directory / f"_{label}_hook.png"
    image.save(path)
    return path


# ======================== BGM ========================

def generate_bgm(output: Path, duration: float, cfg: dict) -> str:
    if cfg.get("bgm_provider") != "local-ffmpeg":
        raise ValueError("Only local-ffmpeg BGM provider is supported")
    ffmpeg = cfg["ffmpeg"]
    filters = (
        f"sine=frequency=261.63:duration={duration}:sample_rate=44100,volume=0.045[a0];"
        f"sine=frequency=329.63:duration={duration}:sample_rate=44100,volume=0.032[a1];"
        f"sine=frequency=392.00:duration={duration}:sample_rate=44100,volume=0.026[a2];"
        f"[a0][a1][a2]amix=inputs=3:duration=longest,lowpass=f=1800,"
        f"afade=t=in:st=0:d=1.2,afade=t=out:st={max(0.0, duration-1.2)}:d=1.2[a]"
    )
    run([ffmpeg, "-y", "-filter_complex", filters, "-map", "[a]", "-ac", "2",
         "-codec:a", "libmp3lame", "-b:a", "128k", str(output)], label="bgm synth")
    return "local-ffmpeg"


# ======================== HOOK DRAWTEXT ========================

def build_hook_drawtext(hook_text: str, colors: list[str], interval: float,
                        duration: float, fontsize: int, font_name: str) -> str:
    """Build drawtext filter chain for color-cycling hook.

    Uses relative fontfile path (font must be copied to cwd).
    Each color shows for `interval` seconds, cycling through all colors,
    for the first `duration` seconds of the video.
    """
    if not colors:
        colors = DEFAULT_HOOK_COLORS
    cycle = round(len(colors) * interval, 2)
    parts = []
    for i, color in enumerate(colors):
        s = round(i * interval, 2)
        e = round((i + 1) * interval, 2)
        enable = (
            f"'lt(t,{duration:.1f})*"
            f"gte(mod(t,{cycle}),{s})*"
            f"lt(mod(t,{cycle}),{e})'"
        )
        dt = (
            f"drawtext="
            f"text='{hook_text}':"
            f"fontfile={font_name}:"
            f"fontsize={fontsize}:"
            f"fontcolor={color}:"
            f"box=1:boxcolor=black@0.5:boxborderw=15:"
            f"x=(w-text_w)/2:"
            f"y=h-text_h-h*0.05:"
            f"enable={enable}"
        )
        parts.append(dt)
    return ",".join(parts)


# ======================== COMPOSE ========================

def compose_video(clips: list[Path], tts_audio: Path, bgm_audio: Path | None,
                  output: Path, target_dur: float, hook_text: str,
                  subtitles: list[dict] | None, cfg: dict, edit_dir: Path,
                  font_name: str) -> None:
    """Concatenate clips, trim to target, add hook overlay, mix TTS + BGM audio.

    Runs ffmpeg with cwd=edit_dir so relative fontfile path works.
    """
    ffmpeg = cfg["ffmpeg"]
    out_fps = cfg.get("out_fps", 30)
    out_crf = cfg.get("out_crf", 20)
    hook_colors = cfg.get("hook_colors", DEFAULT_HOOK_COLORS)
    hook_interval = cfg.get("hook_color_interval", 0.35)
    hook_dur = cfg.get("hook_duration", 5.0)
    hook_fs = cfg.get("hook_fontsize", 60)
    bgm_vol = cfg.get("bgm_volume", 0.16)
    use_subtitles = subtitles is not None and len(subtitles) > 0

    n = len(clips)
    inputs = []
    for c in clips:
        inputs.extend(["-i", str(c)])
    inputs.extend(["-i", str(tts_audio)])
    if bgm_audio:
        inputs.extend(["-i", str(bgm_audio)])

    # Build filter_complex
    segs = []
    concat_in = ""
    for i in range(n):
        segs.append(f"[{i}:v]setpts=PTS-STARTPTS,fps={out_fps},format=yuv420p[v{i}]")
        concat_in += f"[v{i}]"
    segs.append(f"{concat_in}concat=n={n}:v=1:a=0[cv]")
    segs.append(f"[cv]trim=duration={target_dur},setpts=PTS-STARTPTS[tr]")

    # Hook overlay (drawtext with color cycling)
    hook_filter = build_hook_drawtext(hook_text, hook_colors, hook_interval,
                                      min(hook_dur, target_dur), hook_fs, font_name)
    segs.append(f"[tr]{hook_filter}[outv]")

    # Audio: TTS at natural rate + optional BGM
    # Normalize to 48kHz stereo (edge-tts outputs 24kHz mono; amix/loudnorm
    # can produce odd sample rates). Final: aresample + stereo layout.
    audio_idx = n  # TTS is input n
    if bgm_audio:
        bgm_idx = n + 1
        segs.append(
            f"[{audio_idx}:a]apad,atrim=0:{target_dur},volume=1.0[voice];"
            f"[{bgm_idx}:a]apad,atrim=0:{target_dur},volume={bgm_vol}[bgm];"
            f"[voice][bgm]amix=inputs=2:duration=longest:dropout_transition=1,"
            f"loudnorm=I=-14:TP=-1.0:LRA=11,"
            f"aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo[a]"
        )
    else:
        segs.append(
            f"[{audio_idx}:a]apad,atrim=0:{target_dur},volume=1.0,"
            f"aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo[a]"
        )

    fc = ";".join(segs)

    cmd = [
        ffmpeg, "-y",
        *inputs,
        "-filter_complex", fc,
        "-map", "[outv]",
        "-map", "[a]",
        "-c:v", "libx264", "-preset", "medium", "-crf", str(out_crf),
        "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "128k",
        "-movflags", "+faststart",
        "-t", str(target_dur),
        str(output),
    ]
    run(cmd, label=f"compose {output.name}", cwd=edit_dir)


def render_with_subtitles(cfg: dict, source_clips: list[Path], voice: Path,
                          bgm: Path | None, subtitles: list[dict],
                          hook_text: str, output: Path, duration: float,
                          label: str, edit_dir: Path, font_name: str) -> None:
    """Full render: compose + subtitle PNG overlay.

    If subtitles are provided, generates PNG cards and overlays them.
    Otherwise just composes with drawtext hook.
    """
    if not subtitles:
        compose_video(source_clips, voice, bgm, output, duration,
                      hook_text, None, cfg, edit_dir, font_name)
        return

    # Compose base video first (with hook + audio)
    base = output.with_name(f"_{label}_base.mp4")
    compose_video(source_clips, voice, bgm, base, duration,
                  hook_text, None, cfg, edit_dir, font_name)

    # Generate subtitle PNG cards
    cards = make_subtitle_cards(subtitles, edit_dir, label)

    # Overlay subtitle cards onto base
    ffmpeg = cfg["ffmpeg"]
    video_filters = ["[0:v]null[base]"]
    previous = "base"
    for card_idx, (card, subtitle) in enumerate(zip(cards, subtitles), 1):
        next_label = f"v{card_idx}"
        video_filters.append(
            f"[{previous}][{card_idx}:v]overlay=40:1510:enable='between(t,{subtitle['start']},{subtitle['end']})'[{next_label}]"
        )
        previous = next_label

    filtergraph = ";".join(video_filters)

    inputs = ["-i", str(base)]
    for card in cards:
        inputs.extend(["-loop", "1", "-framerate", "30", "-i", str(card)])

    cmd = [
        ffmpeg, "-y",
        *inputs,
        "-filter_complex", filtergraph,
        "-map", f"[{previous}]",
        "-map", "0:a?",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart",
        "-t", str(duration),
        str(output),
    ]
    run(cmd, label=f"subtitle overlay {label}", cwd=edit_dir)
    base.unlink(missing_ok=True)


# ======================== MLT PROJECT JSON ========================

def build_project_json(label: str, name: str, script: str, hook_text: str,
                       tts_path: Path, bgm_path: Path | None,
                       subtitles: list[dict], source_clips: list[Path],
                       clip_speeds: list[int], duration: float,
                       cfg: dict, edit_dir: Path) -> dict:
    """Build MLT editor project JSON for this video."""
    out_fps = cfg.get("out_fps", 30)
    bgm_vol = cfg.get("bgm_volume", 0.16)
    hook_colors = cfg.get("hook_colors", DEFAULT_HOOK_COLORS)

    # Video track: list of clips with positions
    video_track = []
    pos = 0.0
    for clip, speed in zip(source_clips, clip_speeds):
        clip_dur = probe_duration(cfg["ffprobe"], clip)
        video_track.append({
            "src": str(clip),
            "in": 0.0, "out": round(clip_dur, 3),
            "position": round(pos, 3), "speed": speed,
        })
        pos += clip_dur

    project = {
        "id": label,
        "name": name,
        "source_clips": [c.name for c in source_clips],
        "script": script,
        "hook_text": hook_text,
        "duration": round(duration, 2),
        "profile": {"width": 1080, "height": 1920, "fps": out_fps, "sample_rate": 48000},
        "tracks": {
            "video": video_track,
            "video_hook": [{
                "kind": "hook", "text": hook_text,
                "start": 0.0, "end": round(min(cfg.get("hook_duration", 5.0), duration), 2),
                "position": 0.0,
                "x": 50, "y": 20, "width": 88, "height": 14, "size": cfg.get("hook_fontsize", 60),
                "font": "Arial", "weight": 800, "italic": False, "underline": False,
                "align": "centre", "color": "#ffffff", "background": "#00000070",
                "outline_color": "#000000", "outline_width": 3,
                "effect": "color_cycle", "colors": hook_colors,
                "color_interval": cfg.get("hook_color_interval", 0.35),
                "timeline_aligned": True,
            }],
            "audio_voice": [{"src": str(tts_path), "position": 0, "volume": 1.0}],
            "audio_bgm": [{"src": str(bgm_path), "position": 0, "volume": bgm_vol}] if bgm_path else [],
            "subtitles": subtitles if subtitles else [],
            "text_overlays": [],
            "transitions": [],
        },
    }
    return project


def video_track_for_mlt(source: Path, source_duration: float, target: float) -> list[dict]:
    """Legacy compatibility: generate simple video track from single source."""
    clips = []
    position = 0.0
    while position < target - 0.01:
        span = min(source_duration, target - position)
        clips.append({"src": source.name, "in": 0.0, "out": round(span, 3), "position": round(position, 3)})
        position += span
    return clips


# ======================== MAIN PIPELINE ========================

def main() -> None:
    parser = argparse.ArgumentParser(description="Product video batch pipeline")
    parser.add_argument("--config", default="codex_config.json", help="Path to config JSON")
    parser.add_argument("--render-all", action="store_true", help="Render final MP4s")
    args = parser.parse_args()

    config_path = Path(args.config).resolve()
    if not config_path.exists():
        raise SystemExit(f"Config not found: {config_path}")
    cfg = json.loads(config_path.read_text(encoding="utf-8"))

    # Merge --render-all flag
    if args.render_all:
        cfg["render_all"] = True

    # ---- Resolve paths ----
    case_dir = Path(cfg["case_dir"]).resolve()
    feature_subdir = cfg.get("feature_dir", "功能展示")
    display_subdir = cfg.get("display_dir", "纯展示")
    edit_name = cfg.get("edit_name", "edit")
    edit_dir = case_dir / edit_name
    projects_dir = edit_dir / "projects"
    verify_dir = edit_dir / "verify"
    cache_dir = edit_dir / "cache"
    output_dir = edit_dir / "output"

    for d in (edit_dir, projects_dir, verify_dir, cache_dir, output_dir):
        d.mkdir(parents=True, exist_ok=True)

    ffmpeg = cfg.get("ffmpeg", "ffmpeg")
    ffprobe = cfg.get("ffprobe", "ffprobe")
    cfg["ffmpeg"] = ffmpeg
    cfg["ffprobe"] = ffprobe

    # ---- Resolve scripts ----
    scripts = read_scripts(case_dir, cfg)
    if scripts == DEFAULT_SCRIPTS:
        print(f"  [INFO] No scripts found, using {len(scripts)} defaults")

    # ---- Resolve hooks ----
    hooks = read_hooks(case_dir, cfg)
    if hooks == DEFAULT_HOOKS:
        print(f"  [INFO] No hooks found, using {len(hooks)} defaults")

    # ---- Resolve output count ----
    output_count = cfg.get("output_count", len(scripts))
    # Ensure hooks has enough entries
    while len(hooks) < output_count:
        hooks.append(hooks[0] if hooks else "Must-Have Item!!!")

    # ---- Resolve speed rules ----
    speed_rules = cfg.get("speed_rules", DEFAULT_SPEED_RULES)

    # ---- Resolve font ----
    font_path = Path(cfg.get("font_path", r"C:\Windows\Fonts\arialbd.ttf"))
    font_name = font_path.name
    # Copy font to edit_dir for relative-path access in drawtext
    font_dest = edit_dir / font_name
    if font_path.exists() and not font_dest.exists():
        shutil.copy(str(font_path), str(font_dest))

    # ---- STEP 1: Scan source media ----
    print("=" * 60)
    print("STEP 1: Scanning source media")
    print("=" * 60)

    feature_dir = case_dir / feature_subdir
    display_dir_path = case_dir / display_subdir

    def scan_clips(d: Path, label: str) -> list[dict]:
        if not d.exists():
            print(f"  [{label}] Directory not found: {d}")
            return []
        clips = []
        for f in sorted(d.iterdir()):
            if f.suffix.lower() not in (".mp4", ".mov", ".avi", ".mkv"):
                continue
            info = probe(ffprobe, f)
            vs = next((s for s in info["streams"] if s.get("codec_type") == "video"), {})
            dur = float(info["format"]["duration"])
            sp = speed_factor(dur, speed_rules)
            sd = dur / sp
            clips.append({
                "file": f, "name": f.name, "duration": dur,
                "width": vs.get("width"), "height": vs.get("height"),
                "codec": vs.get("codec_name"), "speed": sp, "sped_dur": sd,
            })
            print(f"  [{label}] {f.name}: {dur:.2f}s -> {sp}x -> {sd:.2f}s")
        return clips

    feat_clips = scan_clips(feature_dir, "FEAT")
    disp_clips = scan_clips(display_dir_path, "DISP")

    # If no subdirs, scan case_dir directly
    if not feat_clips and not disp_clips:
        print("  [INFO] No feature/display subdirs found, scanning case_dir directly")
        all_clips = scan_clips(case_dir, "FLAT")
        # Split: first half feature, second half display
        mid = len(all_clips) // 2
        feat_clips = all_clips[:mid]
        disp_clips = all_clips[mid:]

    inventory = [c["name"] for c in feat_clips + disp_clips]
    scan_report = {
        "feature_clips": [{"name": c["name"], "duration": c["duration"],
                           "speed": c["speed"], "sped_dur": c["sped_dur"]} for c in feat_clips],
        "display_clips": [{"name": c["name"], "duration": c["duration"],
                           "speed": c["speed"], "sped_dur": c["sped_dur"]} for c in disp_clips],
        "total_clips": len(feat_clips) + len(disp_clips),
    }
    (edit_dir / "scan_report.json").write_text(
        json.dumps(scan_report, indent=2, ensure_ascii=False), encoding="utf-8")

    if not feat_clips and not disp_clips:
        raise SystemExit(f"No video sources found in {case_dir}")

    # ---- STEP 2: Speed-up all clips ----
    print("\n" + "=" * 60)
    print("STEP 2: Speed-adjusting all clips")
    print("=" * 60)

    def speed_up_clips(clips: list[dict], prefix: str) -> list[dict]:
        out = []
        for c in clips:
            sped_path = cache_dir / f"{prefix}_{c['name'].lower().replace('.mp4', '.mp4')}"
            if not sped_path.exists():
                print(f"  {c['name']}: {c['duration']:.2f}s -> {c['speed']}x ...", end="", flush=True)
                speed_clip(c["file"], sped_path, c["speed"], cfg)
                print(f" -> {c['sped_dur']:.2f}s")
            else:
                c["sped_dur"] = probe_duration(ffprobe, sped_path)
                print(f"  {c['name']}: cached ({c['sped_dur']:.2f}s)")
            c["sped_path"] = sped_path
            out.append(c)
        return out

    feat_clips = speed_up_clips(feat_clips, "feat")
    disp_clips = speed_up_clips(disp_clips, "disp")

    # ---- STEP 3: Generate TTS for all scripts ----
    print("\n" + "=" * 60)
    print("STEP 3: TTS voiceover generation")
    print("=" * 60)

    tts_data = {}
    tts_providers = []
    for sid, script in enumerate(scripts, 1):
        tts_path = edit_dir / f"_script_{sid:02d}_tts.mp3"
        print(f"  Script {sid} ... ", end="", flush=True)
        provider, dur = generate_tts(script, tts_path, cfg)
        print(f"{dur:.2f}s ({provider})")
        tts_data[sid] = {"path": tts_path, "dur": dur, "script": script}
        tts_providers.append(provider)

    # ---- STEP 4: Build output_count videos ----
    print("\n" + "=" * 60)
    print(f"STEP 4: Building {output_count} videos")
    print("=" * 60)

    # Random script assignment: all scripts used >= 1 time, then random fill
    assign = list(range(1, len(scripts) + 1))
    while len(assign) < output_count:
        assign.append(random.choice(range(1, len(scripts) + 1)))
    random.shuffle(assign)

    bgm_providers = []
    rendered = []
    index = {"projects": []}
    feature_ratio = cfg.get("feature_ratio", 0.5)
    use_bgm = cfg.get("bgm_provider") is not None
    use_subs = cfg.get("subtitles", True)

    for i in range(output_count):
        sid = assign[i]
        script = scripts[sid - 1]
        hook = hooks[i] if i < len(hooks) else hooks[0]
        target = tts_data[sid]["dur"]
        label = f"video_{i+1:02d}"

        print(f"\n  Video {i+1}: Script {sid}, target={target:.2f}s")

        # Select clips: feature first (shuffled), then display (shuffled)
        fp = feat_clips.copy()
        random.shuffle(fp)
        dp = disp_clips.copy()
        random.shuffle(dp)

        selected = []
        clip_speeds = []
        acc = 0.0
        feat_target = target * feature_ratio

        for c in fp:
            if acc >= feat_target:
                break
            selected.append(c)
            clip_speeds.append(c["speed"])
            acc += c["sped_dur"]

        for c in dp:
            if acc >= target:
                break
            selected.append(c)
            clip_speeds.append(c["speed"])
            acc += c["sped_dur"]

        # Pad if short: pull from combined pool
        pool = feat_clips + disp_clips
        random.shuffle(pool)
        idx = 0
        while acc < target and idx < len(pool):
            c = pool[idx]
            if c not in selected:
                selected.append(c)
                clip_speeds.append(c["speed"])
                acc += c["sped_dur"]
            idx += 1

        # Trim last clip if overshoot
        if acc > target and selected:
            overflow = acc - target
            last = selected[-1]
            last["sped_dur"] = max(0.1, last["sped_dur"] - overflow)
            acc = target

        clip_paths = [c["sped_path"] for c in selected]
        fc = sum(1 for s in clip_speeds[:len(fp)] if s)  # approx
        dc_count = len(selected) - min(len(fp), len(selected))
        print(f"    {len(selected)} clips, {acc:.2f}s total")
        print(f"    Clips: {[c['name'] for c in selected]}")

        # Generate BGM
        bgm_path = None
        if use_bgm:
            bgm_path = edit_dir / f"_{label}_bgm.mp3"
            if not bgm_path.exists() or probe_duration(ffprobe, bgm_path) < target - 0.5:
                generate_bgm(bgm_path, target, cfg)
            bgm_providers.append("local-ffmpeg")

        # Generate subtitles
        subs = None
        srt_path = edit_dir / f"_{label}.srt"
        ass_path = edit_dir / f"_{label}.ass"
        if use_subs:
            subs = make_subtitles(script, target)
            write_srt(subs, srt_path)
            write_ass(subs, ass_path)

        # Render final video
        out_path = output_dir / f"{label}_script{sid}.mp4"
        if cfg.get("render_all", False):
            print(f"    Rendering ...")
            render_with_subtitles(cfg, clip_paths, tts_data[sid]["path"],
                                  bgm_path, subs, hook, out_path, target,
                                  label, edit_dir, font_name)
            out_dur = probe_duration(ffprobe, out_path)
            print(f"    OK: {out_path.name} ({out_dur:.2f}s)")
            rendered.append({"file": out_path.name, "duration": round(out_dur, 2),
                              "script_id": sid})

        # Build MLT project JSON
        project = build_project_json(label, f"Campaign {i+1:02d}", script, hook,
                                     tts_data[sid]["path"], bgm_path, subs,
                                     clip_paths, clip_speeds, target, cfg, edit_dir)
        (projects_dir / f"{label}.json").write_text(
            json.dumps(project, indent=2, ensure_ascii=False), encoding="utf-8")
        index["projects"].append({
            "id": label, "name": project["name"],
            "source_video": ", ".join(c["name"] for c in selected),
            "script_id": sid, "status": "rendered" if cfg.get("render_all") else "ready",
            "output": str(out_path),
        })

    # ---- Write index + report ----
    (edit_dir / "projects_index.json").write_text(
        json.dumps(index, indent=2, ensure_ascii=False), encoding="utf-8")

    report = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "case_dir": str(case_dir), "edit_dir": str(edit_dir),
        "output_dir": str(output_dir),
        "source_count": len(feat_clips) + len(disp_clips),
        "feature_count": len(feat_clips), "display_count": len(disp_clips),
        "project_count": output_count,
        "scripts_count": len(scripts),
        "tts_providers": list(set(tts_providers)),
        "bgm_providers": list(set(bgm_providers)) if bgm_providers else [],
        "speed_rules": speed_rules,
        "hook_colors": cfg.get("hook_colors", DEFAULT_HOOK_COLORS),
        "rendered": rendered,
    }
    (edit_dir / "adaptation_report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    print("\n" + "=" * 60)
    print("PIPELINE COMPLETE")
    print(f"  Output: {output_dir}")
    print(f"  Projects: {output_count}")
    print(f"  Rendered: {len(rendered)}")
    print(f"  Edit dir: {edit_dir}")
    print("=" * 60)

    print(json.dumps({
        "status": "ok",
        "edit_dir": str(edit_dir),
        "output_dir": str(output_dir),
        "projects": output_count,
        "rendered": len(rendered),
        "tts_providers": list(set(tts_providers)),
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
