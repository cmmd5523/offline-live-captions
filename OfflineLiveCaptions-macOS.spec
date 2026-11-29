from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, copy_metadata


root = Path(SPECPATH)
resources = [
    (str(root / "models"), "models"),
    (str(root / "演示音频.wav"), "."),
    (str(root / "开始使用-macOS.txt"), "."),
]
binaries = collect_dynamic_libs("ctranslate2") + collect_dynamic_libs("_sounddevice_data")
native_cli = root / "native" / "whisper-cli"
if native_cli.is_file():
    binaries.append((str(native_cli), "native"))
a = Analysis(
    [str(root / "app.py")],
    pathex=[str(root)],
    binaries=binaries,
    datas=resources + collect_data_files("opencc") + copy_metadata("webrtcvad-wheels"),
    excludes=["overlay"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="OfflineLiveCaptions", console=False,
          argv_emulation=False, upx=False)
files = COLLECT(exe, a.binaries, a.datas, upx=False, name="OfflineLiveCaptions")
app = BUNDLE(
    files,
    name="OfflineLiveCaptions.app",
    bundle_identifier="io.github.cmmd5523.offline-live-captions",
    version="1.1.0",
    info_plist={
        "CFBundleDisplayName": "现场字幕",
        "LSMinimumSystemVersion": "14.0",
        "NSHighResolutionCapable": True,
        "NSMicrophoneUsageDescription": "现场字幕需要麦克风权限，在本机把英语语音翻译成中文字幕。",
    },
)
