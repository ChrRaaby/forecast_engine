"""forecast(question, clock, research, config, llm) -> ForecastRecord.

The one entry point shared by the live bot and the M2 harness (ADR-0005). Given the same inputs it makes the same
calls; everything that happened is in the returned record. It never publishes and never reads the system clock.
"""
from __future__ import annotations

import asyncio

from . import guards, parsing, polarity, prompt_versions, research_checks
from .clock import Clock, today_str
from .config import CONFIG_VERSION, BotConfig
from .llm import LlmClient
from .prompts import forecast_prompt
from .schema import ForecasterOutput, ForecastRecord, QuestionSnapshot, ResearchBundle



class ForecastFailed(RuntimeError):
    def __init__(self, message: str, record: ForecastRecord) -> None:
        super().__init__(message)
        self.record = record


async def forecast(
    q: QuestionSnapshot,
    clock: Clock,
    research: ResearchBundle,
    cfg: BotConfig,
    llm: LlmClient,
) -> ForecastRecord:
    # B-75(2): the config's prompt_version picks the prompt. The live version is built by prompts.py (unchanged); any other must be
    # a registered experimental variant, or it is refused here, before any model call.
    build = forecast_prompt if cfg.prompt_version == prompt_versions.LIVE else prompt_versions.variant_builder(cfg.prompt_version)
    research.quality_flags = research_checks.check_bundle(research)  # B-51a: stored only; the prompt text is unchanged
    prompt = build(q, research.as_prompt_text(), today_str(clock))
    calls = await asyncio.gather(
        *[llm.complete(
                model=f.model, prompt=prompt, purpose="forecast", max_tokens=f.max_tokens,
                reasoning_effort=f.reasoning_effort, **_tier_kwargs(f, q),
            ) for f in cfg.forecasters]
    )
    answer = prompt_versions.answer_path(cfg.prompt_version, q)  # None for the live prompt and for prompt-only variants
    outputs = [_parse(q, call, cfg, answer) for call in calls]
    flags: list[str] = []
    if q.question_type == "binary" and cfg.polarity_check_model:
        flags = await _check_polarity(q, outputs, llm, cfg.polarity_check_model)

    record = ForecastRecord(
        config_version=CONFIG_VERSION,
        config_hash=cfg.config_hash(),
        question=q,
        as_of=clock.now(),
        forecasters=outputs,
        aggregate=None,
        aggregation=cfg.aggregation,
        research=research,
        flags=flags,
    )
    ok = [o.prediction for o in outputs if o.ok]
    if len(ok) < cfg.min_successful_forecasters:
        errors = [f"{o.model}: {o.call.error or o.parse_error}" for o in outputs if not o.ok]
        record.errors.append(f"only {len(ok)}/{len(outputs)} forecasters succeeded")
        record.errors.extend(errors)
        raise ForecastFailed(f"only {len(ok)} of {len(outputs)} forecasters succeeded: {errors}", record)

    if cfg.aggregation != "median":
        raise ValueError(f"unknown aggregation {cfg.aggregation!r}")
    if answer is not None:  # an experimental variant with its own answer format (replay/shadow only, ADR-0012)
        record.aggregate = answer.aggregate(q, ok)
    elif q.question_type == "binary":
        record.aggregate = parsing.median_binary(ok)
    elif q.question_type == "multiple_choice":
        record.aggregate = parsing.median_multiple_choice(ok)
    else:
        record.aggregate = parsing.median_numeric(ok)
        record.flags = guards.numeric_flags(record.aggregate, ok, q.lower_bound, q.upper_bound)
    return record


def service_tier_for(f, q: QuestionSnapshot) -> str | None:
    """B-105: the tier this member asks for on this question; deterministic, so a replay asks the same."""
    if f.service_tier != "flex":
        return None
    if f.standard_every and q.question_id % f.standard_every == 0:
        return None  # the standard-tier check sample (EXP-019 follow-up)
    return "flex"


def _tier_kwargs(f, q: QuestionSnapshot) -> dict:
    tier = service_tier_for(f, q)
    return {"service_tier": tier} if tier else {}  # clients without the argument (test fakes, replay) are never handed it


async def _check_polarity(q: QuestionSnapshot, outputs: list[ForecasterOutput], llm: LlmClient, model: str) -> list[str]:
    """Exclude binary members whose final probability refers to NO (or another event); keep members whose check fails."""
    todo = [o for o in outputs if o.prediction is not None]
    results = await asyncio.gather(*[polarity.check_member(q, o.call.output, llm, model) for o in todo])
    flags = []
    for o, (verdict, call) in zip(todo, results):
        o.check = call
        if verdict in ("NO", "OTHER"):
            o.excluded = f"polarity check: final probability refers to {verdict}, not YES"
            flags.append(f"{o.model} excluded: its {o.prediction:.0%} refers to {verdict}, not YES")
        elif verdict is None:
            flags.append(f"{o.model}: polarity check failed ({call.error or 'unparseable'}); member kept")
    return flags


def _parse(q: QuestionSnapshot, call, cfg: BotConfig, answer=None) -> ForecasterOutput:
    out = ForecasterOutput(model=call.model, call=call)
    if call.error:
        return out
    try:
        if answer is not None:
            out.prediction = answer.parse_answer(q, call.output)
        elif q.question_type == "binary":
            out.prediction = parsing.parse_binary(call.output, cfg.binary_clip)
        elif q.question_type == "multiple_choice":
            out.prediction = parsing.parse_multiple_choice(call.output, q.options)
        else:
            out.prediction = parsing.parse_numeric(
                call.output, q.unit_of_measure, allow_point=q.question_type == "discrete"
            )
    except parsing.ParseError as e:
        out.parse_error = str(e)
    return out
