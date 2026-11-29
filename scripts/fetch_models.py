import hashlib
import shutil
import sys
import tempfile
import time
import urllib.request
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1] / "models"
MODELS = (
    (
        "whisper", "Systran/faster-whisper-base.en", "3d3d5dee26484f91867d81cb899cfcf72b96be6c",
        "2a166925539a16005f14ff328359f9b9adb9dc4fb631bb3b227526862e93e2ef",
        ("model.bin", "config.json", "tokenizer.json", "vocabulary.txt", "README.md"),
    ),
    (
        "translate", "Zoowr/opus-mt-en-zh-ct2-int8", "ab1bacf09e2b2666025328d0dbf109503df2cf95",
        "327584c20bb83c7e89d595bcfa30b6ef3771c10816f707e892c4bbb1f808a8fb",
        ("model.bin", "config.json", "shared_vocabulary.json", "source.spm", "target.spm",
         "README.md", "LICENSE", "manifest.json"),
    ),
)


def digest(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def download(url, target, expected=None):
    if target.is_file() and (expected is None or digest(target) == expected):
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(3):
        with tempfile.NamedTemporaryFile(dir=target.parent, suffix=".part", delete=False) as scratch:
            temp = Path(scratch.name)
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "OfflineLiveCaptions build"})
            with urllib.request.urlopen(request, timeout=45) as response, temp.open("wb") as output:
                shutil.copyfileobj(response, output)
            if expected and digest(temp) != expected:
                raise ValueError(f"Checksum mismatch: {target.name}")
            temp.replace(target)
            return
        except (OSError, ValueError):
            temp.unlink(missing_ok=True)
            if attempt == 2:
                raise
            time.sleep(attempt + 1)


if __name__ == "__main__":
    for folder, repository, revision, sha, files in MODELS:
        if folder == "whisper" and "--intel" in sys.argv[1:]:
            name = "ggml-base.en-q5_1.bin"
            download("https://huggingface.co/ggerganov/whisper.cpp/resolve/"
                     "5359861c739e955e79d9a303bcbc70fb988958b1/" + name,
                     ROOT / folder / name,
                     "4baf70dd0d7c4247ba2b81fafd9c01005ac77c2f9ef064e00dcf195d0e2fdd2f")
            print("Verified whisper.cpp weights", flush=True)
            continue
        for name in files:
            download(f"https://huggingface.co/{repository}/resolve/{revision}/{name}",
                     ROOT / folder / name, sha if name == "model.bin" else None)
        print(f"Verified {folder} weights", flush=True)
    download("https://raw.githubusercontent.com/openai/whisper/main/LICENSE", ROOT / "whisper" / "LICENSE")
