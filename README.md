<p align="center">
  <img src="static/video-use-banner.png" alt="video-use-tk" width="100%">
</p>

# video-use-tk

**用嘴剪视频。**

把原始素材丢进文件夹，跟 AI 聊几句，`final.mp4` 就出来了。

这不是那种套模板的傻瓜工具。video-use-tk 是给 AI 代理用的视频编辑工具箱 — 不管你在 Claude Code、Codex、WorkBuddy 还是任何能跑 shell 的 AI 助手里面，它都能干活。对话式编辑、带货短视频批量生成、可视化时间线精修，全在一个 repo 里。

原来是 [browser-use/video-use](https://github.com/browser-use/video-use) 的开源项目，这个 fork 在此基础上加了：完整的中文安装教程、跨平台兼容、WorkBuddy 实战经验回流的状态机防呆设计、以及一批踩坑换来的骚操作避坑指南。

## 它到底能干嘛

- **自动切掉废话** — `umm`、`uh`、假开头、死空气，一刀全清
- **逐段自动调色** — 暖电影感、中性 punch，或者你自己写的 ffmpeg 滤镜链
- **30ms 音频淡入淡出** — 每个切点都不爆音
- **字幕直接烧进画面** — 默认 2 词大写块，样式随便改
- **动画叠加层** — [HyperFrames](https://github.com/heygen-com/hyperframes)、[Remotion](https://www.remotion.dev/)、[Manim](https://www.manim.community/)、PIL，并行子代理生成，一个动画一个槽位
- **渲染完自己审一遍** — 每个切点都跑 visual check，不过关不给你看
- **会话记忆持久化** — `project.md` 存着，下周打开还能接上
- **批量带货短视频流水线** — 丢产品素材进去，TTS 配音 + BGM + 字幕 + 钩子，一键出 N 条
- **可视化多轨时间线编辑器** — Web 界面，拖拽剪辑、调出入点、加文字叠层、批量渲染

## 一句话开始

把下面这段话粘贴到你的 AI 助手里（Claude Code、Codex、WorkBuddy 都行）：

```text
帮我装好 https://github.com/AXBIAO/video-use-tk。

先读 install.md 装环境、配 ffmpeg、注册 skill 到你正在跑的 agent 里、设好 ElevenLabs 的 API key（需要的时候会跟我要）。然后读 SKILL.md 了解日常怎么用。装完别自己转录，告诉我 ready 就行，等我丢素材。
```

然后 cd 到你的视频文件夹，启动 agent：

```bash
cd /path/to/your/videos
claude    # 或 codex、workbuddy 等
```

进去后说：

> 把这些素材剪成一个产品发布视频

Agent 会先盘点素材、给你出方案、等你确认、然后开干。所有产物都在 `<videos_dir>/edit/` 下面，工具目录保持干净。

---

## 完整的安装教程（手把手）

别慌，下面每一步都说清楚了。整个过程大概 10-15 分钟。

### 你需要什么

| 东西 | 必须？ | 说明 |
|------|--------|------|
| Python 3.10+ | ✅ 必须 | 核心脚本都靠它 |
| ffmpeg / ffprobe | ✅ 必须 | 视频编解码、分析都靠这俩 |
| ElevenLabs API Key | ✅ 必须 | 转录用 Scribe，没 key 不转 |
| Git | ✅ 必须 | 克隆仓库嘛 |
| Shotcut (melt.exe) | 推荐 | 可视化时间线编辑器用的，批量渲染也靠它 |
| Node.js 22+ | 按需 | 只有用 HyperFrames/Remotion 动画才需要 |
| yt-dlp | 按需 | 从网上下视频素材才需要 |
| Manim | 按需 | 做数学/物理动画演示才需要 |

### Step 1 — 装 Python

macOS 用户一般自带了。Windows 用户去 [python.org](https://www.python.org/downloads/) 下载 3.10+。

装完验证：

```bash
python --version   # 应该 >= 3.10
pip --version
```

### Step 2 — 装 ffmpeg

**macOS（推荐 Homebrew）：**
```bash
brew install ffmpeg
```

**Windows：**
1. 去 [ffmpeg.org](https://ffmpeg.org/download.html) 下载 Windows 版本
2. 解压到比如 `C:\Tools\ffmpeg\`
3. 把 `C:\Tools\ffmpeg\bin` 加到系统 PATH 环境变量
4. 或者直接用 [Shotcut](https://shotcut.org/download/) 自带的 ffmpeg（在 Shotcut 安装目录下）

**Linux（Ubuntu/Debian）：**
```bash
sudo apt update && sudo apt install -y ffmpeg
```

验证：

```bash
ffmpeg -version
ffprobe -version
```

### Step 3 — 克隆仓库

```bash
git clone https://github.com/AXBIAO/video-use-tk.git ~/Developer/video-use-tk
cd ~/Developer/video-use-tk
```

建议固定在这个路径，别放 `/tmp` 或 `~/Downloads`。

### Step 4 — 装 Python 依赖

```bash
# 有 uv 的话用它（更快）
pip install uv   # 如果还没有
uv sync

# 或者传统方式
pip install -e .
```

`pyproject.toml` 里列了核心依赖：`requests`、`librosa`、`matplotlib`、`pillow`、`numpy`。

### Step 5 — 注册 skill 到你的 AI 助手

这个 repo 本身就是一个 AI skill。你需要让你的 agent 能发现它。

**Claude Code：**
```bash
mkdir -p ~/.claude/skills
ln -sfn ~/Developer/video-use-tk ~/.claude/skills/video-use-tk
```

**Codex：**
```bash
mkdir -p ~/.codex/skills
ln -sfn ~/Developer/video-use-tk ~/.codex/skills/video-use-tk
```

**WorkBuddy：**
```bash
mkdir -p ~/.workbuddy/skills
ln -sfn ~/Developer/video-use-tk ~/.workbuddy/skills/video-use-tk
```

**其他 agent：** 在你的 agent 系统提示里加一行 `@~/Developer/video-use-tk/SKILL.md`。

> ⚠️ 注意：symlink 的是**整个目录**，不只是 `SKILL.md`。`helpers/` 需要跟它挨在一起。

### Step 6 — 设 ElevenLabs API Key

转录全靠 ElevenLabs Scribe。去 [elevenlabs.io/app/settings/api-keys](https://elevenlabs.io/app/settings/api-keys) 拿一个 key。

```bash
cp .env.example .env
# 编辑 .env，填上你的 key：
# ELEVENLABS_API_KEY=sk_xxxxxxxxxxxxxxxxxxxx
```

或者设环境变量：

```bash
export ELEVENLABS_API_KEY=sk_xxxxxxxxxxxxxxxxxxxx
```

验证 key 有效：

```bash
curl -s -o /dev/null -w '%{http_code}\n' \
  -H "xi-api-key: $ELEVENLABS_API_KEY" \
  https://api.elevenlabs.io/v1/user
```

返回 `200` = OK。`401` = key 不对，重新拿。

### Step 7 — 装 Shotcut（可视化编辑器，推荐）

Shotcut 是免费开源的视频编辑器，video-use-tk 用它的 `melt.exe`（MLT 命令行引擎）来做可视化时间线和批量渲染。

**下载：** [shotcut.org/download/](https://shotcut.org/download/)

Windows 用户推荐下载 Portable 版本，解压到比如 `D:\Tools\Shotcut\`。

默认查找路径：
- Windows：`D:\Tools\Shotcut\Shotcut\melt.exe`
- macOS/Linux：系统 PATH

### Step 8 — 按需装其他工具

**yt-dlp**（下载网络视频）：
```bash
pip install yt-dlp
# 或 brew install yt-dlp (macOS)
```

**Node.js**（HyperFrames/Remotion 动画）：
```bash
# macOS: brew install node
# Windows: https://nodejs.org/ 下载安装
# 需要 Node.js 22+
```

**Manim**（数学动画）：
```bash
pip install manim
```

### Step 9 — 验证安装

```bash
python helpers/timeline_view.py --help > /dev/null && echo "Helpers OK"
ffprobe -version | head -1
```

全绿就装好了。告诉你的 agent "ready"，然后丢素材进去吧。

---

## 批量带货短视频怎么用

这是视频号/TikTok 卖家最常用的功能。丢产品素材进去，自动生成带配音+字幕+钩子的短视频。

1. 整理素材：
   ```
   your-product-folder/
   ├── 纯展示/       # 纯展示镜头
   ├── 功能展示/     # 功能演示镜头
   └── 口播文案.txt  # 英文口播脚本
   ```

2. 告诉 agent：
   > 把这些素材生成 5 条带货短视频

3. Agent 自动走流水线：扫描素材 → TTS 配音 → BGM → 字幕 → 钩子叠层 → 预览审核 → 渲染输出

4. 所有输出在 `your-product-folder/edit/` 下面

---

## 怎么工作的

LLM 从来不看视频。它**读**视频 — 通过两层机制获得词边界精度的剪辑能力。

**第一层：音频转写（总是加载）。** 每条素材调一次 ElevenLabs Scribe，拿词级时间戳、说话人分离、音频事件（`(笑声)`、`(掌声)`、`(叹气)`）。所有片段打包成一个约 12KB 的 `takes_packed.md`——这是 LLM 的主要阅读视图。

```
## C0103  (duration: 43.0s, 8 phrases)
  [002.52-005.36] S0 Ninety percent of what a web agent does is completely wasted.
  [006.08-006.74] S0 We fixed this.
```

**第二层：视觉组合图（按需）。** `timeline_view` 对任何时间范围生成胶片条+波形+词标签的 PNG。只在决策点调用 — 模糊停顿、重拍比较、切点验证。

> 粗暴方案：30,000 帧 × 1,500 tokens = **4500 万 tokens 噪音**。
> video-use-tk：**12KB 文本 + 几张 PNG**。

跟 browser-use 给 LLM 结构化 DOM 而非截图一个道理 — 只不过对象是视频。

## 设计原则

1. **文本 + 按需视觉。** 不 dump 帧。转写才是主界面。
2. **音频优先，画面跟上。** 切点来自语速边界和沉默间隙。
3. **问 → 确认 → 执行 → 自审 → 持久化。** 策略确认前不动刀。
4. **不对内容类型做假设。** 先看、再问、然后编辑。
5. **12 条硬规则，其余艺术自由。** 制作正确性是底线，品味不是。

---

## 目录结构

```
<videos_dir>/
├── <source files, untouched>     # 原始素材，绝不动
└── edit/
    ├── project.md                # 会话记忆
    ├── takes_packed.md           # 词级转写，LLM 主视图
    ├── edl.json                  # 剪辑决策
    ├── transcripts/<name>.json   # 缓存原始 Scribe JSON
    ├── animations/slot_<id>/     # 每个动画的源+渲染+推理
    ├── clips_graded/             # 分段调色+淡入淡出
    ├── master.srt                # 输出时间线字幕
    ├── downloads/                # yt-dlp 下载
    ├── verify/                   # 调试帧/时间线PNG/编辑器HTML
    ├── projects/<id>.json        # MLT 编辑器项目文件
    ├── projects_index.json
    ├── preview.mp4
    └── final.mp4
```

---

## 批量流程状态机（WorkBuddy 实战硬化）

批量视频遵循严格的状态机（从 20+ 次实战中踩出来的坑）：

```
PREPARE → PREVIEW_BUILD → PREVIEW_VERIFY → EDITOR_OPEN → AWAITING_APPROVAL → FINAL_RENDER → COMPLETE
```

关键门控：
- **渲染前必须人审。** 预览生成后打开编辑器网页，用户确认后才能渲染。机器不能代劳。
- **任何编辑/配置变更 → 审批失效 → 重新预览。**
- **同类型失败最多 1 次。** 不重试，直接查根因、改设计。

详情见 [references/failure-paths.md](references/failure-paths.md) — 那里记录了我们踩过的每一个坑和对应的修复。

---

## 开源协议

MIT License，见 [LICENSE](LICENSE)。

---

## 鸣谢

**学AI，上L站！** 🚀

感谢 **[Linux.do](https://linux.do)** 社区的支持。这个项目的很多实战经验、踩坑记录、以及"先删再加"的工程哲学，都离不开 L 站那群较真的技术朋友。

同时感谢上游项目 [browser-use/video-use](https://github.com/browser-use/video-use) 的开创性工作，以及 [browser-use](https://browser-use.com) 团队的 [Browser Use Cloud](https://cloud.browser-use.com) 平台。

---

<p align="center">
  <sub>用嘴剪视频，就是这么简单。</sub>
</p>
