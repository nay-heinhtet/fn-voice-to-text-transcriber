"""faster-whisper wrapper. Loads once, stays warm for instant transcription."""

import ctypes
import glob
import os
import sys


def _preload_cuda_libs():
    """ctranslate2 dlopens cuBLAS/cuDNN. The pip-installed nvidia-* packages
    aren't on the default loader path, so preload them with RTLD_GLOBAL."""
    if sys.platform == "win32":
        site = os.path.join(sys.prefix, "Lib", "site-packages")
        for sub in ("cublas", "cudnn"):
            bindir = os.path.join(site, "nvidia", sub, "bin")
            if os.path.isdir(bindir):
                os.add_dll_directory(bindir)
                for _ in range(2):  # two passes to dodge dependency order
                    for dll in sorted(glob.glob(os.path.join(bindir, "*.dll"))):
                        try:
                            ctypes.CDLL(dll)
                        except OSError:
                            pass
        return
    site = os.path.join(sys.prefix, "lib", f"python{sys.version_info.major}."
                        f"{sys.version_info.minor}", "site-packages")
    patterns = [
        "nvidia/cublas/lib/libcublas.so.*",
        "nvidia/cublas/lib/libcublasLt.so.*",
        "nvidia/cudnn/lib/libcudnn.so.*",
        "nvidia/cudnn/lib/libcudnn_ops.so.*",
        "nvidia/cudnn/lib/libcudnn_cnn.so.*",
        "nvidia/cudnn/lib/libcudnn_adv.so.*",
        "nvidia/cudnn/lib/libcudnn_engines_precompiled.so.*",
        "nvidia/cudnn/lib/libcudnn_engines_runtime_compiled.so.*",
        "nvidia/cudnn/lib/libcudnn_graph.so.*",
        "nvidia/cudnn/lib/libcudnn_heuristic.so.*",
    ]
    for pattern in patterns:
        for lib in sorted(glob.glob(os.path.join(site, pattern))):
            try:
                ctypes.CDLL(lib, mode=ctypes.RTLD_GLOBAL)
            except OSError:
                pass


class Engine:
    def __init__(self, model: str = "small", device: str = "auto",
                 language: str = ""):
        self.language = language or None
        self.device = None
        self.model = self._load(model, device)

    def _load(self, model_name: str, device: str):
        _preload_cuda_libs()
        from faster_whisper import WhisperModel

        attempts = []
        if device in ("auto", "cuda"):
            attempts.append(("cuda", "float16"))
        if device in ("auto", "cpu"):
            attempts.append(("cpu", "int8"))

        last_err = None
        for dev, compute in attempts:
            try:
                m = WhisperModel(model_name, device=dev, compute_type=compute)
                # force real initialization so CUDA failures surface now
                import numpy as np
                list(m.transcribe(np.zeros(1600, dtype=np.float32))[0])
                self.device = dev
                return m
            except Exception as e:  # noqa: BLE001 — any backend failure → next
                last_err = e
        raise RuntimeError(f"Could not load model {model_name!r}: {last_err}")

    def transcribe(self, wav_path) -> str:
        segments, _info = self.model.transcribe(
            str(wav_path),
            language=self.language,
            vad_filter=True,
            beam_size=5,
        )
        return " ".join(s.text.strip() for s in segments).strip()
