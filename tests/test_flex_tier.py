"""B-105 / EXP-019: the half-price "flex" tier for unpublished configs only. Offline; synthetic only."""
import asyncio
from dataclasses import replace
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

import main
from forecast_engine import llm as llm_mod
from forecast_engine.clock import FixedClock
from forecast_engine.config import (DEFAULT_CONFIG, SHADOW_CONFIGS, TOURNAMENT_BASE_CONFIG, TOURNAMENT_CONFIG, WIDE_CONFIG,
                                    ForecasterSpec)
from forecast_engine.core import forecast, service_tier_for
from forecast_engine.llm import OpenRouterClient
from forecast_engine.records import RecordWriter
from forecast_engine.schema import LlmCall, QuestionSnapshot, ResearchBundle, ResearchItem

AS_OF = datetime(2026, 11, 29, 12, 0, tzinfo=timezone.utc)
CARBON = "google/gemini-4-carbon"


def _q(qid):
    return QuestionSnapshot(question_id=qid, post_id=qid, question_type="binary", question_text="Will X happen?",
                            resolution_criteria="Yes if X.")


def _bundle():
    return ResearchBundle(as_of=AS_OF, providers=["test"], items=[ResearchItem(source="test", text="News.")], calls=[])


class TierLlm:
    """Takes service_tier, records what each call asked for."""

    def __init__(self):
        self.tiers = []

    async def complete(self, *, model, prompt, purpose, max_tokens, reasoning_effort=None, service_tier=None):
        self.tiers.append(service_tier)
        return LlmCall(purpose=purpose, provider="openrouter", model=model, params={}, prompt=prompt, requested_at=AS_OF,
                       output="Probability: 40%", tokens_in=1, tokens_out=1, cost_usd=0.001)


class PlainLlm:
    """An older client without the argument: must keep working for every standard config."""

    async def complete(self, *, model, prompt, purpose, max_tokens, reasoning_effort=None):
        return LlmCall(purpose=purpose, provider="openrouter", model=model, params={}, prompt=prompt, requested_at=AS_OF,
                       output="Probability: 40%", tokens_in=1, tokens_out=1, cost_usd=0.001)


def test_no_published_config_uses_flex_and_only_carbon_shadow_does():
    for cfg in (DEFAULT_CONFIG, TOURNAMENT_BASE_CONFIG, TOURNAMENT_CONFIG, WIDE_CONFIG):
        assert not cfg.uses_flex()
    flex = {n for n, c in SHADOW_CONFIGS.items() if c.uses_flex()}
    assert flex == {"challenger-gemini-4-carbon"}
    (spec,) = SHADOW_CONFIGS["challenger-gemini-4-carbon"].forecasters
    assert (spec.model, spec.service_tier, spec.standard_every) == (CARBON, "flex", 5)


def test_standard_specs_keep_their_old_dict():
    assert "service_tier" not in DEFAULT_CONFIG.to_dict()["forecasters"][0]  # so every old config_hash() is unchanged


def test_every_fifth_question_stays_standard():
    spec = ForecasterSpec(CARBON, service_tier="flex", standard_every=5)
    tiers = [service_tier_for(spec, _q(i)) for i in range(1, 21)]
    assert tiers.count(None) == 4 and tiers.count("flex") == 16
    assert service_tier_for(spec, _q(10)) is None and service_tier_for(spec, _q(11)) == "flex"
    assert service_tier_for(ForecasterSpec(CARBON), _q(11)) is None


def test_forecast_passes_the_tier_only_when_asked():
    cfg = SHADOW_CONFIGS["challenger-gemini-4-carbon"]
    fake = TierLlm()
    asyncio.run(forecast(_q(11), FixedClock(AS_OF), _bundle(), replace(cfg, polarity_check_model=None), fake))
    asyncio.run(forecast(_q(10), FixedClock(AS_OF), _bundle(), replace(cfg, polarity_check_model=None), fake))
    assert fake.tiers == ["flex", None]
    rec = asyncio.run(forecast(_q(11), FixedClock(AS_OF), _bundle(), replace(DEFAULT_CONFIG, polarity_check_model=None),
                               PlainLlm()))
    assert rec.aggregate == pytest.approx(0.4)


def _client(responses):
    """OpenRouterClient whose HTTP call returns/raises the given items in order; returns (client, seen request kwargs)."""
    client = OpenRouterClient(FixedClock(AS_OF), api_key="test")
    seen, queue = [], list(responses)

    async def create(**kw):
        seen.append(kw)
        item = queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    async def no_sleep(s):
        seen.append({"slept": s})

    client._client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    client._sleep = no_sleep
    return client, seen


def _resp(tier):
    return SimpleNamespace(id="g", model=CARBON, model_extra={"provider": "Google AI Studio", "service_tier": tier},
                           choices=[SimpleNamespace(message=SimpleNamespace(content="Probability: 30%"), finish_reason="stop")],
                           usage=SimpleNamespace(prompt_tokens=1, completion_tokens=1, model_extra={"cost": 0.001}))


def test_flex_request_body_and_served_tier():
    client, seen = _client([_resp("flex")])
    call = asyncio.run(client.complete(model=CARBON, prompt="p", purpose="forecast", max_tokens=10, service_tier="flex"))
    assert seen[0]["extra_body"]["service_tier"] == "flex" and seen[0]["timeout"] == llm_mod.FLEX_TIMEOUT_S
    assert call.extra["service_tier"] == "flex" and call.extra["flex_attempts"] == 1 and "flex_fallback" not in call.extra
    assert call.params["service_tier"] == "flex"


def test_standard_request_has_no_tier():
    client, seen = _client([_resp(None)])
    call = asyncio.run(client.complete(model=CARBON, prompt="p", purpose="forecast", max_tokens=10))
    assert "service_tier" not in seen[0]["extra_body"] and "timeout" not in seen[0]
    assert "service_tier" not in call.extra and "service_tier" not in call.params


def test_refused_flex_retries_once_then_falls_back_to_standard():
    busy = RuntimeError("Error code: 429 - temporarily rate-limited")
    client, seen = _client([busy, busy, _resp(None)])
    call = asyncio.run(client.complete(model=CARBON, prompt="p", purpose="forecast", max_tokens=10, service_tier="flex"))
    assert {"slept": llm_mod.FLEX_RETRY_WAIT_S} in seen
    reqs = [s for s in seen if "extra_body" in s]
    assert [r["extra_body"].get("service_tier") for r in reqs] == ["flex", "flex", None]
    assert call.error is None and call.output == "Probability: 30%"
    assert call.extra["flex_fallback"] is True and len(call.extra["flex_errors"]) == 2


def test_refused_once_then_served_on_retry():
    client, seen = _client([RuntimeError("429"), _resp("flex")])
    call = asyncio.run(client.complete(model=CARBON, prompt="p", purpose="forecast", max_tokens=10, service_tier="flex"))
    assert call.extra["flex_attempts"] == 2 and len(call.extra["flex_errors"]) == 1 and "flex_fallback" not in call.extra


def test_unknown_tier_is_refused():
    client, _ = _client([])
    with pytest.raises(ValueError):
        asyncio.run(client.complete(model=CARBON, prompt="p", purpose="forecast", max_tokens=10, service_tier="priority"))


def test_engine_refuses_a_published_config_with_flex(tmp_path):
    flex_cfg = replace(TOURNAMENT_CONFIG, forecasters=(ForecasterSpec(CARBON, service_tier="flex"),))
    for kw in ({"cfg": flex_cfg}, {"cfg": TOURNAMENT_CONFIG, "fallback_cfg": flex_cfg}):
        with pytest.raises(ValueError, match="flex"):
            main.EngineBot(clock=FixedClock(AS_OF), llm=PlainLlm(), writer=RecordWriter("run", root=tmp_path),
                           publish=False, max_run_cost_usd=1, **kw)
    # shadows may use it
    main.EngineBot(clock=FixedClock(AS_OF), cfg=TOURNAMENT_CONFIG, llm=PlainLlm(), writer=RecordWriter("run", root=tmp_path),
                   publish=False, max_run_cost_usd=1, shadows=SHADOW_CONFIGS)
