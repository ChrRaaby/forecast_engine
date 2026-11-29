"""FAST lane (EXP-017): picker, series, scrubber, guards, resolver and runner, all offline."""
import asyncio
import json
from datetime import date, datetime, timedelta, timezone

import pytest

from fastlane import picker, resolve, run, series
from fastlane.guard import AskNewsGuard, GuardStop, SpendGuard
from fastlane.scrub import scrub_bundle, scrub_text
from forecast_engine.clock import FixedClock
from forecast_engine.schema import LlmCall, ResearchBundle, ResearchItem

NOW = datetime(2026, 11, 16, 21, 0, tzinfo=timezone.utc)
AFTER = datetime(2026, 11, 25, 3, 0, tzinfo=timezone.utc)


def _market(i, end_days=5, liq=20000, closed=False, title=None, price=0.37):
    end = (NOW + timedelta(days=end_days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {"id": str(i), "question": title or f"Will thing {i} happen?", "outcomes": '["Yes", "No"]',
            "outcomePrices": json.dumps([str(price), str(round(1 - price, 4))]),
            "clobTokenIds": '["t1", "t2"]', "createdAt": "2026-11-01T00:00:00Z", "endDate": end, "liquidityNum": liq,
            "closed": closed, "active": True, "description": "Resolves Yes if it happens."}


def _event(eid, markets, tags=("politics",)):
    return {"id": str(eid), "slug": f"ev-{eid}", "title": f"Event {eid}", "tags": [{"slug": t} for t in tags], "markets": markets}


# ---- picker ----

def test_picker_filters_and_caps():
    events = [
        _event(1, [_market(11), _market(12)]),                       # two markets, one event: only one may be picked
        _event(2, [_market(21, end_days=1)]),                        # closes too soon
        _event(3, [_market(31, end_days=9)]),                        # too far
        _event(4, [_market(41, liq=100)]),                           # illiquid
        _event(5, [_market(51, closed=True)]),                       # closed
        _event(6, [_market(61)], tags=("crypto", "bitcoin")),        # crypto: not source A
        _event(7, [_market(71)]),
    ]
    ids = sorted(q.snapshot.question_id - 1_000_000_000 for q in picker.pick(events, NOW))
    assert not {21, 31, 41, 51, 61} & set(ids)
    assert len([i for i in ids if i in (11, 12)]) == 1 and 71 in ids


def test_picker_price_band_and_price_never_reaches_the_question():
    events = [_event(1, [_market(1, price=0.04)]), _event(2, [_market(2, price=0.96)]), _event(3, [_market(3, price=0.1)]),
              _event(4, [_market(4, price=0.9)]), _event(5, [_market(5, price=0.4321)])]
    got = {q.snapshot.question_id - 1_000_000_000: q for q in picker.pick(events, NOW)}
    assert set(got) == {3, 4, 5}  # under 10% and over 90% are dropped, the edges stay
    q = got[5]
    assert q.price_at_pick == pytest.approx(0.4321)
    blob = json.dumps(q.snapshot.to_dict()) + json.dumps(q.meta) + json.dumps(q.to_pick(NOW))
    assert "0.4321" not in blob and "4321" not in blob and "outcomePrices" not in blob


def test_picker_ids_cannot_collide_with_metaculus_or_series():
    q = picker.pick([_event(1, [_market(46858)])], NOW)[0]
    assert q.snapshot.question_id == 1_000_046_858


def test_picker_respects_max_picks_already_picked_tag_caps_and_is_deterministic():
    events = [_event(i, [_market(100 + i)]) for i in range(20)]
    assert len(picker.pick(events, NOW, cfg=picker.PickerConfig(max_picks=5))) == 5
    first = picker.pick(events, NOW, cfg=picker.PickerConfig(max_picks=20))
    again = picker.pick(events, NOW, {q.key for q in first[:3]}, picker.PickerConfig(max_picks=20))
    assert not {q.key for q in first[:3]} & {q.key for q in again}
    recurring = [_event(i, [_market(200 + i)], tags=("recurring",)) for i in range(6)]
    assert len(picker.pick(recurring, NOW)) == 4  # a tag with its own cap
    a = [q.key for q in picker.pick(events, NOW)]
    assert a == [q.key for q in picker.pick(list(reversed(events)), NOW)]


def test_picker_leaves_out_word_count_and_mention_markets():
    events = [_event(1, [_market(1)], tags=("tweets-markets",)), _event(2, [_market(2)], tags=("mention-markets",)),
              _event(3, [_market(3, title="Elon Musk # tweets November 27 - December 4?: Will he post 280-299?")]),
              _event(4, [_market(4, title="What will Jensen Huang say during his keynote?: Will Jensen Huang say Robot?")]),
              _event(5, [_market(5, title="Will Powell mention inflation?")]),
              _event(6, [_market(6, title="Will the November unemployment rate be 4.0%?")])]
    assert [q.meta["market_id"] for q in picker.pick(events, NOW)] == ["6"]


def test_picker_drops_questions_about_market_odds():
    about_odds = _market(1, title="Democratic 2028 presidential odds 64-66% on November 27?")
    by_rules = _market(2) | {"description": "Resolves by the Polymarket price of the named market."}
    plain = _market(3) | {"description": "This market resolves Yes if it happens. See Polymarket for help."}
    got = picker.pick([_event(1, [about_odds]), _event(2, [by_rules]), _event(3, [plain])], NOW)
    assert [q.meta["market_id"] for q in got] == ["3"]


def test_picker_caps_a_theme_spread_over_many_events_but_not_broad_sections():
    broad = ("politics", "elections", "global-elections", "international-election-props")
    events = [_event(i, [_market(800 + i)], tags=(*broad, "spain")) for i in range(20)]
    events += [_event(100 + i, [_market(900 + i)], tags=(*broad, "taiwan", "taiwan-elections")) for i in range(10)]
    events += [_event(200 + i, [_market(950 + i)], tags=(*broad, f"topic-{i}")) for i in range(4)]
    got = picker.pick(events, NOW)
    spain = [q for q in got if "spain" in q.meta["tags"]]
    taiwan = [q for q in got if "taiwan" in q.meta["tags"]]
    assert len(spain) == 2 and len(taiwan) == 2
    assert len(got) == 8  # the four unrelated topics share only broad sections, so all stay


# ---- odds scrubber ----

def test_scrub_removes_odds_and_market_mentions_and_keeps_news():
    text = ("The senator announced the bill on Monday.\nPolymarket traders give it a 62% chance. Analysts expect a vote next week.\n"
            "The odds are 3-1 against. Debate starts Tuesday.")
    out, n = scrub_text(text)
    assert n == 2 and "Polymarket" not in out and "odds" not in out and "62" not in out
    assert "announced the bill" in out and "Debate starts Tuesday." in out


def test_scrub_handles_abbreviations_trades_at_betting_and_drops_whole_paragraphs():
    out, n = scrub_text("The U.S. contract trades at 37% on the exchange. Congress meets Tuesday.")
    assert "37%" not in out and "Congress meets Tuesday." in out
    # a venue named anywhere in a paragraph takes the paragraph with it (the figure may sit in a neighbouring sentence)
    out, n = scrub_text("Bettors piled in on Friday.\nThe vote is 52-48 in favour. It passed.\n\nPolls close at 8pm. Kalshi lists it at 71.\nWeather is clear.")
    assert "71" not in out and "Bettors" not in out and "It passed." in out and "Weather is clear." in out
    assert "Polls close at 8pm." not in out  # same paragraph as the Kalshi line
    assert scrub_text("Wagers on the outcome surged.")[0] == ""
    assert scrub_text("Mr. Smith said the U.S. economy grew.")[0] == "Mr. Smith said the U.S. economy grew."


def test_scrub_bundle_drops_market_hosts_and_reports_without_keeping_text():
    b = ResearchBundle(as_of=NOW, providers=["x"], calls=[], items=[
        ResearchItem(source="asknews_latest", text="Market says 70%.", url="https://polymarket.com/event/x", title="Will X?"),
        ResearchItem(source="asknews_latest", text="Prediction markets price it at 55%. Rain fell on Sunday.", url="https://news.example/a"),
        ResearchItem(source="gemini", text="Only news here."),
        ResearchItem(source="asknews_latest", text="Kalshi odds are 30%."),
    ])
    out, rep = scrub_bundle(b)
    assert rep.items_dropped == 3 and rep.sentences_removed == 2  # host item; venue paragraph; Kalshi item
    assert [i.text for i in out.items] == ["Only news here."]
    assert len(b.items) == 4  # the original is untouched
    assert "scrubbed" in rep.flag()


# ---- series ----

def _feed(url, params):
    if "open-meteo" in url:
        return {"daily": {"temperature_2m_max": [3.0 + i % 5 for i in range(15)]}}
    if "/ticker" in url:
        return {"price": "70000.0"}
    if url.endswith("/latest"):
        return {"rates": {params["symbols"]: 0.88}}
    raise AssertionError(url)


def test_series_are_number_questions_in_several_independent_families():
    qs = series.make_questions(_feed, NOW, n=12)
    assert len(qs) == 12
    fams = {q.meta["family"] for q in qs}
    assert {"weather", "quakes", "fx"} <= fams
    for fam, cap in (("crypto", 2), ("quakes", 2), ("fx", 2)):  # at most one in six of each
        assert sum(q.meta["family"] == fam for q in qs) <= cap
    for q in qs:
        s = q.snapshot
        assert s.question_type in ("numeric", "discrete") and s.question_id >= 2_000_000_000
        assert s.lower_bound is not None and s.upper_bound > s.lower_bound
        spot = q.meta.get("spot")
        if q.meta["family"] == "fx":
            assert s.upper_bound / s.lower_bound < 1.15  # +-6%, not +-20%
        if q.meta["family"] == "crypto":
            assert s.upper_bound / s.lower_bound < 2.1
        if q.meta["family"] == "weather":
            assert s.upper_bound - s.lower_bound < 40  # last two weeks' range + 8 each side, not -35..35
        if q.meta["family"] == "quakes":  # discrete axis: half a step outside the nominal ends
            assert (s.lower_bound, s.upper_bound, s.nominal_lower_bound, s.nominal_upper_bound) == (-0.5, 30.5, 0, 30)
        assert 3 <= (q.closes - NOW).days <= 9
        assert "polymarket" not in json.dumps(s.to_dict()).lower()
    assert len({q.key for q in qs}) == 12


def test_quake_windows_never_overlap_across_days():
    windows = []
    for d in range(10):
        now = NOW + timedelta(days=d)
        for q in series.make_questions(_feed, now, n=24):
            if q.meta["family"] == "quakes":
                windows.append((q.meta["first"], q.meta["last"]))
    windows = sorted(set(windows))
    assert windows
    for (f1, l1), (f2, l2) in zip(windows, windows[1:]):
        assert l1 < f2  # distinct blocks, never partly shared


def test_series_resolution_waits_and_handles_holidays():
    day = date(2026, 11, 19)
    start = int(datetime(2026, 11, 19, tzinfo=timezone.utc).timestamp())

    def get(url, params):
        if "candles" in url:
            return [[start, 1, 2, 3, 71000.0, 5]]
        if "frankfurter" in url:
            # 19 Nov was a holiday: the service answers with the rate of the 18th
            return {"date": "2026-11-18" if day.isoformat() in url else "2026-11-19", "rates": {"EUR": 0.89}}
        if "open-meteo" in url:
            return {"daily": {"temperature_2m_max": [7.5]}}
        if "usgs" in url:
            return {"count": 9}

    crypto = {"family": "crypto", "symbol": "BTC-USD", "day": day.isoformat()}
    assert series.resolve(get, crypto, datetime(2026, 11, 19, 12, tzinfo=timezone.utc)) is None  # day not over
    assert series.resolve(get, crypto, AFTER) == 71000.0
    fx = {"family": "fx", "symbol": "EUR", "day": day.isoformat()}
    assert series.resolve(get, fx, datetime(2026, 11, 20, 12, tzinfo=timezone.utc)) is None  # ECB publication not in yet
    assert series.resolve(get, fx, AFTER) == 0.89  # holiday: latest earlier rate counts
    assert series.resolve(get, {"family": "weather", "lat": 1, "lon": 2, "day": day.isoformat()}, AFTER) == 7.5
    assert series.resolve(get, {"family": "weather", "lat": 1, "lon": 2, "day": "2026-11-24"}, datetime(2026, 11, 25, 12, tzinfo=timezone.utc)) is None  # local day may not be over
    assert series.resolve(get, {"family": "quakes", "first": "2026-11-17", "last": "2026-11-19"}, AFTER) == 9.0
    assert series.resolve(get, {"family": "quakes", "first": "2026-11-17", "last": "2026-11-19"}, datetime(2026, 11, 20, 1, tzinfo=timezone.utc)) is None


# ---- resolver ----

def test_polymarket_outcome():
    mk = lambda closed, p: (lambda u, params: {"closed": closed, "outcomes": '["Yes","No"]', "outcomePrices": p})
    assert [resolve.polymarket_outcome(mk(*a), "1") for a in
            ((True, '["1","0"]'), (True, '["0","1"]'), (False, '["0.5","0.5"]'), (True, '["0.5","0.5"]'))] == [1, 0, None, None]


def _pick(key, source, closes, **meta):
    return {"key": key, "source": source, "question_id": 7, "closes": closes.isoformat(), "meta": meta, "type": "binary"}


def test_update_resolves_voids_and_counts(tmp_path):
    (tmp_path / "picks.jsonl").write_text("\n".join(json.dumps(p) for p in (
        _pick("pm:1", "polymarket", NOW - timedelta(days=2), market_id="1"),     # resolves
        _pick("pm:2", "polymarket", NOW - timedelta(days=40), market_id="2"),    # never resolves: void
        _pick("pm:3", "polymarket", NOW - timedelta(days=2), market_id="3"),     # stuck but not yet void
        _pick("pm:4", "polymarket", NOW + timedelta(days=2), market_id="4"),     # still open
    )) + "\n", encoding="utf-8")

    def get(url, params):
        if url.endswith("/1"):
            return {"closed": True, "outcomes": '["Yes","No"]', "outcomePrices": '["1","0"]'}
        return {"closed": False, "outcomes": '["Yes","No"]', "outcomePrices": '["0.5","0.5"]'}

    assert resolve.update(get, NOW, tmp_path) == {"resolved": 1, "voided": 1, "open": 2, "resolved_total": 2}
    assert resolve.update(get, NOW, tmp_path)["resolved"] == 0  # idempotent
    c = resolve.counts(tmp_path)
    assert c["by_source"]["polymarket"] == {"picked": 4, "resolved": 1, "voided": 1, "open": 2}
    assert not any("brier" in json.dumps(c).lower() for _ in [0])  # counts only


# ---- guards ----

def test_spend_guard_ledger_cap_google_fee_and_live_key(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENROUTER_LIVE_KEY", raising=False)
    monkeypatch.setenv("OPENROUTER_API_KEY", "k")
    path = tmp_path / "s.json"
    g = SpendGuard(cap_usd=1.0, state_path=path, init_ok=True)
    g.start(date(2026, 11, 20))
    g.add(0.5, google_queries=10)  # 0.5 + 10 * 0.014 = 0.64
    assert g.spent() == pytest.approx(0.64)
    with pytest.raises(GuardStop):
        g.add(0.4)
    g.save()
    assert json.loads(path.read_text())["google_queries"] == 10
    with pytest.raises(GuardStop):
        SpendGuard(cap_usd=1.0, state_path=path, init_ok=False).start(date(2026, 11, 20))  # cap reached, persisted
    with pytest.raises(GuardStop):
        SpendGuard(state_path=tmp_path / "t.json", init_ok=True).start(date(2027, 2, 1))
    monkeypatch.setenv("OPENROUTER_LIVE_KEY", "k")
    with pytest.raises(GuardStop):
        SpendGuard(state_path=tmp_path / "u.json", init_ok=True).start(date(2026, 11, 20))


def test_guards_fail_closed_on_missing_or_corrupt_state(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENROUTER_LIVE_KEY", raising=False)
    with pytest.raises(GuardStop):
        SpendGuard(state_path=tmp_path / "none.json", init_ok=False).start(date(2026, 11, 20))
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    with pytest.raises(GuardStop):
        SpendGuard(state_path=bad, init_ok=True).start(date(2026, 11, 20))
    a = _news(tmp_path, state="none2.json", init_ok=False)
    assert not a.allow(1)
    assert _news(tmp_path, state="ok.json").allow(1)
    assert not _news(tmp_path, state="bad.json").allow(1)


def _usage(path, **kw):
    d = {"as_of": "2026-11-23", "renews": "2026-11-29", "period_used": 891, "plan_credits": 500, "wallet_usd": 21.42,
         "usd_per_credit": 0.0092, **kw}
    path.write_text(json.dumps(d), encoding="utf-8")
    return path


def _news(tmp_path, state="a.json", today=date(2026, 11, 23), init_ok=True, usage=None, **kw):
    return AskNewsGuard(usage_path=_usage(tmp_path / f"usage-{state}", **(usage or {})), state_path=tmp_path / state, today=today,
                        init_ok=init_ok, **kw)


def test_asknews_guard_uses_a_dated_reading_and_fails_closed(tmp_path):
    assert _news(tmp_path, "ok.json").allow(1)
    assert "renewed" in _news(tmp_path, "r.json", today=date(2026, 11, 29)).why_not()
    assert "days old" in _news(tmp_path, "o.json", today=date(2026, 12, 1), usage={"renews": "2026-12-29"}).why_not()
    assert "future" in _news(tmp_path, "f.json", today=date(2026, 11, 22)).why_not()
    missing = AskNewsGuard(usage_path=tmp_path / "nope.json", state_path=tmp_path / "m.json", today=date(2026, 11, 23), init_ok=True)
    assert "no readable" in missing.why_not()
    for bad in ({"wallet_usd": "x"}, {"usd_per_credit": 0}, {"as_of": "soon"}, {"wallet_usd": -1}):
        assert not _news(tmp_path, "b.json", usage=bad).allow(1)


def test_asknews_guard_holds_back_two_weeks_of_other_use_and_counts_its_own(tmp_path):
    # reserve 14 * 42 = 588, one day of other use 42: exactly 631 credits left are needed for one more
    mk = lambda credits, n, **kw: _news(tmp_path, n, usage={"wallet_usd": float(credits), "usd_per_credit": 1.0}, **kw)
    assert mk(631, "e.json").allow(1) and not mk(630, "e2.json").allow(1)
    assert not mk(631, "e3.json", today=date(2026, 11, 24)).allow(1)  # a day later 42 more are assumed used
    g = mk(633, "e4.json")
    g.take(1)
    assert g.allow(1)  # its own credit since the reading is subtracted: 633 - 1 - 42 - 1 = 589
    g.take(1)
    assert g.allow(1) and not g.allow(2)
    with_plan = _news(tmp_path, "p.json", usage={"period_used": 100, "wallet_usd": 231.0, "usd_per_credit": 1.0})
    assert with_plan.allow(1)  # 400 plan credits left + 231 in the wallet


def test_asknews_guard_caps_and_counts_skips(tmp_path):
    g = _news(tmp_path, daily_cap=3, total_cap=5)
    for _ in range(3):
        assert g.allow(1)
        g.take(1)
    assert not g.allow(1)
    g.skip(1)
    g.today = date(2026, 11, 24)
    assert g.allow(1) and g.allow(2) and not g.allow(3)  # total cap 5, 3 used
    assert json.loads((tmp_path / "a.json").read_text())["skipped"] == 1 and g.skipped_run == 1


# ---- runner ----

def test_run_refuses_without_go_and_switch(monkeypatch, capsys):
    monkeypatch.delenv("FASTLANE_ON", raising=False)
    assert run.main(["--run"]) == 2
    monkeypatch.setenv("FASTLANE_ON", "1")
    assert run.main(["--run"]) == 2  # still no --go
    assert "refusing to spend" in capsys.readouterr().out


class _Llm:
    def __init__(self):
        self.prompts = []

    async def complete(self, *, model, prompt, purpose, max_tokens, reasoning_effort=None):
        self.prompts.append(prompt)
        out = '{"refers_to": "YES", "why": "ok"}' if purpose != "forecast" else "Probability: 30%"
        return LlmCall(purpose=purpose, provider="openrouter", model=model, params={}, prompt=prompt, requested_at=NOW,
                       output=out, tokens_in=10, tokens_out=5, cost_usd=0.01)


def _no_keys(monkeypatch):
    for k in ("ASKNEWS_API_KEY", "ASKNEWS_CLIENT_ID", "ASKNEWS_SECRET", "GEMINI_API_KEY"):
        monkeypatch.delenv(k, raising=False)


def test_run_questions_records_flags_private_prices_and_counts_asknews_skips(tmp_path, monkeypatch):
    _no_keys(monkeypatch)
    qs = picker.pick([_event(i, [_market(400 + i, price=0.3 + i / 100)]) for i in range(3)], NOW)
    spend = SpendGuard(cap_usd=80.0, state_path=tmp_path / "s.json", init_ok=True)
    news = _news(tmp_path)
    llm = _Llm()
    out = asyncio.run(run.run_questions(qs, ("cheap",), FixedClock(NOW), llm, spend, news, root=tmp_path))
    assert out["questions"] == 3 and out["records"] == 3 and out["asknews_credits"] == 3 and out["asknews_skipped"] == 0
    recs = sorted((tmp_path / "forecasts").glob("*-fast-cheap/q*.json"))
    rec = json.loads(recs[0].read_text(encoding="utf-8"))
    assert rec["status"] == "fastlane" and rec["published"] is False and rec["provenance"]["role"] == "fastlane"
    assert any("research incomplete" in f for f in rec["flags"])  # no keys in tests: said on the record, not hidden
    # the market price lives only in the private file: not in any record, pick row or prompt
    prices = [json.loads(l) for l in (tmp_path / "market_prices.jsonl").read_text().splitlines()]
    assert len(prices) == 3 and all(0.3 <= p["price_at_pick"] <= 0.33 for p in prices)
    for r in recs:
        assert "price_at_pick" not in r.read_text(encoding="utf-8")
    assert "price_at_pick" not in (tmp_path / "picks.jsonl").read_text()
    assert not any("0.31" in p or "0.32" in p for p in llm.prompts)
    assert json.loads((tmp_path / "s.json").read_text())["ledger_usd"] > 0  # saved after the questions
    assert json.loads((tmp_path / "a.json").read_text())["total"] == 3


def test_question_is_skipped_not_degraded_when_asknews_is_refused(tmp_path, monkeypatch):
    _no_keys(monkeypatch)
    qs = picker.pick([_event(i, [_market(700 + i)]) for i in range(3)], NOW)
    llm, news = _Llm(), _news(tmp_path, today=date(2026, 11, 29))
    out = asyncio.run(run.run_questions(qs, ("cheap",), FixedClock(NOW), llm, SpendGuard(state_path=tmp_path / "s.json", init_ok=True),
                                        news, root=tmp_path))
    assert out["questions"] == 0 and out["records"] == 0 and out["asknews_skipped"] == 3 and "renewed" in out["asknews_why"]
    assert llm.prompts == [] and run.load_picks(tmp_path) == []  # nothing spent, and the questions can be picked again
    assert json.loads((tmp_path / "a.json").read_text())["skipped"] == 3


def test_run_stops_before_picking_without_a_usage_reading(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("OPENROUTER_LIVE_KEY", raising=False)
    monkeypatch.setenv("FASTLANE_ON", "1")
    (tmp_path / "data/fastlane").mkdir(parents=True)
    (tmp_path / "data/fastlane/spend.json").write_text('{"ledger_usd": 0}')
    (tmp_path / "data/fastlane/asknews.json").write_text("{}")
    assert run.main(["--run", "--go"]) == 0  # no network in tests: it must stop before any request
    assert "stopped before picking: no readable AskNews usage reading" in capsys.readouterr().out


def test_run_fails_when_the_spend_state_cannot_be_saved(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("OPENROUTER_LIVE_KEY", raising=False)
    monkeypatch.setenv("OPENROUTER_API_KEY", "k")
    monkeypatch.setenv("FASTLANE_ON", "1")
    monkeypatch.setattr(run.AskNewsGuard, "why_not", lambda self, credits=1: None)
    monkeypatch.setattr(run, "collect", lambda *a, **k: [])
    lane = tmp_path / "data/fastlane"
    lane.mkdir(parents=True)
    (lane / "spend.json").write_text('{"ledger_usd": 0}')
    assert run.main(["--run", "--go"]) == 0

    async def lose_state(*a, **k):
        (lane / "spend.json").write_text("{broken")
        return {}

    monkeypatch.setattr(run, "run_questions", lose_state)
    assert run.main(["--run", "--go"]) == 1


def test_ledger_counts_research_step_cost_once(tmp_path, monkeypatch):
    """A research step that makes a paid call (EXP-013 writer) is charged once in the ledger, not twice."""
    _no_keys(monkeypatch)
    from forecast_engine import research_v2
    from forecast_engine.config import SHADOW_CONFIGS

    async def fake_apply(q, bundle, clock, cfg, llm, cache=None):
        out = research_v2.copy_bundle(bundle)
        out.calls.append(LlmCall(purpose="research", provider="openrouter", model="m", params={}, prompt="p", requested_at=NOW,
                                 cost_usd=0.5))
        return out

    monkeypatch.setattr(research_v2, "apply", fake_apply)
    monkeypatch.setattr(research_v2, "active", lambda cfg: True)
    qs = picker.pick([_event(1, [_market(600)])], NOW)
    spend = SpendGuard(state_path=tmp_path / "s.json", init_ok=True)
    out = asyncio.run(run.run_questions(qs, ("cheap",), FixedClock(NOW), _Llm(), spend,
                                        _news(tmp_path),
                                        root=tmp_path, max_run_usd=5.0))
    rec = json.loads(next((tmp_path / "forecasts").glob("*-fast-cheap/q*.json")).read_text(encoding="utf-8"))
    true_cost = rec["cost_usd"]  # the record's own total: research step 0.5 + forecasters + polarity check
    assert true_cost == pytest.approx(0.5 + 0.01 * 6, abs=1e-6)
    assert json.loads((tmp_path / "s.json").read_text())["ledger_usd"] == pytest.approx(true_cost)
    assert out["usd"] == pytest.approx(true_cost)


def test_run_questions_numeric_series_question(tmp_path, monkeypatch):
    _no_keys(monkeypatch)

    class NumLlm(_Llm):
        async def complete(self, **kw):
            call = await super().complete(**kw)
            if kw["purpose"] == "forecast":
                call.output = "Percentile 10: 1\nPercentile 20: 2\nPercentile 40: 3\nPercentile 60: 4\nPercentile 80: 5\nPercentile 90: 6"
            return call

    qs = [q for q in series.make_questions(_feed, NOW, n=12) if q.meta["family"] == "weather"][:1]
    out = asyncio.run(run.run_questions(qs, ("cheap",), FixedClock(NOW), NumLlm(),
                                        SpendGuard(state_path=tmp_path / "s.json", init_ok=True),
                                        _news(tmp_path), root=tmp_path))
    assert out["records"] == 1 and out["failed"] == 0


def test_default_run_cap_is_two_dollars():
    assert run.DEFAULT_MAX_RUN_USD == 2.0


def test_run_questions_stops_at_run_cost_cap(tmp_path, monkeypatch):
    _no_keys(monkeypatch)
    qs = picker.pick([_event(i, [_market(500 + i)]) for i in range(5)], NOW)
    out = asyncio.run(run.run_questions(qs, ("cheap",), FixedClock(NOW), _Llm(), SpendGuard(state_path=tmp_path / "s.json", init_ok=True),
                                        _news(tmp_path), root=tmp_path,
                                        max_run_usd=0.02))
    assert out["stopped"] and out["questions"] < 5
