"""Explicit opt-in OpenAI Chat Completions transport for planning only.

No default model, no automatic retries, no tool calls or network destinations
derived from source. Existing reviewer uses Chat Completions as well.
"""
from contextlib import asynccontextmanager
import json
import os
import re
import httpx

from .model import ModelReply, ProviderError

URL = "https://api.openai.com/v1/chat/completions"
MAX_HTTP_BYTES = 128 * 1024


class OpenAIPlanner:
    def __init__(self, client: httpx.AsyncClient, api_key: str, model: str, *, permit_source_egress=False):
        if permit_source_egress is not True:
            raise ValueError("Explicit source egress approval required")
        if (not isinstance(api_key,str) or not api_key or len(api_key)>4096
                or not isinstance(model,str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,160}",model)
                or any(ord(ch)<33 or ord(ch)>126 for ch in api_key)):
            raise ValueError("Invalid model configuration")
        self._client, self._api_key, self.model = client, api_key, model

    async def complete(self, messages, schema, max_output_tokens, timeout):
        body = {
            "model": self.model, "messages": messages, "store": False,
            "max_completion_tokens": max_output_tokens,
            "response_format": {"type": "json_schema", "json_schema": {
                "name": "projectx_phase4_plan", "strict": True, "schema": schema,
            }},
        }
        try:
            async with self._client.stream(
                "POST", URL, json=body, headers={"Authorization":"Bearer "+self._api_key, "Accept-Encoding":"identity"},
                follow_redirects=False, timeout=httpx.Timeout(timeout),
            ) as response:
                if response.status_code != 200:
                    raise ProviderError("http_failure")
                if response.headers.get("Content-Encoding", "identity").lower() != "identity":
                    raise ProviderError("unsupported_encoding")
                data = bytearray()
                async for chunk in response.aiter_bytes(chunk_size=8192):
                    if len(data) + len(chunk) > MAX_HTTP_BYTES:
                        raise ProviderError("response_budget")
                    data.extend(chunk)
            payload = json.loads(data)
            usage, choices = payload["usage"], payload["choices"]
            if not isinstance(choices,list) or len(choices) != 1:
                raise ProviderError("response_shape")
            choice = choices[0]
            message = choice["message"]
            if choice["finish_reason"] != "stop" or message.get("refusal") or message.get("tool_calls"):
                raise ProviderError("incomplete_or_refused")
            counts = (usage["prompt_tokens"], usage["completion_tokens"], usage["total_tokens"])
            if (any(type(n) is not int or n <= 0 for n in counts) or sum(counts[:2]) != counts[2]
                    or not isinstance(message["content"],str)):
                raise ProviderError("invalid_usage_or_content")
            return ModelReply(message["content"], counts[0], counts[1])
        except ProviderError:
            raise
        except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
            raise ProviderError("transport_or_response_failure") from None


@asynccontextmanager
async def configured_openai(*, permit_source_egress=False):
    """Operator-only composition; no environment read or network by default."""
    if permit_source_egress is not True:
        raise ValueError("Explicit source egress approval required")
    async with httpx.AsyncClient(trust_env=False, follow_redirects=False) as client:
        yield OpenAIPlanner(client, os.environ.get("OPENAI_API_KEY", ""),
                            os.environ.get("PROJECTX_PHASE4_MODEL", ""),
                            permit_source_egress=True)
