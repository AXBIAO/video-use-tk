<div align="center">

# 🎬 video-use-tk

**给 AI 代理用的带货短视频量产系统**

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB.svg?logo=python&logoColor=white)](https://www.python.org/)
[![GitHub stars](https://img.shields.io/github/stars/AXBIAO/video-use-tk?style=social)](https://github.com/AXBIAO/video-use-tk)

</div>

> **丢一文件夹产品素材进去，跟 AI 说"生成 21 条带货短视频"，它自动完成：**素材扫描 → 随机混剪 → TTS 配音 → 本地生成 BGM → 字幕烧录 → Hook 叠层 → **打开编辑器让你审** → 你确认后才渲染终版。

不是套模板的工具。不是"上传-选风格-等出片"的 SaaS。这是一个跑在你本机上的、由 AI 代理驱动的完整视频管线——从原始素材到 `final.mp4`，每一步都在你的控制之下。

> 基于 [browser-use/video-use](https://github.com/browser-use/video-use) 的对话式剪辑理念，但核心管线已经完全重写为面向 TikTok/视频号卖家的批量出片系统。从 20+ 次真实出片任务中踩出来的坑，全部固化进了状态机和防呆规则里。

---

## 📑 目录

- [🎯 它跟别的工具到底哪不一样](#-它跟别的工具到底哪不一样)
- [🚀 一、批量带货短视频管线（核心功能）](#-一批量带货短视频管线核心功能)
  - [1.1 素材规则：不够就停，不硬凑](#-11-素材规则不够就停不硬凑)
  - [1.2 尺寸与时长](#-12-尺寸与时长)
  - [1.3 自动变速：按原始时长定倍率](#-13-自动变速按原始时长定倍率)
  - [1.4 本地 MusicGen 生成 BGM](#-14-本地-musicgen-生成-bgm)
  - [1.5 TTS 配音与口播文案](#-15-tts-配音与口播文案)
  - [1.6 Hook（钩子）与字幕](#-16-hook钩子与字幕)
- [🎥 二、可视化多轨时间线编辑器](#-二可视化多轨时间线编辑器)
- [🔒 三、严格交付流程（状态机）](#-三严格交付流程状态机)
  - [三条红线（不可绕过）](#-三条红线不可绕过)
  - [9 种返回状态](#-9-种返回状态)
- [🔧 四、技术架构](#-四技术架构)
- [🧰 五、完整安装教程](#-五完整安装教程)
- [📁 六、目录结构](#-六目录结构)
- [⚡ 七、快速上手](#-七快速上手)
- [🚫 八、内容红线](#-八内容红线)
- [🙏 鸣谢](#-鸣谢)
- [📄 开源协议](#-开源协议)

---

## 🎯 它跟别的工具到底哪不一样

大多数"AI 剪辑工具"做的是：你传视频 → 它给你一个模板化成品 → 你接受或重做。

video-use-tk 做的是：

| | 别的工具 | video-use-tk |
|---|---|---|
| 出片方式 | 单条，手动操作 | 批量，一次 6~48 条 |
| BGM | 在线版权库/模板音乐 | **本地 MusicGen 实时生成**，每条不重复 |
| 审核 | 没有 | **渲染前必须人审**，编辑器打开后你不确认绝不渲染 |
| 素材使用 | 循环复用 | **全批不重复、不循环**，不够就直接停 |
| 定制性 | 选模板/调参数 | **6 轨独立编辑器**，每条视频单独调 Hook/字幕/BGM/出入点 |
| 运行位置 | 云端 SaaS | **纯本地**，数据不出你的机器 |

---

## 🚀 一、批量带货短视频管线（核心功能）

这是 video-use-tk 跟上游项目分道扬镳的地方。整条管线围绕一个场景设计：**TikTok/视频号卖家需要大量带货短视频，而且每条都不能一样。**

### 📦 1.1 素材规则：不够就停，不硬凑

一次喂一个素材文件夹，里面分两个子目录：

```
your-product-folder/
├── 纯展示/          # 开场/展示镜头（用于每条视频的开场 Hook）
├── 功能展示/        # 功能演示镜头（用于主体内容）
└── 口播文案.txt      # 英文口播脚本（多条用 --- 分隔）
```

Agent 会自动随机混合剪辑，**每条成片 = 1 个开场 Hook + 2 段商品画面**。

硬性规则：
- 全批所有素材**不重复、不循环**——每个源文件在整批里只用一次
- 素材池不够覆盖目标时长 → **直接停，报 `blocked_preflight`**，不会拿同一段素材循环填充
- 每条视频的素材分配是随机的，但全局唯一性有保证

### 📐 1.2 尺寸与时长

| 参数 | 预览（审核用） | 终版（交付） |
|------|---------------|-------------|
| 分辨率 | 540×960 | **1080×1920** |
| 比例 | 9:16（竖版） | 9:16（竖版） |
| 帧率 | 30fps | **30fps** |
| 编码 | H.264 + AAC | **H.264 + AAC** |
| 时长 | 与终版一致 | **10 ~ 20 秒** |

预览只是半分辨率审核用，不是交付尺寸。确认后才渲染 1080p 终版。

横屏素材怎么办？自动竖版模糊填——商品主体不变形，背景高斯模糊铺满画幅。

### ⏩ 1.3 自动变速：按原始时长定倍率

素材长短不一？系统按原始时长自动变速，保证每条成片节奏紧凑：

| 原始时长 | 变速倍率 |
|---------|---------|
| ≤ 15 秒 | **1x**（原速） |
| 15 ~ 30 秒 | **2x** |
| 30 ~ 60 秒 | **4x** |
| 60 ~ 120 秒 | **8x** |
| > 120 秒 | 继续翻倍 |

变速后的音频直接丢弃——源视频画面里的原声**全部静音**。最终成片的音频 = **TTS 旁白 + BGM**。

### 🎵 1.4 本地 MusicGen 生成 BGM

这是 video-use-tk 最硬核的差异点之一。

BGM 不是从在线版权库拉的，不是 sine 波凑的噪声，是用 **Meta MusicGen（facebook/musicgen-small）本地模型实时生成的纯音乐**。

**怎么工作的：**

1. 系统根据成片目标时长生成对应长度的轻快纯音乐
2. 默认 prompt 方向：cheerful / light / easy-listening instrumental
3. 允许的风格：轻快钢琴弦乐、类似吉卜力配乐的温暖氛围
4. **明确拒绝**：摇滚、金属、失真吉他、重鼓点、正弦波填充、白噪声床
5. 音量固定 **0.5**（半音量，不抢旁白）
6. 每批视频生成多首不同 BGM，数量随批量大小的增长而增加

**在编辑器里可以单条重换 BGM**——点一下"随机背景音乐"，只替换当前那条视频的音乐。但注意：换完之后之前的审批会失效，需要重新预览确认。

### 📢 1.5 TTS 配音与口播文案

- TTS 引擎：**edge-tts**（微软免费，支持中英文）
- 默认语音：`en-US-AriaNeural`
- 语速：固定速率，视频时长自动适配旁白长度
- **口播文案长度限制：≤ 26 词（英文），TTS 时长 ≤ 16.5 秒**
- 超长文案会在配置阶段就被拦截（edge-tts 预检），不会等到渲染时才报错

**口播多样性规则：**

| 批量条数 N | 最少独立口播数 |
|-----------|--------------|
| 3 ~ 5 | ≥ 2 |
| 6 ~ 11 | ≥ 3 |
| 12 ~ 23 | ≥ 4 |
| ≥ 24 | ≥ 5 |

每个口播至少用 1 次，单个口播不得占批量的 50% 以上。随机轮换分配。

### 📝 1.6 Hook（钩子）与字幕

**Hook 规则：**
- 覆盖整条视频时长（从头到尾都在）
- 用户给的钩子只是参考，**必须按产品卖点生成多样化钩子**
- 批量内钩子重复率 ≤ **20%**（比如 21 条视频 → 至少 17 个不同钩子）
- 支持颜色循环动画（6 色轮流切换，每色 0.35 秒）
- 默认位置：画面顶部居中，白色粗体 + 黑色描边 + 半透明黑底

**字幕规则：**
- 按口播文案句子顺序排列
- 不重叠、不缩字号
- 默认位置：底部安全区（y=88%）
- 白色粗体 + 黑色描边 + 半透明黑底

**关键区别：** 预览 MP4 里带人声 + BGM，但 **Hook 和字幕在编辑器里是独立交互图层**——你可以拖动、改文字、调样式，不需要重新渲染就能看到效果。

---

## 🎥 二、可视化多轨时间线编辑器

这是 video-use-tk 的"脸面"。每条视频生成后，你会看到一个这样的编辑器：

![单条视频编辑器](docs/screenshots/editor-single.png)

**6 条轨道，各管各的：**

| 轨道 | 颜色标识 | 功能 | 可编辑？ |
|------|---------|------|---------|
| 🎬 **视频片段** | 蓝色 | 商品画面素材，已变速处理 | ✅ 拖拽切点、调出入点 |
| ⚡ **Hook 钩子** | 红/橙渐变 | 顶部醒目文字，颜色循环动画 | ✅ 改文字、颜色、位置、字号 |
| 🔊 **TTS 旁白** | 绿色 | edge-tts 生成的配音 | 只读（重新生成需走 pipeline） |
| 📝 **字幕** | 黄色 | 口播文案的字幕块 | ✅ 改文字、位置、样式 |
| 📋 **叠层文字** | 棕色 | 额外的文字叠加层 | ✅ 自定义添加 |
| 🎵 **背景音乐** | 紫色 | MusicGen 生成的 BGM | ✅ 换 BGM、调音量 |

批量出片时的总览视图——所有视频并排展示，每条都有完整的 6 轨时间线：

![批量出片总览](docs/screenshots/editor-batch.jpg)

编辑器是一个本地 Web 服务（Python HTTP Server + MLT 渲染引擎），功能包括：

- **拖拽剪辑**：直接在时间线上拖动片段边界
- **添加/编辑文字**：Hook、字幕、叠层文字都可以在界面上改
- **单条换 BGM**："随机背景音乐"按钮一键更换当前视频的 BGM
- **选择输出目录**：原生 Windows 文件夹选择器
- **单条/批量渲染**：可以一条一条渲染，也可以一键全批渲染
- **melt 状态检测**：自动查找 Shotcut 的 melt.exe，找不到会提示

---

## 🔒 三、严格交付流程（状态机）

这条状态机是从 20+ 次实战任务中踩出来的。每一步都不可跳过、不可合并。

```
PREPARE → PREVIEW_BUILD → PREVIEW_VERIFY → EDITOR_OPEN → AWAITING_APPROVAL → FINAL_RENDER → COMPLETE
```

### 🔄 各阶段做什么

| 阶段 | 做什么 | 谁触发 |
|------|--------|--------|
| **PREPARE** | 杀残留进程、探测环境、验证工具链 | Agent 自动 |
| **PREVIEW_BUILD** | 扫描素材、分配素材、生成 TTS/BGM/字幕/Hook、构建 MLT 项目 JSON | Agent 自动 |
| **PREVIEW_VERIFY** | 校验每条视频的轨道完整性、时长合规性、素材唯一性 | Agent 自动 |
| **EDITOR_OPEN** | 启动编辑器 HTTP Server、自动打开浏览器 | Agent 自动 |
| **AWAITING_APPROVAL** | **停在这里等你审** | ⬅️ **你必须手动确认** |
| **FINAL_RENDER** | 用审批 token 渲染 1080p 终版 MP4 | Agent 自动（拿到你的确认后） |
| **COMPLETE** | 输出路径、编码信息、GPU 回退状态 | Agent 自动 |

### 🚨 三条红线（不可绕过）

**1. 渲染前必须人审。**

预览生成后，编辑器会在浏览器里自动打开。你需要：
1. 看每条视频的时间线
2. 听 TTS + BGM 配合效果
3. 检查 Hook 和字幕
4. 明确告诉 Agent："看过预览，确认当前 run"

然后 Agent 会弹出一个原生对话框，要求你**手动输入 run ID** 来签发一次性审批 token。模型不能控制这个对话框，不能代替你确认。

**2. "直接出视频"/"剪出来" ≠ 预览确认。**

唯一合法的确认方式是你明确说「看过预览，确认当前 run（run_id）」。其他任何表述都不算。

**3. 任何变更 → 审批失效。**

以下任一操作都会让已签发的审批立即失效，必须重新走预览+确认流程：
- 修改了项目的任何编辑（换素材、改文字、调 BGM）
- 更换了 BGM（即使只是在编辑器里点了"随机背景音乐"）
- 修改了 run config
- 重新生成了 TTS 或字幕

### 💥 失败处理：同类型失败最多 1 次

同一操作（preview / approve / render）失败 1 次 → 回到 [failure-paths.md](references/failure-paths.md) 查根因 → 找**设计级修复**（不是简单重试！）。

同一模式绝不允许第 2 次失败。之前有一次任务因为弹窗失败被重试了 4 次，浪费了 2 小时——这种事不会再发生。

### 🚦 9 种返回状态

| 状态 | 含义 |
|------|------|
| `complete` | 全部完成 |
| `awaiting_preview_approval` | 等你审预览 |
| `blocked_preflight` | 素材不足/环境缺失，无法开始 |
| `failed_split` | 素材分配失败 |
| `failed_project` | 单条项目构建失败 |
| `failed_merge` | 项目合并失败 |
| `failed_preview_verification` | 预览校验失败 |
| `failed_editor_open` | 编辑器启动失败 |
| `failed_render` | 终版渲染失败 |

**永远不会把部分成功包装成 complete。**

### 💻 GPU 加速

检测到 NVIDIA GPU 时，自动使用 `h264_nvenc` 编码，最多 **3 条并行渲染**。某条 GPU 渲染失败则自动回退到 CPU（libx264）重试 1 次。

---

## 🔧 四、技术架构

### 🎧 4.1 两层转写机制

LLM 从来不看视频帧（太贵了）。它通过两层机制"读"视频：

**第一层：ElevenLabs Scribe 音频转写（总是加载）**

每条素材调用一次 ElevenLabs Scribe API，获得：
- 词级时间戳（精确到毫秒）
- 说话人分离（S0/S1/S2...）
- 音频事件标注（`(笑声)`、`(掌声)`、`(叹气)`）

所有片段打包成一个约 12KB 的 `takes_packed.md`——这是 LLM 的主要阅读视图：

```
## C0103  (duration: 43.0s, 8 phrases)
  [002.52-005.36] S0 Ninety percent of what a web agent does is completely wasted.
  [006.08-006.74] S0 We fixed this.
```

**第二层：视觉组合图（按需调用）**

`timeline_view.py` 对任意时间范围生成胶片条 + 波形 + 词标签的 PNG 图。只在决策点调用——模糊停顿判断、重拍比较、切点验证。

> 对比：粗暴方案是 30,000 帧 × 1,500 tokens = **4500 万 tokens 噪音**。
> video-use-tk：**12KB 文本 + 几张 PNG**。

这跟 browser-use 给 LLM 结构化 DOM 而非截图是同一个道理——只不过对象是视频。

### 🧩 4.2 MLT XML Builder

`mlt_builder.py` 把 JSON 项目文件翻译成 MLT XML（Shotcut 的原生格式），直接喂给 `melt.exe` 渲染。支持：

- 多轨视频合成
- 画中画
- 转场
- 字幕/文本叠加（dynamictext filter）
- 多音轨混合 + 音量控制
- BGM 闪避

不需要中间 ffmpeg 拼接步骤，MLT 一步到位。

### 🌐 4.3 编辑器后端（serve_editor.py）

一个轻量级 Python HTTP Server，提供：

- **静态文件服务**：素材、预览视频、项目 JSON
- **REST API**：项目 CRUD、渲染触发、目录选择、媒体扫描
- **原生 Windows 文件夹选择器**：通过 PowerShell 弹出系统对话框
- **Range 请求支持**：视频拖拽进度条不卡顿
- **端口自动发现**：如果默认端口被占用，自动找下一个可用端口

默认端口 **8876**（可通过 `--port` 参数修改）。

### 🔌 4.4 Pipeline 启动器（video_pipeline.py）

唯一的稳定入口点。所有操作（doctor / preview / approve / render）都通过它调度，不直接调用子脚本。

```bash
# 环境检查
python scripts/video_pipeline.py doctor --json

# 构建预览
python scripts/video_pipeline.py preview --config <run-config.json>

# 签发审批（用户手动触发）
python scripts/video_pipeline.py approve --case-dir <dir> --run-id <id>

# 渲染终版
python scripts/video_pipeline.py render --case-dir <dir> --run-id <id> --config-hash <hash> --approval-token <token>
```

---

## 🧰 五、完整安装教程

别急，一步步来。整个过程大概 15~20 分钟（主要取决于网络速度）。

### 📋 5.1 你需要装的东西

| # | 工具 | 必须？ | 用途 | 安装难度 |
|---|------|--------|------|---------|
| 1 | **Python 3.10+** | ✅ 必须 | 所有脚本运行环境 | ⭐ 简单 |
| 2 | **ffmpeg / ffprobe** | ✅ 必须 | 视频/音频编解码分析 | ⭐ 简单 |
| 3 | **Shotcut**（含 melt.exe） | ✅ 必须 | 时间线编辑器 + 渲染引擎 | ⭐ 简单 |
| 4 | **Git** | ✅ 必须 | 克隆仓库 | ⭐ 简单 |
| 5 | **Meta MusicGen** | ✅ 必须 | 本地生成 BGM（Step 5 详讲） | ⭐⭐ 中等 |
| 6 | **edge-tts** | ✅ 必须 | TTS 文字转语音 | ⭐ 简单（pip 一行） |
| 7 | **ElevenLabs API Key** | 🔵 可选 | 高精度音频转写（批量管线不需要） | ⭐ 简单 |
| 8 | **Node.js 22+** | 🔵 可选 | HyperFrames/Remotion 动画才需要 | ⭐ 简单 |
| 9 | **yt-dlp** | 🔵 可选 | 从网上下载视频素材才需要 | ⭐ 简单 |
| 10 | **Manim** | 🔵 可选 | 数学/物理动画演示才需要 | ⭐⭐ 中等 |

### 🐍 5.2 Step 1 — 装 Python

**Windows：** 去 [python.org](https://www.python.org/downloads/) 下载 3.10+。安装时勾选 **"Add Python to PATH"**。

**macOS：** 一般自带了。没有的话 `brew install python@3.11`。

**Linux (Ubuntu/Debian)：** `sudo apt install -y python3 python3-pip python3-venv`

验证：

```bash
python --version   # 应该 >= 3.10
pip --version
```

### 📹 5.3 Step 2 — 装 ffmpeg

**Windows：**
1. 去 [ffmpeg.org/download.html](https://ffmpeg.org/download.html) 下载 Windows build
2. 解压到 `C:\Tools\ffmpeg\`
3. 把 `C:\Tools\ffmpeg\bin` 加到系统 **PATH** 环境变量
4. 或者直接用 Shotcut 自带的 ffmpeg（在 Shotcut 安装目录下）

**macOS：** `brew install ffmpeg`

**Linux：** `sudo apt update && sudo apt install -y ffmpeg`

验证：

```bash
ffmpeg -version | head -1
ffprobe -version | head -1
```

### 🎬 5.4 Step 3 — 装 Shotcut（含 MLT 渲染引擎）

Shotcut 是免费开源的视频编辑器。video-use-tk 用它的 `melt.exe` 作为渲染引擎和时间线编辑器后端。

**下载：** [shotcut.org/download/](https://shotcut.org/download/)

**Windows 推荐做法：** 下载 Portable 版本，解压到 `D:\Tools\Shotcut\`。这样 `melt.exe` 的路径就是 `D:\Tools\Shotcut\Shotcut\melt.exe`——这也是系统的默认查找路径。

**macOS：** `brew install --cask shotcut`

**Linux：** `sudo apt install -y melt` （或从 Shotcut 官网下载 AppImage）

验证：

```bash
# Windows
ls D:/Tools/Shotcut/Shotcut/melt.exe   # 或你的实际路径

# macOS / Linux
melt --version
```

### 📥 5.5 Step 4 — 克隆仓库 & 装依赖

```bash
git clone https://github.com/AXBIAO/video-use-tk.git ~/Developer/video-use-tk
cd ~/Developer/video-use-tk

# 安装 Python 核心依赖
pip install -e .
```

`pyproject.toml` 里的核心依赖：`requests`、`librosa`、`matplotlib`、`pillow`、`numpy`。

> ⚠️ **从这里开始，所有命令都在仓库目录 `~/Developer/video-use-tk` 下执行。**

### 🎼 5.6 Step 5 — 装 Meta MusicGen（本地 BGM 生成引擎）

⚠️ 这是 video-use-tk 批量管线的关键依赖。**没有它，BGM 会降级为简单的正弦波合成（效果差很多）。**

#### 前置条件

- **Python 3.10+**（Step 1 已装）
- **PyTorch**（MusicGen 依赖）
- **CUDA**（推荐，GPU 推理比 CPU 快 10 倍以上；没有 CUDA 也能跑，就是慢）
- 大约 **2GB** 磁盘空间（模型权重）

#### 安装步骤

```bash
# 1. 创建虚拟环境（建议隔离安装）
python -m venv C:\Tools\musicgen-bgm\venv

# 2. 激活虚拟环境
# Windows (Git Bash):
source C:/Tools/musicgen-bgm/venv/Scripts/activate
# Windows (CMD):
C:\Tools\musicgen-bgm\venv\Scripts\activate
# macOS/Linux:
source C:/Tools/musicgen-bgm/venv/bin/activate

# 3. 安装 PyTorch（根据你的硬件选择）
# 有 NVIDIA GPU:
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu121
# 无 GPU (CPU only):
pip install torch torchvision torchaudio

# 4. 安装 MusicGen 和依赖
pip install audiocraft transformers librosa numpy

# 5. 复制仓库自带的 generate_bgm.py
cp scripts/generate_bgm.py C:/Tools/musicgen-bgm/
```

`scripts/generate_bgm.py` 是仓库自带的 BGM 生成脚本，无需手写。

> ⚠️ 确保 MusicGen 的虚拟环境已激活（`source .../venv/Scripts/activate`），然后测试：

```bash
python scripts/generate_bgm.py \
  --prompt "A cheerful light piano melody, easy listening, gentle and warm" \
  --duration 10 \
  --output test_bgm.mp3
```

如果能正常生成 `test_bgm.mp3`，说明 MusicGen 装好了。

> **默认提示词方向：** cheerful / light / easy-listening / instrumental / gentle piano and strings。**禁止：** rock / metal / distorted guitar / heavy drums / noise。
> **注：** 首次运行会下载 `facebook/musicgen-small` 模型权重（~1.5GB），需要几分钟。

### 🔊 5.7 Step 6 — 装 edge-tts（TTS 引擎）

一行搞定：

```bash
pip install edge-tts
```

测试：

```bash
edge-tts --voice en-US-AriaNeural --text "Hello, this is a test." --write-media test_tts.mp3 && echo "OK"
```

能生成 `test_tts.mp3` 就没问题。中文语音用 `zh-CN-XiaoxiaoNeural`。

### 🔗 5.8 Step 7 — 注册 skill 到你的 AI 助手

这个 repo 本身就是一个 AI skill。让你的 agent 能发现它：

**Claude Code：**
```bash
mkdir -p ~/.claude/skills
ln -sfn ~/Developer/video-use-tk ~/.claude/skills/video-use-tk
```

**WorkBuddy：**
```bash
mkdir -p ~/.workbuddy/skills
ln -sfn ~/Developer/video-use-tk ~/.workbuddy/skills/video-use-tk
```

**Codex：**
```bash
mkdir -p ~/.codex/skills
ln -sfn ~/Developer/video-use-tk ~/.codex/skills/video-use-tk
```

> ⚠️ symlink 的是**整个目录**，不只是 `SKILL.md`。`helpers/` 必须跟它在同一目录下。

### 🔑 5.9 Step 8 — 配置路径（告诉 skill 你的工具在哪）

编辑 `.env.example` 为 `.env`：

```bash
cp .env.example .env
```

用编辑器打开 `.env`，按你的实际路径修改：

```env
# Shotcut / melt.exe 路径（Step 3 安装的）
MELT_EXE=D:\Tools\Shotcut\Shotcut\melt.exe

# MusicGen 路径（Step 5 安装的）
MUSICGEN_ROOT=C:\Tools\musicgen-bgm

# ElevenLabs API Key（可选，高精度音频转写用）
ELEVENLABS_API_KEY=sk_xxxxxxxxxxxxxxxxxxxx
```

macOS/Linux 用户如果 melt 已在系统 PATH，`MELT_EXE` 可以不填。

### ✅ 5.10 Step 9 — 验证全套

```bash
# 1. Python 环境
python --version

# 2. ffmpeg / ffprobe
ffmpeg -version | head -1
ffprobe -version | head -1

# 3. melt.exe（Shotcut）
melt --version   # macOS/Linux
# 或 Windows: ls D:/Tools/Shotcut/Shotcut/melt.exe

# 4. MusicGen（注意：首次运行需下载模型 ~1.5GB，建议跳过或耐心等 3-5 分钟）
python scripts/generate_bgm.py --prompt "test" --duration 5 --output /tmp/test_bgm.mp3

# 5. edge-tts
python -c "import edge_tts; print('edge-tts OK')"

# 6. Pipeline launcher
python scripts/video_pipeline.py doctor --json
```

最后一步应该返回 `{"status": "ok", ...}`。全绿就可以用了。

### ➕ 5.11 可选安装

以下工具按需安装，不影响批量管线核心功能。

**ElevenLabs API Key（高精度音频转写）：**
```bash
# 去 https://elevenlabs.io/app/settings/api-keys 拿 key
# 填到 .env 的 ELEVENLABS_API_KEY 字段即可
curl -s -o /dev/null -w "%{http_code}\n" \
  -H "xi-api-key: $ELEVENLABS_API_KEY" \
  https://api.elevenlabs.io/v1/user
# 返回 200 说明 key 有效
```

**Node.js 22+（HyperFrames / Remotion 动画）：**
```bash
# 去 https://nodejs.org/ 下载安装
node --version   # 应该 >= 22
```

**yt-dlp（下载网络视频素材）：**
```bash
pip install yt-dlp
# 或 brew install yt-dlp (macOS)
```

**Manim（数学/物理动画演示）：**
```bash
pip install manim
```

---

## 📁 六、目录结构

```
<videos_dir>/                          ← 你的素材文件夹（原始素材不动）
├── 纯展示/                            ← 展示镜头
├── 功能展示/                          ← 功能演示镜头
├── 口播文案.txt                        ← 口播脚本
│
└── edit/                              ← 所有产物都在这里（pipeline 生成）
    ├── projects/
    │   ├── video_01.json              ← 第 1 条的 MLT 项目（6 轨定义）
    │   ├── video_02.json              ← 第 2 条
    │   └── ...
    ├── projects_index.json            ← 批量索引
    ├── _video_01_tts.mp3              ← 第 1 条的 TTS 旁白
    ├── _video_01_bgm.mp3              ← 第 1 条的 MusicGen BGM
    ├── _video_01.srt                  ← 第 1 条的字幕
    ├── _video_01.ass                  ← 第 1 条的高级字幕
    ├── scan_report.json               ← 素材扫描报告
    ├── adaptation_report.json         ← 适配报告
    ├── verify/                        ← 调试帧/时间线图
    ├── output/                        ← 终版 MP4 输出目录
    │   ├── video_01_script1.mp4
    │   └── ...
    └── run_logs/                      ← pipeline 运行日志
```

**原始素材绝不动。** 所有产物都在 `edit/` 下，工具目录保持干净。

---

## ⚡ 七、快速上手

### 🌱 第一次用

把下面这段话粘贴给你的 AI 助手（Claude Code / WorkBuddy / Codex）：

```text
帮我装好 https://github.com/AXBIAO/video-use-tk。

先读 install.md 装环境、配 ffmpeg、注册 skill、设好 MusicGen 路径和 ElevenLabs key。然后读 SKILL.md 了解日常怎么用。装完告诉我 ready，等我丢素材。
```

### 🎬 日常出片

```bash
cd /path/to/your/product-videos
claude    # 或 workbuddy、codex 等
```

进去后说：

> 把这些素材生成 21 条带货短视频

Agent 会自动走完整流水线。你只需要做一件事：**当编辑器在浏览器里打开时，仔细看一遍，然后告诉它"确认"。**

---

## 🚫 八、内容红线

- 只做**剪辑和包装**，不编造你没提供的产品卖点
- 通用产品描述允许，但不允许捏造具体的产品声称
- 口播文案必须是你提供的或基于你提供的信息生成的
- Hook 可以多样化，但不能脱离产品实际

---

## 🙏 鸣谢

**学AI，上L站！** 🚀

感谢 **[Linux.do](https://linux.do)** 社区的支持。

同时感谢上游项目 [browser-use/video-use](https://github.com/browser-use/video-use) 的开创性工作——对话式剪辑的理念从这里出发，但管线已经完全重写为面向批量带货场景的独立系统。

---

## 📄 开源协议

MIT License，见 [LICENSE](LICENSE)。

---

<p align="center">
  <sub>丢素材，聊几句，N 条带货视频出来。就这么简单。</sub>
</p>
