"""Live entry point: a thin adapter between Metaculus (via forecasting-tools) and our own core (ADR-0005).

The adapter only fetches questions, converts them to QuestionSnapshots, calls gather_research() and forecast(),
writes records, and (only with --publish) posts the forecast and comment. All forecasting logic lives in
forecast_engine/. Dry-run is the default.

    poetry run python main.py --mode test_questions               # dry run on the bot-testing area
    poetry run python main.py --mode tournament --publish         # what GitHub Actions runs
"""
from __future__ import annotations

import argparse
import asyncio
import logging
import os
import re
import sys
import time
from datetime import timedelta

import dotenv
import requests

from bot_helpers import check_environment, print_run_summary_banner, silence_noisy_dependencies

silence_noisy_dependencies()

from forecasting_tools import (  # noqa: E402
    ApiFilter,
    BinaryQuestion,
    DiscreteQuestion,
    ForecastBot,
    MetaculusClient,
    MetaculusQuestion,
    MultipleChoiceQuestion,
    NumericDistribution,
    NumericQuestion,
    Percentile,
    PredictedOptionList,
)
from forecasting_tools.data_models.data_organizer import DataOrganizer  # noqa: E402
from forecasting_tools.data_models.forecast_report import ForecastReport  # noqa: E402
from forecasting_tools.data_models.multiple_choice_report import PredictedOption  # noqa: E402

from forecast_engine import guards, parsing, prompt_versions, provenance, research_followup, research_v2  # noqa: E402
from forecast_engine.clock import Clock, SystemClock  # noqa: E402
from forecast_engine.config import (  # noqa: E402
    CONFIG_VERSION,
    DEFAULT_CONFIG,
    WIDE_CONFIG,
    DEFAULT_MAX_QUESTIONS_PER_RUN,
    MAX_CONCURRENT_SHADOWS,
    DEFAULT_MAIN_SITE_PER_RUN,
    DEFAULT_MAX_RUN_COST_USD,
    MAIN_SITE_HORIZON_DAYS,
    SHADOW_CONFIGS,
    TOURNAMENT_CONFIG,
    TOURNAMENT_MAX_RUN_COST_USD,
    TOURNAMENT_SEASON,
    TOURNAMENT_SEASON_CAP_USD,
    TOURNAMENT_SEASON_SPEND_BEFORE_LIVE_KEY_USD,
    BotConfig,
)
from forecast_engine.core import ForecastFailed, forecast  # noqa: E402
from forecast_engine.llm import LlmClient, OpenRouterClient  # noqa: E402
from forecast_engine.records import RecordWriter  # noqa: E402
from forecast_engine.retries import RetryLedger  # noqa: E402
from forecast_engine.research import gather_research  # noqa: E402
from forecast_engine.schema import ForecastRecord, QuestionSnapshot, ResearchBundle  # noqa: E402
from forecast_engine.spend import SeasonSpend  # noqa: E402

dotenv.load_dotenv()
logger = logging.getLogger(__name__)

TOURNAMENT_URLS = {
    "tournament": "https://www.metaculus.com/futureeval/",
    "wide": "https://www.metaculus.com/tournament/metaculus-cup-fall-2026/",
    "test_questions": "https://www.metaculus.com/tournament/bot-testing-area/",
}


def to_snapshot(q: MetaculusQuestion) -> QuestionSnapshot:
    common = dict(
        question_id=q.id_of_question,
        post_id=q.id_of_post,
        question_text=q.question_text,
        background_info=q.background_info or "",
        resolution_criteria=q.resolution_criteria or "",
        fine_print=q.fine_print or "",
        page_url=q.page_url or "",
        tournaments=tuple(q.tournament_slugs or ()),
        open_time=q.open_time,
        scheduled_resolution_time=q.scheduled_resolution_time,
        unit_of_measure=q.unit_of_measure or "",
    )
    if isinstance(q, BinaryQuestion):
        return QuestionSnapshot(question_type="binary", **common)
    if isinstance(q, MultipleChoiceQuestion):
        return QuestionSnapshot(question_type="multiple_choice", options=tuple(q.options), **common)
    if isinstance(q, NumericQuestion):  # includes DiscreteQuestion
        return QuestionSnapshot(
            question_type="discrete" if q.question_type == "discrete" else "numeric",
            lower_bound=q.lower_bound,
            upper_bound=q.upper_bound,
            open_lower_bound=q.open_lower_bound,
            open_upper_bound=q.open_upper_bound,
            nominal_lower_bound=q.nominal_lower_bound,
            nominal_upper_bound=q.nominal_upper_bound,
            **common,
        )
    raise NotImplementedError(f"question type {type(q).__name__} is not supported in M1 (AIB uses binary/MC/numeric)")


def to_prediction(q: MetaculusQuestion, aggregate):
    if isinstance(q, BinaryQuestion):
        return float(aggregate)
    if isinstance(q, MultipleChoiceQuestion):
        guards.check_mc_options(aggregate, q.options)
        return PredictedOptionList(
            predicted_options=[PredictedOption(option_name=k, probability=v) for k, v in aggregate.items()]
        )
    points, _ = parsing.fit_to_bounds(aggregate, q.lower_bound, q.upper_bound, q.open_lower_bound, q.open_upper_bound)
    points = parsing.make_strictly_increasing(points, scale=q.upper_bound - q.lower_bound)
    percentiles = [Percentile(percentile=p, value=v) for p, v in points]
    return NumericDistribution.from_question(percentiles, q)


def submitted_block(q: MetaculusQuestion, prediction) -> dict:
    """B-71: exactly what goes to Metaculus for this question, with the axis needed to score or check it without a fetch."""
    if isinstance(q, BinaryQuestion):
        return {"type": "binary", "probability_yes": float(prediction)}
    if isinstance(q, MultipleChoiceQuestion):
        return {"type": "multiple_choice",
                "probabilities": {o.option_name: o.probability for o in prediction.predicted_options}}
    dist = prediction if prediction.cdf_size is not None else NumericDistribution.from_question(prediction.declared_percentiles, q)
    return {
        "type": "discrete" if isinstance(q, DiscreteQuestion) else "numeric",
        "continuous_cdf": [p.percentile for p in dist.get_cdf()],  # the list publish_report_to_metaculus posts
        "declared_percentiles": [[p.percentile, p.value] for p in prediction.declared_percentiles],
        "axis": {"lower_bound": q.lower_bound, "upper_bound": q.upper_bound, "open_lower_bound": q.open_lower_bound,
                 "open_upper_bound": q.open_upper_bound, "zero_point": q.zero_point, "cdf_size": q.cdf_size,
                 "nominal_lower_bound": getattr(q, "nominal_lower_bound", None),
                 "nominal_upper_bound": getattr(q, "nominal_upper_bound", None)},
    }


def build_comment(q: MetaculusQuestion, record: ForecastRecord, readable: str, version_id: str | None = None) -> str:
    version = f", version `{version_id}`" if version_id else ""
    lines = [
        "# SUMMARY",
        f"*Question*: {q.question_text}",
        f"*Final Prediction*: {readable}",
        f"*Config*: `{record.config_version}` (hash `{record.config_hash}`{version}), {record.aggregation} of "
        f"{record.n_ok}/{len(record.forecasters)} forecasters",
        f"*Cost*: ${record.cost_usd:.4f}",
        "",
        "## Forecasters",
    ]
    for f in record.forecasters:
        if f.ok:
            status = _readable_member(q, f.prediction)
        elif f.excluded:
            status = f"excluded ({f.excluded})"
        else:
            status = f"failed ({f.call.error or f.parse_error})"
        lines.append(f"* `{f.model}`: {status}")
    lines += ["", "# RESEARCH", record.research.as_prompt_text().replace("\n#", "\n\\#"), "", "# FORECASTS"]
    for i, f in enumerate(record.forecasters, 1):
        if f.ok:
            body = f.call.output.replace("\n#", "\n\\#")
            lines += [f"## Forecaster {i}: {f.model}", body, ""]
    text = "\n".join(lines)
    if len(text) > 140_000:
        text = text[:140_000] + "\n\n(truncated)"
    return text


def _readable_member(q: MetaculusQuestion, pred) -> str:
    if isinstance(q, BinaryQuestion):
        return f"{pred:.1%}"
    if isinstance(q, MultipleChoiceQuestion):
        return ", ".join(f"{k}: {v:.1%}" for k, v in pred.items())
    return ", ".join(f"P{int(p * 100)}={v:g}" for p, v in pred)


class EngineBot(ForecastBot):
    """Uses ForecastBot only for question filtering, concurrency and publishing; the forecast comes from our core."""

    def __init__(
        self,
        *,
        clock: Clock,
        cfg: BotConfig,
        llm: LlmClient,
        writer: RecordWriter,
        publish: bool,
        max_run_cost_usd: float,
        retries: RetryLedger | None = None,
        season: SeasonSpend | None = None,
        fallback_cfg: BotConfig | None = None,
        shadows: dict[str, BotConfig] | None = None,
        run_id: str = "",
        run_info: provenance.RunInfo | None = None,
        max_concurrent: int = 3,
        live_llm: LlmClient | None = None,
    ) -> None:
        super().__init__(
            publish_reports_to_metaculus=publish,
            skip_previously_forecasted_questions=True,
            llms={"default": None, "summarizer": None, "researcher": None, "parser": None},
            enable_summarize_research=False,
        )
        # B-105: the flex tier is for unpublished configs only; a published one that asks for it is refused before any call.
        for published in (cfg, fallback_cfg):
            if published is not None and published.uses_flex():
                raise ValueError("a published config may not use the flex service tier (B-105)")
        self.clock, self.cfg, self.llm, self.writer = clock, cfg, llm, writer
        # B-85: the published forecast runs on the live key's client; shadows and experiments keep `llm` (the old key)
        self.live_llm = live_llm or llm
        self.max_run_cost_usd = max_run_cost_usd
        self.retries = retries
        # ADR-0009: `cfg` (frontier) is charged to the season budget; once it's used up, `fallback_cfg` (cheap) takes over.
        self.season, self.fallback_cfg = season, fallback_cfg
        self.shadows = shadows or {}  # B-62: unpublished configs run on the same question and research
        self._shadow_writers: dict[str, RecordWriter] = {}
        self.run_id = run_id
        self.run_info = run_info  # provenance (design doc 2026-11-03): None only in tests that don't care
        self.spent_usd = 0.0
        self._sem = asyncio.Semaphore(max_concurrent)
        self._shadow_sem = asyncio.Semaphore(MAX_CONCURRENT_SHADOWS)  # shadows of the whole run; never holds up a live question

    async def _run_individual_question(self, question: MetaculusQuestion) -> ForecastReport:
        async with self._sem:
            if self.spent_usd >= self.max_run_cost_usd:
                raise RuntimeError(f"run cost cap reached (${self.spent_usd:.2f} >= ${self.max_run_cost_usd:.2f}); skipped")
            start = time.monotonic()
            snapshot = to_snapshot(question)
            cfg = self._live_cfg()
            prov = self._provenance(cfg, role="live" if cfg is self.cfg else "live-fallback", roster=provenance.roster_name(cfg))
            base = await gather_research(snapshot, self.clock, cfg.research)
            cache: dict = {}  # this question's paid research-v2 steps, shared by the live forecast and the shadows
            research = await self._live_research(snapshot, base, cfg, cache)
            live = asyncio.ensure_future(self._forecast_and_publish(question, snapshot, research, cfg, prov, start))
            await asyncio.wait([live])
        # B-86: shadows run only once the live forecast is published or its failure/refusal is written. ADR-0013: they run outside
        # the live slot, so they don't hold up the next question either, and on the base research (what the live forecast read
        # before the go-live), so their baselines don't move. _run_shadows never raises.
        await self._run_shadows(snapshot, base, cfg, cache, paid=research.calls)
        return live.result()

    async def _live_research(self, snapshot: QuestionSnapshot, base: ResearchBundle, cfg: BotConfig, cache: dict) -> ResearchBundle:
        """The research of the published forecast: the base plus the config's research-v2 steps (ADR-0013). A step that fails leaves
        the base text in its place; the base bundle itself is never changed. Never raises."""
        if not research_v2.active(cfg.research):
            return base
        try:
            return await research_v2.apply(snapshot, base, self.clock, cfg.research, self.live_llm, cache)
        except Exception as e:
            logger.warning(f"full research failed on {snapshot.page_url}, forecasting on the base research: {type(e).__name__}: {e}")
            return base

    async def _forecast_and_publish(self, question: MetaculusQuestion, snapshot: QuestionSnapshot, research: ResearchBundle,
                                    cfg: BotConfig, prov: dict | None, start: float) -> ForecastReport:
        """The live forecast on `research`, then (with --publish) the post to Metaculus; every outcome writes the live record."""
        try:
            record = await forecast(snapshot, self.clock, research, cfg, self.live_llm)
        except ForecastFailed as e:
            self._charge(cfg, e.record.cost_usd)
            if _key_limit_hit(e.record):
                logger.error("the live OpenRouter key refused the calls (credit limit reached?): live forecasts fail until the key "
                             "limit is raised; shadows and experiments run on the other key")
            self._write(self.writer, e.record, prov, published=False, status="failed")
            self._count_failure(question)
            raise
        self._charge(cfg, record.cost_usd)
        # a source block alone (it can be just a NOT FOUND line) is not research: refuse as before
        if self.publish_reports_to_metaculus and research_v2.without_source_block(research).is_empty:
            self._write(self.writer, record, prov, published=False, status="refused_no_research")
            raise RuntimeError(f"refusing to publish without research: {research.errors}")

        if isinstance(question, NumericQuestion):
            _, clipped = parsing.fit_to_bounds(record.aggregate, question.lower_bound, question.upper_bound,
                                               question.open_lower_bound, question.open_upper_bound)
            if clipped:
                record.errors.append("numeric percentiles clipped to the range Metaculus accepts")
        report_type = DataOrganizer.get_report_type_for_question_type(type(question))
        try:
            prediction = to_prediction(question, record.aggregate)
            submitted = submitted_block(question, prediction)
        except Exception as e:
            record.errors.append(f"could not convert forecast for Metaculus: {type(e).__name__}: {e}")
            self._write(self.writer, record, prov, published=False, status="failed")
            self._count_failure(question)
            raise
        report = report_type(
            question=question,
            prediction=prediction,
            explanation=build_comment(question, record, report_type.make_readable_prediction(prediction),
                                      prov["version_id"] if prov else None),
            price_estimate=record.cost_usd,
            minutes_taken=(time.monotonic() - start) / 60,
            errors=record.errors + research.errors,
        )
        published = False
        if self.publish_reports_to_metaculus:
            ok, why = question_forecastable(question, self.clock)
            if not ok:  # the run can take minutes; re-check right before publishing (B-09)
                record.errors.append(f"not published: {why}")
                self._write(self.writer, record, prov, published=False, status="failed", submitted=submitted)
                raise RuntimeError(f"not published: {why}")
            try:
                await report.publish_report_to_metaculus(metaculus_client=self.metaculus_client)
            except Exception as e:
                record.errors.append(f"publishing failed: {type(e).__name__}: {e}")
                self._write(self.writer, record, prov, published=False, status="failed", submitted=submitted)
                raise
            published = True
        self._write(self.writer, record, prov, published=published, status="ok", submitted=submitted)
        if self.retries:
            self.retries.succeeded(question.id_of_question)
        return report

    def _provenance(self, cfg: BotConfig, *, role: str, roster: str) -> dict | None:
        return provenance.record_provenance(self.run_info, cfg, role=role, roster=roster) if self.run_info else None

    def _write(self, writer: RecordWriter, record: ForecastRecord, prov: dict | None, **kw) -> None:
        """Every record of the run goes through here, so each carries its provenance; an unregistered code fingerprint is
        flagged on every record (decision 1: still published, never blocked)."""
        if self.run_info is not None and not self.run_info.registered and provenance.UNREGISTERED_FLAG not in record.flags:
            record.flags.append(provenance.UNREGISTERED_FLAG)
        writer.write(record, provenance=prov, **kw)

    def _live_cfg(self) -> BotConfig:
        if self.season and self.fallback_cfg and self.season.exhausted:
            return self.fallback_cfg
        return self.cfg

    def _charge(self, cfg: BotConfig, usd: float) -> None:
        self.spent_usd += usd
        if self.season and cfg is self.cfg:
            self.season.add(usd)

    async def _run_shadows(self, snapshot: QuestionSnapshot, research: ResearchBundle, live_cfg: BotConfig,
                           cache: dict | None = None, paid: list | None = None) -> None:
        """B-62: forecast with each shadow config on the question's base research; never publish, never raise.

        A shadow whose research config has a follow-up step (B-17, EXP-008) forecasts on an enlarged copy of the base research; the
        base bundle is not changed and not paid for twice. The copy is stored in the shadow record, so the forecast replays.
        EXP-013 (B-80) research-v2 steps run the same way, before the follow-up step; configs with the same settings for a step share
        its paid work per question (`cache`, filled by the live forecast first), and each call is charged once (`charged`; `paid` =
        the live forecast's research calls). The shadows run side by side, at most MAX_CONCURRENT_SHADOWS at once over the run."""
        cache = {} if cache is None else cache
        charged = {id(c) for c in [*research.calls, *(paid or [])]}  # paid for by the live forecast
        await asyncio.gather(*[self._run_shadow(name, scfg, snapshot, research, live_cfg, cache, charged)
                               for name, scfg in self.shadows.items()])

    async def _run_shadow(self, name: str, scfg: BotConfig, snapshot: QuestionSnapshot, research: ResearchBundle,
                          live_cfg: BotConfig, cache: dict, charged: set[int]) -> None:
        shadow_research = research
        writer = prov = None
        try:
            if scfg.config_hash() == live_cfg.config_hash():
                return  # the live forecast already is this config (e.g. after the season fallback)
            if prompt_versions.skips_question(scfg.prompt_version, snapshot):
                return  # EXP-016: a variant with its own answer format runs only where that format applies
            async with self._shadow_sem:
                if self.spent_usd >= self.max_run_cost_usd:
                    logger.warning(f"shadow {name} skipped on {snapshot.page_url}: run cost cap reached (${self.spent_usd:.2f})")
                    return
                writer = self._shadow_writers.get(name)
                if writer is None:
                    writer = self._shadow_writers[name] = RecordWriter(f"{self.run_id}-shadow-{name}")
                prov = self._provenance(scfg, role="shadow", roster=name)
                if research_v2.active(scfg.research):
                    shadow_research = await research_v2.apply(snapshot, shadow_research, self.clock, scfg.research, self.llm,
                                                              cache)
                if scfg.research.followup is not None:
                    shadow_research = await research_followup.followup(snapshot, shadow_research, self.clock, scfg.research,
                                                                       self.llm)
                # the step calls are charged now, so they count even if the forecast below raises something other than
                # ForecastFailed; a call shared by two arms (same object) is charged once
                new = [c for c in shadow_research.calls if id(c) not in charged]
                charged.update(id(c) for c in new)
                self.spent_usd += sum(c.cost_usd or 0.0 for c in new)
                rec = await forecast(snapshot, self.clock, shadow_research, scfg, self.llm)
                self.spent_usd += rec.cost_usd - shadow_research.cost_usd
                self._write(writer, rec, prov, published=False, status="shadow")
        except ForecastFailed as e:
            self.spent_usd += e.record.cost_usd - shadow_research.cost_usd
            self._write(writer, e.record, prov, published=False, status="shadow_failed")
        except Exception as e:  # a shadow must never take the live forecast down
            logger.warning(f"shadow {name} failed on {snapshot.page_url}: {type(e).__name__}: {e}")

    def _count_failure(self, question: MetaculusQuestion) -> None:
        """B-61: forecasting failures repeat on every run, so they count towards the retry cap."""
        if self.retries:
            self.retries.failed(question.id_of_question, self.clock.now())

    # The template's per-type hooks are unused: _run_individual_question above replaces the whole pipeline.
    async def run_research(self, question):  # pragma: no cover
        raise NotImplementedError

    async def _run_forecast_on_binary(self, question, research):  # pragma: no cover
        raise NotImplementedError

    async def _run_forecast_on_multiple_choice(self, question, research):  # pragma: no cover
        raise NotImplementedError

    async def _run_forecast_on_numeric(self, question, research):  # pragma: no cover
        raise NotImplementedError


def _key_limit_hit(record: ForecastRecord) -> bool:
    """True if every forecaster call was refused for credit/limit reasons (OpenRouter answers 402/403 at a key's limit)."""
    errs = [f.call.error or "" for f in record.forecasters]
    return bool(errs) and all(re.search(r"40[23]|credit|limit", e, re.I) for e in errs)


def question_forecastable(q: MetaculusQuestion, clock: Clock) -> tuple[bool, str]:
    state = q.state.value if q.state is not None else None
    return guards.forecastable(state, q.close_time, q.resolution_string, clock.now())


def skip_capped(questions: list[MetaculusQuestion], retries: RetryLedger, clock: Clock) -> list[MetaculusQuestion]:
    """Drop questions that hit the retry cap (B-61), logging why."""
    out = []
    for q in questions:
        why = retries.blocked(q.id_of_question, clock.now())
        if why:
            logger.warning(f"Skipping {q.page_url}: {why}")
        else:
            out.append(q)
    return out


def check_clock(clock: Clock) -> None:
    """Wrong-"today" guard (B-09, R-18): abort if our clock disagrees with Metaculus's server by more than a day."""
    resp = requests.get("https://www.metaculus.com/api/posts/", params={"limit": 1},
                        headers={"Authorization": f"Token {os.environ['METACULUS_TOKEN']}"}, timeout=30)
    date = resp.headers.get("Date")
    if not date:
        logger.warning("No Date header from Metaculus; clock check skipped")
        return
    drift = guards.clock_drift_days(clock.now(), date)
    if drift > 1:
        raise guards.GuardError(f"system clock is {drift:.1f} days off Metaculus's server time; refusing to run")


def fetch_questions(client: MetaculusClient, mode: str, clock: Clock, main_site_max: int = 0) -> list[MetaculusQuestion]:
    if mode == "tournament":
        ids = [client.CURRENT_AI_COMPETITION_ID, client.CURRENT_MINIBENCH_ID]
    elif mode == "wide":
        return fetch_wide(client, clock, main_site_max)
    else:
        ids = ["bot-testing-area"]
    questions: list[MetaculusQuestion] = []
    for tid in ids:
        questions += client.get_all_open_questions_from_tournament(tid)
    return questions


def fetch_wide(client: MetaculusClient, clock: Clock, main_site_max: int) -> list[MetaculusQuestion]:
    """Questions outside FutureEval, forecast to unlock their outcomes for evaluation (B-40, research/05).

    All new Metaculus Cup questions, plus up to `main_site_max` main-site questions per run, soonest-resolving first.
    Metaculus allows bots on both (bot comments stay private); bots are not eligible for Cup prizes.
    """
    cup = [q for q in client.get_all_open_questions_from_tournament(client.CURRENT_METACULUS_CUP_ID) if not q.already_forecasted]
    if main_site_max <= 0:
        return cup
    flt = ApiFilter(
        allowed_types=["binary", "multiple_choice", "numeric", "discrete"],
        allowed_statuses=["open"],
        scheduled_resolve_time_lt=clock.now() + timedelta(days=MAIN_SITE_HORIZON_DAYS),
        is_previously_forecasted_by_user=False,
        is_in_main_feed=True,
        order_by="scheduled_resolve_time",
    )
    candidates = asyncio.run(client.get_questions_matching_filter(flt, num_questions=50, error_if_question_target_missed=False))
    skip = {"fall-futureeval-2026", "minibench", "bot-testing-area", "metaculus-cup-fall-2026"}
    main = [q for q in candidates if not q.already_forecasted and not (set(q.tournament_slugs or []) & skip)]
    return cup + main[:main_site_max]


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
    parser = argparse.ArgumentParser(description="forecast_engine live bot")
    parser.add_argument("--mode", choices=["tournament", "wide", "test_questions"], default="tournament")
    parser.add_argument("--main-site-max", type=int, default=DEFAULT_MAIN_SITE_PER_RUN, help="wide mode: main-site questions per run")
    parser.add_argument("--publish", action="store_true", help="post forecasts + comments to Metaculus (default: dry run)")
    parser.add_argument("--max-questions", type=int, default=DEFAULT_MAX_QUESTIONS_PER_RUN)
    parser.add_argument("--max-cost", type=float, default=None,
                        help=f"stop starting new questions above this $ (default ${TOURNAMENT_MAX_RUN_COST_USD:g} in tournament "
                             f"mode, ${DEFAULT_MAX_RUN_COST_USD:g} otherwise)")
    args = parser.parse_args()
    if args.max_cost is None:
        args.max_cost = TOURNAMENT_MAX_RUN_COST_USD if args.mode == "tournament" else DEFAULT_MAX_RUN_COST_USD

    check_environment()
    clock = SystemClock()
    run_id = clock.now().strftime("%Y%m%dT%H%M%SZ") + f"-{args.mode}" + ("" if args.publish else "-dryrun")
    # ADR-0009: FutureEval + MiniBench get the frontier ensemble (season-capped, cheap shadow); everything else stays cheap.
    run_cfg = {"tournament": TOURNAMENT_CONFIG, "wide": WIDE_CONFIG}.get(args.mode, DEFAULT_CONFIG)
    tournament_live = args.mode == "tournament" and args.publish
    # B-85: published forecasts (and only they) use the live key; without the secret (PC dry runs, old setups) all use one key
    live_key = os.getenv("OPENROUTER_LIVE_KEY") if args.publish else None
    if args.publish and not live_key:
        logger.warning("OPENROUTER_LIVE_KEY not set: published forecasts run on OPENROUTER_API_KEY and the season total comes from "
                       "the cache file")
    if tournament_live and live_key:
        season = SeasonSpend.from_live_key(TOURNAMENT_SEASON, TOURNAMENT_SEASON_CAP_USD, live_key,
                                           TOURNAMENT_SEASON_SPEND_BEFORE_LIVE_KEY_USD)
    else:
        season = SeasonSpend(TOURNAMENT_SEASON, TOURNAMENT_SEASON_CAP_USD) if tournament_live else None
    if season:
        logger.info(f"Season {season.season}: ${season.spent_usd:.2f} of ${season.cap_usd:.0f} (source: {season.source})")
    if season and season.exhausted:
        logger.warning(f"Season budget used (${season.spent_usd:.2f} of ${season.cap_usd:.0f}): cheap config takes over")
    run_info = provenance.gather_run_info(run_id, args.mode, args.publish)
    if not run_info.registered:
        logger.warning(f"Code fingerprint {run_info.code_fingerprint} is not registered in forecast_engine/code_versions.json: "
                       f"forecasting anyway, every record is flagged {provenance.UNREGISTERED_FLAG!r}")
    print(f"🤖  forecast_engine {CONFIG_VERSION} (config {run_cfg.config_hash()}, code {run_info.code_fingerprint} "
          f"{run_info.code_version or 'UNREGISTERED'}, commit {(run_info.git_commit or 'unknown')[:12]}) mode={args.mode} "
          f"publish={'yes' if args.publish else 'no (dry run)'} max_questions={args.max_questions} max_cost=${args.max_cost}")

    retries = RetryLedger(CONFIG_VERSION) if args.publish else None  # dry runs neither use nor change the ledger
    bot = EngineBot(
        clock=clock,
        cfg=run_cfg,
        llm=OpenRouterClient(clock),
        live_llm=OpenRouterClient(clock, api_key=live_key) if live_key else None,
        writer=RecordWriter(run_id),
        run_info=run_info,
        publish=args.publish,
        max_run_cost_usd=args.max_cost,
        retries=retries,
        season=season,
        fallback_cfg=DEFAULT_CONFIG if season else None,
        shadows=SHADOW_CONFIGS if args.mode == "tournament" else None,
        run_id=run_id,
    )
    run_info.write(bot.writer.run_dir)
    check_clock(clock)
    questions = fetch_questions(bot.metaculus_client, args.mode, clock, args.main_site_max)
    open_qs = []
    for q in questions:
        ok, why = question_forecastable(q, clock)
        if ok:
            open_qs.append(q)
        else:
            logger.info(f"Skipping {q.page_url}: {why}")
    questions = open_qs
    if args.mode in ("tournament", "wide") or args.publish:
        questions = [q for q in questions if not q.already_forecasted]
    supported = [q for q in questions if isinstance(q, (BinaryQuestion, MultipleChoiceQuestion, NumericQuestion))]
    if retries:
        supported = skip_capped(supported, retries, clock)
    if len(supported) < len(questions):
        logger.warning(f"Skipping {len(questions) - len(supported)} unsupported questions (date/conditional)")
    selected = supported[: args.max_questions]
    logger.info(f"{len(supported)} eligible questions, forecasting {len(selected)}")

    bot.skip_previously_forecasted_questions = False  # already filtered above
    reports = asyncio.run(bot.forecast_questions(selected, return_exceptions=True))
    print_run_summary_banner(reports, will_publish=args.publish, tournament_url=TOURNAMENT_URLS.get(args.mode))
    print(f"Records: {bot.writer.run_dir}  |  run cost ${bot.spent_usd:.4f}")
    if retries:
        retries.save()
    if season:
        season.save()
        print(f"Season {season.season}: ${season.spent_usd:.2f} of ${season.cap_usd:.0f} spent on frontier forecasts")
    all_failed = bool(reports) and all(isinstance(r, BaseException) for r in reports)
    return 1 if all_failed else 0


if __name__ == "__main__":
    sys.exit(main())
