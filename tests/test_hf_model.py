"""Model backend of PREREG-E0 sections 5.1 and 5.2.

The first group uses stand-ins for tokenizer and model and runs everywhere. The second group
drives the real ``generate`` of ``transformers`` with a scripted language model and a
character tokenizer built in memory: no download, no GPU, no weights.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

import pytest

from evals import prompts
from evals.agents import AgentView, BaselineAgent, TokenBudget
from evals.hf_model import (
    MODEL_NAME,
    QUANTISATION,
    TransformersModel,
    package_versions,
    resolve_commit,
)
from evals.model import Message, Model

MESSAGES = [Message("system", "Rules."), Message("user", "You see a coin.")]


class FakeEncoding(dict[str, Any]):
    device: str | None = None

    def to(self, device: str) -> FakeEncoding:
        self.device = device
        return self


class FakeTokenizer:
    """A token is a whitespace-separated word."""

    def apply_chat_template(
        self, conversation: list[dict[str, str]], tokenize: bool, add_generation_prompt: bool
    ) -> str:
        assert tokenize is False and add_generation_prompt is True
        turns = "".join(f"<{m['role']}> {m['content']} " for m in conversation)
        return turns + "<assistant> "

    def __call__(
        self, text: str, return_tensors: str | None = None, add_special_tokens: bool = True
    ) -> FakeEncoding:
        assert add_special_tokens is False
        words = text.split()
        return FakeEncoding(input_ids=[words] if return_tensors == "pt" else words)

    def decode(self, tokens: list[str], skip_special_tokens: bool = False) -> str:
        assert skip_special_tokens is True
        return " ".join(tokens)


class FakeLanguageModel:
    device = "cuda:0"

    def __init__(self, continuation: list[str]) -> None:
        self._continuation = continuation
        self.calls: list[dict[str, Any]] = []

    def generate(self, input_ids: list[list[str]], **options: Any) -> list[list[str]]:
        self.calls.append({"input_ids": input_ids, **options})
        return [input_ids[0] + self._continuation[: options["max_new_tokens"]]]


def backend(continuation: list[str]) -> tuple[TransformersModel, FakeLanguageModel]:
    language_model = FakeLanguageModel(continuation)
    return TransformersModel(FakeTokenizer(), language_model, "fake"), language_model


def test_prompt_is_the_chat_template_followed_by_the_prefill() -> None:
    model, _ = backend([])
    text = model.prompt_text(MESSAGES, prompts.PREFILL)
    assert text == '<system> Rules. <user> You see a coin. <assistant> {"command": "'
    assert model.count_prompt_tokens(MESSAGES, prompts.PREFILL) == len(text.split())


def test_decoding_is_greedy_with_no_repetition_penalty() -> None:
    model, language_model = backend(["take", 'coin"'])
    model.complete(MESSAGES, prompts.PREFILL, prompts.MAX_NEW_TOKENS, prompts.STOP)
    options = language_model.calls[0]
    assert options["do_sample"] is False and options["repetition_penalty"] == 1.0
    assert options["max_new_tokens"] == 24 and options["stop_strings"] == ['"', "\n"]
    assert (options["temperature"], options["top_p"], options["top_k"]) == (None, None, None)
    assert isinstance(options["tokenizer"], FakeTokenizer)


def test_completion_holds_only_new_tokens_and_counts_both_sides() -> None:
    model, _ = backend(["take", 'coin"'])
    completion = model.complete(MESSAGES, prompts.PREFILL, prompts.MAX_NEW_TOKENS, prompts.STOP)
    assert completion.text == 'take coin"'
    assert completion.completion_tokens == 2
    assert completion.prompt_tokens == model.count_prompt_tokens(MESSAGES, prompts.PREFILL)
    assert prompts.parse_command(completion.text) == "take coin"


def test_backend_serves_the_baselines_and_is_seeded() -> None:
    seeds: list[int] = []
    language_model = FakeLanguageModel(['look"'])
    model: Model = TransformersModel(FakeTokenizer(), language_model, "fake", seeds.append)
    model.seed(101)
    assert seeds == [101] and model.identifier == "fake"
    budget = TokenBudget(cap=10_000)
    view = AgentView("Find the coin.", ("look",), (), "You are in the hall.")
    assert BaselineAgent(model, budget, retries=0).act(view, bool) == "look"
    assert budget.used > 0


def test_model_and_quantisation_are_those_of_the_preregistration() -> None:
    assert MODEL_NAME == "Qwen/Qwen2.5-3B-Instruct"
    assert "NF4 4-bit" in QUANTISATION and "float16" in QUANTISATION
    assert set(package_versions()) == {
        "torch",
        "transformers",
        "bitsandbytes",
        "accelerate",
        "huggingface-hub",
    }


HAS_TRANSFORMERS = all(
    importlib.util.find_spec(name) is not None for name in ("torch", "transformers", "tokenizers")
)
needs_transformers = pytest.mark.skipif(
    not HAS_TRANSFORMERS, reason="torch and transformers are not installed (extra 'model')"
)
CHATML = (
    "{% for message in messages %}<|im_start|>{{ message['role'] }}\n"
    "{{ message['content'] }}<|im_end|>\n{% endfor %}"
    "{% if add_generation_prompt %}<|im_start|>assistant\n{% endif %}"
)


def scripted_backend(script: str) -> TransformersModel:
    """Real ``generate`` over a model that emits ``script`` one character at a time."""
    import torch
    from tokenizers import Regex, Tokenizer, decoders, models, pre_tokenizers
    from transformers import (
        GenerationMixin,
        PretrainedConfig,
        PreTrainedModel,
        PreTrainedTokenizerFast,
    )
    from transformers.modeling_outputs import CausalLMOutput

    characters = [chr(code) for code in range(32, 127)] + ["\n"]
    vocabulary = {token: index for index, token in enumerate(["<unk>", *characters])}
    raw = Tokenizer(models.WordLevel(vocabulary, unk_token="<unk>"))
    raw.pre_tokenizer = pre_tokenizers.Split(Regex(r"[\s\S]"), "isolated")
    raw.decoder = decoders.Fuse()
    tokenizer = PreTrainedTokenizerFast(
        tokenizer_object=raw,
        unk_token="<unk>",
        eos_token="<|im_end|>",
        pad_token="<|im_end|>",
        additional_special_tokens=["<|im_start|>"],
    )
    tokenizer.chat_template = CHATML
    script_ids = tokenizer(script, add_special_tokens=False)["input_ids"]

    class ScriptedConfig(PretrainedConfig):  # type: ignore[misc]
        model_type = "scripted"

    class ScriptedModel(PreTrainedModel, GenerationMixin):  # type: ignore[misc]
        config_class = ScriptedConfig

        def __init__(self, config: Any) -> None:
            super().__init__(config)
            self.anchor = torch.nn.Parameter(torch.zeros(1))
            self.position = 0

        def forward(self, input_ids: Any = None, **unused: Any) -> Any:
            logits = torch.full((1, input_ids.shape[1], len(tokenizer)), -1e9)
            logits[0, -1, script_ids[min(self.position, len(script_ids) - 1)]] = 0.0
            self.position += 1
            return CausalLMOutput(logits=logits)

        def generate(self, input_ids: Any = None, **options: Any) -> Any:
            self.position = 0
            return super().generate(input_ids=input_ids, **options)

    config = ScriptedConfig(vocab_size=len(tokenizer), num_hidden_layers=1, use_cache=False)
    config.eos_token_id = config.pad_token_id = tokenizer.eos_token_id
    return TransformersModel(tokenizer, ScriptedModel(config), "scripted")


@pytest.mark.transformers
@needs_transformers
def test_real_generate_stops_at_the_closing_quote_despite_the_prefill() -> None:
    model = scripted_backend('take coin"} and this must never be generated')
    completion = model.complete(MESSAGES, prompts.PREFILL, prompts.MAX_NEW_TOKENS, prompts.STOP)
    assert completion.text == 'take coin"'
    assert completion.completion_tokens == len('take coin"')
    assert completion.prompt_tokens == model.count_prompt_tokens(MESSAGES, prompts.PREFILL)
    assert model.prompt_text(MESSAGES, prompts.PREFILL).endswith('assistant\n{"command": "')


@pytest.mark.transformers
@needs_transformers
def test_a_revision_is_resolved_to_its_commit_hash(tmp_path: Path) -> None:
    """Against a model cache built by hand, so no network is used."""
    commit = "0123456789abcdef0123456789abcdef01234567"
    repository = tmp_path / "models--some-org--some-model"
    (repository / "snapshots" / commit).mkdir(parents=True)
    (repository / "refs").mkdir()
    (repository / "refs" / "main").write_text(commit, encoding="utf-8")
    offline: dict[str, Any] = {"cache_dir": str(tmp_path), "local_files_only": True}
    assert resolve_commit("some-org/some-model", **offline) == commit
    assert resolve_commit("some-org/some-model", "main", **offline) == commit
    assert resolve_commit("some-org/some-model", commit, **offline) == commit


@pytest.mark.transformers
@needs_transformers
def test_real_generate_stops_at_a_newline_and_at_the_token_limit() -> None:
    at_newline = scripted_backend("look\nignored")
    completion = at_newline.complete(MESSAGES, prompts.PREFILL, 24, prompts.STOP)
    assert prompts.parse_command(completion.text) == "look" and completion.completion_tokens == 5
    endless = scripted_backend("a" * 60)
    assert endless.complete(MESSAGES, prompts.PREFILL, 24, prompts.STOP).completion_tokens == 24
