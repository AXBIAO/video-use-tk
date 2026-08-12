# video-use-tk 安装指南（中文速查版）

完整安装教程在 [README.md](README.md) 的「五、完整安装教程」章节。这篇是各平台的**快速复制粘贴版**，方便你边装边对照。

## 总览

video-use-tk = **AI 代理 + 本地视频管线**。装好后你在 Claude Code / WorkBuddy / Codex 里用对话就能批量出带货短视频。

必须装的 5 样东西：
1. **Python 3.10+**
2. **ffmpeg / ffprobe**
3. **Shotcut**（含 melt.exe 渲染引擎）
4. **Meta MusicGen**（本地 BGM 生成）
5. **edge-tts**（TTS 文字转语音）

---

## Windows 一键安装

```bash
# ====== 1. Python ======
# 去 https://www.python.org/downloads/ 下载 3.10+
# 安装时勾选 "Add Python to PATH"
python --version   # 确认 >= 3.10

# ====== 2. ffmpeg ======
# 去 https://ffmpeg.org/download.html 下载 Windows build
# 解压到 C:\Tools\ffmpeg\，把 bin 加到 PATH
# 或者跳过这步，直接用 Shotcut 自带的 ffmpeg
ffmpeg -version | head -1

# ====== 3. Shotcut（必须）======
# 去 https://shotcut.org/download/ 下载 Portable 版
# 解压到 D:\Tools\Shotcut\
# 验证:
ls D:/Tools/Shotcut/Shotcut/melt.exe

# ====== 4. Meta MusicGen（必须）======
# 创建目录
mkdir -p C:\Tools\musicgen-bgm

# 创建虚拟环境
python -m venv C:\Tools\musicgen-bgm\venv
C:\Tools\musicgen-bgm\venv\Scripts\activate

# 装 PyTorch（有 GPU 装 CUDA 版，没有装 CPU 版）
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu121

# 装 MusicGen
pip install audiocraft transformers librosa numpy

# 把 generate_bgm.py 脚本放到 C:\Tools\musicgen-bgm\
# （脚本内容见 README "Step 4" 章节）

# 测试
python C:\Tools\musicgen-bgm\generate_bgm.py --prompt "cheerful piano" --duration 5 --output test.mp3

# ====== 5. edge-tts ======
pip install edge-tts
python -c "import edge_tts; print('OK')"

# ====== 6. 克隆仓库 & 装依赖 ======
git clone https://github.com/AXBIAO/video-use-tk.git C:\Developer\video-use-tk
cd C:\Developer\video-use-tk
pip install -e .

# ====== 7. 注册 skill 到 AI 助手 ======
# WorkBuddy:
mkdir %USERPROFILE%\.workbuddy\skills 2>nul
mklink /D %USERPROFILE%\.workbuddy\skills\video-use-tk C:\Developer\video-use-tk

# Claude Code:
mkdir %USERPROFILE%\.claude\skills 2>nul
mklink /D %USERPROFILE%\.claude\skills\video-use-tk C:\Developer\video-use-tk

# ====== 8. 配置路径 ======
copy .env.example .env
notepad .env
# 填写:
#   MUSICGEN_ROOT=C:\Program Files\musicgen-bgm
#   MELT_EXE=D:\Tools\Shotcut\Shotcut\melt.exe
#   ELEVENLABS_API_KEY=sk_xxx（可选）

# ====== 9. 验证全套 ======
python scripts/video_pipeline.py doctor --json
# 应该返回 {"status": "ok", ...}
```

## macOS 一键安装

```bash
# 1. Homebrew（如果没有）
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"

# 2. 全部依赖
brew install python@3.11 ffmpeg shotcut

# 3. 克隆 & 依赖
git clone https://github.com/AXBIAO/video-use-tk.git ~/Developer/video-use-tk
cd ~/Developer/video-use-tk
pip3 install -e .
pip3 install edge-tts audiocraft transformers librosa numpy torch torchvision torchaudio

# 4. 注册 skill
mkdir -p ~/.workbuddy/skills
ln -sfn ~/Developer/video-use-tk ~/.workbuddy/skills/video-use-tk

# 5. 配置
cp .env.example .env
nano .env   # 填 MUSICGEN_ROOT、MELT_EXE 等

# 6. 验证
python3 scripts/video_pipeline.py doctor --json
```

## Linux (Ubuntu/Debian) 一键安装

```bash
# 1. 系统依赖
sudo apt update && sudo apt install -y ffmpeg python3 python3-pip python3-venv git melt

# 2. 克隆 & 依赖
git clone https://github.com/AXBIAO/video-use-tk.git ~/Developer/video-use-tk
cd ~/Developer/video-use-tk
python3 -m venv venv && source venv/bin/activate
pip install -e .
pip install edge-tts audiocraft transformers librosa numpy torch torchvision torchaudio

# 3. 注册 skill
mkdir -p ~/.workbuddy/skills
ln -sfn ~/Developer/video-use-tk ~/.workbuddy/skills/video-use-tk

# 4. 配置
cp .env.example .env
nano .env

# 5. 验证
python scripts/video_pipeline.py doctor --json
```

---

## 常见问题

### Q: MusicGen 没有 GPU 能跑吗？

能。CPU 推理就是慢一点——生成一条 15 秒的 BGM 大概需要 30~60 秒（GPU 只要 3~5 秒）。首次加载模型会比较慢（~20 秒），之后每条会快很多。

### Q: 可以不用 MusicGen 吗？

可以但不推荐。没有 MusicGen 时 BGM 会降级为简单的正弦波合成（三音叠加），效果像 8 位游戏背景音乐——做带货视频不够专业。

### Q: Shotcut 是必须的吗？

**是的，批量管线必须。** Shotcut 的 `melt.exe` 是渲染引擎和时间线编辑器的后端。没有它：编辑器打不开、无法预览、无法渲染终版 MP4。

### Q: ElevenLabs API Key 必须要吗？

看用途：
- **批量带货管线**：不需要 ElevenLabs。这条管线用的是 edge-tts 做 TTS，不需要音频转写。
- **对话式剪辑（上游功能）**：需要。ElevenLabs Scribe 提供词级时间戳的音频转写。

### Q: 中文口播支持吗？

支持。edge-tts 有很好的中文语音（如 `zh-CN-XiaoxiaoNeural`）。在 run config 里把 `tts_voice` 改成中文语音即可。

### Q: 装完怎么开始用？

告诉你的 AI 助手：

> 装好了，帮我看看这个文件夹里的素材：[你的素材路径]

或者直接：

> 用这些素材生成 N 条带货短视频

Agent 会自动走完整流水线。

---

## 装完第一句话

告诉你的 agent：

> **装好了，帮我看看这个文件夹里的素材：[你的素材路径]**
