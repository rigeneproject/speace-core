"""Model backend on Hugging Face ``transformers`` (PREREG-E0 sections 5.1 and 5.2).

Qwen2.5-3B-Instruct in 4-bit NF4 on one GPU, greedy decoding, no repetition penalty. The
heavy packages are imported only by ``TransformersModel.load``; the class itself works with
any tokenizer and model objects of the same shape, which is how it is tested without a GPU.
"""

from __future__ import annotations

import threading
from collections.abc import Callable, Sequence
from importlib import metadata
from typing import Any

from evals.model import Completion, Message

MODEL_NAME = "Qwen/Qwen2.5-3B-Instruct"
QUANTISATION = "bitsandbytes NF4 4-bit, compute dtype float16, double quantisation off"
PACKAGES = ("torch", "transformers", "bitsandbytes", "accelerate", "huggingface-hub")


def resolve_commit(name: str, revision: str | None = None, **options: Any) -> str:
    """Commit hash a model revision points to; the default branch when ``revision`` is None.

    The hash is what the artifacts record (R19). Loading by hash also keeps tokenizer and
    weights on the same repository state and lets later loads be served from the cache.
    """
    from huggingface_hub import resolve_revision

    return str(resolve_revision(name, revision=revision, **options).resolved)


def package_versions() -> dict[str, str]:
    """Installed versions of the model packages, for the artifact metadata (R19)."""
    versions = {}
    for package in PACKAGES:
        try:
            versions[package] = metadata.version(package)
        except metadata.PackageNotFoundError:
            versions[package] = "not installed"
    return versions


class TransformersModel:
    def __init__(
        self,
        tokenizer: Any,
        model: Any,
        identifier: str,
        seeder: Callable[[int], None] = lambda seed: None,
    ) -> None:
        self._tokenizer = tokenizer
        self._model = model
        self._identifier = identifier
        self._seeder = seeder
        # One model instance, one call at a time (R20).
        self._semaphore = threading.Semaphore(1)

    @classmethod
    def load(cls, name: str = MODEL_NAME, revision: str | None = None) -> TransformersModel:
        """Load the quantised model on GPU 0. Fails if no CUDA device is available."""
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig
        from transformers.utils import logging as transformers_logging

        transformers_logging.disable_progress_bar()  # keeps redirected output readable
        if not torch.cuda.is_available():
            raise RuntimeError(
                "no CUDA device: the preregistered model runs in 4-bit on a GPU. "
                f"torch {torch.__version__} was built for CUDA {torch.version.cuda}; "
                "an older NVIDIA driver cannot serve it and must be updated."
            )
        quantisation = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_compute_dtype=torch.float16,
            bnb_4bit_use_double_quant=False,
        )
        commit = resolve_commit(name, revision)
        tokenizer = AutoTokenizer.from_pretrained(name, revision=commit)
        model = AutoModelForCausalLM.from_pretrained(
            name, revision=commit, quantization_config=quantisation, device_map={"": 0}
        )
        model.eval()

        def seeder(seed: int) -> None:
            torch.manual_seed(seed)
            torch.cuda.manual_seed_all(seed)

        return cls(tokenizer, model, f"{name}@{commit}; {QUANTISATION}", seeder)

    @property
    def identifier(self) -> str:
        return self._identifier

    def seed(self, seed: int) -> None:
        self._seeder(seed)

    def prompt_text(self, messages: Sequence[Message], prefill: str) -> str:
        """The model's own chat template, then the prefilled start of the assistant turn."""
        conversation = [{"role": m.role, "content": m.content} for m in messages]
        templated = self._tokenizer.apply_chat_template(
            conversation, tokenize=False, add_generation_prompt=True
        )
        return str(templated) + prefill

    def count_prompt_tokens(self, messages: Sequence[Message], prefill: str) -> int:
        text = self.prompt_text(messages, prefill)
        return len(self._tokenizer(text, add_special_tokens=False)["input_ids"])

    def complete(
        self, messages: Sequence[Message], prefill: str, max_new_tokens: int, stop: tuple[str, ...]
    ) -> Completion:
        text = self.prompt_text(messages, prefill)
        with self._semaphore:
            encoded = self._tokenizer(text, return_tensors="pt", add_special_tokens=False)
            encoded = encoded.to(self._model.device)
            prompt_tokens = len(encoded["input_ids"][0])
            output = self._model.generate(
                **encoded,
                do_sample=False,
                max_new_tokens=max_new_tokens,
                # The model's generation config sets sampling values and a repetition
                # penalty; the preregistration fixes greedy decoding with no penalty.
                repetition_penalty=1.0,
                temperature=None,
                top_p=None,
                top_k=None,
                stop_strings=list(stop),
                tokenizer=self._tokenizer,
            )
        generated = output[0][prompt_tokens:]
        decoded = self._tokenizer.decode(generated, skip_special_tokens=True)
        return Completion(str(decoded), prompt_tokens, len(generated))
