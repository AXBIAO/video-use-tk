# Changelog

## v1.0.0 — 2026-08-12

全新发布 `video-use-tk`，基于 [browser-use/video-use](https://github.com/browser-use/video-use) fork。

### 新增
- 完整中文安装教程（README 内置 + 独立 install.md）
- 跨平台兼容（macOS / Windows / Linux 统一路径处理）
- 批量带货短视频状态机硬化（从 WorkBuddy 20+ 次实战经验回流）
- 可视化多轨时间线编辑器（Web UI，基于 MLT/Shotcut）
- 失败路径诊断文档（9 大类已知环境坑 + 修复方案）
- TTS 预检机制（edge-tts 文案长度自动探测，消灭 `ValueError: target duration`）
- 残留进程自动清理（serve_editor 端口争抢修复）

### 改进
- 泛化所有硬编码路径，改用环境变量
- 管道启动器 (`video_pipeline.py`) 稳定性增强
- BGM 生成从 Meta MusicGen 本地部署方案

### 鸣谢
- [browser-use/video-use](https://github.com/browser-use/video-use) 原始项目
- [Linux.do](https://linux.do) 社区
