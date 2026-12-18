"""EXP-026 (B-110): the Neon vs Sonnet researcher tool. Offline: fake questions, fake researcher answers."""
import asyncio
import csv

import pytest

from evals import source_links
from forecast_engine import research_researcher as rr
from forecast_engine.clock import FixedClock
from forecast_engine.schema import LlmCall
from tests.test_core import AS_OF
from tests.test_research_v2 import Q
from tools import neon_researcher as nr


def test_neon_prices_and_caps_are_the_live_list_and_sonnet_is_exp024():
    from forecast_engine.config import ResearcherConfig

    assert nr.SONNET == ResearcherConfig()
    assert (nr.NEON.model, nr.NEON.usd_per_m_in, nr.NEON.usd_per_m_out, nr.NEON.usd_per_search) == ("google/gemini-4-neon", 3.0, 15.0,
                                                                                                    0.014)
    assert nr.NEON.prompt_version == nr.SONNET.prompt_version and nr.NEON.max_searches == nr.SONNET.max_searches
    assert nr.MAX_RUN_USD == 5.0 and nr.NEON.max_cost_usd_per_q == 0.20


def test_groups_add_resolution_page_for_readable_links():
    assert nr.group_of(source_links.USABLE) == "resolution_page" and nr.group_of(source_links.JS) == "javascript"
    assert nr.group_of(source_links.PDF) is None


def _call(block, cost=0.05, searches=2, error=None):
    c = LlmCall(purpose="exp024_researcher", provider="openrouter", model="m", params={}, prompt="p", requested_at=AS_OF,
                cost_usd=cost, error=error)
    c.extra = {"searches": searches, "researcher_block": {"block": block}}
    return c


BLOCK = {"current": {"value": "4.2", "as_of": "2026-04-28", "url": "https://x.example/a", "quote": "4.2", "label": rr.CHECKED},
         "history": [{"date": "2026-03-01", "value": "4.0", "url": "https://x.example/b", "label": rr.UNCHECKED}],
         "developments": [], "not_found": []}
PICKS = {"questions": [{"question_id": i, "group": g, "type": "numeric", "question": "q", "snapshot": Q.to_dict()}
                       for i, g in ((1, "javascript"), (2, "index"), (3, "resolution_page"))]}


def test_run_writes_both_readers_and_stops_before_the_cap(tmp_path):
    seen = []

    async def fake_build(snap, clock, cfg):
        seen.append(cfg.model)
        return [_call(BLOCK, cost=0.10 if "neon" in cfg.model else 0.06)], None, []

    rows = asyncio.run(nr.run(PICKS, tmp_path, 0.60, build=fake_build, clock=FixedClock(AS_OF)))
    assert seen[:2] == [nr.SONNET.model, nr.NEON.model]
    # after q1 and q2 ($0.32 spent) Sonnet needs 0.25 reserve: 0.57 <= 0.60 runs; Neon then needs 0.35: stop
    assert [(r["question_id"], r["reader"]) for r in rows] == [(1, "sonnet"), (1, "neon"), (2, "sonnet"), (2, "neon"), (3, "sonnet")]
    r = rows[0]
    assert (r["status"], r["value"], r["label"], r["history_rows"], r["history_checked"], r["verdict"]) == (
        "found", "4.2", rr.CHECKED, 1, 0, "")
    assert list(csv.DictReader((tmp_path / "sheet.csv").open(encoding="utf-8-sig")))[0]["reader"] == "sonnet"


def test_row_statuses():
    q = PICKS["questions"][0]
    assert nr.row_for("neon", q, [_call(None)], [], 1)["status"] == "nothing usable"
    assert nr.row_for("neon", q, [_call({**BLOCK, "current": None})], [], 1)["verdict"] == "not found"
    assert nr.row_for("neon", q, [_call(None, error="HTTP 502")], ["x"], 1)["status"] == "error"
    assert nr.row_for("neon", q, [], ["skipped"], 1)["status"] == "error"


def _rows(reader, found, wrong=0, n=20, cost=0.1):
    return [{"question_id": i, "group": "index", "reader": reader, "value": "v",
             "verdict": "found" if i < found else "wrong" if i < found + wrong else "not found", "cost_usd": cost, "label": "",
             "searches": 2, "seconds": 10} for i in range(n)]


@pytest.mark.parametrize("neon,sonnet,wrong,cost,expect", [
    (12, 12, 0, 0.10, "pass"), (12, 13, 0, 0.10, "fail"), (11, 5, 0, 0.10, "fail"), (14, 9, 1, 0.10, "fail"), (14, 9, 0, 0.16, "fail")])
def test_decision_rule(neon, sonnet, wrong, cost, expect):
    assert nr.verdict(_rows("neon", neon, wrong, cost=cost), _rows("sonnet", sonnet))[0] == expect


def test_unchecked_or_short_is_open_and_report_pairs():
    rows = _rows("neon", 12)
    rows[15]["verdict"] = ""
    assert nr.verdict(rows, _rows("sonnet", 10))[0] == "open"
    assert nr.verdict(_rows("neon", 12, n=19), _rows("sonnet", 10))[0] == "open"
    assert nr.verdict(_rows("neon", 11, n=17), _rows("sonnet", 10, n=17), n=17)[0] == "pass"  # 60%: 11 of 17
    assert nr.verdict(_rows("neon", 10, n=17), _rows("sonnet", 9, n=17), n=17)[0] == "fail"
    text = "\n".join(nr.report_lines(_rows("neon", 12) + _rows("sonnet", 10)))
    assert "both correct 10, only Neon 2, only Sonnet 0, neither 8" in text and "Neon **pass**" in text
