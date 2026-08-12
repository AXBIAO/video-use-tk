# 贡献指南

欢迎给 video-use-tk 添砖加瓦！不管你是修 bug、加功能、还是改进文档，都先谢了。

## 怎么参与

1. **Fork 仓库**，clone 到本地
2. **开个分支**，名字说清楚要干嘛：`fix/tts-latency`、`feat/batch-export`、`docs/install-guide`
3. **改了东西就跑测试**：`python -m pytest tests/ -v`
4. **提交 PR**，描述里写清楚：改了什么、为什么改、怎么验证的
5. **等 review**，有人看就会回

## 代码风格

- Python：跟着 PEP 8 走，类型注解能用就用
- 文档：中文可以，README 中英混合也行，别太学术
- Commit message：动词开头，别太长。`Add batch render progress bar` > `Added a new feature that shows the progress bar during batch rendering`

## 想加新功能？

先开 Issue 聊一下。做了半天发现方向不对，谁都不爽。

## License

贡献即表示你同意你的代码在 MIT 协议下发布。
