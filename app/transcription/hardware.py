"""Finds out what this computer can do and picks the right speech model for it."""
import ctypes
import functools
import importlib.util
import logging
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

import psutil

from ..media.ffmpeg import NO_WINDOW, find

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Hardware:
    cuda: bool
    gpu_name: str
    vram_gb: float
    ram_gb: float
    cores: int


@dataclass(frozen=True)
class Plan:
    model: str
    device: str
    compute_type: str
    cpu_threads: int


def add_cuda_libraries():
    """Makes the CUDA files that `pip install -r requirements-gpu.txt` puts in the project usable."""
    spec = importlib.util.find_spec("nvidia")
    for root in (spec.submodule_search_locations if spec else None) or []:
        for folder in Path(root).glob("*/bin"):
            if os.name == "nt":
                os.add_dll_directory(str(folder))
                os.environ["PATH"] = f"{folder}{os.pathsep}{os.environ.get('PATH', '')}"
        if os.name != "nt":                                # on Linux, load them once so CTranslate2 finds them
            for name in ("cublas/lib/libcublasLt.so.12", "cublas/lib/libcublas.so.12", "cudnn/lib/libcudnn.so.9"):
                try:
                    ctypes.CDLL(str(Path(root) / name), mode=ctypes.RTLD_GLOBAL)
                except OSError:
                    pass


def _gpu_details() -> tuple[str, float]:
    tool = shutil.which("nvidia-smi")
    if not tool:
        return "NVIDIA GPU", 4.0  # size unknown, so assume a small card
    try:
        out = subprocess.run([tool, "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=15, creationflags=NO_WINDOW).stdout
        name, memory = out.strip().splitlines()[0].rsplit(",", 1)
        return name.strip(), round(float(memory) / 1024, 1)
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return "NVIDIA GPU", 4.0


@functools.lru_cache(maxsize=1)
def detect() -> Hardware:
    add_cuda_libraries()
    cuda = False
    try:
        import ctranslate2
        cuda = ctranslate2.get_cuda_device_count() > 0
    except Exception:
        log.warning("Could not check for a GPU", exc_info=True)
    name, vram = _gpu_details() if cuda else ("", 0.0)
    return Hardware(cuda, name, vram, round(psutil.virtual_memory().total / 1024**3, 1),
                    psutil.cpu_count(logical=False) or os.cpu_count() or 4)


def pick_model(quality: str, hw: Hardware, device: str) -> str:
    """fast / balanced / best mean different models on a GPU and on a CPU."""
    if device == "cuda":
        if hw.vram_gb >= 5:
            return {"fast": "distil-large-v3", "balanced": "large-v3-turbo", "best": "large-v3"}[quality]
        if hw.vram_gb >= 3.5:
            return {"fast": "distil-large-v3", "balanced": "large-v3-turbo", "best": "large-v3-turbo"}[quality]
        return {"fast": "base.en", "balanced": "small.en", "best": "small.en"}[quality]
    if hw.ram_gb < 6:
        return {"fast": "base.en", "balanced": "base.en", "best": "small.en"}[quality]
    return {"fast": "base.en", "balanced": "small.en", "best": "large-v3-turbo"}[quality]


def pick_compute_type(device: str, hw: Hardware, wanted: str) -> str:
    if wanted != "auto":
        return wanted
    if device == "cpu":
        return "int8"
    import ctranslate2
    supported = ctranslate2.get_supported_compute_types("cuda")
    order = ["float16", "int8_float16"] if hw.vram_gb >= 5 else ["int8_float16", "float16"]
    return next((t for t in [*order, "int8_float32", "float32"] if t in supported), "default")


def make_plan(quality: str, config, force_cpu: bool = False) -> Plan:
    hw = detect()
    use_gpu = hw.cuda and not force_cpu and config.WHISPER_DEVICE in ("auto", "cuda")
    device = "cuda" if use_gpu else "cpu"
    model = config.WHISPER_MODEL if config.WHISPER_MODEL != "auto" else pick_model(quality, hw, device)
    wanted = "auto" if force_cpu else config.WHISPER_COMPUTE_TYPE
    return Plan(model, device, pick_compute_type(device, hw, wanted), max(1, min(hw.cores, 12)))


@functools.lru_cache(maxsize=1)
def nvenc_works() -> bool:
    """FFmpeg may list the NVIDIA encoder on computers that can't use it, so try it for real."""
    exe = find("ffmpeg")
    if not exe:
        return False
    try:
        return subprocess.run(
            [exe, "-hide_banner", "-loglevel", "error", "-nostdin", "-f", "lavfi", "-i", "color=s=256x256:r=25",
             "-frames:v", "5", "-c:v", "h264_nvenc", "-f", "null", "-"],
            capture_output=True, timeout=30, creationflags=NO_WINDOW).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False
