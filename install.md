# video-use-tk 安装指南（中文）

这篇是独立的中文安装手册。英文版在 README 里。

## 总览

video-use-tk 是一个**给 AI 代理用的视频编辑工具箱**。装好之后，你可以在 Claude Code、Codex、WorkBuddy 等 AI 助手里直接用对话来剪视频。

装三样东西：
1. 本仓库 clone 到一个固定路径
2. `ffmpeg` + `ffprobe` 在系统 PATH 里
3. ElevenLabs API key 配在 `.env` 里

再让你的 agent 能发现 `SKILL.md`。

---

## 各平台安装步骤

### macOS

```bash
# 1. 装 Homebrew（如果没有）
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"

# 2. 装 ffmpeg
brew install ffmpeg

# 3. 克隆仓库
git clone https://github.com/AXBIAO/video-use-tk.git ~/Developer/video-use-tk
cd ~/Developer/video-use-tk

# 4. 装 Python 依赖
pip install uv && uv sync

# 5. 注册到 Claude Code
mkdir -p ~/.claude/skills
ln -sfn ~/Developer/video-use-tk ~/.claude/skills/video-use-tk

# 6. 配 API key
cp .env.example .env
nano .env   # 填 ELEVENLABS_API_KEY=你的key

# 7. 验证
python helpers/timeline_view.py --help > /dev/null && echo "装好了！"
```

### Windows

```bash
# 1. 装 ffmpeg
# 去 https://ffmpeg.org/download.html 下载 Windows build
# 解压到 C:\Tools\ffmpeg\
# 把 C:\Tools\ffmpeg\bin 加到系统 PATH
# 或者直接用 Shotcut 自带的 ffmpeg

# 2. 装 Python 3.10+
# 去 https://www.python.org/downloads/ 下载安装

# 3. 克隆仓库
git clone https://github.com/AXBIAO/video-use-tk.git C:\Developer\video-use-tk
cd C:\Developer\video-use-tk

# 4. 装依赖
pip install -e .

# 5. 注册到 Claude Code / WorkBuddy
mkdir %USERPROFILE%\.claude\skills
mklink /D %USERPROFILE%\.claude\skills\video-use-tk C:\Developer\video-use-tk

# 6. 配 API key
copy .env.example .env
notepad .env

# 7. 装 Shotcut（可选，可视化编辑器用）
# 去 https://shotcut.org/download/ 下载 Portable 版
# 解压到 D:\Tools\Shotcut\

# 8. 验证
python helpers\timeline_view.py --help
```

### Linux (Ubuntu/Debian)

```bash
# 1. 装系统依赖
sudo apt update
sudo apt install -y ffmpeg python3 python3-pip git

# 2. 克隆仓库
git clone https://github.com/AXBIAO/video-use-tk.git ~/Developer/video-use-tk
cd ~/Developer/video-use-tk

# 3. 装 Python 依赖
pip install -e .

# 4. 注册 skill
mkdir -p ~/.claude/skills
ln -sfn ~/Developer/video-use-tk ~/.claude/skills/video-use-tk

# 5. 配 API key
cp .env.example .env
# 编辑填 key

# 6. 验证
python helpers/timeline_view.py --help > /dev/null && echo "OK"
```

---

## 常见问题

### Q: 我想用本地转写，不用 ElevenLabs，行吗？

默认依赖 ElevenLabs Scribe（精度最高，支持词级时间戳 + 说话人分离）。可以自己换成本地 Whisper，但会损失精度和说话人分离。不推荐。

### Q: Shotcut 是必须的吗？

不是。但没 Shotcut 就没有可视化时间线编辑器和 MLT 批量渲染。对话式 EDL 管线（transcribe → pack → render）不需要它。

### Q: 转写一次要多少钱？

ElevenLabs Scribe 按小时计费，大概 $0.40/小时。一条 2 分钟的素材约 $0.013。

### Q: 中文视频支持吗？

TTS 部分 edge-tts 支持中文。转写部分 Scribe 支持多语言但精度因语言而异。英文效果最佳。

---

## 装完第一句话

告诉你的 agent：

> 装好了，帮我看看这个文件夹里的素材：[你的素材路径]
