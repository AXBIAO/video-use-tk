#!/usr/bin/env python3
"""
Standalone transcription script using faster-whisper.
Called as subprocess by serve_editor.py to avoid loading large models into the server process.

Usage:
    python transcribe.py <video_path> [--model base] [--language en] [--start 0] [--duration 0]

Outputs JSON to stdout: [{"start": 0.0, "end": 2.5, "text": "..."}, ...]
"""
import sys
import os
import json
import argparse
import subprocess
import tempfile

def extract_audio(video_path: str, start: float = 0, duration: float = 0) -> str:
    """Extract audio from video as 16kHz mono WAV using ffmpeg."""
    wav_path = tempfile.mktemp(suffix=".wav")
    cmd = ["ffmpeg", "-y", "-i", video_path]
    if start > 0:
        cmd.extend(["-ss", str(start)])
    if duration > 0:
        cmd.extend(["-t", str(duration)])
    cmd.extend(["-vn", "-acodec", "pcm_s16le", "-ar", "16000", "-ac", "1", wav_path])
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if result.returncode != 0:
        print(f"FFMPEG ERROR: {result.stderr[:500]}", file=sys.stderr)
        # Try with absolute path
        ffmpeg_abs = r"C:\Users\Administrator\AppData\Local\Microsoft\WinGet\Links\ffmpeg.exe"
        if os.path.isfile(ffmpeg_abs):
            cmd[0] = ffmpeg_abs
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
            if result.returncode != 0:
                raise RuntimeError(f"ffmpeg failed: {result.stderr[:500]}")
        else:
            raise RuntimeError(f"ffmpeg not found")
    return wav_path

def transcribe(audio_path: str, model_name: str = "base", language: str = "en") -> list:
    """Run faster-whisper transcription and return segments."""
    from faster_whisper import WhisperModel

    # Use CPU (int8) for compatibility — GPU may not be available
    model = WhisperModel(model_name, device="cpu", compute_type="int8")

    segments, info = model.transcribe(
        audio_path,
        language=language if language else None,
        beam_size=5,
        vad_filter=True,
        vad_parameters=dict(min_silence_duration_ms=500),
    )

    results = []
    for seg in segments:
        results.append({
            "start": round(seg.start, 2),
            "end": round(seg.end, 2),
            "text": seg.text.strip(),
        })
    return results

def main():
    parser = argparse.ArgumentParser(description="Transcribe video audio to subtitles")
    parser.add_argument("video_path", help="Path to video file")
    parser.add_argument("--model", default="base", help="Whisper model (tiny/base/small/medium/large-v3)")
    parser.add_argument("--language", default="en", help="Language code (en/zh/ja/...), empty for auto")
    parser.add_argument("--start", type=float, default=0, help="Start time in seconds")
    parser.add_argument("--duration", type=float, default=0, help="Duration in seconds (0=full)")
    args = parser.parse_args()

    video_path = args.video_path
    if not os.path.isfile(video_path):
        print(json.dumps({"error": f"File not found: {video_path}"}))
        sys.exit(1)

    # Extract audio
    audio_path = extract_audio(video_path, args.start, args.duration)
    try:
        segments = transcribe(audio_path, args.model, args.language)
        # Adjust timestamps if we extracted from a non-zero start
        if args.start > 0:
            for s in segments:
                s["start"] = round(s["start"] + args.start, 2)
                s["end"] = round(s["end"] + args.start, 2)
        print(json.dumps(segments, ensure_ascii=False, indent=2))
    finally:
        if os.path.isfile(audio_path):
            os.unlink(audio_path)

if __name__ == "__main__":
    main()
