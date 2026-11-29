# 现场字幕 · Offline Live Captions

用电脑麦克风听英文，离线显示简体中文字幕和英文原文。透明字幕像桌面歌词一样置顶，支持拖动、调整字号和鼠标穿透。

说话中途的短暂停顿会保留上下文。悬浮字幕先显示待补全的内容，句子结束后更新译文并写入字幕记录。

## 下载

打开 [GitHub Releases](../../releases/latest)，按设备选择压缩包。

| 设备 | 下载文件 |
| --- | --- |
| Windows x64 | `OfflineLiveCaptions-Windows-x64.zip` |
| macOS 14+，Apple 芯片 | `OfflineLiveCaptions-macOS-AppleSilicon.zip` |
| macOS 14+，Intel | `OfflineLiveCaptions-macOS-Intel.zip` |

## 开始使用

1. 完整解压。Windows 打开 `OfflineLiveCaptions.exe`，Mac 打开 `OfflineLiveCaptions.app`。
2. 等待「离线就绪」，点「演示」确认悬浮字幕正常显示。演示使用合成语音。
3. 选好麦克风，点「开始听译」。需要时允许系统的麦克风访问。
4. 声音太小先试「麦克风增益」×2，再试 ×4 或 ×8。音量条变红时降一档。
5. 点「仅看悬浮字幕」可以收起控制窗口。需要回看时，可以导出中英字幕文本。

发布包含语音识别和翻译模型。听译在本机运行，音频只在内存里处理。macOS 包采用临时签名，首次打开可能出现系统提示。

## 更换模型

**识别英语口音**。在「模型设置」下载并选择 `Whisper small.en`。Windows 和 Apple 芯片 Mac 需要约 486 MB，Intel Mac 需要约 190 MB。模型可以离线运行，识别速度取决于电脑性能，也可以切回默认模型。

**用大模型润色**。启动一个本机的 OpenAI 兼容服务，再到「模型设置」填写它的地址和模型名称。例如 Ollama 启动 `qwen3:4b` 后，可用 `http://127.0.0.1:11434/v1` 和 `qwen3:4b`。用 llama.cpp 时填写它监听的本机地址。点「测试连接」，成功后勾选「使用本机大模型结合前 3 句润色」，再保存设置。

字幕会先显示离线译文，本机大模型参考前 3 条英文字幕更新同一条记录。服务不可用或输出漏了需保留的术语时，继续显示离线译文。术语表覆盖 AMD、ROCm、Ryzen、Radeon、Instinct、EPYC 和常用技术缩写，识别和翻译两步都使用术语表。

## 构建

Windows 使用 Python 3.12 和 PowerShell。在仓库目录执行以下命令。

```powershell
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt
.venv/Scripts/python.exe scripts/fetch_models.py
./build.ps1
```

macOS 使用仓库的 GitHub Actions 工作流，分别在 Apple 芯片和 Intel runner 上构建。模型来源和许可证随发布包提供。
