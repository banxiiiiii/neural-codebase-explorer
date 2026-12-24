"""Bounded local inference. The active device never changes the embedding recipe."""

from threading import RLock

INFERENCE = RLock()


def has_cuda():
    try:
        import torch

        return torch.cuda.is_available()
    except (ImportError, RuntimeError, OSError):
        return False


class Runtime:
    def __init__(self, preference="auto", available=has_cuda):
        if preference not in {"auto", "cpu", "cuda"}:
            raise ValueError("NCE_DEVICE must be auto, cpu or cuda")
        self.preference = preference
        self.available = available
        self.device = None
        self.reason = None

    def execute(self, run, release):
        with INFERENCE:
            if self.device is None:
                self.device = "cpu"
                if self.preference != "cpu":
                    if self.available():
                        self.device = "cuda"
                    else:
                        self.reason = "CUDA unavailable"
            try:
                return run(self.device)
            except (RuntimeError, MemoryError, OSError, AssertionError):
                if self.device != "cuda":
                    raise
            # Drop traceback references before retrying the entire operation.
            release()
            self.device = "cpu"
            self.reason = "CUDA operation failed"
            return run("cpu")


def accelerator_memory():
    """Only inspect an existing CUDA context. A status request must not initialize torch."""
    import sys

    torch = sys.modules.get("torch")
    if torch and getattr(torch, "cuda", None) and torch.cuda.is_initialized():
        try:
            return {
                "allocated_mib": torch.cuda.memory_allocated() / 2**20,
                "peak_mib": torch.cuda.max_memory_allocated() / 2**20,
            }
        except RuntimeError:
            return None
    return None
