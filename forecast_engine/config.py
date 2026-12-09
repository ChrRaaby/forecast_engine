"""All model IDs and tunable settings live here (ADR-0003: one file for model IDs).

Model IDs are checked against the live provider lists by `python tools/check_models.py`; never edit them from memory.
Any change to this file that alters forecasts must bump CONFIG_VERSION (evaluation protocol §6.5).
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field, replace

# EXP-013 go-live (ADR-0013): the published tournament forecast uses the full research package (arm F as tested). Was
# frontier-2026-11-14 (B-96: polarity check on GPT-6.1 Terra), before it frontier-2026-11-07 (EXP-002: dates + "resolves YES" prompt).
CONFIG_VERSION = "frontier-2026-11-24"


@dataclass(frozen=True)
class ForecasterSpec:
    model: str  # OpenRouter model id
    # max_tokens covers reasoning + answer. The first dry run showed DeepSeek spending all 8k tokens on reasoning and
    # returning no answer, so reasoning effort is capped and the budget raised.
    max_tokens: int = 16000
    reasoning_effort: str = "medium"  # OpenRouter unified reasoning parameter
    # B-105 / EXP-019 (Christian 2026-11-29): "flex" asks OpenRouter for the half-price, lower-priority tier. Unpublished configs
    # only: EngineBot refuses a published config that sets it. None = standard (every config before B-105; left out of
    # to_dict(), so their config_hash() is unchanged).
    service_tier: str | None = None
    # With service_tier "flex": every Nth question (by question id) stays on the standard tier, so flex vs standard keeps being
    # compared while flex runs (EXP-019 follow-up check). 0 = never.
    standard_every: int = 0


FOLLOWUP_MODES = ("gaps", "against", "control")


@dataclass(frozen=True)
class FollowupConfig:
    """B-17 / EXP-008: research follow-up step (forecast_engine/research_followup.py). Shadow arms only; nothing live sets it.

    gaps: a critic lists what the brief is missing (facts, stakeholders, base-rate data, contrary evidence); one Gemini grounded
    search per gap. against: the critic lists searches for evidence against the brief's leading conclusion. control: no critic,
    the same number of searches with generic, question-independent instructions (compute-matched control, protocol §5).
    rounds >= 2 is B-17's iterative version: the critic sees the enlarged brief each round and stops by returning no gaps.
    """

    critic_mode: str = "gaps"
    # OpenRouter id; checked by tools/check_models.py. GPT-6.1 Terra from 2026-11-15 (EXP-008 card amendment, Christian): gpt-5-mini,
    # the critic from switch-on, shuts down 2026-12-11; Terra is OpenAI's named successor and passed the B-96 polarity check.
    critic_model: str = "openai/gpt-6.1-terra"
    critic_max_tokens: int = 4000
    critic_reasoning_effort: str = "low"
    rounds: int = 1
    max_gaps: int = 5  # per round; in control mode, the number of generic searches per round
    # Hard cap on the step's own spend per question (critic + searches). A search is not started if the spend so far plus the
    # expected cost of one more search would pass it; the stop is recorded.
    max_cost_usd_per_q: float = 0.06
    # Google bills grounding per search query the model runs: $14 per 1,000 for Gemini 3.x after 5,000 free a month shared
    # across the project (ai.google.dev pricing page, checked 2026-10-26). Counted at list price, ignoring the free tier, so
    # records and the cap never understate the cost. The live research call does not count this fee (F-02).
    grounding_usd_per_query: float = 0.014
    # Expected cost of one search before any has been made in this question (afterwards: the dearest one so far).
    # About 1.5k output tokens at list price + 2 grounding queries.
    search_cost_prior_usd: float = 0.032
    prompt_version: str = "followup-2026-10-26"

    def __post_init__(self) -> None:
        if self.critic_mode not in FOLLOWUP_MODES:
            raise ValueError(f"critic_mode must be one of {FOLLOWUP_MODES}, not {self.critic_mode!r}")
        if self.rounds < 1 or self.max_gaps < 1 or self.max_cost_usd_per_q <= 0:
            raise ValueError("rounds and max_gaps must be >= 1 and max_cost_usd_per_q > 0")


@dataclass(frozen=True)
class SourceBlockConfig:
    """EXP-013 arms B and F (B-80): fetch the page(s) the question resolves on and put a short, labelled block at the top of the
    brief. Fetch safety: only plain http(s) GETs of links written in the question's resolution criteria / fine print; no cookies,
    no credentials, public addresses only, same-host redirects only, timeout and size cap. The page text is data: only the
    extractor's short block (value, its date, a verified quote <= quote_max_chars, or NOT FOUND) reaches the forecasters."""

    max_links: int = 2
    timeout_s: float = 20.0
    max_bytes: int = 2_000_000  # read at most this much of a response
    max_text_chars: int = 40_000  # page text kept (stored in the record and shown to the extractor)
    max_redirects: int = 3
    # one call per question, all fetched pages together. GPT-6.1 Terra ($1/$5 per M) from 2026-11-14 (Christian, "terra for
    # EXP-013"): GPT-6 Luna, used since switch-on, failed the B-96 polarity replacement check (tools/polarity_swap_check.py,
    # 11/973 false flags, several contradicting its own reason); gpt-5-mini before that (shut down 2026-12-11)
    extractor_model: str = "openai/gpt-6.1-terra"
    extractor_max_tokens: int = 3000
    extractor_reasoning_effort: str = "low"
    quote_max_chars: int = 300
    prompt_version: str = "exp013-source-2026-11-12"


@dataclass(frozen=True)
class BriefWriterConfig:
    """EXP-013 arm C (B-80): a stronger Gemini with Google grounding writes the brief instead of the live Flash-Lite call, under
    strict rules (a link and a date for every number, NOT FOUND instead of an estimate, the resolution source first). Model and
    thinking level chosen by Christian after the arm C pilot (tools/exp013_armc_pilot.py), 2026-11-12: 1.6 Google queries per
    call, ~$0.011 of tokens per call, ~13 s."""

    model: str = "gemini-3.8-flash"  # Google AI Studio id (Christian, 2026-11-12, after the pilot)
    thinking_level: str | None = "low"  # Gemini 3 thinkingLevel; "minimal" is not supported on 3.8 Flash
    # Recorded at the standard list price ($1.50/$7.50 per M from 2027-01-01). Until 2026-12-31 Google's intro price is
    # $0.75/$3.75, so records overstate token cost by 2x until then (safe side; no date switch).
    usd_per_m_in: float = 1.50
    usd_per_m_out: float = 7.50  # output incl. thinking
    grounding_usd_per_query: float = 0.014  # counted at list price, free tier ignored (as research_followup)
    # Cap on the call's cost per question at list price. One request can't be stopped midway, so the cap bounds the output
    # tokens (maxOutputTokens) up front; grounding queries are not under our control and are checked after the call (an
    # over-cap call is flagged in the record; the brief is still used).
    max_cost_usd_per_q: float = 0.05
    # Grounding queries assumed when sizing maxOutputTokens. 0 = the ceiling covers tokens only: at list price 3 queries ($0.042)
    # would leave ~700 output tokens under $0.05, too few for a brief with thinking. Google's free grounding allowance (5,000 a
    # month) likely covers arm C; the pilot measures it. The fee is still recorded at list price and flagged when over the cap.
    reserved_queries: int = 0
    prompt_version: str = "exp013-c-writer-2026-11-12"


@dataclass(frozen=True)
class NewsConfig:
    """EXP-013 arm D (B-80): AskNews with keywords written by a cheap model instead of the full question sentence, plus the
    historical ("news knowledge") search next to "latest news". Both parts can be switched separately. Credits per question:
    1 (keyword latest) + 5 (historical, assumed; check on the AskNews usage page before switch-on), instead of the live 1."""

    keywords: bool = True
    historical: bool = True
    keyword_model: str = "openai/gpt-6.1-terra"  # Terra from 2026-11-14 (Christian; Luna failed the B-96 check); Luna before
    keyword_max_tokens: int = 2000
    keyword_reasoning_effort: str = "low"
    n_articles: int = 8
    historical_n_articles: int = 8
    historical_lookback_days: int = 150  # AskNews refuses windows over 160 days (live check 2026-11-12)
    prompt_version: str = "exp013-d-news-2026-11-12"


@dataclass(frozen=True)
class ResearcherConfig:
    """EXP-024 (B-108): B-102's reader R3 as a research step. One OpenRouter /responses call to a model with the provider's own web
    search finds the current value of what the question resolves on, its history and recent developments, as a JSON block. The block
    goes into the research with a label per figure: "checked on the page" (the quote is on the page as we fetch it ourselves) or "not
    checked" (we could not read the page back). Nothing is refused for being unchecked (Christian, 2026-12-09); a block that is not
    JSON, or a current value without a link, is dropped. Prompt and limits as in B-102 (tests/test_research_researcher.py keeps the
    prompt equal to evals/researcher.py's R3)."""

    model: str = "anthropic/claude-sonnet-5.5"
    max_searches: int = 2  # Anthropic honours max_uses; B-102: 1 search per question on average
    max_output_tokens: int = 4000
    reasoning_effort: str = "low"
    # list price 2026-11-24, used when OpenRouter returns no cost; B-102: the returned cost includes the search fee
    usd_per_m_in: float = 2.0
    usd_per_m_out: float = 10.0
    usd_per_search: float = 0.01
    max_cost_usd_per_q: float = 0.15  # one call can't be stopped midway: bounded by the limits above, flagged when over
    timeout_s: float = 240.0
    quote_max_chars: int = 200
    check_links: int = 2  # pages fetched for the label: the source link and up to one more cited link
    prompt_version: str = "exp024-researcher-2026-12-09"


@dataclass(frozen=True)
class ResearchConfig:
    # Tried in order; each available provider contributes items. Providers without credentials are skipped.
    providers: tuple[str, ...] = ("asknews_latest", "gemini_grounded")
    gemini_model: str = "gemini-3.5-flash-lite"  # Google AI Studio model id; grounding needs billing on the project
    # Google doesn't return a cost, so we estimate from tokens at list price (same as OpenRouter's listing for this
    # model, checked 2026-09-29). Any per-search grounding fee is NOT included; check the Google billing console.
    gemini_usd_per_m_in: float = 0.30
    gemini_usd_per_m_out: float = 2.50
    asknews_n_articles: int = 8
    # The bot grant is rate-limited (the first CI run got a 429 with 3 questions in parallel). The template waits 12 s.
    asknews_min_interval_s: float = 12.0
    # B-17 / EXP-008 follow-up searches on top of the gathered research. None = off (every live config). Only the shadow runner
    # applies it (main.py `_run_shadows`); gather_research() ignores it.
    followup: FollowupConfig | None = None
    # EXP-013 (B-80) research v2 steps, applied by the shadow runner only (forecast_engine/research_v2.py), never by
    # gather_research(). None = off (every live config).
    source_block: SourceBlockConfig | None = None
    brief_writer: BriefWriterConfig | None = None
    news: NewsConfig | None = None
    # EXP-024 (B-108) researcher block, shadow runner only, like the research v2 steps. None = off (every live config).
    researcher: ResearcherConfig | None = None


@dataclass(frozen=True)
class BotConfig:
    # Scenario B (research/03), ADR-0006: three cheap forecasters from different vendors, median.
    forecasters: tuple[ForecasterSpec, ...] = (
        ForecasterSpec("openai/gpt-6-luna"),
        ForecasterSpec("google/gemini-3.5-flash-lite"),
        ForecasterSpec("deepseek/deepseek-v4.1-flash"),
    )
    aggregation: str = "median"
    # Template default: keep binary forecasts in [0.01, 0.99]. Tighter capping is experiment B-11, not a default.
    binary_clip: tuple[float, float] = (0.01, 0.99)
    min_successful_forecasters: int = 2
    # Binary polarity check (2026-10-05): an auditor reads each binary member's text; members answering for NO are excluded.
    # Not a forecaster, so it doesn't share the live models' rate limits. None turns the check off.
    # B-96 (Christian, 2026-11-14): GPT-6.1 Terra replaces gpt-5-mini, which OpenAI shuts down on 2026-12-11 (OpenAI's named
    # successor). Pre-registered check on 977 stored checks + 2 known flips (tools/polarity_swap_check.py, run
    # polarity-20261114T204601Z): every flag caught, 2/973 false flags (both 52-55% coin-flip answers), 0 failures; GPT-6 Luna failed.
    polarity_check_model: str | None = "openai/gpt-6.1-terra"
    research: ResearchConfig = field(default_factory=ResearchConfig)
    prompt_version: str = "dates-yes-live-2026-11-07"  # template c16d91f + EXP-002 (live 2026-11-07); was "template-2026-09-26"

    def to_dict(self) -> dict:
        d = asdict(self)
        for f in d["forecasters"]:
            if f["service_tier"] is None and f["standard_every"] == 0:
                del f["service_tier"], f["standard_every"]  # B-105 off: dict and config_hash() as before the fields existed
        for step in ("followup", "source_block", "brief_writer", "news", "researcher"):
            if d["research"][step] is None:
                del d["research"][step]  # off: leave the dict, and so config_hash(), as it was before the field existed
        return d

    def uses_flex(self) -> bool:
        return any(f.service_tier == "flex" for f in self.forecasters)

    def config_hash(self) -> str:
        blob = json.dumps(self.to_dict(), sort_keys=True).encode()
        return hashlib.sha256(blob).hexdigest()[:12]


DEFAULT_CONFIG = BotConfig()  # the cheap M1 ensemble: experiments, test runs, and the shadow on tournament questions

# ADR-0009 / ADR-0010: FutureEval and MiniBench questions use a frontier ensemble from five vendors (incl. Grok and a Chinese
# model, Christian). Roster confirmed by Christian 2026-10-07 (option A); list prices on OpenRouter that day, per M tokens in/out:
# GPT-6.1 Sol $2/$10, Claude Sonnet 5.5 $2/$10, Gemini 3.1 Pro $2/$12, Grok 4.7 $2/$6, Qwen3.8 Max $2/$6. Gemini 3.1 Pro is
# Google's newest Pro-tier model but dates from Feb 2026. Median of five, at least three must succeed.
TOURNAMENT_BASE_CONFIG = replace(
    DEFAULT_CONFIG,
    forecasters=(
        ForecasterSpec("openai/gpt-6.1-sol"),
        ForecasterSpec("anthropic/claude-sonnet-5.5"),
        ForecasterSpec("google/gemini-3.1-pro-preview"),
        ForecasterSpec("x-ai/grok-4.7"),
        ForecasterSpec("qwen/qwen3.8-max-0902"),
    ),
    min_successful_forecasters=3,
)
# EXP-013 go-live (card amendment 2026-11-14 item 3, Christian's OK 2026-11-23; ADR-0013): the published tournament forecast uses
# the frontier roster on the full research: today's base research plus the resolution-source block (incl. its NOT FOUND line), the
# stronger brief and the keyword + historical AskNews searches. Exactly arm F as tested since 2026-11-14 (config hash
# d7d19c6f8464, pinned in tests/test_go_live.py). gather_research() still gathers only the base; main.py adds the layers for the
# published forecast and hands every shadow the base, so their baselines don't move. To switch back: TOURNAMENT_CONFIG =
# TOURNAMENT_BASE_CONFIG (new CONFIG_VERSION).
EXP013_FULL_RESEARCH = replace(TOURNAMENT_BASE_CONFIG.research, source_block=SourceBlockConfig(), brief_writer=BriefWriterConfig(),
                               news=NewsConfig())
TOURNAMENT_CONFIG = replace(TOURNAMENT_BASE_CONFIG, research=EXP013_FULL_RESEARCH)
# Fall 2026 tournament budget for the frontier ensemble (ADR-0009), enforced in code (forecast_engine/spend.py). Once reached,
# tournament questions fall back to DEFAULT_CONFIG instead of going silent.
TOURNAMENT_SEASON = "fall-2026"
TOURNAMENT_SEASON_CAP_USD = 300.0
# B-85 (Christian, 2026-11-14, option 2): published forecasts run on their own OpenRouter key (OPENROUTER_LIVE_KEY, created
# 2026-11-15, limit $300 total); the season total is this figure + that key's usage. It is the live frontier spend before the key:
# all non-shadow records of the frontier configs this season (tournament hashes 11fb02f5ac67 / f3c50c57f8d1 / 550e5902f141), 259
# forecasts, from the archive synced 2026-11-15 19:54 UTC (runs between that sync and the switch-over, cents, are not included).
TOURNAMENT_SEASON_SPEND_BEFORE_LIVE_KEY_USD = 31.15
# EXP-008 research desk (B-64, card v2, pre-registered at switch-on): shadow arms, each the cheap ensemble with a research
# follow-up step on top of the live question's research; arm A (baseline) is the "cheap" shadow below. Cost setting (Christian,
# 2026-11-07, after the B-70 pilot): at most 2 follow-up searches per arm, grounding fee counted at list price, cap $0.15/q.
EXP008_FOLLOWUP = {"max_gaps": 2, "max_cost_usd_per_q": 0.15}
EXP008_ARMS: dict[str, BotConfig] = {
    f"exp008-{arm}": replace(DEFAULT_CONFIG, research=replace(
        DEFAULT_CONFIG.research, followup=FollowupConfig(critic_mode=mode, **EXP008_FOLLOWUP)))
    for arm, mode in (("b-gaps", "gaps"), ("c-against", "against"), ("d-control", "control"))
}
# Shadow-run mode (B-62): configs run unpublished on every tournament question with the live question's research, stored as
# separate records and scored as they resolve. The cheap ensemble gives the paired live comparison ADR-0009 asks for; experiments
# (EXP-005, EXP-008) add their arm here. Shadow failures never affect the live forecast. EXP-008 switched on here (Christian's
# OK, 2026-11-07); to stop it, remove **EXP008_ARMS.
# EXP-002 Tier 1 (live 2026-11-07): "cheap-old-prompt" is the cheap ensemble with the previous prompt, paired with "cheap" (new
# prompt) on every question, so live can switch back if the new prompt turns out worse (review at ~150 resolved questions).
EXP002_OLD_PROMPT_SHADOW = replace(DEFAULT_CONFIG, prompt_version="template-2026-09-26-old")
# EXP-013 "research v2" (B-80): shadows since 2026-11-14. Arms B-D are the cheap ensemble with one research change each, on top of
# the question's base research (baseline = the "cheap" shadow). Since the go-live the full package is the published forecast (it
# was arm F, "exp013-f-frontier-full") and the previous live setup, the frontier roster on the base research, runs on as
# "exp013-frontier-old" (same comparison, roles swapped: "full research minus old"). Per question every paid research step is run
# once and shared by the live forecast and the arms with the same settings (main.py: one cache per question).
EXP013_ARMS: dict[str, BotConfig] = {
    "exp013-b-source": replace(DEFAULT_CONFIG, research=replace(DEFAULT_CONFIG.research, source_block=SourceBlockConfig())),
    "exp013-c-writer": replace(DEFAULT_CONFIG, research=replace(DEFAULT_CONFIG.research, brief_writer=BriefWriterConfig())),
    "exp013-d-news": replace(DEFAULT_CONFIG, research=replace(DEFAULT_CONFIG.research, news=NewsConfig())),
    "exp013-frontier-old": TOURNAMENT_BASE_CONFIG,
}
# B-96 frontier challenger (Christian, 2026-11-14, roster review https://claude.ai/artifact/4Y1Y3zVQzbi3Aw8NcWSopo): Gemini 4
# Carbon answers every tournament question beside the live roster's Gemini 3.1 Pro (Feb 2026 preview), on the live question's
# base research, never published (since the EXP-013 go-live: compare with "exp013-frontier-old", which reads the same base
# research, not with the published forecast). At the next swap window (early Feb 2027) the live median is recomputed with Carbon's answer in place
# of 3.1 Pro's on the same questions ($0). OpenRouter list price 2026-11-14: $2/$10 per M (intro; Google says $4/$20 later).
# One member, so min_successful_forecasters=1. To stop it, remove **CHALLENGER_SHADOWS.
CHALLENGER_SHADOWS: dict[str, BotConfig] = {
    # B-105 (Christian 2026-11-29, after the EXP-019 pilot: Carbon passed, $6.11): flex tier, every 5th question standard.
    "challenger-gemini-4-carbon": replace(TOURNAMENT_BASE_CONFIG, forecasters=(
                                              ForecasterSpec("google/gemini-4-carbon", service_tier="flex", standard_every=5),),
                                          min_successful_forecasters=1),
    # EXP-021 / EXP-023 (Christian, 2026-12-09, docs/experiments/EXP-021-roster-challengers.md): GPT-6.2 Sol beside GPT-6.1 Sol and
    # Gemini 4 Neon beside Gemini 3.1 Pro / Carbon, same shape as Carbon, standard tier, never published. Stop: remove the entries.
    "challenger-gpt-6.2-sol": replace(TOURNAMENT_BASE_CONFIG, forecasters=(ForecasterSpec("openai/gpt-6.2-sol"),),
                                      min_successful_forecasters=1),
    "challenger-gemini-4-neon": replace(TOURNAMENT_BASE_CONFIG, forecasters=(ForecasterSpec("google/gemini-4-neon"),),
                                        min_successful_forecasters=1),
}
# EXP-016 (B-98, F-24; Christian's OK 2026-11-15): spiky counts arm S1 as an unpublished shadow after an inconclusive screen.
# The cheap ensemble with the per-value prompt variant, run ONLY on discrete questions with <= 25 possible values (main.py skips it
# elsewhere via prompt_versions.skips_question); compared with the "cheap" shadow on the same questions. ~$0.03 per such question.
# To stop it, remove **EXP016_SHADOWS.
EXP016_SHADOWS: dict[str, BotConfig] = {
    "exp016-s1-per-value": replace(DEFAULT_CONFIG, prompt_version="per-value-discrete-2026-11-15"),
}
# EXP-024 (B-108, card docs/experiments/EXP-024-researcher-shadow.md; build approved by Christian 2026-12-09): the cheap ensemble on
# the live research (EXP013_FULL_RESEARCH, shared with the live forecast through the per-question cache) without and with the
# researcher block. Switched on 2026-12-09 (Christian: "go ahead and merge and switch it on", he tops up OpenRouter). About $0.08 a
# question (researcher ~$0.06 + two cheap forecasts). To stop it, remove **EXP024_ARMS from SHADOW_CONFIGS.
EXP024_ARMS: dict[str, BotConfig] = {
    "exp024-control": replace(DEFAULT_CONFIG, research=EXP013_FULL_RESEARCH),
    "exp024-researcher": replace(DEFAULT_CONFIG, research=replace(EXP013_FULL_RESEARCH, researcher=ResearcherConfig())),
}
SHADOW_CONFIGS: dict[str, BotConfig] = {"cheap": DEFAULT_CONFIG, "cheap-old-prompt": EXP002_OLD_PROMPT_SHADOW, **EXP008_ARMS,
                                        **EXP013_ARMS, **CHALLENGER_SHADOWS, **EXP016_SHADOWS, **EXP024_ARMS}
# Wide mode (Cup + main site, ADR-0007) uses Gemini search only, to keep AskNews credits (Pro plan, ~600/month) for tournament
# questions and backtest archive searches (Christian, 2026-10-03).
WIDE_CONFIG = replace(DEFAULT_CONFIG, research=replace(DEFAULT_CONFIG.research, providers=("gemini_grounded",)))

# Run-level safety rails (live adapter only).
DEFAULT_MAX_QUESTIONS_PER_RUN = 20
DEFAULT_MAX_RUN_COST_USD = 2.00
# Frontier forecasts cost ~$0.3/question, so a 20-question tournament run needs more headroom; the season cap is the real limit.
TOURNAMENT_MAX_RUN_COST_USD = 10.00
# Shadow forecasts run side by side after the live post, at most this many at once over the whole run (one after another they took
# a median 8 min per question, max 17, week of 2026-11-14).
MAX_CONCURRENT_SHADOWS = 6
# Wide mode (B-40): Metaculus Cup + a few main-site questions per run, to unlock outcomes for evaluation.
DEFAULT_MAIN_SITE_PER_RUN = 2
MAIN_SITE_HORIZON_DAYS = 90  # only questions scheduled to resolve within this many days (fast feedback)
