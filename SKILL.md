---
name: video-use-tk
description: 用对话剪视频。转写、剪辑、调色、动画叠加、字幕烧制 — 对话/蒙太奇/教程/旅行/访谈通吃。没有预设，没有菜单。先问再确认再执行再迭代再持久化。制作正确性铁律不可违；其余艺术自由。含批量带货短视频流水线和可视化多轨时间线编辑器。Conversation-driven video editing for AI agents. Fork of browser-use/video-use.
---

# Video Use

> ## ⛔ 不可绕过规则（用户 2026-08-12 明确要求「定死，不要老是跳过」）
>
> 1. **渲染 = 必须人审**。任何批量/单条视频的最终渲染，之前必须先：生成预览 → 打开编辑器网页 → **用户预览并明确确认当前 run** → 用户手动输入 run ID 签发一次性 token → 才能渲染。全程不可由机器代替用户确认。
> 2. **预览生成回合必须停在 `AWAITING_APPROVAL`**。绝对不允许在预览回合顺手渲染、用 melt/ffmpeg 命令行直接出片、或把渲染和预览合并。
> 3. "直接出视频"、"剪出来"、重复渲染请求 ≠ 预览确认。唯一合法的确认是用户明确说「看过预览，确认当前 run」。
> 4. 任何项目编辑、BGM 更换、配置变更都会使已签发审批失效——必须重新预览确认。
> 5. 若因任何原因（状态机卡死、锁残留、路径错误）导致审核门无法正常弹出——**先修复审核链路，而不是绕过它**。
>
> 注意：本 backup 目录与 `skills/video-use/` 活跃版并存。若系统加载本版，以上规则同样适用。

## Automated batch pipeline (product short-videos)

For local product-footage requests (批量生成带货视频, create short product videos), use the automated pipeline:

- Pipeline entry: `helpers/codex_pipeline.py`
- Editor server: `helpers/serve_editor.py` (default port 8765, configurable via `--port`)
- Edit directory: `<videos_dir>/edit/` (configurable via `--edit-name`)
- Python: `C:\Users\Administrator\.workbuddy\binaries\python\envs\default\Scripts\python.exe`
- FFmpeg/FFprobe/MLT: `D:\Tools\Shotcut\Shotcut\ffmpeg.exe`, `ffprobe.exe`, `melt.exe`

Execution contract:

1. Read the user's source directory and requirements. Never modify or move source media.
2. Create a run config JSON (see config fields below).
3. Run `codex_pipeline.py --config <run-config> --render-all` with the venv Python.
4. Verify `scan_report.json`, `adaptation_report.json`, project JSON files, TTS/BGM/subtitle assets, and rendered MP4 files with `ffprobe`.
5. Start the editor when requested: `serve_editor.py --dir "<videos_dir>" [--edit-name edit] [--port 8765] [--melt "<path>"]`.
6. Report the editor URL, provider choices, verification results, and absolute final output paths.

### Config JSON fields

| Field | Default | Description |
|------|---------|-------------|
| `case_dir` | *(required)* | Source root directory. Never modified. |
| `feature_dir` | `"功能展示"` | Subdir under `case_dir` for feature/demo clips. Placed first in output. |
| `display_dir` | `"纯展示"` | Subdir under `case_dir` for pure display clips. Placed after feature clips, randomly shuffled. |
| `edit_name` | `"edit"` | Edit output subdir under `case_dir`. |
| `ffmpeg` / `ffprobe` | system PATH | Paths to ffmpeg and ffprobe binaries. |
| `output_count` | `len(scripts)` | Number of output videos to generate. |
| `scripts_file` | `"口播文案.txt"` | Text file under `case_dir`; sections separated by `---` or blank lines. Alt: `scripts: [...]` list. |
| `hooks_file` | `"钩子.txt"` | Text file under `case_dir`; one hook per line. Alt: `hooks: [...]` list. |
| `tts_provider` | `"edge-tts"` | TTS engine: `"edge-tts"` or `"windows-sapi"`. |
| `tts_voice` | `"en-US-AriaNeural"` | Edge-TTS voice name. |
| `tts_rate` | `"+30%"` | TTS speech rate. TTS plays at natural rate — NOT speed-adjusted. |
| `bgm_provider` | `"local-ffmpeg"` | BGM engine (only `local-ffmpeg` supported). Set to `null` to skip BGM. |
| `bgm_volume` | `0.16` | BGM volume in final mix. |
| `speed_rules` | see below | List of `{"max_dur": N, "factor": M}` — clips with original duration ≤ N seconds get sped up M×. |
| `hook_colors` | 6 colors | List of ffmpeg color names for cycling: `["red","yellow","lime","cyan","magenta","orange"]`. |
| `hook_color_interval` | `0.35` | Seconds per color in the cycle. |
| `hook_duration` | `5.0` | Seconds to show the hook overlay (from start of video). |
| `hook_fontsize` | `60` | Font size for hook text in drawtext. |
| `font_path` | `"C:/Windows/Fonts/arialbd.ttf"` | Font file path. Copied to edit dir; relative path used in ffmpeg to avoid Windows `:` path issues. |
| `feature_ratio` | `0.5` | Fraction of target duration filled by feature clips before display clips start. |
| `out_fps` | `30` | Output frame rate. |
| `out_crf` | `20` | Output CRF (quality). |
| `subtitles` | `true` | Generate SRT/ASS subtitle files and burn PNG cards into final render. |
| `render_all` | `false` | Set `true` (or pass `--render-all`) to render final MP4s. |

**Default speed rules:**

| Original duration | Speed factor |
|-------------------|-------------|
| ≤ 15s | 2× |
| 15–30s | 4× |
| 30–45s | 6× |
| 45–60s | 8× |
| > 60s | 10× |

**Key behaviors:**

- **TTS duration drives video length.** The video is trimmed/concatenated to match actual TTS audio duration. TTS audio plays at natural rate (no speed change to audio). Only video clips are speed-adjusted.
- **Feature clips first, display clips after.** Feature clips are randomly shuffled and placed at the start; display clips are randomly shuffled and placed after. If clips don't fill TTS duration, the pipeline pulls from a combined pool to pad.
- **Random script assignment.** All scripts are used at least once across the output videos; any remaining slots are randomly filled. Each output video maps to exactly one script.
- **Hook color cycling.** The hook text cycles through `hook_colors` every `hook_color_interval` seconds for the first `hook_duration` seconds. Uses ffmpeg `drawtext` with `enable` expressions and `mod()` for cycling. Font is copied to the edit directory and referenced by relative path to avoid Windows drive-letter `:` conflicts in ffmpeg filter syntax.
- **Subtitle overlay.** If `subtitles: true`, phrases are split on sentence boundaries, weighted by word count, timed against TTS duration, and burned as PNG cards in the lower safe area (88% height).

Default low-cost providers:

- English voice: `edge-tts` (`en-US-AriaNeural`), with Windows SAPI fallback.
- Background music: local FFmpeg synthesis; use a paid/API provider only when the user explicitly requests it.
- Subtitles: generated from the approved English copy, timed against actual TTS duration, stored as SRT/ASS and included in project tracks.
- Video hook: every project includes a permanent `video_hook` track with color cycling. Shown for the first `hook_duration` seconds, bottom-centered, 6-color cycle. Text/font/size/colors/interval remain editable in the web editor.
- Voice subtitles: generated captions default to the lower safe area centered near 88% frame height. They support direct drag-to-position, corner resize, and text/style editing; moving or resizing one generated caption applies the position or size to all captions in that project.

## Short-video standard (required for batch product videos)

### Isolation and defaults

- Unless the user requests another specification, scan every source MP4, infer the product from the footage and filenames, and create five vertical `1080x1920`, `30 fps`, roughly `15 s` projects.
- Use the available source clips across the five projects. A project may contain multiple sequential source clips; preview playback and the playhead must continue across every clip boundary.
- Generate product-specific English copy, English narration, English captions, and light background music. Prefer `edge-tts`, then Windows SAPI; prefer local FFmpeg synthesis for BGM. Provider choice must remain configurable.

### Required editor experience

- Dark glassmorphism UI: cool translucent surfaces, coral as the main action accent, restrained teal/green status colors, backdrop blur with an opaque fallback, strong text contrast, minimal chrome, responsive layout.
- Fixed media/effects library and compact project cards. Expanding a card shows the complete vertical preview, a visible preview progress bar, and the full multi-track timeline without clipping the controls.
- Timeline toolbar: `+ 增加轨道`, `T+ 添加文字`, `全片段字幕`, original/project playback, single render, save, and zoom.
- Manual text is editable after creation: text content, font family, font size, color, alignment, weight/italic, outline, shadow, background, opacity, position, and scale. Preview and final render use the same values.
- Every new project includes a permanent `video_hook` track. Generate a concise product-specific English hook, show it from about `0.0–3.4 s`, default to the upper safe area centered near `20%` frame height. Remains editable and draggable/resizable.
- `全片段字幕` covers the complete output timeline. Default captions to the lower safe area centered near `88%` frame height. Every caption remains editable, draggable, and resizable in the preview; moving or resizing one generated caption applies that position or size to the project's full generated-caption set.
- Timeline playhead, preview media selection, text overlays, and captions remain synchronized across clip boundaries.

### Required render flow

- Rendering exposes an output-folder dialog. Supports a native folder picker when available, a manual absolute path fallback, and a default-enabled "render to this folder without asking again" option.
- Resolves and displays the actual output directory before rendering. Never silently writes beside source media.
- Rejects placeholder overlays such as `New text`, `Sample text`, or test labels before final rendering.
- A render is successful only after the MP4 exists, has video and audio streams, matches the expected vertical geometry and duration, and sampled frames confirm the hook and lower captions are burned into the picture.

## Principle

1. **LLM reasons from raw transcript + on-demand visuals.** The only derived artifact that earns its keep is a packed phrase-level transcript (`takes_packed.md`). Everything else — filler tagging, retake detection, shot classification, emphasis scoring — you derive at decision time.
2. **Audio is primary, visuals follow.** Cut candidates come from speech boundaries and silence gaps. Drill into visuals only at decision points.
3. **Ask → confirm → execute → iterate → persist.** Never touch the cut until the user has confirmed the strategy in plain English.
4. **Generalize.** Do not assume what kind of video this is. Look at the material, ask the user, then edit.
5. **Artistic freedom is the default.** Every specific value, preset, font, color, duration, pitch structure, and technique in this document is a *worked example* from one proven video — not a mandate. Read them to understand what's possible and why each worked. Then make your own taste calls based on what the material actually is and what the user actually wants. **The only things you MUST do are in the Hard Rules section below.** Everything else is yours.
6. **Invent freely.** If the material calls for a technique not described here — split-screen, picture-in-picture, lower-third identity cards, reaction cuts, speed ramps, freeze frames, crossfades, match cuts, L-cuts, J-cuts, speed ramps over breath, whatever — build it. The helpers are ffmpeg and PIL. They can do anything the format supports. Do not wait for permission.
7. **Verify your own output before showing it to the user.** If you wouldn't ship it, don't present it.

## Hard Rules (production correctness — non-negotiable)

These are the things where deviation produces silent failures or broken output. They are not taste, they are correctness. Memorize them.

1. **Subtitles are applied LAST in the filter chain**, after every overlay. Otherwise overlays hide captions. Silent failure.
2. **Per-segment extract → lossless `-c copy` concat**, not single-pass filtergraph. Otherwise you double-encode every segment when overlays are added.
3. **30ms audio fades at every segment boundary** (`afade=t=in:st=0:d=0.03,afade=t=out:st={dur-0.03}:d=0.03`). Otherwise audible pops at every cut.
4. **Overlays use `setpts=PTS-STARTPTS+T/TB`** to shift the overlay's frame 0 to its window start. Otherwise you see the middle of the animation during the overlay window.
5. **Master SRT uses output-timeline offsets**: `output_time = word.start - segment_start + segment_offset`. Otherwise captions misalign after segment concat.
6. **Never cut inside a word.** Snap every cut edge to a word boundary from the Scribe transcript.
7. **Pad every cut edge.** Working window: 30–200ms. Scribe timestamps drift 50–100ms — padding absorbs the drift. Tighter for fast-paced, looser for cinematic.
8. **Word-level verbatim ASR only.** Never SRT/phrase mode (loses sub-second gap data). Never normalized fillers (loses editorial signal).
9. **Cache transcripts per source.** Never re-transcribe unless the source file itself changed.
10. **Parallel sub-agents for multiple animations.** Never sequential. Spawn N at once via the `Agent` tool; total wall time ≈ slowest one.
11. **Strategy confirmation before execution.** Never touch the cut until the user has approved the plain-English plan.
12. **All session outputs in `<videos_dir>/edit/`.** Never write inside the `video-use/` project directory.

Everything else in this document is a worked example. Deviate whenever the material calls for it.

## Directory layout

The skill lives in `video-use/`. User footage lives wherever they put it. All session outputs go into `<videos_dir>/edit/`.

```
<videos_dir>/
├── <source files, untouched>
└── edit/
    ├── project.md               ← memory; appended every session
    ├── takes_packed.md          ← phrase-level transcripts, the LLM's primary reading view
    ├── edl.json                 ← cut decisions
    ├── transcripts/<name>.json  ← cached raw Scribe JSON
    ├── animations/slot_<id>/    ← per-animation source + render + reasoning
    ├── clips_graded/            ← per-segment extracts with grade + fades
    ├── master.srt               ← output-timeline subtitles
    ├── downloads/               ← yt-dlp outputs
    ├── verify/                  ← debug frames / timeline PNGs / interactive_editor.html
    ├── projects/<id>.json       ← MLT editor project files (one per source video)
    ├── projects_index.json      ← MLT project index
    ├── preview.mp4
    └── final.mp4
```

## Setup

First-time install lives in `install.md` (clone, deps, ffmpeg, skill registration, API key). Don't re-run it every session; on cold start just verify:

- `ELEVENLABS_API_KEY` resolves — either in the environment or in `.env` at the video-use repo root. If missing, ask the user to paste one and write it to `.env` (never to the user's `<videos_dir>`).
- `ffmpeg` + `ffprobe` on PATH.
- Python deps installed (`uv sync` or `pip install -e .` inside the repo).
- Node.js + npm available if the session needs HyperFrames or Remotion slots. HyperFrames currently requires Node.js 22+.
- `yt-dlp`, HyperFrames, Remotion, Manim installed only on first use.
- **Shotcut** (optional, Windows) — provides `melt.exe` for the MLT batch editor. Download portable from https://shotcut.org/download/. Only needed when the user wants the visual timeline editor or MLT-based rendering.
- First-use animation setup happens inside the slot directory, never at the video-use repo root. HyperFrames can be invoked with `npx --yes hyperframes ...`; Remotion can be scaffolded with `npx create-video@latest` or installed as a project-local dependency before using its `remotion render` command.
- This skill vendors `skills/manim-video/`. Read its SKILL.md when building a Manim slot.

Helpers (`helpers/transcribe.py`, `helpers/render.py`, etc.) live alongside this SKILL.md. Resolve their paths relative to the directory containing this file — the skill is typically symlinked at `~/.claude/skills/video-use/` or `~/.codex/skills/video-use/`.

## Helpers

- **`transcribe.py <video>`** — single-file Scribe call. `--num-speakers N` optional. Cached.
- **`transcribe_batch.py <videos_dir>`** — 4-worker parallel transcription. Use for multi-take.
- **`pack_transcripts.py --edit-dir <dir>`** — `transcripts/*.json` → `takes_packed.md` (phrase-level, break on silence ≥ 0.5s).
- **`timeline_view.py <video> <start> <end>`** — filmstrip + waveform PNG. On-demand visual drill-down. **Not a scan tool** — use it at decision points, not constantly.
- **`render.py <edl.json> -o <out>`** — per-segment extract → concat → overlays (PTS-shifted) → subtitles LAST. `--preview` for 720p fast. `--build-subtitles` to generate master.srt inline.
- **`grade.py <in> -o <out>`** — ffmpeg filter chain grade. Presets + `--filter '<raw>'` for custom.
- **`serve_editor.py --dir <videos_dir> [--edit-name edit] [--port 8765] [--melt "<path>"]`** — MLT batch video editor server. Serves a visual multi-track timeline editor (drag, trim, preview, text overlays, video hooks, batch render) at `http://localhost:8765`. Auto-discovers source videos, creates project JSONs with video_hook tracks, renders via `melt.exe`. Supports render-settings API with native folder picker.
- **`mlt_builder.py <project.json>`** — JSON project → MLT XML converter. Supports multi-track video, audio (voice/BGM), subtitles with x/y positioning, video_hook tracks, text overlays, transitions, CSS color conversion, timeline-aligned subtitle offsets, and XML element ordering for Shotcut compatibility. Used by `serve_editor.py` internally.
- **`codex_pipeline.py --config <config.json> [--render-all]`** — Fully configurable automated batch pipeline for product short-videos. Scans feature/display source dirs, speed-adjusts clips (configurable rules: ≤15s→2×, 15–30s→4×, etc.), generates TTS voiceover (edge-tts/SAPI, configurable rate), FFmpeg-synthesized BGM, timed subtitles (SRT/ASS/PNG), color-cycling hook overlay (drawtext), creates N configurable 1080×1920 projects, and optionally renders final MP4s. Video length adapts to actual TTS duration; TTS plays at natural rate, only video is sped up. Feature clips placed first, display clips after (random shuffle). Scripts/hooks read from txt files or config list.

For animations, create `<edit>/animations/slot_<id>/` with `Bash` and spawn a sub-agent via the `Agent` tool.

## MLT Batch Editor (visual timeline, Windows)

A web-based multi-track video editor powered by MLT (`melt.exe` from Shotcut). Complements the conversational workflow when the user wants hands-on timeline editing — drag clips, trim in/out points, scrub preview, batch-render multiple videos.

### When to use it

- User asks for a **visual editor** or **timeline editing** ("让我自己调", "拖一下", "可视化编辑")
- **Batch processing** multiple videos with the same structure (e.g., cross-border e-commerce: N product videos, each with voiceover + BGM + subtitles)
- **Multi-track composition** that's easier to do visually than via EDL JSON (picture-in-picture, audio ducking, layered subtitles)
- User wants to **fine-tune** clip in/out points by ear/eye after the agent has done the initial cut

When the user just says "edit this video" without asking for visual control, use the normal conversational EDL workflow. Offer the MLT editor as an option if the task involves multiple videos or the user seems to want hands-on control.

### Prerequisites

- **Shotcut** installed (provides `melt.exe`). Download from https://shotcut.org/download/ — Portable version works. Default path: `D:\Tools\Shotcut\Shotcut\melt.exe`.
- **ffmpeg + ffprobe** on PATH (for duration detection and thumbnails).
- **Python 3.10+** with standard library (no pip deps needed for the server).

### Starting the editor

```bash
python helpers/serve_editor.py --dir "<videos_dir>" [--edit-name edit] [--port 8765] [--melt "<path\\to\\melt.exe>"]
```

On first run, the HTML editor template is auto-copied to `<videos_dir>/edit/verify/interactive_editor.html`. The server prints the URL — open it in a browser.

For convenience, a `.bat` launcher can be created:
```bat
@echo off
cd /d "C:\Users\Administrator\.workbuddy\skills\video-use"
python helpers\serve_editor.py --dir "%~1" --port 8765
```

### Editor features

- **Dark glassmorphism UI**: cool translucent surfaces, coral accent, backdrop blur, strong text contrast
- **Left sidebar**: global media library (search + drag-to-track) + effects library (21 effects in 4 categories)
- **Accordion video list**: each source video is a row; click to expand
- **Expanded view**: preview window (left, 220px) with interactive text overlay layer + timeline tracks (right)
- **Dynamic tracks per video**: defaults (video/video_hook/voice/subtitles/BGM/text_overlays) + user can add/remove/rename custom tracks via `+ 增加轨道` button, 10-color auto-assigned palette
- **Track reorder**: drag the `⋮⋮` handle on a track label to reorder tracks
- **Clip operations**: drag to move, drag left/right edge to trim (bounded by media duration), right-click to delete/copy, drag-drop from media library or external files, magnetic tile collision + 0.25s snap
- **Text overlays**: `T+ 添加文字` creates draggable/resizable text on preview; full style editor (font, size, color, weight, italic, outline, shadow, background, opacity, alignment, position, scale)
- **Video hook track**: auto-generated product-specific English hook text, shown 0–3.4s in upper safe area; editable and draggable/resizable
- **全片段字幕**: generates captions covering the complete output timeline; defaults to lower safe area (88% height); moving/resizing one caption applies to all generated captions
- **🎙️ 生成字幕**: auto-transcribe video audio via faster-whisper, writes subtitle track with timeline alignment
- **Playhead**: click ruler or drag playhead to scrub; video preview follows in real-time (RAF-throttled seeking, HTTP Range 206)
- **Zoom**: 15–120 px/s, time ruler with LABEL_W=90px offset for label column alignment
- **Render settings**: output folder dialog with native Windows folder picker, "render to this folder without asking again" option
- **Batch render**: render all projects via `melt.exe` → H.264/AAC MP4
- **Editable titles/labels**: double-click any video title or track label to edit inline

### Project JSON structure

Each video gets a JSON file in `<edit>/projects/<id>.json`:

```json
{
  "id": "video_name",
  "name": "Video Name",
  "profile": {"width": 1080, "height": 1920, "fps": 30, "sample_rate": 48000},
  "tracks": {
    "video": [{"src": "video.mp4", "in": 0, "out": 15.5, "position": 0}],
    "video_hook": [{"kind": "hook", "text": "Must-Have Gadget!!!", "start": 0, "end": 3.4, "x": 50, "y": 20, "width": 88, "height": 14, "size": 78, "font": "Segoe UI", "weight": 800, "color": "#ffffff", "background": "#00000070", "outline_color": "#000000", "outline_width": 3, "align": "centre", "timeline_aligned": true}],
    "audio_voice": [{"src": "edit/_video_01_tts.mp3", "position": 0, "volume": 1.0}],
    "audio_bgm": [{"src": "edit/_video_01_bgm.mp3", "position": 0, "volume": 0.15}],
    "subtitles": [{"kind": "subtitle", "text": "Hello", "start": 0, "end": 2.5, "x": 50, "y": 88, "width": 88, "height": 12, "size": 52, "font": "Segoe UI", "weight": 800, "color": "#ffffff", "background": "#00000088", "outline_color": "#000000", "outline_width": 3, "align": "centre", "timeline_aligned": true}],
    "text_overlays": [],
    "transitions": []
  }
}
```

Paths are stored **relative** to the serving root (`<videos_dir>`). The server's `_normalize_project_paths()` auto-converts legacy absolute paths on load.

### Integration with conversational workflow

The MLT editor and the EDL workflow can work together:

1. **Agent does initial cut** → produces EDL JSON → user opens MLT editor to fine-tune visually
2. **User does manual edit in MLT editor** → saves project JSON → agent reads it back for rendering
3. **Agent generates TTS/BGM/subtitles** → places them in `<edit>/` → user arranges them on tracks in the MLT editor
4. **Batch render** from the MLT editor produces final MP4s

The project JSON is the bridge — the agent can read/write it programmatically, and the user can edit it visually.

## The process

1. **Inventory.** `ffprobe` every source. `transcribe_batch.py` on the directory. `pack_transcripts.py` to produce `takes_packed.md`. Sample one or two `timeline_view`s for a visual first impression.
2. **Pre-scan for problems.** One pass over `takes_packed.md` to note verbal slips, obvious mis-speaks, or phrasings to avoid. Plain list, feed into the editor brief.
3. **Converse.** Describe what you see in plain English. Ask questions *shaped by the material*. Collect: content type, target length/aspect, aesthetic/brand direction, pacing feel, must-preserve moments, must-cut moments, animation and grade preferences, subtitle needs. Do not use a fixed checklist — the right questions are different every time.
4. **Propose strategy.** 4–8 sentences: shape, take choices, cut direction, animation plan, grade direction, subtitle style, length estimate. **Wait for confirmation.**
5. **Execute.** Produce `edl.json` via the editor sub-agent brief. Drill into `timeline_view` at ambiguous moments. Build animations in parallel sub-agents. Apply grade per-segment. Compose via `render.py`.
6. **Preview.** `render.py --preview`.
7. **Self-eval (before showing the user).** Run `timeline_view` on the **rendered output** (not the sources) at every cut boundary (±1.5s window). Check each image for:
   - Visual discontinuity / flash / jump at the cut
   - Waveform spike at the boundary (audio pop that slipped past the 30ms fade)
   - Subtitle hidden behind an overlay (Rule 1 violation)
   - Overlay misaligned or showing wrong frames (Rule 4 violation)

   Also sample: first 2s, last 2s, and 2–3 mid-points — check grade consistency, subtitle readability, overall coherence. Run `ffprobe` on the output to verify duration matches the EDL expectation.

   If anything fails: fix → re-render → re-eval. **Cap at 3 self-eval passes** — if issues remain after 3, flag them to the user rather than looping forever. Only present the preview once the self-eval passes.
8. **Iterate + persist.** Natural-language feedback, re-plan, re-render. Never re-transcribe. Final render on confirmation. Append to `project.md`.

## Cut craft (techniques)

- **Audio-first.** Candidate cuts from word boundaries and silence gaps.
- **Preserve peaks.** Laughs, punchlines, emphasis beats. Extend past punchlines to include reactions — the laugh IS the beat.
- **Speaker handoffs** benefit from air between utterances. Common values: 400–600ms. Less for fast-paced, more for cinematic. Taste call.
- **Audio events as signals.** `(laughs)`, `(sighs)`, `(applause)` mark beats. Extend past them.
- **Silence gaps are cut candidates.** Silences ≥400ms are usually the cleanest. 150–400ms phrase boundaries are usable with a visual check. <150ms is unsafe (mid-phrase).
- **Example cut padding** (the launch video shipped with this): 50ms before the first kept word, 80ms after the last. Tighter for montage energy, looser for documentary. Stay in the 30–200ms working window (Hard Rule 7).
- **Never reason audio and video independently.** Every cut must work on both tracks.

## The packed transcript (primary reading view)

`pack_transcripts.py` reads all `transcripts/*.json` and produces one markdown file where each take is a list of phrase-level lines, each prefixed with its `[start-end]` time range. Phrases break on any silence ≥ 0.5s OR speaker change. This is the artifact the editor sub-agent reads to pick cuts — it gives word-boundary precision from text alone at 1/10 the tokens of raw JSON.

Example line:
```
## C0103  (duration: 43.0s, 8 phrases)
  [002.52-005.36] S0 Ninety percent of what a web agent does is completely wasted.
  [006.08-006.74] S0 We fixed this.
```

## Editor sub-agent brief (for multi-take selection)

When the task is "pick the best take of each beat across many clips," spawn a dedicated sub-agent with a brief shaped like this. The structure is load-bearing; the pitch-shape example is not.

```
You are editing a <type> video. Pick the best take of each beat and 
assemble them chronologically by beat, not by source clip order.

INPUTS:
  - takes_packed.md (time-annotated phrase-level transcripts of all takes)
  - Product/narrative context: <2 sentences from the user>
  - Speaker(s): <name, role, delivery style note>
  - Expected structure: <pick an archetype or invent one>
  - Verbal slips to avoid: <list from the pre-scan pass>
  - Target runtime: <seconds>

Common structural archetypes (pick, adapt, or invent):
  - Tech launch / demo:   HOOK → PROBLEM → SOLUTION → BENEFIT → EXAMPLE → CTA
  - Tutorial:             INTRO → SETUP → STEPS → GOTCHAS → RECAP
  - Interview:            (QUESTION → ANSWER → FOLLOWUP) repeat
  - Travel / event:       ARRIVAL → HIGHLIGHTS → QUIET MOMENTS → DEPARTURE
  - Documentary:          THESIS → EVIDENCE → COUNTERPOINT → CONCLUSION
  - Music / performance:  INTRO → VERSE → CHORUS → BRIDGE → OUTRO
  - Or invent your own.

RULES:
  - Start/end times must fall on word boundaries from the transcript.
  - Pad cut boundaries (working window 30–200ms).
  - Prefer silences ≥ 400ms as cut targets.
  - Unavoidable slips are kept if no better take exists. Note them in "reason".
  - If over budget, revise: drop a beat or trim tails. Report total and self-correct.

OUTPUT (JSON array, no prose):
  [{"source": "C0103", "start": 2.42, "end": 6.85, "beat": "HOOK",
    "quote": "...", "reason": "..."}, ...]

Return the final EDL and a one-line total runtime check.
```

## Color grade (when requested)

Your job is to **reason about the image**, not apply a preset. Look at a frame (via `timeline_view`), decide what's wrong, adjust one thing, look again.

Mental model is ASC CDL. Per channel: `out = (in * slope + offset) ** power`, then global saturation. `slope` → highlights, `offset` → shadows, `power` → midtones.

**Example filter chains** (`grade.py` has `--list-presets`; use them as starting points or mix your own):

- **`warm_cinematic`** — retro/technical, subtle teal/orange split, desaturated. Shipped in a real launch video. Safe for talking heads.
- **`neutral_punch`** — minimal corrective: contrast bump + gentle S-curve. No hue shifts.
- **`none`** — straight copy. Default when the user hasn't asked.

For anything else — portraiture, nature, product, music video, documentary — invent your own chain. `grade.py --filter '<raw ffmpeg>'` accepts any filter string.

Hard rules: apply **per-segment during extraction** (not post-concat, which re-encodes twice). Never go aggressive without testing skin tones.

## Subtitles (when requested)

Subtitles have three dimensions worth reasoning about: **chunking** (1/2/3/sentence per line), **case** (UPPER/Title/Natural), and **placement** (margin from bottom). The right combo depends on content.

**Worked styles** — pick, adapt, or invent:

**`bold-overlay`** — short-form tech launch, fast-paced social. 2-word chunks, UPPERCASE, break on punctuation, Helvetica 18 Bold, white-on-outline, `MarginV=35`. `render.py` ships with this as `SUB_FORCE_STYLE`.

```
FontName=Helvetica,FontSize=18,Bold=1,
PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BackColour=&H00000000,
BorderStyle=1,Outline=2,Shadow=0,
Alignment=2,MarginV=35
```

**`natural-sentence`** (if you invent this mode) — narrative, documentary, education. 4–7 word chunks, sentence case, break on natural pauses, `MarginV=60–80`, larger font for readability, slightly wider max-width. No shipped force_style — design one if you need it.

Invent a third style if neither fits. Hard rules: subtitles LAST (Rule 1), output-timeline offsets (Rule 5).

## Animations (when requested)

Animations match the content and the brand. **Get the palette, font, and visual language from the conversation** — never assume a default. If the user hasn't told you, propose a palette in the strategy phase and wait for confirmation before building anything.

**Tool options:**

Pick the engine per animation slot. Do not default to Remotion just because the animation is web-adjacent.

- **HyperFrames** — Browser-native HTML/CSS/GSAP video compositions: product UI motion, website-to-video or mockup-to-video captures, kinetic typography, landing-page/storyboard promos, data-driven UI states, transparent WebM overlays, and clips that need deterministic frame capture plus HyperFrames lint/validate/render checks. Best when the animation should be authored and verified like a web composition instead of a React component tree.
- **Remotion** — React/CSS compositions with component state, reusable React primitives, or an existing Remotion brand system. Best when the user specifically asks for React/Remotion or when React composition is the simpler authoring model.
- **Manim** — formal diagrams, state machines, equation derivations, graph morphs. Read `skills/manim-video/SKILL.md` and its references for depth.
- **PIL + PNG sequence + ffmpeg** — simple overlay cards: counters, typewriter text, single bar reveals, progressive draws. Fast to iterate, any aesthetic you want. The launch video used this.

For HyperFrames slots, scaffold the slot inside `edit/animations/slot_<id>/` with `npx --yes hyperframes init . --example blank --non-interactive --skip-skills`, build the HTML composition there, run the HyperFrames checks that fit the slot (`lint`, `validate`, and a draft render when practical), then produce the final overlay video with `npx --yes hyperframes render . -o render.mp4` or `--format webm -o render.webm` when alpha is required. Point the EDL overlay `file` at the actual rendered path.

For Remotion slots, keep the Remotion project isolated inside the same slot directory, scaffold with `npx create-video@latest` or install Remotion locally there, render the composition to `render.mp4` with the project-local `remotion render` command, and verify duration and dimensions with `ffprobe`.

None is mandatory. Invent hybrids if useful (e.g., PIL background with a HyperFrames or Remotion layer on top).

**Duration rules of thumb, context-dependent:**

- **Sync-to-narration explanations.** A viewer needs to parse the content at 1×. Rough floor 3s, typical 5–7s for simple cards, 8–14s for complex diagrams. The launch video shipped at 5–7s per simple card.
- **Beat-synced accents** (music video, fast montage). 0.5–2s is fine — they're visual accents, not information. The "readable at 1×" rule becomes *"recognizable at 1×"*, not *"fully parseable."*
- **Hold the final frame ≥ 1s** before the cut (universal).
- **Over voiceover:** total duration ≥ `narration_length + 1s` (universal).
- **Never parallel-reveal independent elements** — the eye can't track two new things at once. One thing, pause, next thing.

**Animation payoff timing (rule for sync-to-narration):** get the payoff word's timestamp. Start the overlay `reveal_duration` seconds earlier so the landing frame coincides with the spoken payoff word. Without this sync the animation feels disconnected.

**Easing** (universal — never `linear`, it looks robotic):

```python
def ease_out_cubic(t):    return 1 - (1 - t) ** 3
def ease_in_out_cubic(t):
    if t < 0.5: return 4 * t ** 3
    return 1 - (-2 * t + 2) ** 3 / 2
```

`ease_out_cubic` for single reveals (slow landing). `ease_in_out_cubic` for continuous draws.

**Typing text anchor trick:** center on the FULL string's width, not the partial-string width — otherwise text slides left during reveal.

**Example palette** (the launch video — one aesthetic among infinite):
- Background `(10, 10, 10)` near-black
- Accent `#FF5A00` / `(255, 90, 0)` orange
- Labels `(110, 110, 110)` dim gray
- Font: Menlo Bold at `/System/Library/Fonts/Menlo.ttc` (index 1)
- ≤ 2 accent colors, ~40% empty space, minimal chrome
- Result: terminal / retro tech feel

This is one style. If the brand is warm and serif, use that. If it's colorful and playful, use that. If the user handed you a style guide, follow it. If they didn't, propose one and confirm.

**Parallel sub-agent brief** — each animation is one sub-agent spawned via the `Agent` tool. Each prompt is self-contained (sub-agents have no parent context). Include:

1. One-sentence goal: *"Build ONE animation: [spec]. Nothing else."*
2. Absolute output path (`<edit>/animations/slot_<id>/render.mp4`)
3. Exact technical spec: resolution, fps, codec, pix_fmt, CRF, duration
4. Style palette as concrete values (RGB tuples, hex, or reference to a design system)
5. Font path with index
6. Frame-by-frame timeline (what happens when, with easing)
7. Anti-list ("no chrome, no extras, no titles unless specified")
8. Code pattern reference (copy helpers inline, don't import across slots)
9. Deliverable checklist (script, render, verify duration via ffprobe, report)
10. **"Do not ask questions. If anything is ambiguous, pick the most obvious interpretation and proceed."**

One sub-agent = one file (unique filenames, parallel agents don't overwrite each other).

## Output spec

Match the source unless the user asked for something specific. Common targets: `1920×1080@24` cinematic, `1920×1080@30` screen content, `1080×1920@30` vertical social, `3840×2160@24` 4K cinema, `1080×1080@30` square. `render.py` defaults the scale to 1080p from any source; pass `--filter` or edit the extract command for other targets. Worth asking the user which delivery format matters.

## EDL format

```json
{
  "version": 1,
  "sources": {"C0103": "/abs/path/C0103.MP4", "C0108": "/abs/path/C0108.MP4"},
  "ranges": [
    {"source": "C0103", "start": 2.42, "end": 6.85,
     "beat": "HOOK", "quote": "...", "reason": "Cleanest delivery, stops before slip at 38.46."},
    {"source": "C0108", "start": 14.30, "end": 28.90,
     "beat": "SOLUTION", "quote": "...", "reason": "Only take without the false start."}
  ],
  "grade": "warm_cinematic",
  "overlays": [
    {"file": "edit/animations/slot_1/render.mp4", "start_in_output": 0.0, "duration": 5.0}
  ],
  "subtitles": "edit/master.srt",
  "total_duration_s": 87.4
}
```

`grade` is a preset name or raw ffmpeg filter. `overlays` are rendered animation clips. `subtitles` is optional and applied LAST.

## Memory — `project.md`

Append one section per session at `<edit>/project.md`:

```markdown
## Session N — YYYY-MM-DD

**Strategy:** one paragraph describing the approach
**Decisions:** take choices, cuts, grades, animations + why
**Reasoning log:** one-line rationale for non-obvious decisions
**Outstanding:** deferred items
```

On startup, read `project.md` if it exists and summarize the last session in one sentence before asking whether to continue.

## Anti-patterns

Things that consistently fail regardless of style:

- **Hierarchical pre-computed codec formats** with USABILITY / tone tags / shot layers. Over-engineering. Derive from the transcript at decision time.
- **Hand-tuned moment-scoring functions.** The LLM picks better than any heuristic you'll write.
- **Whisper SRT / phrase-level output.** Loses sub-second gap data. Always word-level verbatim.
- **Running Whisper locally on CPU.** Slow and it normalizes fillers. Use hosted Scribe.
- **Burning subtitles into base before compositing overlays.** Overlays hide them. (Hard Rule 1.)
- **Single-pass filtergraph when you have overlays.** Double re-encodes. Use per-segment extract → concat.
- **Linear animation easing.** Looks robotic. Always cubic.
- **Hard audio cuts at segment boundaries.** Audible pops. (Hard Rule 3.)
- **Typing text centered on the partial string.** Text slides left as it grows.
- **Sequential sub-agents for multiple animations.** Always parallel.
- **Editing before confirming the strategy.** Never.
- **Re-transcribing cached sources.** Immutable outputs of immutable inputs.
- **Assuming what kind of video it is.** Look first, ask second, edit last.
