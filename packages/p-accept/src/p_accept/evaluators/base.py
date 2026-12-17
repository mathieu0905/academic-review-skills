"""Base classes and resumable JSONL checkpointing for strict-offline LLM evaluators."""

from __future__ import annotations

import hashlib
import io
import json
import re
import threading
import time
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class EvalResponse:
    """Structured response returned by an offline LLM evaluator."""

    model: str
    provider: str
    raw_text: str
    parsed: dict[str, Any] | None = None
    prompt_tokens: int = 0
    completion_tokens: int = 0
    latency_s: float = 0.0
    offline_verified: bool = True
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def extract_json_object(text: str) -> dict[str, Any]:
    """Robustly extract a JSON object from LLM text output."""
    text = text.strip()
    # Direct parse first
    try:
        obj = json.loads(text)
        if isinstance(obj, dict):
            return obj
    except json.JSONDecodeError:
        pass

    # Strip ```json ... ``` fences
    fenced = re.findall(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.DOTALL)
    for block in fenced:
        try:
            obj = json.loads(block)
            if isinstance(obj, dict):
                return obj
        except json.JSONDecodeError:
            continue

    # Outermost braces fallback
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        candidate = text[start : end + 1]
        try:
            obj = json.loads(candidate)
            if isinstance(obj, dict):
                return obj
        except json.JSONDecodeError:
            # Remove trailing commas before } or ]
            cleaned = re.sub(r",\s*([}\]])", r"\1", candidate)
            obj = json.loads(cleaned)
            if isinstance(obj, dict):
                return obj

    raise ValueError(f"Could not extract valid JSON object from model output: {text[:300]!r}")


class CheckpointStore:
    """Thread-safe, append-only JSONL cache for resumable experiment runs."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._cache: dict[str, dict[str, Any]] = {}
        if self.path.exists():
            with self.path.open("rb") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        rec = json.loads(line.decode("utf-8"))
                        key = rec.get("cache_key")
                        if key is not None:
                            self._cache[key] = rec
                    except (json.JSONDecodeError, UnicodeDecodeError):
                        continue

    @staticmethod
    def make_key(*parts: Any) -> str:
        payload = json.dumps(parts, sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:24]

    @staticmethod
    def evaluator_key_parts(evaluator: BaseOfflineEvaluator) -> tuple[str, ...]:
        """Keep the provider/model key unless an adapter supplies extra settings."""
        return (evaluator.provider, evaluator.model, *getattr(evaluator, "cache_options", ()))

    def get(self, key: str) -> dict[str, Any] | None:
        with self._lock:
            return self._cache.get(key)

    def put(self, key: str, record: dict[str, Any]) -> None:
        entry = {"cache_key": key, "saved_at": time.time(), **record}
        line = (json.dumps(entry, ensure_ascii=False) + "\n").encode("utf-8")
        with self._lock:
            with self.path.open("a+b") as f:
                # A stopped run may leave a complete or partial record without a newline.
                if f.seek(0, io.SEEK_END):
                    f.seek(-1, io.SEEK_END)
                    if f.read(1) != b"\n":
                        line = b"\n" + line
                f.write(line)
            self._cache[key] = entry

    def __len__(self) -> int:
        return len(self._cache)


class BaseOfflineEvaluator(ABC):
    """Abstract base class for strict-offline LLM evaluators.

    Subclasses MUST guarantee that the underlying model has zero web search,
    zero browsing, and zero external tool invocation during evaluation.
    """

    provider: str = "unknown"
    model: str = "unknown"
    supports_vision: bool = False

    @abstractmethod
    def complete_json(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        temperature: float = 0.0,
        max_tokens: int = 2048,
        schema_hint: dict[str, Any] | None = None,
        image_paths: list[str | Path] | None = None,
        retries: int = 3,
    ) -> EvalResponse:
        """Run a strictly offline completion and return parsed JSON."""
