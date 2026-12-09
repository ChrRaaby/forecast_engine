"""B-101 cost watch: what is counted, when it warns, whom it tells. Offline, made-up numbers."""
import json
from datetime import date, datetime, timedelta, timezone

import pytest

import tools.build_monitor as bm
import tools.cost_watch as cw

NOW = datetime(2026, 11, 23, 12, 0, tzinfo=timezone.utc)
EVENING = datetime(2026, 11, 23, 22, 0).astimezone()  # 22:00 local, wherever the test runs
LIVE_HASH = "d7d19c6f8464"


def _fact(arm="live", days_ago=1.0, forecasts=0.17, steps=0.02, credits=7, queries=3, h=LIVE_HASH, gemini=0.0):
    return {"arm": arm, "at": (NOW - timedelta(days=days_ago)).isoformat()[:19], "qid": 1, "hash": h, "forecasts": forecasts,
            "openrouter_steps": steps, "gemini_steps": gemini, "credits": credits, "queries": queries}


def _lines(facts, season=(), keys=(), limit=250.0, reading=None, lane=0):  # no account reading: B-106 line is INFO
    return {x.key: x for x in cw.evaluate(facts, list(season), list(keys), limit, reading, lane, NOW)}


def _call(purpose, provider, cost=0.0, at="t1", **extra):
    return {"purpose": purpose, "provider": provider, "model": "m", "requested_at": at, "cost_usd": cost, "extra": extra}


def _record(calls, n=2, cost=0.05, h=LIVE_HASH):
    return {"as_of": "2026-11-22T10:00:00+00:00", "question": {"question_id": 5}, "config_hash": h,
            "forecasters": [{"call": {"cost_usd": cost}, "check": {"cost_usd": 0.01}} for _ in range(n)], "research": {"calls": calls}}


def test_google_fee_is_not_real_spend_and_shared_steps_count_once():
    calls = [_call("research", "gemini", cost=0.002), _call("exp013_brief_writer", "gemini", cost=0.06, token_cost_usd=0.011,
                                                           search_queries=["a", "b"]),
             _call("exp013_source_extract", "openrouter", cost=0.02), _call("exp013_news", "asknews", asknews_credits=5),
             _call("research", "asknews", at="t0", asknews_calls=1)]
    seen = set()
    live = cw.record_facts("20261122T100000Z-tournament", _record(calls), seen)
    arm = cw.record_facts("20261122T100000Z-tournament-shadow-exp013-b-source", _record(calls), seen)
    assert live["forecasts"] == pytest.approx(0.12) and live["openrouter_steps"] == pytest.approx(0.02)
    assert live["gemini_steps"] == pytest.approx(0.013) and (live["credits"], live["queries"]) == (6, 2)
    assert arm["arm"] == "exp013-b-source" and arm["forecasts"] == pytest.approx(0.12)
    assert (arm["openrouter_steps"], arm["gemini_steps"], arm["credits"], arm["queries"]) == (0, 0, 0, 0)  # the live one paid


def test_a_failed_asknews_call_is_not_counted_as_credits():
    c = _call("exp013_news", "asknews", asknews_credits=5) | {"error": "400"}
    assert cw.record_facts("20261122T100000Z-tournament", _record([c]), set())["credits"] == 0


def test_live_cost_per_question_warns_above_its_limit_and_only_with_enough_questions():
    assert _lines([_fact() for _ in range(10)])[f"live per question ({LIVE_HASH})"].status == "OK"
    assert _lines([_fact(forecasts=0.25) for _ in range(10)])[f"live per question ({LIVE_HASH})"].status == "WARN"
    assert _lines([_fact(forecasts=0.25) for _ in range(3)])[f"live per question ({LIVE_HASH})"].status == "INFO"
    old = [_fact(forecasts=0.25, days_ago=20) for _ in range(10)]  # outside the window
    assert f"live per question ({LIVE_HASH})" not in _lines(old)


def test_failed_questions_are_left_out_of_per_question_averages():
    # 2026-12-01: the account ran dry, most live forecasts failed and cost ~$0; they must not make the averages look cheap
    rows = [_fact() for _ in range(10)] + [_fact(forecasts=0.0, steps=0.0, credits=0) | {"ok": False} for _ in range(30)]
    rows += [_fact("exp013-b-source", 2, 0.01, 0, credits=0), _fact("exp013-frontier-old", 2, 0.15, 0, credits=0)]
    rows += [_fact("exp013-frontier-old", 2, 0.0, 0, credits=0) | {"ok": False} for _ in range(5)]
    x = _lines(rows)
    live = x[f"live per question ({LIVE_HASH})"].text
    assert "$0.190 per question" in live and "30 failed left out" in live
    assert "7.0 credits per question" in x["AskNews per question"].text
    assert "$0.150 per question (1 answered)" in x["EXP-013 frontier arm per question"].text
    assert cw.record_facts("20261201T180000Z-tournament", _record([]) | {"n_forecasters_ok": 0}, set())["ok"] is False
    assert cw.record_facts("20261201T180000Z-tournament", _record([]), set())["ok"] is True


def test_season_and_key_projections():
    slow, fast = [("2026-11-13T10:00", 31.0), ("2026-11-23T10:00", 41.0)], [("2026-11-13T10:00", 31.0), ("2026-11-23T10:00", 101.0)]
    assert _lines([], season=slow)["season cap"].status == "OK" and _lines([], season=fast)["season cap"].status == "WARN"
    key = [("2026-11-15T20:36", 54.70), ("2026-11-23T22:00", 82.32)]  # the real readings: $3.43 a day, limit reached in January
    x = _lines([], keys=key)["experiments key"]
    assert x.status == "WARN" and "2027-01-1" in x.text
    assert _lines([], keys=[("2026-11-15T20:36", 54.70), ("2026-11-23T22:00", 56.00)])["experiments key"].status == "OK"
    assert _lines([], keys=[("2026-11-23T22:00", 56.00)])["experiments key"].status == "INFO"  # one reading: no pace yet


def test_exp013_lines():
    rows = [_fact("exp013-b-source", 9, 0.01, 0.005)] + [_fact("exp013-f-frontier-full", 5, 0.21, 0) for _ in range(5)]
    x = _lines(rows)
    assert x["EXP-013 cheap arms"].status == "OK" and x["EXP-013 frontier arm per question"].status == "WARN"
    at_accepted = rows[:1] + [_fact("exp013-frontier-old", 5, 0.17, 0) for _ in range(5)]
    assert _lines(at_accepted)["EXP-013 frontier arm per question"].status == "OK"  # Christian accepted ~$0.17 (2026-11-23)
    assert _lines([_fact("exp013-c-writer", 9, 1.0, 0, gemini=12.0)])["EXP-013 cheap arms"].status == "WARN"
    both = [_fact("exp013-f-frontier-full", 9, 0.1, 0), _fact("exp013-frontier-old", 1, 0.1, 0), _fact("exp013-b-source", 9, 0, 0)]
    assert "(2 answered)" in _lines(both)["EXP-013 frontier arm per question"].text  # F and its successor are one line


def test_exp024_line():
    assert "EXP-024 researcher shadow" not in _lines([_fact()])  # switched off: no line
    q = lambda arm, i, f, st: {**_fact(arm, 5, f, st), "qid": i}  # noqa: E731
    ok = [x for i in range(10) for x in (q("exp024-control", i, 0.01, 0), q("exp024-researcher", i, 0.01, 0.06))]
    x = _lines(ok)["EXP-024 researcher shadow"]
    assert x.status == "OK" and "$0.080 per question" in x.text
    dear = [x for i in range(10) for x in (q("exp024-control", i, 0.01, 0), q("exp024-researcher", i, 0.01, 0.15))]
    assert _lines(dear)["EXP-024 researcher shadow"].status == "WARN"


def test_asknews_lines_name_the_driver():
    reading = {"as_of": "2026-11-23", "renews": "2026-11-29", "period_used": 891, "plan_credits": 500, "wallet_usd": 21.42,
               "usd_per_credit": 0.0092}
    x = _lines([_fact() for _ in range(40)], reading=reading)
    assert x["AskNews per question"].status == "OK" and x["AskNews burn"].status == "OK" and x["AskNews wallet"].status == "OK"
    x = _lines([_fact(credits=10) for _ in range(40)], reading=reading)
    assert x["AskNews per question"].status == "WARN" and x["AskNews burn"].status == "WARN"
    x = _lines([_fact() for _ in range(20)], reading=reading, lane=400)
    assert x["AskNews burn"].status == "WARN" and "mostly fast lane" in x["AskNews burn"].text and x["AskNews wallet"].status == "WARN"


def test_wallet_projection_by_hand():
    reading = {"as_of": "2026-11-23", "renews": "2026-11-29", "period_used": 891, "plan_credits": 500, "wallet_usd": 21.42,
               "usd_per_credit": 0.0092}
    # 6 days x 42 all over the plan; then two 30-day periods of 1,260 credits (760 over each); then 4 days inside the plan
    want = 21.42 - 0.0092 * (6 * 42 + 760 + 760)
    assert cw.wallet_at_horizon(reading, 42, date(2027, 1, 31), NOW.date()) == pytest.approx(want)


def test_the_newest_reading_wins(tmp_path):
    for n, d in (("a", "2026-11-20"), ("b", "2026-11-23")):
        (tmp_path / n).write_text(json.dumps({"as_of": d, "renews": "2026-11-29"}))
    (tmp_path / "broken").write_text("{oops")
    got = cw.asknews_reading([tmp_path / "a", tmp_path / "broken", tmp_path / "missing", tmp_path / "b"])
    assert got["as_of"] == "2026-11-23" and cw.asknews_reading([tmp_path / "missing"]) is None


def test_notified_once_then_reminded_and_again_after_recovery(tmp_path, monkeypatch):
    shown, state = [], {"status": "WARN"}
    monkeypatch.setattr(cw, "toast", lambda title, text: shown.append(text) or True)
    monkeypatch.setattr(cw, "openrouter_key", lambda: None)
    monkeypatch.setattr(cw, "evaluate", lambda *a, **k: [cw.Line("season cap", state["status"], "too much")])
    go = lambda d: cw.run(True, True, EVENING + timedelta(days=d), tmp_path, tmp_path)  # noqa: E731
    go(0), go(1)
    assert len(shown) == 1  # told once, not every day
    go(8)
    assert len(shown) == 2  # reminder after a week
    state["status"] = "OK"
    go(9)
    state["status"] = "WARN"
    go(10)
    assert len(shown) == 3  # it held again, then failed again: told at once
    assert "do not hold" in (tmp_path / "latest.md").read_text(encoding="utf-8")


def test_a_notification_that_could_not_be_shown_is_tried_again(tmp_path, monkeypatch):
    tries = []
    monkeypatch.setattr(cw, "toast", lambda *a: tries.append(1) and False)
    monkeypatch.setattr(cw, "openrouter_key", lambda: None)
    monkeypatch.setattr(cw, "evaluate", lambda *a, **k: [cw.Line("season cap", "WARN", "too much")])
    for d in (0, 1):
        cw.run(True, True, EVENING + timedelta(days=d), tmp_path, tmp_path)
    assert len(tries) == 2


def test_the_archive_task_gets_the_warnings_and_is_never_blocked(monkeypatch):
    monkeypatch.setattr(cw, "run", lambda **k: [cw.Line("a", "WARN", "too much"), cw.Line("b", "OK", "fine")])
    assert bm.cost_warnings() == ["COST too much"]

    def boom(**k):
        raise ValueError("synthetic")

    monkeypatch.setattr(cw, "run", boom)
    assert bm.cost_warnings() == ["cost watch failed: ValueError: synthetic"]


def test_alerts_wait_for_the_evening_and_a_missed_evening_is_caught_up(tmp_path, monkeypatch):
    """Christian, 2026-11-24: alerts around 10 pm. Runs at logon or in the morning hold them back."""
    shown = []
    monkeypatch.setattr(cw, "toast", lambda title, text: shown.append(text) or True)
    monkeypatch.setattr(cw, "openrouter_key", lambda: None)
    monkeypatch.setattr(cw, "evaluate", lambda *a, **k: [cw.Line("season cap", "WARN", "too much")])
    go = lambda day, h, m=0, d=tmp_path: cw.run(True, True, datetime(2026, 11, day, h, m).astimezone(), d, d)  # noqa: E731
    go(24, 9), go(24, 20, 8), go(24, 21, 44)
    assert not shown
    go(24, 22, 0)
    assert len(shown) == 1
    go(24, 23), go(25, 9), go(25, 22)
    assert len(shown) == 1  # told once
    off = tmp_path / "off"
    off.mkdir()
    go(24, 20, d=off)  # seen at logon, then the PC is off at 22:00
    assert len(shown) == 1
    go(25, 9, d=off)  # the next run shows it at once
    assert len(shown) == 2
    night = tmp_path / "night"
    night.mkdir()
    go(25, 0, 30, d=night)  # first seen after midnight: waits for that evening
    go(25, 9, d=night)
    assert len(shown) == 2
    go(25, 22, d=night)
    assert len(shown) == 3


def test_the_notification_stays_on_screen_and_its_text_cannot_break_it(monkeypatch):
    import xml.etree.ElementTree as ET

    got = {}

    class Done:
        returncode = 0

    monkeypatch.setattr(cw.subprocess, "run", lambda *a, **k: got.update(k["env"]) or Done())
    assert cw.toast("a & b", "<x> \"y\" 'z' $100")
    t = ET.fromstring(got["COST_WATCH_TOAST"])
    assert t.get("scenario") == "reminder" and t.find("actions/action").get("arguments") == "dismiss"
    assert [x.text for x in t.iter("text")] == ["a & b", "<x> \"y\" 'z' $100"]


# ------------------------------------------------------------------------------------------- B-106 account balance
BAL = "OpenRouter account balance"


def _bal(credits=225.0, usage=125.0, rows=None, season=(), keys=()):
    return {x.key: x for x in cw.evaluate([], list(season), list(keys), None, None, 0, NOW, account={"credits": credits, "usage": usage},
                                          account_rows=rows)}[BAL]


def test_balance_is_not_checked_without_a_management_key():
    x = _lines([])[BAL]
    assert x.status == "INFO" and "OPENROUTER_MANAGEMENT_KEY" in x.text


def test_balance_warns_by_days_left_at_the_account_pace():
    rows = [("2026-11-16T12:00", 60.0), ("2026-11-23T12:00", 102.0)]  # $6 a day
    ok = _bal(225.0, 102.0, rows)  # $123 left: about 20 days
    assert ok.status == "OK" and "about 20 days" in ok.text and not ok.urgent
    low = _bal(162.0, 102.0, rows)  # $60 left: 10 days
    assert low.status == "WARN" and not low.urgent
    gone = _bal(117.0, 102.0, rows)  # $15 left: 2.5 days, shown at once
    assert gone.status == "WARN" and gone.urgent and "2026-11-25" in gone.text


def test_a_top_up_does_not_change_the_pace():
    rows = [("2026-11-16T12:00", 60.0), ("2026-11-23T12:00", 102.0)]
    assert "$6.00 a day" in _bal(500.0, 102.0, rows).text


def test_balance_pace_falls_back_to_the_two_keys_then_to_the_floor():
    season = [("2026-11-13T10:00", 31.0), ("2026-11-23T10:00", 41.0)]  # $1 a day
    keys = [("2026-11-13T10:00", 20.0), ("2026-11-23T10:00", 50.0)]  # $3 a day
    x = _bal(150.0, 125.0, None, season, keys)  # $25 left at $4 a day
    assert x.status == "WARN" and "$4.00 a day (live key + experiments key)" in x.text
    assert _bal(150.0, 100.0).status == "OK" and "no pace yet" in _bal(150.0, 100.0).text
    assert _bal(105.0, 100.0).status == "WARN" and _bal(105.0, 100.0).urgent


def test_an_urgent_balance_alert_does_not_wait_for_the_evening(tmp_path, monkeypatch):
    shown = []
    monkeypatch.setattr(cw, "toast", lambda title, text: shown.append(title) or True)
    monkeypatch.setattr(cw, "openrouter_key", lambda: None)
    monkeypatch.setattr(cw, "openrouter_account", lambda: {"credits": 125.0, "usage": 120.0})
    cw.run(True, True, datetime(2026, 11, 24, 9).astimezone(), tmp_path, tmp_path)
    assert shown == ["Forecast bot: OpenRouter balance running low"]
    hist = [json.loads(x) for x in (tmp_path / "history.jsonl").read_text().splitlines()]
    assert hist[-1]["account_usage_usd"] == 120.0 and "experiments_key_usd" not in hist[-1]


def test_a_normal_key_cannot_read_the_balance(monkeypatch):
    import requests

    class R:
        status_code = 403

    monkeypatch.setenv("OPENROUTER_MANAGEMENT_KEY", "not-a-management-key")
    monkeypatch.setattr(requests, "get", lambda *a, **k: R())
    assert cw.openrouter_account() is None
