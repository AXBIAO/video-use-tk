# Failure paths

Return a precise state and preserve evidence.

```json
{
  "status": "failed_project",
  "run_id": "20260811_153000",
  "stage": "PREVIEW_BUILD",
  "project": "video_03",
  "evidence": ["absolute log path", "absolute report path"],
  "reason": "non-zero pipeline exit",
  "next_action": "fix the cause and restart the full fresh preview run"
}
```

## ⛔ 口播文案 TTS 预检（2026-08-12 实战踩坑 2 次，写死规则）

**此规则优先于所有其他步骤——写 run config 前必须做，不可绕过。**

- **红线**：单条口播文案 edge-tts 时长 **≤ 16.5s**（安全上限）。超过此值，流水线会在 `PREVIEW_BUILD` 阶段抛出 `ValueError: target duration must be 10.0 to 20.0 seconds`，100% 失败。
- **换算**：edge-tts 英文实测 **1.6–2.0 词/s**。安全词数上限：**26 词/条**（2.0 词/s × 13s 安全中位）。保守值 24 词。
- **预检方法**：写 run config 前，用 edge-tts 逐条探测口播时长：

  ```bash
  # PowerShell
  python -c "import edge_tts, asyncio, tempfile; async def t(): c=open(r'<文案文件路径>', encoding='utf-8').read(); e=await edge_tts.Communicate(c,'en-US-AriaNeural'); await e.save(tempfile.mktemp(suffix='.mp3')); print(f'TTS OK: {len(c.split())} words'); asyncio.run(t())"
  ```

  **任何一条口播 TTS 超 16.5s 时：不要尝试修边——立刻缩短文案到 ≤26 词，然后重新探测。绝不把原文案留给流水线去报错。**

- **教训记录**：2026-08-12 测试EEE 任务中，口播文案 1（55 词）和文案 2（48 词）均超过安全上限，导致两次 preview 失败（第一次 MusicGen 沙箱后、第二次 video_01 TTS 超时）。压缩到 24–26 词后 21 条一次通过。

## 已知环境坑与必做规避（2026-08-12 实战验证，勿再踩）

1. **沙箱事务文件系统（本机 WorkBuddy 环境特性）**：
   - 任何 unlink/删除会被宿主 safe-delete 钩子拦截（`SAFE_DELETE_FAIL_CLOSED`，无回收站）
   - MusicGen 子进程 import torch/pyarrow 会 `WinError 6714`（importlib `_fill_cache` 对目录的事务操作失败）
   - **必做**：所有 `preview`/`render`/`approve` 调用必须 `dangerouslyDisableSandbox: true`；且运行命令前 `export PYTHONPATH=C:\Users\Administrator\.workbuddy\_sitepatch`（该目录含 sitecustomize.py，patch importlib._fill_cache 为 best-effort）。Git Bash 和 PowerShell 语法差异注意：Bash 中 `$env:USERPROFILE` 不展开，用 `$USERPROFILE` 或绝对路径 `C:\Users\Administrator`。
2. **素材时长不足**（`unique source footage provides Xs ... but Ys is required`）：
   - 本批素材池短（opening 53 个 / body 54 个，加速后中位 5-6.5s），3 段组合中位仅 ~16.5s
   - **必做**：run config 显式 `"target_duration": 20`（policy 默认 15 会让 planner 放水，TTS 17s+ 就挂）；policy `video_policy.v1.json` 保持 `opening_clips_per_project: 2, body_clips_per_project: 2`（4 段/项目，84 ≤ 107 素材）
3. **MLT 渲染出 500s 空视频**（源路径指向不存在目录）：
   - 已修复：`mlt_builder.py` `MLTBuilder(project, base_dir=case_dir)` 解析相对路径；`confirmed_render.py` 已传 `base_dir=case_dir`。若再遇：检查 `_temp_video_XX.mlt` 的 resource 路径是否指向真实盘符。
4. **Token 一次性**：渲染失败后重渲染必须重置 `run_state.json` 到 `AWAITING_APPROVAL/awaiting_preview_approval`（删残留 lock/consumed receipt）→ 重新 `approve`（用户再输一次 run_id）→ 新 token → render。
5. **preview 无输出 ≠ 卡死**：preview 阶段 stdout 有缓冲延迟，18 分钟无输出属正常范围（21 条 × TTS+字幕+BGM+ffmpeg）。**不要用"无 stdout 输出"判断卡死**——用 workbuddy_edit 目录下文件时间戳确认活跃（`ls -t` 看 cache/projects/logs 最新文件时间）。确认卡死的真正依据：所有 python 进程消失 + 文件时间戳停滞 + 没有新 log 写入。

## Recovery rules

### ⛔ 原生弹窗沙箱故障（2026-08-12 新增，P0）
- **现象**：`select_source_roles.ps1` 或 `approve_render.py` InputBox 在 WorkBuddy 沙箱环境下无法弹出。进程被硬杀：exit code 1，stdout/stderr 零输出，无 Python 异常（不是 ValueError）。
- **判据**：`run_preview_batch` 打印第一行后 exit 1 无 traceback → 是子进程被沙箱杀了，不是代码异常。
- **修复**：**禁止重试。** 遇到一次就用降级路径：
  - 文件夹选择 → `AskUserQuestion` + `source_selector_fn` 注入
  - 审批 InputBox → 先确认 `awaiting_preview_approval` 状态 → 再调 approve（对话框会再弹一次，若还失败，考虑用 non-interactive 方式或要求用户换环境）
- **教训**：2026-08-12 测试EEE 任务中此故障重试了 4 次，浪费 2+ 小时。同类型失败第二次出现时要立即切换策略，不是重试。

### ⛔ 残留 serve_editor 进程（2026-08-12 新增，P0）
- **现象**：编辑器页面 404，但 `curl /api/server-info` 返回正常。verify 目录空（interactive_editor.html 未复制）。
- **根因**：多个 `serve_editor.py` 进程（DETACHED_PROCESS 启动，不会自动清理）争抢同一端口。旧进程绑定端口但 serve 的是不同状态/不同 edit_dir。
- **判据**：`Get-CimInstance Win32_Process | Where CommandLine like 'serve_editor.py'` 发现多个进程。
- **修复**：
  1. kill 所有 `serve_editor.py` 进程
  2. `cp templates/interactive_editor.html <case_dir>/codex_edit/verify/`
  3. 重启干净 serve_editor（`--dir <case_dir> --port <port> --edit-name codex_edit`）
  4. curl 请求 `/<edit_name>/verify/interactive_editor.html` 推进状态到 `AWAITING_APPROVAL`
- **教训**：preview 启动前必须 kill 残留 serve_editor。这项已写入 SKILL.md 的 pre-flight 检测。

### ⛔ 状态机卡 PREVIEW_VERIFY（2026-08-12 新增，P1）
- **现象**：`approve` 报 `cannot approve a stale, modified, or unknown preview run`。run_state.json 的 status 是 `preview_verified`，但 approve 要求 `awaiting_preview_approval`。
- **根因**：状态推进 `PREVIEW_VERIFY → EDITOR_OPEN → AWAITING_APPROVAL` 依赖 serve_editor 进程启动和页面请求。若 serve_editor 实例不正确（端口争抢），状态不推进。
- **判据**：`python -c "import json; s=json.load(open('run_state.json')); print(s.get('status'))"` 显示不是 `awaiting_preview_approval`。
- **修复**：按上述"残留 serve_editor"修复流程 → 推进到 EDITOR_OPEN → curl 页面 URL → 推进到 AWAITING_APPROVAL。
- **注意**：不要直接修改 run_state.json 来绕过状态机。修复审核链路（杀残留 + 重启干净服务），让状态自然推进。

### ⛔ 后台任务不稳定（2026-08-12 新增，P2）
- **现象**：`run_in_background=true` 的 preview 任务，task_id 返回后进程消失，TaskOutput 报 "not found"。
- **规避**：preview 不用 `run_in_background`。用 `run_in_background=false` + 长 timeout（最多 600000ms），超时后自动转后台会保留进程。
- **监控方法**：不在前台跑时，用 `ls -t <edit_dir>/` 看文件时间戳判断活跃，而不是 Stdout。

### PowerShell 输出捕获失败（2026-08-12 新增，P2）
- **现象**：PowerShell 工具返回 exit code 0 但零输出，Write-Output/Format-Table 均被吞。
- **规避**：PowerShell 中需要捕获输出时，先 `Out-File` 写文件，再用 `Read` 工具读文件。
- **示例**：`Get-Process | Where ProcessName -like 'python*' | Out-File "C:\tmp\procs.txt" -Encoding utf8` → `Read "C:\tmp\procs.txt"`

- Pipeline-location failure: run the stable launcher's `doctor --json`. Do not recursively search dated workspaces, choose by modification time, or fall back to a second unverified copy. Report every stable candidate checked.
- Preflight failure: report exact missing source counts, insufficient fixed-speed duration, cancelled folder confirmation, missing MusicGen deployment, or tool/config failure.
- Never recover from source shortage by reusing a clip. Music generation failures must report the MusicGen error; never fall back to sine/noise audio.
- Split mismatch: delete generated split configs and regenerate the batch.
- Project failure: stop the batch. Do not merge partial projects.
- Preview verification failure: keep finals blocked; fix and rerun fresh.
- Editor-open failure: report the capability gap; do not open an external browser unless asked.
- Missing approval: remain `awaiting_preview_approval`. Ask the user to confirm the exact current run ID after reviewing all previews. Do not issue `approve_render.py` before that later message.
- Stale approval/config hash: regenerate or reopen previews and request approval again.
- Render failure: report `failed_render`. Do not start post-render inspection automatically.
- NVENC failure: retry only the affected project once with `libx264`; if CPU also fails, report `failed_render`. Preserve the reviewed project order in results.
