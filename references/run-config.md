# Run configuration

The model writes task data. The pipeline owns stable behavior.

## Sources of truth

1. Shipped policy:
   resolved by the stable launcher, normally under `%WORKBUDDY_HOME%\tools\WorkBuddyVideoEditor\config\video_policy.v1.json`
2. User-global machine overrides:
   `%USERPROFILE%\.workbuddy\config\video-use-workbuddy.json`
3. One run config: case folder and project copy only, plus an explicit user-requested duration override when necessary.
4. Resolved snapshot:
   `<case_dir>\workbuddy_edit\run_configs\effective_config*.json`

The resolved snapshot is hashed and frozen. Final rendering reads it instead of later global settings.

Precedence is: allowed run field > user-global override > shipped policy. The hand-written run-config root allowlist is `schema_version`, `case_dir`, `projects`, and optional `target_duration`. Tool paths, port, voice/BGM levels, styles, source assignments, and process gates are rejected from hand-written configs.

`preview_batch.py` adds a confirmed `source_plan`, per-project `source_roles`, and unique `sources` after the native folder-role dialog. Models do not write or confirm those fields.

Run configs are task inputs, not generated media. Write them in the active WorkBuddy workspace or another user-authorized working directory, then pass the absolute path to the stable launcher. Do not create `<case_dir>\workbuddy_edit` manually; the canonical preview entrypoint creates and marks the managed output root before writing generated data.

`edit_name` is a locked invariant: generated data always uses `<case_dir>\workbuddy_edit`. A non-empty directory without `.workbuddy-video-managed` is never cleaned or reused.

Global policy includes tool paths, port, profile, preview size, TTS settings, audio mix, duration bounds, source speed buckets, portrait mode, text styles, and BGM verification thresholds. Do not repeat those fields per task.

## Minimal config

```json
{
  "schema_version": 1,
  "case_dir": "D:\\absolute\\source-folder",
  "projects": [
    {
      "name": "Product Demo 01",
      "script": "General approved narration copy.",
      "hook": "Useful Product Find!!!"
    }
  ]
}
```

Rules:

- Use an absolute `case_dir`.
- Give every project `name`, `script`, and `hook`.
- Omit `sources`, `source_roles`, and `source_plan`; the confirmed planner owns them.
- Match the exact video count requested.
- Use general copy when the user allows it. Shot-by-shot matching is optional, factual claims are not.
- Use `target_duration` only when the user explicitly requests a value within the global 10–20 second range.
- **本素材池经验（2026-08-12）**：即使全局 policy 默认 target_duration=15，也要在 run config 显式写 `"target_duration": 20`——planner 只按该值保证素材组合时长，默认 15 会让组合 ~16s 就放行，而 TTS 实测 16.5-17.8s 会超（报 `unique source footage provides Xs ... but Ys is required`）。用户要求 10~21s 时，20 在其范围内且是全局上限，合法。
- Never add `fresh`, `render_all`, `skip_confirm`, approval fields, or `source_plan.confirmed`. They are process controls.

The reusable `workbuddy_config.json` is a blank task template. Never store a real case path in it.
