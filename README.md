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

## 构建

Windows 使用 Python 3.12 和 PowerShell。在仓库目录执行以下命令。

```powershell
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt
.venv/Scripts/python.exe scripts/fetch_models.py
./build.ps1
```

macOS 使用仓库的 GitHub Actions 工作流，分别在 Apple 芯片和 Intel runner 上构建。模型来源和许可证随发布包提供。
