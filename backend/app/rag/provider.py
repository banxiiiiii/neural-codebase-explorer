import json
from dataclasses import dataclass
from http.client import HTTPConnection
from threading import Event, Timer
from typing import Protocol


@dataclass(frozen=True)
class LLMConfig:
    provider: str = "disabled"
    model: str = ""
    allow_source: bool = False
    timeout_seconds: int = 30

    def __post_init__(self):
        if self.provider not in {"disabled", "ollama"}:
            raise ValueError("LLM provider must be disabled or ollama")
        if type(self.allow_source) is not bool:
            raise ValueError("LLM source permission must be a boolean")
        if type(self.timeout_seconds) is not int or not 1 <= self.timeout_seconds <= 120:
            raise ValueError("LLM timeout must be an integer between 1 and 120")
        if len(self.model) > 128 or any(ord(char) < 32 for char in self.model):
            raise ValueError("Invalid LLM model name")

    @property
    def enabled(self) -> bool:
        return (
            self.provider == "ollama"
            and bool(self.model.strip())
            and self.allow_source
            and "cloud" not in self.model.lower()
        )


class AnswerProvider(Protocol):
    def generate(self, system: str, evidence: str, schema: dict) -> str: ...


class ProviderUnavailable(RuntimeError):
    pass


class OllamaProvider:
    """Fixed loopback transport; no keys, proxy environment, redirects, pulls or tools."""

    def __init__(self, config: LLMConfig, *, connection_factory=HTTPConnection):
        self.config, self.connection_factory = config, connection_factory

    def generate(self, system: str, evidence: str, schema: dict) -> str:
        if not self.config.enabled:
            raise ProviderUnavailable("Explanations are disabled")
        payload = json.dumps(
            {
                "model": self.config.model,
                "stream": False,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": evidence},
                ],
                "format": schema,
                "options": {"temperature": 0, "num_predict": 1000, "num_ctx": 8192},
            }
        ).encode()
        if len(payload) > 128000:
            raise ProviderUnavailable("Explanation request exceeded its budget")
        connection = self.connection_factory(
            "127.0.0.1", 11434, timeout=self.config.timeout_seconds
        )
        expired, timer = Event(), None
        try:
            connection.connect()
            sock = connection.sock

            def abort():
                expired.set()
                try:
                    import socket

                    sock.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass

            timer = Timer(self.config.timeout_seconds, abort)
            timer.daemon = True
            timer.start()
            connection.request(
                "POST", "/api/chat", body=payload, headers={"Content-Type": "application/json"}
            )
            with connection.getresponse() as response:
                if response.status != 200:
                    raise ProviderUnavailable("Local model service unavailable")
                raw = response.read(65537)
                if expired.is_set() or len(raw) > 65536:
                    raise ProviderUnavailable(
                        "Local model response timed out or exceeded the limit"
                    )
            result = json.loads(raw)
            content = result["message"]["content"]
            if (
                result.get("done") is not True
                or result.get("done_reason") == "length"
                or not isinstance(content, str)
                or len(content.encode()) > 32768
            ):
                raise ProviderUnavailable("Invalid local model completion")
            return content
        except Exception as exc:
            raise ProviderUnavailable("Local model could not generate an explanation") from exc
        finally:
            if timer is not None:
                timer.cancel()
            connection.close()
