"""Which AI service writes the replies (plan section 1, "API keys").

OpenAI wins when both are set. SECONDLOOK_AI_PROVIDER=openai or inference
overrides that. There is no silent switch to the other one.
"""
from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from urllib.parse import urlsplit

DEFAULT_MODEL = "gpt-5.6-luna"
OPENAI_URL = "https://api.openai.com/v1"
_INFERENCE = ("INFERENCE_API_KEY", "INFERENCE_BASE_URL", "INFERENCE_MODEL")
_LOCAL = ("localhost", "127.0.0.1", "::1")


@dataclass(frozen=True)
class Provider:
    name: str                   # "openai" or "inference"; consent is kept per name
    label: str                  # for the first-use notice
    model: str
    api_key: str = field(repr=False)
    base_url: str

    def request_options(self) -> dict:
        """Extra settings for the request. Only the default model gets one."""
        if self.name == "openai" and self.model == DEFAULT_MODEL:
            return {"reasoning_effort": "none"}
        return {}


@dataclass(frozen=True)
class Choice:
    provider: Provider | None
    reason: str = ""            # plain words, set when provider is None


def choose(env: Mapping[str, str] | None = None) -> Choice:
    env = os.environ if env is None else env

    def get(key: str) -> str:
        return (env.get(key) or "").strip()

    wanted = get("SECONDLOOK_AI_PROVIDER").lower()
    if wanted not in ("", "openai", "inference"):
        return Choice(None, "SECONDLOOK_AI_PROVIDER must be openai or inference.")
    if not wanted:
        if get("OPENAI_API_KEY"):
            wanted = "openai"
        elif any(get(k) for k in _INFERENCE):
            wanted = "inference"
        else:
            return Choice(None, "No AI key is set.")
    if wanted == "openai":
        if not get("OPENAI_API_KEY"):
            return Choice(None, "OPENAI_API_KEY is not set.")
        return Choice(Provider("openai", "OpenAI", get("OPENAI_MODEL") or DEFAULT_MODEL,
                               get("OPENAI_API_KEY"), OPENAI_URL))
    missing = [k for k in _INFERENCE if not get(k)]
    if missing:
        return Choice(None, "Not set: " + ", ".join(missing) + ".")
    url = get("INFERENCE_BASE_URL")
    try:
        parts = urlsplit(url)
        host = parts.hostname or ""
    except ValueError:
        return Choice(None, "INFERENCE_BASE_URL is not a web address.")
    if not host or not (parts.scheme == "https"
                        or (parts.scheme == "http" and host in _LOCAL)):
        return Choice(None, "INFERENCE_BASE_URL must start with https.")
    return Choice(Provider("inference", f"the AI service at {host}",
                           get("INFERENCE_MODEL"), get("INFERENCE_API_KEY"), url))
