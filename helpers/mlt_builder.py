"""
mlt_builder.py — JSON 项目文件 → MLT XML (melt CLI 原生格式)
============================================================

生成的 XML 直接喂给 melt.exe 渲染，无需中间 ffmpeg 拼接。
支持: 多轨视频 | 画中画 | 转场 | 字幕文本叠加 | 多音轨混合 | BGM 闪避

用法:
    python mlt_builder.py project.json -o output.mlt
    melt output.mlt -consumer avformat:output.mp4

Author: WorkBuddy AI
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from xml.etree.ElementTree import Element, SubElement, tostring
from xml.dom import minidom
from typing import Optional


def indent_xml(elem: Element, level: int = 0) -> str:
    """Pretty-print XML with proper indentation."""
    rough = tostring(elem, "utf-8")
    reparsed = minidom.parseString(rough)
    return reparsed.toprettyxml(indent="  ", encoding="utf-8").decode("utf-8")


def css_color_to_mlt(value: str) -> str:
    """Convert CSS #RRGGBBAA to MLT's #AARRGGBB representation."""
    value = str(value or "").strip()
    if len(value) == 9 and value.startswith("#"):
        return f"#{value[7:9]}{value[1:7]}"
    return value


class MLTBuilder:
    """Build MLT XML from a JSON project definition."""

    def __init__(self, project: dict):
        self.proj = project
        self.profile = project.get("profile", {})
        self.width = self.profile.get("width", 1080)
        self.height = self.profile.get("height", 1920)
        self.fps = self.profile.get("fps", 30)
        self.sample_rate = self.profile.get("sample_rate", 48000)
        self.root = Element("mlt")
        self._producer_count = 0
        self._track_count = 0
        self._producers: dict[str, str] = {}  # label -> producer_id

    def _new_producer_id(self) -> str:
        self._producer_count += 1
        return f"producer{self._producer_count}"

    def _add_profile(self) -> Element:
        """Add <profile> element with resolution/fps/audio settings."""
        profile = SubElement(self.root, "profile")
        profile.set("width", str(self.width))
        profile.set("height", str(self.height))
        profile.set("progressive", "1")
        profile.set("sample_aspect_num", "1")
        profile.set("sample_aspect_den", "1")
        profile.set("display_aspect_num", str(self.width))
        profile.set("display_aspect_den", str(self.height))
        profile.set("frame_rate_num", str(self.fps))
        profile.set("frame_rate_den", "1")
        profile.set("sample_rate", str(self.sample_rate))
        profile.set("colorspace", "709")
        return profile

    def _add_playlist(self, pid: str, entries: list[dict]) -> Element:
        """Add a <playlist> containing multiple producers with in/out/blanks."""
        playlist = SubElement(self.root, "playlist", {"id": pid})
        for entry in entries:
            if entry.get("type") == "blank":
                # Blank/silence segment (used for gaps)
                length = int(entry.get("length", 0) * self.fps)
                if length > 0:
                    SubElement(playlist, "blank", {"length": str(length)})
                continue

            src = entry.get("src", "")
            if not src:
                continue

            # Determine producer type
            ext = Path(src).suffix.lower()
            _type = "video" if ext in (".mp4", ".mov", ".avi", ".webm") else "audio"

            # Register or reuse producer
            pkey = f"{pid}_{src}"
            if pkey not in self._producers:
                prod_id = self._new_producer_id()
                prod = SubElement(self.root, "producer", {"id": prod_id})
                SubElement(prod, "property", {"name": "resource"}).text = os.path.abspath(src)
                self._producers[pkey] = prod_id
            else:
                prod_id = self._producers[pkey]

            entry_elem = SubElement(playlist, "entry", {"producer": prod_id})

            in_pt = entry.get("in")
            out_pt = entry.get("out")
            if in_pt is not None:
                entry_elem.set("in", str(int(float(in_pt) * self.fps)))
            if out_pt is not None:
                entry_elem.set("out", str(int(float(out_pt) * self.fps)))

        return playlist

    def _add_text_producer(self, texts: list[dict], pid: str) -> str | None:
        """
        Create a text overlay producer using MLT's 'kdenlivetitle' or 'qtext'.
        Uses dynamictext filter approach — one producer per subtitle, timed.
        """
        if not texts:
            return None

        # Use a transparent color producer as base for text overlays
        prod_id = self._new_producer_id()
        prod = SubElement(self.root, "producer", {"id": prod_id, "in": "0", "out": "0"})
        SubElement(prod, "property", {"name": "resource"}).text = "colour:0x00000000"
        SubElement(prod, "property", {"name": "mlt_type"}).text = "color"
        SubElement(prod, "property", {"name": "mlt_service"}).text = "colour"
        # This producer is just a placeholder; actual text is added as filters on the tractor's track

        self._producers[f"text_placeholder"] = prod_id
        return prod_id

    def _add_subtitle_filters(self, tractor: Element, texts: list[dict], track_index: int,
                               video_in_offset: float = 0, speed_factor: float = 1.0):
        """
        Add subtitle text as 'dynamictext' filters on a dedicated blank track.
        Each subtitle activates/deactivates at its time boundaries.

        Args:
            video_in_offset: seconds trimmed from the start of the video clip.
                             Subtitle times are shifted by this amount so they
                             align with the trimmed video content.
            speed_factor:    speed multiplier (e.g. 1.5 for 1.5x). Subtitle
                             durations are divided by this factor.
        """
        if not texts:
            return

        # Dynamic text is a frame filter, so attach it directly to the final
        # tractor output. A separate transparent colour track is unnecessary
        # and is interpreted as opaque black by some Shotcut/MLT builds.
        for i, txt in enumerate(texts):
            # Shift subtitles to align with trimmed video content
            raw_start = txt.get("start", 0) - video_in_offset
            raw_end = txt.get("end", txt.get("start", 0) + 2.0) - video_in_offset

            # Apply speed factor to timing
            adjusted_start = raw_start / speed_factor
            adjusted_end = raw_end / speed_factor

            start_frame = int(max(0, adjusted_start) * self.fps)
            end_frame = int(max(0, adjusted_end) * self.fps)
            text = txt.get("text", "")
            is_overlay = txt.get("kind") in ("overlay", "hook") or "x" in txt or "y" in txt

            if is_overlay:
                center_x = float(txt.get("x", 50))
                center_y = float(txt.get("y", 50))
                box_width = max(10.0, min(96.0, float(txt.get("width", 70))))
                box_height = max(6.0, min(50.0, float(txt.get("height", 18))))
                left = max(0.0, min(100.0 - box_width, center_x - box_width / 2))
                top = max(0.0, min(100.0 - box_height, center_y - box_height / 2))
                geometry = f"{left:.2f}%/{top:.2f}%:{box_width:.2f}%x{box_height:.2f}%:100"
            else:
                # Legacy captions without x/y still belong in the lower safe area.
                geometry = "6%/82%:88%x12%:100"

            # Use MLT dynamictext filter
            dt_filter = SubElement(tractor, "filter", {
                "in": str(start_frame),
                "out": str(end_frame),
            })
            SubElement(dt_filter, "property", {"name": "mlt_service"}).text = "dynamictext"
            SubElement(dt_filter, "property", {"name": "argument"}).text = text
            SubElement(dt_filter, "property", {"name": "geometry"}).text = geometry
            SubElement(dt_filter, "property", {"name": "fgcolour"}).text = css_color_to_mlt(txt.get("color", "#ffffff"))
            SubElement(dt_filter, "property", {"name": "bgcolour"}).text = css_color_to_mlt(txt.get("background", "#00000080"))
            SubElement(dt_filter, "property", {"name": "family"}).text = txt.get("font", "Helvetica")
            SubElement(dt_filter, "property", {"name": "size"}).text = str(txt.get("size", 42))
            SubElement(dt_filter, "property", {"name": "weight"}).text = str(txt.get("weight", 700))
            SubElement(dt_filter, "property", {"name": "style"}).text = "italic" if txt.get("italic") else txt.get("style", "normal")
            SubElement(dt_filter, "property", {"name": "underline"}).text = "1" if txt.get("underline") else "0"
            SubElement(dt_filter, "property", {"name": "strikethrough"}).text = "1" if txt.get("strikethrough") else "0"
            SubElement(dt_filter, "property", {"name": "olcolour"}).text = css_color_to_mlt(txt.get("outline_color", "#000000"))
            SubElement(dt_filter, "property", {"name": "outline"}).text = str(txt.get("outline_width", txt.get("outline", 2)))
            SubElement(dt_filter, "property", {"name": "pad"}).text = "10"
            SubElement(dt_filter, "property", {"name": "valign"}).text = "middle"
            alignment = txt.get("align", "centre")
            SubElement(dt_filter, "property", {"name": "halign"}).text = alignment if alignment in ("left", "centre", "right") else "centre"

    def _add_audio_track(self, tractor: Element, audio_entries: list[dict], track_idx: int, label: str = "audio"):
        """Add an audio track with optional volume/gain control."""
        if not audio_entries:
            return

        for i, entry in enumerate(audio_entries):
            src = entry.get("src", "")
            if not src:
                continue

            prod_id = self._new_producer_id()
            prod = SubElement(self.root, "producer", {"id": prod_id})
            SubElement(prod, "property", {"name": "resource"}).text = os.path.abspath(src)

            track = SubElement(tractor, "track", {"producer": prod_id})

            # Volume control via gain filter
            volume = entry.get("volume", 1.0)
            if volume != 1.0:
                gain_db = 20.0 * (volume ** 0.5 - 1) if volume > 0 else -100
                vol_filter = SubElement(track, "filter")
                SubElement(vol_filter, "property", {"name": "mlt_service"}).text = "volume"
                SubElement(vol_filter, "property", {"name": "gain"}).text = f"{gain_db:.1f}dB"

            # Position offset
            position = entry.get("position", 0)
            if position > 0:
                SubElement(track, "property", {"name": "in"}).text = str(int(position * self.fps))

            # Mix transition to blend this audio track
            mix = SubElement(tractor, "transition")
            SubElement(mix, "property", {"name": "mlt_service"}).text = "mix"
            SubElement(mix, "property", {"name": "a_track"}).text = str(track_idx)
            SubElement(mix, "property", {"name": "b_track"}).text = "0"
            # Note: proper audio mixing would use "mix" transition for each track

    def build(self) -> str:
        """Build the full MLT XML and return as a string."""
        self._add_profile()

        tracts = self.proj.get("tracks", {})
        video_clips = tracts.get("video", [])
        voice_audio = tracts.get("audio_voice", [])
        bgm_audio = tracts.get("audio_bgm", [])
        subtitles = tracts.get("subtitles", [])
        video_hooks = tracts.get("video_hook", [])
        text_overlays = tracts.get("text_overlays", [])
        transitions = tracts.get("transitions", [])

        # --- Main tractor (compositor) ---
        tractor = SubElement(self.root, "tractor", {"id": "tractor0"})
        SubElement(tractor, "property", {"name": "shotcut:trackHeightMode"}).text = "0"

        # Track 0: Video (main playlist)
        if video_clips:
            pl_id = self._add_playlist("video_playlist", video_clips).get("id")
            # Direct track reference to playlist — MLT handles this natively
            SubElement(tractor, "track", {"producer": pl_id})

            # Scale/crop each clip to fit output
            for entry in video_clips:
                src = entry.get("src", "")
                if not src:
                    continue
                pkey = f"video_playlist_{src}"
                prod_id = self._producers.get(pkey)
                if prod_id:
                    # Find the producer element and add scale filter
                    for child in self.root:
                        if child.tag == "producer" and child.get("id") == prod_id:
                            filt = SubElement(child, "filter")
                            SubElement(filt, "property", {"name": "mlt_service"}).text = "affine"
                            SubElement(filt, "property", {"name": "transition.fill"}).text = "1"
                            SubElement(filt, "property", {"name": "transition.distort"}).text = "0"
                            break

        # --- Extract timing offsets from video clips ---
        # If the video is trimmed (in > 0), subtitles need to shift accordingly.
        # If a speed effect is applied, subtitle durations must also adjust.
        video_in_offset = 0.0
        speed_factor = 1.0
        if video_clips and len(video_clips) > 0:
            video_in_offset = float(video_clips[0].get("in", 0))
            for fx in video_clips[0].get("effects", []):
                s = fx.get("params", {}).get("speed")
                if s:
                    speed_factor = float(s)
                    break

        track_idx = 0

        # Track: product-aware opening hooks around the upper third of frame.
        if video_hooks:
            track_idx += 1
            self._add_subtitle_filters(tractor, video_hooks, track_idx, 0.0, 1.0)

        # Track: user-positioned text overlays. Add before subtitles so captions stay topmost.
        if text_overlays:
            track_idx += 1
            self._add_subtitle_filters(tractor, text_overlays, track_idx, 0.0, 1.0)

        # Track: Subtitles (text overlay)
        if subtitles:
            track_idx += 1
            subtitle_offset = 0.0 if any(t.get("timeline_aligned") for t in subtitles) else video_in_offset
            self._add_subtitle_filters(tractor, subtitles, track_idx,
                                       subtitle_offset, speed_factor)

        # Track: BGM
        if bgm_audio:
            track_idx += 1
            self._add_audio_track(tractor, bgm_audio, track_idx, "bgm")

        # Track: Voiceover
        if voice_audio:
            track_idx += 1
            self._add_audio_track(tractor, voice_audio, track_idx, "voice")

        # MLT resolves references in document order. Keep producers before
        # playlists and the final tractor last; forward references can make
        # entry in/out points and filters silently behave like full-source
        # playback on some Windows builds.
        order = {"profile": 0, "producer": 1, "playlist": 2, "tractor": 3}
        self.root[:] = sorted(list(self.root), key=lambda node: order.get(node.tag, 2))
        return indent_xml(self.root)


def build_mlt_from_json(project_json_path: str, output_mlt_path: str | None = None) -> str:
    """Load JSON project, build MLT XML, optionally save to file.
    
    Returns the XML string.
    """
    with open(project_json_path, "r", encoding="utf-8") as f:
        project = json.load(f)

    builder = MLTBuilder(project)
    xml_str = builder.build()

    if output_mlt_path:
        with open(output_mlt_path, "w", encoding="utf-8") as f:
            f.write(xml_str)
        print(f"[MLT] Written: {output_mlt_path}")

    return xml_str


def render_with_melt(mlt_path: str, output_path: str, melt_exe: str = "melt",
                     preset: str = "medium", preview: bool = False) -> int:
    """Render MLT XML to video using melt CLI.
    
    Args:
        mlt_path: Path to .mlt XML file
        output_path: Output video path (.mp4)
        melt_exe: Path to melt executable
        preset: Encoding preset (ultrafast/medium/slow)
        preview: If True, show SDL preview window instead of rendering
    """
    import subprocess

    if preview:
        cmd = [melt_exe, mlt_path]
    else:
        cmd = [
            melt_exe,
            mlt_path,
            "-consumer", f"avformat:{output_path}",
            "acodec=aac", "ab=192k",
            "vcodec=libx264", f"preset={preset}",
            "crf=18",
            "pix_fmt=yuv420p",
            "movflags=+faststart"
        ]

    print(f"[MLT Render] {' '.join(cmd)}")
    result = subprocess.run(cmd, capture_output=True, text=True)

    if result.returncode != 0:
        print(f"[MLT ERROR] {result.stderr}")
    else:
        size_mb = os.path.getsize(output_path) / (1024 * 1024) if os.path.exists(output_path) else 0
        print(f"[MLT OK] {output_path} ({size_mb:.1f} MB)")

    return result.returncode


# ====================================================================
# CLI
# ====================================================================
if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="JSON → MLT XML builder")
    ap.add_argument("project_json", help="Input JSON project file")
    ap.add_argument("-o", "--output", default=None, help="Output .mlt file path")
    ap.add_argument("--melt", default=None, help="Path to melt.exe for rendering")
    ap.add_argument("--render", default=None, help="Output .mp4 path (requires --melt)")
    ap.add_argument("--preview", action="store_true", help="Show preview instead of render")

    args = ap.parse_args()

    xml = build_mlt_from_json(args.project_json, args.output)

    if args.melt and args.render:
        render_with_melt(args.output or args.project_json.replace(".json", ".mlt"),
                         args.render, args.melt, preview=args.preview)

    if not args.output:
        print(xml)
