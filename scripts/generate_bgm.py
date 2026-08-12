"""Local MusicGen BGM generator for video-use-tk.

Call from video pipeline or directly:
  python scripts/generate_bgm.py --prompt "cheerful piano" --duration 15 --output bgm.mp3
"""
import argparse
import sys
from pathlib import Path

import torch
from audiocraft.models import MusicGen
from audiocraft.data.audio import audio_write


def generate(prompt: str, duration: float, output: Path) -> Path:
    model = MusicGen.get_pretrained("facebook/musicgen-small")
    model.set_generation_params(duration=duration)
    wav = model.generate([prompt], progress=True)[0]
    audio_write(str(output.with_suffix("")), wav.cpu(), model.sampling_rate, format="mp3")
    # audio_write appends .mp3 automatically, find the actual output
    result = output.with_suffix(".mp3")
    if not result.exists():
        # audio_write may use a different naming
        result = output.parent / f"{output.stem}.mp3"
    return result


def main():
    parser = argparse.ArgumentParser(description="Generate BGM with MusicGen")
    parser.add_argument("--prompt", required=True, help="Music description (e.g. 'cheerful light piano')")
    parser.add_argument("--duration", type=float, default=15.0, help="Duration in seconds")
    parser.add_argument("--output", required=True, help="Output file path (.mp3)")
    args = parser.parse_args()

    print(f"[MusicGen] Generating: {args.prompt} ({args.duration:.0f}s)")
    output = generate(args.prompt, args.duration, Path(args.output))
    print(f"[MusicGen] Done: {output}")


if __name__ == "__main__":
    main()
