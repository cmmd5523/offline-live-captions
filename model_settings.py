import json
import os
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

from scripts.fetch_models import download


ROOT = (Path.home() / "Library" / "Application Support" if sys.platform == "darwin"
        else Path(os.environ.get("LOCALAPPDATA", str(Path.home())))) / "OfflineLiveCaptions"
SETTINGS = ROOT / "models-settings.json"
SMALL_DIR = ROOT / "speech" / "small.en"
CT2_SIZE = 483545366
GGML_SIZE = 190098681
GGML_FILE = "ggml-small.en-q5_1.bin"
CT2_FILES = ("config.json", "tokenizer.json", "vocabulary.txt", "model.bin")


@dataclass(frozen=True)
class ModelSettings:
    local_translation: bool = False
    url: str = "http://127.0.0.1:8080/v1"
    model: str = ""
    strong_speech: bool = False

    @classmethod
    def load(cls):
        try:
            data = json.loads(SETTINGS.read_text(encoding="utf-8"))
            return cls(data.get("local_translation") is True, str(data.get("url", cls.url)),
                       str(data.get("model", "")), data.get("strong_speech") is True)
        except (OSError, ValueError, AttributeError, TypeError):
            return cls()

    def save(self):
        ROOT.mkdir(parents=True, exist_ok=True)
        temp = SETTINGS.with_suffix(".tmp")
        temp.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=2), encoding="utf-8")
        temp.replace(SETTINGS)


def strong_speech_available(native):
    model = SMALL_DIR / (GGML_FILE if native else "model.bin")
    try:
        return model.stat().st_size == (GGML_SIZE if native else CT2_SIZE) and (
            native or all((SMALL_DIR / file).is_file() for file in CT2_FILES)
        )
    except OSError:
        return False


def install_strong_speech(native):
    if native:
        download("https://huggingface.co/ggerganov/whisper.cpp/resolve/"
                 "5359861c739e955e79d9a303bcbc70fb988958b1/" + GGML_FILE + "?download=true", SMALL_DIR / GGML_FILE,
                 "bfdff4894dcb76bbf647d56263ea2a96645423f1669176f4844a1bf8e478ad30")
    else:
        base = "https://huggingface.co/Systran/faster-whisper-small.en/resolve/d1d751a5f8271d482d14ca55d9e2deeebbae577f/"
        for file in CT2_FILES:
            expected = "62b2a45b05ee59acb4a5341b33ee35e041395d378d418a18acfe4c9e768ee37a" if file == "model.bin" else None
            download(base + file + ("?download=true" if expected else ""), SMALL_DIR / file, expected)
