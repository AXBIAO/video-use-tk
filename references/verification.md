# Verification contract

Do not claim success from file existence alone.

## Preview gate

For every requested project verify:

- One project JSON with the expected ID and non-empty `video`, `video_hook`, `audio_voice`, `audio_bgm`, and `subtitles` tracks.
- Hook duration equals project duration.
- Captions are sequential, non-overlapping, and inside the project duration.
- Text verification at preview stage uses project JSON/editor overlay properties. Do not OCR the text-free preview MP4.
- Preview is H.264/AAC, 540x960, 30 fps, has video + audio, and is 10–20 seconds unless the user set a valid override.
- Adapted source cut has no audio stream.
- Voice volume equals the resolved config; default BGM volume is exactly `0.5`; preview mixing does not normalize either track downward.
- BGM peak is between the resolved minimum and maximum; preview mean is above its resolved minimum.
- `source_count` and effective provider evidence are truthful.
- Every project contains confirmed `source_roles`; `sources` is opening then body.
- Every source path appears exactly once across the batch, and opening/body paths stay inside their confirmed folders.
- `source_plan.allocation_mode` is `random_no_reuse`; repeated runs may produce different valid combinations.
- No final MP4 was generated before approval.
- The SHA-256 source manifest, including the original `edit` directory, is unchanged. `workbuddy_edit` is excluded because it is the managed output root.

## BGM diversity

Minimum distinct variants:

- 1–2 videos: 1
- 3–5 videos: 2
- 6–11 videos: 3
- 12–23 videos: 4
- 24–47 videos: 5

Formula for larger batches: `N <= 2 ? 1 : 2 + floor(log2(N / 3))`.

Verify MusicGen track IDs, frozen plan files/hashes, distinct prompts, and exact `meta-musicgen:<track_id>` provider evidence. Do not infer diversity only from output filenames.

## Render completion

After explicit preview approval:

- The one-time approval token matched the current run/config/project digest and was atomically consumed before rendering.
- Melt must exit with code 0 and each expected output must exist with non-zero size.
- When FFmpeg exposes `h264_nvenc`, use it and render up to three projects concurrently; otherwise use `libx264`. If one GPU encode fails, retry that project once on CPU and record `gpu_fallback=true`.
- Return paths and `user_review_required=true`.
- Do not run post-render ffprobe, OCR, frame, text, loudness, provider, or source-manifest inspection. The user performs final review.

Keep preview verification evidence under `workbuddy_edit`; report render completion without claiming visual/audio quality.
