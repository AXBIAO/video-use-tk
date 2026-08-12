# Preview batch protocol

Use the same route for N >= 1:

```powershell
python "$env:USERPROFILE\.workbuddy\skills\video-use\scripts\video_pipeline.py" preview --config "<absolute-run-config.json>"
```

Run `doctor --json` through the same launcher first and require `status=ok`. For a strictly read-only plan, add `--dry-run`. It validates the author config and MusicGen deployment, reports source-folder counts/default roles and required BGM variants, and returns before any dialog, directory creation, approval mutation, split, server launch, or browser open.

The entrypoint must:

1. Validate the configured local Meta MusicGen deployment.
2. Discover video-containing folders below `case_dir`, excluding `workbuddy_edit`.
3. Show the native opening/body folder dialog and require the user's choice.
4. Randomly assign globally unique sources inside the confirmed role folders, validate fixed-speed usable duration, and freeze role evidence.
5. Load MusicGen once and generate the required number of distinct BGM variants into the managed output root.
6. Freeze the generated `bgm_plan`, resolve config, and compute a SHA-256 config hash.
7. Split the frozen effective config into exactly N files, each containing one project, `video_NN`, total `project_count`, and zero-based `project_index`.
8. Run projects sequentially; add `--fresh` only to project 1 and `--preview` to every project.
9. Never add `--render-all`.
10. Write one log per project under `<case_dir>\workbuddy_edit\run_logs\<run_id>` and stop on the first non-zero exit.
11. Merge once, verify previews, then start the editor server hidden.
12. Reuse a matching local server or select the next free port, and automatically open the exact editor URL.
13. Starting the server records `EDITOR_OPEN`; the editor-page request records `AWAITING_APPROVAL`.

Do not reproduce this loop in shell commands or model reasoning. Do not invoke pipeline scripts by relative path. The stable launcher is the only supported executable surface.

Fresh means generated projects, cache, previews, voice, BGM, subtitles, reports, and old finals are not reused. Stop a running editor before a fresh run. Never delete or write source media or the original `edit` directory.
