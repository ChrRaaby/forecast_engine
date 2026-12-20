"""EXP-025 / B-109: Gemini Decision 2 polarity replay. Offline; synthetic records and a fake decisions endpoint."""
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _tool():
    spec = importlib.util.spec_from_file_location("gemini_decision_polarity", ROOT / "tools" / "gemini_decision_polarity.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["gemini_decision_polarity"] = mod
    spec.loader.exec_module(mod)
    return mod


def _rec(runs, post, as_of, verdict, checker="openai/gpt-6.1-terra"):
    d = runs / "r1" / "data" / "forecasts" / "20261201T1000Z-tournament"
    d.mkdir(parents=True, exist_ok=True)
    q = {"question_id": post, "post_id": post, "question_type": "binary", "question_text": f"Will {post} happen?"}
    out = json.dumps({"refers_to": verdict, "why": "x"}) if verdict else ""
    m = {"model": "m1", "check": {"prompt": f"P{post}", "output": out, "model": checker}}
    (d / f"q{post}.json").write_text(json.dumps({"question": q, "as_of": as_of, "forecasters": [m]}), encoding="utf-8")


def _answer(choice, cost=0.0001):
    return {"ok": True, "attempts": 1, "resp": {"answers": {"refers_to": {"type": "choice", "choice": choice,
            "probabilities": {"YES": 0.9 if choice == "YES" else 0.1}}}, "usage": {"cost": cost}, "provider": "Google"}}


def test_collect_after_filters_by_as_of(tmp_path):
    g = _tool()
    _rec(tmp_path, 1, "2026-12-10T10:00:00+00:00", "YES")
    _rec(tmp_path, 2, "2026-12-20T10:00:00+00:00", "NO")
    assert {c["id"] for c in g.collect(tmp_path)} == {"1:m1", "2:m1"}
    fresh = g.collect(tmp_path, "2026-12-19")
    assert [c["id"] for c in fresh] == ["2:m1"] and fresh[0]["stored"] == "NO" and fresh[0]["checker"] == "openai/gpt-6.1-terra"


def test_parse_refusal_and_error_count_as_failed():
    g = _tool()
    assert g.parse({"ok": False, "attempts": 3, "error": "HTTP 500"})["verdict"] is None
    refusal = {"ok": True, "attempts": 1, "resp": {"answers": {"refers_to": {"type": "refusal"}}, "usage": {"cost": 0}}}
    assert g.parse(refusal)["verdict"] is None
    assert g.parse(_answer("NO"))["verdict"] == "NO"


def test_run_report_and_blind_label_sheet(tmp_path):
    g = _tool()
    runs = tmp_path / "runs"
    for i in range(60):
        _rec(runs, i, "2026-12-10T10:00:00+00:00", "NO" if i == 0 else ("YES" if i != 1 else None))
    cases = g.collect(runs)
    g.decide = lambda prompt, key, timeout=60.0: _answer("NO" if prompt in ("P0", "P2") else "YES")
    out = tmp_path / "out"
    out.mkdir()
    with (out / "results.jsonl").open("w") as fh:
        rows, spent = g.run(cases, "k", max_cost=1.0, workers=2, fh=fh)
    assert len([r for r in rows if r["pass"] == "main"]) == 60 and len([r for r in rows if r["pass"] == "repeat"]) == 50
    text = g.report(cases, rows, spent)
    assert "| Agreement with GPT-6.1 Terra | 58/59" in text and "| Failed or refused calls | 0/60" in text
    n = g.label_files(cases, rows, out)
    sheet = [json.loads(line) for line in (out / "label_sheet.jsonl").read_text().splitlines()]
    assert n == len(sheet) == 3 + 50  # flag, no-verdict, new flag + 50 sample (57 all-agree YES available)
    assert all(set(r) == {"key", "prompt"} for r in sheet)  # blind: no verdicts on the sheet


def test_cost_cap_stops_new_calls(tmp_path):
    g = _tool()
    runs = tmp_path / "runs"
    for i in range(20):
        _rec(runs, i, "2026-12-10T10:00:00+00:00", "YES")
    g.decide = lambda prompt, key, timeout=60.0: _answer("YES", cost=0.4)
    with (tmp_path / "r.jsonl").open("w") as fh:
        rows, spent = g.run(g.collect(runs), "k", max_cost=1.0, workers=1, fh=fh)
    assert len(rows) == 3 and spent < 1.25
