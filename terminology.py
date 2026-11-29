import re


TERMS = (
    "AMD", "ROCm", "Ryzen", "Radeon", "Instinct", "EPYC", "RDNA", "CDNA", "HIP", "HSA",
    "MI300X", "MI325X", "MI350X", "MI355X", "MI400", "XDNA", "PyTorch", "ONNX", "vLLM",
    "Triton", "OpenCL", "Vulkan", "DirectML", "GPU", "NPU", "CPU", "VRAM", "HBM",
    "FP16", "BF16", "FP8", "INT8", "INT4", "PCIe", "CUDA", "LLM",
)
CANONICAL = {term.lower(): term for term in TERMS}
TERM_PATTERN = re.compile(r"(?<![A-Za-z0-9])(?:" + "|".join(map(re.escape, TERMS)) +
                          r")(?![A-Za-z0-9])", re.IGNORECASE)
NUMBER_TAG = re.compile(r"[\[【(（]\s*([0-9][0-9,，\s]*)[\]】)）]")


def normalize_terms(text):
    return TERM_PATTERN.sub(lambda match: CANONICAL[match[0].lower()], text)


def recognition_terms(text):
    text = re.sub(r"\b(?:ROCK[- ]?M|ROCK['’]EM|ROCKUM|R[. ]+O[. ]+C[. ]+M)\b", "ROCm", text, flags=re.I)
    text = re.sub(r"\bA[. ]+M[. ]+D\b", "AMD", text, flags=re.I)
    text = re.sub(r"\bAMD\s+Risen\b", "AMD Ryzen", text, flags=re.I)
    return normalize_terms(text)


def named_terms(text):
    return tuple(dict.fromkeys(CANONICAL[m[0].lower()] for m in TERM_PATTERN.finditer(text)))


def protect_terms(text):
    # The offline translator preserves numbered references much more often than unfamiliar names.
    replacements = {}
    next_id = 91001

    def replace(match):
        nonlocal next_id
        while str(next_id) in text:
            next_id += 1
        key = str(next_id)
        next_id += 1
        replacements[key] = CANONICAL[match[0].lower()]
        return f"[{key}]"

    return TERM_PATTERN.sub(replace, text), replacements


def restore_terms(text, replacements):
    def replace(match):
        stripped = re.sub(r"[^0-9]", "", match[1])
        return replacements.get(stripped, match[0])

    return NUMBER_TAG.sub(replace, text)
