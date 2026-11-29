"""Thin async client for OpenRouter chat completions that records tokens and the provider-reported cost."""
from __future__ import annotations

import asyncio
import os
import time
from collections.abc import Mapping
from typing import Protocol

from openai import AsyncOpenAI

from .clock import Clock
from .schema import LlmCall

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"


class LlmClient(Protocol):
    async def complete(
        self, *, model: str, prompt: str, purpose: str, max_tokens: int, reasoning_effort: str | None = None
    ) -> LlmCall: ...
    # OpenRouterClient also takes service_tier="flex" (B-105); core.forecast passes it only when a config asks for flex.


FLEX_RETRY_WAIT_S = 30.0
FLEX_TIMEOUT_S = 300.0


class OpenRouterClient:
    def __init__(self, clock: Clock, api_key: str | None = None, timeout_s: float = 240.0,
                 pinned_hosts: Mapping[str, str] | None = None) -> None:
        """`pinned_hosts` (B-93, experiment runs only; the live bot passes none): model id -> the one OpenRouter host that may
        serve it, with fallbacks off, so both arms of an experiment run on the same build of an open-weight model."""
        key = api_key or os.getenv("OPENROUTER_API_KEY")
        if not key:
            raise RuntimeError("OPENROUTER_API_KEY is not set")
        self._clock = clock
        self._pins = dict(pinned_hosts or {})
        self._client = AsyncOpenAI(base_url=OPENROUTER_BASE_URL, api_key=key, timeout=timeout_s, max_retries=2)

    async def complete(
        self, *, model: str, prompt: str, purpose: str, max_tokens: int, reasoning_effort: str | None = None,
        service_tier: str | None = None,
    ) -> LlmCall:
        """B-105: service_tier="flex" asks for the half-price tier. A refused flex call is retried once after
        FLEX_RETRY_WAIT_S, then sent on the standard tier, so a shadow never goes missing; call.extra records what happened."""
        if service_tier not in (None, "flex"):
            raise ValueError(f"unsupported service_tier {service_tier!r}")
        if service_tier != "flex":
            return await self._complete(model=model, prompt=prompt, purpose=purpose, max_tokens=max_tokens,
                                        reasoning_effort=reasoning_effort, service_tier=None)
        errors: list[str] = []
        for attempt in range(2):
            call = await self._complete(model=model, prompt=prompt, purpose=purpose, max_tokens=max_tokens,
                                        reasoning_effort=reasoning_effort, service_tier="flex")
            if not call.error or call.output.strip():
                call.extra["flex_attempts"] = attempt + 1
                if errors:
                    call.extra["flex_errors"] = errors
                return call
            errors.append(call.error)
            if attempt == 0:
                await self._sleep(FLEX_RETRY_WAIT_S)
        call = await self._complete(model=model, prompt=prompt, purpose=purpose, max_tokens=max_tokens,
                                    reasoning_effort=reasoning_effort, service_tier=None)
        call.extra.update(flex_fallback=True, flex_errors=errors, tier_requested="flex")
        return call

    async def _sleep(self, s: float) -> None:
        await asyncio.sleep(s)

    async def _complete(
        self, *, model: str, prompt: str, purpose: str, max_tokens: int, reasoning_effort: str | None,
        service_tier: str | None,
    ) -> LlmCall:
        params: dict = {"max_tokens": max_tokens}
        extra_body: dict = {"usage": {"include": True}}  # ask OpenRouter for the exact $ cost in `usage`
        if reasoning_effort:
            params["reasoning_effort"] = reasoning_effort
            extra_body["reasoning"] = {"effort": reasoning_effort}
        pin = self._pins.get(model)
        if pin:
            extra_body["provider"] = {"order": [pin], "allow_fallbacks": False}
        if service_tier:
            extra_body["service_tier"] = service_tier
            params["service_tier"] = service_tier
        call = LlmCall(
            purpose=purpose,
            provider="openrouter",
            model=model,
            params=params,
            prompt=prompt,
            requested_at=self._clock.now(),
        )
        if pin:
            call.extra["pinned_host"] = pin
        start = time.monotonic()
        try:
            resp = await self._client.chat.completions.create(
                model=model,
                messages=[{"role": "user", "content": prompt}],
                max_tokens=max_tokens,
                extra_body=extra_body,
                **({"timeout": FLEX_TIMEOUT_S} if service_tier else {}),
            )
        except Exception as e:  # recorded, not raised: one failed forecaster must not sink the question
            call.error = f"{type(e).__name__}: {e}"
            call.latency_s = time.monotonic() - start
            return call
        call.latency_s = time.monotonic() - start
        call.output = (resp.choices[0].message.content or "") if resp.choices else ""
        call.extra["served_model"] = resp.model
        # Provenance: which host OpenRouter routed this call to (hosts can run different builds of one model) and the call's id.
        # Set only when the response carries them; never guessed.
        upstream = (getattr(resp, "model_extra", None) or {}).get("provider")
        if upstream:
            call.extra["upstream_provider"] = upstream
        if getattr(resp, "id", None):
            call.extra["generation_id"] = resp.id
        call.extra["finish_reason"] = resp.choices[0].finish_reason if resp.choices else None
        served_tier = (getattr(resp, "model_extra", None) or {}).get("service_tier") or getattr(resp, "service_tier", None)
        if service_tier or served_tier not in (None, "default", "standard"):
            call.extra["service_tier"] = served_tier  # B-105: the tier OpenRouter says served the call
        if resp.usage is not None:
            call.tokens_in = resp.usage.prompt_tokens
            call.tokens_out = resp.usage.completion_tokens
            cost = (resp.usage.model_extra or {}).get("cost")
            call.cost_usd = float(cost) if cost is not None else None
        if not call.output.strip():
            call.error = f"empty completion (finish_reason={call.extra['finish_reason']})"
        return call
