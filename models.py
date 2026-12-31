"""Choose, download and open the local Whisper model."""

import logging
import os
import shutil
import threading
import time
from dataclasses import dataclass
from pathlib import Path

# Plain HTTP writes steadily to disk, which keeps the progress bar honest.
os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")

import numpy as np  # noqa: E402

from recorder import SAMPLE_RATE  # noqa: E402

BASE = Path(__file__).resolve().parent
FILES = ["config.json", "preprocessor_config.json", "model.bin", "tokenizer.json", "vocabulary.*"]
log = logging.getLogger("whisper_brew")


@dataclass(frozen=True)
class Model:
    folder: str
    repo: str
    revision: str  # Pinned so that every install gets the same files
    size: int      # Download size in bytes
    bin_size: int  # Size of model.bin, to find files that were cut short

    @property
    def path(self):
        return BASE / self.folder

    def is_ready(self):
        file = self.path / "model.bin"
        return file.is_file() and file.stat().st_size == self.bin_size


GPU_MODEL = Model("model", "mobiuslabsgmbh/faster-whisper-large-v3-turbo",
                  "0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf", 1_621_666_000, 1_617_884_929)
CPU_MODEL = Model("model-small", "Systran/faster-whisper-small",
                  "536b0662742c02347bc0e980a01041f333bce120", 486_212_000, 483_546_902)


def choose(device):
    """Return the best model for this PC."""
    if device == "auto":
        import ctranslate2
        device = "cuda" if ctranslate2.get_cuda_device_count() else "cpu"
    return GPU_MODEL if device == "cuda" else CPU_MODEL


def any_ready():
    return GPU_MODEL.is_ready() or CPU_MODEL.is_ready()


def download(model, on_progress):
    """Download to a partial folder, then move the files. A retry can resume."""
    from faster_whisper.utils import disabled_tqdm
    from huggingface_hub import snapshot_download
    partial = BASE / f"{model.folder}.partial"
    done = threading.Event()

    def watch():
        while not done.wait(0.3):
            try:
                size = sum(f.stat().st_size for f in partial.rglob("*") if f.is_file())
            except OSError:  # A file moved while we were counting
                continue
            on_progress(min(size, model.size))

    threading.Thread(target=watch, daemon=True).start()
    try:
        snapshot_download(model.repo, revision=model.revision, local_dir=partial,
                          allow_patterns=FILES, tqdm_class=disabled_tqdm)
    finally:
        done.set()
    model.path.mkdir(exist_ok=True)
    # model.bin goes last because its presence marks the model as ready.
    files = [f for f in partial.iterdir() if f.is_file()]
    for f in sorted(files, key=lambda f: f.name == "model.bin"):
        os.replace(f, model.path / f.name)
    shutil.rmtree(partial, ignore_errors=True)


def open_model(device, language):
    """Return a warm model. "auto" tries the GPU before the CPU."""
    from faster_whisper import WhisperModel
    if device == "auto":
        if choose("auto") is GPU_MODEL and GPU_MODEL.is_ready():
            try:
                return open_model("cuda", language)
            except Exception as e:
                log.warning("GPU unavailable, using the CPU: %s", e)
        return open_model("cpu", language)
    started = time.time()
    best, other = (GPU_MODEL, CPU_MODEL) if device == "cuda" else (CPU_MODEL, GPU_MODEL)
    chosen = best if best.is_ready() else other
    model = WhisperModel(str(chosen.path), device=device,
                         compute_type="float16" if device == "cuda" else "int8")
    # Read the lazy segments so that missing CUDA libraries fail here.
    segs, _ = model.transcribe(np.zeros(SAMPLE_RATE, dtype=np.float32), language=language)
    list(segs)
    log.info("Loaded %s on %s in %.1fs", chosen.folder, device, time.time() - started)
    return model
