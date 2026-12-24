"""Optional local Qwen pair scoring. Never download weights during search."""

from typing import Protocol

from app.ml.runtime import Runtime
from app.schemas.search import SearchResult


class Reranker(Protocol):
    def score(self, query: str, candidates: list[SearchResult]) -> list[float]: ...


class QwenReranker:
    model_id = "Qwen/Qwen3-Reranker-0.6B"
    revision = "e61197ed45024b0ed8a2d74b80b4d909f1255473"

    def __init__(self, device="auto"):
        self.runtime = Runtime(device)
        self.model = None
        self.tokenizer = None
        self.batch_size = 4

    def _release(self):
        self.model = None

    def _load(self, device):
        if self.model is None:
            from transformers import AutoModelForCausalLM, AutoTokenizer

            options = dict(revision=self.revision, local_files_only=True, trust_remote_code=False)
            self.tokenizer = AutoTokenizer.from_pretrained(
                self.model_id, padding_side="left", **options
            )
            self.model = (
                AutoModelForCausalLM.from_pretrained(self.model_id, use_safetensors=True, **options)
                .eval()
                .to(device)
            )

    def score(self, query, candidates):
        def run(device):
            self._load(device)
            while True:
                try:
                    return self._score_all(query, candidates, device)
                except (RuntimeError, MemoryError) as exc:
                    if self.batch_size == 1 or (
                        isinstance(exc, RuntimeError) and "out of memory" not in str(exc).lower()
                    ):
                        raise
                    self.batch_size //= 2

        return self.runtime.execute(run, self._release)

    def _score_all(self, query, candidates, device):
        import torch

        tok = self.tokenizer
        # Preserve the final decision prompt even when a long document is clipped.
        prefix = (
            "<|im_start|>system\nDecide whether the Document answers the Query "
            "under the given Instruct. Reply only yes or no.<|im_end|>\n<|im_start|>user\n"
            "<Instruct>: Find Python code that implements the requested behavior.\n<Query>: "
        )
        suffix = tok.encode(
            "<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n", add_special_tokens=False
        )
        head = tok.encode(prefix + query.replace("<|", "< |"), add_special_tokens=False)[:320]
        head += tok.encode("\n<Document>: ", add_special_tokens=False)
        labels = [tok.convert_tokens_to_ids(v) for v in ("no", "yes")]
        scores = []
        with torch.inference_mode():
            for i in range(0, len(candidates), self.batch_size):
                batch = []
                for hit in candidates[i : i + self.batch_size]:
                    doc = f"{hit.file_path} {hit.symbol_name}\n{hit.code}".replace("<|", "< |")
                    tokens = tok.encode(
                        doc,
                        add_special_tokens=False,
                        truncation=True,
                        max_length=1024 - len(head) - len(suffix),
                    )
                    batch.append({"input_ids": head + tokens + suffix})
                inputs = tok.pad(batch, padding=True, return_tensors="pt").to(device)
                logits = self.model(**inputs, use_cache=False, logits_to_keep=1).logits
                scores.extend(logits[:, -1, labels].float().softmax(-1)[:, 1].tolist())
        return scores
