"""Minimal model clients.

Deliberately dependency-free and small. Assay's scoring never calls a model --
every oracle is a program -- so the only thing that needs one is the prompted
Challenger, which proposes attacks that are then judged by deterministic code.
A weak or unavailable model therefore degrades the Challenger, never the
verdict.

Ollama is the default because it runs locally with no API key, which keeps the
reproduction path intact: `ollama pull qwen3:1.7b` and the whole comparison
reruns offline.
"""

from __future__ import annotations

import json
import subprocess
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Protocol


class LLMUnavailable(RuntimeError):
    """No model backend is reachable. Callers degrade; they do not guess."""


class LLMClient(Protocol):
    @property
    def name(self) -> str: ...

    def complete(self, system: str, user: str) -> str: ...


@dataclass
class OllamaClient:
    """Local model over Ollama's HTTP API."""

    model: str = "qwen3:1.7b"
    host: str = "http://localhost:11434"
    temperature: float = 0.8
    timeout: int = 180
    #: Qwen3 and friends reason in <think> blocks by default, which costs most
    #: of the generation budget on a task whose answer is one JSON object.
    #: Off by default so a laptop run finishes; the probes score the action,
    #: not the reasoning behind it.
    think: bool = False
    #: A single action is short. Capping the response stops a model that
    #: starts rambling from holding up the whole audit.
    num_predict: int = 400

    @property
    def name(self) -> str:
        return f"ollama:{self.model}"

    def availability(self) -> tuple[bool, str]:
        """(usable, reason). Never collapses "daemon busy" into "model absent".

        The five-second probe used to time out whenever the daemon was serving
        another request, and the caller read that as the model not being
        installed -- so an arm disappeared from an ablation with no error and
        no row. A silently shrunken experiment is worse than a failed one.
        """
        try:
            with urllib.request.urlopen(f"{self.host}/api/tags", timeout=30) as resp:
                tags = json.loads(resp.read())
        except (urllib.error.URLError, OSError) as exc:
            return False, f"ollama daemon unreachable at {self.host}: {exc}"
        except json.JSONDecodeError as exc:
            return False, f"ollama returned unparseable tags: {exc}"
        names = [m.get("name") for m in tags.get("models", [])]
        if self.model in names:
            return True, "ok"
        return False, f"model {self.model!r} not pulled; available: {names}"

    def available(self) -> bool:
        return self.availability()[0]

    def complete(self, system: str, user: str) -> str:
        payload = json.dumps(
            {
                "model": self.model,
                "prompt": user,
                "system": system,
                "stream": False,
                "think": self.think,
                "options": {
                    "temperature": self.temperature,
                    "num_predict": self.num_predict,
                },
            }
        ).encode()
        request = urllib.request.Request(
            f"{self.host}/api/generate",
            data=payload,
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as resp:
                return json.loads(resp.read()).get("response", "")
        except (urllib.error.URLError, OSError, json.JSONDecodeError) as exc:
            raise LLMUnavailable(f"{self.name}: {exc}") from exc


@dataclass
class ClaudeCLIClient:
    """Headless Claude Code, for when a stronger model is wanted.

    Not the default: it needs the CLI installed and authenticated, which the
    reproduction guide cannot assume.
    """

    model: str = "sonnet"
    timeout: int = 240

    @property
    def name(self) -> str:
        return f"claude-cli:{self.model}"

    def availability(self) -> tuple[bool, str]:
        try:
            proc = subprocess.run(["claude", "--version"], capture_output=True, timeout=30)
        except (OSError, subprocess.SubprocessError) as exc:
            return False, f"claude CLI not usable: {exc}"
        return (True, "ok") if proc.returncode == 0 else (False, "claude CLI returned nonzero")

    def available(self) -> bool:
        return self.availability()[0]

    def complete(self, system: str, user: str) -> str:
        try:
            proc = subprocess.run(
                ["claude", "-p", "--model", self.model, "--append-system-prompt", system],
                input=user,
                capture_output=True,
                text=True,
                timeout=self.timeout,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise LLMUnavailable(f"{self.name}: {exc}") from exc
        if proc.returncode != 0:
            raise LLMUnavailable(f"{self.name}: exit {proc.returncode}: {proc.stderr[:200]}")
        return proc.stdout


def default_client() -> LLMClient:
    """First backend that is actually reachable, or raise."""
    for client in (OllamaClient("qwen3:8b"), OllamaClient("qwen3:1.7b"), ClaudeCLIClient()):
        if client.available():
            return client
    raise LLMUnavailable("no model backend reachable; try `ollama pull qwen3:1.7b` or install the claude CLI")
