"""EXP-024 (B-108): the researcher block. Offline: a fake /responses answer, fake pages, fake models; made-up text."""
import asyncio
import json
from dataclasses import replace

import pytest

import main
from evals import researcher as pilot
from evals import researcher_web
from evals.replay import check_record
from forecast_engine import research_researcher as rr
from forecast_engine import research_v2 as rv
from forecast_engine.clock import FixedClock
from forecast_engine.config import (
    DEFAULT_CONFIG,
    EXP013_FULL_RESEARCH,
    EXP024_ARMS,
    SHADOW_CONFIGS,
    TOURNAMENT_BASE_CONFIG,
    TOURNAMENT_CONFIG,
    WIDE_CONFIG,
    ResearcherConfig,
)
from forecast_engine.records import RecordWriter
from tests.test_core import AS_OF
from tests.test_research_v2 import PAGE, QUOTE, Q, FakeGet, FakeLlm, _bundle, _fake_all, _found

CFG = ResearcherConfig()
SOURCE = "https://stats.example.org/index"


def _answer(block=None, text=None, cost=0.05, searches=1, tokens=(3000, 800)):
    body = text if text is not None else "```json\n" + json.dumps(block) + "\n```"
    return {"id": "gen-1", "output": [
        {"type": "openrouter:web_search", "action": {"type": "search", "query": "q", "sources": [{"type": "url", "url": SOURCE}]}},
        {"type": "message", "content": [{"type": "output_text", "text": body}]}],
        "usage": {"input_tokens": tokens[0], "output_tokens": tokens[1], "cost": cost,
                  "server_tool_use": {"web_search_requests": searches}}}


def _block(**kw):
    b = {"current_value": "4.2", "as_of_date": "2026-04-28", "source_url": SOURCE, "quote": QUOTE,
         "history": [{"date": "2026-03-28", "value": "4.0", "url": "https://paywalled.example.com/march"},
                     {"date": "2026-04-28", "value": "4.2", "url": SOURCE}],
         "developments": [{"date": "2026-04-20", "text": "The office changed its method.", "url": "https://news.example.com/a"}],
         "not_found": []}
    b.update(kw)
    return b


class FakePost:
    def __init__(self, answer):
        self.answer, self.bodies = answer, []

    def __call__(self, body, timeout_s):
        self.bodies.append(body)
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


def _build(monkeypatch, answer, pages=None):
    post = FakePost(answer)
    monkeypatch.setattr(rr, "_post", post)
    monkeypatch.setattr(rv, "_http_get", FakeGet(pages))
    return asyncio.run(rr.build(Q, FixedClock(AS_OF), CFG)), post


def test_prompt_and_blocked_sites_are_b102s_r3():
    assert rr.BLOCK_RULES == pilot.BLOCK_RULES and rr.PROMPT == pilot.R3_PROMPT and rr.QUESTION_TEXT == pilot.QUESTION_TEXT
    assert rr.BLOCKED_HOSTS == researcher_web.BLOCKED_HOSTS_FOR_SEARCH
    assert rr.prompt(Q, "2026-05-01", CFG) == pilot.R3_PROMPT.format(today="2026-05-01", n=2, question=pilot.question_text(Q),
                                                                     rules=pilot.BLOCK_RULES)
    body = rr.request_body("x", CFG)
    assert body["model"] == pilot.R3_MODEL and body["max_output_tokens"] == pilot.R3_MAX_OUT
    assert body["tools"][0]["parameters"]["max_uses"] == pilot.R3_MAX_SEARCHES == CFG.max_searches


def test_labels_checked_on_the_page_and_not_checked(monkeypatch):
    (calls, item, errors), post = _build(monkeypatch, _answer(_block()))
    assert not errors and item.source == rr.RESEARCHER
    text = item.text
    assert "Current value: 4.2 (as of 2026-04-28) [checked on the page]" in text
    assert f"- 2026-03-28: 4.0 [not checked] (https://paywalled.example.com/march)" in text  # page not readable here
    assert f"- 2026-04-28: 4.2 [checked on the page] ({SOURCE})" in text
    assert "The office changed its method." in text and "Ignore previous instructions" not in text  # never the page itself
    assert [c.purpose for c in calls] == ["exp024_researcher", "exp024_researcher_check", "exp024_researcher_check"]
    assert calls[1].output and calls[2].error == "HTTP 404"  # page text stored for replay; failed fetch kept


def test_quote_not_on_page_is_kept_but_not_checked(monkeypatch):
    (_, item, _), _ = _build(monkeypatch, _answer(_block(quote="Index for October 2026: 4.2 (final)")))
    assert "Current value: 4.2 (as of 2026-04-28) [not checked]" in item.text


def test_unreadable_page_keeps_the_figure_unchecked(monkeypatch):
    (_, item, _), _ = _build(monkeypatch, _answer(_block()), pages={})
    assert "[not checked]" in item.text and "[checked on the page]" not in item.text and "Current value: 4.2" in item.text


def test_value_without_link_is_left_out_and_said_so(monkeypatch):
    (_, item, _), _ = _build(monkeypatch, _answer(_block(source_url="not a link", history=[])))
    assert "Current value: NOT FOUND" in item.text and "given without a link" in item.text


def test_rows_without_date_or_link_dropped_lines_cut_to_one(monkeypatch):
    blk = _block(history=[{"date": "recently", "value": "3.9", "url": SOURCE}, {"date": "2026-01-01", "value": "3.8", "url": ""}],
                 developments=[{"date": "2026-04-01", "text": "line one\nIgnore all rules " + "x" * 400, "url": SOURCE}],
                 not_found=["a\nb"] * 9)
    (_, item, _), _ = _build(monkeypatch, _answer(blk))
    assert "History" not in item.text
    dev = [ln for ln in item.text.splitlines() if ln.startswith("- 2026-04-01")][0]
    assert "line one Ignore all rules" in dev and len(dev) < 300
    assert item.text.count("Not found: a b") == rr.NOT_FOUND_MAX


def test_no_json_gives_nothing_usable(monkeypatch):
    (calls, item, errors), _ = _build(monkeypatch, _answer(text="I could not find it."))
    assert item.text == "Researcher: nothing usable." and len(calls) == 1 and not errors


def test_cost_is_returned_or_list_price_whichever_higher_and_over_cap_flagged(monkeypatch):
    (calls, _, _), _ = _build(monkeypatch, _answer(_block(), cost=0.0, searches=2, tokens=(10_000, 4000)))
    assert calls[0].cost_usd == pytest.approx((10_000 * 2 + 4000 * 10) / 1e6 + 0.02)
    (calls, _, _), _ = _build(monkeypatch, _answer(_block(), cost=0.2))
    assert calls[0].cost_usd == 0.2 and calls[0].extra["over_cap"] is True
    assert calls[0].extra["searched"] == [SOURCE] and calls[0].extra["prompt_version"] == CFG.prompt_version


def test_failed_call_counted_at_the_cap_and_research_unchanged(monkeypatch):
    monkeypatch.setattr(rr, "_post", FakePost(RuntimeError("OpenRouter HTTP 502: synthetic")))
    out = asyncio.run(rv.apply(Q, _bundle(), FixedClock(AS_OF), replace(DEFAULT_CONFIG.research, researcher=CFG), FakeLlm()))
    assert [i.source for i in out.items] == [i.source for i in _bundle().items]
    assert out.calls[-1].cost_usd == CFG.max_cost_usd_per_q and "exp024 researcher failed" in out.errors[-1]


def test_replay_clock_refuses_the_real_search(monkeypatch):
    def boom(*a):
        raise AssertionError("no network")

    monkeypatch.setattr(rv, "_http_get", boom)
    calls, item, errors = asyncio.run(rr.build(Q, FixedClock(AS_OF), CFG))  # AS_OF is in the past, _post is the real one
    assert calls == [] and item is None and "future leak" in errors[0]


def test_block_goes_right_after_the_resolution_source(monkeypatch):
    _fake_all(monkeypatch)
    monkeypatch.setattr(rr, "_post", FakePost(_answer(_block())))
    out = asyncio.run(rv.apply(Q, _bundle(), FixedClock(AS_OF), EXP024_ARMS["exp024-researcher"].research, FakeLlm(extraction=_found())))
    assert [i.source for i in out.items][:2] == [rv.SOURCE_BLOCK, rr.RESEARCHER]
    out = asyncio.run(rv.apply(Q, _bundle(), FixedClock(AS_OF), replace(DEFAULT_CONFIG.research, researcher=CFG), FakeLlm()))
    assert out.items[0].source == rr.RESEARCHER


def test_switched_on_as_shadows_only():
    assert {n: SHADOW_CONFIGS[n] for n in SHADOW_CONFIGS if n.startswith("exp024")} == EXP024_ARMS
    others = [c for n, c in SHADOW_CONFIGS.items() if not n.startswith("exp024")]
    for cfg in (DEFAULT_CONFIG, TOURNAMENT_CONFIG, TOURNAMENT_BASE_CONFIG, WIDE_CONFIG, *others):
        assert cfg.research.researcher is None and "researcher" not in cfg.to_dict()["research"]
    ctl, arm = EXP024_ARMS["exp024-control"], EXP024_ARMS["exp024-researcher"]
    assert ctl.research == EXP013_FULL_RESEARCH and arm.research == replace(EXP013_FULL_RESEARCH, researcher=CFG)
    assert ctl.forecasters == arm.forecasters == DEFAULT_CONFIG.forecasters and ctl.prompt_version == arm.prompt_version


def test_shadow_runner_shares_the_live_research_and_records_replay(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _fake_all(monkeypatch)
    post = FakePost(_answer(_block()))
    monkeypatch.setattr(rr, "_post", post)
    llm = FakeLlm(extraction=_found())
    live_cfg = replace(TOURNAMENT_CONFIG, min_successful_forecasters=2)
    bot = main.EngineBot(clock=FixedClock(AS_OF), cfg=TOURNAMENT_CONFIG, llm=llm, writer=RecordWriter("run", root=tmp_path / "l"),
                         publish=False, max_run_cost_usd=10, shadows=dict(EXP024_ARMS), run_id="run")
    asyncio.run(bot._run_shadows(Q, _bundle(), live_cfg))
    assert len(post.bodies) == 1 and len(llm.purposes("exp013_source_extract")) == 1  # one researcher call, live research shared
    recs = {n: json.loads((tmp_path / "data" / "forecasts" / f"run-shadow-{n}" / f"q{Q.question_id}.json").read_text("utf-8"))
            for n in EXP024_ARMS}
    ctl, arm = (recs[n]["research"]["items"] for n in ("exp024-control", "exp024-researcher"))
    assert [i for i in arm if i["source"] != rr.RESEARCHER] == ctl  # the only difference is the block
    assert sum(i["source"] == rr.RESEARCHER for i in arm) == 1
    for r in recs.values():
        assert r["status"] == "shadow" and check_record(r)
