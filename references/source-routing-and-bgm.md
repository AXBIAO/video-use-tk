# Source routing and BGM contract

This contract is global. Do not rebuild it per task.

## Folder-role confirmation

The provided `case_dir` is the source boundary. Ignore every file below `workbuddy_edit`.

Before preview generation, `preview_batch.py` opens a native Windows dialog with two choices:

1. **Opening footage folder** — supplies the first clip(s) in each project.
2. **Body footage folder** — supplies the later clips in each project.

The dialog shows only relative folders that actually contain video files. It proposes semantic defaults such as `纯展示` for opening and `功能展示` for body, but the user makes the final choice. A model must not click, automate, pre-answer, or bypass this dialog.

The confirmed choice is frozen as `source_plan` in the effective config. Each project stores `source_roles.opening`, `source_roles.body`, and `sources` in opening-then-body order.

## No-reuse invariant

Default allocation is one opening clip plus two body clips per project.

- Every source path is unique across all projects in the batch.
- A file is consumed once inside its assigned cut. It is never looped to fill duration.
- Assignment is randomized within the confirmed opening/body folders. It retries constrained combinations until every project covers the target duration, while preserving global uniqueness.
- If the selected folders lack enough unique files, stop before generation.
- If assigned footage cannot cover the target duration after the fixed speed rule, stop before generation.
- Never pull replacement footage from outside `case_dir` unless the user explicitly changes the source boundary in a new request.

Do not weaken these rules to obtain a requested count. Return `blocked_preflight` with exact required/found counts.

## Meta MusicGen BGM

The default provider is the deployed local Meta MusicGen project:

`C:\Program Files\musicgen-bgm\generate_bgm.py`

Before source-folder prompting, confirm the configured root, generator script, and Python executable exist. Batch generation loads `facebook/musicgen-small` once, generates the required distinct prompts, normalizes each result, and stores it under `<case_dir>\workbuddy_edit\musicgen\<run_id>`.

The default mix volume is `0.5`. Every configured prompt must describe cheerful, light, or gentle easy-listening instrumental music. One preset may use a gentle Studio Ghibli/Hayao Miyazaki-inspired piano-and-strings mood. Reject any prompt containing rock, metal, distorted guitar, or heavy drums. Never synthesize filler noise when generation fails.

Generate at least:

- 1–2 videos: 1 approved track
- 3–5 videos: 2 approved tracks
- 6–11 videos: 3 approved tracks
- 12–23 videos: 4 approved tracks
- 24–47 videos: 5 approved tracks

The generated project must record track ID, relative file, SHA-256, prompt, provider, and model. Preview verification checks that evidence against the frozen `bgm_plan`.

The editor exposes “随机背景音乐” immediately after “添加文字”. It consumes the POST body, generates one new track, sets its volume to `0.5`, and replaces only that project’s `audio_bgm` track. A replacement changes the project digest and invalidates prior approval.

Never use sine generators or noise beds. MusicGen is the only automatic generator.

## Fixed source speed

- Original duration `<=15s`: `1x`
- `>15s` and `<=30s`: `2x`
- `>30s` and `<=60s`: `4x`
- `>60s` and `<=120s`: `8x`
- Continue doubling at each doubled duration boundary.

Trim source ranges when needed to hit the project duration; do not change the assigned speed and do not loop files.
