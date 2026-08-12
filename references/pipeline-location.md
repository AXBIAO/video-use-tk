# Pipeline location contract

The model never searches for `WorkBuddyVideoEditor` in project history or dated workspaces.

Use the skill launcher for every route:

```powershell
python "$env:USERPROFILE\.workbuddy\skills\video-use\scripts\video_pipeline.py" doctor --json
```

Normal installation root:

`%WORKBUDDY_HOME%\tools\WorkBuddyVideoEditor`

When `WORKBUDDY_HOME` is unset, use `%USERPROFILE%\.workbuddy`.

Resolution is deterministic:

1. `WORKBUDDY_VIDEO_PIPELINE`, when explicitly set. An invalid value fails closed.
2. `%WORKBUDDY_HOME%\tools\WorkBuddyVideoEditor`.
3. `pipeline_dir` in `%WORKBUDDY_HOME%\config\video-use-workbuddy.json`, for migration compatibility.
4. A bundled skill runtime, when present.

Every candidate must contain all required preview, approval, render, server, policy, editor-template, and BGM-manifest files. Zero valid candidates is `blocked_preflight`. Never select by date, modification time, recursive search order, or partial filename match.

`doctor` proves only that the stable code and interpreter can be located. It does not prove that a specific preview or final render succeeded.
